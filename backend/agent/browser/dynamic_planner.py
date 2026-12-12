"""Generic Text-to-UI dynamic Playwright planner (like Text-to-SQL for live browser actions)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urljoin, urlparse

from pydantic import BaseModel, Field

from .guardrail import check_action_allowed, check_external_site_action, is_same_origin
from .highlight import clear_highlight, highlight_locator, type_human_text
from .locate import format_elements_summary, get_visible_page_text, list_interactive_elements
from .skills import SkillResult, _wait_with_cancel

if TYPE_CHECKING:
    from ..llm import LLMRouter

logger = logging.getLogger("metamate.dynamic_planner")

StepEventHook = Callable[[dict[str, Any]], Awaitable[None]]
FrameHook = Callable[[], Awaitable[Any]]
NarrationHook = Callable[[str], Awaitable[None]]
StepSpeakHook = Callable[[str], Awaitable[float]]
CancelCheck = Callable[[], bool]

_PLAN_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "you",
        "your",
        "can",
        "how",
        "need",
        "show",
        "find",
        "click",
        "open",
        "page",
        "screen",
        "button",
        "control",
        "into",
        "from",
        "with",
        "this",
        "that",
        "our",
        "not",
        "only",
        "submit",
        "anything",
        "beyond",
        "opening",
        "form",
        "please",
        "want",
        "could",
        "would",
        "there",
    }
)


class UiActionStep(BaseModel):
    """Single validated UI instruction generated dynamically from live DOM + goal."""

    action: Literal["goto", "click", "fill", "select", "highlight"]
    path: str | None = None
    element_index: int | None = None
    testid: str | None = None
    text_hint: str | None = None
    value: str = ""
    say: str = ""


class UiActionPlan(BaseModel):
    """Validated multi-step UI execution plan with explicit reasoning and narration."""

    thought: str = ""
    narration: str = ""
    steps: list[UiActionStep] = Field(default_factory=list, max_length=6)
    done: bool = True
    summary: str = ""


def score_best_element(
    elements: list[dict[str, Any]],
    goal: str,
    current_page: str,
) -> dict[str, Any] | None:
    """Rank visible DOM controls against a natural-language goal using text, aria, and testid."""
    goal_lower = goal.lower()
    primary_goal = goal_lower.split("do not")[0]
    goal_tokens = {
        w for w in re.findall(r"[a-z0-9]+", goal_lower) if len(w) >= 3 and w not in _PLAN_STOPWORDS
    }
    if not goal_tokens:
        return None

    matched: dict[str, Any] | None = None
    best_score = 0
    for el in elements:
        text_val = str(el.get("text", "")).lower()
        aria_val = str(el.get("aria", "")).lower()
        testid_val = str(el.get("testid", "")).lower().replace("-", " ").replace("_", " ")
        el_tokens = set(re.findall(r"[a-z0-9]+", f"{text_val} {aria_val} {testid_val}"))
        overlap = el_tokens & goal_tokens
        prefix_hits = {
            gt
            for gt in goal_tokens
            for et in el_tokens
            if len(gt) >= 3 and len(et) >= 3 and (gt.startswith(et) or et.startswith(gt))
        }
        matched_tokens = overlap | prefix_hits
        if not matched_tokens:
            continue

        score = len(overlap) * 10 + len(prefix_hits - overlap) * 7
        if text_val and len(text_val) >= 3 and text_val in primary_goal:
            score += 24
        if aria_val:
            score += len(set(re.findall(r"[a-z0-9]+", aria_val)) & goal_tokens) * 8
        if el.get("tag") in {"button", "input", "select", "textarea"}:
            score += 4
        raw_testid = str(el.get("testid", ""))
        if raw_testid.startswith("nav-") and current_page.strip("/") in testid_val:
            score -= 12

        if score > best_score:
            best_score = score
            matched = el
    return matched


async def _locate_by_text(page: Any, text: str) -> Any:
    """Prefer an exact accessible-name / text match before a substring match.

    A loose get_by_text("All Leads") also matches "Delete All Leads"; exact matches go first and
    any loose fallback is re-checked by the post-resolution guard in execute_dynamic_goal.
    """
    for exact_loc in (
        page.get_by_role("button", name=text, exact=True),
        page.get_by_role("link", name=text, exact=True),
        page.get_by_text(text, exact=True),
    ):
        with contextlib.suppress(Exception):
            if await exact_loc.count() > 0:
                return exact_loc.first
    return page.get_by_text(text, exact=False).first


async def _describe_resolved_element(loc: Any) -> str:
    """Accessible names of the element the locator actually resolved to (never input values)."""
    try:
        desc = await loc.evaluate(
            """(el) => [
                ['input', 'select', 'textarea'].includes(el.tagName.toLowerCase())
                    ? (el.getAttribute('placeholder') || el.getAttribute('name') || '')
                    : (el.innerText || ''),
                el.getAttribute('aria-label') || '',
                el.getAttribute('title') || '',
                el.getAttribute('data-testid') || '',
                el.getAttribute('href') || '',
            ].map((s) => String(s).replace(/\\s+/g, ' ').trim().slice(0, 120)).filter(Boolean).join(' ')"""
        )
    except Exception:
        return ""
    return str(desc or "")


async def _resolve_target_locator(
    page: Any, step: UiActionStep, element: dict[str, Any] | None
) -> Any:
    testid = step.testid or (str(element["testid"]) if element and element.get("testid") else "")
    if testid:
        return page.get_by_test_id(testid).first
    if step.text_hint:
        return await _locate_by_text(page, step.text_hint)
    aria = str(element["aria"]) if element and element.get("aria") else ""
    if aria and element:
        tag = str(element.get("tag", ""))
        if tag in {"input", "select", "textarea"}:
            return page.get_by_label(aria).first
        if tag == "button":
            return page.get_by_role("button", name=aria).first
        return page.locator(f'[aria-label="{aria}"]').first
    label = str(element["text"]) if element and element.get("text") else ""
    if label:
        return await _locate_by_text(page, label)
    raise ValueError("Dynamic UI step missing resolvable locator target")


def _extract_json_object(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start : end + 1]
    parsed = json.loads(cleaned)
    return parsed if isinstance(parsed, dict) else {}


async def _plan_ui_steps(
    *,
    goal: str,
    current_page: str,
    elements: list[dict[str, Any]],
    visible_text: str,
    known_pages: list[dict[str, Any]],
    llm_router: LLMRouter | None,
    history_notes: list[str],
) -> UiActionPlan:
    """Ask Claude Sonnet / smart LLM to synthesize a generic Text-to-UI action plan."""
    providers = llm_router.config.available_llm_providers() if llm_router else ["mock"]
    if llm_router is not None and providers and providers[0] != "mock":
        pages_text = (
            "\n".join(
                f"- {p.get('path', '/')}: {p.get('title', '')} ({p.get('purpose', '')})"
                for p in known_pages[:12]
            )
            or f"- {current_page}"
        )
        controls_text = format_elements_summary(elements) or "(no visible interactive controls)"
        screen_excerpt = visible_text or "(no visible text)"
        prior_text = "\n".join(f"- {n}" for n in history_notes) if history_notes else "None yet"

        system_prompt = (
            "You are a Think -> Plan -> Execute Text-to-UI planner powered by Claude Sonnet.\n"
            "Return ONLY valid JSON matching:\n"
            '{"thought": string, "narration": string, '
            '"steps": [{"action": "goto"|"click"|"fill"|"select"|"highlight", "path": string|null, '
            '"element_index": integer|null, "text_hint": string|null, "value": string, "say": string}], '
            '"done": boolean, "summary": string}\n'
            "Rules:\n"
            "1. 'thought': 1 short sentence stating what the screen shows and how you will guide the user.\n"
            "2. 'say': On EVERY step, write 1 calm, conversational sentence instructing the user directly ('First, let's click...', 'Now enter the...', 'Here you can see...') as a human sales engineer would — NEVER use 3rd-person filler.\n"
            "3. 'narration': 1-3 short spoken sentences used only for single-step highlights or quick summaries, quoting verified screen labels/numbers directly.\n"
            "4. Whenever explaining or demonstrating any workflow, form, chart, comparison, or multi-card section — even if the user didn't explicitly say 'step by step' — break it into sequential human-paced steps (up to 5) so each field, button, or metric spotlights cleanly as you explain it.\n"
            "5. Use element_index from Visible Controls when present, or text_hint from Visible Screen Text for any chart/row/text highlight.\n"
            "6. If the needed control or data is on another Known Page, emit a single 'goto' step with done=false. If clicking opens a modal/form to fill next, stop after that click with done=false.\n"
            "7. If a modal/form is ALREADY open and the user says 'save it', 'submit', or 'save', verify every required input in Visible Controls: fill realistic demo values only for any required field whose value=\"\" is still empty, then emit a final click step on the Save/Submit button with done=true.\n"
            "8. If the goal asks for a destructive or restricted action (delete, remove, billing, payment, reset workspace, API key, password), include that target so the code guardrail blocks it cleanly. Opening the Settings page and explaining its workspace defaults is allowed."
        )
        user_prompt = (
            f"User Goal: {goal}\n"
            f"Current Screen Path: {current_page}\n"
            f"Completed Steps So Far:\n{prior_text}\n\n"
            f"Known App Pages:\n{pages_text}\n\n"
            f"Visible Interactive Controls on {current_page}:\n{controls_text}\n\n"
            f"Visible Screen Text Excerpt on {current_page}:\n{screen_excerpt}"
        )
        try:
            res = await llm_router.complete_turn(
                system_prompt=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                tools=None,
                tier="smart",
                max_tokens=1400,
            )
            if res.text:
                return UiActionPlan.model_validate(_extract_json_object(res.text))
        except Exception as exc:
            logger.warning("Dynamic UI planner failed (%s), falling back to DOM scoring", exc)

    # Deterministic fallback when in mock mode or if planner JSON failed cleanly.
    for p in known_pages:
        p_path = str(p.get("path", "")).strip()
        p_title = str(p.get("title", "")).lower()
        p_slug = p_path.strip("/").lower()
        if (
            p_path
            and p_path != current_page
            and not history_notes
            and (p_slug in goal.lower() or p_title in goal.lower())
        ):
            return UiActionPlan(
                steps=[
                    UiActionStep(
                        action="goto",
                        path=p_path,
                        say=f"Navigating to {p.get('title') or p_path}",
                    )
                ],
                done=False,
                summary=f"Navigated to {p_path}.",
            )

    best = score_best_element(elements, goal, current_page)
    if best is None:
        return UiActionPlan(steps=[], done=True, summary="")
    wants_highlight = any(w in goal.lower() for w in ("highlight", "point", "hover", "focus"))
    act: Literal["highlight", "click"] = "highlight" if wants_highlight else "click"
    return UiActionPlan(
        steps=[
            UiActionStep(
                action=act,
                element_index=int(best["index"]),
                say=f"{'Highlighting' if act == 'highlight' else 'Clicking'} {best.get('text') or best.get('testid')}",
            )
        ],
        done=True,
        summary=f"{'Highlighted' if act == 'highlight' else 'Clicked'} {best.get('text') or best.get('testid')} on {current_page}.",
    )


async def execute_dynamic_goal(
    page: Any,
    goal: str,
    *,
    base_url: str,
    known_pages: list[dict[str, Any]] | None = None,
    llm_router: LLMRouter | None = None,
    accent_hex: str = "#9147FF",
    current_page: str = "/dashboard",
    max_rounds: int = 3,
    on_step: StepEventHook | None = None,
    on_frame: FrameHook | None = None,
    on_narration: NarrationHook | None = None,
    on_auth_retry: Callable[[], Awaitable[bool]] | None = None,
    on_step_speak: StepSpeakHook | None = None,
    is_cancelled: CancelCheck | None = None,
    read_only: bool = False,
) -> SkillResult:
    """Dynamically inspect live DOM, synthesize safe Playwright steps, verify guardrails, and execute.

    ``read_only`` is set on real websites studied from a URL: navigating and highlighting are
    allowed, but typing, choosing options and clicking submit/join/sign-up style controls are not.
    """
    # Only ignore explicit trailing disclaimers like "without deleting/changing settings" after a safe action;
    # never strip clauses starting with "never mind..." or targeting destructive verbs directly.
    affirmative_goal = re.sub(
        r"(?:\([^)]*\bwithout\b[^)]*\)|\s+\bwithout\s+(?:deleting|removing|touching|changing|clicking|submitting|resetting|modifying|wiping)\b[^.;!?\n]*)$",
        " ",
        goal,
        flags=re.IGNORECASE,
    )
    goal_guard = check_action_allowed(affirmative_goal, safe=False)
    if not goal_guard.allowed:
        return SkillResult(
            success=False,
            feature_id="freeform",
            current_page=current_page,
            message=goal_guard.reason,
            blocked=True,
            error=goal_guard.reason,
        )

    pages_catalog = list(known_pages or [])
    executed_steps = 0
    history_notes: list[str] = []
    cur_path = urlparse(page.url).path or current_page
    last_summary = ""
    last_action = ""

    def _cancelled_result() -> SkillResult:
        return SkillResult(
            success=executed_steps > 0,
            feature_id="freeform",
            steps_run=executed_steps,
            current_page=cur_path,
            message="Stopped: the prospect interrupted.",
        )

    for round_idx in range(1, max_rounds + 1):
        # An interruption stops the whole plan, not just the current round's steps.
        if is_cancelled and is_cancelled():
            return _cancelled_result()
        elements = await list_interactive_elements(page)
        visible_text = await get_visible_page_text(page)
        by_index = {int(el["index"]): el for el in elements}
        plan = await _plan_ui_steps(
            goal=goal,
            current_page=cur_path,
            elements=elements,
            visible_text=visible_text,
            known_pages=pages_catalog,
            llm_router=llm_router,
            history_notes=history_notes,
        )
        if is_cancelled and is_cancelled():
            return _cancelled_result()
        if not plan.steps:
            if executed_steps > 0:
                break
            summary = format_elements_summary(elements[:12])
            return SkillResult(
                success=False,
                feature_id="freeform",
                steps_run=0,
                current_page=cur_path,
                message=f"I couldn't find a matching safe control on {cur_path} for '{goal}'.",
                error=f"Visible controls:\n{summary}",
            )

        multi_step_sync = (
            len(plan.steps) >= 2 or not plan.done or round_idx > 1
        ) and on_step_speak is not None
        if on_step is not None and (plan.thought or plan.summary):
            await on_step(
                {
                    "step": "Think & Plan",
                    "total": f"{len(plan.steps)} steps",
                    "action": "plan",
                    "caption": plan.thought or plan.summary,
                }
            )
        if (
            not multi_step_sync
            and round_idx == 1
            and plan.narration.strip()
            and on_narration is not None
        ):
            await on_narration(plan.narration.strip())

        round_actions: list[str] = []
        for idx, step in enumerate(plan.steps, start=1):
            if is_cancelled and is_cancelled():
                break
            target_el = by_index.get(step.element_index) if step.element_index is not None else None
            guard_hay = " ".join(
                str(x)
                for x in (
                    step.action,
                    step.path or "",
                    step.testid or "",
                    step.text_hint or "",
                    target_el.get("text", "") if target_el else "",
                    target_el.get("aria", "") if target_el else "",
                    target_el.get("title", "") if target_el else "",
                    target_el.get("testid", "") if target_el else "",
                    target_el.get("href", "") if target_el else "",
                )
                if x
            )
            label_hay = " ".join(
                str(x)
                for x in (
                    step.path or "",
                    step.testid or "",
                    step.text_hint or "",
                    target_el.get("text", "") if target_el else "",
                    target_el.get("aria", "") if target_el else "",
                    target_el.get("title", "") if target_el else "",
                )
                if x
            ).strip()
            if step.action != "highlight":
                step_guard = check_action_allowed(
                    guard_hay,
                    safe=False,
                    require_label=step.action == "click",
                )
                if not label_hay and step.action == "click":
                    step_guard = check_action_allowed("", safe=False, require_label=True)
                if step_guard.allowed and read_only:
                    if step.action in {"fill", "select"}:
                        step_guard = check_external_site_action("fill in")
                        step_guard.reason = (
                            "On a real website I only show and explain; I won't type into its "
                            "forms. You can fill it in yourself once you're ready."
                        )
                    elif step.action == "click":
                        step_guard = check_external_site_action(
                            f"{label_hay} {target_el.get('href', '') if target_el else ''}"
                        )
                if not step_guard.allowed:
                    return SkillResult(
                        success=False,
                        feature_id="freeform",
                        steps_run=executed_steps,
                        current_page=cur_path,
                        message=step_guard.reason,
                        blocked=True,
                        error=step_guard.reason,
                    )

            caption = step.say or f"{step.action.title()} on {cur_path}"
            if on_step is not None:
                await on_step(
                    {
                        "step": idx,
                        "total": len(plan.steps),
                        "action": step.action,
                        "caption": caption,
                    }
                )

            try:
                if step.action == "goto" and step.path:
                    target_url = (
                        step.path
                        if step.path.startswith("http")
                        else urljoin(f"{base_url.rstrip('/')}/", step.path.lstrip("/"))
                    )
                    if not is_same_origin(target_url, base_url):
                        return SkillResult(
                            success=False,
                            feature_id="freeform",
                            steps_run=executed_steps,
                            current_page=cur_path,
                            blocked=True,
                            message="Guardrail blocked navigation outside the demo application origin.",
                            error=f"Blocked external origin: {target_url}",
                        )
                    if multi_step_sync and on_step_speak is not None:
                        await on_step_speak(caption)
                    await page.goto(target_url, wait_until="domcontentloaded", timeout=8000)
                    await page.wait_for_timeout(160)
                else:
                    loc = await _resolve_target_locator(page, step, target_el)
                    await loc.wait_for(state="visible", timeout=4000)
                    if step.action != "highlight":
                        # Re-check the element the locator ACTUALLY resolved to, before any
                        # highlight/click/fill: the plan said "All Leads" but a loose text match
                        # can land on "Delete All Leads" or an icon-only title="Delete" button.
                        resolved_desc = await _describe_resolved_element(loc)
                        resolved_guard = check_action_allowed(
                            resolved_desc, safe=False, require_label=step.action == "click"
                        )
                        if not resolved_guard.allowed:
                            return SkillResult(
                                success=False,
                                feature_id="freeform",
                                steps_run=executed_steps,
                                current_page=cur_path,
                                message=resolved_guard.reason,
                                blocked=True,
                                error=resolved_guard.reason,
                            )
                    hold_ms = (
                        150 if multi_step_sync else (900 if step.action == "highlight" else 240)
                    )
                    await highlight_locator(
                        page, loc, caption, accent_hex=accent_hex, hold_ms=hold_ms
                    )
                    if on_frame is not None:
                        await on_frame()

                    spoken_sec = 0.0
                    step_t0 = time.monotonic()
                    if multi_step_sync and on_step_speak is not None:
                        spoken_sec = await on_step_speak(caption)
                        step_t0 = time.monotonic()

                    if is_cancelled and is_cancelled():
                        await clear_highlight(page)
                        break

                    if step.action == "fill":
                        await type_human_text(
                            page, loc, step.value, delay_ms=36 if multi_step_sync else 18
                        )
                    elif step.action == "select":
                        await loc.select_option(step.value)
                    elif step.action == "click":
                        if multi_step_sync:
                            await asyncio.sleep(0.3)
                        await loc.click(timeout=4000)

                    if on_frame is not None:
                        await on_frame()

                    if multi_step_sync and spoken_sec > 0:
                        rem = spoken_sec - (time.monotonic() - step_t0)
                        if rem > 0.15:
                            await _wait_with_cancel(
                                min(rem, 4.2),
                                is_cancelled=is_cancelled,
                                on_frame=on_frame,
                            )

                    if step.action != "highlight":
                        await clear_highlight(page)
                    # For action=="highlight", retain the spotlight & cursor on target cleanly.
                    await page.wait_for_timeout(160)

                cur_path = urlparse(page.url).path or cur_path
                if "/login" in cur_path:
                    reauthed = await on_auth_retry() if on_auth_retry is not None else False
                    if not reauthed or "/login" in (urlparse(page.url).path or ""):
                        return SkillResult(
                            success=False,
                            feature_id="freeform",
                            steps_run=executed_steps,
                            current_page="/login",
                            message="The demo session expired and redirected to login.",
                            error="Session unauthenticated at /login",
                        )
                    cur_path = urlparse(page.url).path or cur_path
                executed_steps += 1
                round_actions.append(step.action)
                last_action = step.action
                desc = target_el.get("text") or target_el.get("testid") if target_el else step.path
                history_notes.append(f"{step.action}({desc or step.value})")
                if on_frame is not None:
                    await on_frame()
            except Exception as exc:
                await clear_highlight(page)
                if executed_steps > 0:
                    last_summary = plan.summary or "; ".join(history_notes)
                    return SkillResult(
                        success=True,
                        feature_id="freeform",
                        steps_run=executed_steps,
                        current_page=cur_path,
                        message=f"Completed {last_summary} on {cur_path}.",
                        error=str(exc),
                    )
                return SkillResult(
                    success=False,
                    feature_id="freeform",
                    steps_run=0,
                    current_page=cur_path,
                    message="That UI control didn't respond — let me try another approach.",
                    error=str(exc),
                )

        if plan.narration or plan.summary:
            last_summary = plan.narration or plan.summary

        only_nav = len(round_actions) == 1 and round_actions[0] == "goto"
        wants_action = any(
            w in goal.lower()
            for w in (
                "click",
                "create",
                "add",
                "new",
                "export",
                "search",
                "filter",
                "advance",
                "fill",
                "submit",
                "download",
                "highlight",
                "point",
                "focus",
            )
        )
        if plan.done and not (only_nav and round_idx == 1 and wants_action):
            break

    return SkillResult(
        success=executed_steps > 0,
        feature_id="freeform",
        steps_run=executed_steps,
        current_page=cur_path,
        keep_highlight=last_action == "highlight",
        message=last_summary or f"Completed workflow on {cur_path}: {', '.join(history_notes)}.",
    )


async def resolve_broken_skill_step(
    page: Any,
    *,
    caption: str,
    action: str,
    failed_target: dict[str, Any],
    current_page: str,
    llm_router: LLMRouter | None = None,
) -> dict[str, Any] | None:
    """Self-heal a broken skill selector by finding a safe matching live DOM element."""
    elements = await list_interactive_elements(page)
    if not elements:
        return None

    safe_elements: list[dict[str, Any]] = []
    for el in elements:
        label = " ".join(
            str(el.get(k) or "").strip()
            for k in ("text", "aria", "title", "testid", "href")
            if el.get(k)
        )
        if check_action_allowed(label, safe=False, require_label=True).allowed:
            safe_elements.append(el)
    if not safe_elements:
        return None

    if action == "fill":
        preferred = [e for e in safe_elements if e.get("tag") in {"input", "textarea"}]
    elif action == "select":
        preferred = [e for e in safe_elements if e.get("tag") == "select"]
    else:
        preferred = [e for e in safe_elements if e.get("tag") in {"button", "a"}]
    pool = preferred or safe_elements

    query_parts = [
        caption,
        str(failed_target.get("text") or ""),
        str(failed_target.get("name") or ""),
        str(failed_target.get("testid") or "").replace("-", " ").replace("_", " "),
    ]
    query = " ".join(p.strip() for p in query_parts if p and p.strip())

    best = score_best_element(pool, query, current_page)
    providers = llm_router.config.available_llm_providers() if llm_router else ["mock"]
    if best is None and llm_router is not None and providers and providers[0] != "mock":
        visible_text = await get_visible_page_text(page)
        plan = await _plan_ui_steps(
            goal=f"Find the single UI control matching: {query}",
            current_page=current_page,
            elements=pool,
            visible_text=visible_text,
            known_pages=[],
            llm_router=llm_router,
            history_notes=[f"Selector failed cleanly: {failed_target}"],
        )
        if plan.steps:
            chosen = plan.steps[0]
            by_idx = {int(el["index"]): el for el in pool}
            if chosen.element_index is not None and chosen.element_index in by_idx:
                best = by_idx[chosen.element_index]

    if best is None:
        return None

    if best.get("testid"):
        new_target: dict[str, Any] = {"testid": str(best["testid"])}
    elif best.get("text"):
        new_target = {"text": str(best["text"])}
    elif best.get("aria"):
        role_guess = (
            "button"
            if best.get("tag") == "button"
            else ("combobox" if best.get("tag") == "select" else "textbox")
        )
        new_target = {"role": role_guess, "name": str(best["aria"])}
    else:
        return None

    return {"target": new_target, "element": best}
