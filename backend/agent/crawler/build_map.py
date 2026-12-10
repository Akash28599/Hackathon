"""Build a structured Product Map JSON from crawled pages (Scout)."""

from __future__ import annotations

import re
from typing import Any

from ..browser.guardrail import check_action_allowed


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "feature"


def build_product_map_from_crawl(
    crawl_data: dict[str, Any],
    *,
    product_name: str = "Orbit CRM",
    base_template: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Convert raw Playwright crawl output into a validated Product Map JSON."""
    pages_out: list[dict[str, str]] = []
    features_out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for page in crawl_data.get("pages", []):
        path = str(page.get("path", "/"))
        title = str(page.get("title", path))
        purpose = str(page.get("purpose", f"Explore {title}"))
        pages_out.append({"path": path, "title": title, "purpose": purpose})

        # Create primary navigation feature for each discovered screen.
        nav_id = _slugify(f"open_{path.strip('/') or 'home'}")
        if nav_id not in seen_ids:
            seen_ids.add(nav_id)
            guard = check_action_allowed(f"{nav_id} {title} {path}", safe=False)
            if guard.allowed:
                nav_testid = f"nav-{path.strip('/').split('/')[0] or 'home'}"
                features_out.append(
                    {
                        "id": nav_id,
                        "name": title,
                        "page": path,
                        "description": purpose,
                        "benefit": f"Helps teams work faster inside {title}.",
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
                )

        # Extract safe interactive button workflows found on the screen.
        for btn in page.get("buttons", []):
            label = str(btn.get("text", "")).strip()
            testid = str(btn.get("testid", "")).strip()
            if not label and not testid:
                continue
            guard = check_action_allowed(f"{label} {testid}", safe=False)
            if not guard.allowed:
                continue
            fid = _slugify(label or testid)
            if fid in seen_ids:
                continue
            seen_ids.add(fid)
            target = {"testid": testid} if testid else {"text": label}
            features_out.append(
                {
                    "id": fid,
                    "name": label or testid,
                    "page": path,
                    "description": f"Interactive action '{label or testid}' on {title}.",
                    "benefit": f"Streamlines {label or testid} directly inside {title}.",
                    "personas": ["sales rep", "sales manager"],
                    "steps": [
                        {"action": "goto", "target": {"path": path}, "say": f"Opening {title}"},
                        {"action": "click", "target": target, "say": f"Clicking {label or testid}"},
                    ],
                    "safe": True,
                }
            )

    template = base_template or {}
    return {
        "product": product_name,
        "summary": template.get("summary")
        or f"Auto-discovered product map for {product_name} ({len(pages_out)} pages, {len(features_out)} features).",
        "pages": pages_out,
        "features": features_out,
        "plans": template.get("plans", []),
        "approved_faq": template.get("approved_faq", []),
        "objections": template.get("objections", []),
    }
