"""Playwright async product crawler discovering pages, controls, headings, facts, and pricing."""

from __future__ import annotations

import logging
import re
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[dict[str, Any]], Awaitable[None]]

_BOT_CHALLENGE_PATTERNS = (
    "verify you are human",
    "just a moment...",
    "checking your browser",
    "cf-browser-verification",
    "attention required! | cloudflare",
    "recaptcha",
    "hcaptcha",
    "turnstile",
)


async def _fetch_sitemap_urls(origin: str, netloc: str, limit: int = 8) -> list[str]:
    """Quickly fetch sitemap.xml routes on the same domain when available."""
    found: list[str] = []
    try:
        async with httpx.AsyncClient(timeout=3.5, follow_redirects=True) as client:
            resp = await client.get(f"{origin}/sitemap.xml")
            if resp.status_code != 200 or "<loc>" not in resp.text:
                return []
            locs = re.findall(r"<loc>\s*(https?://[^<\s]+)\s*</loc>", resp.text)
            for u in locs:
                parsed = urlparse(u)
                if parsed.netloc == netloc and not _is_skipped_link(parsed.path or "/"):
                    found.append(f"{origin}{parsed.path or '/'}")
                    if len(found) >= limit:
                        break
    except Exception:
        return []
    return found


# Links the crawler must never follow: visiting them ends the demo session (logout) or
# re-opens the login form. Matches /logout, /log-out, /signout, /sign_out, /auth/logoff ...
_SESSION_LINK_RE = re.compile(r"\b(?:log|sign)[\s_-]?(?:out|off)\b", re.IGNORECASE)


def _is_skipped_link(path: str, text: str = "") -> bool:
    """True for login/logout-style links (by path or visible link text) the crawler must skip."""
    if path.rstrip("/") == "/login":
        return True
    return bool(_SESSION_LINK_RE.search(path.replace("/", " ")) or _SESSION_LINK_RE.search(text))


def _looks_like_bot_block(title: str, body_text: str) -> bool:
    hay = f"{title} {body_text[:900]}".lower()
    return any(pat in hay for pat in _BOT_CHALLENGE_PATTERNS)


