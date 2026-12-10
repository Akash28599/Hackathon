"""DOM element locator summary for free-form fallback navigation (max 5 steps)."""

from __future__ import annotations

from typing import Any


async def list_interactive_elements(page: Any, limit: int = 35) -> list[dict[str, Any]]:
    """Collect visible interactive elements with numbered indices and stable selector hints."""
    try:
        elements: list[dict[str, Any]] = await page.evaluate(
            """(maxItems) => {
                const nodes = Array.from(
                    document.querySelectorAll('a, button, input, select, textarea, [role="button"], [data-testid]')
                );
                const visible = [];
                for (const el of nodes) {
                    const rect = el.getBoundingClientRect();
                    if (rect.width <= 0 || rect.height <= 0) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;
                    const text = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.value || '').trim().slice(0, 60);
                    const testid = el.getAttribute('data-testid') || '';
                    const href = el.getAttribute('href') || '';
                    if (!text && !testid) continue;
                    visible.push({
                        index: visible.length + 1,
                        tag: el.tagName.toLowerCase(),
                        role: el.getAttribute('role') || '',
                        text,
                        testid,
                        href,
                    });
                    if (visible.length >= maxItems) break;
                }
                return visible;
            }""",
            limit,
        )
        return elements
    except Exception:
        return []


def format_elements_summary(elements: list[dict[str, Any]]) -> str:
    """Format numbered interactive elements cleanly for LLM free-form selection."""
    lines: list[str] = []
    for item in elements:
        label = item.get("text") or item.get("testid")
        tid = f" [testid={item['testid']}]" if item.get("testid") else ""
        lines.append(f'[{item["index"]}] {item["tag"]} "{label}"{tid}')
    return "\n".join(lines)
