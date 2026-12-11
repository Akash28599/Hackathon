"""DOM element locator summary for free-form fallback navigation (max 5 steps)."""

from __future__ import annotations

from typing import Any


async def list_interactive_elements(page: Any, limit: int = 55) -> list[dict[str, Any]]:
    """Collect visible interactive controls and highlightable page landmarks."""
    try:
        elements: list[dict[str, Any]] = await page.evaluate(
            """(maxItems) => {
                const interactiveSel = 'a, button, input, select, textarea, [role="button"], [data-testid]';
                const landmarkSel = 'h2, h3, tr, [role="listitem"], [role="region"]';
                const modals = Array.from(
                    document.querySelectorAll('[role="dialog"], [aria-modal="true"], .fixed.inset-0.z-50')
                ).filter((m) => {
                    const st = window.getComputedStyle(m);
                    const r = m.getBoundingClientRect();
                    return st.display !== 'none' && st.visibility !== 'hidden' && r.width > 0 && r.height > 0;
                });
                const scopeRoot = modals.length > 0 ? modals[modals.length - 1] : document;
                let nodes = Array.from(scopeRoot.querySelectorAll(interactiveSel));
                if (nodes.length === 0 && scopeRoot !== document) {
                    nodes = Array.from(document.querySelectorAll(interactiveSel));
                }
                const seenNodes = new Set(nodes);
                if (modals.length === 0) {
                    for (const lm of scopeRoot.querySelectorAll(landmarkSel)) {
                        if (!seenNodes.has(lm)) {
                            nodes.push(lm);
                            seenNodes.add(lm);
                        }
                    }
                }
                const visible = [];
                for (const el of nodes) {
                    const rect = el.getBoundingClientRect();
                    if (rect.width <= 0 || rect.height <= 0) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;
                    const aria = (el.getAttribute('aria-label') || el.getAttribute('title') || '').trim().slice(0, 90);
                    const inputType = (el.getAttribute('type') || '').toLowerCase();
                    const isInput = ['input', 'textarea', 'select'].includes(el.tagName.toLowerCase());
                    // Form fields are named by their <label>/aria/placeholder/name, NEVER by el.value:
                    // typed passwords, emails or phone numbers must not reach the LLM page summary.
                    const fieldName = isInput
                        ? ((el.labels && el.labels[0] && el.labels[0].innerText) || aria || el.getAttribute('placeholder') || el.getAttribute('name') || '')
                        : '';
                    const rawText = (isInput ? fieldName : (el.innerText || aria || '')).replace(/\\s+/g, ' ').trim();
                    const text = rawText.slice(0, 70);
                    const testid = el.getAttribute('data-testid') || '';
                    const href = el.getAttribute('href') || '';
                    const title = (el.getAttribute('title') || '').trim().slice(0, 70);
                    // Only an empty/filled flag leaves the page (the planner needs it for required fields).
                    const isFilled = isInput && String(el.value || '').trim().length > 0;
                    const isRequired = Boolean(el.required);
                    if (!text && !testid && !aria) continue;
                    visible.push({
                        index: visible.length + 1,
                        tag: el.tagName.toLowerCase(),
                        role: el.getAttribute('role') || '',
                        text,
                        aria,
                        title,
                        testid,
                        href,
                        inputType,
                        filled: isFilled,
                        required: isRequired,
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
        label = item.get("text") or item.get("aria") or item.get("testid")
        tid = f" [testid={item['testid']}]" if item.get("testid") else ""
        aria = f" ({item['aria']})" if item.get("aria") and item.get("aria") != label else ""
        meta_parts: list[str] = []
        if item.get("tag") in {"input", "textarea", "select"}:
            if item.get("required"):
                meta_parts.append("required")
            # Never the actual value (could be a password/PII): just whether the field is filled.
            meta_parts.append("filled" if item.get("filled") else 'value=""')
        meta = f" [{' '.join(meta_parts)}]" if meta_parts else ""
        lines.append(f'[{item["index"]}] {item["tag"]} "{label}"{aria}{meta}{tid}')
    return "\n".join(lines)


async def get_viewport_text(page: Any, limit: int = 600) -> str:
    """Text inside the current viewport (or an open dialog), top to bottom.

    Unlike ``get_visible_page_text`` this follows scrolling, so after a walkthrough moves down a
    long page the agent describes the section on screen, not the top of the page.
    """
    try:
        raw: str = await page.evaluate(
            """(maxLen) => {
                const shown = (el) => {
                    const st = window.getComputedStyle(el);
                    return st.display !== 'none' && st.visibility !== 'hidden';
                };
                const modal = Array.from(
                    document.querySelectorAll('[role="dialog"], [aria-modal="true"]')
                ).filter((m) => shown(m) && m.getBoundingClientRect().width > 0).pop();
                if (modal) return (modal.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, maxLen);
                const vh = window.innerHeight;
                const parts = [];
                let total = 0;
                const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                for (let n = walker.nextNode(); n && total < maxLen; n = walker.nextNode()) {
                    const el = n.parentElement;
                    if (!el || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(el.tagName)) continue;
                    if (el.closest('#metamate-spotlight-root')) continue;
                    const t = (n.textContent || '').replace(/\\s+/g, ' ').trim();
                    if (!t) continue;
                    const r = el.getBoundingClientRect();
                    if (r.width === 0 || r.height === 0 || r.bottom <= 0 || r.top >= vh) continue;
                    if (!shown(el)) continue;
                    parts.push(t);
                    total += t.length + 1;
                }
                return parts.join(' ').slice(0, maxLen);
            }""",
            limit,
        )
        return raw.strip()
    except Exception:
        return ""


async def get_visible_page_text(page: Any, limit: int = 900) -> str:
    """Return compact visible screen text so the planner can spot charts, KPIs, or labels dynamically."""
    try:
        raw: str = await page.evaluate(
            """(maxLen) => {
                const modals = Array.from(
                    document.querySelectorAll('[role="dialog"], [aria-modal="true"], .fixed.inset-0.z-50')
                ).filter((m) => {
                    const st = window.getComputedStyle(m);
                    const r = m.getBoundingClientRect();
                    return st.display !== 'none' && st.visibility !== 'hidden' && r.width > 0 && r.height > 0;
                });
                const root = modals.length > 0 ? modals[modals.length - 1] : document.body;
                return ((root && root.innerText) || '').replace(/\\s+/g, ' ').trim().slice(0, maxLen);
            }""",
            limit,
        )
        return raw.strip()
    except Exception:
        return ""
