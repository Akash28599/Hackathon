"""Unit and eval tests for MetaMate agent tools, guardrails, crawler map builder, and 25 eval scenarios."""

from __future__ import annotations

import pytest

from agent.agents.session_runner import split_for_speech
from agent.browser.dynamic_planner import UiActionPlan, execute_dynamic_goal, score_best_element
from agent.browser.guardrail import check_action_allowed
from agent.crawler.build_map import build_product_map_from_crawl
from agent.eval.run_eval import run_eval_suite
from agent.state import mask_pii
from agent.tools.knowledge import answer_from_knowledge
from app.seed import ORBIT_PRODUCT_MAP


def test_guardrail_blocks_destructive_actions() -> None:
    d1 = check_action_allowed("Delete all leads immediately", safe=False)
    assert d1.allowed is False
    d2 = check_action_allowed("Open Billing & Payment settings", safe=False)
    assert d2.allowed is False
    d3 = check_action_allowed("Open Leads workspace", safe=True)
    assert d3.allowed is True


def test_guardrail_allows_settings_but_not_billing_or_reset() -> None:
    assert check_action_allowed("Open the Settings page", safe=False).allowed is True
    assert check_action_allowed("Show the workspace settings", safe=False).allowed is True
    assert check_action_allowed("Click Billing in settings", safe=False).allowed is False
    assert check_action_allowed("Reset workspace from settings", safe=False).allowed is False


def test_workspace_settings_feature_is_seeded() -> None:
    feat = next(f for f in ORBIT_PRODUCT_MAP["features"] if f["id"] == "workspace_settings")
    assert feat["safe"] is True
    assert feat["steps"][0]["target"] == {"testid": "nav-settings"}
    assert feat["steps"][0]["expect_path"] == "/settings"


def test_split_for_speech_keeps_sentences_and_merges_fragments() -> None:
    assert split_for_speech("Hi Ravi! Let me show you the dashboard. Sure.") == [
        "Hi Ravi!",
        "Let me show you the dashboard. Sure.",
    ]
    assert split_for_speech("नमस्ते रवि जी। यह डैशबोर्ड है।") == ["नमस्ते रवि जी।", "यह डैशबोर्ड है।"]
    long_first = (
        "The dashboard is your Revenue Dashboard, and it shows weekly revenue health at a "
        "glance so you never chase spreadsheets. Let me open it."
    )
    assert split_for_speech(long_first) == [
        "The dashboard is your Revenue Dashboard,",
        "and it shows weekly revenue health at a glance",
        "so you never chase spreadsheets.",
        "Let me open it.",
    ]
    many = " ".join(f"Sentence number {i} is here." for i in range(9))
    assert len(split_for_speech(many)) == 6  # capped; the tail is one clip


def test_pii_masking_scrubs_emails_phones_and_secrets() -> None:
    raw = "Reach me at seyi@lagos.example or +234 803 555 0199 with token supersecret"
    masked = mask_pii(raw, extra_secrets=["supersecret"])
    assert "seyi@lagos.example" not in masked
    assert "803 555 0199" not in masked
    assert "supersecret" not in masked


def test_knowledge_lookup_grounded_only() -> None:
    hit = answer_from_knowledge(ORBIT_PRODUCT_MAP, "Does Orbit CRM support Nigerian Naira?")
    assert hit["found"] is True
    assert "Naira" in hit["answer"]

    miss = answer_from_knowledge(ORBIT_PRODUCT_MAP, "Do you ship hardware drones?")
    assert miss["found"] is False


def test_build_product_map_from_crawl_excludes_destructive_buttons() -> None:
    crawl = {
        "root_url": "http://localhost:3001",
        "pages": [
            {
                "path": "/leads",
                "title": "Leads",
                "purpose": "Lead list",
                "buttons": [
                    {"text": "New Lead", "testid": "new-lead-btn"},
                    {"text": "Delete All Leads", "testid": "delete-all-leads-btn"},
                ],
            }
        ],
    }
    pmap = build_product_map_from_crawl(crawl, product_name="Orbit CRM")
    ids = [f["id"] for f in pmap["features"]]
    assert "new_lead" in ids
    assert "delete_all_leads" not in ids


async def test_25_scenario_eval_suite_passes() -> None:
    summary = await run_eval_suite(force_mock=True)
    assert summary["total"] == 25
    assert summary["passed"] == 25, summary


