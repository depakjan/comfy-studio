# CLAUDE.md — comfy-studio (Print.Drip tool)

Local MCP server + CLI that renders a `/video-script` project (`video-scripts/<slug>/prompts.json` in the print-drip repo) through ComfyUI on the owner's PC: MiniMax-H3-Image stills and keyframes with owner approval, MiniMax-H3 guided shots, a Microsoft Edge TTS voiceover (en-IN-NeerjaNeural), music and an ffmpeg final edit.

## Rules
- Checked out at `D:\Projects\Print.Drip\tools\comfy-studio` (print-drip ignores `tools/*/`). The MCP entry lives in print-drip's root `.mcp.json`.
- Plans go in `plans/`; log every major step in `session.log` in the same commit (`/log`).
- Plan with Opus, build with Sonnet (`plan-builder`), review with Opus (`opus-reviewer`) via `/build-loop`.
- Cloud sessions can't reach ComfyUI or edge-tts: test with `tests/fake_comfy.py` and `--fake-tts`, and mark real runs **"pending PC check"**. Never claim a real render.
- Keep **proposed** and **implemented** separate in the README and logs. Never invent credentials.
- Never hard-code ComfyUI node IDs: find nodes by `class_type` in the owner's exported API templates (`templates/`).
- Keep replies short.
