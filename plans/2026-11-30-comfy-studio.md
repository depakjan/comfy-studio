# Plan: comfy-studio — ComfyUI MCP server that renders a /video-script end to end

## Goal
On the owner's PC, Claude Code drives ComfyUI (127.0.0.1:8188) through a local MCP server. The input is a `/video-script` folder (`prompts.json` v3). The server makes:
- the missing reference stills, and the keyframe stills (MiniMax-H3-Image)
- the guided shots (MiniMax-H3 Reference to Video + Add Guide)
- the Microsoft Neerja voiceover (edge-tts)
- the final 9:16 edit (ffmpeg), with music

The owner's only jobs are:
- a one-time setup: export 2 API workflows, and set up the MCP entry
- picking or approving stills when Claude shows them
- watching the final video

The first project is `video-scripts/dog-image-to-print` (Roxy v3).

## Acceptance criteria
1. **Package:**
   - `tools/comfy-studio/` is a Python 3.11+ package `comfy_studio` with `pyproject.toml`.
   - Dependencies: `mcp>=1.2`, `httpx`, `edge-tts`, `pillow`, `pytest`.
   - `ffmpeg` and `ffprobe` are taken from PATH.
   - `pip install -e tools/comfy-studio` works.
2. **Client:** `ComfyClient` implements these against the real ComfyUI HTTP API:
   - `system_stats()` → `GET /system_stats`
   - `object_info()` → `GET /object_info`, cached
   - `upload(path, overwrite=True)` → `POST /upload/image` multipart, field `image`. Returns the stored name. Used for audio files too.
   - `queue(graph)` → `POST /prompt` `{"prompt": graph, "client_id": ...}`. Returns `prompt_id`. On HTTP 400, raises an error that includes ComfyUI's `node_errors`.
   - `history(prompt_id)` → `GET /history/{id}`
   - `download(file_dict, dest)` → `GET /view?filename=&subfolder=&type=`
   - `interrupt()` → `POST /interrupt`
   - `queue_state()` → `GET /queue`
3. **Graph builders:** `graph.py` builds API-format graphs from the owner's exported base templates, with no hard-coded node IDs.
   - Nodes are found by `class_type`. Ambiguity raises a clear error.
   - New nodes get fresh string IDs (`"cs1"`, `"cs2"`, …).
   - `build_still(...)` and `build_shot(...)` produce the exact wiring in "Data shapes" below; unit tests assert the edges.
4. **Validation:** `validate(graph, object_info)` returns the problems:
   - unknown `class_type`, listed as "node not installed"
   - an input key not in the node's `required`/`optional` (autogrow keys `group.prefixN` pass if `group` exists)
   - a link to a missing node
   - for model-file inputs whose `object_info` gives a list of options, a value not in that list, listed as "model file missing"

   Every render calls it before `queue`.
5. **Project state:** `project.py` loads `video-scripts/<slug>/prompts.json`, resolves the files relative to that folder, and keeps `render/state.json`.
   - Each asset is one of:
     - a reference to generate (`references[].have == false`)
     - a keyframe
     - a shot
     - `voiceover`
     - `music`
     - `final`
   - Each asset has: `status` (`todo|queued|candidates|approved|done|failed`), `prompt_ids`, `candidates[]`, `chosen`, `seed`, `error`, `updated`.
   - `status` reports what is blocked on what:
     - a keyframe needs every reference in its `images` to exist
     - a shot needs every one of its `pictures` and its non-optional guide keyframes
6. **Stills:**
   - `render_still(slug, id, seeds=4)` queues one job per seed (seeds from `base_seed + i`; `base_seed` is stored).
   - When finished, the candidates are saved to `render/candidates/<id>_s<seed>.png`.
   - `approve(slug, id, seed)` copies the chosen file to the asset's target `file` (for example `refs/REF-workshop.png`) and sets `approved`.
   - A keyframe or shot never uses an unapproved still.
