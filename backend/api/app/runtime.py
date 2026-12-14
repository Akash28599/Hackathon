"""In-process call runtime bridge connecting FastAPI WebSockets, Agent sessions, Playwright, and Postgres."""

from __future__ import annotations

import asyncio
import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from fastapi import WebSocket
from sqlmodel import col, desc, select

# Ensure backend/ is importable so `from agent...` resolves cleanly without colliding with `app`.
_BACKEND_ROOT = str(Path(__file__).resolve().parents[2])
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from agent.agents.analyst import generate_call_report  # noqa: E402
from agent.agents.deal_desk import generate_proposal  # noqa: E402
from agent.agents.session_runner import ConversationSession  # noqa: E402
from agent.browser.controller import (  # noqa: E402
    BrowserController,
    close_shared_browser,
    prewarm_shared_browser,
)
from agent.config import AgentConfig  # noqa: E402
from agent.llm import LLMRouter  # noqa: E402
from agent.speech.language_router import normalize_voice_gender  # noqa: E402
from agent.state import CallState, EventBus, mask_pii  # noqa: E402
from agent.tools.handoff import make_team_invite_code  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import DatabaseManager  # noqa: E402
from app.meetings import DbMeetingStore  # noqa: E402
from app.models import (  # noqa: E402
    Call,
    CallEvent,
    Handoff,
    KnowledgeSuggestion,
    Objection,
    Product,
    ProductMap,
    Proposal,
    Report,
    RoutingRule,
    TeamMember,
    TranscriptTurn,
    UsageCost,
)
from app.report_email import send_admin_call_report  # noqa: E402
from app.seed import ORBIT_PRODUCT_MAP  # noqa: E402

logger = logging.getLogger("metamate.runtime")

# High-frequency UI-only events: broadcast live but never written to Postgres
# (the DB is in Seoul; persisting every orb pulse / TTS chunk floods the pool).
_NO_PERSIST_EVENTS = frozenset({"orb.state", "voice.chunk"})


def is_placeholder_answer(answer: str | None) -> bool:
    """True for an empty or "[Needs human review]"-style answer that must never reach the FAQ."""
    clean = (answer or "").strip()
    return not clean or "needs human review" in clean.lower()