async def crawl_product(
    start_url: str,
    *,
    demo_user: str = "",
    demo_pass: str = "",
    max_pages: int = 10,
    on_progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Crawl Orbit CRM or any public SaaS site starting at start_url and emit discovery events."""
    parsed_root = urlparse(start_url)
    origin = f"{parsed_root.scheme}://{parsed_root.netloc}"
    visited: set[str] = set()
    queue: deque[str] = deque([start_url])
    pages: list[dict[str, Any]] = []
    blocked_by_bot = False

    for sm_url in await _fetch_sitemap_urls(origin, parsed_root.netloc):
        if sm_url not in queue:
            queue.append(sm_url)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1280, "height": 720})
        page = await context.new_page()

        # Optional pre-login ONLY when demo credentials were supplied by site owner.
        if demo_user and demo_pass:
            try:
                await page.goto(f"{origin}/login", wait_until="domcontentloaded", timeout=6000)
                email_loc = page.get_by_test_id("login-email")
                if await email_loc.is_visible(timeout=1200):
                    await email_loc.fill(demo_user)
                    await page.get_by_test_id("login-password").fill(demo_pass)
                    await page.get_by_test_id("login-submit").click(timeout=4000)
                    await page.wait_for_load_state("domcontentloaded", timeout=4000)
                else:
                    pwd_loc = page.locator('input[type="password"]:visible').first
                    if await pwd_loc.is_visible(timeout=800):
                        usr_loc = page.locator(
                            'input[type="email"]:visible, input[type="text"]:visible'
                        ).first
                        if await usr_loc.is_visible(timeout=800):
                            await usr_loc.fill(demo_user)
                        await pwd_loc.fill(demo_pass)
                        btn_loc = page.locator(
                            'button[type="submit"]:visible, button:has-text("Log in"):visible, button:has-text("Sign in"):visible'
                        ).first
                        if await btn_loc.is_visible(timeout=800):
                            await btn_loc.click(timeout=3500)
                            await page.wait_for_load_state("domcontentloaded", timeout=3500)
            except Exception:
                pass

        while queue and len(pages) < max_pages:
            target_url = queue.popleft()
            norm = urlparse(target_url).path or "/"
            if norm in visited or _is_skipped_link(norm):
                continue
            visited.add(norm)

            try:
                await page.goto(target_url, wait_until="domcontentloaded", timeout=8500)
                await page.wait_for_timeout(350)
                title = (await page.title()) or norm
                info = await page.evaluate(
                    """() => {
                        const bodyText = (document.body?.innerText || '').slice(0, 1500);
                        const h1 = document.querySelector('h1, h2')?.textContent?.trim() || '';
                        const desc = document.querySelector('meta[name="description"]')?.getAttribute('content')
                            || document.querySelector('p')?.textContent?.trim()?.slice(0, 200) || '';
                        const headings = Array.from(document.querySelectorAll('h1, h2, h3'))
                            .map(el => (el.innerText || '').replace(/\\s+/g, ' ').trim())
                            .filter(t => t.length > 2 && t.length < 140)
                            .slice(0, 10);
                        const snippets = Array.from(document.querySelectorAll('p, li'))
                            .map(el => (el.innerText || '').replace(/\\s+/g, ' ').trim())
                            .filter(t => t.length >= 28 && t.length <= 240)
                            .slice(0, 14);
                        const priceLines = Array.from(document.querySelectorAll('section, div, article, li'))
                            .map(el => (el.innerText || '').replace(/\\s+/g, ' ').trim())
                            .filter(t => t.length >= 12 && t.length <= 220 && /[$₦€£]|\\b(?:per month|\\bmo\\b|starter|growth|enterprise|pro plan)\\b/i.test(t))
                            .slice(0, 6);
                        const links = Array.from(document.querySelectorAll('a[href]')).map(a => ({
                            href: a.getAttribute('href') || '',
                            text: (a.innerText || '').trim().slice(0, 50),
                            testid: a.getAttribute('data-testid') || '',
                        }));
                        const buttons = Array.from(document.querySelectorAll('button, [role="button"]')).map(b => ({
                            text: (b.innerText || b.getAttribute('aria-label') || '').trim().slice(0, 50),
                            testid: b.getAttribute('data-testid') || '',
                        })).filter(b => b.text || b.testid);
                        const inputs = Array.from(document.querySelectorAll('input, select, textarea')).map(i => ({
                            name: i.getAttribute('name') || i.getAttribute('placeholder') || '',
                            testid: i.getAttribute('data-testid') || '',
                        })).filter(i => i.name || i.testid);
                        return { bodyText, h1, desc, headings, snippets, priceLines, links, buttons, inputs };
                    }"""
                )
                if _looks_like_bot_block(title, str(info.get("bodyText", ""))):
                    blocked_by_bot = True
                    logger.warning("Crawl encountered bot/CAPTCHA protection on %s", target_url)
                    break
            except Exception as exc:
                logger.warning("Crawl skipped %s (%s)", norm, type(exc).__name__)
                continue

            page_entry = {
                "path": norm,
                "title": info.get("h1") or title,
                "purpose": info.get("desc") or f"Interactive screen for {norm}",
                "headings": info.get("headings", [])[:8],
                "facts": info.get("snippets", [])[:10],
                "pricing_snippets": info.get("priceLines", [])[:6],
                "buttons": info.get("buttons", [])[:12],
                "inputs": info.get("inputs", [])[:12],
                "links": info.get("links", [])[:20],
            }
            pages.append(page_entry)

            if on_progress:
                await on_progress({"event": "page_found", "page": page_entry, "count": len(pages)})

            for link in info.get("links", []):
                href = str(link.get("href", ""))
                if not href or href.startswith("#") or href.startswith("mailto:"):
                    continue
                abs_url = urljoin(origin, href)
                parsed = urlparse(abs_url)
                if parsed.netloc == parsed_root.netloc:
                    p_path = parsed.path or "/"
                    link_text = str(link.get("text", ""))
                    if p_path not in visited and not _is_skipped_link(p_path, link_text):
                        queue.append(f"{origin}{p_path}")

        await browser.close()

    return {
        "root_url": start_url,
        "origin": origin,
        "pages": pages,
        "blocked_by_bot": blocked_by_bot,
    }
