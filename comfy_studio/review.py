"""Contact sheets for Claude to Read: video frames with timestamps, or a labelled still grid."""
from __future__ import annotations

import math
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .audio import duration
from .project import ProjectError

TILE_H = 480
COLS = 4
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv"}


def _label(img: Image.Image, text: str) -> Image.Image:
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=22)
    except TypeError:
        font = ImageFont.load_default()
    box = d.textbbox((6, 6), text, font=font)
    d.rectangle((box[0] - 4, box[1] - 3, box[2] + 4, box[3] + 3), fill=(0, 0, 0))
    d.text((6, 6), text, fill=(255, 255, 0), font=font)
    return img


def _fit(img: Image.Image) -> Image.Image:
    img = img.convert("RGB")
    return img.resize((max(1, round(img.width * TILE_H / img.height)), TILE_H))


def _grid(tiles: list[Image.Image], out: Path) -> dict:
    cols = min(COLS, len(tiles))
    rows = math.ceil(len(tiles) / cols)
    tw = max(t.width for t in tiles)
    sheet = Image.new("RGB", (cols * tw, rows * TILE_H), (20, 20, 20))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * tw, (i // cols) * TILE_H))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return {"sheet": str(out), "tiles": len(tiles), "cols": cols, "rows": rows, "tile_w": tw, "tile_h": TILE_H}


def review_sheet(path: str | Path | list, n: int = 8, out: str | Path | None = None,
                 labels: list[str] | None = None) -> dict:
    """path: a video file, an image file, or a list of image paths (labels = one text per image)."""
    if isinstance(path, (list, tuple)):
        imgs = [Path(x) for x in path]
        if not imgs:
            raise ProjectError("review_sheet: no images")
        labels = labels or [i.stem for i in imgs]
        tiles = [_label(_fit(Image.open(f)), lb) for f, lb in zip(imgs, labels)]
        return _grid(tiles, Path(out) if out else imgs[0].parent / "review_sheet.png")
    f = Path(path)
    if not f.exists():
        raise ProjectError(f"review_sheet: {f} not found")
    out = Path(out) if out else f.with_name(f.stem + "_sheet.png")
    if f.suffix.lower() not in VIDEO_EXT:
        return _grid([_label(_fit(Image.open(f)), f.stem)], out)
    dur = duration(f)
    tiles = []
    with tempfile.TemporaryDirectory() as td:
        for i in range(int(n)):
            t = dur * (i + 0.5) / n
            fr = Path(td) / f"f{i}.png"
            r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(f), "-frames:v", "1", str(fr)],
                               capture_output=True, text=True)
            if r.returncode != 0 or not fr.exists():
                raise ProjectError(f"ffmpeg could not read a frame at {t:.2f}s: {r.stderr[-300:]}")
            tiles.append(_label(_fit(Image.open(fr)), f"{t:5.2f}s"))
    res = _grid(tiles, out)
    res["seconds"] = round(dur, 3)
    return res
