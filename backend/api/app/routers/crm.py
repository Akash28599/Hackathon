"""Orbit CRM PostgreSQL REST endpoints for persistent Leads, Deals, Summary, and Reset."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import AliasChoices, BaseModel, Field
from sqlmodel import col, desc, select

from app.models import CrmDeal, CrmLead
from app.runtime import CallRuntimeManager
from app.seed import reset_crm_seed_data

router = APIRouter(prefix="/api/crm", tags=["crm"])

STAGE_ORDER = ["Discovery", "Proposal", "Negotiation", "Closed Won"]
STAGE_PROB: dict[str, int] = {
    "Discovery": 35,
    "Proposal": 60,
    "Negotiation": 80,
    "Closed Won": 100,
}


class CreateLeadRequest(BaseModel):
    name: str = Field(default="New Prospect", min_length=1)
    company: str = Field(default="Lagos Enterprise")
    email: str = Field(default="")
    phone: str = Field(default="")
    region: str = Field(default="Lagos")
    source: str = Field(default="Live Demo")
    stage: str = Field(default="New")
    value_ngn: int = Field(
        default=2400000,
        ge=0,
        validation_alias=AliasChoices("value_ngn", "valueNgn"),
    )
    owner: str = Field(default="Amaka Okafor")
    notes: str = Field(default="")


class UpdateLeadRequest(BaseModel):
    stage: str | None = None
    owner: str | None = None
    region: str | None = None
    notes: str | None = None
    value_ngn: int | None = Field(
        default=None,
        ge=0,
        validation_alias=AliasChoices("value_ngn", "valueNgn"),
    )


class CreateDealRequest(BaseModel):
    title: str = Field(default="New Lagos Pipeline Deal", min_length=1)
    company: str = Field(default="Victoria Island Holdings")
    stage: str = Field(default="Discovery")
    value_ngn: int = Field(
        default=5500000,
        ge=0,
        validation_alias=AliasChoices("value_ngn", "valueNgn"),
    )
    owner: str = Field(default="Amaka Okafor")
    region: str = Field(default="Lagos")
    notes: str = Field(default="")
    lead_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("lead_id", "leadId"),
    )


class UpdateDealRequest(BaseModel):
    action: str | None = None
    stage: str | None = None
    owner: str | None = None
    region: str | None = None
    notes: str | None = None
    value_ngn: int | None = Field(
        default=None,
        ge=0,
        validation_alias=AliasChoices("value_ngn", "valueNgn"),
    )


def _rt(request: Request) -> CallRuntimeManager:
    return request.app.state.runtime  # type: ignore[no-any-return]


def _serialize_lead(lead: CrmLead) -> dict[str, Any]:
    return {
        "id": lead.id,
        "name": lead.name,
        "company": lead.company,
        "email": lead.email,
        "phone": lead.phone,
        "region": lead.region,
        "source": lead.source,
        "stage": lead.stage,
        "valueNgn": lead.value_ngn,
        "owner": lead.owner,
        "notes": lead.notes,
        "createdAt": lead.created_at.isoformat(),
    }


def _serialize_deal(deal: CrmDeal) -> dict[str, Any]:
    return {
        "id": deal.id,
        "title": deal.title,
        "company": deal.company,
        "stage": deal.stage,
        "valueNgn": deal.value_ngn,
        "owner": deal.owner,
        "probability": deal.probability,
        "region": deal.region,
        "notes": deal.notes,
        "leadId": deal.lead_id,
        "createdAt": deal.created_at.isoformat(),
    }


@router.get("/leads")
async def list_crm_leads(
    request: Request,
    stage: str | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        rows = (
            (await db_sess.execute(select(CrmLead).order_by(desc(col(CrmLead.created_at)))))
            .scalars()
            .all()
        )
    filtered = rows
    if stage and stage.lower() != "all":
        filtered = [r for r in filtered if r.stage.lower() == stage.lower()]
    if search:
        q = search.lower().strip()
        filtered = [
            r
            for r in filtered
            if q in r.name.lower() or q in r.company.lower() or q in r.email.lower()
        ]
    return {"leads": [_serialize_lead(r) for r in filtered], "persisted": "postgresql"}


@router.post("/leads", status_code=201)
async def create_crm_lead(body: CreateLeadRequest, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    clean_name = body.name.strip() or "New Prospect"
    clean_company = body.company.strip() or "Lagos Enterprise Ltd"
    clean_email = body.email.strip()
    if not clean_email:
        slug = "".join(ch for ch in clean_name.lower() if ch.isalnum()) or "contact"
        comp_slug = "".join(ch for ch in clean_company.lower() if ch.isalnum())[:12] or "orbit"
        clean_email = f"{slug}@{comp_slug}.example"

    lead = CrmLead(
        name=clean_name,
        company=clean_company,
        email=clean_email,
        phone=body.phone.strip(),
        region=body.region.strip() or "Lagos",
        source=body.source.strip() or "Live Demo",
        stage=body.stage if body.stage in {"New", "Contacted", "Qualified", "Converted"} else "New",
        value_ngn=body.value_ngn,
        owner=body.owner.strip() or "Amaka Okafor",
        notes=body.notes.strip(),
    )
    async with rt.db.session() as db_sess:
        db_sess.add(lead)
        await db_sess.commit()
        await db_sess.refresh(lead)
    return {"lead": _serialize_lead(lead), "persisted": "postgresql"}


@router.patch("/leads/{lead_id}")
async def update_crm_lead(
    lead_id: str, body: UpdateLeadRequest, request: Request
) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        lead = (
            await db_sess.execute(select(CrmLead).where(col(CrmLead.id) == lead_id))
        ).scalar_one_or_none()
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        if body.stage is not None:
            lead.stage = body.stage
        if body.owner is not None:
            lead.owner = body.owner
        if body.region is not None:
            lead.region = body.region
        if body.notes is not None:
            lead.notes = body.notes
        if body.value_ngn is not None:
            lead.value_ngn = body.value_ngn
        lead.updated_at = datetime.now(UTC)
        await db_sess.commit()
        await db_sess.refresh(lead)
    return {"lead": _serialize_lead(lead), "persisted": "postgresql"}


@router.post("/leads/{lead_id}/convert", status_code=201)
async def convert_lead_to_deal(lead_id: str, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        lead = (
            await db_sess.execute(select(CrmLead).where(col(CrmLead.id) == lead_id))
        ).scalar_one_or_none()
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        lead.stage = "Converted"
        lead.updated_at = datetime.now(UTC)
        deal = CrmDeal(
            title=f"{lead.company} Rollout",
            company=lead.company,
            stage="Discovery",
            value_ngn=max(lead.value_ngn, 1500000),
            owner=lead.owner or "Amaka Okafor",
            probability=35,
            region=lead.region or "Lagos",
            notes=f"Converted from lead {lead.name} ({lead.email}). {lead.notes}".strip(),
            lead_id=lead.id,
        )
        db_sess.add(deal)
        await db_sess.commit()
        await db_sess.refresh(lead)
        await db_sess.refresh(deal)
    return {
        "lead": _serialize_lead(lead),
        "deal": _serialize_deal(deal),
        "persisted": "postgresql",
    }


@router.delete("/leads/{lead_id}")
async def delete_crm_lead(lead_id: str, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        lead = (
            await db_sess.execute(select(CrmLead).where(col(CrmLead.id) == lead_id))
        ).scalar_one_or_none()
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        await db_sess.delete(lead)
        await db_sess.commit()
    return {"ok": True, "deleted_id": lead_id}


@router.get("/deals")
async def list_crm_deals(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        rows = (
            (await db_sess.execute(select(CrmDeal).order_by(desc(col(CrmDeal.created_at)))))
            .scalars()
            .all()
        )
    return {"deals": [_serialize_deal(r) for r in rows], "persisted": "postgresql"}


@router.post("/deals", status_code=201)
async def create_crm_deal(body: CreateDealRequest, request: Request) -> dict[str, Any]:
    rt = _rt(request)
    stage = body.stage if body.stage in STAGE_PROB else "Discovery"
    deal = CrmDeal(
        title=body.title.strip() or "New Lagos Pipeline Deal",
        company=body.company.strip() or "Victoria Island Holdings",
        stage=stage,
        value_ngn=body.value_ngn,
        owner=body.owner.strip() or "Amaka Okafor",
        probability=STAGE_PROB[stage],
        region=body.region.strip() or "Lagos",
        notes=body.notes.strip(),
        lead_id=body.lead_id,
    )
    async with rt.db.session() as db_sess:
        db_sess.add(deal)
        await db_sess.commit()
        await db_sess.refresh(deal)
    return {"deal": _serialize_deal(deal), "persisted": "postgresql"}


@router.patch("/deals/{deal_id}")
async def update_crm_deal(
    deal_id: str, body: UpdateDealRequest, request: Request
) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        deal = (
            await db_sess.execute(select(CrmDeal).where(col(CrmDeal.id) == deal_id))
        ).scalar_one_or_none()
        if deal is None:
            raise HTTPException(status_code=404, detail="Deal not found")

        if body.action == "advance":
            idx = STAGE_ORDER.index(deal.stage) if deal.stage in STAGE_ORDER else 0
            next_stage = STAGE_ORDER[min(len(STAGE_ORDER) - 1, idx + 1)]
            deal.stage = next_stage
            deal.probability = STAGE_PROB[next_stage]
        elif body.stage and body.stage in STAGE_PROB:
            deal.stage = body.stage
            deal.probability = STAGE_PROB[body.stage]

        if body.owner is not None:
            deal.owner = body.owner
        if body.region is not None:
            deal.region = body.region
        if body.notes is not None:
            deal.notes = body.notes
        if body.value_ngn is not None:
            deal.value_ngn = body.value_ngn
        deal.updated_at = datetime.now(UTC)
        await db_sess.commit()
        await db_sess.refresh(deal)
    return {"deal": _serialize_deal(deal), "persisted": "postgresql"}


@router.get("/summary")
async def crm_summary(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    async with rt.db.session() as db_sess:
        leads = (await db_sess.execute(select(CrmLead))).scalars().all()
        deals = (await db_sess.execute(select(CrmDeal))).scalars().all()

    total_pipeline = sum(d.value_ngn for d in deals)
    closed_won = sum(d.value_ngn for d in deals if d.stage == "Closed Won")
    weighted_forecast = sum(int(d.value_ngn * (d.probability / 100.0)) for d in deals)
    qualified_count = sum(1 for lead in leads if lead.stage in {"Qualified", "Converted"})
    conversion_pct = round((qualified_count / len(leads)) * 100, 1) if leads else 0.0

    stage_breakdown = [
        {
            "stage": s,
            "count": sum(1 for d in deals if d.stage == s),
            "valueNgn": sum(d.value_ngn for d in deals if d.stage == s),
        }
        for s in STAGE_ORDER
    ]

    region_totals: dict[str, int] = {
        "Lagos Mainland & Island": 0,
        "Abuja FCT Enterprise": 0,
        "Port Harcourt & Kano": 0,
    }
    for d in deals:
        reg = (d.region or "Lagos").lower()
        if "abuja" in reg or "fct" in reg:
            region_totals["Abuja FCT Enterprise"] += d.value_ngn
        elif "port" in reg or "kano" in reg or "east" in reg:
            region_totals["Port Harcourt & Kano"] += d.value_ngn
        else:
            region_totals["Lagos Mainland & Island"] += d.value_ngn

    grand_region = max(1, sum(region_totals.values()))
    region_breakdown = [
        {
            "id": "lagos" if "Lagos" in label else ("abuja" if "Abuja" in label else "ph"),
            "branch": label,
            "valueNgn": val,
            "sharePct": round((val / grand_region) * 100),
        }
        for label, val in region_totals.items()
    ]

    dec_m = max(25, round(total_pipeline / 1_000_000))
    monthly_forecast = [
        {"month": "Jul", "valueM": max(18, dec_m - 22)},
        {"month": "Aug", "valueM": max(24, dec_m - 17)},
        {"month": "Sep", "valueM": max(31, dec_m - 12)},
        {"month": "Oct", "valueM": max(36, dec_m - 8)},
        {"month": "Nov", "valueM": max(42, dec_m - 4)},
        {"month": "Dec", "valueM": dec_m},
    ]

    return {
        "persisted": "postgresql",
        "metrics": {
            "totalPipelineNgn": total_pipeline,
            "closedWonNgn": closed_won,
            "weightedForecastNgn": weighted_forecast,
            "leadsCount": len(leads),
            "dealsCount": len(deals),
            "qualifiedLeadsCount": qualified_count,
            "conversionRatePct": conversion_pct,
        },
        "stageBreakdown": stage_breakdown,
        "regionBreakdown": region_breakdown,
        "monthlyForecast": monthly_forecast,
    }


@router.post("/reset")
async def reset_crm(request: Request) -> dict[str, Any]:
    rt = _rt(request)
    expected = rt.agent_config.demo_reset_token.get_secret_value().strip()
    supplied = (request.headers.get("x-demo-reset-token") or "").strip()
    if expected and supplied and supplied != expected:
        raise HTTPException(status_code=403, detail="Invalid reset token")

    async with rt.db.session() as db_sess:
        leads_count, deals_count = await reset_crm_seed_data(db_sess)
        await db_sess.commit()

    return {
        "ok": True,
        "reset": True,
        "persisted": "postgresql",
        "leads_count": leads_count,
        "deals_count": deals_count,
    }
