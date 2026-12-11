"""Team Console endpoints: handoffs, owner assignment, whisper feed, agent commands, and FAQ approvals."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlmodel import col, desc, select

from agent.tools.handoff import make_team_invite_code
from app.auth import require_admin
from app.models import Call, Handoff, KnowledgeSuggestion, ProductMap, RoutingRule, TeamMember
from app.runtime import CallRuntimeManager, is_placeholder_answer

router = APIRouter(tags=["team"], dependencies=[Depends(require_admin)])


class AssignOwnerRequest(BaseModel):
    team_member_id: str


class AgentCommandRequest(BaseModel):
    command: str  # show_feature | show_roi | transfer_to_metamate | transfer_to_ava | say
    payload: dict[str, Any] = {}


class ReviewSuggestionRequest(BaseModel):
    decision: str  # approved | rejected
    edited_answer: str | None = None


def _rt(request: Request) -> CallRuntimeManager:
    return request.app.state.runtime  # type: ignore[no-any-return]


@router.get("/api/team/overview")
async def team_overview(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        handoffs = (
            (
                await db_sess.execute(
                    select(Handoff).order_by(desc(col(Handoff.requested_at))).limit(25)
                )
            )
            .scalars()
            .all()
        )
        calls = (
            (await db_sess.execute(select(Call).order_by(desc(col(Call.started_at))).limit(20)))
            .scalars()
            .all()
        )
        members = (await db_sess.execute(select(TeamMember))).scalars().all()
        rules = (await db_sess.execute(select(RoutingRule))).scalars().all()
        suggestions = (
            (
                await db_sess.execute(
                    select(KnowledgeSuggestion)
                    .order_by(desc(col(KnowledgeSuggestion.created_at)))
                    .limit(30)
                )
            )
            .scalars()
            .all()
        )

    call_by_id = {c.id: c for c in calls}
    _, product_map, _, _ = await rt.load_setup_context()

    return {
        "handoffs": [
            {
                "id": h.id,
                "call_id": h.call_id,
                "role": h.role,
                "team_member_id": h.team_member_id,
                "person_name": h.person_name,
                "reason": h.reason,
                "status": h.status,
                "calendar_slot": h.calendar_slot,
                "slack_card": h.slack_payload_json,
                "requested_at": h.requested_at.isoformat(),
                "joined_at": h.joined_at.isoformat() if h.joined_at else None,
                "team_invite_code": make_team_invite_code(h.call_id, rt.agent_config),
                "call": {
                    "prospect_name": call_by_id[h.call_id].prospect_name,
                    "prospect_company": call_by_id[h.call_id].prospect_company,
                    "features_shown": call_by_id[h.call_id].features_shown_json,
                    "bant": call_by_id[h.call_id].bant_json,
                    "intent_score": call_by_id[h.call_id].intent_score,
                    "status": call_by_id[h.call_id].status,
                }
                if h.call_id in call_by_id
                else None,
            }
            for h in handoffs
        ],
        "active_calls": [
            {
                "id": c.id,
                "prospect_name": c.prospect_name,
                "prospect_company": c.prospect_company,
                "intent_score": c.intent_score,
                "active_agent": c.active_agent,
                "language": c.language,
                "features_shown": c.features_shown_json,
                "interpreter_mode": (
                    rt.sessions[c.id].state.interpreter_mode if c.id in rt.sessions else False
                ),
                "team_language": (
                    rt.sessions[c.id].state.team_language if c.id in rt.sessions else "en-NG"
                ),
                "latest_interpreter": next(
                    (
                        t
                        for t in reversed(rt.sessions[c.id].state.transcript)
                        if t.get("role") == "interpreter" and t.get("audience") == "team"
                    ),
                    None,
                )
                if c.id in rt.sessions
                else None,
            }
            for c in calls
            if c.status == "active"
        ],
        "team_members": [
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
            for m in members
        ],
        "routing_rules": [
            {"id": r.id, "topic": r.topic, "role": r.role, "team_member_id": r.team_member_id}
            for r in rules
        ],
        "knowledge_suggestions": [
            {
                "id": s.id,
                "call_id": s.call_id,
                "question": s.question,
                "answer": s.answer,
                "source_quote": s.source_quote,
                "status": s.status,
                "created_at": s.created_at.isoformat(),
            }
            for s in suggestions
        ],
        "features": [
            {"id": f.get("id"), "name": f.get("name"), "page": f.get("page")}
            for f in product_map.get("features", [])
        ],
        "integrations_mocked": rt.settings.mocked_services(),
    }


@router.post("/api/team/handoffs/{handoff_id}/assign")
async def assign_handoff_owner(
    handoff_id: str, body: AssignOwnerRequest, request: Request
) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        handoff = (
            await db_sess.execute(select(Handoff).where(col(Handoff.id) == handoff_id))
        ).scalar_one_or_none()
        if handoff is None:
            raise HTTPException(status_code=404, detail="Handoff not found")
        member = (
            await db_sess.execute(
                select(TeamMember).where(col(TeamMember.id) == body.team_member_id)
            )
        ).scalar_one_or_none()
        if member is None:
            raise HTTPException(status_code=404, detail="Team member not found")

        handoff.team_member_id = member.id
        handoff.person_name = member.name
        call_row = (
            await db_sess.execute(select(Call).where(col(Call.id) == handoff.call_id))
        ).scalar_one_or_none()
        if call_row is not None:
            call_row.owner_id = member.id
        await db_sess.commit()

    session = rt.sessions.get(handoff.call_id)
    if session is not None:
        session.state.owner = {
            "id": member.id,
            "name": member.name,
            "role": member.role,
            "email": member.email,
        }

    return {"ok": True, "handoff_id": handoff_id, "owner": member.name}


@router.post("/api/team/calls/{call_id}/command")
async def send_agent_command(
    call_id: str, body: AgentCommandRequest, request: Request
) -> dict[str, Any]:
    rt = _rt(request)
    session = rt.sessions.get(call_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Active call session not found")
    return await session.handle_human_command(body.command, body.payload)


@router.post("/api/team/knowledge-suggestions/{suggestion_id}/review")
async def review_knowledge_suggestion(
    suggestion_id: str, body: ReviewSuggestionRequest, request: Request
) -> dict[str, Any]:
    rt = _rt(request)
    if body.decision not in {"approved", "rejected"}:
        raise HTTPException(status_code=400, detail="Decision must be 'approved' or 'rejected'")

    async with rt.db.session() as db_sess:
        suggestion = (
            await db_sess.execute(
                select(KnowledgeSuggestion).where(col(KnowledgeSuggestion.id) == suggestion_id)
            )
        ).scalar_one_or_none()
        if suggestion is None:
            raise HTTPException(status_code=404, detail="Suggestion not found")

        if body.decision == "approved" and suggestion.status == "approved":
            # Already published: approving twice must not append a duplicate FAQ entry
            return {"ok": True, "id": suggestion_id, "status": "approved"}

        if body.edited_answer is not None:
            suggestion.answer = body.edited_answer.strip()
        if body.decision == "approved" and is_placeholder_answer(suggestion.answer):
            # Never publish an empty or "[Needs human review]" answer to the approved FAQ
            raise HTTPException(
                status_code=400,
                detail="Add a real answer (edited_answer) before approving this suggestion",
            )
        suggestion.status = body.decision
        suggestion.reviewed_at = datetime.now(UTC)

        if body.decision == "approved":
            active_map = (
                await db_sess.execute(
                    select(ProductMap)
                    .where(col(ProductMap.is_active).is_(True))
                    .order_by(desc(col(ProductMap.version)))
                    .limit(1)
                )
            ).scalar_one_or_none()
            if active_map is not None:
                updated_json = dict(active_map.map_json)
                faqs = list(updated_json.get("approved_faq") or [])
                faqs.append(
                    {
                        "q": suggestion.question,
                        "a": suggestion.answer,
                        "source": "human-approved",
                    }
                )
                updated_json["approved_faq"] = faqs
                active_map.is_active = False
                db_sess.add(
                    ProductMap(
                        product_id=active_map.product_id,
                        version=active_map.version + 1,
                        is_active=True,
                        map_json=updated_json,
                    )
                )
        await db_sess.commit()
    rt.invalidate_setup_cache()

    return {"ok": True, "id": suggestion_id, "status": body.decision}


@router.websocket("/ws/team")
async def team_websocket(websocket: WebSocket) -> None:
    rt: CallRuntimeManager = websocket.app.state.runtime
    await websocket.accept()
    rt.team_sockets.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        rt.team_sockets.discard(websocket)
    except Exception:
        rt.team_sockets.discard(websocket)
