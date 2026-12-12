"""Build a structured Product Map JSON from crawled pages (Scout)."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from ..browser.guardrail import (
    check_action_allowed,
    check_external_site_action,
    needs_human_curation,
)

logger = logging.getLogger("metamate.crawler.build_map")


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "feature"


# A line only counts as a price if it reads like one: a prize or a "win ₦150,000" is not a plan.
_PRICE_CONTEXT = re.compile(
    r"(?:/|\bper\s+)(?:month|mo|year|yr|annum|user|seat|agent)\b|\bmonthly\b|\bannually\b|"
    r"\b(?:plan|pricing|subscription|starter|basic|pro|premium|business|enterprise|free\s+trial)\b",
    re.IGNORECASE,
)
# Carousel, menu and pagination controls are not features worth demoing.
_UI_CHROME_CONTROL = re.compile(
    r"^(?:go\s+to\s+slide|slide\s*\d|scroll\s+(?:left|right|up|down)|next|previous|prev|"
    r"close|open\s+menu|menu|toggle|dismiss|accept(?:\s+all)?\s*cookies?|[✕×x<>‹›«»]|\d+)\b",
    re.IGNORECASE,
)


def _repeated_text(pages: list[dict[str, Any]]) -> set[str]:
    """Headings/lines found on most pages are site chrome (menus, footers), not content."""
    if len(pages) < 3:
        return set()
    counts: dict[str, int] = {}
    for page in pages:
        seen = {
            str(t).strip()
            for t in [*(page.get("headings") or []), *(page.get("facts") or [])]
            if str(t).strip()
        }
        for text in seen:
            counts[text] = counts.get(text, 0) + 1
    return {text for text, n in counts.items() if n > len(pages) / 2}


_MAX_WALK_SECTIONS = 4  # sections narrated per page, after the top of the page
_SECTION_LEADS = ("Further down,", "Below that,", "Next on this page,", "After that,")
_PLACEHOLDER_PURPOSE = re.compile(r"^(?:interactive screen for|explore)\b", re.IGNORECASE)
# Carousel and widget labels that sometimes sit in heading tags. Whole-heading matches only, so
# real sections such as "3 easy steps", "Next generation learning" or "Menu" are kept.
_WIDGET_HEADING = re.compile(
    r"^(?:go\s+to\s+slide\s*\d+|slide\s*\d+(?:\s+of\s+\d+)?|\d+|previous|prev|next|close)$",
    re.IGNORECASE,
)


def _spoken_snippet(text: str, limit: int = 180) -> str:
    """Trim page copy to what one spoken line can carry, ending on a sentence when possible."""
    clean = " ".join(str(text).split())
    if len(clean) <= limit:
        return clean
    cut = clean[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if end >= 60:
        return cut[: end + 1]
    return cut.rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _section_walk(
    page: dict[str, Any], *, title: str, purpose: str, chrome_text: set[str]
) -> list[dict[str, Any]]:
    """`point` steps that scroll to each section of a crawled page and say what it holds.

    Every line is built only from the page's own heading and copy (never invented). The first
    line is the top of the page; the rest follow the page from top to bottom.
    """
    sections = [
        s
        for s in page.get("sections") or []
        if isinstance(s, dict)
        and str(s.get("heading", "")).strip()
        and str(s.get("heading", "")).strip() not in chrome_text
        and not _WIDGET_HEADING.match(str(s.get("heading", "")).strip())
    ]
    if not sections:
        return []

    steps: list[dict[str, Any]] = []
    about = purpose if purpose and not _PLACEHOLDER_PURPOSE.match(purpose) else ""
    spoken_bodies = {_spoken_snippet(about).lower()} if about else set()
    intro = sections[0] if str(sections[0].get("level", "")) == "h1" else None
    if intro is not None:
        head = str(intro["heading"]).strip()
        body = _spoken_snippet(about or str(intro.get("text") or ""))
        spoken_bodies.add(body.lower())
        say = f"Here at the top: {head}." + (f" {body}" if body else "")
        steps.append(_point_step(head, say))
        sections = sections[1:]

    for idx, sec in enumerate(sections[:_MAX_WALK_SECTIONS]):
        head = str(sec["heading"]).strip()
        body = _spoken_snippet(str(sec.get("text") or ""))
        if body.lower() in spoken_bodies:
            body = ""
        spoken_bodies.add(body.lower())
        lead = "First on this page," if not steps else _SECTION_LEADS[idx % len(_SECTION_LEADS)]
        say = f"{lead} {head}: {body}" if body else f"{lead} the {head} section."
        steps.append(_point_step(head, say))
    return steps


def _point_step(heading: str, say: str) -> dict[str, Any]:
    return {
        "action": "point",
        "target": {"role": "heading", "name": heading},
        "label": heading if len(heading) <= 60 else f"{heading[:59]}…",
        "say": say,
    }


def _site_summary(website_facts: list[dict[str, Any]]) -> str:
    """The site's own first descriptive sentence, so the greeting says what it actually is."""
    for wf in website_facts:
        for fact in wf.get("facts") or []:
            text = " ".join(str(fact).split())
            if len(text) >= 40:
                return text if len(text) <= 220 else f"{text[:219]}…"
    return ""


