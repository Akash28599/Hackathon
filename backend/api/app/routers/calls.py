"""Call lifecycle, LiveKit/Mock token generation, message turns, and WebSocket room bridge."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlmodel import col, desc, select

from agent.crawler.build_map import (
    build_product_map_from_crawl,
    enrich_product_map_descriptions,
)
from agent.crawler.crawl import crawl_product
from agent.speech.language_router import normalize_voice_gender
from agent.tools.handoff import generate_livekit_token, verify_team_invite_code
from agent.tools.self_demo import is_metamate_url, metamate_product_map
from app.auth import require_admin
from app.loop import loop_can_start_browser
from app.models import (
    Call,
    CallEvent,
    Handoff,
    Participant,
    Proposal,
    Report,
    TeamMember,
    TranscriptTurn,
)
from app.runtime import CallRuntimeManager

router = APIRouter(tags=["calls"])


class CreateCallRequest(BaseModel):
    prospect_name: str = ""
    prospect_company: str = ""
    prospect_role: str = ""
    prospect_email: str = ""
    team_size: int | None = None
    language: str = "en-IN"
    voice_gender: str = ""
    start_browser: bool = True
    target_url: str = ""
    product_name: str = ""


class JoinCallRequest(BaseModel):
    name: str
    role: str = "prospect"  # prospect | team
    persona_role: str = ""
    team_member_id: str | None = None
    invite_code: str = ""


class ProspectMessageRequest(BaseModel):
    text: str
    speaker_name: str | None = None
    speaker_role: str = "prospect"


class RemoteClickRequest(BaseModel):
    x: int
    y: int


logger = logging.getLogger(__name__)
_CRAWL_TIMEOUT_SEC = 25.0
_ENRICH_TIMEOUT_SEC = 10.0


def _rt(request: Request) -> CallRuntimeManager:
    return request.app.state.runtime  # type: ignore[no-any-return]


@router.post("/api/calls")
async def create_call(body: CreateCallRequest, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    setup_ctx = await rt.load_setup_context()
    product_id, default_map, team_members, routing_rules = setup_ctx
    target_url = body.target_url.strip()
    active_map = default_map

    # Universal "Explore any website" mode when a custom URL is supplied for this live call.
    if target_url and target_url.startswith(("http://", "https://")):
        target_netloc = urlparse(target_url).netloc
        orbit_netloc = urlparse(rt.settings.demo_app_url).netloc
        active_netloc = urlparse(str(default_map.get("target_url") or "")).netloc
        if is_metamate_url(target_url, rt.agent_config):
            # MetaMate demoing itself: its curated map of public pages, ready instantly. A crawl
            # takes ~20 s and finds only admin login walls (Setup, Team, Analytics).
            active_map = metamate_product_map(target_url, rt.agent_config)
            setup_ctx = (product_id, active_map, team_members, routing_rules)
        elif target_netloc != orbit_netloc and target_netloc != active_netloc:
            inferred_name = (
                body.product_name.strip()
                or target_netloc.replace("www.", "")
                or "Website Walkthrough"
            )
            if not loop_can_start_browser():
                # Windows + uvicorn --reload without --loop app.loop:proactor_loop: Playwright
                # cannot start Chromium on this event loop, so say why instead of a bare 500.
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "The server can't open websites: restart the API with "
                        "--loop app.loop:proactor_loop on the uvicorn command."
                    ),
                )
            # Bounded, so "Launching live browser" never hangs on a slow or huge site.
            try:
                crawl_data = await asyncio.wait_for(
                    crawl_product(target_url, max_pages=8), _CRAWL_TIMEOUT_SEC
                )
            except TimeoutError:
                logger.warning("Launch crawl timed out; continuing with the landing page only")
                crawl_data = {"root_url": target_url, "pages": [], "blocked_by_bot": False}
            built = build_product_map_from_crawl(
                crawl_data, product_name=inferred_name, base_template=None
            )
            try:
                active_map = await asyncio.wait_for(
                    enrich_product_map_descriptions(
                        built, llm_router=rt.llm_router, curated_ids=set()
                    ),
                    _ENRICH_TIMEOUT_SEC,
                )
            except TimeoutError:
                logger.warning("Product map enrichment timed out; using crawled text as is")
                active_map = built
            setup_ctx = (product_id, active_map, team_members, routing_rules)
    else:
        target_url = str(active_map.get("target_url") or "")

    call_id = str(uuid4())
    room_name = f"metamate-{call_id[:8]}"
    has_lk = rt.agent_config.has_livekit()
    mode = "livekit" if has_lk else "mock"

    call_row = Call(
        id=call_id,
        room_name=room_name,
        status="active",
        mode=mode,
        language=body.language or "en-IN",
        product_id=product_id,
        prospect_name=body.prospect_name,
        prospect_company=body.prospect_company,
        prospect_role=body.prospect_role,
        prospect_email=body.prospect_email,
        team_size=body.team_size,
        is_after_hours=rt.is_after_hours_lagos(),
    )
    prospect_identity = f"prospect-{call_id[:6]}"
    participant = Participant(
        call_id=call_id,
        identity=prospect_identity,
        name=body.prospect_name or "Prospect",
        role="prospect",
        persona_role=body.prospect_role,
    )

    async with rt.db.session() as db_sess:
        db_sess.add(call_row)
        db_sess.add(participant)
        await db_sess.commit()

    token = generate_livekit_token(
        room_name=room_name,
        identity=prospect_identity,
        name=body.prospect_name or "Prospect",
        role="prospect",
        config=rt.agent_config,
    )
    resolved_voice = normalize_voice_gender(body.voice_gender or rt.agent_config.agent_voice)
    greeting = await rt.start_call_session(
        call_row=call_row,
        start_browser=body.start_browser,
        setup_context=setup_ctx,
        target_url=target_url,
        voice_gender=resolved_voice,
        participants=[
            {
                "identity": prospect_identity,
                "name": participant.name,
                "role": participant.role,
                "persona_role": participant.persona_role,
            }
        ],
    )

    return {
        "call_id": call_id,
        "room_name": room_name,
        "mode": mode,
        "token": token,
        "livekit_url": rt.settings.livekit_url,
        "prospect_identity": prospect_identity,
        "language": call_row.language,
        "voice_gender": resolved_voice,
        "greeting": greeting,
    }


@router.get("/api/calls", dependencies=[Depends(require_admin)])
async def list_calls(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        calls = (
            (await db_sess.execute(select(Call).order_by(desc(col(Call.started_at))).limit(30)))
            .scalars()
            .all()
        )
    return {
        "calls": [
            {
                "id": c.id,
                "room_name": c.room_name,
                "status": c.status,
                "mode": c.mode,
                "language": c.language,
                "prospect_name": c.prospect_name,
                "prospect_company": c.prospect_company,
                "intent_score": c.intent_score,
                "active_agent": c.active_agent,
                "is_after_hours": c.is_after_hours,
                "started_at": c.started_at.isoformat(),
                "ended_at": c.ended_at.isoformat() if c.ended_at else None,
            }
            for c in calls
        ]
    }


@router.get("/api/calls/{call_id}")
async def get_call(call_id: str, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    session = rt.sessions.get(call_id)
    meta = rt.active_call_meta.get(call_id)
    if session is not None and meta is not None:
        latest_frame = session.browser.latest_frame_b64 if session.browser else None
        st = session.state
        return {
            "call": {
                "id": call_id,
                "room_name": meta["room_name"],
                "status": "active",
                "mode": meta["mode"],
                "language": st.language,
                "voice_gender": st.voice_gender,
                "team_language": st.team_language,
                "interpreter_mode": st.interpreter_mode,
                "prospect_name": str(st.prospect.get("name", "")),
                "prospect_company": str(st.prospect.get("company", "")),
                "prospect_role": str(st.prospect.get("role", "")),
                "team_size": st.prospect.get("team_size"),
                "bant": st.bant,
                "intent_score": st.intent_score,
                "active_agent": st.active_agent,
                "current_page": st.current_page,
                "features_shown": st.features_shown,
                "next_step": st.next_step,
                "started_at": meta["started_at"],
                "ended_at": None,
            },
            "participants": meta.get("participants", []),
            "transcript": st.transcript,
            "events": rt.active_call_events.get(call_id, []),
            "handoffs": st.handoffs,
            "latest_frame_b64": latest_frame,
            "latest_audio_b64": session.latest_audio_b64,
            "latest_audio_mime": session.latest_audio_mime,
            "latest_audio_audience": session.latest_audio_audience,
            "greeting_audio_pending": session.greeting_audio_pending,
            "has_report": False,
            "has_proposal": False,
        }

    async with rt.db.session() as db_sess:
        call_row = (
            await db_sess.execute(select(Call).where(col(Call.id) == call_id))
        ).scalar_one_or_none()
        if call_row is None:
            raise HTTPException(status_code=404, detail="Call not found")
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
        events = (
            (
                await db_sess.execute(
                    select(CallEvent)
                    .where(col(CallEvent.call_id) == call_id)
                    .order_by(col(CallEvent.ts))
                )
            )
            .scalars()
            .all()
        )
        handoffs = (
            (
                await db_sess.execute(
                    select(Handoff)
                    .where(col(Handoff.call_id) == call_id)
                    .order_by(col(Handoff.requested_at))
                )
            )
            .scalars()
            .all()
        )
        participants = (
            (await db_sess.execute(select(Participant).where(col(Participant.call_id) == call_id)))
            .scalars()
            .all()
        )
        report = (
            await db_sess.execute(select(Report).where(col(Report.call_id) == call_id))
        ).scalar_one_or_none()
        proposal = (
            await db_sess.execute(select(Proposal).where(col(Proposal.call_id) == call_id))
        ).scalar_one_or_none()

    session = rt.sessions.get(call_id)
    latest_frame = session.browser.latest_frame_b64 if session and session.browser else None

    return {
        "call": {
            "id": call_row.id,
            "room_name": call_row.room_name,
            "status": call_row.status,
            "mode": call_row.mode,
            "language": session.state.language if session else call_row.language,
            "voice_gender": normalize_voice_gender(
                session.state.voice_gender if session else rt.agent_config.agent_voice
            ),
            "team_language": session.state.team_language if session else "en-NG",
            "interpreter_mode": session.state.interpreter_mode if session else False,
            "prospect_name": call_row.prospect_name,
            "prospect_company": call_row.prospect_company,
            "prospect_role": call_row.prospect_role,
            "team_size": call_row.team_size,
            "bant": session.state.bant if session else call_row.bant_json,
            "intent_score": session.state.intent_score if session else call_row.intent_score,
            "active_agent": session.state.active_agent if session else call_row.active_agent,
            "current_page": session.state.current_page if session else call_row.current_page,
            "features_shown": session.state.features_shown
            if session
            else call_row.features_shown_json,
            "next_step": session.state.next_step if session else call_row.next_step_json,
            "started_at": call_row.started_at.isoformat(),
            "ended_at": call_row.ended_at.isoformat() if call_row.ended_at else None,
        },
        "participants": [
            {"identity": p.identity, "name": p.name, "role": p.role, "persona_role": p.persona_role}
            for p in participants
        ],
        "transcript": session.state.transcript
        if session
        else [
            {
                "speaker": t.speaker,
                "role": t.role,
                "text": t.text,
                "lang": t.lang,
                "latency_ms": t.latency_ms,
                "ts": t.ts.isoformat(),
            }
            for t in turns
        ],
        "events": [
            {"id": e.id, "type": e.event_type, "data": e.data_json, "ts": e.ts.isoformat()}
            for e in events[-40:]
        ],
        "handoffs": [
            {
                "id": h.id,
                "role": h.role,
                "person_name": h.person_name,
                "reason": h.reason,
                "status": h.status,
                "calendar_slot": h.calendar_slot,
                "requested_at": h.requested_at.isoformat(),
                "joined_at": h.joined_at.isoformat() if h.joined_at else None,
            }
            for h in handoffs
        ],
        "latest_frame_b64": latest_frame,
        "latest_audio_b64": session.latest_audio_b64 if session else None,
        "latest_audio_mime": session.latest_audio_mime if session else "",
        "latest_audio_audience": session.latest_audio_audience if session else "all",
        "greeting_audio_pending": bool(session.greeting_audio_pending) if session else False,
        "has_report": report is not None,
        "has_proposal": proposal is not None,
    }


@router.post("/api/calls/{call_id}/join")
async def join_call(call_id: str, body: JoinCallRequest, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        call_row = (
            await db_sess.execute(select(Call).where(col(Call.id) == call_id))
        ).scalar_one_or_none()
        if call_row is None:
            raise HTTPException(status_code=404, detail="Call not found")

        if body.role == "team":
            has_valid_code = bool(body.invite_code) and verify_team_invite_code(
                call_id, body.invite_code, rt.agent_config
            )
            if body.invite_code and not has_valid_code:
                raise HTTPException(status_code=403, detail="Invalid team invite code")
            if not has_valid_code:
                member_match = (
                    await db_sess.execute(
                        select(TeamMember).where(
                            col(TeamMember.id) == body.team_member_id
                            if body.team_member_id
                            else col(TeamMember.name) == body.name
                        )
                    )
                ).scalar_one_or_none()
                if member_match is None:
                    raise HTTPException(
                        status_code=403,
                        detail="Team join requires valid invite code or roster identity",
                    )

        identity = f"{body.role}-{str(uuid4())[:6]}"
        db_sess.add(
            Participant(
                call_id=call_id,
                identity=identity,
                name=body.name,
                role=body.role,
                persona_role=body.persona_role,
            )
        )

        if body.role == "team":
            now = datetime.now(UTC)
            handoff = (
                await db_sess.execute(
                    select(Handoff)
                    .where(col(Handoff.call_id) == call_id)
                    .order_by(desc(col(Handoff.requested_at)))
                    .limit(1)
                )
            ).scalar_one_or_none()
            if handoff is not None and handoff.joined_at is None:
                handoff.joined_at = now
                handoff.status = "joined"
                handoff.person_name = body.name

            member_id = body.team_member_id
            if not member_id:
                member = (
                    await db_sess.execute(
                        select(TeamMember).where(col(TeamMember.name) == body.name).limit(1)
                    )
                ).scalar_one_or_none()
                if member:
                    member_id = member.id
            if member_id:
                call_row.owner_id = member_id
        await db_sess.commit()

    token = generate_livekit_token(
        room_name=call_row.room_name,
        identity=identity,
        name=body.name,
        role=body.role,
        config=rt.agent_config,
    )

    session = rt.sessions.get(call_id)
    meta = rt.active_call_meta.get(call_id)
    if meta is not None:
        meta_parts = meta.setdefault("participants", [])
        part_entry = {
            "identity": identity,
            "name": body.name,
            "role": body.role,
            "persona_role": body.persona_role,
        }
        meta_parts.append(part_entry)
    if session is not None:
        session.state.participants.append(
            {
                "identity": identity,
                "name": body.name,
                "role": body.role,
                "persona_role": body.persona_role,
            }
        )
    intro_data = None
    if body.role == "team" and session is not None:
        intro_data = await session.announce_human_joined(
            body.name, body.persona_role or "specialist"
        )
        await rt.broadcast_call(
            call_id,
            {
                "type": "participant.joined",
                "call_id": call_id,
                "data": {"name": body.name, "role": "team"},
            },
        )

    return {
        "call_id": call_id,
        "room_name": call_row.room_name,
        "mode": call_row.mode,
        "token": token,
        "livekit_url": rt.settings.livekit_url,
        "identity": identity,
        "intro": intro_data,
    }


@router.post("/api/calls/{call_id}/message")
async def post_message(
    call_id: str, body: ProspectMessageRequest, request: Request
) -> dict[str, Any]:
    rt = _rt(request)
    session = rt.sessions.get(call_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Active call session not found")
    return await session.handle_prospect_message(
        body.text,
        speaker_name=body.speaker_name,
        speaker_role=body.speaker_role,
    )


@router.post("/api/calls/{call_id}/click")
async def post_remote_click(
    call_id: str, body: RemoteClickRequest, request: Request
) -> dict[str, Any]:
    rt = _rt(request)
    session = rt.sessions.get(call_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Active call session not found")
    return await session.handle_remote_click(body.x, body.y)


@router.post("/api/calls/{call_id}/end")
async def end_call(call_id: str, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    try:
        return await rt.end_call_session(call_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.websocket("/ws/call/{call_id}")
async def call_websocket(websocket: WebSocket, call_id: str) -> None:
    rt: CallRuntimeManager = websocket.app.state.runtime
    await websocket.accept()
    rt.call_sockets.setdefault(call_id, set()).add(websocket)

    session = rt.sessions.get(call_id)
    if session is not None:
        await websocket.send_json(
            {
                "type": "state.snapshot",
                "call_id": call_id,
                "data": {
                    "state": session.state.model_dump(mode="json"),
                    "latest_frame_b64": session.browser.latest_frame_b64
                    if session.browser
                    else None,
                    "latest_audio_b64": session.latest_audio_b64,
                    "latest_audio_mime": session.latest_audio_mime,
                    "latest_audio_audience": session.latest_audio_audience,
                    "greeting_audio_pending": session.greeting_audio_pending,
                },
            }
        )

    try:
        while True:
            msg = await websocket.receive_json()
            msg_type = str(msg.get("type", ""))
            session = rt.sessions.get(call_id)
            if session is None:
                continue
            if msg_type == "prospect.message":
                text = str(msg.get("text", "")).strip()
                if text:
                    await session.handle_prospect_message(
                        text,
                        speaker_name=msg.get("speaker_name"),
                        speaker_role=str(msg.get("speaker_role", "prospect")),
                    )
            elif msg_type == "language.set":
                code = str(msg.get("code", "en-IN"))
                await session.executor.execute("set_language", {"code": code})
            elif msg_type == "voice.set":
                gender = str(msg.get("gender", "female"))
                await session.executor.execute("set_voice", {"gender": gender})
            elif msg_type == "interpreter.toggle":
                enabled = bool(msg.get("enabled", not session.state.interpreter_mode))
                session.state.interpreter_mode = enabled
                await session.bus.emit(
                    "interpreter.toggled",
                    {
                        "enabled": enabled,
                        "prospect_lang": session.state.language,
                        "team_lang": session.state.team_language,
                    },
                )
            elif msg_type == "turn.cancel":
                session.cancel_active_turn()
            elif msg_type == "voice.played":
                session.mark_turn_heard(str(msg.get("turn_id", "")))
            elif msg_type == "prospect.speaking":
                session.note_prospect_speaking()
            elif msg_type == "remote.click":
                rt._spawn(
                    session.handle_remote_click(
                        int(msg.get("x", 0)),
                        int(msg.get("y", 0)),
                    )
                )
            elif msg_type == "human.request":
                # Notifying a teammate can take seconds (webhooks, calendar): run it apart so
                # this socket keeps handling barge-in cancels and clicks meanwhile.
                rt._spawn(
                    session.executor.execute(
                        "request_human",
                        {
                            "role": str(msg.get("role", "sales")),
                            "reason": str(msg.get("reason", "Prospect clicked Talk to a Human")),
                        },
                    )
                )
    except WebSocketDisconnect:
        rt.call_sockets.get(call_id, set()).discard(websocket)
    except Exception:
        rt.call_sockets.get(call_id, set()).discard(websocket)
