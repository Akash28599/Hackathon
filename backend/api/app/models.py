"""SQLModel database schema for MetaMate + Orbit CRM (PostgreSQL tables)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Column, DateTime, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def _json_type() -> JSON:
    return JSON().with_variant(JSONB(), "postgresql")


def _new_id() -> str:
    return str(uuid4())


class Product(SQLModel, table=True):
    __tablename__ = "products"

    id: str = Field(default_factory=_new_id, primary_key=True)
    name: str = Field(index=True)
    url: str
    description: str = ""
    demo_user: str = ""
    # Masked/reference indicator only; never expose plaintext secret to UI or LLM.
    has_credentials: bool = False
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class ProductMap(SQLModel, table=True):
    __tablename__ = "product_maps"

    id: str = Field(default_factory=_new_id, primary_key=True)
    product_id: str = Field(foreign_key="products.id", index=True)
    version: int = 1
    is_active: bool = True
    map_json: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(_json_type(), nullable=False),
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class TeamMember(SQLModel, table=True):
    __tablename__ = "team_members"

    id: str = Field(default_factory=_new_id, primary_key=True)
    name: str
    role: str = Field(
        index=True
    )  # comma-separated roles: sales, marketing, ba, account_manager, product, operations
    email: str
    calendar_id: str = ""
    slack_handle: str = ""
    is_available: bool = True
    # Weekly roster used for meeting scheduling (times are in `timezone`; empty = APP_TIMEZONE)
    timezone: str = ""
    work_days: str = "mon,tue,wed,thu,fri"
    work_start: str = "09:00"
    work_end: str = "18:00"
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class ScheduledMeeting(SQLModel, table=True):
    """A call booked with a teammate (by MetaMate/Ava during a demo, or by an admin)."""

    __tablename__ = "meeting_bookings"

    id: str = Field(default_factory=_new_id, primary_key=True)
    call_id: str | None = Field(default=None, index=True)  # LiveKit room names are not FK rows
    team_member_id: str | None = Field(default=None, foreign_key="team_members.id", index=True)
    member_name: str = ""
    member_email: str = ""
    role: str = "sales"
    prospect_name: str = ""
    prospect_email: str = ""
    prospect_company: str = ""
    topic: str = ""
    timezone: str = ""
    start_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True)
    )
    end_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    status: str = Field(default="scheduled", index=True)  # scheduled | cancelled
    invite_status: str = "pending"  # sent | mock | failed | pending
    created_by: str = "metamate"  # metamate | ava | admin
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    cancelled_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class RoutingRule(SQLModel, table=True):
    __tablename__ = "routing_rules"

    id: str = Field(default_factory=_new_id, primary_key=True)
    topic: str = Field(index=True)
    role: str = Field(index=True)
    team_member_id: str | None = Field(default=None, foreign_key="team_members.id")
    priority: int = 1
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Call(SQLModel, table=True):
    __tablename__ = "calls"

    id: str = Field(default_factory=_new_id, primary_key=True)
    room_name: str = Field(index=True, unique=True)
    status: str = Field(default="active", index=True)  # active | ended
    mode: str = "mock"  # livekit | mock
    language: str = "en-IN"
    product_id: str | None = Field(default=None, foreign_key="products.id")
    prospect_name: str = ""
    prospect_company: str = ""
    prospect_role: str = ""
    prospect_email: str = ""
    team_size: int | None = None
    bant_json: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(_json_type(), nullable=False),
    )
    intent_score: int = 35
    active_agent: str = "metamate"  # metamate | ava | human
    owner_id: str | None = Field(default=None, foreign_key="team_members.id")
    next_step_json: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(_json_type(), nullable=True),
    )
    features_shown_json: list[str] = Field(
        default_factory=list,
        sa_column=Column(_json_type(), nullable=False),
    )
    buying_signals_json: list[str] = Field(
        default_factory=list,
        sa_column=Column(_json_type(), nullable=False),
    )
    recording_consent: bool = False
    is_after_hours: bool = False
    current_page: str = "/dashboard"
    started_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    ended_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class Participant(SQLModel, table=True):
    __tablename__ = "participants"

    id: str = Field(default_factory=_new_id, primary_key=True)
    call_id: str = Field(foreign_key="calls.id", index=True)
    identity: str = Field(index=True)
    name: str
    role: str  # prospect | team | agent
    persona_role: str = ""
    joined_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    left_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class TranscriptTurn(SQLModel, table=True):
    __tablename__ = "transcript_turns"

    id: str = Field(default_factory=_new_id, primary_key=True)
    call_id: str = Field(foreign_key="calls.id", index=True)
    speaker: str
    role: str  # prospect | metamate | ava | human
    text: str = Field(sa_column=Column(Text, nullable=False))
    lang: str = "en-IN"
    latency_ms: float | None = None
    ts: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class CallEvent(SQLModel, table=True):
    __tablename__ = "call_events"

    id: str = Field(default_factory=_new_id, primary_key=True)
    call_id: str = Field(foreign_key="calls.id", index=True)
    event_type: str = Field(index=True)
    data_json: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(_json_type(), nullable=False),
    )
    ts: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Handoff(SQLModel, table=True):
    __tablename__ = "handoffs"

    id: str = Field(default_factory=_new_id, primary_key=True)
    call_id: str = Field(foreign_key="calls.id", index=True)
    role: str
    team_member_id: str | None = Field(default=None, foreign_key="team_members.id")
    person_name: str = ""
    reason: str
    status: str = "requested"  # requested | notified | joined | scheduled
    calendar_slot: str | None = None
    slack_payload_json: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(_json_type(), nullable=False),
    )
    requested_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    notified_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    joined_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class Objection(SQLModel, table=True):
    __tablename__ = "objections"

    id: str = Field(default_factory=_new_id, primary_key=True)
    call_id: str = Field(foreign_key="calls.id", index=True)
    objection_type: str
    text: str = Field(sa_column=Column(Text, nullable=False))
    resolved: bool = False
    ts: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Report(SQLModel, table=True):
    __tablename__ = "reports"

    id: str = Field(default_factory=_new_id, primary_key=True)
    call_id: str = Field(foreign_key="calls.id", index=True, unique=True)
    report_json: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(_json_type(), nullable=False),
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Proposal(SQLModel, table=True):
    __tablename__ = "proposals"

    id: str = Field(default_factory=_new_id, primary_key=True)
    call_id: str = Field(foreign_key="calls.id", index=True, unique=True)
    proposal_json: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(_json_type(), nullable=False),
    )
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class KnowledgeSuggestion(SQLModel, table=True):
    __tablename__ = "knowledge_suggestions"

    id: str = Field(default_factory=_new_id, primary_key=True)
    product_id: str | None = Field(default=None, foreign_key="products.id")
    call_id: str | None = Field(default=None, foreign_key="calls.id")
    question: str = Field(sa_column=Column(Text, nullable=False))
    answer: str = Field(sa_column=Column(Text, nullable=False))
    source_quote: str = Field(default="", sa_column=Column(Text, nullable=False))
    status: str = Field(default="pending", index=True)  # pending | approved | rejected
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    reviewed_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class UsageCost(SQLModel, table=True):
    __tablename__ = "usage_costs"

    id: str = Field(default_factory=_new_id, primary_key=True)
    call_id: str = Field(foreign_key="calls.id", index=True)
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    fallback_from: str | None = None
    rate_limited: bool = False
    latency_ms: float | None = None
    ts: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class CrmLead(SQLModel, table=True):
    __tablename__ = "crm_leads"

    id: str = Field(default_factory=_new_id, primary_key=True)
    name: str
    company: str
    email: str
    phone: str = ""
    region: str = "Lagos"
    source: str = "Live Demo"
    stage: str = Field(default="New", index=True)  # New | Contacted | Qualified | Converted
    value_ngn: int = 2400000
    owner: str = "Amaka Okafor"
    notes: str = Field(default="", sa_column=Column(Text, nullable=False))
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class CrmDeal(SQLModel, table=True):
    __tablename__ = "crm_deals"

    id: str = Field(default_factory=_new_id, primary_key=True)
    title: str
    company: str
    stage: str = Field(
        default="Discovery", index=True
    )  # Discovery | Proposal | Negotiation | Closed Won
    value_ngn: int = 5500000
    owner: str = "Amaka Okafor"
    probability: int = 35
    region: str = "Lagos"
    notes: str = Field(default="", sa_column=Column(Text, nullable=False))
    lead_id: str | None = Field(default=None, foreign_key="crm_leads.id")
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
