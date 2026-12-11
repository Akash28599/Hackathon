"""Post-call Deal Desk agent generating a tailored one-page Naira proposal (no invented discounts)."""

from __future__ import annotations

import re
from typing import Any

from ..state import CallState


def parse_plan_unit_price(plan: dict[str, Any], default: int = 95000) -> int:
    raw = str(plan.get("public_price", ""))
    match = re.search(r"[\d,]+", raw)
    if not match:
        return default
    digits = match.group(0).replace(",", "")
    return int(digits) if digits.isdigit() else default


async def generate_proposal(
    state: CallState,
    product_map: dict[str, Any],
) -> dict[str, Any]:
    """Build personalized proposal JSON grounded strictly in public plans and shown features.

    Never invents prospect facts: team size, role and use case are omitted when the prospect
    did not tell us, and so are the seat-based price and ROI estimate that depend on team size.
    """
    plans: list[dict[str, Any]] = list(product_map.get("plans") or [])
    try:
        team_size: int | None = int(state.prospect.get("team_size") or 0) or None
    except (TypeError, ValueError):
        team_size = None

    # Recommend Growth for teams >= 8, else Starter (entry plan when team size is unknown)
    recommended = (
        plans[1]
        if len(plans) > 1 and team_size is not None and team_size >= 8
        else (
            plans[0]
            if plans
            else {"name": "Growth", "public_price": "₦95,000 / user / month", "includes": []}
        )
    )
    fallback_unit = 95000 if "growth" in str(recommended.get("name", "")).lower() else 45000
    unit_price = parse_plan_unit_price(recommended, default=fallback_unit)

    feature_lookup = {str(f.get("id")): str(f.get("name")) for f in product_map.get("features", [])}
    features_seen = [feature_lookup.get(fid, fid) for fid in state.features_shown]

    owner_name = (state.owner or {}).get("name") or "Amaka Okafor"
    owner_role = (state.owner or {}).get("role") or "sales"

    proposal: dict[str, Any] = {
        "product": product_map.get("product", "Orbit CRM"),
        "company": state.prospect.get("company") or "Valued Prospect",
        "prospect_name": state.prospect.get("name") or "Decision Maker",
        "features_seen": features_seen,
        "recommended_plan": recommended,
        "next_step": state.next_step,
        "owner": f"{owner_name} ({owner_role})"
        if state.owner or state.handoffs or state.next_step
        else "Unassigned",
        "currency": "NGN",
    }
    # Only facts the prospect actually gave us; unknown fields are left out.
    role = str(state.prospect.get("role") or "").strip()
    if role:
        proposal["prospect_role"] = role
    use_case = str(state.bant.get("need") or "").strip()
    if use_case:
        proposal["use_case"] = use_case
    if team_size is not None:
        weekly_hours = round(team_size * 4.0, 1)
        time_savings_ngn = int(weekly_hours * 4 * 5000)
        leads_per_month = max(40, team_size * 10)
        leaking_recovery_ngn = int(leads_per_month * 0.20 * 0.25 * 250000)
        proposal["team_size"] = team_size
        proposal["estimated_monthly_ngn"] = team_size * unit_price
        proposal["roi_estimate"] = {
            "hours_saved_per_week": weekly_hours,
            "revenue_leaking_recovered_ngn": leaking_recovery_ngn,
            "estimated_monthly_value_ngn": time_savings_ngn + leaking_recovery_ngn,
            "note": (
                "Estimate only — combines 4 hrs/rep/week at ₦5,000/hr plus conservative 25% recovery "
                "on unfollowed monthly leads. No custom discount implied."
            ),
        }
    return proposal