7. **Shots:**
   - `render_shot(slug, n, seed=None, mid_guides="auto")` queues one job.
   - `mid_guides`:
     - `"auto"`: only optional (M) guides whose file exists and is approved
     - `"on"`: requires them
     - `"off"`: skips them
   - The output video is saved to `render/shots/shot_<n>_s<seed>.mp4`.
   - `approve` works for shots too, and copies the file to `render/shots/shot_<n>.mp4`.
8. **Long jobs:** no MCP tool blocks longer than `timeout_s` (default 500 s).
   - `render_*` return right after queueing.
   - `wait(slug, id, timeout_s)` polls `/history` every 3 s, returns `done|running|failed` plus the queue position, and saves the outputs when done.
   - `wait` is safe to call repeatedly.
9. **Voiceover:** `make_voiceover(slug)` reads `prompts.json.voiceover` (engine `edge-tts`, voice `en-IN-NeerjaNeural`, rate, pitch, lines with `start`).
   - It writes `render/audio/VO1.wav` … (48 kHz mono) and `render/audio/voiceover.srt`.
   - `--fake-tts` (used in tests) makes a 1 kHz tone per line, 0.08 s per character.
   - Network errors explain that edge-tts needs internet on the PC.
10. **Music:** `make_music(slug)` behaves like this:
   - It uses `render/audio/music.(wav|mp3)` if the owner dropped one there.
   - Otherwise, if `templates/music3_base.api.json` exists, it renders the Music3 caption from `prompts.json.music.music3_caption` with duration = video + 2 s.
   - Otherwise it reports "no music: add render/audio/music.mp3 or export the Music3 template" and the final video is made without music.
11. **Assembly:** `assemble(slug)` uses ffmpeg to:
    - concatenate `render/shots/shot_<n>.mp4` in order (it uses `render/upscaled/shot_<n>.mp4` instead when present)
    - drop the first `join_drop_frames` (default 1) frames of every shot after the first, since the shared keyframe would show twice
    - keep the H3 shot audio
    - place each VO line at `start` (adelay)
    - add music at `music.volume_db` (default −18 dB), ducked under the VO with `sidechaincompress`
    - loudnorm the master to −14 LUFS
    - output `render/final_<slug>.mp4` (H.264 + AAC, yuv420p, 24 fps)

    Tested here with synthetic inputs:
    - 4 shots of 175/209/175/209 frames with a sine-tone audio track, and fake VO
    - output duration = (768 − 3) / 24 = 31.875 s ± 0.05
    - one video and one audio stream
    - VO audible at 0.6 s: the RMS in 0.6–1.4 s is higher than in 0.0–0.5 s
12. **Review sheets:** `review_sheet(path, n=8)` writes a PNG contact sheet for Claude to Read.
    - For a video: `n` frames spread evenly, each with a timestamp label.
    - For a list of still candidates: a grid, each labelled with its seed.
13. **MCP server:** `comfy_studio/server.py` is a FastMCP stdio server exposing these tools, each a thin wrapper over the functions above:
    - `comfy_status`
    - `comfy_check(slug)`: validates every graph the project needs, without queueing
    - `project_status(slug)`
    - `render_still`, `render_stills(slug, kind="refs"|"keyframes")`
    - `wait`, `approve`
    - `render_shot`
    - `make_voiceover`, `make_music`, `assemble`
    - `review_sheet`
    - `interrupt`

    Each tool returns short JSON or text. A CLI `python -m comfy_studio <tool> [args]` exposes the same functions.
14. **Tests:** `pytest` passes offline. A fake ComfyUI (`tests/fake_comfy.py`, http.server in a thread) serves:
    - `/object_info` from `tests/fixtures/object_info.json`, written by hand from ComfyUI's source for the classes used
    - `/upload/image`, `/prompt`, `/history`, `/view`, `/queue`, `/interrupt`

    It returns a PNG or MP4 made with Pillow or ffmpeg. The tests cover:
    - a full Roxy flow: still → approve → keyframe → shot → wait → voiceover (fake) → assemble
    - the graph wiring
    - validation errors
    - an unapproved still blocking dependents
