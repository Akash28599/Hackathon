"""Development server with auto-restart that works on Windows.

Do not use ``uvicorn --reload`` here on Windows. It hands the same listening socket to every new
worker, and the Proactor event loop (needed to launch Chromium) cannot attach a socket twice:
after the first code change it fails with ``OSError: [WinError 87]`` and stops accepting calls.
This runner restarts the whole server process instead, so each run opens a fresh socket.

    python backend/api/run_dev.py [port]
"""

from __future__ import annotations

import sys
from pathlib import Path

import uvicorn
from watchfiles import PythonFilter, run_process

API_DIR = Path(__file__).resolve().parent
BACKEND_DIR = API_DIR.parent


def serve(port: int) -> None:
    uvicorn.run("app.main:app", app_dir=str(API_DIR), port=port, loop="app.loop:proactor_loop")


if __name__ == "__main__":
    run_process(
        BACKEND_DIR,
        target=serve,
        args=(int(sys.argv[1]) if len(sys.argv) > 1 else 8000,),
        watch_filter=PythonFilter(),
    )
