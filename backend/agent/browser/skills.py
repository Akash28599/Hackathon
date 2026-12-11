"""Skill execution with stable selectors, step verification, voice sync, retry, and guardrails."""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from .dialogs import close_open_dialogs, open_dialog_name, target_is_in_dialog
from .guardrail import check_action_allowed, is_same_origin
from .highlight import clear_highlight, highlight_locator, type_human_text
from .scroll import scroll_to_element

StepEventHook = Callable[[dict[str, Any]], Awaitable[None]]
FrameHook = Callable[[], Awaitable[Any]]
# Speaks one step's line and returns how long it plays. It may also have a ``prefetch(text)``
# method that starts synthesizing a later step's line while the current one is spoken.
StepSpeakHook = Callable[[str], Awaitable[float]]
CancelCheck = Callable[[], bool]

# Longest a step waits for its line to finish playing before the next step starts.
_MAX_STEP_SPEECH_WAIT_SEC = 15.0
# `point` scrolls to a section, highlights it and explains it: it never clicks or types. A
# section that is not on the page (hidden, removed) is skipped instead of ending the walk.
_POINT_FIND_TIMEOUT_MS = 1500
_POINT_SCROLL_SETTLE_MS = 600


def _spoken_value(value: str) -> str:
    """Say a typed amount the way a person would: 2400000 -> "2.4 million"."""
    digits = value.replace(",", "").strip()
    if not digits.isdigit() or len(digits) < 4:
        return value
    amount = int(digits)
    if amount >= 1_000_000:
        return f"{amount / 1_000_000:.2f}".rstrip("0").rstrip(".") + " million"
    return f"{amount:,}"


def _step_guidance(step: dict[str, Any], idx: int, spoken_idx: int, total: int) -> str:
    """The spoken line for step ``idx`` (1-based) when it is the ``spoken_idx``-th line of ``total``."""
    action = str(step.get("action", "click")).lower()
    caption = str(step.get("say") or f"Step {idx}: {action}")
    return _format_step_guidance(action, caption, str(step.get("value", "")), spoken_idx, total)


def _format_step_guidance(action: str, caption: str, value: str, idx: int, total: int) -> str:
    """Convert any step caption into natural, human-paced spoken guidance for the customer."""
    clean = caption.strip().rstrip(".")
    if action == "point":
        # Section lines already carry their own lead-in ("Further down, ...").
        return clean if clean[-1:] in ("!", "?", "…") else f"{clean}."
    prefix = "First, " if idx == 1 else ("Finally, " if idx == total else "Next, ")
    lower = clean.lower()
    if lower.startswith(("first", "next", "then", "now", "finally", "start", "here", "let")):
        spoken = clean
    else:
        # Generically turn present-participle UI labels ("Opening ...", "Entering ...") into clear instructions.
        trimmed = re.sub(
            r"^(?:Opening|Clicking|Navigating to|Adding|Entering|Setting|Typing|Filling|Saving|Advancing|Selecting|Filtering|Creating|Updating|Viewing|Checking|Exporting|Searching)\s+",
            lambda m: {
                "navigating to ": "open ",
                "opening ": "open ",
                "clicking ": "click ",
                "adding ": "add ",
                "entering ": "enter ",
                "setting ": "set ",
                "typing ": "type ",
                "filling ": "fill ",
                "saving ": "save ",
                "advancing ": "advance ",
                "selecting ": "select ",
                "filtering ": "filter ",
                "creating ": "create ",
                "updating ": "update ",
                "viewing ": "view ",
                "checking ": "check ",
                "exporting ": "export ",
                "searching ": "search ",
            }.get(m.group(0).lower(), m.group(0).lower()),
            clean,
        )
        spoken = f"{prefix}{trimmed}"

    if (
        action == "fill"
        and value
        and "@" not in value
        and value.lower() not in spoken.lower()
        and len(value) <= 28
    ):
        spoken = f"{spoken} — I'll enter {_spoken_value(value)} here"
    return f"{spoken}."


class SkillResult(BaseModel):
    success: bool
    feature_id: str
    steps_run: int = 0
    current_page: str = ""
    message: str
    blocked: bool = False
    keep_highlight: bool = False
    repaired: bool = False
    healed_steps: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    cancelled: bool = False  # stopped part-way because the prospect interrupted


