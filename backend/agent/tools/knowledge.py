"""Approved product map and FAQ lookup helpers (zero hallucination guardrail)."""

from __future__ import annotations

import json
import re
from typing import Any

_FACT_CHARS = 220
_FACTS_BUDGET = 2200


def _website_facts_text(product_map: dict[str, Any]) -> list[str]:
    """Facts read from the public website, capped so the voice prompt stays small."""
    # Take facts from every page in turn, so one long home page can't use up the budget.
    per_page: list[tuple[str, list[str]]] = []
    for wf in product_map.get("website_facts", []) or []:
        title = str(wf.get("title") or wf.get("source_url") or "page").strip()
        snippets = [str(h).strip() for h in (wf.get("headings") or [])[:1]] + [
            str(f).strip() for f in (wf.get("facts") or [])[:6]
        ]
        snippets = [s for s in dict.fromkeys(snippets) if s]
        if snippets:
            per_page.append((title, snippets))
    lines: list[str] = []
    used = 0
    for rank in range(max((len(s) for _, s in per_page), default=0)):
        for title, snippets in per_page:
            if rank >= len(snippets):
                continue
            snippet = snippets[rank]
            snippet = snippet if len(snippet) <= _FACT_CHARS else f"{snippet[: _FACT_CHARS - 1]}…"
            line = f"- ({title}) {snippet}"
            if used + len(line) > _FACTS_BUDGET:
                return lines
            used += len(line)
            lines.append(line)
    return lines


def compact_product_map_text(product_map: dict[str, Any]) -> str:
    """Build a compact voice-loop representation (feature id + 1 line) to fit free-tier limits."""
    external = product_map.get("mode") == "external"
    lines = [
        f"Product: {product_map.get('product', 'Orbit CRM')} - {product_map.get('summary', '')}",
    ]
    if external and product_map.get("target_url"):
        lines.append(f"Website: {product_map.get('target_url')}")

    facts = _website_facts_text(product_map)
    if facts:
        lines.append("What its pages say (your only source on what this product is and does):")
        lines.extend(facts)

    if external:
        pages = product_map.get("pages", []) or []
        if pages:
            lines.append("Pages found:")
            for page in pages[:10]:
                lines.append(f"- {page.get('path')}: {page.get('title')}")
        # Crawled feature descriptions are written from button labels alone, so only the
        # id, name and page are given here; what a screen does comes from the facts above.
        lines.append("Screens you can open with show_feature (id: name, page):")
        for feat in (product_map.get("features", []) or [])[:16]:
            lines.append(f"- {feat.get('id')}: {feat.get('name')} ({feat.get('page')})")
    else:
        lines.append("Features:")
        for feat in product_map.get("features", []):
            lines.append(
                f"- {feat.get('id')}: {feat.get('name')} ({feat.get('page')}) — {feat.get('benefit', '')}"
            )

    plans = product_map.get("plans", [])
    if plans:
        lines.append(
            "Prices seen on its pages (quote as written, say where they came from):"
            if external
            else "Public Plans:"
        )
        for plan in plans:
            lines.append(f"- {plan.get('name')}: {plan.get('public_price')}")

    faqs = product_map.get("approved_faq", [])
    if faqs:
        lines.append("Approved FAQ:")
        for item in faqs[:8]:
            lines.append(f"- Q: {item.get('q')} | A: {item.get('a')}")

    return "\n".join(lines)


def find_feature(product_map: dict[str, Any], feature_id: str) -> dict[str, Any] | None:
    """Match feature by exact ID or fuzzy substring of ID/name."""
    features: list[dict[str, Any]] = list(product_map.get("features") or [])
    needle = feature_id.strip().lower()
    for feat in features:
        if str(feat.get("id", "")).lower() == needle:
            return feat
    for feat in features:
        if needle in str(feat.get("id", "")).lower() or needle in str(feat.get("name", "")).lower():
            return feat
    return None


_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "you",
        "your",
        "can",
        "how",
        "does",
        "are",
        "this",
        "that",
        "with",
        "from",
        "have",
        "what",
        "will",
        "not",
        "all",
        "into",
        "any",
        "our",
        "out",
        "use",
    }
)


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


_SPECIALIZED_QUERY_TERMS = frozenset(
    {
        "sap",
        "erp",
        "netsuite",
        "workday",
        "salesforce",
        "hubspot",
        "zoho",
        "iso",
        "hipaa",
        "pci",
        "gdpr",
        "soc2",
        "sso",
        "saml",
        "crypto",
        "blockchain",
        "bitcoin",
        "hardware",
        "drones",
        "oauth",
        "webhook",
        "webhooks",
    }
)