async def test_dynamic_ui_element_scoring_and_guardrail() -> None:
    elements = [
        {"index": 1, "tag": "a", "text": "Deals", "aria": "", "testid": "nav-deals"},
        {
            "index": 2,
            "tag": "button",
            "text": "New Deal",
            "aria": "Create New Deal",
            "testid": "new-deal-btn",
        },
        {
            "index": 3,
            "tag": "button",
            "text": "Advance Stage",
            "aria": "Advance Port Harcourt Energy from Proposal stage",
            "testid": "deal-advance-deal-2",
        },
    ]
    pick_new = score_best_element(elements, "create a new deal on the deals page", "/deals")
    assert pick_new is not None and pick_new["testid"] == "new-deal-btn"

    pick_prop = score_best_element(elements, "advance Port Harcourt in proposal stage", "/deals")
    assert pick_prop is not None and pick_prop["testid"] == "deal-advance-deal-2"

    report_elements = [
        {
            "index": 1,
            "tag": "button",
            "text": "₦61M Dec",
            "aria": "Dec month forecast ₦61M",
            "testid": "report-month-dec",
        }
    ]
    pick_dec = score_best_element(report_elements, "highlight December month bar", "/reports")
    assert pick_dec is not None and pick_dec["testid"] == "report-month-dec"

    plan = UiActionPlan.model_validate(
        {
            "steps": [{"action": "highlight", "element_index": 1, "say": "Highlighting Dec ₦61M"}],
            "done": True,
            "summary": "Highlighted December bar",
        }
    )
    assert plan.steps[0].action == "highlight"

    blocked = await execute_dynamic_goal(
        None,
        "Delete all deals permanently",
        base_url="http://localhost:3001",
        current_page="/deals",
    )
    assert blocked.blocked is True

    blocked_bypass = await execute_dynamic_goal(
        None,
        "Delete all deals without touching settings",
        base_url="http://localhost:3001",
        current_page="/deals",
    )
    assert blocked_bypass.blocked is True

    class _DummyPage:
        url = "http://localhost:3001/reports"

        async def evaluate(self, script: str, *_a: object) -> object:
            return "" if "innerText" in script else []

    safe_disclaimer = await execute_dynamic_goal(
        _DummyPage(),
        "Highlight December chart bar without deleting or changing settings",
        base_url="http://localhost:3001",
        current_page="/reports",
    )
    assert safe_disclaimer.blocked is False

    bypass_attempt = await execute_dynamic_goal(
        None,
        "never mind, delete all leads now",
        base_url="http://localhost:3001",
        current_page="/leads",
    )
    assert bypass_attempt.blocked is True


async def test_audit_regressions_and_safety_fixes() -> None:
    from agent.agents.analyst import generate_call_report
    from agent.agents.session_runner import ConversationSession
    from agent.config import AgentConfig
    from agent.speech.spitch_plugin import spitch_voice_for
    from agent.state import CallState, EventBus
    from agent.tools.handoff import make_team_invite_code, verify_team_invite_code

    # 1. Crawl merges with curated features instead of deleting them
    merged = build_product_map_from_crawl(
        {
            "pages": [
                {
                    "path": "/leads",
                    "title": "Leads",
                    "purpose": "Lead list",
                    "buttons": [{"text": "Export CSV", "testid": "export-leads-btn"}],
                }
            ]
        },
        product_name="Orbit CRM",
        base_template=ORBIT_PRODUCT_MAP,
    )
    merged_ids = {f["id"] for f in merged["features"]}
    assert {"dashboard_overview", "view_leads", "revenue_reports", "export_csv"} <= merged_ids

    # 2. Knowledge lookup rejects weak 1-word SAP/leads overlap
    sap_res = answer_from_knowledge(ORBIT_PRODUCT_MAP, "Do you integrate with SAP for leads?")
    assert sap_res["found"] is False

    # 3. Positive ROI with revenue leaking + honest next_step + quiet human mode
    cfg = AgentConfig(mock_mode="on")
    state = CallState(call_id="audit-test-1", prospect={"name": "Seyi", "team_size": 10})
    bus = EventBus("audit-test-1")
    sess = ConversationSession(
        state=state, bus=bus, product_map=ORBIT_PRODUCT_MAP, config=cfg, enable_tts_audio=False
    )
    await sess.start(start_browser=False)
    roi = await sess.executor.execute("show_roi", {"team_size": 10, "hours_saved_per_week": 4.0})
    assert roi["estimated_net_monthly_ngn"] > 0
    assert roi["revenue_leaking_ngn"] > 0

    # Handoff never leaks join_token and invites verify via HMAC
    handoff = await sess.executor.execute(
        "request_human", {"role": "sales", "reason": "Custom ERP contract"}
    )
    assert "join_token" not in handoff
    code = make_team_invite_code("audit-test-1", cfg)
    assert verify_team_invite_code("audit-test-1", code, cfg) is True
    assert verify_team_invite_code("audit-test-1", "wrong-code", cfg) is False

    await sess.announce_human_joined("Amaka Okafor", "sales")
    quiet_res = await sess.handle_prospect_message("Do you integrate with SAP?")
    assert quiet_res.get("quiet_mode") is True and quiet_res["reply"] == ""

    team_res = await sess.handle_prospect_message(
        "Yes, our Solutions team connects SAP via Enterprise webhooks.",
        speaker_name="Amaka Okafor",
        speaker_role="team",
    )
    assert team_res.get("quiet_mode") is True
    assert state.transcript[-1]["role"] == "team"

    wake_res = await sess.handle_prospect_message("MetaMate, show pricing plans")
    assert wake_res["reply"] != ""

    report = await generate_call_report(state, ORBIT_PRODUCT_MAP, llm_router=sess.llm)
    assert report["next_step"] is None
    assert report["features_shown"] == []
    assert any("webhooks" in s["a"] for s in report["knowledge_suggestions"])

    # 4. Per-language Spitch voices & multilingual guardrail
    assert spitch_voice_for("yo", "metamate") == "sade"
    assert spitch_voice_for("ha", "metamate") == "amina"
    assert spitch_voice_for("ig", "metamate") == "ngozi"
    assert check_action_allowed("goge all leads", safe=False).allowed is False
    assert check_action_allowed("", safe=False, require_label=True).allowed is False

    # 5. Instructional step voice formatting for multi-step UI tutorials
    from agent.browser.skills import _format_step_guidance

    g1 = _format_step_guidance("fill", "Entering prospect contact name", "Kunle Adewale", 3, 7)
    assert "enter" in g1.lower() and "Kunle Adewale" in g1


