"""On-screen virtual cursor glide, click ripple, spotlight highlight, and smooth guided scroll."""

from __future__ import annotations

import asyncio
from typing import Any


async def move_human_cursor(
    page: Any,
    x: float,
    y: float,
    *,
    accent_hex: str = "#9147FF",
    click_pulse: bool = False,
) -> None:
    """Render and smoothly glide a visible AI pointer cursor to (x, y) while triggering hover."""
    try:
        await page.evaluate(
            """({ x, y, accent, pulse }) => {
                let cursor = document.getElementById('metamate-cursor-root');
                if (!cursor) {
                    cursor = document.createElement('div');
                    cursor.id = 'metamate-cursor-root';
                    cursor.style.position = 'fixed';
                    cursor.style.left = '640px';
                    cursor.style.top = '360px';
                    cursor.style.zIndex = '2147483647';
                    cursor.style.pointerEvents = 'none';
                    cursor.style.transition = 'left 210ms cubic-bezier(0.22, 1, 0.36, 1), top 210ms cubic-bezier(0.22, 1, 0.36, 1)';
                    cursor.innerHTML = `
                      <div style="position:relative; width:28px; height:28px; transform:translate(-3px,-2px);">
                        <div id="metamate-cursor-aura" style="position:absolute; inset:-6px; border-radius:9999px; background:${accent}33; border:1.5px solid ${accent}; transition:transform 140ms ease, opacity 140ms ease;"></div>
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" style="position:relative; filter:drop-shadow(0 2px 6px rgba(0,0,0,0.45));">
                          <path d="M5 3L19 11L12.4 13.1L10.3 19.7L5 3Z" fill="${accent}" stroke="#FFFFFF" stroke-width="1.6" stroke-linejoin="round"/>
                        </svg>
                      </div>
                    `;
                    document.body.appendChild(cursor);
                }
                cursor.style.left = `${Math.max(4, Math.min(window.innerWidth - 16, x))}px`;
                cursor.style.top = `${Math.max(4, Math.min(window.innerHeight - 16, y))}px`;
                const aura = document.getElementById('metamate-cursor-aura');
                if (aura && pulse) {
                    aura.style.transform = 'scale(1.65)';
                    aura.style.opacity = '0.9';
                    setTimeout(() => {
                        if (aura) {
                            aura.style.transform = 'scale(1)';
                            aura.style.opacity = '0.65';
                        }
                    }, 180);
                }
            }""",
            {"x": x, "y": y, "accent": accent_hex, "pulse": click_pulse},
        )
        await page.mouse.move(x, y, steps=6)
    except Exception:
        return


async def highlight_locator(
    page: Any,
    locator: Any,
    caption: str,
    *,
    accent_hex: str = "#9147FF",
    hold_ms: int = 220,
) -> None:
    """Glide the virtual cursor to target element, highlight with a crisp glow, and show caption."""
    try:
        await locator.scroll_into_view_if_needed(timeout=2500)
        box = await locator.bounding_box(timeout=2500)
        if not box:
            return

        cx = box["x"] + box["width"] * 0.5
        cy = box["y"] + box["height"] * 0.5
        await move_human_cursor(page, cx, cy, accent_hex=accent_hex, click_pulse=True)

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
                root.style.zIndex = '2147483646';

                const ring = document.createElement('div');
                ring.style.position = 'fixed';
                ring.style.left = `${Math.max(0, x - 5)}px`;
                ring.style.top = `${Math.max(0, y - 5)}px`;
                ring.style.width = `${width + 10}px`;
                ring.style.height = `${height + 10}px`;
                ring.style.borderRadius = '10px';
                ring.style.border = `2.5px solid ${accent}`;
                ring.style.boxShadow = `0 0 0 4px ${accent}33, 0 0 22px ${accent}88`;
                ring.style.transition = 'all 140ms ease-out';

                const badge = document.createElement('div');
                badge.textContent = caption;
                badge.style.position = 'fixed';
                const topPos = y > 44 ? y - 36 : y + height + 10;
                badge.style.left = `${Math.max(8, Math.min(window.innerWidth - 280, x))}px`;
                badge.style.top = `${topPos}px`;
                badge.style.padding = '5px 12px';
                badge.style.borderRadius = '9999px';
                badge.style.background = '#090910';
                badge.style.color = '#ffffff';
                badge.style.border = `1px solid ${accent}`;
                badge.style.fontFamily = 'Inter, system-ui, sans-serif';
                badge.style.fontSize = '12px';
                badge.style.fontWeight = '600';
                badge.style.boxShadow = '0 8px 24px rgba(0,0,0,0.48)';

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
        return


async def type_human_text(
    page: Any,
    locator: Any,
    value: str,
    *,
    delay_ms: int = 38,
) -> None:
    """Focus the input and type character-by-character so users follow live typing in the spotlight."""
    try:
        await locator.click(timeout=3000)
        await locator.fill("")
        await locator.press_sequentially(value, delay=delay_ms)
    except Exception:
        await locator.fill(value)


async def smooth_human_walkthrough_scroll(
    page: Any,
    *,
    accent_hex: str = "#9147FF",
    on_frame: Any | None = None,
) -> None:
    """After page transition, smoothly glide the mouse across key cards and scroll naturally."""
    try:
        # Wait briefly so Next.js client page + initial fetches render
        await asyncio.sleep(0.22)
        waypoints = [(420.0, 220.0), (760.0, 260.0), (920.0, 390.0), (540.0, 440.0)]
        for idx, (wx, wy) in enumerate(waypoints):
            await move_human_cursor(page, wx, wy, accent_hex=accent_hex)
            if idx in (1, 2):
                await page.evaluate("window.scrollBy({ top: 150, behavior: 'smooth' })")
            elif idx == 3:
                await page.evaluate("window.scrollTo({ top: 0, behavior: 'smooth' })")
            if on_frame is not None:
                await on_frame()
            await asyncio.sleep(0.26)
    except asyncio.CancelledError:
        return
    except Exception:
        return


async def clear_highlight(page: Any) -> None:
    """Remove any active spotlight overlay from the page."""
    try:
        await page.evaluate(
            "() => { const el = document.getElementById('metamate-spotlight-root'); if (el) el.remove(); }"
        )
    except Exception:
        return
