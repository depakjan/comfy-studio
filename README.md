# comfy-studio

Local MCP server + CLI. Claude Code on the PC renders a `/video-script` project (`video-scripts/<slug>/prompts.json` v3, in the print-drip repo) through ComfyUI:

- missing reference stills and keyframe stills (MiniMax-H3-Image), 4 candidates each, **you approve one**
- guided shots (MiniMax-H3 Reference to Video + Add Guide, start/end/mid keyframes)
- Microsoft Neerja voiceover (`en-IN-NeerjaNeural`, free via edge-tts)
- music (your file, or the Music3 template) and the final 9:16 ffmpeg edit (VO placed by time, music ducked under it, -14 LUFS)

## One-time PC setup
1. `git clone` this repo to `Print.Drip\tools\comfy-studio` (print-drip ignores `tools/*/`).
2. Python 3.11+ and ffmpeg/ffprobe on PATH. From the Print.Drip folder: `python -m pip install -e tools/comfy-studio[dev]` (use the same `python` that `.mcp.json` launches; check with `python -c "import comfy_studio"`).
3. Start ComfyUI (default `http://127.0.0.1:8188`) with the MiniMax-H3 models installed.
4. In ComfyUI export the API workflows described in [templates/README.md](templates/README.md) (`h3_image_base`, `h3_r2v_base`, optional `music3_base`) into `templates/`.
5. The MCP entry is already in print-drip's root `.mcp.json` (`python -m comfy_studio.server`, env `COMFY_URL`, `PRINTDRIP_ROOT`). Restart Claude Code in the print-drip folder and approve the `comfy-studio` server.
6. Ask Claude: "comfy_check dog-image-to-print". It should report no problems.

Your only jobs after that: pick/approve stills when Claude shows a contact sheet, and watch the final video.

## Tools (MCP and `python -m comfy_studio <tool> [args]`)
| Tool | What it does |
|---|---|
| `comfy_status` | ComfyUI version, GPU/VRAM, queue |
| `comfy_check(slug)` | validate every graph the project needs; queues nothing |
| `project_status(slug)` | asset table; says what each blocked asset waits for |
| `render_still(slug, id, seeds=4)` / `render_stills(slug, kind=refs\|keyframes)` | queue candidates (seed = base_seed + i); returns at once |
| `wait(slug, id, timeout_s=500)` | poll every 3 s; `done\|running\|failed` + queue position; saves outputs; safe to repeat |
| `approve(slug, id, seed)` | copy the chosen candidate to the asset's file (stills and shots) |
| `render_shot(slug, n, seed=None, mid_guides=auto\|on\|off)` | queue one guided shot |
| `make_voiceover(slug)` (`--fake-tts` for tests) | `render/audio/VO*.wav` + `voiceover.srt` |
| `make_music(slug)` | your `music.(wav\|mp3)`, else the Music3 template, else "no music" |
| `assemble(slug)` | `render/final_<slug>.mp4` |
| `review_sheet(path, n=8)` / `(slug, id)` | PNG contact sheet for Claude to Read |
| `interrupt` | stop the running ComfyUI job |

Typical run: `comfy_check` -> `render_stills refs` -> `wait` each -> show `review_sheet` -> you approve -> `render_stills keyframes` -> ... -> `render_shot 1..4` -> `make_voiceover` -> `make_music` -> `assemble`.

Files land in `video-scripts/<slug>/render/` (`state.json`, `candidates/`, `shots/`, `audio/`, `final_<slug>.mp4`). Approved stills are copied to the paths in `prompts.json` (e.g. `refs/REF-workshop.png`). Uploads to ComfyUI are named `<slug>__<file>`.

## Implemented vs proposed
**Implemented and tested offline** (`pytest -q`, fake ComfyUI + `--fake-tts` + synthetic ffmpeg inputs): the client, graph patching and the edges listed in the plan, validation, project state and approvals, still/shot/music queueing, `wait`, fake voiceover and SRT, assembly (31.875 s for the 4-shot Roxy lengths, VO audible at 0.6 s), review sheets, the MCP tool list (13 tools) and the CLI.

**Proposed, not yet verified on the PC (pending PC check):**
- Exporting the base templates, and `comfy_check` against the real `/object_info`. Autogrow input names (`ref_images.ref_image_0`, `images.image_1`) come from ComfyUI's source and your UI workflow.
- Any real render: stills, keyframes, shots, Music3.
- The real Neerja voice (needs internet; edge-tts is unofficial and Edge-voice commercial use is a licensing grey area, a **hypothesis**; Azure Speech is the licensed fallback with the same voice name).
- Assembly on real H3 shots (audio levels, join frames) and the final look.
- Upscaling is not automated; put an upscaled clip at `render/upscaled/shot_<n>.mp4` and `assemble` prefers it.
