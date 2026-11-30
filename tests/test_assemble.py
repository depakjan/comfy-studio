import array
import json
import subprocess
from pathlib import Path

import pytest

from comfy_studio import audio
from comfy_studio.assemble import assemble
from comfy_studio.project import Project, ProjectError

FRAMES = [175, 209, 175, 209]


def mk_shot(path: Path, frames: int, with_audio=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size=96x168:rate=24"]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000", "-af", "volume=0.05"]
    cmd += ["-frames:v", str(frames)]
    if with_audio:
        cmd += ["-t", f"{frames / 24:.4f}", "-c:a", "aac"]
    subprocess.run(cmd + ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


@pytest.fixture
def proj(tmp_path, monkeypatch):
    d = tmp_path / "pd" / "video-scripts" / "four"
    d.mkdir(parents=True)
    pj = {"slug": "four", "fps": 24, "total_seconds": 32.0,
          "music": {"volume_db": -18, "duck_under_voiceover": True},
          "voiceover": {"voice": "en-IN-NeerjaNeural", "rate": "-5%", "pitch": "+0Hz",
                        "lines": [{"id": "VO1", "start": 0.6, "text": "It starts with one photo."},
                                  {"id": "VO2", "start": 29.0, "text": "From your photo... to your hands. Print Drip."}]},
          "references": [], "keyframes": [],
          "shots": [{"shot": i + 1, "frames": f, "prompt": "", "pictures": [], "guides": []} for i, f in enumerate(FRAMES)]}
    (d / "prompts.json").write_text(json.dumps(pj))
    monkeypatch.setenv("PRINTDRIP_ROOT", str(tmp_path / "pd"))
    for i, f in enumerate(FRAMES):
        mk_shot(d / "render" / "shots" / f"shot_{i + 1}.mp4", f)
    audio.make_voiceover("four", fake=True)
    return d


def ffprobe(path):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", str(path)],
                                  capture_output=True, text=True, check=True).stdout)
    return j


def rms(path, t0, t1):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t0), "-t", str(t1 - t0), "-i", str(path), "-vn", "-ac", "1",
                          "-ar", "48000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    a = array.array("h")
    a.frombytes(raw)
    return (sum(x * x for x in a) / len(a)) ** 0.5


def test_assemble_numbers(proj):
    r = assemble("four")
    out = proj / "render" / "final_four.mp4"
    assert out.exists() and r["music"] is False
    j = ffprobe(out)
    kinds = sorted(s["codec_type"] for s in j["streams"])
    assert kinds == ["audio", "video"]
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    assert v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p" and v["r_frame_rate"] == "24/1"
    assert next(s for s in j["streams"] if s["codec_type"] == "audio")["codec_name"] == "aac"
    assert int(v["nb_read_frames"]) == 768 - 3
    assert float(j["format"]["duration"]) == pytest.approx((768 - 3) / 24, abs=0.05)
    # VO line 1 starts at 0.6 s and is louder than the quiet shot audio before it
    assert rms(out, 0.6, 1.4) > rms(out, 0.0, 0.5) * 2
    assert (proj / "render" / "assemble.log").read_text().startswith("ffmpeg")
    v = next(x for x in j["streams"] if x["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920)   # default output_size upscale


def test_assemble_with_music_and_upscaled(proj):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=330:duration=34", str(proj / "render" / "audio" / "music.mp3")], check=True)
    mk_shot(proj / "render" / "upscaled" / "shot_2.mp4", 209)   # upscaled copy is preferred
    r = assemble("four")
    assert r["music"] is True
    cmd = (proj / "render" / "assemble.log").read_text()
    assert "sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400" in cmd and "loudnorm=I=-14:TP=-1.5:LRA=11" in cmd
    assert "upscaled" in cmd and "volume=-18.0dB" in cmd
    j = ffprobe(proj / "render" / "final_four.mp4")
    assert float(j["format"]["duration"]) == pytest.approx(31.875, abs=0.05)


def test_assemble_shot_without_audio(proj):
    mk_shot(proj / "render" / "shots" / "shot_3.mp4", 175, with_audio=False)
    assemble("four")
    j = ffprobe(proj / "render" / "final_four.mp4")
    assert float(j["format"]["duration"]) == pytest.approx(31.875, abs=0.05)


def test_assemble_needs_shots(proj):
    (proj / "render" / "shots" / "shot_4.mp4").unlink()
    with pytest.raises(ProjectError, match="shot4"):
        assemble("four")


def test_review_sheet_tiles(proj, tmp_path):
    from comfy_studio.review import review_sheet
    from PIL import Image
    r = review_sheet(proj / "render" / "shots" / "shot_1.mp4", n=8, out=tmp_path / "s.png")
    im = Image.open(r["sheet"])
    assert (r["cols"], r["rows"], r["tiles"]) == (4, 2, 8)
    assert im.size == (r["cols"] * r["tile_w"], r["rows"] * r["tile_h"])
    imgs = []
    for i in range(3):
        f = tmp_path / f"c{i}.png"
        Image.new("RGB", (64, 96), (i * 80, 10, 10)).save(f)
        imgs.append(f)
    r = review_sheet(imgs, out=tmp_path / "g.png", labels=[f"seed {1000 + i}" for i in range(3)])
    assert Image.open(r["sheet"]).width == 3 * r["tile_w"] and r["rows"] == 1
