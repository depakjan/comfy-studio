# templates/ — the two (three) API exports you save here once

comfy-studio patches **your** exported graphs, so model file names, LoRAs and sampler settings stay yours. Nodes are found by `class_type`, never by id, so re-exporting after edits is safe.

In ComfyUI: **Workflow > Export (API)** (not the normal Save). Save as:

| File | What it must contain |
|---|---|
| `h3_image_base.api.json` | A working MiniMax-H3-Image text-to-image/edit graph: loaders -> exactly one `MiniMaxH3ImageConditioning` -> `KSampler` (negative from a `ConditioningZeroOut`) -> `VAEDecode` -> exactly one `SaveImage`. Start from the official ComfyUI H3-Image template if you have no graph yet. |
| `h3_r2v_base.api.json` | Your MiniMax-H3 Reference to Video workflow (`minimaxh3_r2v with upscale.json`) with the **upscale group bypassed** (bypassed nodes are left out of API exports): exactly one `MiniMaxH3ReferenceToVideo`, one `KSampler` fed by its latent, a `ConditioningZeroOut` on the negative, one `SaveVideo`. |
| `music3_base.api.json` | Optional. A Music3 graph: `MiniMaxMusic3TextEncode` + `EmptyMiniMaxMusic3LatentAudio` -> sampler -> `VAEDecodeAudio` -> one `SaveAudio*`. Without it, drop your own track at `video-scripts/<slug>/render/audio/music.mp3`. |

`*.api.json` here is git-ignored (your exports can contain local file names). Reference copies that the tests use live in `tests/fixtures/`.

After saving, run `comfy_check <slug>`: it validates every graph the project needs against your ComfyUI's `/object_info` (missing nodes, wrong input names, model files you don't have) without queueing anything.
