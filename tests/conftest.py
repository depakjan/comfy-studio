import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from tests.fake_comfy import FakeComfy

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def fake(monkeypatch):
    f = FakeComfy().start()
    monkeypatch.setenv("COMFY_URL", f.url)
    monkeypatch.setenv("COMFY_POLL_S", "0.02")
    yield f
    f.stop()


@pytest.fixture
def templates(tmp_path, monkeypatch):
    d = tmp_path / "templates"
    d.mkdir()
    for n in ("h3_image_base", "h3_r2v_base"):
        shutil.copy(FIX / f"{n}.api.json", d / f"{n}.api.json")
    monkeypatch.setenv("COMFY_TEMPLATES", str(d))
    return d


def _png(path: Path, color=(200, 50, 50)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 96), color).save(path)


@pytest.fixture
def root(tmp_path, monkeypatch):
    """A mini print-drip root with one v3 project: 1 owner ref, 1 generated ref, 3 keyframes, 2 shots."""
    r = tmp_path / "pd"
    d = r / "video-scripts" / "mini"
    _png(d / "resources" / "owner.png")
    pj = {
        "slug": "mini", "version": 3, "fps": 24, "total_seconds": 2.0,
        "comfy_settings": {"width": 768, "height": 1344, "ref_image_size": "max", "keyframe_size": "1536x2720"},
        "music": {"music3_caption": "happy ukulele", "volume_db": -18, "duck_under_voiceover": True},
        "voiceover": {"engine": "edge-tts", "voice": "en-IN-NeerjaNeural", "rate": "-5%", "pitch": "+0Hz",
                      "lines": [{"id": "VO1", "shot": 1, "start": 0.6, "text": "It starts with one photo."}]},
        "references": [
            {"id": "REF-owner", "have": True, "file": "resources/owner.png"},
            {"id": "REF-room", "have": False, "file": "refs/REF-room.png", "size": "2720x1536",
             "images": ["REF-owner"], "prompt": "Edit <Picture 1>. A room."}],
        "keyframes": [
            {"id": "K0", "size": "1536x2720", "file": "keyframes/K0.png", "images": ["REF-room", "REF-owner"], "prompt": "K0 prompt"},
            {"id": "M1", "size": "1536x2720", "file": "keyframes/M1.png", "images": ["REF-owner"], "prompt": "M1 prompt"},
            {"id": "K1", "size": "1536x2720", "file": "keyframes/K1.png", "images": ["REF-room"], "prompt": "K1 prompt"}],
        "shots": [
            {"shot": 1, "frames": 9, "prompt": "shot one",
             "pictures": [{"ref": "REF-room", "file": "refs/REF-room.png", "comfy_slot": "ref_image_1"},
                          {"ref": "REF-owner", "file": "resources/owner.png", "comfy_slot": "ref_image_0"}],
             "audio_refs": [],
             "guides": [{"keyframe": "K0", "file": "keyframes/K0.png", "frame_idx": 0, "optional": False},
                        {"keyframe": "M1", "file": "keyframes/M1.png", "frame_idx": 5, "optional": True},
                        {"keyframe": "K1", "file": "keyframes/K1.png", "frame_idx": -1, "optional": False}]},
            {"shot": 2, "frames": 13, "prompt": "shot two",
             "pictures": [{"ref": "REF-owner", "file": "resources/owner.png", "comfy_slot": "ref_image_0"}],
             "audio_refs": [],
             "guides": [{"keyframe": "K1", "file": "keyframes/K1.png", "frame_idx": 0, "optional": False}]}],
    }
    (d / "prompts.json").write_text(json.dumps(pj))
    monkeypatch.setenv("PRINTDRIP_ROOT", str(r))
    return r
