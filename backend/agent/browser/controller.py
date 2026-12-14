"""Playwright browser session manager with pre-login, CDP screencast, and LiveKit/WS video."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
from collections.abc import Awaitable, Callable
from io import BytesIO
from typing import Any
from urllib.parse import urlparse

from PIL import Image
from playwright.async_api import (
    Browser,
    BrowserContext,
    CDPSession,
    Page,
    Playwright,
    async_playwright,
)

from ..config import AgentConfig, get_agent_config
from .dialogs import close_open_dialogs, open_dialog_name
from .dynamic_planner import execute_dynamic_goal
from .guardrail import check_action_allowed, is_same_origin
from .highlight import smooth_human_walkthrough_scroll
from .scroll import ScrollDirection, freeze_scroll, scroll_viewport, section_in_view
from .skills import SkillResult, execute_feature_skill

logger = logging.getLogger(__name__)

FrameCallback = Callable[[str], Awaitable[None]]  # receives base64-encoded JPEG frame


class _SharedChromium:
    """One Chromium process shared by every call on this event loop.

    Launching Chromium is the slow part of a call's start on a small container, so it is done
    once (at API startup via ``prewarm_shared_browser``) and each call only opens a new,
    isolated browser context, which takes milliseconds.
    """

    def __init__(self) -> None:
        self.playwright: Playwright | None = None
        self.browser: Browser | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.headless = True
        # Cookies/localStorage of a finished sandbox login, keyed by sandbox origin. A new
        # context starts already signed in, so the login form is skipped on later calls.
        self.storage_states: dict[str, Any] = {}
        self._lock: asyncio.Lock | None = None

    def _usable(self) -> bool:
        return (
            self.browser is not None
            and self.loop is asyncio.get_running_loop()
            and self.browser.is_connected()
        )

    async def get(self, *, headless: bool = True) -> Browser:
        loop = asyncio.get_running_loop()
        if self._lock is None or self.loop is not loop:
            self._lock = asyncio.Lock()
        async with self._lock:
            if self._usable() and self.headless == headless and self.browser is not None:
                return self.browser
            if self.loop is loop:
                await self.close()
            else:
                # Objects bound to another (closed) loop cannot be awaited here; drop them.
                self.playwright = None
                self.browser = None
                self.storage_states.clear()
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=headless)
            self.loop = loop
            self.headless = headless
            return self.browser

    async def close(self) -> None:
        if self.browser is not None:
            with contextlib.suppress(Exception):
                await self.browser.close()
        if self.playwright is not None:
            with contextlib.suppress(Exception):
                await self.playwright.stop()
        self.browser = None
        self.playwright = None
        self.storage_states.clear()


_shared = _SharedChromium()


async def prewarm_shared_browser() -> bool:
    """Launch the shared Chromium ahead of the first call. Returns False if it cannot start."""
    try:
        await _shared.get()
        return True
    except Exception as exc:
        logger.warning("Chromium pre-warm failed (%s)", type(exc).__name__)
        return False


async def close_shared_browser() -> None:
    await _shared.close()


def _origin(url: str) -> str:
    """scheme://host[:port] in lower case, or "" for non-http(s) URLs."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}".lower()