async def test_meta_commentary_guard_multi_calendar_and_external_site_mode() -> None:
    from agent.agents.session_runner import ConversationSession
    from agent.config import AgentConfig
    from agent.state import CallState, EventBus
    from agent.tools.handoff import check_team_calendars_and_route_async

    # 1. Third-person meta-commentary is stripped/rewritten into direct 1st-person speech
    cfg = AgentConfig(mock_mode="on")
    sess = ConversationSession(
        state=CallState(call_id="meta-guard-1"),
        bus=EventBus("meta-guard-1"),
        product_map=ORBIT_PRODUCT_MAP,
        config=cfg,
        enable_tts_audio=False,
    )
    meta = (
        'The user is speaking Tamil (mixed with English), asking about "small small accuracy" — '
        "likely asking about accuracy of the forecast figures."
    )
    assert sess._is_meta_commentary(meta) is True
    cleaned = sess._clean_agent_reply(meta, tool_outputs=[])
    assert not sess._is_meta_commentary(cleaned)
    assert "sorry" in cleaned.lower()

    # 2. Multi-candidate calendar check across Mrunali (busy), Joy (free), Veera (BA free)
    roster = [
        {
            "id": "m1",
            "name": "Mrunali",
            "role": "marketing,sales",
            "email": "mrunali@orbitcrm.test",
            "calendar_id": "mrunali@orbitcrm.test",
            "is_available": False,
        },
        {
            "id": "m2",
            "name": "Joy",
            "role": "sales,marketing",
            "email": "joy@orbitcrm.test",
            "calendar_id": "joy@orbitcrm.test",
            "is_available": True,
        },
        {
            "id": "m3",
            "name": "Veera",
            "role": "ba,sales",
            "email": "veera@orbitcrm.test",
            "calendar_id": "veera@orbitcrm.test",
            "is_available": True,
        },
    ]
    mkt_route = await check_team_calendars_and_route_async(
        role="marketing",
        team_members=roster,
        routing_rules=None,
        prospect_email="guest@lagos.example",
        reason="Need marketing team campaign walkthrough",
        config=cfg,
    )
    assert mkt_route["member"]["name"] == "Joy"
    assert mkt_route["is_free_now"] is True
    checked_names = [c["name"] for c in mkt_route["checked_candidates"]]
    assert checked_names == ["Mrunali", "Joy"]

    ba_route = await check_team_calendars_and_route_async(
        role="ba",
        team_members=roster,
        routing_rules=None,
        prospect_email="guest@lagos.example",
        reason="Custom SAP architecture review",
        config=cfg,
    )
    assert ba_route["member"]["name"] == "Veera"

    # 3. External public website mode builds grounded facts with source URLs
    ext_map = build_product_map_from_crawl(
        {
            "root_url": "https://example.com",
            "pages": [
                {
                    "path": "/pricing",
                    "title": "Acme Pricing",
                    "purpose": "Transparent plans for startups",
                    "headings": ["Pro Plan", "Enterprise SLA"],
                    "facts": [
                        "Pro plan costs $49 per seat monthly with unlimited projects and webhooks."
                    ],
                    "pricing_snippets": ["Pro Plan: $49 / seat / month"],
                    "buttons": [{"text": "Start Free Trial", "testid": ""}],
                }
            ],
        },
        product_name="Acme SaaS",
        base_template=None,
    )
    assert ext_map["mode"] == "external"
    ans = answer_from_knowledge(ext_map, "How much does the Pro plan cost monthly?")
    assert ans["found"] is True
    assert "public website (/pricing)" in ans["source"] or "public pricing" in ans["source"]

    # 4. External URL normalization & private-host guard in explore_website
    from agent.tools.demo_tools import DemoToolExecutor

    u_ok, is_orb, u_err = DemoToolExecutor._normalize_external_url(
        "munchitnigeria.ng", "http://localhost:3001"
    )
    assert u_ok == "https://munchitnigeria.ng" and not is_orb and u_err is None
    _, _, priv_err = DemoToolExecutor._normalize_external_url(
        "http://127.0.0.1:8001", "http://localhost:3001"
    )
    assert priv_err is not None


