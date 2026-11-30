"""Guided H3 shots (Reference to Video + Add Guide)."""
from __future__ import annotations

import re

from .client import ComfyClient, get_client
from .graph import build_shot, load_template
from .project import Project, ProjectError, norm_key
from .stills import check_graphs, upload_files


def _slot_no(pic: dict) -> int:
    m = re.search(r"(\d+)$", pic.get("comfy_slot", ""))
    return int(m.group(1)) if m else 0


def shot_inputs(p: Project, n: int, mid_guides: str = "auto") -> dict:
    """Resolve the files for one shot: reference pictures (slot order), audio refs, guides (file, idx)."""
    if mid_guides not in ("auto", "on", "off"):
        raise ProjectError("mid_guides must be auto, on or off")
    sh = p.shots[n]
    pics = [x["file"] for x in sorted(sh.get("pictures", []), key=_slot_no)]
    auds = [a["file"] for a in sh.get("audio_refs", [])]
    guides = []
    for g in sh.get("guides", []):
        if g.get("optional"):
            if mid_guides == "off" or (mid_guides == "auto" and not p.usable(g["keyframe"])):
                continue
        guides.append((g["file"], int(g["frame_idx"]), g["keyframe"]))
    return {"pictures": pics, "audios": auds, "guides": guides}


def graph_for_shot(p: Project, n: int, base: dict, names: dict, seed: int, mid_guides: str = "auto") -> dict:
    sh = p.shots[n]
    cs = p.data.get("comfy_settings", {})
    return build_shot(base, prompt=sh["prompt"], frames=int(sh["frames"]),
                      width=cs.get("width"), height=cs.get("height"),
                      ref_image_size=cs.get("ref_image_size"), upscale=cs.get("latent_upscale"),
                      ref_images=names["pictures"], ref_audios=names["audios"],
                      guides=names["guides"], seed=seed, prefix=f"comfy-studio/{p.slug}/shot{n}_s{seed}")


def render_shot(slug: str, n: int, seed: int | None = None, mid_guides: str = "auto",
                client: ComfyClient | None = None, project: Project | None = None) -> dict:
    p = project or Project(slug)
    client = client or get_client()
    n = int(norm_key(n)[4:]) if not isinstance(n, int) else n
    if n not in p.shots:
        raise ProjectError(f"No shot {n}; have {sorted(p.shots)}")
    key = f"shot{n}"
    blockers = p.blockers(key, mid_guides)
    if blockers:
        raise ProjectError(f"{key} is blocked by: {', '.join(blockers)}")
    seed = p.base_seed + 100 * n if seed is None else int(seed)
    ins = shot_inputs(p, n, mid_guides)
    base = load_template("h3_r2v_base.api.json")
    planned = {"pictures": [p.upload_name(f) for f in ins["pictures"]],
               "audios": [p.upload_name(f) for f in ins["audios"]],
               "guides": [(p.upload_name(f), i) for f, i, _ in ins["guides"]]}
    check_graphs([graph_for_shot(p, n, base, planned, seed, mid_guides)], client, key)
    stored = {"pictures": upload_files(p, client, ins["pictures"]),
              "audios": upload_files(p, client, ins["audios"]),
              "guides": list(zip(upload_files(p, client, [f for f, _, _ in ins["guides"]]),
                                 [i for _, i, _ in ins["guides"]]))}
    pid = client.queue(graph_for_shot(p, n, base, stored, seed, mid_guides))
    p.update(key, status="queued", jobs=[{"prompt_id": pid, "seed": seed, "done": False}], prompt_ids=[pid],
             candidates=[], chosen=None, seed=seed, error=None,
             guides_used=[k for _, _, k in ins["guides"]])
    return {"id": key, "status": "queued", "seed": seed, "prompt_id": pid,
            "guides_used": [k for _, _, k in ins["guides"]]}
