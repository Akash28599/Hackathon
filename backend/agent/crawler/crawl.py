"""Playwright async product crawler discovering pages, controls, and test IDs."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urljoin, urlparse

from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[dict[str, Any]], Awaitable[None]]


async def crawl_product(
    start_url: str,
    *,
    demo_user: str = "",
    demo_pass: str = "",
    max_pages: int = 10,
    on_progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Crawl an application starting at start_url and emit live discovery events."""
    parsed_root = urlparse(start_url)
    origin = f"{parsed_root.scheme}://{parsed_root.netloc}"
    visited: set[str] = set()
    queue: deque[str] = deque([start_url])
    pages: list[dict[str, Any]] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1280, "height": 720})
        page = await context.new_page()

        # Optional pre-login if target presents login form and demo credentials are supplied.
        if demo_user and demo_pass:
            try:
                await page.goto(f"{origin}/login", wait_until="domcontentloaded", timeout=6000)
                email_loc = page.get_by_test_id("login-email")
                if await email_loc.is_visible(timeout=1500):
                    await email_loc.fill(demo_user)
                    await page.get_by_test_id("login-password").fill(demo_pass)
                    await page.get_by_test_id("login-submit").click(timeout=4000)
                    await page.wait_for_load_state("domcontentloaded", timeout=4000)
            except Exception:
                pass

        while queue and len(pages) < max_pages:
            target_url = queue.popleft()
            norm = urlparse(target_url).path or "/"
            if norm in visited or norm == "/login":
                continue
            visited.add(norm)

            try:
                await page.goto(target_url, wait_until="domcontentloaded", timeout=8000)
                await page.wait_for_timeout(300)
                title = (await page.title()) or norm
                info = await page.evaluate(
                    """() => {
                        const h1 = document.querySelector('h1, h2')?.textContent?.trim() || '';
                        const desc = document.querySelector('p')?.textContent?.trim()?.slice(0, 160) || '';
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
                        return { h1, desc, links, buttons, inputs };
                    }"""
                )
            except Exception as exc:
                logger.warning("Crawl skipped %s (%s)", norm, type(exc).__name__)
                continue

            page_entry = {
                "path": norm,
                "title": info.get("h1") or title,
                "purpose": info.get("desc") or f"Interactive screen for {norm}",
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
                    if p_path not in visited and p_path != "/login":
                        queue.append(f"{origin}{p_path}")

        await browser.close()

    return {
        "root_url": start_url,
        "origin": origin,
        "pages": pages,
    }
