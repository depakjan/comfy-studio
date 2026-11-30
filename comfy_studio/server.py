"""MCP server (stdio) + the plain functions the CLI calls. Each tool returns short JSON or text."""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import config
from .client import ComfyClient, ComfyError, get_client
from .graph import GraphError, build_music, build_shot, build_still, load_template  # noqa: F401
from .project import Project, ProjectError
from .validate import validate


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1)


def comfy_status() -> str:
    """ComfyUI reachability, version, GPU/VRAM and queue length."""
    c = get_client()
    s = c.system_stats()
    q = c.queue_state()
    dev = [{"name": d.get("name"), "vram_free_gb": round(d.get("vram_free", 0) / 2**30, 1),
            "vram_total_gb": round(d.get("vram_total", 0) / 2**30, 1)} for d in s.get("devices", [])]
    return _j({"url": c.base, "comfyui": s.get("system", {}).get("comfyui_version"), "devices": dev,
               "running": len(q.get("queue_running", [])), "pending": len(q.get("queue_pending", []))})


def comfy_check(slug: str) -> str:
    """Validate every graph the project needs against this ComfyUI's /object_info, without queueing."""
    from .audio import find_music
    from .shots import graph_for_shot, shot_inputs
    p = Project(slug)
    c = get_client()
    oi = c.object_info(refresh=True)
    problems: dict[str, list[str]] = {}
    try:
        img_base = load_template("h3_image_base.api.json")
        for sid in [r for r, s in p.refs.items() if not s.get("have")] + list(p.keyframes):
            spec = p.still_spec(sid)
            from .stills import _size
            w, h = _size(spec, p)
            g = build_still(img_base, prompt=spec["prompt"], width=w, height=h,
                            image_names=[p.upload_name(p.still_spec(i)["file"]) for i in spec.get("images", [])],
                            seed=p.base_seed, prefix="check")
            if pr := validate(g, oi):
                problems[sid] = pr
    except GraphError as e:
        problems["h3_image_base.api.json"] = [str(e)]
    try:
        r2v = load_template("h3_r2v_base.api.json")
        for n in sorted(p.shots):
            ins = shot_inputs(p, n, "on")
            names = {"pictures": [p.upload_name(f) for f in ins["pictures"]],
                     "audios": [p.upload_name(f) for f in ins["audios"]],
                     "guides": [(p.upload_name(f), i) for f, i, _ in ins["guides"]]}
            g = graph_for_shot(p, n, r2v, names, p.base_seed, "on")
            if pr := validate(g, oi):
                problems[f"shot{n}"] = pr
    except GraphError as e:
        problems["h3_r2v_base.api.json"] = [str(e)]
    if (config.templates_dir() / "music3_base.api.json").exists() and not find_music(p):
        try:
            g = build_music(load_template("music3_base.api.json"), caption=(p.data.get("music") or {}).get("music3_caption", ""),
                            seconds=float(p.data.get("total_seconds", 30)) + 2, seed=1, prefix="check")
            if pr := validate(g, oi):
                problems["music"] = pr
        except GraphError as e:
            problems["music3_base.api.json"] = [str(e)]
    return _j({"ok": not problems, "problems": problems})


def project_status(slug: str) -> str:
    """Table of every asset to make: status, and what each blocked one is waiting for."""
    return Project(slug).status_text()


def render_still(slug: str, id: str, seeds: int = 4, seed_start: int | None = None) -> str:
    """Queue `seeds` candidates (seed = base_seed + i) for a reference or keyframe still. Returns at once; call wait."""
    from .stills import render_still as f
    return _j(f(slug, id, seeds, seed_start))


def render_stills(slug: str, kind: str = "refs", seeds: int = 4) -> str:
    """Queue every ready still of a kind: 'refs' (references to generate) or 'keyframes'. Blocked ones are listed, not queued."""
    from .stills import render_still as f
    p = Project(slug)
    if kind not in ("refs", "keyframes"):
        raise ProjectError("kind must be 'refs' or 'keyframes'")
    ids = [r for r, s in p.refs.items() if not s.get("have")] if kind == "refs" else list(p.keyframes)
    queued, skipped = [], {}
    for sid in ids:
        a = p.asset(sid)
        if a["status"] in ("queued", "candidates", "approved", "done"):
            skipped[sid] = a["status"]
            continue
        if b := p.blockers(sid):
            skipped[sid] = "blocked by " + ", ".join(b)
            continue
        queued.append(f(slug, sid, seeds, project=p)["id"])
    return _j({"queued": queued, "skipped": skipped})


