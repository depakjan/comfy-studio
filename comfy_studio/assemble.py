"""Final edit: concat shots, place VO, duck music under it, loudnorm, H.264 + AAC 24 fps."""
from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

from . import config
from .audio import find_music, run
from .project import Project, ProjectError

FPS = 24
OUTPUT_SIZE = "1080x1920"  # comfy_settings.output_size; "source" keeps the shot size


def probe(path: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
               "stream=codec_type,width,height,nb_read_frames", "-of", "json", str(path)])
    streams = json.loads(out)["streams"]
    v = next((s for s in streams if s["codec_type"] == "video"), None)
    if v is None:
        raise ProjectError(f"{path} has no video stream")
    return {"w": int(v["width"]), "h": int(v["height"]), "frames": int(v["nb_read_frames"]),
            "audio": any(s["codec_type"] == "audio" for s in streams)}


def build_command(p: Project, drop: int, out: Path) -> tuple[list[str], float]:
    shots = sorted(p.shots)
    files = [p.shot_file(n) for n in shots]
    for n, f in zip(shots, files):
        if not f.exists():
            raise ProjectError(f"shot{n}: {f} missing; approve a shot first")
    infos = [probe(f) for f in files]
    size = str((p.data.get("comfy_settings") or {}).get("output_size", OUTPUT_SIZE))
    if size == "source":
        w, h, sc = infos[0]["w"], infos[0]["h"], f"scale={infos[0]['w']}:{infos[0]['h']}"
    else:
        w, h = (int(x) for x in size.lower().split("x"))
        # Lanczos upscale, fill the frame (crop the slight aspect difference), light sharpen.
        sc = (f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={w}:{h},unsharp=5:5:0.6:5:5:0.0")
    inputs: list[str] = []
    for f in files:
        inputs += ["-i", str(f)]
    fc: list[str] = []
    total = 0.0
    segs = []
    for i, (f, info) in enumerate(zip(files, infos)):
        d = drop if i > 0 else 0
        vd = (info["frames"] - d) / FPS
        total += vd
        fc.append(f"[{i}:v]trim=start_frame={d},setpts=PTS-STARTPTS,fps={FPS},{sc},setsar=1,format=yuv420p[v{i}]")
        norm = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
        if info["audio"]:
            fc.append(f"[{i}:a]atrim=start={d / FPS:.6f}:end={d / FPS + vd:.6f},asetpts=PTS-STARTPTS,{norm},apad=whole_dur={vd:.6f}[a{i}]")
        else:
            fc.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={vd:.6f},asetpts=PTS-STARTPTS[a{i}]")
        segs.append(f"[v{i}][a{i}]")
    fc.append(f"{''.join(segs)}concat=n={len(files)}:v=1:a=1[vcat][acat]")
    idx = len(files)
    mix = ["[acat]"]
    vo = p.asset("voiceover").get("lines") if p.asset("voiceover")["status"] == "done" else None
    vo_labels = []
    for ln in vo or []:
        f = p.path(ln["file"])
        if not f.exists():
            raise ProjectError(f"voiceover file missing: {f}; run make_voiceover again")
        inputs += ["-i", str(f)]
        ms = round(float(ln["start"]) * 1000)
        fc.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[vo{idx}]")
        vo_labels.append(f"[vo{idx}]")
        idx += 1
    vo_mix = None
    if vo_labels:
        fc.append(f"{''.join(vo_labels)}amix=inputs={len(vo_labels)}:normalize=0:duration=longest[vo]")
        vo_mix = "[vo]"
    music = find_music(p)
    mcfg = p.data.get("music") or {}
    if music:
        inputs += ["-i", str(music)]
        db = float(mcfg.get("volume_db", -18))
        fc.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.6f},volume={db}dB,"
                  f"afade=t=out:st={max(total - 1.5, 0):.3f}:d=1.5[mus]")
        if vo_mix and mcfg.get("duck_under_voiceover", True):
            fc.append("[vo]asplit=2[vosc][vomix]")
            fc.append("[mus][vosc]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400[duck]")
            mix.append("[duck]")
            vo_mix = "[vomix]"
        else:
            mix.append("[mus]")
    if vo_mix:
        mix.append(vo_mix)
    fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,"
              f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]")
    cmd = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(fc),
           "-map", "[vcat]", "-map", "[aout]", "-t", f"{total:.6f}", "-r", str(FPS),
           "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
    return cmd, total


def assemble(slug: str, project: Project | None = None) -> dict:
    p = project or Project(slug)
    out = p.target_file("final")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd, total = build_command(p, config.JOIN_DROP_FRAMES, out)
    (p.render_dir / "assemble.log").write_text(" ".join(shlex.quote(c) for c in cmd) + "\n", encoding="utf-8")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        p.update("final", status="failed", error=r.stderr[-400:])
        raise ProjectError(f"ffmpeg failed: {r.stderr[-800:]}")
    music = find_music(p)
    p.update("final", status="done", error=None, file=str(out.relative_to(p.dir)).replace("\\", "/"))
    return {"id": "final", "status": "done", "file": str(out.relative_to(p.dir)).replace("\\", "/"),
            "seconds": round(total, 3), "music": bool(music),
            "voiceover": p.asset("voiceover")["status"] == "done",
            "note": None if music else "no music in this edit (add render/audio/music.mp3)"}
