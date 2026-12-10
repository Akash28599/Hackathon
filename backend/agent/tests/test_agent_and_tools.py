"""Unit and eval tests for MetaMate agent tools, guardrails, crawler map builder, and 25 eval scenarios."""

from __future__ import annotations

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