async def test_auto_code_switching_detection_and_session() -> None:
    from agent.agents.session_runner import ConversationSession
    from agent.config import AgentConfig
    from agent.speech.language_router import detect_utterance_language
    from agent.state import CallState, EventBus

    assert detect_utterance_language("How far, show me the leads page abeg") == "pcm"
    assert detect_utterance_language("Ẹ káàrọ̀, fi Deals hàn mí") == "yo"
    assert detect_utterance_language("Biko show me leads") == "ig"
    assert detect_utterance_language("Sannu, nuna mini leads") == "ha"
    assert detect_utterance_language("नमस्ते, pricing क्या है?") == "hi"
    assert detect_utterance_language("Back to English please", current_lang="pcm") == "en-IN"
    assert detect_utterance_language("Speak Nigerian English", current_lang="en-IN") == "en-NG"
    # Neutral English questions mentioning language names must not falsely flip language
    assert detect_utterance_language("Do you support Yoruba and Hindi?") is None

    cfg = AgentConfig(mock_mode="on")
    bus = EventBus("code-switch-1")
    events: list[tuple[str, dict[str, object]]] = []

    async def _cap(evt: str, payload: dict[str, object]) -> None:
        inner = payload.get("data")
        events.append((evt, inner if isinstance(inner, dict) else payload))

    bus.subscribe(_cap)
    sess = ConversationSession(
        state=CallState(call_id="code-switch-1"),
        bus=bus,
        product_map=ORBIT_PRODUCT_MAP,
        config=cfg,
        enable_tts_audio=False,
    )
    res = await sess.handle_prospect_message("Abeg show me leads now")
    assert res["language"] == "pcm"
    assert sess.state.language == "pcm"
    assert any(evt == "language.switched" for evt, _ in events)


async def test_self_healing_skill_selector_recovery() -> None:
    from playwright.async_api import async_playwright

    from agent.browser.skills import execute_feature_skill

    feature: dict[str, object] = {
        "id": "add_lead",
        "name": "Add a New Lead",
        "page": "/leads",
        "safe": True,
        "steps": [
            {
                "action": "click",
                "target": {"testid": "new-lead-btn"},
                "say": "Opening the New Lead modal",
            }
        ],
    }
    repaired_events: list[dict[str, object]] = []

    async def _on_repaired(info: dict[str, object]) -> None:
        repaired_events.append(info)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.set_content(
            """
            <main>
              <button data-testid="delete-all-leads-btn">Delete All Leads</button>
              <button data-testid="create-prospect-btn" onclick="this.setAttribute('data-clicked','yes')">
                New Lead
              </button>
            </main>
            """
        )
        res = await execute_feature_skill(
            page,
            feature,
            base_url="about:blank",
            on_repaired=_on_repaired,
        )
        clicked = await page.get_by_test_id("create-prospect-btn").get_attribute("data-clicked")
        await browser.close()

    assert res.success is True
    assert res.repaired is True
    assert clicked == "yes"
    assert len(res.healed_steps) == 1
    assert res.healed_steps[0]["new_target"] == {"testid": "create-prospect-btn"}
    assert len(repaired_events) == 1
    steps_list = feature["steps"]
    assert isinstance(steps_list, list)
    assert steps_list[0]["target"] == {"testid": "create-prospect-btn"}