15. **Docs and wiring:**
    - `tools/comfy-studio/README.md` covers one-time PC setup (below), the tool list, and a "proposed vs implemented" section.
    - Root `.mcp.json` registers the server.
    - `tools/README.md` gets a row.
    - The tool has `CLAUDE.md`, `.claude/settings.json` (`{"model":"opusplan"}`), `session.log` and `plans/` (this plan moved there).
    - `.claude/skills/video-script/references/comfy-h3-workflows.md` gets an "Automated route" section.

## Files
| File | Create/Modify | Purpose |
|---|---|---|
| tools/comfy-studio/pyproject.toml | C | package, deps, `comfy-studio` script entry |
| tools/comfy-studio/comfy_studio/{__init__,__main__,client,graph,validate,project,stills,shots,audio,assemble,review,server,config}.py | C | as in the acceptance criteria |
| tools/comfy-studio/templates/README.md | C | which API exports the owner saves here and how |
| tools/comfy-studio/tests/{fake_comfy.py,test_graph.py,test_validate.py,test_flow.py,test_assemble.py}, tests/fixtures/{object_info.json,h3_image_base.api.json,h3_r2v_base.api.json} | C | offline tests |
| tools/comfy-studio/{README.md,CLAUDE.md,session.log,.gitignore,.claude/settings.json,plans/} | C | tool scaffolding (/new-tool) |
| .mcp.json (print-drip root) | C | `{"mcpServers":{"comfy-studio":{"command":"python","args":["-m","comfy_studio.server"],"env":{"COMFY_URL":"http://127.0.0.1:8188","PRINTDRIP_ROOT":"."}}}}` |
| tools/README.md | M | new row |
| .claude/skills/video-script/references/comfy-h3-workflows.md, SKILL.md | M | automated route (Opus writes this prose, not the builder) |

## Steps
1. Scaffold the tool (`/new-tool` steps; the repo is created by the owner — see Risks). Verify: `ls tools/comfy-studio/.claude/settings.json`.
2. `config.py`:
   - `COMFY_URL` (env, default `http://127.0.0.1:8188`)
   - `PRINTDRIP_ROOT` (env, default: walk up from the cwd to the folder holding `video-scripts/`)
   - `TEMPLATES` = `tools/comfy-studio/templates`
   - `timeout_s` = 500
   - `still_seeds` = 4
   - `join_drop_frames` = 1

   Verify: a unit test.
3. `client.py` (httpx, sync, 30 s request timeout, 3 retries on connection errors). Verify: tests against `fake_comfy`.
4. `tests/fixtures/object_info.json`: entries for `CheckpointLoaderSimple`, `UNETLoader`, `CLIPLoader`, `VAELoader`, `LoadImage`, `LoadAudio`, `KSampler`, `ConditioningZeroOut`, `VAEDecode`, `SaveImage`, `CreateVideo`, `SaveVideo`, `MiniMaxH3ReferenceToVideo`, `MiniMaxH3AddGuide`, `MiniMaxH3ImageConditioning`, `MiniMaxMusic3TextEncode`, `EmptyMiniMaxMusic3LatentAudio`.
   - The inputs are copied from `comfy_extras/nodes_minimax_h3.py` (a clone may be at `/home/user/comfyanonymous/comfyui`; otherwise `git clone --depth 1 https://github.com/comfyanonymous/ComfyUI`).
   - Autogrow inputs are listed as the group name (`ref_images`, `ref_audios`, `images`, …) in `optional`.

   Verify: a JSON load test.
5. `tests/fixtures/*_base.api.json`: the API-format equivalents of the owner's graphs.
   - The r2v one mirrors `video-scripts/dog-image-to-print/resources/minimaxh3_r2v with upscale.json` with the upscale group removed:
     - loaders → `MiniMaxH3ReferenceToVideo` (136) → `KSampler` (161; negative from `ConditioningZeroOut` 159) → VAE decode → `CreateVideo` → `SaveVideo`
     - the width, height and length inputs linked from a math/primitive node
   - The image one: loaders → `MiniMaxH3ImageConditioning` → `KSampler` (negative from `ConditioningZeroOut`) → `VAEDecode` → `SaveImage`.

   Verify: `validate()` returns [] on both.
