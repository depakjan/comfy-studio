"""Stills (reference + keyframe images) and the job plumbing shared with shots/music: wait + approve."""
from __future__ import annotations

import re
import shutil
import time

from . import config
from .client import ComfyClient, ComfyError, get_client
from .graph import build_still, load_template
from .project import Project, ProjectError, norm_key
from .validate import validate


def _size(spec: dict, p: Project) -> tuple[int, int]:
    s = spec.get("size") or p.data.get("comfy_settings", {}).get("keyframe_size") or "1536x2720"
    m = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", s)
    if not m:
        raise ProjectError(f"Bad size '{s}' (want WxH)")
    return int(m.group(1)), int(m.group(2))


def upload_files(p: Project, client: ComfyClient, rels: list[str]) -> list[str]:
    """Upload project files as <slug>__<basename>; returns the stored names in order."""
    names, done = [], {}
    for rel in rels:
        if rel not in done:
            f = p.path(rel)
            if not f.exists():
                raise ProjectError(f"File missing: {f}")
            done[rel] = client.upload(f, name=p.upload_name(rel))
        names.append(done[rel])
    return names


def check_graphs(graphs: list[dict], client: ComfyClient, what: str) -> None:
    problems = validate(graphs[0], client.object_info())
    if problems:
        raise ProjectError(f"{what}: graph does not validate against this ComfyUI:\n- " + "\n- ".join(problems))


def render_still(slug: str, key: str, seeds: int | None = None, seed_start: int | None = None,
                 client: ComfyClient | None = None, project: Project | None = None) -> dict:
    p = project or Project(slug)
    client = client or get_client()
    key = norm_key(key)
    kind = p.kind_of(key)
    if kind not in ("ref", "keyframe"):
        raise ProjectError(f"{key} is a {kind}; render_still takes a reference or keyframe id")
    spec = p.still_spec(key)
    if kind == "ref" and spec.get("have"):
        raise ProjectError(f"{key} is provided by the owner ({spec['file']}); nothing to render")
    blockers = p.blockers(key)
    if blockers:
        raise ProjectError(f"{key} is blocked by: {', '.join(blockers)}")
    n = int(seeds or config.STILL_SEEDS)
    start = p.base_seed if seed_start is None else int(seed_start)
    seed_list = [start + i for i in range(n)]
    w, h = _size(spec, p)
    base = load_template("h3_image_base.api.json")
    rels = [p.still_spec(i)["file"] for i in spec.get("images", [])]
    names = [p.upload_name(r) for r in rels]
    graphs = [build_still(base, prompt=spec["prompt"], width=w, height=h, image_names=names, seed=s,
                          prefix=f"comfy-studio/{slug}/{key}_s{s}") for s in seed_list]
    check_graphs(graphs, client, key)
    stored = upload_files(p, client, rels)
    if stored != names:  # ComfyUI renamed a file (subfolder or collision); rebuild with the stored names
        graphs = [build_still(base, prompt=spec["prompt"], width=w, height=h, image_names=stored, seed=s,
                              prefix=f"comfy-studio/{slug}/{key}_s{s}") for s in seed_list]
    jobs = [{"prompt_id": client.queue(g), "seed": s, "done": False} for g, s in zip(graphs, seed_list)]
    p.update(key, status="queued", jobs=jobs, prompt_ids=[j["prompt_id"] for j in jobs], candidates=[],
             chosen=None, seed=None, error=None)
    return {"id": key, "status": "queued", "seeds": seed_list, "prompt_ids": [j["prompt_id"] for j in jobs]}


def extract_files(entry: dict) -> list[dict]:
    """File dicts a history entry saved (images / gifs / video / audio lists), skipping temp previews."""
    out = []
    for node_out in (entry.get("outputs") or {}).values():
        for val in node_out.values():
            if isinstance(val, list):
                out += [f for f in val if isinstance(f, dict) and "filename" in f and f.get("type", "output") == "output"]
    return out


def _error_text(entry: dict) -> str:
    for msg in (entry.get("status") or {}).get("messages", []):
        if isinstance(msg, list) and len(msg) > 1 and msg[0] == "execution_error":
            d = msg[1] or {}
            return f"{d.get('node_type', '?')}: {d.get('exception_message', 'execution error')}".strip()
    return "ComfyUI reported an error"