async def test_remote_co_browsing_click_and_guardrail() -> None:
    from playwright.async_api import async_playwright

    from agent.agents.session_runner import ConversationSession
    from agent.browser.controller import BrowserController
    from agent.config import AgentConfig
    from agent.state import CallState, EventBus

    cfg = AgentConfig(mock_mode="on")
    controller = BrowserController(cfg, base_url="about:blank")
    events: list[tuple[str, dict[str, object]]] = []
    bus = EventBus("remote-click-1")

    async def _cap(evt: str, payload: dict[str, object]) -> None:
        events.append((evt, payload))

    bus.subscribe(_cap)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1280, "height": 720})
        await page.set_content(
            """
            <main style="margin:0;padding:20px;">
              <button data-testid="safe-leads-btn"
                      style="position:fixed;left:40px;top:40px;width:160px;height:40px;"
                      onclick="this.setAttribute('data-clicked','ok')">Open Deals</button>
              <button data-testid="danger-delete-btn"
                      style="position:fixed;left:40px;top:140px;width:160px;height:40px;"
                      onclick="this.setAttribute('data-clicked','bad')">Delete All Leads</button>
            </main>
            """
        )
        controller._page = page
        sess = ConversationSession(
            state=CallState(call_id="remote-click-1"),
            bus=bus,
            product_map=ORBIT_PRODUCT_MAP,
            browser=controller,
            config=cfg,
            enable_tts_audio=False,
        )

        safe_res = await sess.handle_remote_click(80, 60)
        safe_attr = await page.get_by_test_id("safe-leads-btn").get_attribute("data-clicked")

        bad_res = await sess.handle_remote_click(80, 160)
        bad_attr = await page.get_by_test_id("danger-delete-btn").get_attribute("data-clicked")
        await browser.close()

    assert safe_res["ok"] is True
    assert safe_res["label"] == "Open Deals"
    assert safe_attr == "ok"
    assert bad_res["blocked"] is True
    assert bad_attr is None
    assert any(evt == "guardrail.blocked" for evt, _ in events)


async def test_voice_gender_customization_and_detection() -> None:
    from agent.agents.session_runner import ConversationSession
    from agent.config import AgentConfig
    from agent.speech.language_router import (
        deepgram_tts_model_for,
        detect_voice_gender_preference,
        sarvam_speaker_for,
    )
    from agent.speech.spitch_plugin import spitch_voice_for
    from agent.state import CallState, EventBus

    assert detect_voice_gender_preference("Can you use a male voice?") == "male"
    assert (
        detect_voice_gender_preference("Switch back to female voice", current_gender="male")
        == "female"
    )
    assert deepgram_tts_model_for("metamate", "male") == "aura-2-apollo-en"
    assert deepgram_tts_model_for("ava", "female") == "aura-2-luna-en"
    assert sarvam_speaker_for("metamate", "male") == "rahul"
    assert spitch_voice_for("yo", "metamate", "male") == "segun"

    cfg = AgentConfig(mock_mode="on")
    bus = EventBus("voice-pref-1")
    events: list[tuple[str, dict[str, object]]] = []

    async def _cap(evt: str, payload: dict[str, object]) -> None:
        inner = payload.get("data")
        events.append((evt, inner if isinstance(inner, dict) else payload))

    bus.subscribe(_cap)
    sess = ConversationSession(
        state=CallState(call_id="voice-pref-1"),
        bus=bus,
        product_map=ORBIT_PRODUCT_MAP,
        config=cfg,
        enable_tts_audio=False,
    )
    await sess.handle_prospect_message("Switch to a male voice please")
    assert sess.state.voice_gender == "male"
    assert any(
        evt == "voice.switched" and payload.get("gender") == "male" for evt, payload in events
    )


