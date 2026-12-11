"""Offline tests for end-call idempotency, learn-from-human, proposal honesty and language rules.

No database, LLM, webhook or email: a fake DB session and mock-mode agent config only.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any

import httpx
from pydantic import SecretStr

from agent.agents.analyst import generate_call_report
from agent.agents.deal_desk import generate_proposal
from agent.config import AgentConfig
from agent.llm import LLMRouter
from agent.state import CallState, EventBus
from agent.tools.demo_tools import DemoToolExecutor, normalize_language_code
from app.auth import issue_admin_token
from app.config import Settings
from app.db import DatabaseManager
from app.main import create_app
from app.runtime import CallRuntimeManager, is_placeholder_answer

PMAP: dict[str, Any] = {"product": "Orbit CRM", "features": [], "plans": []}


def _offline_cfg() -> AgentConfig:
    return AgentConfig(
        mock_mode="on",
        teams_webhook_url=SecretStr(""),
        slack_webhook_url=SecretStr(""),
        resend_api_key=SecretStr(""),
    )


class _Result:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one_or_none(self) -> Any:
        return self._value


class _FakeSession:
    def __init__(self, results: list[Any]) -> None:
        self._results = results
        self.committed = False

    async def execute(self, _stmt: object) -> _Result:
        return _Result(self._results.pop(0) if self._results else None)

    def add(self, _obj: object) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True


class _FakeDb(DatabaseManager):
    def __init__(self, results: list[Any]) -> None:
        super().__init__(primary_url="", pooler_url="")
        self.results = results

    @asynccontextmanager
    async def session(self) -> AsyncIterator[Any]:
        yield _FakeSession(self.results)


def test_language_codes_normalised_and_unknown_rejected() -> None:
    assert normalize_language_code("hi-IN") == "hi"
    assert normalize_language_code("Hindi") == "hi"
    assert normalize_language_code("Yoruba") == "yo"
    assert normalize_language_code("Nigerian Pidgin") == "pcm"
    assert normalize_language_code("en", current="en-NG") == "en-NG"
    assert normalize_language_code("fr") is None
    assert normalize_language_code("klingon") is None


async def test_set_language_rejects_and_transfer_ends_interpreter() -> None:
    state = CallState(call_id="lang-1", language="hi")
    events: list[tuple[str, dict[str, Any]]] = []

    async def _cap(evt: str, payload: dict[str, Any]) -> None:
        events.append((evt, payload["data"]))

    bus = EventBus("lang-1")
    bus.subscribe(_cap)
    ex = DemoToolExecutor(state=state, bus=bus, product_map=PMAP, config=_offline_cfg())

    bad = await ex.execute("set_language", {"code": "French"})
    assert bad["ok"] is False and state.language == "hi"
    ok = await ex.execute("set_language", {"code": "Yoruba"})
    assert ok["code"] == "yo" and state.language == "yo"

    state.active_agent = "human"
    state.interpreter_mode = True
    await ex.execute("transfer_to_metamate", {})
    assert state.active_agent == "metamate" and state.interpreter_mode is False
    assert ("interpreter.toggled", {"enabled": False, "prospect_lang": "yo", "team_lang": "en-NG"}) in events


async def test_learn_from_human_only_real_teammate_answers() -> None:
    state = CallState(call_id="kb-1")
    state.questions = [
        {"ts": "2026-12-11T10:00:00+00:00", "text": "Is there SSO?", "answered_by": "metamate"},
        {"ts": "2026-12-11T10:01:00+00:00", "text": "Do you support SAP?", "answered_by": "human_needed"},
        {"ts": "2026-12-11T10:05:00+00:00", "text": "Any HIPAA cert?", "answered_by": "human_needed"},
    ]
    state.transcript = [
        {"speaker": "Amaka", "role": "team", "text": "Yes, we connect SAP via enterprise webhooks.",
         "ts": "2026-12-11T10:02:00+00:00"},
    ]
    report = await generate_call_report(state, PMAP, llm_router=LLMRouter(_offline_cfg()))
    suggestions = report["knowledge_suggestions"]
    assert [s["q"] for s in suggestions] == ["Do you support SAP?"]
    assert all(not is_placeholder_answer(s["a"]) for s in suggestions)
    assert is_placeholder_answer("[Needs human review] Escalated to Amaka") is True
    assert is_placeholder_answer("  ") is True


async def test_proposal_omits_unknown_prospect_facts() -> None:
    bare = await generate_proposal(CallState(call_id="p-1", prospect={"company": "Ikeja Pay"}), PMAP)
    for key in ("team_size", "prospect_role", "use_case", "roi_estimate", "estimated_monthly_ngn"):
        assert key not in bare
    known = await generate_proposal(
        CallState(call_id="p-2", prospect={"team_size": 12, "role": "COO"}, bant={"need": "Pipeline"}),
        PMAP,
    )
    assert known["team_size"] == 12 and known["prospect_role"] == "COO"
    assert known["use_case"] == "Pipeline" and known["roi_estimate"]["hours_saved_per_week"] == 48.0


async def test_end_call_is_serialised_and_idempotent(sample_settings: Settings) -> None:
    rt = CallRuntimeManager(sample_settings, _FakeDb([]))
    calls: list[str] = []
    stored: dict[str, Any] = {}

    async def _locked(call_id: str) -> dict[str, Any]:
        calls.append(call_id)
        await asyncio.sleep(0.05)
        result: dict[str, Any] = {"report": {"n": len(calls)}, "proposal": {}}
        stored[call_id] = result
        return result

    async def _stored(call_id: str) -> dict[str, Any] | None:
        return {**stored[call_id], "already_ended": True} if call_id in stored else None

    rt._end_call_session_locked = _locked  # type: ignore[method-assign]
    rt._stored_end_result = _stored  # type: ignore[method-assign]
    first, second = await asyncio.gather(rt.end_call_session("c1"), rt.end_call_session("c1"))
    assert calls == ["c1"]  # report built, sandbox reset and email sent once
    assert first["report"] == second["report"] and second.get("already_ended") is True


async def test_stored_end_result_reads_report(sample_settings: Settings) -> None:
    db = _FakeDb(
        [
            SimpleNamespace(status="ended"),
            SimpleNamespace(report_json={"summary": "s"}),
            SimpleNamespace(proposal_json={"company": "C"}),
        ]
    )
    rt = CallRuntimeManager(sample_settings, db)
    res = await rt._stored_end_result("c1")
    assert res == {"report": {"summary": "s"}, "proposal": {"company": "C"}, "already_ended": True}


async def test_per_call_tasks_are_scoped(sample_settings: Settings) -> None:
    rt = CallRuntimeManager(sample_settings, _FakeDb([]))
    gate = asyncio.Event()
    rt._spawn(gate.wait(), call_id="a")
    rt._spawn(gate.wait(), call_id="b")
    rt._spawn(gate.wait())  # untracked per call (e.g. calls.py), still global
    assert len(rt._call_tasks["a"]) == 1 and len(rt._call_tasks["b"]) == 1
    assert len(rt._bg_tasks) == 3
    gate.set()
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert not rt._call_tasks["a"] and not rt._bg_tasks


async def test_team_refuses_placeholder_approval(sample_settings: Settings) -> None:
    cfg = sample_settings.model_copy(
        update={"admin_email": "admin@metamate.test", "admin_password": SecretStr("pw")}
    )
    suggestion = SimpleNamespace(
        id="s1", status="pending", question="Q?", answer="[Needs human review] add answer",
        reviewed_at=None,
    )
    app = create_app(settings=cfg, db_manager=_FakeDb([suggestion]))
    token, _ = issue_admin_token(cfg)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        headers={"Authorization": f"Bearer {token}"},
    ) as client:
        res = await client.post(
            "/api/team/knowledge-suggestions/s1/review", json={"decision": "approved"}
        )
    assert res.status_code == 400
    assert suggestion.status == "pending"
