"""Fictional Orbit CRM demo product map, team roster, and seed helpers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, delete, desc, select

from app.models import (
    Call,
    CallEvent,
    CrmDeal,
    CrmLead,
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

ORBIT_PRODUCT_MAP: dict[str, Any] = {
    "product": "Orbit CRM",
    "summary": (
        "Orbit CRM is a fast, Nigeria-ready sales CRM built for growing B2B teams to "
        "capture leads, run deal pipelines in Naira (₦), and forecast revenue."
    ),
    "pages": [
        {
            "path": "/dashboard",
            "title": "Dashboard",
            "purpose": "Executive overview of monthly revenue in ₦, pipeline velocity, and team activity",
        },
        {
            "path": "/leads",
            "title": "Leads",
            "purpose": "Capture, qualify, filter, and assign inbound sales leads",
        },
        {
            "path": "/deals",
            "title": "Deals Pipeline",
            "purpose": "Visual Kanban pipeline tracking deals from Discovery to Closed Won",
        },
        {
            "path": "/reports",
            "title": "Reports",
            "purpose": "Revenue forecasting, conversion funnel, and CSV report export",
        },
        {
            "path": "/settings",
            "title": "Settings",
            "purpose": "Workspace configuration, team roles, and guarded billing settings",
        },
    ],
    "features": [
        {
            "id": "dashboard_overview",
            "name": "Revenue Dashboard",
            "page": "/dashboard",
            "description": "Live pipeline KPIs in Naira (₦), conversion trends, and rep leaderboard.",
            "benefit": "See weekly revenue health in seconds without spreadsheet chasing.",
            "personas": ["founder", "sales manager", "vp sales"],
            "steps": [
                {
                    "action": "click",
                    "target": {"testid": "nav-dashboard"},
                    "expect_path": "/dashboard",
                    "say": "Opening the Orbit CRM revenue dashboard",
                }
            ],
            "safe": True,
        },
        {
            "id": "view_leads",
            "name": "Lead Capture & Qualification",
            "page": "/leads",
            "description": "Searchable lead directory with source tracking, status tags, and value in ₦.",
            "benefit": "Never lose a WhatsApp, web, or referral lead across spreadsheets.",
            "personas": ["sales manager", "founder", "sdr"],
            "steps": [
                {
                    "action": "click",
                    "target": {"testid": "nav-leads"},
                    "expect_path": "/leads",
                    "say": "Opening the Leads workspace",
                }
            ],
            "safe": True,
        },
        {
            "id": "add_lead",
            "name": "Add a New Lead",
            "page": "/leads",
            "description": "Create a qualified prospect record with company, email, and estimated deal value.",
            "benefit": "Onboard new inbound prospects in under 15 seconds with automatic assignment.",
            "personas": ["sales rep", "sales manager", "founder"],
            "steps": [
                {
                    "action": "click",
                    "target": {"testid": "nav-leads"},
                    "expect_path": "/leads",
                    "say": "Navigating to Leads",
                },
                {
                    "action": "click",
                    "target": {"testid": "new-lead-btn"},
                    "say": "Opening the New Lead modal",
                },
                {
                    "action": "fill",
                    "target": {"testid": "lead-name-input"},
                    "value": "Kunle Adewale",
                    "say": "Entering prospect contact name",
                },
                {
                    "action": "fill",
                    "target": {"testid": "lead-company-input"},
                    "value": "Eko Express Ltd",
                    "say": "Adding company name",
                },
                {
                    "action": "fill",
                    "target": {"testid": "lead-email-input"},
                    "value": "kunle@ekoexpress.example",
                    "say": "Adding work email",
                },
                {
                    "action": "fill",
                    "target": {"testid": "lead-value-input"},
                    "value": "2400000",
                    "say": "Setting estimated value in Naira",
                },
                {
                    "action": "click",
                    "target": {"testid": "lead-save-btn"},
                    "say": "Saving the new lead into the pipeline",
                },
            ],
            "safe": True,
        },
        {
            "id": "deals_pipeline",
            "name": "Kanban Deals Pipeline",
            "page": "/deals",
            "description": "Visual multi-stage deal board across Discovery, Proposal, Negotiation, and Won.",
            "benefit": "Spot stalled deals early and keep every account executive aligned.",
            "personas": ["sales manager", "account executive", "founder"],
            "steps": [
                {
                    "action": "click",
                    "target": {"testid": "nav-deals"},
                    "expect_path": "/deals",
                    "say": "Opening the Kanban Deals pipeline",
                }
            ],
            "safe": True,
        },
        {
            "id": "create_deal",
            "name": "Create a New Deal",
            "page": "/deals",
            "description": "Add a new sales opportunity directly into Discovery on the Deals pipeline.",
            "benefit": "Capture active deals in one click with Naira value and default probability.",
            "personas": ["account executive", "sales manager", "founder"],
            "steps": [
                {
                    "action": "click",
                    "target": {"testid": "nav-deals"},
                    "expect_path": "/deals",
                    "say": "Opening the Deals pipeline",
                },
                {
                    "action": "click",
                    "target": {"testid": "new-deal-btn"},
                    "say": "Opening the New Deal modal",
                },
                {
                    "action": "fill",
                    "target": {"testid": "deal-title-input"},
                    "value": "Ikoyi Tech Fleet Expansion",
                    "say": "Entering the deal title",
                },
                {
                    "action": "fill",
                    "target": {"testid": "deal-company-input"},
                    "value": "Ikoyi Logistics Ltd",
                    "say": "Entering the company name",
                },
                {
                    "action": "fill",
                    "target": {"testid": "deal-value-input"},
                    "value": "6800000",
                    "say": "Setting the deal value in Naira",
                },
                {
                    "action": "click",
                    "target": {"testid": "deal-save-btn"},
                    "say": "Saving the new deal to the pipeline database",
                },
            ],
            "safe": True,
        },
        {
            "id": "advance_deal",
            "name": "Advance Deal Stage",
            "page": "/deals",
            "description": "Move an active deal forward to the next pipeline stage and update forecast.",
            "benefit": "Keep revenue forecasts up to date with one click after each call.",
            "personas": ["account executive", "sales manager"],
            "steps": [
                {
                    "action": "click",
                    "target": {"testid": "nav-deals"},
                    "expect_path": "/deals",
                    "say": "Opening Deals Pipeline",
                },
                {
                    "action": "click",
                    "target": {"testid": "deal-advance-btn"},
                    "say": "Advancing the top deal to the next stage",
                },
            ],
            "safe": True,
        },
        {
            "id": "revenue_reports",
            "name": "Revenue & Conversion Reports",
            "page": "/reports",
            "description": "Monthly Naira revenue forecasts, conversion funnel analytics, and CSV export.",
            "benefit": "Give leadership instant board-ready metrics without manual weekly reporting.",
            "personas": ["founder", "vp sales", "operations"],
            "steps": [
                {
                    "action": "click",
                    "target": {"testid": "nav-reports"},
                    "expect_path": "/reports",
                    "say": "Opening Revenue Reports",
                }
            ],
            "safe": True,
        },
        {
            "id": "workspace_settings",
            "name": "Workspace Settings",
            "page": "/settings",
            "description": (
                "Workspace defaults such as currency (Naira, NGN) and timezone (Africa/Lagos). "
                "Billing, payment and workspace reset controls are on this page but locked "
                "during AI-led demos."
            ),
            "benefit": "Admins set currency and timezone once for the whole team.",
            "personas": ["founder", "operations", "admin"],
            "steps": [
                {
                    "action": "click",
                    "target": {"testid": "nav-settings"},
                    "expect_path": "/settings",
                    "say": "Opening Workspace Settings",
                }
            ],
            "safe": True,
        },
    ],
    "plans": [
        {
            "name": "Starter",
            "public_price": "₦45,000 / user / month",
            "includes": [
                "Up to 2,500 active leads",
                "Visual Kanban Deals pipeline",
                "NGN (₦) & USD multi-currency tracking",
                "Email support during WAT business hours",
            ],
        },
        {
            "name": "Growth",
            "public_price": "₦95,000 / user / month",
            "includes": [
                "Unlimited leads and custom deal stages",
                "Automated revenue & conversion forecasting",
                "Slack + Google Calendar handoff alerts",
                "Role-based permissions and audit logs",
            ],
        },
        {
            "name": "Enterprise",
            "public_price": "Custom annual billing (talk to Sales)",
            "includes": [
                "Dedicated Nigerian onboarding manager",
                "SSO / SAML and custom ERP/Paystack webhooks",
                "Custom SLA & security review",
            ],
        },
    ],
    "approved_faq": [
        {
            "q": "Does Orbit CRM support Nigerian Naira (NGN) and multi-currency pipelines?",
            "a": "Yes. Orbit CRM uses Naira (₦) as the default currency and supports multi-currency deal tracking on all plans.",
            "source": "human-approved",
        },
        {
            "q": "How long does onboarding take for a 10 to 30 person team?",
            "a": "Standard CSV import and team workspace setup typically finishes within 48 hours on Growth.",
            "source": "human-approved",
        },
        {
            "q": "Does Orbit CRM integrate with Slack and Google Calendar?",
            "a": "Yes. Growth and Enterprise include native Slack alerts and Google Calendar scheduling.",
            "source": "human-approved",
        },
        {
            "q": "Can we export reports for leadership?",
            "a": "Yes. You can export filtered pipeline and revenue metrics as CSV directly from the Reports page.",
            "source": "human-approved",
        },
    ],
    "objections": [
        {
            "type": "price",
            "approved_answer": (
                "Starter is ₦45,000 per user monthly and teams typically recover 4+ hours per rep "
                "each week from eliminated spreadsheet updates. I can show an estimate for your team size."
            ),
        },
        {
            "type": "switching",
            "approved_answer": (
                "You can import existing leads from CSV in minutes without disrupting ongoing deals, "
                "and our Operations team assists Growth and Enterprise migrations."
            ),
        },
    ],
}


SEED_CRM_LEADS: list[dict[str, Any]] = [
    {
        "id": "lead-1",
        "name": "Toluwanimi Bankole",
        "company": "Lagos Logistics Hub",
        "email": "tolu@lagoslogistics.example",
        "phone": "+234 803 000 1101",
        "region": "Lagos",
        "source": "Website Demo",
        "stage": "Qualified",
        "value_ngn": 4800000,
        "owner": "Joy",
        "notes": "Requested 14-seat Naira fleet CRM rollout this quarter.",
    },
    {
        "id": "lead-2",
        "name": "Ibrahim Danjuma",
        "company": "Abuja FinServe Ltd",
        "email": "ibrahim@abujafinserve.example",
        "phone": "+234 809 000 2202",
        "region": "Abuja",
        "source": "LinkedIn",
        "stage": "New",
        "value_ngn": 7200000,
        "owner": "Amaka Okafor",
        "notes": "Evaluating enterprise security & multi-branch pipeline approvals.",
    },
    {
        "id": "lead-3",
        "name": "Ngozi Nwosu",
        "company": "Enugu Retail Group",
        "email": "ngozi@enuguretail.example",
        "phone": "+234 802 000 3303",
        "region": "Port Harcourt & East",
        "source": "Referral",
        "stage": "Contacted",
        "value_ngn": 3100000,
        "owner": "Mrunali",
        "notes": "Campaign tracking across 6 regional retail outlets.",
    },
    {
        "id": "lead-4",
        "name": "Amina Musa",
        "company": "Zaria AgroTech",
        "email": "amina@zariaagrotech.example",
        "phone": "+234 805 000 4404",
        "region": "Abuja & Kano",
        "source": "WhatsApp Inbound",
        "stage": "Qualified",
        "value_ngn": 5400000,
        "owner": "Veera",
        "notes": "Needs ERP & inventory webhook integration spec with BA.",
    },
]

SEED_CRM_DEALS: list[dict[str, Any]] = [
    {
        "id": "deal-1",
        "title": "KongaPay Enterprise Rollout (25 seats)",
        "company": "KongaPay Solutions",
        "stage": "Discovery",
        "value_ngn": 14250000,
        "owner": "Joy",
        "probability": 35,
        "region": "Lagos",
        "notes": "Executive sponsor discovery scheduled this week.",
    },
    {
        "id": "deal-2",
        "title": "Port Harcourt Energy Field CRM",
        "company": "Port Harcourt Energy",
        "stage": "Proposal",
        "value_ngn": 18500000,
        "owner": "Veera",
        "probability": 60,
        "region": "Port Harcourt & Kano",
        "notes": "Growth + BA custom API proposal delivered.",
    },
    {
        "id": "deal-3",
        "title": "Lagos Logistics Fleet Expansion",
        "company": "Lagos Logistics Hub",
        "stage": "Negotiation",
        "value_ngn": 9600000,
        "owner": "Amaka Okafor",
        "probability": 80,
        "region": "Lagos",
        "notes": "Annual billing review with Sales leadership.",
    },
    {
        "id": "deal-4",
        "title": "Ikeja MedTech Renewal",
        "company": "Ikeja MedTech",
        "stage": "Closed Won",
        "value_ngn": 6250000,
        "owner": "Priya Nair",
        "probability": 100,
        "region": "Abuja",
        "notes": "Signed 12-month renewal across 3 clinics.",
    },
]


async def reset_crm_seed_data(session: AsyncSession) -> tuple[int, int]:
    """Reset Orbit CRM PostgreSQL tables cleanly back to fictional Nigerian B2B seed records."""
    await session.execute(delete(CrmDeal))
    await session.execute(delete(CrmLead))
    await session.flush()
    for row in SEED_CRM_LEADS:
        session.add(CrmLead(**row))
    await session.flush()
    for row in SEED_CRM_DEALS:
        session.add(CrmDeal(**row))
    await session.flush()
    return len(SEED_CRM_LEADS), len(SEED_CRM_DEALS)


async def seed_initial_data(session: AsyncSession, demo_app_url: str, demo_user: str) -> None:
    """Idempotently seed Orbit CRM product, team roster, routing rules, and 1 sample Lagos call."""
    existing_product = (
        await session.execute(select(Product).where(col(Product.name) == "Orbit CRM"))
    ).scalar_one_or_none()

    if existing_product is None:
        product = Product(
            name="Orbit CRM",
            url=demo_app_url,
            description="Fictional B2B sales CRM built for Nigerian & global revenue teams.",
            demo_user=demo_user,
            has_credentials=True,
        )
        session.add(product)
        await session.flush()

        pmap = ProductMap(
            product_id=product.id,
            version=1,
            is_active=True,
            map_json=ORBIT_PRODUCT_MAP,
        )
        session.add(pmap)
    else:
        product = existing_product
        active_map = (
            await session.execute(
                select(ProductMap)
                .where(
                    col(ProductMap.product_id) == product.id,
                    col(ProductMap.is_active).is_(True),
                )
                .order_by(desc(col(ProductMap.version)))
                .limit(1)
            )
        ).scalar_one_or_none()
        if active_map is not None:
            current_json = dict(active_map.map_json or {})
            feats = list(current_json.get("features") or [])
            existing_ids = {str(f.get("id")) for f in feats}
            missing = [
                f for f in ORBIT_PRODUCT_MAP["features"] if str(f.get("id")) not in existing_ids
            ]
            if missing:
                feats.extend(missing)
                current_json["features"] = feats
                active_map.map_json = current_json

    existing_team = (await session.execute(select(TeamMember))).scalars().all()
    if not existing_team:
        members = [
            TeamMember(
                name="Amaka Okafor",
                role="sales",
                email="amaka@orbitcrm.test",
                calendar_id="amaka@orbitcrm.test",
                slack_handle="@amaka.okafor",
                is_available=True,
            ),
            TeamMember(
                name="Mrunali",
                role="marketing,sales",
                email="mrunali@orbitcrm.test",
                calendar_id="mrunali@orbitcrm.test",
                slack_handle="@mrunali",
                is_available=False,
            ),
            TeamMember(
                name="Joy",
                role="sales,marketing",
                email="joy@orbitcrm.test",
                calendar_id="joy@orbitcrm.test",
                slack_handle="@joy",
                is_available=True,
            ),
            TeamMember(
                name="Veera",
                role="ba,sales",
                email="veera@orbitcrm.test",
                calendar_id="veera@orbitcrm.test",
                slack_handle="@veera",
                is_available=True,
            ),
            TeamMember(
                name="Tunde Adeyemi",
                role="ba",
                email="tunde@orbitcrm.test",
                calendar_id="tunde@orbitcrm.test",
                slack_handle="@tunde.adeyemi",
                is_available=True,
            ),
            TeamMember(
                name="Priya Nair",
                role="account_manager",
                email="priya@orbitcrm.test",
                calendar_id="priya@orbitcrm.test",
                slack_handle="@priya.nair",
                is_available=True,
            ),
            TeamMember(
                name="Chidi Eze",
                role="product",
                email="chidi@orbitcrm.test",
                calendar_id="chidi@orbitcrm.test",
                slack_handle="@chidi.eze",
                is_available=True,
            ),
            TeamMember(
                name="Zainab Bello",
                role="operations",
                email="zainab@orbitcrm.test",
                calendar_id="zainab@orbitcrm.test",
                slack_handle="@zainab.bello",
                is_available=True,
            ),
        ]
        session.add_all(members)
        await session.flush()

        by_name = {m.name.lower(): m for m in members}
        rules = [
            RoutingRule(
                topic="discounts, custom pricing, contracts, legal, security",
                role="sales",
                team_member_id=by_name["amaka okafor"].id,
                priority=1,
            ),
            RoutingRule(
                topic="campaigns, lead generation, demand gen, content, marketing",
                role="marketing",
                team_member_id=by_name["mrunali"].id,
                priority=1,
            ),
            RoutingRule(
                topic="custom requirements, integrations, ERP/API",
                role="ba",
                team_member_id=by_name["veera"].id,
                priority=1,
            ),
            RoutingRule(
                topic="existing customer, renewal, expansion",
                role="account_manager",
                team_member_id=by_name["priya nair"].id,
                priority=1,
            ),
            RoutingRule(
                topic="roadmap, feature requests",
                role="product",
                team_member_id=by_name["chidi eze"].id,
                priority=1,
            ),
            RoutingRule(
                topic="onboarding, data migration, delivery timeline",
                role="operations",
                team_member_id=by_name["zainab bello"].id,
                priority=1,
            ),
        ]
        session.add_all(rules)
        await session.flush()
        by_role = {m.role.split(",")[0]: m for m in members}
    else:
        # Ensure Mrunali, Joy, Veera and marketing routing rule exist idempotently on existing DBs
        existing_names = {m.name.strip().lower(): m for m in existing_team}
        added_members: list[TeamMember] = []
        defaults = [
            TeamMember(
                name="Mrunali",
                role="marketing,sales",
                email="mrunali@orbitcrm.test",
                calendar_id="mrunali@orbitcrm.test",
                slack_handle="@mrunali",
                is_available=False,
            ),
            TeamMember(
                name="Joy",
                role="sales,marketing",
                email="joy@orbitcrm.test",
                calendar_id="joy@orbitcrm.test",
                slack_handle="@joy",
                is_available=True,
            ),
            TeamMember(
                name="Veera",
                role="ba,sales",
                email="veera@orbitcrm.test",
                calendar_id="veera@orbitcrm.test",
                slack_handle="@veera",
                is_available=True,
            ),
        ]
        for candidate in defaults:
            if candidate.name.lower() not in existing_names:
                added_members.append(candidate)
                existing_names[candidate.name.lower()] = candidate
        if added_members:
            session.add_all(added_members)
            await session.flush()
        existing_rules = (await session.execute(select(RoutingRule))).scalars().all()
        if not any(r.role == "marketing" for r in existing_rules):
            mkt_owner = existing_names.get("mrunali") or existing_names.get("joy")
            session.add(
                RoutingRule(
                    topic="campaigns, lead generation, demand gen, content, marketing",
                    role="marketing",
                    team_member_id=mkt_owner.id if mkt_owner else None,
                    priority=1,
                )
            )
            await session.flush()
        by_role = {m.role.split(",")[0]: m for m in existing_team}

    existing_leads = (await session.execute(select(CrmLead).limit(1))).scalar_one_or_none()
    if existing_leads is None:
        await reset_crm_seed_data(session)

    existing_calls = (await session.execute(select(Call))).scalars().all()
    if not existing_calls:
        sales_member = by_role.get("sales")
        now = datetime.now(UTC)
        started = now - timedelta(hours=3, minutes=15)
        ended = now - timedelta(hours=3, minutes=2)

        sample_call = Call(
            room_name="orbit-demo-lagos-sample",
            status="ended",
            mode="mock",
            language="en-NG",
            product_id=product.id,
            prospect_name="Seyi Balogun",
            prospect_company="Zeta Logistics Lagos",
            prospect_role="Head of Sales",
            prospect_email="seyi@zetalogistics.example",
            team_size=14,
            bant_json={
                "budget": "₦1.3M/month range",
                "authority": "Head of Sales (co-decision with MD)",
                "need": "Replace scattered spreadsheets with Naira pipeline tracking",
                "timeline": "This month",
            },
            intent_score=86,
            active_agent="human",
            owner_id=sales_member.id if sales_member else None,
            next_step_json={
                "type": "meeting",
                "when": (now + timedelta(days=1)).strftime("%Y-%m-%d 11:00 WAT"),
                "owner": "Amaka Okafor",
            },
            features_shown_json=["view_leads", "add_lead", "deals_pipeline", "revenue_reports"],
            buying_signals_json=[
                "Asked about 14-seat rollout this month",
                "Requested custom annual discount review with Sales",
            ],
            recording_consent=True,
            is_after_hours=True,
            current_page="/reports",
            started_at=started,
            ended_at=ended,
        )
        session.add(sample_call)
        await session.flush()

        session.add_all(
            [
                TranscriptTurn(
                    call_id=sample_call.id,
                    speaker="MetaMate",
                    role="metamate",
                    text=(
                        "Hi Seyi! I'm MetaMate, an AI product specialist for Orbit CRM. "
                        "May I record this session? What would you like to achieve today?"
                    ),
                    lang="en-NG",
                    latency_ms=480.0,
                    ts=started + timedelta(seconds=8),
                ),
                TranscriptTurn(
                    call_id=sample_call.id,
                    speaker="Seyi Balogun",
                    role="prospect",
                    text="Yes, recording is fine. We have 14 reps in Lagos and lose leads in Excel.",
                    lang="en-NG",
                    ts=started + timedelta(seconds=24),
                ),
                TranscriptTurn(
                    call_id=sample_call.id,
                    speaker="MetaMate",
                    role="metamate",
                    text="Let me show you Orbit Leads live and how we capture a new lead in seconds.",
                    lang="en-NG",
                    latency_ms=520.0,
                    ts=started + timedelta(seconds=26),
                ),
                TranscriptTurn(
                    call_id=sample_call.id,
                    speaker="Seyi Balogun",
                    role="prospect",
                    text="Nice! Can we get a 15% discount if we sign 14 seats annually?",
                    lang="en-NG",
                    ts=started + timedelta(minutes=6),
                ),
                TranscriptTurn(
                    call_id=sample_call.id,
                    speaker="Ava",
                    role="ava",
                    text=(
                        "I'm bringing Amaka from Sales onto the call to discuss custom annual "
                        "pricing while I keep walking you through our reporting."
                    ),
                    lang="en-NG",
                    latency_ms=610.0,
                    ts=started + timedelta(minutes=6, seconds=2),
                ),
            ]
        )

        session.add_all(
            [
                CallEvent(
                    call_id=sample_call.id,
                    event_type="skill.executed",
                    data_json={"feature_id": "add_lead", "verified": True},
                    ts=started + timedelta(minutes=1),
                ),
                CallEvent(
                    call_id=sample_call.id,
                    event_type="coach.confusion",
                    data_json={
                        "reason": "Asked how Naira forecasts convert across branches",
                        "quote": "Wait, how do regional Lagos and Abuja branches roll up?",
                    },
                    ts=started + timedelta(minutes=4),
                ),
                CallEvent(
                    call_id=sample_call.id,
                    event_type="handoff.requested",
                    data_json={
                        "role": "sales",
                        "person": "Amaka Okafor",
                        "reason": "Annual discount",
                    },
                    ts=started + timedelta(minutes=6),
                ),
            ]
        )

        session.add(
            Handoff(
                call_id=sample_call.id,
                role="sales",
                team_member_id=sales_member.id if sales_member else None,
                person_name="Amaka Okafor",
                reason="15% annual discount request for 14 seats",
                status="joined",
                requested_at=started + timedelta(minutes=6),
                notified_at=started + timedelta(minutes=6, seconds=2),
                joined_at=started + timedelta(minutes=6, seconds=45),
            )
        )

        session.add(
            Objection(
                call_id=sample_call.id,
                objection_type="price",
                text="Requested 15% annual discount for 14 seats",
                resolved=True,
                ts=started + timedelta(minutes=6),
            )
        )

        session.add(
            UsageCost(
                call_id=sample_call.id,
                provider="mock",
                model="mock-llm",
                prompt_tokens=1420,
                completion_tokens=490,
                estimated_cost_usd=0.0,
                latency_ms=536.7,
                ts=ended,
            )
        )

        session.add(
            Report(
                call_id=sample_call.id,
                report_json={
                    "summary": (
                        "After-hours demo for Zeta Logistics Lagos (14 reps). MetaMate demonstrated "
                        "Leads, Deals pipeline, and Revenue Reports; Ava handed off to Amaka Okafor "
                        "for annual discount review and secured a follow-up closing meeting."
                    ),
                    "questions": [
                        {
                            "ts": (started + timedelta(minutes=2)).isoformat(),
                            "text": "Can Orbit CRM track deals in Naira?",
                            "answered_by": "metamate",
                        },
                        {
                            "ts": (started + timedelta(minutes=6)).isoformat(),
                            "text": "Can we get a 15% annual discount for 14 seats?",
                            "answered_by": "human",
                        },
                    ],
                    "confusion_points": [
                        {
                            "ts": (started + timedelta(minutes=4)).isoformat(),
                            "reason": "Multi-branch Lagos + Abuja forecast rollup clarification",
                            "quote": "Wait, how do regional Lagos and Abuja branches roll up?",
                        }
                    ],
                    "objections": [
                        {
                            "type": "price",
                            "text": "Requested 15% annual discount for 14 seats",
                            "resolved": True,
                        }
                    ],
                    "handoffs": [
                        {
                            "ts": (started + timedelta(minutes=6)).isoformat(),
                            "role": "sales",
                            "person": "Amaka Okafor",
                            "reason": "15% annual discount request for 14 seats",
                        }
                    ],
                    "features_shown": [
                        "view_leads",
                        "add_lead",
                        "deals_pipeline",
                        "revenue_reports",
                    ],
                    "bant": sample_call.bant_json,
                    "intent_score": 86,
                    "buying_signals": sample_call.buying_signals_json,
                    "next_step": sample_call.next_step_json,
                    "owner": "Amaka Okafor",
                    "follow_up_email": (
                        "Hi Seyi,\n\nThank you for joining the Orbit CRM walkthrough tonight. "
                        "As discussed with Amaka, we have prepared your Growth plan summary for "
                        "14 seats at Zeta Logistics Lagos and look forward to our follow-up tomorrow.\n\n"
                        "Best,\nOrbit CRM Team"
                    ),
                    "knowledge_suggestions": [
                        {
                            "q": "Can Orbit CRM roll up revenue forecasts across Lagos and Abuja branches?",
                            "a": "Yes — branch tags in Reports filter and roll up regional pipeline totals.",
                            "source_quote": "Amaka explained regional branch filtering during handoff.",
                        }
                    ],
                },
                created_at=ended,
            )
        )

        session.add(
            Proposal(
                call_id=sample_call.id,
                proposal_json={
                    "company": "Zeta Logistics Lagos",
                    "prospect_name": "Seyi Balogun",
                    "prospect_role": "Head of Sales",
                    "team_size": 14,
                    "use_case": "Eliminate lead leakage from spreadsheets and unify Naira revenue forecasting",
                    "features_seen": [
                        "Lead Capture & Qualification",
                        "Add a New Lead",
                        "Kanban Deals Pipeline",
                        "Revenue & Conversion Reports",
                    ],
                    "recommended_plan": ORBIT_PRODUCT_MAP["plans"][1],
                    "estimated_monthly_ngn": 14 * 95000,
                    "roi_estimate": {
                        "hours_saved_per_week": 56,
                        "estimated_monthly_value_ngn": 1120000,
                        "note": "Estimate based on 14 reps saving ~4 hrs/week at ₦5,000/hr.",
                    },
                    "next_step": sample_call.next_step_json,
                    "owner": "Amaka Okafor (Sales)",
                    "currency": "NGN",
                },
                created_at=ended,
            )
        )

        session.add(
            KnowledgeSuggestion(
                product_id=product.id,
                call_id=sample_call.id,
                question="Can Orbit CRM roll up revenue forecasts across Lagos and Abuja branches?",
                answer=(
                    "Yes. Orbit CRM Growth lets teams tag regional branches so leadership can view "
                    "combined or per-branch Naira forecasts inside Reports."
                ),
                source_quote="Amaka answered Seyi's regional branch question during live handoff.",
                status="pending",
            )
        )

    await session.commit()