def wait(slug: str, id: str, timeout_s: float = 500) -> str:
    """Poll a queued job (still, shotN or music) every 3 s for up to timeout_s (max 500). Safe to repeat. Returns done|running|failed."""
    from .stills import wait as f
    return _j(f(slug, id, timeout_s))


def approve(slug: str, id: str, seed: int) -> str:
    """Approve one candidate (by seed) of a still or a shot; copies it to the asset's target file."""
    from .stills import approve as f
    return _j(f(slug, id, seed))


def render_shot(slug: str, n: int, seed: int | None = None, mid_guides: str = "auto") -> str:
    """Queue one guided shot. mid_guides: auto (only optional guides already approved), on (require them), off."""
    from .shots import render_shot as f
    return _j(f(slug, n, seed, mid_guides))


def make_voiceover(slug: str, fake_tts: bool = False) -> str:
    """Neerja voiceover (edge-tts) -> render/audio/VO*.wav + voiceover.srt. fake_tts makes test tones."""
    from .audio import make_voiceover as f
    return _j(f(slug, fake=fake_tts or os.environ.get("COMFY_FAKE_TTS") == "1"))


def make_music(slug: str) -> str:
    """Use render/audio/music.(wav|mp3), else queue the Music3 template, else report no music."""
    from .audio import make_music as f
    return _j(f(slug))


def assemble(slug: str) -> str:
    """ffmpeg final edit -> render/final_<slug>.mp4 (shots + VO + ducked music, -14 LUFS)."""
    from .assemble import assemble as f
    return _j(f(slug))


def review_sheet(path: str = "", slug: str = "", id: str = "", n: int = 8) -> str:
    """PNG contact sheet to Read: a video's n frames with timestamps, or (slug+id) an asset's candidate stills labelled by seed. path may be relative to the project folder when slug is given."""
    from .review import review_sheet as f
    if slug and id and not path:
        p = Project(slug)
        a = p.asset(id)
        cands = a.get("candidates", [])
        if not cands:
            raise ProjectError(f"{id} has no candidates yet")
        if a["kind"] == "shot":
            return _j(f(p.path(cands[-1]["file"]), n, out=p.render_dir / "review" / f"{id}_sheet.png"))
        return _j(f([p.path(c["file"]) for c in cands], out=p.render_dir / "review" / f"{id}_sheet.png",
                    labels=[f"seed {c['seed']}" for c in cands]))
    pp = Path(path)
    if slug and not pp.is_absolute():
        pp = Project(slug).path(path)
    return _j(f(pp, n))


def interrupt() -> str:
    """Stop the job ComfyUI is running right now."""
    get_client().interrupt()
    return _j({"interrupted": True})


TOOLS = [comfy_status, comfy_check, project_status, render_still, render_stills, wait, approve, render_shot,
         make_voiceover, make_music, assemble, review_sheet, interrupt]


def _async(fn):
    """Run a sync tool in a worker thread so it never blocks (or nests asyncio.run in) the MCP event loop."""
    import functools
    import inspect

    import anyio.to_thread

    @functools.wraps(fn)
    async def run(**kw):
        return await anyio.to_thread.run_sync(functools.partial(fn, **kw))
    run.__signature__ = inspect.signature(fn)
    return run


def build_server():
    try:
        from mcp.server.fastmcp import FastMCP as Server  # mcp 1.x
    except ImportError:
        from mcp.server.mcpserver import MCPServer as Server  # mcp 2.x
    srv = Server("comfy-studio", instructions="Render a /video-script project through ComfyUI. Start with project_status(slug). "
                 "Long jobs: render_* returns at once, then call wait repeatedly.")
    for fn in TOOLS:
        srv.tool()(_async(fn))
    return srv


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
