"""Settings. Environment is read at call time so tests can override it."""
from __future__ import annotations

import os
from pathlib import Path

TIMEOUT_S = 500          # max any MCP tool blocks
STILL_SEEDS = 4
JOIN_DROP_FRAMES = 1     # frames dropped at the start of every shot after the first
POLL_S = 3.0             # /history poll interval (COMFY_POLL_S overrides, for tests)
REQUEST_TIMEOUT_S = 30.0
RETRIES = 3


def comfy_url() -> str:
    return os.environ.get("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")


def poll_s() -> float:
    return float(os.environ.get("COMFY_POLL_S", POLL_S))


def templates_dir() -> Path:
    env = os.environ.get("COMFY_TEMPLATES")
    return Path(env) if env else Path(__file__).resolve().parent.parent / "templates"


def printdrip_root() -> Path:
    """PRINTDRIP_ROOT (relative values resolve against the cwd); else walk up from the cwd
    to the folder that holds video-scripts/."""
    env = os.environ.get("PRINTDRIP_ROOT")
    cwd = Path.cwd().resolve()
    if env:
        p = (cwd / env).resolve()
        if (p / "video-scripts").is_dir():
            return p
    for d in [cwd, *cwd.parents]:
        if (d / "video-scripts").is_dir():
            return d
    if env:
        return (cwd / env).resolve()
    raise FileNotFoundError("Cannot find the print-drip root (a folder holding video-scripts/). Set PRINTDRIP_ROOT.")
