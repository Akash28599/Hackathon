"""Skill execution with stable selectors, step verification, retry, and guardrails."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel

from .guardrail import check_action_allowed
from .highlight import clear_highlight, highlight_locator

StepEventHook = Callable[[dict[str, Any]], Awaitable[None]]


class SkillResult(BaseModel):
    success: bool
    feature_id: str
    steps_run: int = 0
    current_page: str = ""
    message: str
    blocked: bool = False
    error: str | None = None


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


async def execute_feature_skill(
    page: Any,
    feature: dict[str, Any],
    *,
    base_url: str,
    accent_hex: str = "#7C3AED",
    on_step: StepEventHook | None = None,
) -> SkillResult:
    """Execute a product-map feature's steps with highlight, verification, retry, and guardrail."""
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

    for idx, step in enumerate(steps, start=1):
        action = str(step.get("action", "click")).lower()
        target = dict(step.get("target") or {})
        caption = str(step.get("say") or f"Step {idx}: {action}")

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
                    await page.goto(full_url, wait_until="domcontentloaded", timeout=10000)
                else:
                    loc = _resolve_locator(page, target)
                    await loc.wait_for(state="visible", timeout=5000)
                    await highlight_locator(page, loc, caption, accent_hex=accent_hex)
                    if action == "fill":
                        await loc.fill(str(step.get("value", "")))
                    elif action == "select":
                        await loc.select_option(str(step.get("value", "")))
                    else:
                        await loc.click(timeout=5000)
                    await clear_highlight(page)

                if step.get("expect_path"):
                    await page.wait_for_url(f"**{step['expect_path']}**", timeout=4000)
                elif step.get("expect_testid"):
                    await page.get_by_test_id(str(step["expect_testid"])).first.wait_for(
                        state="visible", timeout=4000
                    )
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

    current_path = urlparse(page.url).path or str(feature.get("page", "/"))
    return SkillResult(
        success=True,
        feature_id=feature_id,
        steps_run=steps_run,
        current_page=current_path,
        message=f"Demonstrated {feature.get('name', feature_id)} live on {current_path}.",
    )