class CallRuntimeManager:
    """Manages active call sessions, WebSocket rooms, Team Console feeds, and async DB writes."""

    def __init__(self, settings: Settings, db: DatabaseManager) -> None:
        self.settings = settings
        self.db = db
        self.agent_config = AgentConfig()
        self.llm_router = LLMRouter(self.agent_config)
        self.meeting_store = DbMeetingStore(db, settings)
        self.sessions: dict[str, ConversationSession] = {}
        self.call_sockets: dict[str, set[WebSocket]] = {}
        self.team_sockets: set[WebSocket] = set()
        self._last_frame_sent: dict[str, float] = {}
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        # Per-call background tasks, so ending one call never cancels another call's writes
        self._call_tasks: dict[str, set[asyncio.Task[Any]]] = {}
        # Per-call lock so concurrent /end requests run end_call_session one at a time
        self._end_locks: dict[str, asyncio.Lock] = {}
        self._setup_lock = asyncio.Lock()
        self._setup_cache: (
            tuple[
                float,
                tuple[str | None, dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]],
            ]
            | None
        ) = None
        # Kept fresh by keep_warm(); Setup edits clear it at once via invalidate_setup_cache.
        self._setup_ttl_seconds = 300.0
        self.active_call_meta: dict[str, dict[str, Any]] = {}
        self.active_call_events: dict[str, list[dict[str, Any]]] = {}

    def invalidate_setup_cache(self) -> None:
        self._setup_cache = None

    async def keep_warm(self, interval_sec: float = 45.0) -> None:
        """Reload setup in the background so launches never wait on the database.

        The read also keeps a pooled connection in use: the pooler closes idle connections,
        and a launch that meets a dead one waits for it to time out before reconnecting.
        """
        while True:
            await asyncio.sleep(interval_sec)
            try:
                await self.load_setup_context(force_refresh=True)
            except Exception as exc:
                logger.debug("Setup keep-warm skipped (%s)", type(exc).__name__)

    def _spawn(self, coro: Any, call_id: str | None = None) -> None:
        task = asyncio.create_task(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        if call_id:
            # Also track it per call so end_call_session can flush only this call's tasks
            call_set = self._call_tasks.setdefault(call_id, set())
            call_set.add(task)
            task.add_done_callback(call_set.discard)

    async def broadcast_call(self, call_id: str, message: dict[str, Any]) -> None:
        sockets = list(self.call_sockets.get(call_id, set()))
        dead: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.call_sockets.get(call_id, set()).discard(ws)

    async def broadcast_team(self, message: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.team_sockets):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.team_sockets.discard(ws)

    async def load_setup_context(
        self,
        *,
        force_refresh: bool = False,
    ) -> tuple[str | None, dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        now = time.monotonic()
        if (
            not force_refresh
            and self._setup_cache is not None
            and (now - self._setup_cache[0]) < self._setup_ttl_seconds
        ):
            return self._setup_cache[1]

        async with self._setup_lock:
            now = time.monotonic()
            if (
                not force_refresh
                and self._setup_cache is not None
                and (now - self._setup_cache[0]) < self._setup_ttl_seconds
            ):
                return self._setup_cache[1]

            try:
                async with self.db.session() as db_sess:
                    prod = (await db_sess.execute(select(Product).limit(1))).scalar_one_or_none()
                    pmap_row = (
                        await db_sess.execute(
                            select(ProductMap)
                            .where(col(ProductMap.is_active).is_(True))
                            .order_by(desc(col(ProductMap.version)))
                            .limit(1)
                        )
                    ).scalar_one_or_none()
                    team_rows = (await db_sess.execute(select(TeamMember))).scalars().all()
                    rule_rows = (await db_sess.execute(select(RoutingRule))).scalars().all()
            except Exception as exc:
                # A network blip to the database must not block a launch: the last setup
                # read is still right (Setup changes clear it via invalidate_setup_cache).
                if self._setup_cache is None:
                    raise
                logger.warning("Setup reload failed (%s); using the cached setup", type(exc).__name__)
                return self._setup_cache[1]

            product_id = prod.id if prod else None
            product_map = dict(pmap_row.map_json) if pmap_row else dict(ORBIT_PRODUCT_MAP)
            team_members = [
                {
                    "id": m.id,
                    "name": m.name,
                    "role": m.role,
                    "email": m.email,
                    "calendar_id": m.calendar_id,
                    "slack_handle": m.slack_handle,
                    "is_available": m.is_available,
                    "timezone": m.timezone,
                    "work_days": m.work_days,
                    "work_start": m.work_start,
                    "work_end": m.work_end,
                }
                for m in team_rows
            ]
            routing_rules = [
                {
                    "id": r.id,
                    "topic": r.topic,
                    "role": r.role,
                    "team_member_id": r.team_member_id,
                    "priority": r.priority,
                }
                for r in rule_rows
            ]
            result = (product_id, product_map, team_members, routing_rules)
            self._setup_cache = (time.monotonic(), result)
            return result

    async def start_call_session(
        self,
        *,
        call_row: Call,
        start_browser: bool = True,
        setup_context: (
            tuple[str | None, dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]] | None
        ) = None,
        target_url: str = "",
        voice_gender: str = "female",
        participants: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Initialize ConversationSession + BrowserController and return initial greeting."""
        _, product_map, team_members, routing_rules = (
            setup_context if setup_context is not None else await self.load_setup_context()
        )
        effective_url = target_url.strip() or str(product_map.get("target_url") or "").strip()
        self.active_call_meta[call_row.id] = {
            "id": call_row.id,
            "room_name": call_row.room_name,
            "status": call_row.status,
            "mode": call_row.mode,
            "started_at": call_row.started_at.isoformat(),
            "participants": list(participants or []),
        }
        clean_voice = normalize_voice_gender(voice_gender)
        state = CallState(
            call_id=call_row.id,
            room_name=call_row.room_name,
            started_at=call_row.started_at,
            language=call_row.language,
            voice_gender=clean_voice,
            prospect={
                "name": call_row.prospect_name,
                "company": call_row.prospect_company,
                "role": call_row.prospect_role,
                "email": call_row.prospect_email,
                "team_size": call_row.team_size,
                "language": call_row.language,
                "voice_gender": clean_voice,
            },
        )
        bus = EventBus(call_row.id)

        async def _on_event(event_type: str, payload: dict[str, Any]) -> None:
            if event_type == "handoff.requested":
                # Persist the Handoff row BEFORE telling the Team Console, so the console's
                # refetch already sees it; the payload carries the new row id.
                handoff_id = await self._persist_handoff(call_row.id, payload.get("data") or {})
                if handoff_id:
                    data_with_id = {**(payload.get("data") or {}), "handoff_id": handoff_id}
                    payload = {**payload, "data": data_with_id}
            clean_evt_data = {
                k: v
                for k, v in (payload.get("data") or {}).items()
                if k not in {"audio_b64", "audio_mime"}
            }
            ev_list = self.active_call_events.setdefault(call_row.id, [])
            ev_list.append(
                {
                    "id": f"mem-{len(ev_list) + 1}",
                    "type": event_type,
                    "data": clean_evt_data,
                    "ts": datetime.now(UTC).isoformat(),
                }
            )
            if len(ev_list) > 40:
                del ev_list[:-40]
            call_payload = payload
            if event_type == "handoff.requested":
                # The call socket reaches the prospect: the Slack/Teams card carries the
                # teammate join link and code, which stay on the admin-only team socket.
                call_payload = {
                    **payload,
                    "data": {
                        k: v
                        for k, v in (payload.get("data") or {}).items()
                        if k not in {"slack_card", "join_url", "team_invite_code"}
                    },
                }
            await self.broadcast_call(call_row.id, call_payload)
            if event_type in {
                "handoff.requested",
                "coach.whisper",
                "coach.confusion",
                "next_step.secured",
                "meeting.scheduled",
                "agent.switched",
                "interpreter.started",
                "interpreter.turn",
                "interpreter.tts_unavailable",
                "interpreter.toggled",
                "human.commitment",
            }:
                team_payload = payload
                if event_type == "handoff.requested":
                    # /ws/team is admin-only: carry the join code so the console can render
                    # a working "Join call" card instantly, before its refetch lands.
                    team_payload = {
                        **payload,
                        "data": {
                            **(payload.get("data") or {}),
                            "team_invite_code": make_team_invite_code(
                                call_row.id, self.agent_config
                            ),
                        },
                    }
                await self.broadcast_team(team_payload)
            if event_type not in _NO_PERSIST_EVENTS:
                self._spawn(
                    self._persist_event(call_row.id, event_type, payload.get("data", {}), state),
                    call_id=call_row.id,
                )

        bus.subscribe(_on_event)

        browser = (
            BrowserController(self.agent_config, base_url=effective_url or None)
            if start_browser
            else None
        )
        if browser is not None:

            async def _on_frame(b64_jpeg: str) -> None:
                now = time.monotonic()
                prev = self._last_frame_sent.get(call_row.id, 0.0)
                if (
                    now - prev < 0.08
                ):  # smooth ~12 fps cursor & scroll over WebSocket without saturating event loop
                    return
                self._last_frame_sent[call_row.id] = now
                await self.broadcast_call(
                    call_row.id,
                    {"type": "screen.frame", "call_id": call_row.id, "jpeg_b64": b64_jpeg},
                )

            browser.add_frame_callback(_on_frame)

        session = ConversationSession(
            state=state,
            bus=bus,
            product_map=product_map,
            browser=browser,
            team_members=team_members,
            routing_rules=routing_rules,
            config=self.agent_config,
            llm_router=self.llm_router,
        )
        session.executor.meeting_store = self.meeting_store
        self.sessions[call_row.id] = session
        greeting = await session.start(start_browser=start_browser)
        await self.broadcast_team(
            {
                "type": "call.started",
                "call_id": call_row.id,
                "data": {
                    "prospect_name": call_row.prospect_name,
                    "prospect_company": call_row.prospect_company,
                    "language": call_row.language,
                    "is_after_hours": call_row.is_after_hours,
                },
            }
        )
        return greeting

    @staticmethod
    def _handoff_row(call_id: str, data: dict[str, Any]) -> Handoff:
        return Handoff(
            call_id=call_id,
            role=str(data.get("role", "sales")),
            team_member_id=data.get("team_member_id"),
            person_name=str(data.get("person", "")),
            reason=str(data.get("reason", "")),
            status=str(data.get("status", "notified")),
            calendar_slot=data.get("calendar_slot"),
            slack_payload_json=dict(data.get("slack_card") or {}),
            notified_at=datetime.now(UTC),
        )

    async def _persist_handoff(self, call_id: str, data: dict[str, Any]) -> str | None:
        """Insert the Handoff row now (bounded wait); None means the async path will retry."""

        async def _insert() -> str:
            row = self._handoff_row(call_id, data)
            handoff_id = row.id  # read before commit (attributes may expire on commit)
            async with self.db.session() as db_sess:
                db_sess.add(row)
                await db_sess.commit()
            return handoff_id

        try:
            return await asyncio.wait_for(_insert(), timeout=3.0)
        except Exception as exc:
            logger.debug("Immediate handoff persist failed (%s)", type(exc).__name__)
            return None

    async def _persist_event(
        self, call_id: str, event_type: str, data: dict[str, Any], state: CallState
    ) -> None:
        try:
            async with self.db.session() as db_sess:
                secrets = [self.agent_config.demo_pass.get_secret_value()]
                clean_data = {
                    k: (
                        mask_pii(v, extra_secrets=secrets)
                        if isinstance(v, str)
                        and k in {"text", "original", "original_text", "translated"}
                        else v
                    )
                    for k, v in data.items()
                    if k not in {"audio_b64", "audio_mime"}
                }
                db_sess.add(CallEvent(call_id=call_id, event_type=event_type, data_json=clean_data))

                if event_type == "transcript.turn":
                    db_sess.add(
                        TranscriptTurn(
                            call_id=call_id,
                            speaker=str(data.get("speaker", "")),
                            role=str(data.get("role", "prospect")),
                            text=mask_pii(str(data.get("text", "")), extra_secrets=secrets),
                            lang=str(data.get("lang", state.language)),
                            latency_ms=data.get("latency_ms"),
                        )
                    )
                elif event_type == "handoff.requested" and not data.get("handoff_id"):
                    # Fallback only: normally _persist_handoff already wrote this row
                    db_sess.add(self._handoff_row(call_id, data))
                elif event_type == "coach.whisper" and data.get("objection_type"):
                    db_sess.add(
                        Objection(
                            call_id=call_id,
                            objection_type=str(data["objection_type"]),
                            text=str(data.get("hint_for_human") or ""),
                            resolved=False,
                        )
                    )

                call_row = (
                    await db_sess.execute(select(Call).where(col(Call.id) == call_id))
                ).scalar_one_or_none()
                if call_row is not None:
                    call_row.language = state.language
                    call_row.intent_score = state.intent_score
                    call_row.active_agent = state.active_agent
                    call_row.current_page = state.current_page
                    call_row.recording_consent = state.recording_consent
                    call_row.features_shown_json = list(state.features_shown)
                    call_row.buying_signals_json = list(state.buying_signals)
                    call_row.bant_json = dict(state.bant)
                    if state.prospect.get("name"):
                        call_row.prospect_name = str(state.prospect["name"])
                    if state.prospect.get("company"):
                        call_row.prospect_company = str(state.prospect["company"])
                    if state.prospect.get("team_size"):
                        call_row.team_size = int(state.prospect["team_size"])
                    if state.next_step:
                        call_row.next_step_json = dict(state.next_step)
                    if state.owner and state.owner.get("id"):
                        call_row.owner_id = str(state.owner["id"])

                await db_sess.commit()
        except Exception as exc:
            logger.debug("Async event persist skipped (%s)", type(exc).__name__)

    async def end_call_session(self, call_id: str) -> dict[str, Any]:
        """Generate post-call Analyst report + Deal Desk proposal, persist, and reset demo sandbox.

        Idempotent: one end runs at a time per call, and ending an already-ended call returns
        the stored report/proposal without rebuilding state, re-inserting knowledge suggestions,
        resetting the sandbox or emailing admins again.
        """
        lock = self._end_locks.setdefault(call_id, asyncio.Lock())
        async with lock:
            if call_id not in self.sessions:
                stored = await self._stored_end_result(call_id)
                if stored is not None:
                    return stored
            return await self._end_call_session_locked(call_id)

    async def _stored_end_result(self, call_id: str) -> dict[str, Any] | None:
        """Return the saved report/proposal if this call already ended, else None."""
        try:
            async with self.db.session() as db_sess:
                call_row = (
                    await db_sess.execute(select(Call).where(col(Call.id) == call_id))
                ).scalar_one_or_none()
                if call_row is None or call_row.status != "ended":
                    return None
                report = (
                    await db_sess.execute(select(Report).where(col(Report.call_id) == call_id))
                ).scalar_one_or_none()
                if report is None:
                    return None  # ended without a report (crash): regenerate below
                proposal = (
                    await db_sess.execute(select(Proposal).where(col(Proposal.call_id) == call_id))
                ).scalar_one_or_none()
                return {
                    "report": dict(report.report_json or {}),
                    "proposal": dict(proposal.proposal_json or {}) if proposal else {},
                    "already_ended": True,
                }
        except Exception as exc:
            logger.debug("Stored end-result lookup skipped (%s)", type(exc).__name__)
            return None

    async def _end_call_session_locked(self, call_id: str) -> dict[str, Any]:
        self.active_call_meta.pop(call_id, None)
        self.active_call_events.pop(call_id, None)
        session = self.sessions.pop(call_id, None)
        _, product_map, _, _ = await self.load_setup_context()

        if session is not None:
            state = session.state
            await session.close()
        else:
            # Reconstruct state from DB if session already restarted
            async with self.db.session() as db_sess:
                call_row = (
                    await db_sess.execute(select(Call).where(col(Call.id) == call_id))
                ).scalar_one_or_none()
                turns = (
                    (
                        await db_sess.execute(
                            select(TranscriptTurn)
                            .where(col(TranscriptTurn.call_id) == call_id)
                            .order_by(col(TranscriptTurn.ts))
                        )
                    )
                    .scalars()
                    .all()
                )
                commit_events = (
                    (
                        await db_sess.execute(
                            select(CallEvent)
                            .where(col(CallEvent.call_id) == call_id)
                            .where(col(CallEvent.event_type) == "human.commitment")
                            .order_by(col(CallEvent.ts))
                        )
                    )
                    .scalars()
                    .all()
                )
            if call_row is None:
                raise KeyError(f"Call {call_id} not found")
            state = CallState(
                call_id=call_row.id,
                room_name=call_row.room_name,
                started_at=call_row.started_at,
                language=call_row.language,
                prospect={
                    "name": call_row.prospect_name,
                    "company": call_row.prospect_company,
                    "role": call_row.prospect_role,
                    "email": call_row.prospect_email,
                    "team_size": call_row.team_size,
                    "language": call_row.language,
                },
                bant=dict(call_row.bant_json),
                intent_score=call_row.intent_score,
                features_shown=list(call_row.features_shown_json),
                buying_signals=list(call_row.buying_signals_json),
                next_step=call_row.next_step_json,
                human_commitments=[
                    {
                        "ts": ev.ts.isoformat(),
                        "text": str((ev.data_json or {}).get("text", "")),
                        "person": str((ev.data_json or {}).get("person", "")),
                    }
                    for ev in commit_events
                ],
                transcript=[
                    {
                        "speaker": t.speaker,
                        "role": t.role,
                        "text": t.text,
                        "ts": t.ts.isoformat(),
                        "lang": t.lang,
                        "latency_ms": t.latency_ms,
                    }
                    for t in turns
                ],
            )

        # Flush only THIS call's pending event writes; other live calls keep theirs running.
        own_tasks = list(self._call_tasks.pop(call_id, set()))
        if own_tasks:
            _, pending = await asyncio.wait(own_tasks, timeout=2.5)
            for leftover in pending:
                leftover.cancel()

        report_json, proposal_json = await asyncio.gather(
            generate_call_report(state, product_map, llm_router=self.llm_router),
            generate_proposal(state, product_map),
        )

        ended_at = datetime.now(UTC)
        async with self.db.session() as db_sess:
            call_row = (
                await db_sess.execute(select(Call).where(col(Call.id) == call_id))
            ).scalar_one_or_none()
            if call_row is not None:
                call_row.status = "ended"
                call_row.ended_at = ended_at
                call_row.intent_score = state.intent_score
                call_row.features_shown_json = list(state.features_shown)
                call_row.buying_signals_json = list(state.buying_signals)
                call_row.bant_json = dict(state.bant)
                if state.next_step:
                    call_row.next_step_json = dict(state.next_step)

            # Guarantee every spoken transcript turn from CallState is persisted cleanly in Postgres
            existing_turns = (
                (
                    await db_sess.execute(
                        select(TranscriptTurn)
                        .where(col(TranscriptTurn.call_id) == call_id)
                        .order_by(col(TranscriptTurn.ts))
                    )
                )
                .scalars()
                .all()
            )
            existing_keys = {(t.role, t.text) for t in existing_turns}
            secrets = [self.agent_config.demo_pass.get_secret_value()]
            for turn in state.transcript:
                masked_text = mask_pii(str(turn.get("text", "")), extra_secrets=secrets)
                t_role = str(turn.get("role", "prospect"))
                if masked_text and (t_role, masked_text) not in existing_keys:
                    existing_keys.add((t_role, masked_text))
                    raw_ts = turn.get("ts")
                    parsed_ts = ended_at
                    if isinstance(raw_ts, str):
                        try:
                            parsed_ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                        except ValueError:
                            parsed_ts = ended_at
                    db_sess.add(
                        TranscriptTurn(
                            call_id=call_id,
                            speaker=str(turn.get("speaker", "")),
                            role=t_role,
                            text=masked_text,
                            lang=str(turn.get("lang", state.language)),
                            latency_ms=turn.get("latency_ms"),
                            ts=parsed_ts,
                        )
                    )

            existing_report = (
                await db_sess.execute(select(Report).where(col(Report.call_id) == call_id))
            ).scalar_one_or_none()
            if existing_report:
                existing_report.report_json = report_json
            else:
                db_sess.add(Report(call_id=call_id, report_json=report_json))

            existing_prop = (
                await db_sess.execute(select(Proposal).where(col(Proposal.call_id) == call_id))
            ).scalar_one_or_none()
            if existing_prop:
                existing_prop.proposal_json = proposal_json
            else:
                db_sess.add(Proposal(call_id=call_id, proposal_json=proposal_json))

            for ks in report_json.get("knowledge_suggestions", []):
                # Learn-from-human: only real teammate answers become pending suggestions
                if ks.get("q") and not is_placeholder_answer(str(ks.get("a") or "")):
                    db_sess.add(
                        KnowledgeSuggestion(
                            product_id=call_row.product_id if call_row else None,
                            call_id=call_id,
                            question=str(ks["q"]),
                            answer=str(ks.get("a", "")),
                            source_quote=str(ks.get("source_quote", "")),
                            status="pending",
                        )
                    )

            latencies = state.usage.get("latencies_ms") or []
            avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else None
            for model_name, stats in (state.usage.get("by_model") or {}).items():
                db_sess.add(
                    UsageCost(
                        call_id=call_id,
                        provider=str(stats.get("provider", "mock")),
                        model=str(model_name),
                        prompt_tokens=int(stats.get("prompt_tokens", 0)),
                        completion_tokens=int(stats.get("completion_tokens", 0)),
                        estimated_cost_usd=float(stats.get("cost_usd", 0.0)),
                        fallback_from="fallback" if state.usage.get("fallbacks") else None,
                        rate_limited=bool(state.usage.get("rate_limits")),
                        latency_ms=avg_lat,
                    )
                )

            await db_sess.commit()

        await self._reset_demo_sandbox()
        payload = {
            "type": "call.ended",
            "call_id": call_id,
            "data": {"report": report_json, "proposal": proposal_json},
        }
        await self.broadcast_call(call_id, payload)
        await self.broadcast_team(payload)
        # Email the analytics to admins without delaying the prospect's end-of-call response
        self._spawn(
            send_admin_call_report(
                self.settings,
                call_id=call_id,
                prospect=dict(state.prospect),
                report=report_json,
                started_at=state.started_at,
                ended_at=ended_at,
            )
        )
        return {"report": report_json, "proposal": proposal_json}

    async def _reset_demo_sandbox(self) -> None:
        base = self.settings.demo_app_url.rstrip("/")
        token = self.settings.demo_reset_token.get_secret_value().strip()
        if not base:
            return
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                await client.post(
                    f"{base}/api/demo/reset",
                    headers={"x-demo-reset-token": token} if token else {},
                )
        except Exception:
            pass

    def is_after_hours_lagos(self) -> bool:
        now_lagos = datetime.now(ZoneInfo(self.settings.prospect_timezone))
        return now_lagos.hour < 8 or now_lagos.hour >= 18

    async def prewarm_browser(self) -> bool:
        """Launch the shared Chromium now so the first call's product screen is not delayed."""
        return await prewarm_shared_browser()

    async def shutdown(self) -> None:
        self.active_call_meta.clear()
        self.active_call_events.clear()
        for cid in list(self.sessions):
            sess = self.sessions.pop(cid, None)
            if sess is not None:
                await sess.close()
        for task in list(self._bg_tasks):
            task.cancel()
        await close_shared_browser()