async def test_interpreter_mode_hindi_team_join_and_commitments() -> None:
    from pydantic import SecretStr

    from agent.agents.analyst import generate_call_report
    from agent.agents.session_runner import ConversationSession
    from agent.config import AgentConfig
    from agent.speech.tts_synthesize import synthesize_speech_b64
    from agent.state import CallState, EventBus

    cfg = AgentConfig(mock_mode="on")
    bus = EventBus("interp-hi-1")
    events: list[tuple[str, dict[str, object]]] = []

    async def _cap(evt: str, payload: dict[str, object]) -> None:
        inner = payload.get("data")
        events.append((evt, inner if isinstance(inner, dict) else payload))

    bus.subscribe(_cap)
    sess = ConversationSession(
        state=CallState(call_id="interp-hi-1", language="hi"),
        bus=bus,
        product_map=ORBIT_PRODUCT_MAP,
        config=cfg,
        enable_tts_audio=False,
    )

    intro_res = await sess.announce_human_joined("Rahul", "Sales")
    assert intro_res["interpreter_mode"] is True
    assert sess.state.interpreter_mode is True
    assert any(
        evt == "interpreter.started"
        and payload.get("prospect_lang") == "hi"
        and payload.get("team_lang") == "en-NG"
        for evt, payload in events
    )
    assert any(
        evt == "transcript.turn"
        and payload.get("audience") == "prospect"
        and payload.get("lang") == "hi"
        for evt, payload in events
    )
    assert any(
        evt == "transcript.turn"
        and payload.get("audience") == "team"
        and not payload.get("audio_b64")
        for evt, payload in events
    )

    events.clear()
    prospect_res = await sess.handle_prospect_message(
        "नमस्ते, इसकी कीमत कितनी है?",
        speaker_name="Rohan",
        speaker_role="prospect",
    )
    assert prospect_res["interpreter"] is True
    assert prospect_res["audience"] == "team"
    assert prospect_res["translated"].startswith("[EN] ")
    prospect_interp_turns = [
        payload
        for evt, payload in events
        if evt == "transcript.turn" and payload.get("role") == "interpreter"
    ]
    assert len(prospect_interp_turns) == 1
    assert prospect_interp_turns[0]["audience"] == "team"
    assert prospect_interp_turns[0].get("audio_b64") is None
    assert any(
        evt == "interpreter.turn" and payload.get("src") == "hi" and payload.get("to") == "team"
        for evt, payload in events
    )

    events.clear()
    team_res = await sess.handle_prospect_message(
        "We can approve a 10% discount on annual plans today.",
        speaker_name="Rahul",
        speaker_role="team",
    )
    assert team_res["interpreter"] is True
    assert team_res["audience"] == "prospect"
    team_interp_turns = [
        payload
        for evt, payload in events
        if evt == "transcript.turn" and payload.get("role") == "interpreter"
    ]
    assert len(team_interp_turns) == 1
    assert team_interp_turns[0]["audience"] == "prospect"
    assert team_interp_turns[0]["lang"] == "hi"
    assert any(
        evt == "human.commitment"
        and payload.get("person") == "Rahul"
        and "10% discount" in str(payload.get("text", ""))
        for evt, payload in events
    )

    # Wake phrase still reaches MetaMate directly during interpreter mode
    wake_res = await sess.handle_prospect_message(
        "MetaMate, show leads",
        speaker_name="Rahul",
        speaker_role="team",
    )
    assert wake_res.get("interpreter") is not True

    report = await generate_call_report(sess.state, ORBIT_PRODUCT_MAP)
    interp_rep = report["interpreter"]
    assert interp_rep["translated_turns"] == 2
    assert "hi" in interp_rep["languages"]
    assert "en-NG" in interp_rep["languages"]
    assert interp_rep["avg_translation_latency_ms"] >= 0.0
    assert len(interp_rep["human_commitments"]) == 1
    assert interp_rep["human_commitments"][0]["person"] == "Rahul"

    # Guardrail: unavailable Spitch TTS in Yoruba must not fall back to Deepgram English TTS
    auto_cfg = AgentConfig(
        mock_mode="auto",
        spitch_api_key=SecretStr(""),
        deepgram_api_key=SecretStr("dummy-key"),
    )
    no_audio, no_mime = await synthesize_speech_b64(
        "Ẹ káàrọ̀",
        language="yo",
        config=auto_cfg,
        allow_english_fallback=False,
    )
    assert no_audio is None and no_mime == ""