def _dest(p: Project, key: str, kind: str, seed: int, file: dict):
    ext = "." + file["filename"].rsplit(".", 1)[-1] if "." in file["filename"] else ""
    if kind in ("ref", "keyframe"):
        return p.render_dir / "candidates" / f"{key}_s{seed}.png"
    if kind == "shot":
        return p.render_dir / "shots" / f"shot_{int(key[4:])}_s{seed}.mp4"
    if kind == "music":
        return p.render_dir / "audio" / f"music{ext or '.mp3'}"
    raise ProjectError(f"wait does not apply to {kind}")


def _poll_jobs(p: Project, key: str, client: ComfyClient) -> None:
    a = p.asset(key)
    for j in a.get("jobs", []):
        if j.get("done"):
            continue
        entry = client.history(j["prompt_id"])
        if entry is None:
            if client.queue_position(j["prompt_id"]) is None:
                j.update(done=True, error="job is neither queued nor in history (ComfyUI restarted or the job was cancelled)")
            continue
        st = entry.get("status") or {}
        if st.get("status_str") == "error":
            j.update(done=True, error=_error_text(entry))
            continue
        if not (st.get("completed", True) or entry.get("outputs")):
            continue
        files = extract_files(entry)
        if not files:
            j.update(done=True, error="job finished but saved no output file")
            continue
        f = files[0]
        dest = _dest(p, key, a["kind"], j["seed"], f)
        client.download(f, dest)
        j.update(done=True, error=None)
        if a["kind"] != "music":
            a["candidates"].append({"seed": j["seed"], "file": str(dest.relative_to(p.dir)).replace("\\", "/")})
        else:
            a["file"] = str(dest.relative_to(p.dir)).replace("\\", "/")


def wait(slug: str, key: str, timeout_s: float | None = None, client: ComfyClient | None = None,
         project: Project | None = None) -> dict:
    """Poll /history every few seconds for up to timeout_s (max 500). Safe to call repeatedly."""
    p = project or Project(slug)
    client = client or get_client()
    key = norm_key(key)
    a = p.asset(key)
    budget = min(float(timeout_s if timeout_s is not None else config.TIMEOUT_S), config.TIMEOUT_S)
    deadline = time.monotonic() + budget
    pos = None
    while True:
        pending = [j for j in a.get("jobs", []) if not j.get("done")]
        if not pending:
            break
        _poll_jobs(p, key, client)
        a = p.asset(key)
        pending = [j for j in a.get("jobs", []) if not j.get("done")]
        p.save()
        if not pending:
            break
        pos = client.queue_position(pending[0]["prompt_id"])
        if time.monotonic() + config.poll_s() > deadline:
            return {"id": key, "status": "running", "queue_position": pos,
                    "pending": len(pending), "candidates": a["candidates"]}
        time.sleep(config.poll_s())
    jobs = a.get("jobs", [])
    errors = [j["error"] for j in jobs if j.get("error")]
    if a["status"] == "queued":
        ok = bool(a["candidates"]) or bool(a.get("file"))
        status = ("done" if a["kind"] == "music" else "candidates") if ok else "failed"
        p.update(key, status=status, error="; ".join(errors) or None)
    a = p.asset(key)
    st = "failed" if a["status"] == "failed" else "done"
    return {"id": key, "status": st, "queue_position": None, "candidates": a["candidates"],
            "error": a.get("error"), "next": "approve one candidate" if a["status"] == "candidates" else None}


def approve(slug: str, key: str, seed: int, project: Project | None = None) -> dict:
    p = project or Project(slug)
    key = norm_key(key)
    kind = p.kind_of(key)
    if kind not in ("ref", "keyframe", "shot"):
        raise ProjectError(f"{key} cannot be approved")
    a = p.asset(key)
    cand = next((c for c in a.get("candidates", []) if int(c["seed"]) == int(seed)), None)
    if cand is None:
        raise ProjectError(f"{key} has no candidate with seed {seed}; have {[c['seed'] for c in a.get('candidates', [])]}")
    src = p.path(cand["file"])
    if not src.exists():
        raise ProjectError(f"Candidate file missing: {src}")
    dst = p.target_file(key)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    p.update(key, status="approved", chosen=int(seed), seed=int(seed), error=None)
    return {"id": key, "status": "approved", "seed": int(seed), "file": str(dst.relative_to(p.dir)).replace("\\", "/")}
