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
from .dynamic_planner import execute_dynamic_goal
from .highlight import smooth_human_walkthrough_scroll
from .skills import SkillResult, execute_feature_skill

logger = logging.getLogger(__name__)

FrameCallback = Callable[[str], Awaitable[None]]  # receives base64-encoded JPEG frame


class BrowserController:
    """Controls a 1280x720 Chromium page, pre-logs into DEMO_APP_URL, and streams screencasts."""

    WIDTH = 1280
    HEIGHT = 720

    def __init__(self, config: AgentConfig | None = None) -> None:
        self.config = config or get_agent_config()
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._cdp: CDPSession | None = None
        self._frame_callbacks: list[FrameCallback] = []
        self._video_source: Any | None = None
        self._latest_frame_b64: str | None = None
        self._screencast_active = False
        self._lock = asyncio.Lock()
        self._walkthrough_task: asyncio.Task[Any] | None = None
        self.current_page = "/dashboard"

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
        """Launch Chromium 1280x720, pre-login to DEMO_APP_URL, and start CDP screencast."""
        async with self._lock:
            if self._page is not None:
                return True
            try:
                self._playwright = await async_playwright().start()
                self._browser = await self._playwright.chromium.launch(headless=headless)
                self._context = await self._browser.new_context(
                    viewport={"width": self.WIDTH, "height": self.HEIGHT}
                )
                self._page = await self._context.new_page()
                await self._pre_login()
                await self._start_screencast()
                await self.capture_snapshot_b64()
                return True
            except Exception as exc:
                logger.warning("BrowserController failed to start (%s)", type(exc).__name__)
                await self.close()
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
        base = self.config.demo_app_url.rstrip("/")
        if not base:
            return False
        try:
            await self._page.goto(f"{base}/login", wait_until="domcontentloaded", timeout=8000)
            email_loc = self._page.get_by_test_id("login-email")
            if await email_loc.is_visible(timeout=2000):
                await email_loc.fill(self.config.demo_user)
                pass_loc = self._page.get_by_test_id("login-password")
                # Secret stays exclusively inside Playwright fill; never logged or sent to LLM.
                await pass_loc.fill(self.config.demo_pass.get_secret_value())
                await self._page.get_by_test_id("login-submit").click(timeout=5000)
                await self._page.wait_for_url("**/dashboard**", timeout=5000)
            await self._dismiss_banners()
            await self._page.wait_for_timeout(120)
            self.current_page = urlparse(self._page.url).path or "/dashboard"
            logger.info("Pre-warmed browser session at %s", self.current_page)
            return "/login" not in self.current_page
        except Exception as exc:
            logger.warning(
                "Demo app pre-login did not complete (%s); continuing cleanly", type(exc).__name__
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
        on_step: Any | None = None,
        on_step_speak: Any | None = None,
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
            base_url=self.config.demo_app_url,
            accent_hex=accent_hex,
            on_step=on_step,
            on_frame=self.capture_snapshot_b64,
            on_auth_retry=self._pre_login,
            on_step_speak=on_step_speak,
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
            base_url=self.config.demo_app_url,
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
            if self._cdp is not None and self._screencast_active:
                with contextlib.suppress(Exception):
                    await self._cdp.send("Page.stopScreencast")
            self._screencast_active = False
            self._cdp = None
            if self._browser is not None:
                with contextlib.suppress(Exception):
                    await self._browser.close()
            self._browser = None
            self._context = None
            self._page = None
            if self._playwright is not None:
                with contextlib.suppress(Exception):
                    await self._playwright.stop()
            self._playwright = None
