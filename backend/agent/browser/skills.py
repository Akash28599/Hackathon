"""Skill execution with stable selectors, step verification, voice sync, retry, and guardrails."""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel

from .guardrail import check_action_allowed, is_same_origin
from .highlight import clear_highlight, highlight_locator, type_human_text

StepEventHook = Callable[[dict[str, Any]], Awaitable[None]]
FrameHook = Callable[[], Awaitable[Any]]
StepSpeakHook = Callable[[str], Awaitable[float]]
CancelCheck = Callable[[], bool]


def _format_step_guidance(action: str, caption: str, value: str, idx: int, total: int) -> str:
    """Convert any step caption into natural, human-paced spoken guidance for the customer."""
    clean = caption.strip().rstrip(".")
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
        spoken = f"{spoken} — I'll enter {value} here"
    return f"{spoken}."


class SkillResult(BaseModel):
    success: bool
    feature_id: str
    steps_run: int = 0
    current_page: str = ""
    message: str
    blocked: bool = False
    keep_highlight: bool = False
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


async def execute_feature_skill(
    page: Any,
    feature: dict[str, Any],
    *,
    base_url: str,
    accent_hex: str = "#7C3AED",
    on_step: StepEventHook | None = None,
    on_frame: FrameHook | None = None,
    on_auth_retry: Callable[[], Awaitable[bool]] | None = None,
    on_step_speak: StepSpeakHook | None = None,
    is_cancelled: CancelCheck | None = None,
) -> SkillResult:
    """Execute a product-map feature's steps with highlight, verification, voice sync, and guardrail."""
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

    current_path = urlparse(page.url).path or "/"
    multi_step_sync = len(steps) > 1 and on_step_speak is not None
    spoken_idx = 0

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

        succeeded = False
        last_err: str | None = None
        for _attempt in range(2):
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
                else:
                    loc = _resolve_locator(page, target)
                    await loc.wait_for(state="visible", timeout=5000)
                    hold_before = 150 if multi_step_sync else (340 if len(steps) > 1 else 220)
                    await highlight_locator(
                        page, loc, caption, accent_hex=accent_hex, hold_ms=hold_before
                    )
                    if on_frame is not None:
                        await on_frame()

                    spoken_sec = 0.0
                    step_t0 = time.monotonic()
                    if multi_step_sync and on_step_speak is not None:
                        spoken_idx += 1
                        remaining_steps = len(steps) - idx + 1
                        guidance = _format_step_guidance(
                            action, caption, val, spoken_idx, spoken_idx + remaining_steps - 1
                        )
                        spoken_sec = await on_step_speak(guidance)
                        step_t0 = time.monotonic()

                    if is_cancelled and is_cancelled():
                        await clear_highlight(page)
                        return SkillResult(
                            success=True,
                            feature_id=feature_id,
                            steps_run=steps_run,
                            current_page=urlparse(page.url).path or current_path,
                            message="Stopped walkthrough when you interrupted.",
                        )

                    if action == "fill":
                        await type_human_text(
                            page, loc, val, delay_ms=36 if multi_step_sync else 18
                        )
                    elif action == "select":
                        await loc.select_option(val)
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
                                min(remaining, 4.2),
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
                succeeded = True
                break
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
                await clear_highlight(page)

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
    return SkillResult(
        success=True,
        feature_id=feature_id,
        steps_run=steps_run,
        current_page=current_path,
        message=f"Demonstrated {feature.get('name', feature_id)} live on {current_path}.",
    )
