import json
import shutil
from pathlib import Path

import pytest

from comfy_studio import audio, config
from comfy_studio.client import ComfyClient, ComfyError
from comfy_studio.project import Project, ProjectError
from comfy_studio.review import review_sheet
from comfy_studio.server import comfy_check, project_status
from comfy_studio.shots import render_shot
from comfy_studio.stills import approve, render_still, wait
from comfy_studio.assemble import assemble

FIX = Path(__file__).parent / "fixtures"


def test_config(monkeypatch, tmp_path):
    monkeypatch.delenv("COMFY_URL", raising=False)
    assert config.comfy_url() == "http://127.0.0.1:8188"
    assert (config.TIMEOUT_S, config.STILL_SEEDS, config.JOIN_DROP_FRAMES) == (500, 4, 1)
    (tmp_path / "x" / "video-scripts").mkdir(parents=True)
    sub = tmp_path / "x" / "tools" / "a"
    sub.mkdir(parents=True)
    monkeypatch.delenv("PRINTDRIP_ROOT", raising=False)
    monkeypatch.chdir(sub)
    assert config.printdrip_root() == tmp_path / "x"
    monkeypatch.setenv("PRINTDRIP_ROOT", ".")
    assert config.printdrip_root() == tmp_path / "x"


def test_client(fake, tmp_path):
    c = ComfyClient(fake.url)
    assert c.system_stats()["system"]["comfyui_version"] == "fake"
    assert "KSampler" in c.object_info() and c.object_info() is c.object_info()
    f = tmp_path / "a b.png"
    f.write_bytes(b"\x89PNGdata")
    assert c.upload(f) == "a b.png" and fake.uploads["a b.png"] == b"\x89PNGdata"
    with pytest.raises(ComfyError) as e:
        c.queue({"1": {"class_type": "Nope", "inputs": {}}})
    assert "1" in e.value.node_errors and "node_errors" in str(e.value)
    g = json.loads((FIX / "h3_image_base.api.json").read_text())
    pid = c.queue(g)
    h = c.history(pid)
    assert h["status"]["completed"]
    out = c.download(h["outputs"]["309"]["images"][0], tmp_path / "o" / "x.png")
    assert out.read_bytes()[:4] == b"\x89PNG"
    assert c.queue_state()["queue_running"] == []
    c.interrupt()
    assert fake.interrupted == 1


def test_client_unreachable():
    with pytest.raises(ComfyError, match="Cannot reach ComfyUI"):
        ComfyClient("http://127.0.0.1:1").system_stats()


def test_status_blocks(root):
    rows = {r["id"]: r for r in Project("mini").rows()}
    assert rows["REF-room"]["status"] == "todo"
    assert rows["K0"]["status"] == "blocked" and "REF-room" in rows["K0"]["blocked_by"][0]
    assert rows["M1"]["status"] == "todo"          # only needs the owner's own ref
    assert rows["shot1"]["status"] == "blocked" and rows["shot2"]["status"] == "blocked"
    assert rows["voiceover"]["status"] == "todo"
    assert "blocked by" in project_status("mini")
    assert not (root / "video-scripts" / "mini" / "render" / "state.json").exists()  # status is read-only


def test_missing_template_message(fake, root, templates):
    (templates / "h3_image_base.api.json").unlink()
    with pytest.raises(Exception, match="Export it from ComfyUI"):
        render_still("mini", "REF-room")


def test_comfy_check(fake, root, templates):
    r = json.loads(comfy_check("mini"))
    assert r == {"ok": True, "problems": {}}
    fake.object_info.pop("MiniMaxH3AddGuide")
    r = json.loads(comfy_check("mini"))
    assert not r["ok"] and any("node not installed" in x for x in r["problems"]["shot1"])


def test_unapproved_still_blocks_dependents(fake, root, templates):
    with pytest.raises(ProjectError, match="blocked by: REF-room"):
        render_still("mini", "K0")
    r = render_still("mini", "REF-room", seeds=2)
    assert r["seeds"] == [1000, 1001]
    with pytest.raises(ProjectError, match="blocked by: REF-room"):
        render_still("mini", "K0")                  # queued is not approved
    w = wait("mini", "REF-room", 5)
    assert w["status"] == "done" and len(w["candidates"]) == 2
    with pytest.raises(ProjectError, match="blocked by: REF-room"):
        render_still("mini", "K0")                  # candidates is not approved