6. `graph.py` and `validate.py` per "Data shapes". Verify: `test_graph.py` asserts every edge listed there; `test_validate.py` covers the 4 error kinds.
7. `project.py`, `stills.py`, `shots.py` (state machine, dependency checks, candidate naming, approve). Verify: `test_flow.py`.
8. `audio.py`:
   - edge-tts via its Python API: `Communicate(text, voice, rate=, pitch=).save(mp3)`, then ffmpeg to 48 kHz mono WAV.
   - Plus the SRT.
   - Plus `--fake-tts`.

   Verify: `test_flow.py` (fake).
9. `assemble.py` per AC11. Build one ffmpeg `filter_complex` and log the command to `render/assemble.log`. Verify: `test_assemble.py` checks the numbers in AC11.
10. `review.py` (Pillow; ffmpeg `-ss` for frames). Verify: a test checks the PNG exists and is n tiles wide/high.
11. `server.py` (FastMCP) + `__main__.py` CLI. Verify:
    - `python -m comfy_studio project_status dog-image-to-print` prints the asset table (refs `todo`, keyframes blocked on refs)
    - `python -c "import comfy_studio.server"` succeeds
12. README, `.mcp.json`, `tools/README.md` row, tool `session.log`. Verify: `pytest -q` passes; `python -m json.tool .mcp.json`.

## Data shapes / signatures / PARAMS
**Base templates (the owner exports them once; ComfyUI menu Workflow → Export (API)):**
- `templates/h3_image_base.api.json`: a working H3-Image text-to-image graph.
- `templates/h3_r2v_base.api.json`: the owner's r2v workflow, with the upscale group bypassed (bypassed nodes are left out of API exports).
- `templates/music3_base.api.json`: optional.

**`build_still(base, *, prompt, width, height, image_names: list[str], seed, prefix) -> dict`:**
- Deep-copies `base`. Finds exactly one node each of `MiniMaxH3ImageConditioning` (C), `KSampler` (S) and `SaveImage` (O).
- Sets `C.prompt`, `C.width`, `C.height`. Removes every `C.images.*` input.
- For each `i, name` in `image_names` (1-based), it adds `cs{k}: LoadImage{image: name}` and `C["images.image_%d" % i] = ["cs{k}", 0]`.
- Sets `S.seed = seed`. Sets `O.filename_prefix = prefix`.
- `S.positive` and the `ConditioningZeroOut` input stay on `[C, 0]`; `S.latent_image` stays on `[C, 1]`.

**`build_shot(base, *, prompt, frames, width=768, height=1344, ref_image_size="max", ref_images: list[str], ref_audios: list[str], guides: list[tuple[str, int]], seed, prefix) -> dict`:**
- R = the one `MiniMaxH3ReferenceToVideo`.
- S = the KSampler whose `latent_image` links to `[R, 1]`. If there are several, raise.
- Z = the `ConditioningZeroOut` that feeds `S.negative`.
- O = the `SaveVideo` downstream of S.
- Set `R.prompt`, `R.width = width`, `R.height = height`, `R.length = frames` and `R.ref_image_size` as literals (this replaces any links).
- Remove all `R.ref_images.*`, `R.ref_videos.*`, `R.ref_video_audios.*` and `R.ref_audios.*` inputs.
- For each `i, name` (0-based) in `ref_images`: add a `LoadImage` node and set `R["ref_images.ref_image_%d" % i]`.
- For each `j, name` in `ref_audios`: add a `LoadAudio{audio: name}` node and set `R["ref_audios.ref_audio_%d" % j]`.
- Video VAE `V` = whatever `R.vae` links to.
- Guide chain: `prev = [R, 0]`. For each `(name, idx)`, add a `LoadImage` node L and `G = MiniMaxH3AddGuide{positive: prev, latent: [R, 1], vae: V, image: [L, 0], frame_idx: idx}`, then set `prev = [G, 0]`.
- Set `S.positive = prev` and `Z.conditioning = prev`. `S.latent_image` stays `[R, 1]`.
- Set `S.seed = seed` and `O.filename_prefix = prefix`.