def _resolve_locator(page: Any, target: dict[str, Any]) -> Any:
    if target.get("testid"):
        return page.get_by_test_id(str(target["testid"])).first
    if target.get("role") and target.get("name"):
        return page.get_by_role(str(target["role"]), name=str(target["name"])).first
    if target.get("text"):
        return page.get_by_text(str(target["text"]), exact=False).first
    if target.get("selector"):
        return page.locator(str(target["selector"])).first
    raise ValueError(f"Unsupported step target: {target}")


async def _wait_with_cancel(
    seconds: float,
    *,
    is_cancelled: CancelCheck | None = None,
    on_frame: FrameHook | None = None,
) -> bool:
    deadline = time.monotonic() + max(0.0, seconds)
    ticks = 0
    while True:
        if is_cancelled and is_cancelled():
            return False
        rem = deadline - time.monotonic()
        if rem <= 0:
            return True
        await asyncio.sleep(min(0.18, rem))
        ticks += 1
        if on_frame is not None and ticks % 3 == 0:
            await on_frame()


async def _run_target_step(
    page: Any,
    *,
    feature_id: str,
    feature: dict[str, Any],
    step: dict[str, Any],
    target: dict[str, Any],
    action: str,
    caption: str,
    val: str,
    current_path: str,
    steps_run: int,
    steps_count: int,
    accent_hex: str,
    wait_timeout: int,
    multi_step_sync: bool,
    speak_step_once: Callable[[], Awaitable[float]] | None,
    on_frame: FrameHook | None,
    is_cancelled: CancelCheck | None,
) -> SkillResult | None:
    """Resolve locator, highlight, synchronize voice, perform interaction, and verify DOM transition."""
    loc = _resolve_locator(page, target)
    await loc.wait_for(state="visible", timeout=wait_timeout)
    if action == "point":
        # Centre the section so the viewer sees it, not just its heading at the very edge.
        await loc.evaluate("el => el.scrollIntoView({ behavior: 'smooth', block: 'center' })")
        await page.wait_for_timeout(_POINT_SCROLL_SETTLE_MS)
    hold_before = 150 if multi_step_sync else (340 if steps_count > 1 else 220)
    label = str(step.get("label") or caption)
    await highlight_locator(page, loc, label, accent_hex=accent_hex, hold_ms=hold_before)
    if on_frame is not None:
        await on_frame()

    spoken_sec = 0.0
    step_t0 = time.monotonic()
    if speak_step_once is not None:
        spoken_sec = await speak_step_once()
        step_t0 = time.monotonic()

    if is_cancelled and is_cancelled():
        await clear_highlight(page)
        return SkillResult(
            success=True,
            feature_id=feature_id,
            steps_run=steps_run,
            current_page=urlparse(page.url).path or current_path,
            message="Stopped walkthrough when you interrupted.",
            cancelled=True,
        )

    if action == "fill":
        await type_human_text(page, loc, val, delay_ms=36 if multi_step_sync else 18)
    elif action == "select":
        await loc.select_option(val)
    elif action == "point":
        pass  # explained while highlighted; nothing on the page is changed
    else:
        if multi_step_sync:
            await asyncio.sleep(0.32)
        await loc.click(timeout=5000)

    if on_frame is not None:
        await on_frame()

    if multi_step_sync and spoken_sec > 0:
        remaining = spoken_sec - (time.monotonic() - step_t0)
        if remaining > 0.15:
            kept_going = await _wait_with_cancel(
                min(remaining, _MAX_STEP_SPEECH_WAIT_SEC),
                is_cancelled=is_cancelled,
                on_frame=on_frame,
            )
            if not kept_going:
                await clear_highlight(page)
                return SkillResult(
                    success=True,
                    feature_id=feature_id,
                    steps_run=steps_run + 1,
                    current_page=urlparse(page.url).path or current_path,
                    message="Paused walkthrough for your next question.",
                )
    await clear_highlight(page)
    if on_frame is not None:
        await on_frame()

    expected_path = step.get("expect_path")
    if not expected_path and action == "click":
        testid = str(target.get("testid") or "")
        if testid.startswith("nav-") and feature.get("page"):
            expected_path = str(feature["page"])

    if expected_path:
        await page.wait_for_url(f"**{expected_path}**", timeout=4000)
        await page.wait_for_timeout(160)
    elif step.get("expect_testid"):
        await page.get_by_test_id(str(step["expect_testid"])).first.wait_for(
            state="visible", timeout=4000
        )
    else:
        await page.wait_for_timeout(140)
    return None