def test_full_flow(fake, root, templates):
    d = root / "video-scripts" / "mini"
    r = render_still("mini", "REF-room")            # default 4 seeds
    assert r["seeds"] == [1000, 1001, 1002, 1003] and len(fake.prompts) == 4
    # uploads are namespaced by slug
    assert "mini__owner.png" in fake.uploads
    w = wait("mini", "REF-room", 5)
    assert w["status"] == "done"
    for s in range(1000, 1004):
        assert (d / "render" / "candidates" / f"REF-room_s{s}.png").exists()
    again = wait("mini", "REF-room", 5)             # repeat is safe, no new downloads/jobs
    assert again["status"] == "done" and len(again["candidates"]) == 4
    with pytest.raises(ProjectError, match="no candidate with seed 9"):
        approve("mini", "REF-room", 9)
    a = approve("mini", "REF-room", 1002)
    assert a["file"] == "refs/REF-room.png"
    assert (d / "refs" / "REF-room.png").read_bytes() == (d / "render" / "candidates" / "REF-room_s1002.png").read_bytes()
    # keyframes now unblocked; K1 needs only REF-room
    for k in ("K0", "K1"):
        render_still("mini", k, seeds=1)
        assert wait("mini", k, 5)["status"] == "done"
        approve("mini", k, 1000)
    g = list(fake.prompts.values())[-1]
    cond = next(n for n in g.values() if n["class_type"] == "MiniMaxH3ImageConditioning")["inputs"]
    assert cond["width"] == 1536 and cond["height"] == 2720
    # shot 1: M1 not approved -> auto skips the mid guide; 'on' refuses
    with pytest.raises(ProjectError, match="M1"):
        render_shot("mini", 1, mid_guides="on")
    s = render_shot("mini", 1)
    assert s["guides_used"] == ["K0", "K1"] and s["seed"] == 1100
    g = fake.prompts[s["prompt_id"]]
    assert len([n for n in g.values() if n["class_type"] == "MiniMaxH3AddGuide"]) == 2
    ri = next(n for n in g.values() if n["class_type"] == "MiniMaxH3ReferenceToVideo")["inputs"]
    assert g[ri["ref_images.ref_image_0"][0]]["inputs"]["image"] == "mini__owner.png"   # slot order, not list order
    assert g[ri["ref_images.ref_image_1"][0]]["inputs"]["image"] == "mini__REF-room.png"
    w = wait("mini", "shot1", 5)
    assert w["status"] == "done" and w["candidates"][0]["file"] == "render/shots/shot_1_s1100.mp4"
    approve("mini", "1", 1100)
    assert (d / "render" / "shots" / "shot_1.mp4").exists()
    # shot 2 with a forced seed and mid_guides off; wait that times out reports running
    fake.pending_polls = 3
    s2 = render_shot("mini", 2, seed=7, mid_guides="off")
    w = wait("mini", "shot2", 0.0)
    assert w["status"] == "running" and w["queue_position"] == 1
    assert wait("mini", "shot2", 5)["status"] == "done"
    approve("mini", "shot2", 7)
    # voiceover (fake), assemble
    v = audio.make_voiceover("mini", fake=True)
    assert (d / "render" / "audio" / "VO1.wav").exists() and (d / "render" / "audio" / "voiceover.srt").exists()
    assert "00:00:00,600 --> 00:00:02,600" in (d / "render" / "audio" / "voiceover.srt").read_text()
    r = assemble("mini")
    assert (d / "render" / "final_mini.mp4").exists() and r["voiceover"] and not r["music"]
    # state persisted
    st = json.loads((d / "render" / "state.json").read_text())
    assert st["assets"]["REF-room"]["status"] == "approved" and st["assets"]["REF-room"]["chosen"] == 1002
    assert st["assets"]["final"]["status"] == "done"
    # review sheet of the final
    rs = review_sheet(d / "render" / "final_mini.mp4", n=4)
    assert Path(rs["sheet"]).exists() and rs["tiles"] == 4


def test_job_failure_reported(fake, root, templates):
    fake.fail_next = True
    render_still("mini", "REF-room", seeds=1)
    w = wait("mini", "REF-room", 5)
    assert w["status"] == "failed" and "CUDA out of memory" in w["error"]


def test_music_branches(fake, root, templates, monkeypatch):
    d = root / "video-scripts" / "mini"
    r = audio.make_music("mini")
    assert r["status"] == "none" and "no music" in r["message"]
    shutil.copy(FIX / "music3_base.api.json", templates / "music3_base.api.json")
    r = audio.make_music("mini")
    assert r["status"] == "queued" and r["seconds"] == 4.0          # 2.0 s video + 2 s
    g = fake.prompts[r["prompt_id"]]
    assert g["404"]["inputs"]["caption"] == "happy ukulele"
    assert wait("mini", "music", 5)["status"] == "done"
    assert (d / "render" / "audio" / "music.mp3").exists()
    # a dropped file wins over the template
    (d / "render" / "audio" / "music.mp3").write_bytes(b"x")
    n = len(fake.prompts)
    assert audio.make_music("mini")["source"] == "dropped file" and len(fake.prompts) == n


def test_tts_network_error_message(root, monkeypatch):
    import edge_tts

    class Boom:
        def __init__(self, *a, **k): pass
        async def save(self, p): raise OSError("getaddrinfo failed")
    monkeypatch.setattr(edge_tts, "Communicate", Boom)
    with pytest.raises(ProjectError, match="needs internet access on the PC"):
        audio.make_voiceover("mini")


def test_real_roxy_status():
    root = Path("/home/user/print-drip")
    if not (root / "video-scripts" / "dog-image-to-print" / "prompts.json").exists():
        pytest.skip("print-drip not available")
    p = Project("dog-image-to-print", root)
    rows = {r["id"]: r for r in p.rows()}
    assert [k for k in rows if rows[k]["kind"] == "ref"] == ["REF-workshop", "REF-customer", "REF-giftbox", "REF-livingroom"]
    assert all(rows[k]["status"] == "todo" for k in rows if rows[k]["kind"] == "ref")
    assert [rows[f"shot{n}"]["status"] for n in (1, 2, 3, 4)] == ["blocked"] * 4
    assert len([k for k in rows if rows[k]["kind"] == "keyframe"]) == 8