# Third-party products/integrations prospects commonly name. A question naming one is answered
# only from an approved entry that names it too; otherwise found=False (offer a human / BA).
_THIRD_PARTY_TERMS = frozenset(
    {
        "whatsapp",
        "paystack",
        "flutterwave",
        "interswitch",
        "remita",
        "moniepoint",
        "opay",
        "stripe",
        "paypal",
        "quickbooks",
        "xero",
        "sage",
        "odoo",
        "oracle",
        "pipedrive",
        "zapier",
        "mailchimp",
        "sendgrid",
        "twilio",
        "termii",
        "gmail",
        "outlook",
        "zoom",
        "jira",
        "trello",
        "asana",
        "notion",
        "shopify",
        "linkedin",
        "facebook",
        "instagram",
        "telegram",
    }
)

# Words that carry no topic signal for FAQ/feature matching.
_GENERIC_WORDS = frozenset(
    {
        "support",
        "supports",
        "supported",
        "offer",
        "offers",
        "provide",
        "provides",
        "work",
        "works",
        "there",
        "which",
        "when",
        "where",
        "why",
        "who",
        "also",
        "just",
        "like",
        "please",
        "tell",
        "about",
        "know",
        "want",
        "need",
        "able",
        "get",
        "way",
        "its",
        "was",
        "were",
        "has",
        "had",
        "did",
        "would",
        "could",
        "should",
        "may",
        "might",
        "they",
        "them",
        "their",
        "much",
        "many",
    }
)

_INTEGRATION_RE = re.compile(
    r"\b(?:integrat\w*|connect\w*|sync\w*|plug-?ins?|compatible|api|"
    r"work(?:s|ing)?\s+with|hook\s+(?:it\s+)?up|link\s+(?:up\s+)?with)\b",
    re.IGNORECASE,
)
_PRICING_RE = re.compile(
    r"\b(?:prices?|pricing|priced|costs?|plans?|tiers?|subscriptions?|fees?|how\s+much|"
    r"per\s+(?:user|seat|month)|monthly)\b",
    re.IGNORECASE,
)
# Negotiation is human judgement (sales), never answered from the map.
_NEGOTIATION_RE = re.compile(
    r"\b(?:discount\w*|negotiat\w*|cheaper|coupon\w*|promo\w*|rebate\w*|waive\w*|"
    r"(?:custom|special|best|lower)\s+(?:price|pricing|rate|deal|offer))\b",
    re.IGNORECASE,
)
_PRICE_OBJECTION_RE = re.compile(
    r"\b(?:expensive|costly|pricey|afford\w*|too\s+(?:high|much)|over\s+budget)\b", re.IGNORECASE
)
# Pricing words that never identify a specific plan.
_PRICING_WORDS = frozenset(
    {
        "price",
        "prices",
        "pricing",
        "priced",
        "cost",
        "costs",
        "plan",
        "plans",
        "tier",
        "tiers",
        "subscription",
        "subscriptions",
        "fee",
        "fees",
        "per",
        "user",
        "users",
        "seat",
        "seats",
        "month",
        "monthly",
        "year",
        "yearly",
        "annual",
        "annually",
    }
)

_NOT_FOUND: dict[str, Any] = {
    "found": False,
    "answer": (
        "I don't know that — it isn't in my approved product information, and I don't "
        "want to guess. I can bring in a teammate who can answer it accurately."
    ),
    "source": "none",
}


def _not_found() -> dict[str, Any]:
    return dict(_NOT_FOUND)


def _found(answer: str, source: str) -> dict[str, Any]:
    return {
        "found": True,
        "answer": answer,
        "source": source,
        "context_json": json.dumps({"answer": answer, "source": source}),
    }


def _plan_answer(plan: dict[str, Any]) -> str:
    """One plan with its public price and what it includes (crawler placeholders skipped)."""
    includes = [
        str(i) for i in (plan.get("includes") or []) if not str(i).startswith("Extracted from")
    ]
    text = f"{plan.get('name')}: {plan.get('public_price')}"
    return f"{text}. Includes: {', '.join(includes)}." if includes else text


def _named_terms(question: str, ignore: set[str]) -> set[str]:
    """Third-party product names in the question (known list + capitalised names in an
    integration question, e.g. "Does it sync with Pipedrive?")."""
    words = _tokens(question)
    named = words & (_THIRD_PARTY_TERMS | _SPECIALIZED_QUERY_TERMS)
    if _INTEGRATION_RE.search(question):
        for cap in re.findall(r"\b[A-Z][A-Za-z0-9]+\b", question):
            low = cap.lower()
            if (
                len(low) > 2
                and low not in ignore
                and low not in _STOPWORDS
                and low not in _GENERIC_WORDS
                and not _INTEGRATION_RE.search(cap)
            ):
                named.add(low)
    return named


