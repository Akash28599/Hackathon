"""Plain page scrolling on request ("scroll down", "go to the bottom", "go to Pricing").

Scrolling only moves the view: it never clicks, types or changes the page. A glide to the top
or bottom moves one step at a time, so "stop" halts it where the viewer is looking.

Many apps (Orbit CRM included) scroll an inner container rather than the window, so every
helper here first finds the element that actually scrolls.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any, Literal

logger = logging.getLogger(__name__)

ScrollDirection = Literal["down", "up", "top", "bottom"]

_GLIDE_STEP_SEC = 0.28
_MAX_GLIDE_STEPS = 40

# Defines window.__mmScroller(): the element that scrolls the main content.
_FIND_SCROLLER_JS = """
() => {
    if (window.__mmScroller) return;
    window.__mmScroller = () => {
        const doc = document.scrollingElement || document.documentElement;
        if (doc && doc.scrollHeight - doc.clientHeight > 8) return doc;
        let best = null;
        let bestArea = 0;
        for (const el of document.querySelectorAll("body *")) {
            if (el.scrollHeight - el.clientHeight <= 8) continue;
            const st = window.getComputedStyle(el);
            if (!/(auto|scroll|overlay)/.test(st.overflowY)) continue;
            const r = el.getBoundingClientRect();
            const area = r.width * r.height;
            if (area > bestArea) { best = el; bestArea = area; }
        }
        return best || doc;
    };
}
"""

_POSITION_JS = """
() => {
    const el = window.__mmScroller();
    return {
        y: Math.round(el.scrollTop),
        max: Math.max(0, el.scrollHeight - el.clientHeight),
        view: el === (document.scrollingElement || document.documentElement)
            ? window.innerHeight : el.clientHeight,
    };
}
"""

_SCROLL_TO_JS = """
([top, smooth]) => {
    const el = window.__mmScroller();
    el.scrollTo({ top, behavior: smooth ? "smooth" : "instant" });
}
"""

_FREEZE_JS = """
() => {
    if (!window.__mmScroller) return;
    const el = window.__mmScroller();
    el.scrollTo({ top: el.scrollTop, behavior: "instant" });
}
"""

# Finds a heading or labelled region whose text matches the request and brings it into view.
_SECTION_JS = """
(wanted) => {
    const norm = (s) => (s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
    const target = norm(wanted);
    if (!target) return null;
    const candidates = Array.from(document.querySelectorAll(
        "h1, h2, h3, h4, [role='heading'], section[aria-label], [data-testid], legend, caption"
    ));
    let best = null;
    let bestScore = 0;
    for (const el of candidates) {
        const r = el.getBoundingClientRect();
        if (r.width === 0 && r.height === 0) continue;
        const label = norm(el.getAttribute("aria-label") || el.innerText || el.getAttribute("data-testid"));
        if (!label || label.length > 80) continue;
        let score = 0;
        if (label === target) score = 3;
        else if (label.startsWith(target) || label.includes(` ${target}`) || label.includes(target)) score = 2;
        else if (target.split(" ").every((w) => label.includes(w))) score = 1;
        if (/^h[1-4]$/i.test(el.tagName)) score += 0.5;
        if (score > bestScore) { best = el; bestScore = score; }
    }
    if (!best) return null;
    best.scrollIntoView({ behavior: "smooth", block: "start" });
    return (best.getAttribute("aria-label") || best.innerText || "").replace(/\\s+/g, " ").trim().slice(0, 80);
}
"""

# The heading and the text of what is on screen right now, for "explain this section".
_SECTION_IN_VIEW_JS = """
(limit) => {
    const vh = window.innerHeight;
    const vw = window.innerWidth;
    const inView = (r) => r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw && r.height > 0;
    // An open dialog (a form or modal) is what the viewer is looking at.
    const dialogs = Array.from(document.querySelectorAll("[role='dialog'], [aria-modal='true']"))
        .filter((d) => { const r = d.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
    const root = dialogs.length ? dialogs[dialogs.length - 1] : document.body;
    const headings = Array.from(root.querySelectorAll("h1, h2, h3, h4, [role='heading']"))
        .filter((h) => !h.closest("nav, aside, [role='navigation']"))
        .map((h) => ({ h, r: h.getBoundingClientRect() }))
        .filter(({ h, r }) => r.width > 0 && r.height > 0 && (h.innerText || "").trim());
    let heading = "";
    // The first heading in the upper part of the screen; else the last one scrolled past.
    const onScreen = headings.find(({ r }) => r.top >= 0 && r.top <= vh * 0.6);
    if (onScreen) heading = onScreen.h.innerText;
    else {
        const above = headings.filter(({ r }) => r.top < 0);
        if (above.length) heading = above[above.length - 1].h.innerText;
    }
    const parts = [];
    let total = 0;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const range = document.createRange();
    while (walker.nextNode() && total < limit) {
        const node = walker.currentNode;
        const text = (node.textContent || "").replace(/\\s+/g, " ").trim();
        if (!text) continue;
        const parent = node.parentElement;
        if (!parent || parent.closest("script, style, noscript, #metamate-spotlight-root, nav, aside, header, footer, [role='navigation'], [role='banner'], [role='contentinfo']")) continue;
        const st = window.getComputedStyle(parent);
        if (st.visibility === "hidden" || st.display === "none") continue;
        range.selectNodeContents(node);
        if (!inView(range.getBoundingClientRect())) continue;
        parts.push(text);
        total += text.length + 1;
    }
    return {
        heading: (heading || "").replace(/\\s+/g, " ").trim().slice(0, 80),
        text: parts.join(" ").slice(0, limit),
    };
}
"""


# Brings an element (a landing-page section) to the top of the view, below any sticky header.
_SCROLL_TO_ELEMENT_JS = """
(selector) => {
    const el = document.querySelector(selector);
    if (!el) return false;
    const scroller = window.__mmScroller();
    const doc = document.scrollingElement || document.documentElement;
    const top = scroller === doc ? 0 : scroller.getBoundingClientRect().top;
    const header = Array.from(document.querySelectorAll("header, nav")).find((h) => {
        const st = window.getComputedStyle(h);
        return (st.position === "sticky" || st.position === "fixed") && h.getBoundingClientRect().top <= 0;
    });
    const offset = header ? header.getBoundingClientRect().height + 8 : 8;
    const y = scroller.scrollTop + el.getBoundingClientRect().top - top - offset;
    scroller.scrollTo({ top: Math.max(0, y), behavior: "smooth" });
    return true;
}
"""


async def scroll_to_element(page: Any, selector: str) -> None:
    """Scroll so ``selector`` sits at the top of the view; raises if it is not on the page."""
    await _ensure_helpers(page)
    if not await page.evaluate(_SCROLL_TO_ELEMENT_JS, selector):
        raise LookupError(f"Section not found: {selector}")
    await asyncio.sleep(0.7)


async def _ensure_helpers(page: Any) -> None:
    await page.evaluate(_FIND_SCROLLER_JS)


async def scroll_position(page: Any) -> dict[str, int]:
    """Current scroll offset, the furthest it can go, and the visible height."""
    await _ensure_helpers(page)
    raw = await page.evaluate(_POSITION_JS)
    return {
        "y": int(raw.get("y") or 0),
        "max": int(raw.get("max") or 0),
        "view": int(raw.get("view") or 720),
    }


async def freeze_scroll(page: Any) -> None:
    """Stop a smooth scroll in progress exactly where it is."""
    try:
        await page.evaluate(_FREEZE_JS)
    except Exception:
        return


async def section_in_view(page: Any, *, limit: int = 600) -> dict[str, str]:
    """{"heading", "text"} of the part of the page the viewer is looking at."""
    try:
        raw = await page.evaluate(_SECTION_IN_VIEW_JS, limit)
    except Exception:
        return {"heading": "", "text": ""}
    if not isinstance(raw, dict):
        return {"heading": "", "text": ""}
    return {"heading": str(raw.get("heading") or ""), "text": str(raw.get("text") or "")}


async def scroll_viewport(
    page: Any,
    *,
    direction: ScrollDirection = "down",
    section: str = "",
    stop: Callable[[], bool] | None = None,
    on_frame: Callable[[], Awaitable[Any]] | None = None,
) -> dict[str, Any]:
    """Scroll the page as asked and report where the view ended up."""

    def _stopped() -> bool:
        return bool(stop and stop())

    async def _frame() -> None:
        if on_frame is not None:
            try:
                await on_frame()
            except Exception:
                return

    try:
        await _ensure_helpers(page)
        before = await scroll_position(page)
        found = ""
        if section.strip():
            found = str(await page.evaluate(_SECTION_JS, section.strip()) or "")
            if not found:
                return {
                    "ok": True,
                    "success": False,
                    "message": f"I couldn't find a '{section.strip()}' section on this page.",
                    "scroll_y": before["y"],
                }
            await asyncio.sleep(0.45)
        elif direction in ("down", "up"):
            delta = int(before["view"] * 0.8) * (1 if direction == "down" else -1)
            target = max(0, min(before["max"], before["y"] + delta))
            await page.evaluate(_SCROLL_TO_JS, [target, True])
            await asyncio.sleep(0.45)
        else:
            # Glide one step at a time so "stop" freezes it where the viewer is looking.
            step = max(120, int(before["view"] * 0.55))
            for _ in range(_MAX_GLIDE_STEPS):
                if _stopped():
                    await freeze_scroll(page)
                    break
                pos = await scroll_position(page)
                goal = pos["max"] if direction == "bottom" else 0
                if abs(pos["y"] - goal) <= 2:
                    break
                nxt = (
                    min(goal, pos["y"] + step) if direction == "bottom" else max(0, pos["y"] - step)
                )
                await page.evaluate(_SCROLL_TO_JS, [nxt, True])
                await asyncio.sleep(_GLIDE_STEP_SEC)
                await _frame()
        after = await scroll_position(page)
        await _frame()
        moved = after["y"] != before["y"]
        at_edge = (direction in ("down", "bottom") and after["y"] >= after["max"]) or (
            direction in ("up", "top") and after["y"] <= 0
        )
        # Messages are spoken as they are when the scroll did not happen.
        if found:
            message = f"Scrolled to {found}."
        elif moved:
            message = f"Scrolled {direction}."
        elif after["max"] <= 0:
            message = "This page already fits on the screen, so there's nothing more to scroll."
        elif at_edge:
            message = (
                "We're already at the bottom of this page."
                if direction in ("down", "bottom")
                else "We're already at the top of this page."
            )
        else:
            message = "This page didn't scroll."
        return {
            "ok": True,
            "success": moved or bool(found),
            "stopped": _stopped(),
            "message": message,
            "section": found,
            "scroll_y": after["y"],
            "at_bottom": after["y"] >= after["max"],
            "at_top": after["y"] <= 0,
        }
    except Exception as exc:
        logger.warning("Scroll failed (%s)", type(exc).__name__)
        return {"ok": False, "success": False, "message": "Scrolling didn't work on this page."}


_EDGE_RE = re.compile(
    r"\b(?:scroll|go|jump|take me|move)\s+(?:all\s+the\s+way\s+)?(?:down\s+|up\s+)?(?:to\s+)?"
    r"(?:the\s+)?(?P<edge>top|bottom|end)(?:\s+of\s+(?:the|this)\s+page)?\b"
    r"|\b(?P<edge2>top|bottom)\s+of\s+(?:the|this)\s+page\b",
    re.IGNORECASE,
)
_SECTION_RE = re.compile(
    r"\b(?:scroll|go|jump|take me|move)\s+(?:down\s+|up\s+)?to\s+(?:the\s+)?"
    r"(?P<section>[a-z0-9][a-z0-9 &'-]{1,40}?)\s+(?:section|part|area|block)\b",
    re.IGNORECASE,
)
_STEP_RE = re.compile(
    r"\bscroll(?:\s+(?:it|the\s+page|this\s+page|a\s+(?:bit|little)))?\s+(?P<dir>down|up)\b"
    r"|\b(?:page|move)\s+(?P<dir2>down|up)\b",
    re.IGNORECASE,
)


def parse_scroll_request(text: str) -> tuple[ScrollDirection, str, tuple[int, int]] | None:
    """Read a plain scroll request: (direction, section, matched span) or None.

    "scroll down", "go to the bottom", "scroll to the pricing section". The span lets a caller
    drop the scroll clause before reading the rest ("go to leads and scroll down").
    """
    m = _SECTION_RE.search(text)
    if m:
        section = m.group("section").strip()
        if section.lower() not in {"top", "bottom", "end", "next", "previous", "last", "first"}:
            return "down", section, m.span()
    m = _EDGE_RE.search(text)
    if m:
        edge = (m.group("edge") or m.group("edge2") or "").lower()
        return ("top" if edge == "top" else "bottom"), "", m.span()
    m = _STEP_RE.search(text)
    if m:
        direction = (m.group("dir") or m.group("dir2") or "down").lower()
        return ("up" if direction == "up" else "down"), "", m.span()
    return None