class BrowserController:
    """Controls a 1280x720 Chromium page, pre-logs into DEMO_APP_URL, and streams screencasts."""

    WIDTH = 1280
    HEIGHT = 720

    def __init__(
        self,
        config: AgentConfig | None = None,
        *,
        base_url: str | None = None,
        demo_user: str | None = None,
        demo_pass: str | None = None,
    ) -> None:
        self.config = config or get_agent_config()
        self.base_url = (base_url or self.config.demo_app_url).rstrip("/")
        self.demo_user = demo_user if demo_user is not None else self.config.demo_user
        self.demo_pass = (
            demo_pass if demo_pass is not None else self.config.demo_pass.get_secret_value()
        )
        self.bot_blocked = False
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._cdp: CDPSession | None = None
        self._frame_callbacks: list[FrameCallback] = []
        self._video_source: Any | None = None
        self._latest_frame_b64: str | None = None
        self._screencast_active = False
        self._lock = asyncio.Lock()
        self._walkthrough_task: asyncio.Task[Any] | None = None
        self._scrolling = False
        self._scroll_halted = False
        self.current_page = "/" if base_url else "/dashboard"

    @property
    def page(self) -> Page | None:
        return self._page

    @property
    def latest_frame_b64(self) -> str | None:
        return self._latest_frame_b64

    def add_frame_callback(self, cb: FrameCallback) -> None:
        self._frame_callbacks.append(cb)

    def attach_livekit_video_source(self, video_source: Any) -> None:
        """Attach an rtc.VideoSource(1280, 720) to push RGBA frames into LiveKit."""
        self._video_source = video_source

    async def start(self, *, headless: bool = True) -> bool:
        """Open a 1280x720 page on the shared Chromium, stream it, then pre-login to the site.

        The screencast starts on the blank page, before navigation, so the call room shows the
        product screen as soon as the first paint lands instead of after the whole login.
        """
        async with self._lock:
            if self._page is not None:
                return True
            try:
                browser = await _shared.get(headless=headless)
                demo_origin = _origin(self.config.demo_app_url)
                saved_state = (
                    _shared.storage_states.get(demo_origin)
                    if demo_origin and _origin(self.base_url) == demo_origin
                    else None
                )
                self._context = await browser.new_context(
                    viewport={"width": self.WIDTH, "height": self.HEIGHT},
                    storage_state=saved_state,
                )
                self._page = await self._context.new_page()
                await self._start_screencast()
                await self._pre_login()
                await self.capture_snapshot_b64()
                return True
            except Exception as exc:
                logger.warning("BrowserController failed to start (%s)", type(exc).__name__)
                await self._close_unlocked()
                return False

    async def _dismiss_banners(self) -> None:
        if self._page is None:
            return
        for text in ("Accept", "Got it", "Close", "Dismiss"):
            try:
                btn = self._page.get_by_role("button", name=text).first
                if await btn.is_visible(timeout=400):
                    await btn.click(timeout=500)
            except Exception:
                pass

    async def _pre_login(self) -> bool:
        if self._page is None:
            return False
        base = self.base_url.rstrip("/")
        if not base:
            return False
        # DEMO_USER / DEMO_PASS belong to the DEMO_APP_URL sandbox only. They are typed solely
        # when both the configured base AND the page actually loaded share that exact origin
        # (scheme + host + port), so a redirect or an external site never receives them.
        demo_origin = _origin(self.config.demo_app_url)
        is_orbit_sandbox = bool(demo_origin) and _origin(base) == demo_origin
        try:
            if is_orbit_sandbox:
                sandbox = self.config.demo_app_url.rstrip("/")
                if demo_origin in _shared.storage_states:
                    # Signed-in session from an earlier call: go straight to the dashboard.
                    await self._page.goto(
                        f"{sandbox}/dashboard", wait_until="domcontentloaded", timeout=10000
                    )
                if "/dashboard" not in self._page.url:
                    await self._page.goto(
                        f"{sandbox}/login", wait_until="domcontentloaded", timeout=10000
                    )
                    email_loc = self._page.get_by_test_id("login-email")
                    if _origin(self._page.url) == demo_origin and await email_loc.is_visible(
                        timeout=3000
                    ):
                        await email_loc.fill(self.demo_user)
                        # Secret stays exclusively inside Playwright fill; never logged or sent
                        # to an LLM.
                        await self._page.get_by_test_id("login-password").fill(self.demo_pass)
                        await self._page.get_by_test_id("login-submit").click(timeout=5000)
                        await self._page.wait_for_url("**/dashboard**", timeout=8000)
                if self._context is not None and "/dashboard" in self._page.url:
                    with contextlib.suppress(Exception):
                        _shared.storage_states[demo_origin] = await self._context.storage_state()
            else:
                await self._page.goto(base, wait_until="domcontentloaded", timeout=10000)
                page_text = (await self._page.inner_text("body") or "")[:900].lower()
                if any(
                    sig in page_text
                    for sig in (
                        "verify you are human",
                        "checking your browser",
                        "just a moment...",
                        "cloudflare",
                    )
                ):
                    self.bot_blocked = True
                    logger.warning("Target site %s appears protected by anti-bot challenge", base)
                    return False
                # Other origins are browsed as public visitors: credentials are never auto-filled
                # on them (the old generic password-field fill posted demo creds to third parties).
                if self.demo_user or self.demo_pass:
                    logger.info("Not auto-filling credentials on non-sandbox origin %s", base)
            await self._dismiss_banners()
            await self._page.wait_for_timeout(120)
            self.current_page = urlparse(self._page.url).path or "/"
            logger.info("Pre-warmed browser session at %s (%s)", base, self.current_page)
            return "/login" not in self.current_page
        except Exception as exc:
            logger.warning(
                "Target site session open did not complete (%s); continuing cleanly",
                type(exc).__name__,
            )
            return False

    async def _start_screencast(self) -> None:
        if self._page is None or self._context is None or self._screencast_active:
            return
        self._cdp = await self._context.new_cdp_session(self._page)

        async def _on_frame(event: dict[str, Any]) -> None:
            b64_data = str(event.get("data", ""))
            session_id = event.get("sessionId")
            if self._cdp is not None and session_id is not None:
                with contextlib.suppress(Exception):
                    await self._cdp.send("Page.screencastFrameAck", {"sessionId": session_id})
            if not b64_data:
                return
            self._latest_frame_b64 = b64_data
            if self._video_source is not None:
                self._push_to_livekit_source(b64_data)
            if self._frame_callbacks:
                await asyncio.gather(
                    *(cb(b64_data) for cb in self._frame_callbacks),
                    return_exceptions=True,
                )

        self._cdp.on("Page.screencastFrame", _on_frame)
        await self._cdp.send(
            "Page.startScreencast",
            {
                "format": "jpeg",
                "quality": 78,
                "maxWidth": self.WIDTH,
                "maxHeight": self.HEIGHT,
                "everyNthFrame": 1,
            },
        )
        self._screencast_active = True

    def _push_to_livekit_source(self, b64_jpeg: str) -> None:
        vs = self._video_source
        if vs is None:
            return
        try:
            from livekit import rtc

            raw = base64.b64decode(b64_jpeg)
            img = Image.open(BytesIO(raw)).convert("RGBA")
            if img.size != (self.WIDTH, self.HEIGHT):
                img = img.resize((self.WIDTH, self.HEIGHT))
            frame = rtc.VideoFrame(
                width=self.WIDTH,
                height=self.HEIGHT,
                type=rtc.VideoBufferType.RGBA,
                data=img.tobytes(),
            )
            vs.capture_frame(frame)
        except Exception:
            pass

    async def show_feature(
        self,
        feature: dict[str, Any],
        *,
        accent_hex: str = "#9147FF",
        llm_router: Any = None,
        on_step: Any | None = None,
        on_step_speak: Any | None = None,
        on_repaired: Any | None = None,
        is_cancelled: Any | None = None,
    ) -> SkillResult:
        """Execute a feature skill inside the shared Chromium page."""
        if self._walkthrough_task is not None and not self._walkthrough_task.done():
            self._walkthrough_task.cancel()

        if self._page is None:
            started = await self.start()
            if not started or self._page is None:
                return SkillResult(
                    success=False,
                    feature_id=str(feature.get("id", "")),
                    message="Demo browser is unavailable right now — walking you through verbally.",
                    error="Playwright browser unavailable",
                )

        result = await execute_feature_skill(
            self._page,
            feature,
            base_url=self.base_url,
            accent_hex=accent_hex,
            llm_router=llm_router,
            on_step=on_step,
            on_frame=self.capture_snapshot_b64,
            on_auth_retry=self._pre_login,
            on_step_speak=on_step_speak,
            on_repaired=on_repaired,
            is_cancelled=is_cancelled,
        )
        if result.current_page:
            self.current_page = result.current_page
        # Capture fresh frame immediately, then run non-blocking smooth mouse glide + scroll.
        await self.capture_snapshot_b64()
        if result.success and self._page is not None and not result.keep_highlight:
            self._walkthrough_task = asyncio.create_task(
                smooth_human_walkthrough_scroll(
                    self._page,
                    accent_hex=accent_hex,
                    on_frame=self.capture_snapshot_b64,
                )
            )
        return result

    async def freeform_action(
        self,
        goal: str,
        *,
        accent_hex: str = "#9147FF",
        known_pages: list[dict[str, Any]] | None = None,
        llm_router: Any = None,
        on_step: Any | None = None,
        on_narration: Any | None = None,
        on_step_speak: Any | None = None,
        is_cancelled: Any | None = None,
        read_only: bool = False,
    ) -> SkillResult:
        """Dynamic Text-to-UI planner & executor (max 3 rounds / 6 steps) with code guardrails."""
        if self._walkthrough_task is not None and not self._walkthrough_task.done():
            self._walkthrough_task.cancel()

        if self._page is None:
            started = await self.start()
            if not started or self._page is None:
                return SkillResult(
                    success=False,
                    feature_id="freeform",
                    message="Demo browser is unavailable right now — answering verbally.",
                    error="Playwright browser unavailable",
                )

        result = await execute_dynamic_goal(
            self._page,
            goal,
            base_url=self.base_url,
            known_pages=known_pages,
            llm_router=llm_router,
            accent_hex=accent_hex,
            current_page=self.current_page,
            on_step=on_step,
            on_frame=self.capture_snapshot_b64,
            on_narration=on_narration,
            on_auth_retry=self._pre_login,
            on_step_speak=on_step_speak,
            is_cancelled=is_cancelled,
            read_only=read_only,
        )
        if result.current_page:
            self.current_page = result.current_page
        await self.capture_snapshot_b64()
        if result.success and self._page is not None and not result.keep_highlight:
            self._walkthrough_task = asyncio.create_task(
                smooth_human_walkthrough_scroll(
                    self._page,
                    accent_hex=accent_hex,
                    on_frame=self.capture_snapshot_b64,
                )
            )
        return result

    async def remote_click_at(
        self, x: int, y: int, *, accent_hex: str = "#10B981"
    ) -> dict[str, Any]:
        """Forward a guarded prospect click from the live video stream into Playwright."""
        cx = max(0, min(self.WIDTH - 1, int(x)))
        cy = max(0, min(self.HEIGHT - 1, int(y)))
        if self._walkthrough_task is not None and not self._walkthrough_task.done():
            self._walkthrough_task.cancel()

        if self._page is None:
            started = await self.start()
            if not started or self._page is None:
                return {"ok": False, "blocked": False, "error": "Playwright browser unavailable"}

        page = self._page
        prev_path = urlparse(page.url).path or self.current_page
        hit = await page.evaluate(
            """([px, py]) => {
                const raw = document.elementFromPoint(px, py);
                if (!raw) return null;
                const el = raw.closest("button, a, input, select, textarea, [role='button'], [data-testid]") || raw;
                const tag = (el.tagName || "").toLowerCase();
                const isField = ["input", "select", "textarea"].includes(tag);
                // Never read el.value: a typed password / email must not reach labels, logs or the LLM.
                const fieldLabel = isField
                    ? ((el.labels && el.labels[0] && el.labels[0].innerText) || el.getAttribute("placeholder") || el.getAttribute("name") || "")
                    : "";
                const text = (isField ? fieldLabel : (el.innerText || "")).replace(/\\s+/g, " ").trim().slice(0, 80);
                const aria = (el.getAttribute("aria-label") || "").trim().slice(0, 80);
                const title = (el.getAttribute("title") || "").trim().slice(0, 80);
                const testid = (el.getAttribute("data-testid") || "").trim();
                const href = (el.getAttribute("href") || "").trim();
                const interactive = ["button", "a", "input", "select", "textarea"].includes(tag) || el.getAttribute("role") === "button" || Boolean(testid);
                return {tag, text, aria, title, testid, href, interactive};
            }""",
            [cx, cy],
        )
        label = ""
        tag = ""
        testid = ""
        interactive = False
        href = ""
        aria = ""
        title = ""
        if isinstance(hit, dict):
            tag = str(hit.get("tag") or "")
            testid = str(hit.get("testid") or "")
            href = str(hit.get("href") or "")
            aria = str(hit.get("aria") or "")
            title = str(hit.get("title") or "")
            interactive = bool(hit.get("interactive"))
            label = str(hit.get("text") or aria or title or testid or "").strip()

        if (
            href
            and href.startswith(("http://", "https://"))
            and not is_same_origin(href, self.base_url)
        ):
            return {
                "ok": False,
                "blocked": True,
                "reason": "Guardrail blocked navigation outside the demo application origin.",
                "label": label or href,
                "current_page": prev_path,
            }

        # Guard every accessible name of the control, not just its visible text: icon-only
        # buttons (title="Delete") and links (href="/logout") carry intent in these attributes.
        guard = check_action_allowed(
            " ".join(p for p in (label, aria, title, testid, href) if p),
            safe=False,
            require_label=False,
        )
        if not guard.allowed:
            await self.capture_snapshot_b64()
            return {
                "ok": False,
                "blocked": True,
                "reason": guard.reason,
                "label": label,
                "current_page": prev_path,
            }

        # Render transient click ring in the page DOM so screencast shows exact prospect click feedback.
        with contextlib.suppress(Exception):
            await page.evaluate(
                """([px, py, color]) => {
                    const dot = document.createElement("div");
                    dot.style.cssText = `position:fixed;left:${px-14}px;top:${py-14}px;width:28px;height:28px;border-radius:9999px;border:3px solid ${color};background:${color}33;z-index:2147483647;pointer-events:none;box-shadow:0 0 18px ${color};`;
                    document.body.appendChild(dot);
                    setTimeout(() => dot.remove(), 750);
                }""",
                [cx, cy, accent_hex],
            )
            await page.mouse.move(cx, cy, steps=5)
            await page.mouse.click(cx, cy)
            await page.wait_for_timeout(220)

        new_path = urlparse(page.url).path or prev_path
        self.current_page = new_path
        await self.capture_snapshot_b64()
        return {
            "ok": True,
            "blocked": False,
            "label": label,
            "tag": tag,
            "testid": testid,
            "interactive": interactive,
            "current_page": new_path,
            "page_changed": new_path != prev_path,
        }

    async def open_site(
        self, url: str, *, demo_user: str = "", demo_pass: str = ""
    ) -> dict[str, Any]:
        """Switch live shared browser to a new site URL (external public site or Orbit CRM)."""
        self.base_url = url.rstrip("/")
        self.demo_user = demo_user
        self.demo_pass = demo_pass
        self.bot_blocked = False
        if self._walkthrough_task is not None and not self._walkthrough_task.done():
            self._walkthrough_task.cancel()

        if self._page is None:
            started = await self.start()
            if not started or self._page is None:
                return {"ok": False, "url": self.base_url, "blocked_by_bot": False}
            title = await self._page.title()
            return {
                "ok": not self.bot_blocked,
                "url": self._page.url,
                "blocked_by_bot": self.bot_blocked,
                "title": title,
            }

        ok = await self._pre_login()
        await self.capture_snapshot_b64()
        title = ""
        with contextlib.suppress(Exception):
            title = await self._page.title()
        return {
            "ok": ok and not self.bot_blocked,
            "url": self._page.url if self._page else self.base_url,
            "blocked_by_bot": self.bot_blocked,
            "title": title,
        }

    async def scroll_page(
        self,
        *,
        direction: ScrollDirection = "down",
        section: str = "",
        is_cancelled: Any | None = None,
    ) -> dict[str, Any]:
        """Scroll the shared page on request; stops as soon as the prospect speaks."""
        if self._walkthrough_task is not None and not self._walkthrough_task.done():
            # The idle glide after opening a page scrolls back to the top: don't fight it.
            self._walkthrough_task.cancel()
        if self._page is None:
            return {"ok": False, "success": False, "message": "Demo browser is unavailable right now."}
        self._scroll_halted = False

        def _stop() -> bool:
            return self._scroll_halted or bool(is_cancelled and is_cancelled())

        self._scrolling = True
        try:
            result = await scroll_viewport(
                self._page,
                direction=direction,
                section=section,
                stop=_stop,
                on_frame=self.capture_snapshot_b64,
            )
        finally:
            self._scrolling = False
        await self.capture_snapshot_b64()
        return result

    async def close_dialog(self, *, accent_hex: str = "#9147FF") -> dict[str, Any]:
        """Close the open form or pop-up without saving it, then refresh the shared screen."""
        if self._page is None:
            return {"ok": True, "success": True, "closed": [], "message": "Nothing is open."}
        closed = await close_open_dialogs(self._page, accent_hex=accent_hex)
        await self.capture_snapshot_b64()
        still_open = await open_dialog_name(self._page)
        if closed and not still_open:
            message = f"Closed {closed[0]}."
        elif still_open:
            message = f"I couldn't close {still_open}."
        else:
            message = "Nothing is open to close."
        return {
            "ok": True,
            "success": not still_open,
            "closed": closed,
            "message": message,
        }

    async def halt_scroll(self) -> None:
        """The prospect spoke: freeze any scroll in progress where the viewer is looking."""
        if self._page is None:
            return
        if self._walkthrough_task is not None and not self._walkthrough_task.done():
            self._walkthrough_task.cancel()
        if self._scrolling:
            self._scroll_halted = True
            await freeze_scroll(self._page)

    async def section_in_view(self) -> dict[str, str]:
        """Heading and visible text of the part of the page on screen now."""
        if self._page is None:
            return {"heading": "", "text": ""}
        return await section_in_view(self._page)

    async def capture_snapshot_b64(self) -> str | None:
        """Capture a fresh JPEG snapshot and notify frame subscribers (fallback to CDP)."""
        if self._page is None:
            return None
        try:
            jpeg_bytes = await self._page.screenshot(type="jpeg", quality=75)
            b64_data = base64.b64encode(jpeg_bytes).decode("ascii")
            self._latest_frame_b64 = b64_data
            if self._video_source is not None:
                self._push_to_livekit_source(b64_data)
            if self._frame_callbacks:
                await asyncio.gather(
                    *(cb(b64_data) for cb in self._frame_callbacks),
                    return_exceptions=True,
                )
            return b64_data
        except Exception:
            return self._latest_frame_b64

    async def close(self) -> None:
        if self._walkthrough_task is not None and not self._walkthrough_task.done():
            self._walkthrough_task.cancel()
        async with self._lock:
            await self._close_unlocked()

    async def _close_unlocked(self) -> None:
        """Close this call's context; the shared Chromium stays up for the next call."""
        if self._cdp is not None and self._screencast_active:
            with contextlib.suppress(Exception):
                await self._cdp.send("Page.stopScreencast")
        self._screencast_active = False
        self._cdp = None
        if self._context is not None:
            with contextlib.suppress(Exception):
                await self._context.close()
        self._context = None
        self._page = None