def answer_from_knowledge(product_map: dict[str, Any], question: str) -> dict[str, Any]:
    """Answer strictly from approved FAQ, public plans, objections, features or website facts.

    Grounding rules (no guessing):
    - FAQ entries match on their QUESTION text with a coverage threshold (not stray answer words).
    - Price / plan / cost questions are answered from `plans` (public_price + includes).
    - Discount / negotiation questions are never answered here (human judgement -> sales).
    - A question naming a third-party product or integration is answered only by an entry that
      names it too; integration questions ignore marketing `benefit` copy. Otherwise found=False.
    """
    product_tokens = _tokens(str(product_map.get("product", "")))
    content = {
        w
        for w in _tokens(question)
        if len(w) > 2
        and w not in _STOPWORDS
        and w not in _GENERIC_WORDS
        and w not in product_tokens
    }
    if not content or _NEGOTIATION_RE.search(question):
        return _not_found()

    named = _named_terms(question, product_tokens)
    is_integration = bool(_INTEGRATION_RE.search(question))
    n = len(content)
    # FAQ must cover >= 60% of the question's content words (at least 2 when there are 2+).
    faq_need = 1 if n <= 1 else max(2, -(-3 * n // 5))
    min_score = 2 if n >= 3 else 1
    plans: list[dict[str, Any]] = list(product_map.get("plans") or [])
    plan_source = (
        "from public pricing" if product_map.get("mode") == "external" else "approved_plans"
    )

    def _names_ok(hay: set[str]) -> bool:
        return named <= hay

    # 1. Pricing questions -> public plans (price objections -> approved objection answer).
    if plans and _PRICING_RE.search(question):
        if _PRICE_OBJECTION_RE.search(question):
            for obj in product_map.get("objections", []) or []:
                if str(obj.get("type", "")).lower() == "price" and obj.get("approved_answer"):
                    return _found(str(obj["approved_answer"]), "approved_objections")
        plan_hays = [
            _tokens(
                f"{p.get('name', '')} {p.get('public_price', '')} {' '.join(p.get('includes') or [])}"
            )
            for p in plans
        ]
        if named and not any(_names_ok(h) for h in plan_hays):
            return _not_found()
        specific = {w for w in content if w not in _PRICING_WORDS and not w.isdigit()}
        best_idx, best_hits = -1, 0
        for idx, plan in enumerate(plans):
            if not _names_ok(plan_hays[idx]):
                continue
            hits = len(specific & _tokens(f"{plan.get('name', '')} {plan.get('public_price', '')}"))
            if hits > best_hits:
                best_idx, best_hits = idx, hits
        if best_idx >= 0:
            return _found(_plan_answer(plans[best_idx]), plan_source)
        if not named:
            summary = "; ".join(f"{p.get('name')}: {p.get('public_price')}" for p in plans)
            return _found(f"Public plans: {summary}.", plan_source)

    best_score = 0
    best_answer: str | None = None
    best_source = "approved_faq"

    def _consider(score: int, need: int, hay: set[str], answer: str, source: str) -> None:
        nonlocal best_score, best_answer, best_source
        if score >= need and score > best_score and _names_ok(hay):
            best_score, best_answer, best_source = score, answer, source

    # 2. Approved FAQ: match the approved QUESTION, not incidental words in its answer.
    for faq in product_map.get("approved_faq", []) or []:
        q_hay = _tokens(str(faq.get("q", "")))
        full_hay = q_hay | _tokens(str(faq.get("a", "")))
        _consider(
            len(content & q_hay),
            faq_need,
            full_hay,
            str(faq.get("a", "")),
            str(faq.get("source", "human-approved")),
        )

    for obj in product_map.get("objections", []) or []:
        hay_tokens = _tokens(f"{obj.get('type', '')} {obj.get('approved_answer', '')}")
        _consider(
            len(content & hay_tokens),
            min_score,
            hay_tokens,
            str(obj.get("approved_answer", "")),
            "approved_objections",
        )

    for feat in product_map.get("features", []) or []:
        core = f"{feat.get('name', '')} {feat.get('description', '')}"
        # Marketing copy ("Never lose a WhatsApp lead") is not evidence of an integration.
        hay_tokens = _tokens(core if is_integration else f"{core} {feat.get('benefit', '')}")
        _consider(
            len(content & hay_tokens),
            min_score,
            hay_tokens,
            f"{feat.get('name')}: {feat.get('description')} ({feat.get('benefit')})",
            "product_map",
        )

    # Public crawled website facts ("Explore any website" mode) with strict source tagging.
    for wf in product_map.get("website_facts", []) or []:
        src_label = f"from public website ({wf.get('source_url') or '/'})"
        snippets = [str(x) for x in (wf.get("facts") or [])] + [
            str(h) for h in (wf.get("headings") or [])
        ]
        for snippet in snippets:
            hay_tokens = _tokens(f"{wf.get('title', '')} {snippet}")
            _consider(
                len(content & hay_tokens),
                min_score,
                hay_tokens,
                f"{snippet} [Source: {src_label}]",
                src_label,
            )

    # Plan inclusions answer feature-tier questions ("Do you support SSO?" -> Enterprise).
    for plan in plans:
        hay_tokens = _tokens(
            f"{plan.get('name', '')} {plan.get('public_price', '')} {' '.join(plan.get('includes') or [])}"
        )
        _consider(len(content & hay_tokens), min_score, hay_tokens, _plan_answer(plan), plan_source)

    if not best_answer:
        return _not_found()
    return _found(best_answer, best_source)
