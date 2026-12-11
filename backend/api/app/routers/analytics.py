"""Analytics dashboard, call report, and printable/PDF proposal endpoints."""

from __future__ import annotations

import html as html_lib
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlmodel import col, desc, select

from app.auth import require_admin
from app.models import (
    Call,
    CallEvent,
    Handoff,
    Objection,
    Proposal,
    Report,
    TranscriptTurn,
    UsageCost,
)
from app.runtime import CallRuntimeManager

router = APIRouter(tags=["analytics"])


def _rt(request: Request) -> CallRuntimeManager:
    return request.app.state.runtime  # type: ignore[no-any-return]


@router.get("/api/analytics", dependencies=[Depends(require_admin)])
async def get_analytics_overview(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        calls = (
            (await db_sess.execute(select(Call).order_by(desc(col(Call.started_at))).limit(500)))
            .scalars()
            .all()
        )
        handoffs = (await db_sess.execute(select(Handoff))).scalars().all()
        costs = (await db_sess.execute(select(UsageCost))).scalars().all()
        turns = (await db_sess.execute(select(TranscriptTurn))).scalars().all()
        demo_events = (
            (
                await db_sess.execute(
                    select(CallEvent)
                    .where(col(CallEvent.event_type) == "skill.executed")
                    .order_by(col(CallEvent.ts))
                )
            )
            .scalars()
            .all()
        )

    total_demos = len(calls)
    after_hours = sum(1 for c in calls if c.is_after_hours)
    next_steps = sum(1 for c in calls if c.next_step_json)
    avg_intent = round(sum(c.intent_score for c in calls) / total_demos, 1) if total_demos else 0.0

    # Measure only real turn latencies (greetings have None / omitted latency_ms).
    latencies = [
        float(t.latency_ms)
        for t in turns
        if t.latency_ms is not None and t.latency_ms > 0 and t.role != "interpreter"
    ]
    avg_latency_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    first_demo_by_call: dict[str, Any] = {}
    for ev in demo_events:
        if ev.call_id not in first_demo_by_call:
            first_demo_by_call[ev.call_id] = ev.ts
    time_to_demo_samples = [
        max(0.1, (first_demo_by_call[c.id] - c.started_at).total_seconds())
        for c in calls
        if c.id in first_demo_by_call and first_demo_by_call[c.id] >= c.started_at
    ]
    time_to_demo_seconds = (
        round(sum(time_to_demo_samples) / len(time_to_demo_samples), 1)
        if time_to_demo_samples
        else None
    )

    total_cost_usd = round(sum(float(c.estimated_cost_usd) for c in costs), 5)
    avg_cost_usd = round(total_cost_usd / total_demos, 5) if total_demos else 0.0
    rate_limit_hits = sum(1 for c in costs if c.rate_limited)
    fallbacks = sum(1 for c in costs if c.fallback_from)

    durations_min = [
        max(1.0, (c.ended_at - c.started_at).total_seconds() / 60.0)
        for c in calls
        if c.ended_at is not None
    ]
    avg_duration_min = round(sum(durations_min) / len(durations_min), 1) if durations_min else 0.0

    return {
        "metrics": {
            "total_demos": total_demos,
            "after_hours_demos": after_hours,
            "next_steps_secured": next_steps,
            "handoffs_count": len(handoffs),
            "avg_intent_score": avg_intent,
            "avg_duration_minutes": avg_duration_min,
            "avg_first_word_latency_ms": avg_latency_ms,
            "total_cost_usd": total_cost_usd,
            "avg_cost_per_call_usd": avg_cost_usd,
            "rate_limit_hits": rate_limit_hits,
            "fallbacks_count": fallbacks,
            "time_to_demo_seconds": time_to_demo_seconds,
        },
        "calls": [
            {
                "id": c.id,
                "prospect_name": c.prospect_name or "Prospect",
                "prospect_company": c.prospect_company or "Demo Session",
                "language": c.language,
                "status": c.status,
                "intent_score": c.intent_score,
                "is_after_hours": c.is_after_hours,
                "next_step": c.next_step_json,
                "features_shown": c.features_shown_json,
                "started_at": c.started_at.isoformat(),
                "ended_at": c.ended_at.isoformat() if c.ended_at else None,
            }
            for c in calls
        ],
    }


@router.get("/api/analytics/{call_id}", dependencies=[Depends(require_admin)])
async def get_call_analytics(call_id: str, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        call_row = (
            await db_sess.execute(select(Call).where(col(Call.id) == call_id))
        ).scalar_one_or_none()
        if call_row is None:
            raise HTTPException(status_code=404, detail="Call not found")
        report = (
            await db_sess.execute(select(Report).where(col(Report.call_id) == call_id))
        ).scalar_one_or_none()
        proposal = (
            await db_sess.execute(select(Proposal).where(col(Proposal.call_id) == call_id))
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
        objections = (
            (await db_sess.execute(select(Objection).where(col(Objection.call_id) == call_id)))
            .scalars()
            .all()
        )
        costs = (
            (await db_sess.execute(select(UsageCost).where(col(UsageCost.call_id) == call_id)))
            .scalars()
            .all()
        )

    latencies = [float(t.latency_ms) for t in turns if t.latency_ms is not None]
    return {
        "call": {
            "id": call_row.id,
            "prospect_name": call_row.prospect_name,
            "prospect_company": call_row.prospect_company,
            "prospect_role": call_row.prospect_role,
            "team_size": call_row.team_size,
            "language": call_row.language,
            "status": call_row.status,
            "intent_score": call_row.intent_score,
            "is_after_hours": call_row.is_after_hours,
            "started_at": call_row.started_at.isoformat(),
            "ended_at": call_row.ended_at.isoformat() if call_row.ended_at else None,
        },
        "report": report.report_json if report else None,
        "proposal": proposal.proposal_json if proposal else None,
        "transcript": [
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
        "timeline": [
            {"id": e.id, "type": e.event_type, "data": e.data_json, "ts": e.ts.isoformat()}
            for e in events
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
        "objections": [
            {"type": o.objection_type, "text": o.text, "resolved": o.resolved} for o in objections
        ],
        "quality": {
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
            "total_cost_usd": round(sum(float(c.estimated_cost_usd) for c in costs), 5),
            "usage": [
                {
                    "provider": c.provider,
                    "model": c.model,
                    "prompt_tokens": c.prompt_tokens,
                    "completion_tokens": c.completion_tokens,
                    "estimated_cost_usd": c.estimated_cost_usd,
                }
                for c in costs
            ],
        },
    }


@router.get("/api/proposals/{call_id}")
async def get_proposal(call_id: str, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        prop = (
            await db_sess.execute(select(Proposal).where(col(Proposal.call_id) == call_id))
        ).scalar_one_or_none()
        if prop is None:
            raise HTTPException(status_code=404, detail="Proposal not found")
    return {"call_id": call_id, "proposal": prop.proposal_json}


@router.get("/api/proposals/{call_id}/pdf")
async def export_proposal_pdf(call_id: str, request: Request) -> Response:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        prop = (
            await db_sess.execute(select(Proposal).where(col(Proposal.call_id) == call_id))
        ).scalar_one_or_none()
        if prop is None:
            raise HTTPException(status_code=404, detail="Proposal not found")

    data = prop.proposal_json or {}

    def esc(value: Any) -> str:
        return html_lib.escape(str(value)) if value not in (None, "") else ""

    features_html = "".join(f"<li>{esc(f)}</li>" for f in data.get("features_seen", []))
    plan = data.get("recommended_plan") or {}
    roi = data.get("roi_estimate") or {}
    # Deal Desk omits facts the prospect never gave (role, team size, use case, ROI)
    prepared_for = f"Prepared for <strong>{esc(data.get('prospect_name'))}</strong>"
    if data.get("prospect_role"):
        prepared_for += f" ({esc(data.get('prospect_role'))})"
    if data.get("team_size"):
        prepared_for += f" · Team size: {esc(data.get('team_size'))}"
    use_case_html = (
        f'<div class="box"><h3>Use Case</h3><p>{esc(data.get("use_case"))}</p></div>'
        if data.get("use_case")
        else ""
    )
    roi_html = (
        f"<p>Estimated monthly value (ROI): ₦{int(roi.get('estimated_monthly_value_ngn') or 0):,}"
        f" ({esc(roi.get('note'))})</p>"
        if roi
        else ""
    )
    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Orbit CRM Proposal</title>
<style>body{{font-family:Arial,sans-serif;margin:40px;color:#111}}h1{{color:#6d28d9}}.box{{border:1px solid #ddd;border-radius:8px;padding:16px;margin:16px 0}}</style>
</head><body>
<h1>{esc(data.get("product") or "Orbit CRM")} — Tailored Proposal for {esc(data.get("company"))}</h1>
<p>{prepared_for}</p>
{use_case_html}
<div class="box"><h3>Features Demonstrated</h3><ul>{features_html}</ul></div>
<div class="box"><h3>Recommended Public Plan: {esc(plan.get("name"))}</h3><p>{esc(plan.get("public_price"))}</p>
{roi_html}</div>
<div class="box"><h3>Next Step & Owner</h3><p>Owner: {esc(data.get("owner"))}</p></div>
</body></html>"""

    try:
        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.set_content(html)
            pdf_bytes = await page.pdf(format="A4", print_background=True)
            await browser.close()
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="metamate-proposal-{call_id[:8]}.pdf"'
            },
        )
    except Exception:
        return Response(content=html, media_type="text/html")
