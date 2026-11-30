"""Voiceover (edge-tts, or a fake tone) and music (dropped file or the Music3 template)."""
from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

from .client import ComfyClient, get_client
from .graph import build_music, load_template
from .project import Project, ProjectError
from .stills import check_graphs

NO_MUSIC = "no music: add render/audio/music.mp3 or export the Music3 template (templates/music3_base.api.json)"


def run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise ProjectError(f"{cmd[0]} failed: {r.stderr[-600:]}")
    return r.stdout


def duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])


def srt_time(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _tts_mp3(text: str, voice: str, rate: str, pitch: str, dest: Path) -> None:
    import edge_tts
    def go():
        asyncio.run(edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(dest)))
    try:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            go()
        else:  # called from inside a running loop (e.g. mcp 1.x sync tool): use a private thread
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(1) as ex:
                ex.submit(go).result()
    except Exception as e:  # network, DNS, websocket rejection ...
        raise ProjectError(f"edge-tts failed ({type(e).__name__}: {e}). edge-tts needs internet access on the PC "
                           f"(it calls Microsoft's online service); check the connection or a VPN/firewall.") from e


def make_voiceover(slug: str, fake: bool = False, project: Project | None = None) -> dict:
    p = project or Project(slug)
    vo = p.data.get("voiceover") or {}
    lines = vo.get("lines", [])
    if not lines:
        raise ProjectError("prompts.json has no voiceover.lines")
    voice = vo.get("voice", "en-IN-NeerjaNeural")
    rate, pitch = vo.get("rate", "+0%"), vo.get("pitch", "+0Hz")
    gain = float(vo.get("volume_db", 0) or 0)
    out_dir = p.render_dir / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    srt, files = [], []
    for i, ln in enumerate(lines, start=1):
        wav = out_dir / f"{ln.get('id', f'VO{i}')}.wav"
        af = ["-af", f"volume={gain}dB"] if gain else []
        if fake:
            dur = 0.08 * len(ln["text"])
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=1000:duration={dur:.3f}:sample_rate=48000",
                 "-af", f"volume=0.5{',volume=' + str(gain) + 'dB' if gain else ''}", "-ac", "1", "-ar", "48000", str(wav)])
        else:
            mp3 = wav.with_suffix(".mp3")
            _tts_mp3(ln["text"], voice, rate, pitch, mp3)
            run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), *af, "-ac", "1", "-ar", "48000", str(wav)])
            mp3.unlink(missing_ok=True)
        start, d = float(ln["start"]), duration(wav)
        srt.append(f"{i}\n{srt_time(start)} --> {srt_time(start + d)}\n{ln['text']}\n")
        files.append({"id": ln.get("id"), "file": str(wav.relative_to(p.dir)).replace("\\", "/"),
                      "start": start, "seconds": round(d, 3)})
    (out_dir / "voiceover.srt").write_text("\n".join(srt), encoding="utf-8")
    p.update("voiceover", status="done", lines=files, error=None, fake=bool(fake))
    return {"id": "voiceover", "status": "done", "fake": bool(fake), "lines": files,
            "srt": str((out_dir / "voiceover.srt").relative_to(p.dir)).replace("\\", "/")}


def find_music(p: Project) -> Path | None:
    for ext in ("wav", "mp3"):
        f = p.render_dir / "audio" / f"music.{ext}"
        if f.exists():
            return f
    return None


def make_music(slug: str, client: ComfyClient | None = None, project: Project | None = None) -> dict:
    p = project or Project(slug)
    f = find_music(p)
    if f:
        p.update("music", status="done", file=str(f.relative_to(p.dir)).replace("\\", "/"), error=None)
        return {"id": "music", "status": "done", "source": "dropped file", "file": str(f.relative_to(p.dir))}
    from . import config
    if not (config.templates_dir() / "music3_base.api.json").exists():
        return {"id": "music", "status": "none", "message": NO_MUSIC}
    client = client or get_client()
    m = p.data.get("music") or {}
    caption = m.get("music3_caption")
    if not caption:
        return {"id": "music", "status": "none", "message": "prompts.json has no music.music3_caption. " + NO_MUSIC}
    seconds = float(p.data.get("total_seconds", 30)) + 2.0
    seed = p.base_seed
    g = build_music(load_template("music3_base.api.json"), caption=caption, seconds=seconds, seed=seed,
                    prefix=f"comfy-studio/{slug}/music")
    check_graphs([g], client, "music")
    pid = client.queue(g)
    p.update("music", status="queued", jobs=[{"prompt_id": pid, "seed": seed, "done": False}], prompt_ids=[pid],
             candidates=[], seed=seed, error=None, file=None)
    return {"id": "music", "status": "queued", "prompt_id": pid, "seconds": seconds,
            "next": "call wait(slug, 'music')"}
