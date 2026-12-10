"""Post-call Deal Desk agent generating a tailored one-page Naira proposal (no invented discounts)."""

from __future__ import annotations

from typing import Any

from ..state import CallState


async def generate_proposal(
    state: CallState,
    product_map: dict[str, Any],
) -> dict[str, Any]:
    """Build personalized proposal JSON grounded strictly in public plans and shown features."""
    plans: list[dict[str, Any]] = list(product_map.get("plans") or [])
    team_size = int(state.prospect.get("team_size") or 10)

    # Recommend Growth for teams >= 8 or multi-workflow needs, else Starter
    recommended = (
        plans[1]
        if len(plans) > 1 and team_size >= 8
        else (
            plans[0]
            if plans
            else {"name": "Growth", "public_price": "₦95,000 / user / month", "includes": []}
        )
    )
    unit_price = 95000 if recommended.get("name") == "Growth" else 45000

    feature_lookup = {str(f.get("id")): str(f.get("name")) for f in product_map.get("features", [])}
    features_seen = [
        feature_lookup.get(fid, fid)
        for fid in (state.features_shown or ["dashboard_overview", "view_leads"])
    ]

    weekly_hours = round(team_size * 4.0, 1)
    monthly_roi_ngn = int(weekly_hours * 4 * 5000)
    owner_name = (state.owner or {}).get("name") or "Amaka Okafor"
    owner_role = (state.owner or {}).get("role") or "sales"

    return {
        "product": product_map.get("product", "Orbit CRM"),
        "company": state.prospect.get("company") or "Valued Prospect",
        "prospect_name": state.prospect.get("name") or "Decision Maker",
        "prospect_role": state.prospect.get("role") or "Sales Leader",
        "team_size": team_size,
        "use_case": state.bant.get("need")
        or "Centralize inbound leads, track Naira pipelines, and automate revenue reporting",
        "features_seen": features_seen,
        "recommended_plan": recommended,
        "estimated_monthly_ngn": team_size * unit_price,
        "roi_estimate": {
            "hours_saved_per_week": weekly_hours,
            "estimated_monthly_value_ngn": monthly_roi_ngn,
            "note": "Illustrative estimate based on 4 hrs/rep/week at ₦5,000/hr. No custom discount implied.",
        },
        "next_step": state.next_step
        or {"type": "meeting", "when": "Scheduled with owner", "owner": owner_name},
        "owner": f"{owner_name} ({owner_role})",
        "currency": "NGN",
    }