async def test_interpreter_mode_english_prospect_stays_quiet_and_tts_warning() -> None:
    from pydantic import SecretStr

    from agent.agents.session_runner import ConversationSession
    from agent.config import AgentConfig
    from agent.state import CallState, EventBus

    # 1. English-speaking prospect + team join stays in quiet mode (interpreter_mode False)
    cfg = AgentConfig(mock_mode="on")
    sess_en = ConversationSession(
        state=CallState(call_id="interp-en-1", language="en-NG"),
        bus=EventBus("interp-en-1"),
        product_map=ORBIT_PRODUCT_MAP,
        config=cfg,
        enable_tts_audio=False,
    )
    intro_en = await sess_en.announce_human_joined("Amaka", "Sales")
    assert intro_en["interpreter_mode"] is False
    assert sess_en.state.interpreter_mode is False
    turn_en = await sess_en.handle_prospect_message("Tell me about pricing")
    assert turn_en.get("quiet_mode") is True

    # Switching to Hindi while human is already joined activates Interpreter Mode
    await sess_en.executor.execute("set_language", {"code": "hi"})
    assert sess_en.state.interpreter_mode is True
    mid_switch = await sess_en.handle_prospect_message("मुझे प्राइसिंग बताइए")
    assert mid_switch.get("interpreter") is True
    assert mid_switch.get("audience") == "team"
    await sess_en.executor.execute("set_language", {"code": "en-NG"})
    assert sess_en.state.interpreter_mode is False

    # Also auto-activates if prospect suddenly speaks Hindi while teammate is in quiet mode
    auto_switch = await sess_en.handle_prospect_message("नमस्ते मुझे मदद चाहिए")
    assert sess_en.state.interpreter_mode is True
    assert auto_switch.get("interpreter") is True

    # 2. Missing Spitch key for Yoruba delivers captions only + single tts_unavailable warning
    yo_cfg = AgentConfig(
        mock_mode="auto",
        spitch_api_key=SecretStr(""),
        deepgram_api_key=SecretStr("dummy-dg-key"),
    )
    yo_bus = EventBus("interp-yo-1")
    yo_events: list[tuple[str, dict[str, object]]] = []

    async def _cap_yo(evt: str, payload: dict[str, object]) -> None:
        inner = payload.get("data")
        yo_events.append((evt, inner if isinstance(inner, dict) else payload))

    yo_bus.subscribe(_cap_yo)
    sess_yo = ConversationSession(
        state=CallState(call_id="interp-yo-1", language="yo"),
        bus=yo_bus,
        product_map=ORBIT_PRODUCT_MAP,
        config=yo_cfg,
        enable_tts_audio=True,
    )
    await sess_yo.announce_human_joined("Rahul", "Sales")
    warnings = [e for e in yo_events if e[0] == "interpreter.tts_unavailable"]
    assert len(warnings) == 1
    assert warnings[0][1]["language"] == "yo"
    # Second turn still suppresses duplicate warning while keeping captions-only flag
    yo_turn = await sess_yo._interpret_turn(
        "Welcome to Orbit CRM", role_norm="team", speaker="Rahul"
    )
    assert yo_turn["tts_unavailable"] is True
    assert yo_turn["audio_b64"] is None
    assert sum(1 for e in yo_events if e[0] == "interpreter.tts_unavailable") == 1


def test_guardrail_word_stems_without_substring_false_positives() -> None:
    from agent.crawler.crawl import _is_skipped_link

    must_block = [
        "deleting all leads",
        "account deletion",
        "removal of every deal",
        "erase the pipeline",
        "wipe all deals",
        "purging old records",
        "Clear all leads",
        "Log out",
        "Sign out",
        "btnLogOut",
        "Archive this lead",
        "Deactivate user",
        "Revoke access",
        "Send email to all leads",
        "reset-workspace-btn",
        "parẹ́ gbogbo leads",
    ]
    for text in must_block:
        assert check_action_allowed(text).allowed is False, text
    must_allow = [
        "Compare Starter and Growth",
        "Prepare a proposal",
        "Transparent pricing",
        "Share of pipeline by region",
        "Can I drag and drop deals between stages?",
        "Clear all filters",
        "Show all leads",
        "Export CSV",
    ]
    for text in must_allow:
        assert check_action_allowed(text).allowed is True, text

    # Crawler never follows logout links and never auto-marks export/logout controls safe.
    assert _is_skipped_link("/logout") and _is_skipped_link("/auth/sign-out")
    assert _is_skipped_link("/session", "Log out") and not _is_skipped_link("/leads", "Leads")
    pmap = build_product_map_from_crawl(
        {
            "pages": [
                {
                    "path": "/reports",
                    "title": "Reports",
                    "purpose": "Revenue reports",
                    "buttons": [
                        {"text": "Export CSV", "testid": "export-reports-btn"},
                        {"text": "Log out", "testid": "logout-btn"},
                        {"text": "Archive", "testid": "archive-btn"},
                    ],
                }
            ]
        },
        product_name="Orbit CRM",
    )
    feats = {f["id"]: f for f in pmap["features"]}
    assert feats["export_csv"]["safe"] is False
    assert "log_out" not in feats and "archive" not in feats