async def execute_feature_skill(
    page: Any,
    feature: dict[str, Any],
    *,
    base_url: str,
    accent_hex: str = "#7C3AED",
    llm_router: Any = None,
    on_step: StepEventHook | None = None,
    on_frame: FrameHook | None = None,
    on_auth_retry: Callable[[], Awaitable[bool]] | None = None,
    on_step_speak: StepSpeakHook | None = None,
    on_repaired: StepEventHook | None = None,
    is_cancelled: CancelCheck | None = None,
) -> SkillResult:
    """Execute a feature skill with highlight, verification, voice sync, guardrails, and self-healing."""
    feature_id = str(feature.get("id", "unknown"))
    feature_safe = bool(feature.get("safe", False))
    steps: list[dict[str, Any]] = list(feature.get("steps") or [])

    guard = check_action_allowed(
        f"{feature_id} {feature.get('name', '')} {feature.get('page', '')}",
        safe=feature_safe,
    )
    if not guard.allowed:
        return SkillResult(
            success=False,
            feature_id=feature_id,
            message=guard.reason,
            blocked=True,
            error=guard.reason,
        )

    steps_run = 0
    healed_steps: list[dict[str, Any]] = []
    # Fallback direct navigation if a feature declares a page without explicit steps
    if not steps and feature.get("page"):
        target_path = str(feature["page"])
        steps = [
            {
                "action": "goto",
                "target": {"path": target_path},
                "say": f"Opening {feature.get('name', target_path)}",
            }
        ]

    # An open form or pop-up covers the page: close it first, like a person would, unless this
    # skill works inside it (filling or saving that form).
    if await open_dialog_name(page):
        first_target = next(
            (dict(st.get("target") or {}) for st in steps if st.get("action") != "goto"), {}
        )
        try:
            works_inside = bool(first_target) and await target_is_in_dialog(
                page, _resolve_locator(page, first_target)
            )
        except ValueError:
            works_inside = False
        if not works_inside:
            await close_open_dialogs(page, accent_hex=accent_hex)
            if on_frame is not None:
                await on_frame()

    current_path = urlparse(page.url).path or "/"
    multi_step_sync = len(steps) > 1 and on_step_speak is not None
    spoken_idx = 0
    prefetch = getattr(on_step_speak, "prefetch", None) if multi_step_sync else None

    def _prefetch_line(step_idx: int, as_spoken_idx: int, total: int) -> None:
        """Start synthesizing step ``step_idx``'s line now so it is ready when its turn comes."""
        if prefetch is None or not 1 <= step_idx <= len(steps):
            return
        upcoming = steps[step_idx - 1]
        if str(upcoming.get("action", "click")).lower() == "goto":
            return
        prefetch(_step_guidance(upcoming, step_idx, as_spoken_idx, total))

    if prefetch is not None:
        # The first spoken line; a leading menu click is skipped when its page is already open.
        lead = steps[0]
        lead_testid = str(dict(lead.get("target") or {}).get("testid") or "")
        lead_path = str(lead.get("expect_path") or "") or (
            str(feature.get("page") or "") if lead_testid.startswith("nav-") else ""
        )
        first = (
            2
            if str(lead.get("action", "click")).lower() == "click"
            and lead_testid.startswith("nav-")
            and lead_path
            and current_path == lead_path
            else 1
        )
        # A leading goto says nothing, so the first line to speak is the step after it.
        while first < len(steps) and str(steps[first - 1].get("action", "")).lower() == "goto":
            first += 1
        _prefetch_line(first, 1, len(steps) - first + 1)

    for idx, step in enumerate(steps, start=1):
        if is_cancelled and is_cancelled():
            return SkillResult(
                success=True,
                feature_id=feature_id,
                steps_run=steps_run,
                current_page=urlparse(page.url).path or current_path,
                message="Stopped walkthrough when you interrupted.",
                cancelled=True,
            )

        action = str(step.get("action", "click")).lower()
        target = dict(step.get("target") or {})
        caption = str(step.get("say") or f"Step {idx}: {action}")
        val = str(step.get("value", ""))

        expected_path_hint = str(step.get("expect_path") or "")
        if not expected_path_hint and str(target.get("testid") or "").startswith("nav-"):
            expected_path_hint = str(feature.get("page") or "")
        if (
            action == "click"
            and str(target.get("testid") or "").startswith("nav-")
            and expected_path_hint
            and current_path == expected_path_hint
            and idx < len(steps)
        ):
            steps_run += 1
            continue

        step_guard = check_action_allowed(
            f"{action} {caption} {target.get('testid', '')} {target.get('text', '')}",
            safe=feature_safe,
        )
        if not step_guard.allowed:
            return SkillResult(
                success=False,
                feature_id=feature_id,
                steps_run=steps_run,
                message=step_guard.reason,
                blocked=True,
                error=step_guard.reason,
            )

        if on_step:
            await on_step({"step": idx, "total": len(steps), "action": action, "caption": caption})

        step_spoken_already = False

        async def _speak_once(
            _idx: int = idx,
            _action: str = action,
            _caption: str = caption,
            _val: str = val,
        ) -> float:
            nonlocal spoken_idx, step_spoken_already
            if step_spoken_already or not multi_step_sync or on_step_speak is None:
                return 0.0
            step_spoken_already = True
            spoken_idx += 1
            remaining_steps = len(steps) - _idx + 1
            total = spoken_idx + remaining_steps - 1
            guidance = _format_step_guidance(_action, _caption, _val, spoken_idx, total)
            # Synthesize the next step's line while this one plays: no silent gap between steps.
            _prefetch_line(_idx + 1, spoken_idx + 1, total)
            return await on_step_speak(guidance)

        succeeded = False
        last_err: str | None = None
        is_point = action == "point"
        for attempt in range(1 if is_point else 2):
            try:
                if action == "goto":
                    path = str(target.get("path") or feature.get("page") or "/")
                    full_url = path if path.startswith("http") else f"{base_url.rstrip('/')}{path}"
                    if not is_same_origin(full_url, base_url):
                        return SkillResult(
                            success=False,
                            feature_id=feature_id,
                            steps_run=steps_run,
                            current_page=current_path,
                            blocked=True,
                            message="Guardrail blocked navigation outside the demo application origin.",
                            error=f"Blocked external origin: {full_url}",
                        )
                    await page.goto(full_url, wait_until="domcontentloaded", timeout=10000)
                elif action == "scroll":
                    # Open the page if needed, then bring one of its sections into view.
                    path = str(target.get("path") or feature.get("page") or "")
                    if path and (urlparse(page.url).path or "/") != path:
                        await page.goto(
                            f"{base_url.rstrip('/')}{path}",
                            wait_until="domcontentloaded",
                            timeout=10000,
                        )
                        await page.wait_for_timeout(600)
                    if multi_step_sync:
                        await _speak_once()
                    await scroll_to_element(page, str(target.get("selector") or "body"))
                    if on_frame is not None:
                        await on_frame()
                else:
                    early_res = await _run_target_step(
                        page,
                        feature_id=feature_id,
                        feature=feature,
                        step=step,
                        target=target,
                        action=action,
                        caption=caption,
                        val=val,
                        current_path=current_path,
                        steps_run=steps_run,
                        steps_count=len(steps),
                        accent_hex=accent_hex,
                        wait_timeout=(
                            _POINT_FIND_TIMEOUT_MS if is_point else (3200 if attempt == 0 else 1800)
                        ),
                        multi_step_sync=multi_step_sync,
                        speak_step_once=_speak_once if multi_step_sync else None,
                        on_frame=on_frame,
                        is_cancelled=is_cancelled,
                    )
                    if early_res is not None:
                        return early_res
                succeeded = True
                break
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
                await clear_highlight(page)

        if not succeeded and is_point:
            continue  # this section is not on screen: go on to the next one, silently

        if not succeeded and action != "goto":
            # Self-healing recovery: scan live DOM elements safely and update the broken selector in-place.
            try:
                from .dynamic_planner import resolve_broken_skill_step

                repaired_pick = await resolve_broken_skill_step(
                    page,
                    caption=caption,
                    action=action,
                    failed_target=target,
                    current_page=current_path,
                    llm_router=llm_router,
                )
                if repaired_pick is not None:
                    new_target = dict(repaired_pick["target"])
                    picked_el = dict(repaired_pick["element"])
                    early_res = await _run_target_step(
                        page,
                        feature_id=feature_id,
                        feature=feature,
                        step=step,
                        target=new_target,
                        action=action,
                        caption=caption,
                        val=val,
                        current_path=current_path,
                        steps_run=steps_run,
                        steps_count=len(steps),
                        accent_hex=accent_hex,
                        wait_timeout=3200,
                        multi_step_sync=multi_step_sync,
                        speak_step_once=_speak_once if multi_step_sync else None,
                        on_frame=on_frame,
                        is_cancelled=is_cancelled,
                    )
                    if early_res is not None:
                        return early_res
                    step["target"] = new_target
                    repair_info = {
                        "step": idx,
                        "caption": caption,
                        "old_target": target,
                        "new_target": new_target,
                        "element_text": str(
                            picked_el.get("text")
                            or picked_el.get("aria")
                            or picked_el.get("testid")
                            or ""
                        ),
                    }
                    healed_steps.append(repair_info)
                    if on_repaired is not None:
                        await on_repaired(repair_info)
                    succeeded = True
            except Exception as heal_exc:
                last_err = f"{last_err or ''} | heal={type(heal_exc).__name__}".strip(" |")

        if not succeeded:
            # Polite recovery: attempt direct URL navigation to the feature's page if specified.
            fallback_page = feature.get("page")
            if fallback_page and action != "goto":
                try:
                    full_url = f"{base_url.rstrip('/')}{fallback_page}"
                    await page.goto(full_url, wait_until="domcontentloaded", timeout=8000)
                    current_path = urlparse(page.url).path or str(fallback_page)
                    if "/login" in current_path and on_auth_retry is not None:
                        await on_auth_retry()
                        await page.goto(full_url, wait_until="domcontentloaded", timeout=8000)
                        current_path = urlparse(page.url).path or str(fallback_page)
                    if "/login" not in current_path:
                        return SkillResult(
                            success=True,
                            feature_id=feature_id,
                            steps_run=steps_run,
                            current_page=current_path,
                            repaired=bool(healed_steps),
                            healed_steps=healed_steps,
                            message=(
                                "That button took a moment to respond, so I navigated directly to the page."
                            ),
                        )
                except Exception:
                    pass
            return SkillResult(
                success=False,
                feature_id=feature_id,
                steps_run=steps_run,
                current_page=urlparse(page.url).path,
                repaired=bool(healed_steps),
                healed_steps=healed_steps,
                message="That screen did not load cleanly — let me try another view or bring in a teammate.",
                error=last_err,
            )

        steps_run += 1
        current_path = urlparse(page.url).path or current_path

    current_path = urlparse(page.url).path or str(feature.get("page", "/"))
    if "/login" in current_path:
        if on_auth_retry is not None and await on_auth_retry():
            target_url = f"{base_url.rstrip('/')}{feature.get('page', '/dashboard')}"
            await page.goto(target_url, wait_until="domcontentloaded", timeout=8000)
            current_path = urlparse(page.url).path or str(feature.get("page", "/"))
        if "/login" in current_path:
            return SkillResult(
                success=False,
                feature_id=feature_id,
                steps_run=steps_run,
                current_page="/login",
                message="The demo workspace session expired and redirected to login.",
                error="Unauthenticated at /login",
            )
    repair_note = f" (self-healed {len(healed_steps)} UI selector)" if healed_steps else ""
    walked_sections = any(str(s.get("action", "")).lower() == "point" for s in steps)
    return SkillResult(
        success=True,
        feature_id=feature_id,
        steps_run=steps_run,
        current_page=current_path,
        # After walking down a page, stay on the last section instead of the idle
        # glide-and-scroll that jumps back to the top.
        # The same applies to a section the view was scrolled to.
        keep_highlight=walked_sections
        or (bool(steps) and str(steps[-1].get("action", "")).lower() == "scroll"),
        repaired=bool(healed_steps),
        healed_steps=healed_steps,
        message=f"Demonstrated {feature.get('name', feature_id)} live on {current_path}{repair_note}.",
    )
