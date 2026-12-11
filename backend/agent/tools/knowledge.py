"""Approved product map and FAQ lookup helpers (zero hallucination guardrail)."""

from __future__ import annotations

import json
import re
from typing import Any


def compact_product_map_text(product_map: dict[str, Any]) -> str:
    """Build a compact voice-loop representation (feature id + 1 line) to fit free-tier limits."""
    lines = [
        f"Product: {product_map.get('product', 'Orbit CRM')} - {product_map.get('summary', '')}",
        "Features:",
    ]
    for feat in product_map.get("features", []):
        lines.append(
            f"- {feat.get('id')}: {feat.get('name')} ({feat.get('page')}) — {feat.get('benefit', '')}"
        )

    plans = product_map.get("plans", [])
    if plans:
        lines.append("Public Plans:")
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


def answer_from_knowledge(product_map: dict[str, Any], question: str) -> dict[str, Any]:
    """Answer strictly from approved FAQ, public plans, or matching features with strong overlap."""
    q_words = {w for w in _tokens(question) if len(w) > 2 and w not in _STOPWORDS}
    special_terms = q_words & _SPECIALIZED_QUERY_TERMS
    min_score = 2 if len(q_words) >= 3 else 1

    best_score = 0
    best_answer: str | None = None
    best_source = "approved_faq"
    best_hay: set[str] = set()

    for faq in product_map.get("approved_faq", []):
        hay_tokens = _tokens(f"{faq.get('q', '')} {faq.get('a', '')}")
        score = len(q_words & hay_tokens)
        if (
            score >= min_score
            and (not special_terms or (special_terms & hay_tokens))
            and score > best_score
        ):
            best_score = score
            best_answer = str(faq.get("a", ""))
            best_source = str(faq.get("source", "human-approved"))
            best_hay = hay_tokens

    for obj in product_map.get("objections", []):
        hay_tokens = _tokens(f"{obj.get('type', '')} {obj.get('approved_answer', '')}")
        score = len(q_words & hay_tokens)
        if (
            score >= min_score
            and (not special_terms or (special_terms & hay_tokens))
            and score > best_score
        ):
            best_score = score
            best_answer = str(obj.get("approved_answer", ""))
            best_source = "approved_objections"
            best_hay = hay_tokens

    for feat in product_map.get("features", []):
        hay_tokens = _tokens(
            f"{feat.get('name', '')} {feat.get('description', '')} {feat.get('benefit', '')}"
        )
        score = len(q_words & hay_tokens)
        if special_terms and not (special_terms & hay_tokens):
            continue
        if score >= min_score and score > best_score:
            best_score = score
            best_answer = f"{feat.get('name')}: {feat.get('description')} ({feat.get('benefit')})"
            best_source = "product_map"
            best_hay = hay_tokens

    # Search public crawled website facts (used in "Explore any website" mode) with strict source tagging.
    for wf in product_map.get("website_facts", []) or []:
        src_path = str(wf.get("source_url") or "/")
        src_label = f"from public website ({src_path})"
        snippets = [str(s) for s in (wf.get("facts") or [])] + [
            str(h) for h in (wf.get("headings") or [])
        ]
        for snippet in snippets:
            hay_tokens = _tokens(f"{wf.get('title', '')} {snippet}")
            score = len(q_words & hay_tokens)
            if special_terms and not (special_terms & hay_tokens):
                continue
            if score >= min_score and score > best_score:
                best_score = score
                best_answer = f"{snippet} [Source: {src_label}]"
                best_source = src_label
                best_hay = hay_tokens

    for plan in product_map.get("plans", []) or []:
        plan_text = f"{plan.get('name', '')} {plan.get('public_price', '')} {' '.join(plan.get('includes') or [])}"
        hay_tokens = _tokens(plan_text)
        score = len(q_words & hay_tokens)
        if special_terms and not (special_terms & hay_tokens):
            continue
        if score >= min_score and score > best_score:
            best_score = score
            best_answer = f"{plan.get('name')}: {plan.get('public_price')}"
            best_source = (
                "from public pricing" if product_map.get("mode") == "external" else "approved_plans"
            )
            best_hay = hay_tokens

    if (
        best_score < min_score
        or not best_answer
        or (special_terms and not (special_terms & best_hay))
    ):
        return {
            "found": False,
            "answer": (
                "I don't know that — it isn't in my approved product information, and I don't "
                "want to guess. I can bring in a teammate who can answer it accurately."
            ),
            "source": "none",
        }

    return {
        "found": True,
        "answer": best_answer,
        "source": best_source,
        "context_json": json.dumps({"answer": best_answer, "source": best_source}),
    }