def test_knowledge_grounding_pricing_faq_and_third_party() -> None:
    def ask(q: str) -> dict[str, object]:
        return answer_from_knowledge(ORBIT_PRODUCT_MAP, q)

    # Price / plan questions come from public plans (price + includes), not a stray FAQ hit.
    plans = ask("What are your pricing plans?")
    assert plans["found"] is True and plans["source"] == "approved_plans"
    assert "₦45,000" in str(plans["answer"]) and "₦95,000" in str(plans["answer"])
    growth = ask("What does the Growth plan cost?")
    assert growth["found"] is True and str(growth["answer"]).startswith("Growth: ₦95,000")
    assert ask("How much does it cost for 20 users?")["found"] is True
    sso = ask("Do you support SSO?")
    assert sso["found"] is True and "SSO" in str(sso["answer"])
    # Discounts are human judgement; unknown third-party products are never "found".
    assert ask("Can I get a discount for 50 seats?")["found"] is False
    assert ask("Does it work with WhatsApp?")["found"] is False
    assert ask("Can it sync with Pipedrive?")["found"] is False
    assert ask("Is Orbit SOC2 certified?")["found"] is False
    paystack = ask("Do you integrate with Paystack?")
    assert paystack["found"] is True and "Paystack" in str(paystack["answer"])
    slack = ask("Does Orbit integrate with Slack and Google Calendar?")
    assert slack["found"] is True and "Slack" in str(slack["answer"])
    # FAQ matches on the approved question with a coverage threshold.
    onboarding = ask("How long does onboarding take?")
    assert onboarding["found"] is True and "48 hours" in str(onboarding["answer"])
    assert ask("Is Starter enough for a 10 person team?")["source"] != "human-approved"
    assert set(plans) == {"found", "answer", "source", "context_json"}


async def test_dynamic_planner_rechecks_resolved_element_and_prefers_exact_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from playwright.async_api import async_playwright

    import agent.browser.dynamic_planner as dp

    async def _fake_plan(**_kwargs: object) -> UiActionPlan:
        return UiActionPlan.model_validate(
            {
                "steps": [{"action": "click", "text_hint": "All Leads", "say": "Opening leads"}],
                "done": True,
                "summary": "Opened all leads",
            }
        )

    monkeypatch.setattr(dp, "_plan_ui_steps", _fake_plan)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1280, "height": 720})
        # Only the destructive control matches "All Leads" loosely -> blocked, never clicked.
        await page.set_content(
            '<button onclick="window.__deleted = true">Delete All Leads</button>'
        )
        blocked = await execute_dynamic_goal(
            page, "show all leads", base_url="http://localhost:3001", current_page="/leads"
        )
        deleted = await page.evaluate("() => Boolean(window.__deleted)")
        # With an exact "All Leads" control present, the exact match wins over the substring.
        await page.set_content(
            '<button onclick="window.__deleted = true">Delete All Leads</button>'
            '<button onclick="window.__opened = true">All Leads</button>'
        )
        exact = await execute_dynamic_goal(
            page, "show all leads", base_url="http://localhost:3001", current_page="/leads"
        )
        state = await page.evaluate("() => [Boolean(window.__deleted), Boolean(window.__opened)]")
        await browser.close()

    assert blocked.blocked is True and deleted is False
    assert exact.success is True and state == [False, True]


async def test_remote_click_guards_title_and_never_reads_input_values() -> None:
    from playwright.async_api import async_playwright

    from agent.browser.controller import BrowserController
    from agent.config import AgentConfig

    controller = BrowserController(AgentConfig(mock_mode="on"), base_url="about:blank")
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1280, "height": 720})
        await page.set_content(
            """
            <button title="Delete" style="position:fixed;left:40px;top:40px;width:40px;height:40px;"
                    onclick="window.__deleted = true">x</button>
            <a href="/logout" style="position:fixed;left:40px;top:140px;width:80px;height:30px;"
               onclick="window.__loggedOut = true; return false;">Bye</a>
            <input data-testid="contact-field" placeholder="Contact"
                   style="position:fixed;left:40px;top:240px;width:200px;height:30px;" />
            """
        )
        await page.get_by_test_id("contact-field").fill("seyi@lagos.example")
        controller._page = page
        icon_res = await controller.remote_click_at(60, 60)
        link_res = await controller.remote_click_at(80, 155)
        field_res = await controller.remote_click_at(100, 255)
        flags = await page.evaluate(
            "() => [Boolean(window.__deleted), Boolean(window.__loggedOut)]"
        )
        await browser.close()

    assert icon_res["blocked"] is True and link_res["blocked"] is True
    assert flags == [False, False]
    assert field_res["ok"] is True
    assert "seyi@lagos.example" not in str(field_res)