**Validation:** use `object_info[cls]["input"]["required"|"optional"]`. For a combo input (a list of options as the first element) whose input name ends in `_name` (`unet_name`, `ckpt_name`, `vae_name`, `clip_name`, `lora_name`), a value not in the list is "model file missing".

**`state.json`:**
```json
{"slug": "...", "base_seed": 1000, "assets": {"REF-workshop": {"kind": "ref", "status": "candidates", "candidates": [{"seed": 1000, "file": "render/candidates/REF-workshop_s1000.png"}], "chosen": null, "prompt_ids": ["..."], "error": null, "updated": "ISO time"}}}
```

**Asset inputs:**
- Reference still: `prompt`, `size` "WxH", `images` (ref IDs, in `image_N` order).
- Keyframe: `prompt`, `images`; size 1536x2720.
- Shot: `prompt`; `frames`; `pictures[].file`, in `comfy_slot` order; `audio_refs[].file`; `guides[]` (`file`, `frame_idx`, `optional`).
- Upload names are `<slug>__<basename>`, so different projects never collide in ComfyUI's input folder.

**Defaults:**
- shot 768x1344, `ref_image_size` "max"
- seeds: stills `base_seed + i`; shots `base_seed + 100*n`
- VO 48 kHz mono
- music −18 dB, sidechain `threshold=0.05:ratio=8:attack=20:release=400`
- loudnorm `I=-14:TP=-1.5:LRA=11`

## Decisions (and why)
- **Our own small MCP server** rather than a community ComfyUI MCP: it knows `prompts.json`, approvals, keyframe chaining, TTS and assembly. Generic servers only queue a workflow.
- **Patch the owner's exported API base templates** instead of writing loader nodes ourselves: the exact model file names, LoRA and sampler settings stay the owner's, and new nodes are added in code.
- **Queue-and-wait tools:** H3 shots can take more than 10 minutes, while MCP tool calls time out.
- **Narration via edge-tts in the edit, not H3:** this was the owner's choice of the Neerja voice. It gives the same voice in every line and can be fixed without re-rendering. The diegetic "Roxy!" stays in H3 (lip-sync).
- **No `requests`/`websocket` dependency:** `/history` polling is enough.

## Verify (end to end)
- **Cloud (here):**
  - `cd tools/comfy-studio && pip install -e . && pytest -q`: all pass.
  - `python -m comfy_studio project_status dog-image-to-print` shows 4 refs `todo`, 8 keyframes blocked, 4 shots blocked, voiceover `todo`.
- **Pending PC check:**
  1. Export the 2 base templates.
  2. Run `comfy_check dog-image-to-print`: no problems.
  3. Render REF-workshop.
  4. Run Roxy end to end.
  5. Make the real Neerja VO.

## Risks / open questions
- The repo `depakjan/comfy-studio` doesn't exist yet. The owner creates an empty private repo; until then the code is pushed only if the repo exists. The plan is kept in `print-drip/plans/` for review.
- `/object_info` key names for autogrow inputs come from the source (`ref_images.ref_image_0`, `images.image_1`, as in the owner's UI workflow). `comfy_check` on the PC is the real test.
- edge-tts is unofficial. If Microsoft breaks it, switch to Azure Speech (needs a key; same voice name). Commercial use of Edge voices is a licensing grey area (**hypothesis**); Azure is the licensed fallback.
- H3-Image base template: the owner must have the H3-Image model and a working graph. If not, the official ComfyUI template is the start.
- **Stop rule:** if a test can't pass after round 3, stop and report.
