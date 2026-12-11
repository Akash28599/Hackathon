"""MetaMate demoing itself: a curated map of its own public web app.

When a prospect asks MetaMate to demo MetaMate (its landing page URL, or "demo yourself"),
crawling the site only finds the landing page plus admin login walls (Setup, Team Console,
Analytics). This map walks the public landing page section by section, using only what the
page itself says, and describes the admin screens in approved FAQ answers instead of opening
them: they hold real call data, so they are never shown to a prospect.
"""

from __future__ import annotations

import copy
import re
from typing import Any
from urllib.parse import urlparse

from ..config import AgentConfig, get_agent_config

SELF_DEMO_RE = re.compile(
    r"\b(?:metamate|meta mate|your own (?:app|application|product|site|website|platform)"
    r"|yourself|this (?:app|platform) itself)\b",
    re.IGNORECASE,
)


def _section(
    feature_id: str,
    name: str,
    selector: str,
    description: str,
    benefit: str,
    say: str,
    *,
    tour: bool = True,
) -> dict[str, Any]:
    return {
        "id": feature_id,
        "name": name,
        "page": "/",
        "description": description,
        "benefit": benefit,
        "personas": ["founder", "sales leader", "product marketer"],
        "steps": [
            {
                "action": "scroll",
                "target": {"path": "/", "selector": selector},
                "say": say,
            }
        ],
        "safe": True,
        "tour": tour,
    }