def build_product_map_from_crawl(
    crawl_data: dict[str, Any],
    *,
    product_name: str = "Orbit CRM",
    base_template: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Merge crawled screens/buttons with curated base_template features instead of overwriting them."""
    template = base_template or {}

    pages_out: list[dict[str, str]] = []
    website_facts: list[dict[str, Any]] = list(template.get("website_facts", []) or [])
    plans_out: list[dict[str, Any]] = list(template.get("plans", []) or [])
    seen_paths: set[str] = set()
    for existing_page in template.get("pages", []) or []:
        p_path = str(existing_page.get("path", "")).strip() or "/"
        if p_path in seen_paths:
            continue
        seen_paths.add(p_path)
        pages_out.append(
            {
                "path": p_path,
                "title": str(existing_page.get("title", p_path)),
                "purpose": str(existing_page.get("purpose", f"Explore {p_path}")),
            }
        )

    features_out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_testids: set[str] = set()
    covered_nav_paths: set[str] = set()

    for existing_feat in template.get("features", []) or []:
        fid = str(existing_feat.get("id", "")).strip()
        if not fid or fid in seen_ids:
            continue
        feat_copy = dict(existing_feat)
        features_out.append(feat_copy)
        seen_ids.add(fid)
        steps = list(feat_copy.get("steps") or [])
        if len(steps) == 1 and feat_copy.get("page"):
            covered_nav_paths.add(str(feat_copy["page"]).strip())
        for step in steps:
            tid = str((step.get("target") or {}).get("testid") or "").strip()
            if tid and len(steps) <= 2:
                seen_testids.add(tid)

    crawled_pages = list(crawl_data.get("pages", []) or [])
    chrome_text = _repeated_text(crawled_pages)
    is_external = base_template is None
    for page in crawled_pages:
        path = str(page.get("path", "/")).strip() or "/"
        title = str(page.get("title", path))
        purpose = str(page.get("purpose", f"Explore {title}"))
        if path not in seen_paths:
            seen_paths.add(path)
            pages_out.append({"path": path, "title": title, "purpose": purpose})

        facts = [
            str(f).strip()
            for f in (page.get("facts") or [])
            if str(f).strip() and str(f).strip() not in chrome_text
        ]
        headings = [
            str(h).strip()
            for h in (page.get("headings") or [])
            if str(h).strip() and str(h).strip() not in chrome_text
        ]
        if facts or headings:
            website_facts.append(
                {
                    "source_url": path,
                    "title": title,
                    "headings": headings[:6],
                    "facts": facts[:14],
                }
            )
        if base_template is None:
            for p_line in page.get("pricing_snippets", []) or []:
                line = str(p_line).strip()
                if line and _PRICE_CONTEXT.search(line) and len(plans_out) < 5:
                    plans_out.append(
                        {
                            "name": f"Plan ({path})",
                            "public_price": line[:160],
                            "includes": [f"Extracted from public page {path}"],
                        }
                    )

        # Create primary navigation feature only if no curated feature already opens this screen.
        nav_id = _slugify(f"open_{path.strip('/') or 'home'}")
        if nav_id not in seen_ids and path not in covered_nav_paths:
            seen_ids.add(nav_id)
            covered_nav_paths.add(path)
            # Word/stem guard: /logout, /account/delete, /billing ... never become nav features.
            guard = check_action_allowed(f"{nav_id} {title} {path}", safe=False)
            if guard.allowed:
                nav_testid = f"nav-{path.strip('/').split('/')[0] or 'home'}"
                nav_feature: dict[str, Any] = {
                    "id": nav_id,
                    "name": title,
                    "page": path,
                    "description": purpose,
                    "benefit": f"Gives your team fast live visibility into {title}.",
                    "personas": ["sales manager", "founder", "operations"],
                    "steps": [
                        {
                            "action": "goto",
                            "target": {"path": path, "testid": nav_testid},
                            "say": f"Opening {title}",
                        }
                    ],
                    "safe": True,
                }
                # A real website is read top to bottom: walk its sections, not just the top.
                walk = (
                    _section_walk(page, title=title, purpose=purpose, chrome_text=chrome_text)
                    if is_external
                    else []
                )
                if walk:
                    nav_feature["steps"].extend(walk)
                    nav_feature["walk"] = True
                features_out.append(nav_feature)

        # Extract safe interactive button workflows found on the screen.
        for btn in page.get("buttons", []):
            label = str(btn.get("text", "")).strip()
            testid = str(btn.get("testid", "")).strip()
            if not label and not testid:
                continue
            if is_external and _UI_CHROME_CONTROL.match(label or testid):
                continue
            # Logout / archive / delete / billing controls are dropped by the word-stem guard.
            guard = check_action_allowed(f"{label} {testid}", safe=False)
            if not guard.allowed:
                continue
            # On a real website, never offer a button that submits, joins or signs anyone up.
            if is_external and not check_external_site_action(f"{label} {testid}").allowed:
                continue
            fid = _slugify(label or testid)
            if fid in seen_ids or (testid and testid in seen_testids):
                continue
            seen_ids.add(fid)
            if testid:
                seen_testids.add(testid)
            target = {"testid": testid} if testid else {"text": label}
            features_out.append(
                {
                    "id": fid,
                    "name": label or testid,
                    "page": path,
                    "description": f"Interactive workflow for '{label or testid}' on {title}.",
                    "benefit": f"Accelerates {label or testid} directly inside {title}.",
                    "personas": ["sales rep", "sales manager"],
                    "steps": [
                        {"action": "goto", "target": {"path": path}, "say": f"Opening {title}"},
                        {"action": "click", "target": target, "say": f"Clicking {label or testid}"},
                    ],
                    # Export/download controls stay listed but are NOT auto-safe: they run through
                    # the guardrail on every step and are left out of auto tours until curated.
                    "safe": not needs_human_curation(f"{label} {testid}"),
                }
            )

    return {
        "product": product_name,
        "target_url": crawl_data.get("root_url", ""),
        "mode": "external" if base_template is None else "orbit",
        "blocked_by_bot": bool(crawl_data.get("blocked_by_bot", False)),
        "summary": template.get("summary")
        or _site_summary(website_facts)
        or f"Public website overview of {product_name} learned from {len(pages_out)} live pages.",
        "pages": pages_out,
        "features": features_out,
        "website_facts": website_facts[:16],
        "plans": plans_out,
        "approved_faq": template.get("approved_faq", []),
        "objections": template.get("objections", []),
    }


async def enrich_product_map_descriptions(
    product_map: dict[str, Any],
    *,
    llm_router: Any | None = None,
    curated_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Use smart LLM when configured to write tailored descriptions and benefits for newly crawled features."""
    if llm_router is None:
        return product_map
    providers = llm_router.config.available_llm_providers()
    if not providers or providers[0] == "mock":
        return product_map

    preserve = curated_ids or set()
    candidates = [
        {
            "id": str(f.get("id", "")),
            "name": str(f.get("name", "")),
            "page": str(f.get("page", "")),
            "current_description": str(f.get("description", "")),
        }
        for f in product_map.get("features", [])
        if str(f.get("id", "")) not in preserve
    ]
    if not candidates:
        return product_map

    prompt = (
        "You are Scout, writing concise B2B product map descriptions from discovered UI controls.\n"
        'Return ONLY valid JSON mapping each feature id to {"description": string, "benefit": string}.\n'
        "Keep each description and benefit to 1 crisp sentence grounded strictly in the control name and page."
    )
    try:
        res = await llm_router.complete_turn(
            system_prompt=prompt,
            messages=[
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "product": product_map.get("product", "Orbit CRM"),
                            "features": candidates[:15],
                        },
                        ensure_ascii=False,
                    ),
                }
            ],
            tools=None,
            tier="smart",
            max_tokens=1100,
        )
        raw = res.text.strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.DOTALL).strip()
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            parsed = json.loads(raw[start : end + 1])
            if isinstance(parsed, dict):
                for feat in product_map.get("features", []):
                    fid = str(feat.get("id", ""))
                    item = parsed.get(fid)
                    if isinstance(item, dict):
                        if item.get("description"):
                            feat["description"] = str(item["description"]).strip()
                        if item.get("benefit"):
                            feat["benefit"] = str(item["benefit"]).strip()
    except Exception as exc:
        logger.debug("Scout LLM enrichment skipped (%s)", type(exc).__name__)
    return product_map
