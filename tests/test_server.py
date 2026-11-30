import asyncio
import subprocess
import sys
import types

import anyio

from comfy_studio import audio
from comfy_studio.server import TOOLS, build_server


def test_tools_listed():
    tools = anyio.run(build_server().list_tools)
    by = {t.name: t for t in tools}
    assert set(by) == {f.__name__ for f in TOOLS} and len(by) == 13
    t = by["render_shot"]
    schema = getattr(t, "inputSchema", None) or t.input_schema  # 1.x / 2.x naming
    assert list(schema["properties"]) == ["slug", "n", "seed", "mid_guides"]


def test_tts_inside_running_loop(tmp_path, monkeypatch):
    class Communicate:
        def __init__(self, text, voice, rate=None, pitch=None):
            pass

        async def save(self, path):
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.5", path], check=True)

    mod = types.ModuleType("edge_tts")
    mod.Communicate = Communicate
    monkeypatch.setitem(sys.modules, "edge_tts", mod)
    dest = tmp_path / "a.mp3"

    async def t():
        audio._tts_mp3("hi", "v", "+0%", "+0Hz", dest)
    asyncio.run(t())
    assert dest.exists() and dest.stat().st_size > 0