_METAMATE_MAP: dict[str, Any] = {
    "product": "MetaMate",
    "mode": "self",
    "summary": (
        "MetaMate is an AI sales specialist that joins a live call, drives the real product on a "
        "shared screen, answers from approved knowledge in the prospect's language, and brings "
        "a human teammate into the same call when judgement is needed."
    ),
    "pages": [
        {
            "path": "/",
            "title": "MetaMate home",
            "purpose": "Public landing page: what MetaMate does, how it works, integrations, plans",
        },
    ],
    "features": [
        _section(
            "mm_overview",
            "MetaMate overview",
            "#hero",
            "An AI sales specialist that gives interactive product demos 24/7: it engages "
            "prospects, navigates the product, answers questions and turns interest into "
            "qualified opportunities",
            "Every website visitor can get a live demo straight away, at any hour.",
            "Here's the MetaMate home page",
        ),
        _section(
            "mm_why",
            "Why MetaMate",
            "#features",
            "Four capabilities: interactive demos in the real application with a guided "
            "pointer, multilingual conversations (Nigerian English, Pidgin, Yorùbá, Hausa, Igbo "
            "and Hindi), human handoff inside the same call, and analytics on engagement, "
            "confusion, BANT and next steps",
            "Demos, languages, human help and insight in one AI sales team.",
            "Moving to why MetaMate",
        ),
        _section(
            "mm_how_it_works",
            "How it works",
            "#how-it-works",
            "Three steps: Engage (prospects start an instant video demo from your website), "
            "Demonstrate (MetaMate guides them in the real product, answers approved FAQs and "
            "shows ROI) and Convert (it captures BANT, logs the next step, or brings in a human). "
            "The dashboard beside it is a sample workspace preview, not live figures",
            "From visitor to qualified lead without scheduling a call.",
            "Here's how it works",
        ),
        _section(
            "mm_integrations",
            "Integrations",
            "#integrations",
            "Slack and custom APIs are live; Salesforce, HubSpot, Zoho CRM and Microsoft Teams "
            "are listed as coming soon on this page",
            "It plugs into the tools your team already uses.",
            "Now the integrations",
        ),
        _section(
            "mm_scenarios",
            "Representative scenarios",
            "#testimonials",
            "Three illustrative scenarios (labelled as illustrative demos, not real customer "
            "quotes) showing after-hours demos, briefed human handoffs, and automatic call "
            "reports with Naira proposals",
            "Shows where MetaMate fits in a sales team's day.",
            "These are representative scenarios",
        ),
        _section(
            "mm_plans",
            "Plans",
            "#pricing",
            "Three plans: Starter (basic AI agent, limited sessions, basic analytics), Growth "
            "(MetaMate and Ava, CRM and calendar routing, advanced analytics and proposals, "
            "multilingual support) and Enterprise (custom agents, unlimited sessions, dedicated "
            "support, advanced guardrails). Prices are configured per workspace, billed in Naira; "
            "there is no public list price",
            "Pick the tier that matches your demo volume.",
            "Here are the plans",
        ),
        {
            "id": "mm_start_demo",
            "name": "Start a live demo",
            "page": "/",
            "description": (
                "The Try Live Demo form: name, company, optional work email and team size, an "
                "optional website URL to demo, the preferred language and the agent's voice"
            ),
            "benefit": "A prospect starts a live AI demo in seconds, with no scheduling.",
            "personas": ["founder", "sales leader"],
            "steps": [
                {
                    "action": "click",
                    "target": {"testid": "start-live-demo-btn"},
                    "say": "Opening the Try Live Demo form",
                }
            ],
            "safe": True,
            "tour": False,
        },
    ],
    "plans": [
        {
            "name": "Starter",
            "public_price": "Configured per workspace (no public list price)",
            "includes": ["Basic AI agent", "Limited demo sessions", "Basic analytics"],
        },
        {
            "name": "Growth",
            "public_price": "Configured per seat and session volume (no public list price)",
            "includes": [
                "MetaMate + Ava AI agents",
                "CRM integrations and calendar routing",
                "Advanced analytics and proposals",
                "Multilingual support (EN-NG, Pidgin, Yorùbá, Hausa, Igbo, Hindi)",
            ],
        },
        {
            "name": "Enterprise",
            "public_price": "Custom deployment",
            "includes": [
                "Custom AI agents",
                "Unlimited sessions",
                "Dedicated support",
                "Advanced security and guardrails",
            ],
        },
    ],
    "approved_faq": [
        {
            "q": "What is the Setup page?",
            "a": (
                "Setup is the admin area where a team pastes their product URL so MetaMate "
                "learns it automatically, reviews the product map it builds, stores demo login "
                "details server-side, and sets which teammate handles which topic. It is "
                "admin-only, so I describe it rather than open it here."
            ),
            "source": "human-approved",
        },
        {
            "q": "What is the Team Console?",
            "a": (
                "The Team Console is where teammates receive handoff alerts with a briefing on "
                "the prospect, join the live call, see live coaching hints, and send commands "
                "such as show a feature so the AI drives the screen while they talk. It is "
                "admin-only, so I describe it rather than open it."
            ),
            "source": "human-approved",
        },
        {
            "q": "What does the analytics dashboard show?",
            "a": (
                "After each call MetaMate writes a report: a summary, the questions asked, "
                "where the prospect got confused, objections, handoffs, the next step and owner, "
                "plus a follow-up email draft and a proposal. The dashboard rolls these up across "
                "calls. It holds real call data, so it is admin-only and I don't open it here."
            ),
            "source": "human-approved",
        },
        {
            "q": "How does the human handoff work?",
            "a": (
                "When a question needs human judgement, such as discounts, contracts or custom "
                "requirements, MetaMate picks the right teammate, alerts them with a join link "
                "and a briefing, keeps demoing while they join, and introduces them in the same "
                "call. If they are busy it proposes a meeting time instead."
            ),
            "source": "human-approved",
        },
        {
            "q": "What does the live call room look like?",
            "a": (
                "The call room shows the product live on the main stage, the AI's orb, captions "
                "in the prospect's language, a Talk to a human button and a text chat fallback. "
                "You're in it right now."
            ),
            "source": "human-approved",
        },
        {
            "q": "Which languages does MetaMate speak?",
            "a": (
                "Nigerian English, Nigerian Pidgin, Yorùbá, Hausa, Igbo and Hindi, and it can "
                "switch mid-call when you ask."
            ),
            "source": "human-approved",
        },
        {
            "q": "Are the testimonials and logos real customers?",
            "a": (
                "No. The scenarios on the page are labelled illustrative, and the page uses "
                "fictional demo data only."
            ),
            "source": "human-approved",
        },
    ],
    "objections": [],
}


def _host_port(url: str) -> tuple[str, int | None]:
    parsed = urlparse(url if "://" in url else f"https://{url}")
    return (parsed.hostname or "").lower(), parsed.port


def metamate_site_urls(config: AgentConfig | None = None) -> list[str]:
    cfg = config or get_agent_config()
    urls = [cfg.web_url] + [u.strip() for u in cfg.metamate_site_urls.split(",")]
    return [u.rstrip("/") for u in urls if u.strip()]


def is_metamate_url(url: str, config: AgentConfig | None = None) -> bool:
    """True when ``url`` is MetaMate's own web app (local or deployed)."""
    if not url.strip():
        return False
    host, port = _host_port(url.strip())
    return any(_host_port(site) == (host, port) for site in metamate_site_urls(config))


def metamate_product_map(url: str = "", config: AgentConfig | None = None) -> dict[str, Any]:
    """A fresh copy of the self-demo map, pointed at ``url`` (default: the first known site)."""
    built = copy.deepcopy(_METAMATE_MAP)
    sites = metamate_site_urls(config)
    built["target_url"] = (url.strip().rstrip("/") or sites[0]) + "/"
    return built
