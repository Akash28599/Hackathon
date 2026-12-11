"""Close open dialogs (forms, modals, pop-ups) the way a person would.

An open dialog covers the page: clicks on the menu behind it never land. The agent closes it
first, by pressing Escape, then the dialog's own Cancel / Close button, then a click outside it.
Nothing in the form is submitted or saved.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
from typing import Any

from .highlight import clear_highlight, highlight_locator

_DIALOG_SELECTOR = "[role='dialog'], [aria-modal='true']"

_OPEN_DIALOG_JS = """
(sel) => {
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  const open = Array.from(document.querySelectorAll(sel)).filter(visible);
  if (!open.length) return null;
  const el = open[open.length - 1];
  const heading = el.querySelector('h1, h2, h3, [role="heading"]');
  return (
    el.getAttribute('aria-label') || (heading && heading.textContent) || 'the open form'
  ).trim().slice(0, 60);
}
"""

_INSIDE_DIALOG_JS = """
(el, sel) => Boolean(el.closest(sel))
"""

# Buttons that close without saving. Never Save / Submit / Delete.
_CLOSE_NAME = re.compile(
    r"^\s*(cancel|close|dismiss|not now|no thanks|back|done|×|✕|✖|x)\s*$", re.IGNORECASE
)


async def open_dialog_name(page: Any) -> str | None:
    """The name of the open dialog on screen, or None when nothing is open."""
    try:
        name = await page.evaluate(_OPEN_DIALOG_JS, _DIALOG_SELECTOR)
    except Exception:
        return None
    return str(name) if name else None


async def target_is_in_dialog(page: Any, locator: Any) -> bool:
    """True when the step's target sits inside the open dialog (filling or saving the form)."""
    try:
        if await locator.count() == 0:
            return False
        return bool(await locator.first.evaluate(_INSIDE_DIALOG_JS, _DIALOG_SELECTOR, timeout=800))
    except Exception:
        return False


async def _close_button(page: Any) -> Any | None:
    dialog = page.locator(_DIALOG_SELECTOR).last
    labelled = dialog.locator(
        "[aria-label*='close' i], [data-testid*='close' i], [data-testid*='cancel' i]"
    )
    try:
        if await labelled.count() > 0 and await labelled.first.is_visible():
            return labelled.first
        buttons = dialog.get_by_role("button", name=_CLOSE_NAME)
        if await buttons.count() > 0 and await buttons.first.is_visible():
            return buttons.first
    except Exception:
        return None
    return None


async def close_open_dialogs(
    page: Any, *, accent_hex: str = "#7C3AED", max_layers: int = 3
) -> list[str]:
    """Close every open dialog, top one first. Returns the names of the dialogs closed."""
    closed: list[str] = []
    for _ in range(max_layers):
        name = await open_dialog_name(page)
        if name is None:
            break
        # 1. Escape: the standard way out of a dialog.
        try:
            await page.keyboard.press("Escape")
            await asyncio.sleep(0.25)
        except Exception:
            pass
        if await open_dialog_name(page) != name:
            closed.append(name)
            continue
        # 2. The dialog's own Cancel / Close button, shown like a person's click.
        button = await _close_button(page)
        if button is not None:
            with contextlib.suppress(Exception):
                await highlight_locator(page, button, "Closing", accent_hex=accent_hex, hold_ms=350)
            try:
                await button.click(timeout=2500)
                await clear_highlight(page)
                await asyncio.sleep(0.3)
            except Exception:
                pass
            if await open_dialog_name(page) != name:
                closed.append(name)
                continue
        # 3. A click on the backdrop, outside the dialog's panel.
        try:
            await page.mouse.click(8, 8)
            await asyncio.sleep(0.3)
        except Exception:
            pass
        if await open_dialog_name(page) != name:
            closed.append(name)
            continue
        break  # It will not close: leave it rather than loop.
    return closed
