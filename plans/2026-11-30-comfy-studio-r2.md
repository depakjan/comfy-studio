# Plan r2: comfy-studio — one fix (sync tools inside the MCP event loop)

Everything else in `plans/2026-11-30-comfy-studio.md` passed review. Do not touch anything not listed here. Do not restyle.

## Failing criteria
- **AC9 / AC13 (make_voiceover through MCP), with mcp 1.x.** `pyproject.toml` allows `mcp>=1.2` and `server.py` has an explicit 1.x path (`mcp.server.fastmcp`).
  - Evidence: in mcp 1.30.0 `mcp/server/fastmcp/utilities/func_metadata.py`, a sync tool runs as `return fn(**arguments_parsed_dict)` directly inside the server's running asyncio loop. (2.x uses `anyio.to_thread.run_sync`, so the tests here never hit this.)
  - Result 1: `audio._tts_mp3` calls `asyncio.run(...)` inside a running loop. That raises `RuntimeError: asyncio.run() cannot be called from a running event loop`, so the real Neerja voiceover always fails through MCP on 1.x.
  - Result 2: `wait` (up to 500 s of `time.sleep`), uploads and ffmpeg calls block the event loop, so the whole stdio server stops responding while they run.
- Root cause: the sync tool functions are registered as they are, and the code relies on the SDK version to move them off the loop.

## Corrective steps
1. In `comfy_studio/server.py` `build_server()`, register an async wrapper for each tool instead of `fn`:
   ```python
   import functools, anyio.to_thread
   def _async(fn):
       @functools.wraps(fn)
       async def run(**kw):
           return await anyio.to_thread.run_sync(functools.partial(fn, **kw))
       return run
   ...
   for fn in TOOLS:
       srv.tool()(_async(fn))
   ```
   - Keep `TOOLS` (the CLI uses the plain functions) unchanged.
   - Make sure the tool name, docstring and parameter schema still come from the original function. `functools.wraps` sets `__wrapped__`, and `inspect.signature` follows it. If the SDK does not follow it, also set `run.__signature__ = inspect.signature(fn)`.
2. In `comfy_studio/audio.py` `_tts_mp3`, make it safe in any context. If a loop is already running in this thread (`asyncio.get_running_loop()` succeeds), run `asyncio.run(...)` in a `concurrent.futures.ThreadPoolExecutor(1)` and `.result()` it. Otherwise keep the current `asyncio.run`. Keep the existing `ProjectError` internet message for exceptions.
3. Add `tests/test_server.py`:
   - (a) `build_server()` lists exactly the 13 tool names. Each tool's input schema has the original parameter names, for example `render_shot` has `slug, n, seed, mid_guides`. Use the SDK's `list_tools()` (it is async; run it with `anyio.run`).
   - (b) Monkeypatch a fake module in place of `edge_tts`. Its `Communicate(text, voice, rate=, pitch=)` has an async `save(path)` that writes a short mp3 made with ffmpeg (`-f lavfi -i sine=duration=0.5`). Call `audio._tts_mp3(...)` from inside a running loop: `async def t(): audio._tts_mp3(...)` then `asyncio.run(t())`. Assert the mp3 exists and no RuntimeError is raised.

## Verify
- `cd /home/user/comfy-studio && pytest -q`: all pass (30 old + new).
- `python -c "import comfy_studio.server as s; s.build_server()"` succeeds.
- `PRINTDRIP_ROOT=/home/user/print-drip python -m comfy_studio project_status dog-image-to-print`: output unchanged (4 refs todo, M3 todo, 7 keyframes blocked, 4 shots blocked).
- Append one line to `session.log`.

## Accepted as is (no change)
- "7 keyframes blocked + M3 todo" is correct. M3 needs only REF-u1-photo and REF-roxy-print, which are owner files. The plan's "8" was wrong (PLAN-WRONG, minor; the owner should note it).
