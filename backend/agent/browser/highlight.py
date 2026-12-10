"""On-screen spotlight highlight box and floating caption injected before clicks."""

from __future__ import annotations

import asyncio
from typing import Any


async def highlight_locator(
    page: Any,
    locator: Any,
    caption: str,
    *,
    accent_hex: str = "#A66BFF",
    hold_ms: int = 550,
) -> None:
    """Highlight target element on screen with a glowing box and caption before acting."""
    try:
        await locator.scroll_into_view_if_needed(timeout=2500)
        box = await locator.bounding_box(timeout=2500)
        if not box:
            return

        await page.evaluate(
            """({ x, y, width, height, caption, accent }) => {
                const existing = document.getElementById('metamate-spotlight-root');
                if (existing) existing.remove();

                const root = document.createElement('div');
                root.id = 'metamate-spotlight-root';
                root.style.position = 'fixed';
                root.style.left = '0';
                root.style.top = '0';
                root.style.width = '100vw';
                root.style.height = '100vh';
                root.style.pointerEvents = 'none';
                root.style.zIndex = '2147483647';

                const ring = document.createElement('div');
                ring.style.position = 'fixed';
                ring.style.left = `${Math.max(0, x - 5)}px`;
                ring.style.top = `${Math.max(0, y - 5)}px`;
                ring.style.width = `${width + 10}px`;
                ring.style.height = `${height + 10}px`;
                ring.style.borderRadius = '10px';
                ring.style.border = `3px solid ${accent}`;
                ring.style.boxShadow = `0 0 0 4px ${accent}33, 0 0 24px ${accent}99`;
                ring.style.transition = 'all 180ms ease-out';

                const badge = document.createElement('div');
                badge.textContent = caption;
                badge.style.position = 'fixed';
                const topPos = y > 44 ? y - 38 : y + height + 10;
                badge.style.left = `${Math.max(8, Math.min(window.innerWidth - 280, x))}px`;
                badge.style.top = `${topPos}px`;
                badge.style.padding = '5px 12px';
                badge.style.borderRadius = '9999px';
                badge.style.background = '#09090b';
                badge.style.color = '#fafafa';
                badge.style.border = `1px solid ${accent}`;
                badge.style.fontFamily = 'Inter, system-ui, sans-serif';
                badge.style.fontSize = '12px';
                badge.style.fontWeight = '600';
                badge.style.boxShadow = '0 8px 24px rgba(0,0,0,0.45)';

                root.appendChild(ring);
                root.appendChild(badge);
                document.body.appendChild(root);
            }""",
            {
                "x": box["x"],
                "y": box["y"],
                "width": box["width"],
                "height": box["height"],
                "caption": caption,
                "accent": accent_hex,
            },
        )
        await asyncio.sleep(hold_ms / 1000.0)
    except Exception:
        # Highlighting must never break navigation/execution if page transitions immediately.
        return


async def clear_highlight(page: Any) -> None:
    """Remove any active spotlight overlay from the page."""
    try:
        await page.evaluate(
            "() => { const el = document.getElementById('metamate-spotlight-root'); if (el) el.remove(); }"
        )
    except Exception:
        return
