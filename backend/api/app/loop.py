"""Event loop factory for running the API under uvicorn on Windows.

With ``--reload`` (or ``--workers``), uvicorn runs the app on ``asyncio.SelectorEventLoop`` on
Windows. That loop cannot start subprocesses, so Playwright cannot launch Chromium: calls then run
with no product screen and every "show feature" step fails. Pass this factory with ``--loop`` to
keep a ``ProactorEventLoop``.

``--reload`` plus a Proactor loop breaks after the first reload (``WinError 87``), so for
development use ``python backend/api/run_dev.py``, which restarts the whole process instead.
"""

from __future__ import annotations

import asyncio
import sys


def proactor_loop() -> asyncio.AbstractEventLoop:
    if sys.platform == "win32":
        return asyncio.ProactorEventLoop()
    return asyncio.new_event_loop()


def loop_can_start_browser() -> bool:
    """False when the running loop cannot launch subprocesses (Selector loop on Windows)."""
    if sys.platform != "win32":
        return True
    return isinstance(asyncio.get_running_loop(), asyncio.ProactorEventLoop)
