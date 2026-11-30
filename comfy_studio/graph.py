"""Patch the owner's exported API-format templates. Nodes are found by class_type, never by id."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from . import config


class GraphError(RuntimeError):
    pass


def load_template(name: str) -> dict:
    p = config.templates_dir() / name
    if not p.exists():
        raise GraphError(f"Template {name} is missing in {p.parent}. Export it from ComfyUI "
                         f"(Workflow > Export (API)) and save it there; see templates/README.md.")
    return json.loads(p.read_text(encoding="utf-8"))


def find_nodes(g: dict, class_type: str) -> list[str]:
    return [k for k, n in g.items() if n.get("class_type") == class_type]


def find_one(g: dict, class_type: str) -> str:
    ids = find_nodes(g, class_type)
    if len(ids) != 1:
        raise GraphError(f"Expected exactly one {class_type} node in the template, found {len(ids)} {ids}. "
                         f"Bypass or delete the extras before exporting.")
    return ids[0]


def is_link(v) -> bool:
    return isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], int)


class _Ids:
    def __init__(self, g: dict):
        self.g = g
        self.k = 0

    def add(self, class_type: str, **inputs) -> str:
        while True:
            self.k += 1
            nid = f"cs{self.k}"
            if nid not in self.g:
                break
        self.g[nid] = {"class_type": class_type, "inputs": inputs}
        return nid


def _drop_group(inputs: dict, group: str) -> None:
    for k in [k for k in inputs if k == group or k.startswith(group + ".")]:
        del inputs[k]


def _prune_loaders(g: dict) -> None:
    """Drop template LoadImage/LoadAudio nodes that nothing uses any more."""
    used = {v[0] for n in g.values() for v in n.get("inputs", {}).values() if is_link(v)}
    for k in [k for k, n in g.items() if n.get("class_type") in ("LoadImage", "LoadAudio") and k not in used]:
        del g[k]


def build_still(base: dict, *, prompt: str, width: int, height: int, image_names: list[str],
                seed: int, prefix: str) -> dict:
    g = copy.deepcopy(base)
    c = find_one(g, "MiniMaxH3ImageConditioning")
    s = find_one(g, "KSampler")
    o = find_one(g, "SaveImage")
    ci = g[c]["inputs"]
    ci["prompt"], ci["width"], ci["height"] = prompt, int(width), int(height)
    _drop_group(ci, "images")
    _prune_loaders(g)
    ids = _Ids(g)
    for i, name in enumerate(image_names, start=1):
        lid = ids.add("LoadImage", image=name)
        ci[f"images.image_{i}"] = [lid, 0]
    g[s]["inputs"]["seed"] = int(seed)
    g[o]["inputs"]["filename_prefix"] = prefix
    return g


def _downstream(g: dict, start: str) -> set[str]:
    out, todo = set(), [start]
    while todo:
        cur = todo.pop()
        for nid, n in g.items():
            if nid in out:
                continue
            if any(is_link(v) and v[0] == cur for v in n.get("inputs", {}).values()):
                out.add(nid)
                todo.append(nid)
    return out


def build_shot(base: dict, *, prompt: str, frames: int, width: int | None = None,
               height: int | None = None, ref_image_size: str | None = None, ref_images: list[str], ref_audios: list[str],
               guides: list[tuple[str, int]], seed: int, prefix: str, upscale: dict | None = None) -> dict:
    g = copy.deepcopy(base)
    r = find_one(g, "MiniMaxH3ReferenceToVideo")
    ri = g[r]["inputs"]
    samplers = [k for k in find_nodes(g, "KSampler") if ri_link(g[k]["inputs"].get("latent_image"), r, 1)]
    if len(samplers) != 1:
        raise GraphError(f"Expected one KSampler fed by MiniMaxH3ReferenceToVideo latent, found {len(samplers)}.")
    s = samplers[0]
    neg = g[s]["inputs"].get("negative")
    if not is_link(neg) or g[neg[0]].get("class_type") != "ConditioningZeroOut":
        raise GraphError("KSampler.negative must come from a ConditioningZeroOut node.")
    z = neg[0]
    outs = [k for k in _downstream(g, s) if g[k].get("class_type") == "SaveVideo"]
    if len(outs) != 1:
        raise GraphError(f"Expected one SaveVideo downstream of the KSampler, found {len(outs)}.")
    o = outs[0]
    # width/height/ref_image_size: keep the template's values (ResolutionSelector links, 'match')
    # unless the project overrides them. 768x1344 + 'max' ran out of VRAM on 12 GB with 5+ refs.
    ri["prompt"], ri["length"] = prompt, int(frames)
    if width is not None and height is not None:
        ri["width"], ri["height"] = int(width), int(height)
    if ref_image_size is not None:
        ri["ref_image_size"] = ref_image_size
    for grp in ("ref_images", "ref_videos", "ref_video_audios", "ref_audios"):
        _drop_group(ri, grp)
    _prune_loaders(g)
    ids = _Ids(g)
    for i, name in enumerate(ref_images):
        ri[f"ref_images.ref_image_{i}"] = [ids.add("LoadImage", image=name), 0]
    for j, name in enumerate(ref_audios):
        ri[f"ref_audios.ref_audio_{j}"] = [ids.add("LoadAudio", audio=name), 0]
    vae = ri.get("vae")
    prev = [r, 0]
    for name, idx in guides:
        lid = ids.add("LoadImage", image=name)
        gid = ids.add("MiniMaxH3AddGuide", positive=prev, latent=[r, 1], vae=vae,
                      image=[lid, 0], frame_idx=int(idx))
        prev = [gid, 0]
    g[s]["inputs"]["positive"] = prev
    g[z]["inputs"]["conditioning"] = prev
    g[s]["inputs"]["seed"] = int(seed)
    g[o]["inputs"]["filename_prefix"] = prefix
    if upscale:
        _add_upscale(g, ids, s, z, prev, seed, upscale)
    return g


UPSCALE_MODEL = "minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors"
UPSCALE_DEFAULTS = {"megapixels": 0.75, "denoise": 0.5, "steps": 4, "model": UPSCALE_MODEL}


def _add_upscale(g: dict, ids: _Ids, s: str, z: str, positive: list, seed: int, opts: dict) -> None:
    """Latent upscale pass (LBH-123-AI MinimaxH3LatentUpscaler3D): split A/V latent, upscale video,
    re-join, short low-denoise refine, tiled decode. Saves time, not VRAM: keep megapixels modest."""
    o = {**UPSCALE_DEFAULTS, **opts}
    consumers = [(k, name) for k, n in g.items() for name, v in n.get("inputs", {}).items() if ri_link(v, s, 0)]
    sep = ids.add("LTXVSeparateAVLatent", av_latent=[s, 0])
    up = ids.add("MinimaxH3LatentUpscaler3D", latent=[sep, 0], model_name=o["model"], mode="megapixels",
                 **{"mode.megapixels": float(o["megapixels"])}, align=32, enable_temporal_chunking=True,
                 force_unload=True, device="cuda", precision="fp16")
    cat = ids.add("LTXVConcatAVLatent", video_latent=[up, 0], audio_latent=[sep, 1])
    k2 = ids.add("KSampler", seed=int(seed), steps=int(o["steps"]), cfg=1, sampler_name="euler",
                 scheduler="simple", denoise=float(o["denoise"]), model=g[s]["inputs"]["model"],
                 positive=positive, negative=[z, 0], latent_image=[cat, 0])
    for k, name in consumers:
        g[k]["inputs"][name] = [k2, 0]
        if g[k]["class_type"] == "VAEDecode":
            g[k]["class_type"] = "VAEDecodeTiled"
            g[k]["inputs"].update(tile_size=512, overlap=64, temporal_size=64, temporal_overlap=8)


def ri_link(v, node: str, slot: int) -> bool:
    return is_link(v) and v[0] == node and v[1] == slot


def build_music(base: dict, *, caption: str, seconds: float, seed: int, prefix: str) -> dict:
    """Music3 template: MiniMaxMusic3TextEncode + EmptyMiniMaxMusic3LatentAudio + a SaveAudio* node."""
    g = copy.deepcopy(base)
    t = find_one(g, "MiniMaxMusic3TextEncode")
    e = find_one(g, "EmptyMiniMaxMusic3LatentAudio")
    saves = [k for k, n in g.items() if re.fullmatch(r"SaveAudio\w*", n.get("class_type", ""))]
    if len(saves) != 1:
        raise GraphError(f"Expected one SaveAudio* node in the Music3 template, found {len(saves)}.")
    g[t]["inputs"].update({"caption": caption, "max_duration": float(seconds), "seed": int(seed)})
    g[e]["inputs"]["seconds"] = float(seconds)
    g[saves[0]]["inputs"]["filename_prefix"] = prefix
    for k in find_nodes(g, "KSampler"):
        g[k]["inputs"]["seed"] = int(seed)
    return g
