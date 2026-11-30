import json
from pathlib import Path

import pytest

from comfy_studio.graph import GraphError, build_music, build_shot, build_still, find_nodes, find_one

FIX = Path(__file__).parent / "fixtures"
IMG = json.loads((FIX / "h3_image_base.api.json").read_text())
R2V = json.loads((FIX / "h3_r2v_base.api.json").read_text())
MUS = json.loads((FIX / "music3_base.api.json").read_text())


def test_build_still_wiring():
    g = build_still(IMG, prompt="P", width=2720, height=1536, image_names=["a.png", "b.png"], seed=7, prefix="x/y")
    c = find_one(g, "MiniMaxH3ImageConditioning")
    ci = g[c]["inputs"]
    assert (ci["prompt"], ci["width"], ci["height"]) == ("P", 2720, 1536)
    imgs = {k: v for k, v in ci.items() if k.startswith("images.")}
    assert sorted(imgs) == ["images.image_1", "images.image_2"]
    for i, name in ((1, "a.png"), (2, "b.png")):
        lid, slot = imgs[f"images.image_{i}"]
        assert slot == 0 and g[lid]["class_type"] == "LoadImage" and g[lid]["inputs"]["image"] == name
        assert lid.startswith("cs")
    s = find_one(g, "KSampler")
    assert g[s]["inputs"]["seed"] == 7
    assert g[s]["inputs"]["positive"] == [c, 0] and g[s]["inputs"]["latent_image"] == [c, 1]
    z = find_one(g, "ConditioningZeroOut")
    assert g[z]["inputs"]["conditioning"] == [c, 0] and g[s]["inputs"]["negative"] == [z, 0]
    assert g[find_one(g, "SaveImage")]["inputs"]["filename_prefix"] == "x/y"
    assert len([n for n in g.values() if n["class_type"] == "LoadImage"]) == 2  # template loader pruned
    assert IMG["304"]["inputs"]["image"] == "img_00095_.png" and "images.image_1" in IMG["305"]["inputs"]  # base untouched


def test_build_still_no_images():
    g = build_still(IMG, prompt="P", width=64, height=64, image_names=[], seed=1, prefix="p")
    assert not any(k.startswith("images") for k in g[find_one(g, "MiniMaxH3ImageConditioning")]["inputs"])


def test_build_shot_overrides():
    g = build_shot(R2V, prompt="S", frames=9, width=768, height=1344, ref_image_size="max", ref_images=[],
                   ref_audios=[], guides=[], seed=1, prefix="p")
    ri = g[find_one(g, "MiniMaxH3ReferenceToVideo")]["inputs"]
    assert (ri["width"], ri["height"], ri["ref_image_size"]) == (768, 1344, "max")


def test_build_shot_wiring():
    g = build_shot(R2V, prompt="S", frames=175, ref_images=["p0.png", "p1.png", "p2.png"], ref_audios=["v.wav"],
                   guides=[("k0.png", 0), ("m.png", 72), ("k1.png", -1)], seed=11, prefix="pre")
    r = find_one(g, "MiniMaxH3ReferenceToVideo")
    ri = g[r]["inputs"]
    base_ri = R2V[find_one(R2V, "MiniMaxH3ReferenceToVideo")]["inputs"]
    # template values (ResolutionSelector links, 'match') are kept when nothing overrides them
    assert (ri["prompt"], ri["length"]) == ("S", 175)
    assert (ri["width"], ri["height"], ri["ref_image_size"]) == (base_ri["width"], base_ri["height"], base_ri["ref_image_size"])
    for i, n in enumerate(["p0.png", "p1.png", "p2.png"]):
        lid = ri[f"ref_images.ref_image_{i}"][0]
        assert g[lid] == {"class_type": "LoadImage", "inputs": {"image": n}}
    assert g[ri["ref_audios.ref_audio_0"][0]] == {"class_type": "LoadAudio", "inputs": {"audio": "v.wav"}}
    assert not any(k.startswith(("ref_videos", "ref_video_audios")) for k in ri)
    s = find_one(g, "KSampler")
    z = find_one(g, "ConditioningZeroOut")
    guides = [(k, n) for k, n in g.items() if n["class_type"] == "MiniMaxH3AddGuide"]
    assert len(guides) == 3
    prev = [r, 0]
    for want_img, want_idx in (("k0.png", 0), ("m.png", 72), ("k1.png", -1)):
        gid, gn = next((k, n) for k, n in guides if n["inputs"]["positive"] == prev)
        gi = gn["inputs"]
        assert gi["latent"] == [r, 1] and gi["vae"] == ri["vae"] == ["119", 0] and gi["frame_idx"] == want_idx
        assert g[gi["image"][0]]["inputs"]["image"] == want_img
        prev = [gid, 0]
    assert g[s]["inputs"]["positive"] == prev and g[z]["inputs"]["conditioning"] == prev
    assert g[s]["inputs"]["latent_image"] == [r, 1] and g[s]["inputs"]["negative"] == [z, 0]
    assert g[s]["inputs"]["seed"] == 11
    assert g[find_one(g, "SaveVideo")]["inputs"]["filename_prefix"] == "pre"
    assert set(g) >= {"cs1", "cs2"}  # fresh ids


def test_build_shot_no_guides_keeps_chain():
    g = build_shot(R2V, prompt="S", frames=17, ref_images=["a.png"], ref_audios=[], guides=[], seed=1, prefix="p")
    r = find_one(g, "MiniMaxH3ReferenceToVideo")
    assert g[find_one(g, "KSampler")]["inputs"]["positive"] == [r, 0]


def test_ambiguity_raises():
    bad = json.loads(json.dumps(IMG))
    bad["999"] = json.loads(json.dumps(bad["309"]))
    with pytest.raises(GraphError, match="exactly one SaveImage"):
        build_still(bad, prompt="", width=1, height=1, image_names=[], seed=1, prefix="p")
    bad2 = json.loads(json.dumps(R2V))
    bad2["998"] = json.loads(json.dumps(bad2["136"]))
    with pytest.raises(GraphError, match="exactly one MiniMaxH3ReferenceToVideo"):
        build_shot(bad2, prompt="", frames=17, ref_images=[], ref_audios=[], guides=[], seed=1, prefix="p")
    bad3 = json.loads(json.dumps(R2V))
    bad3["997"] = json.loads(json.dumps(bad3["161"]))   # second sampler on the same latent
    with pytest.raises(GraphError, match="KSampler"):
        build_shot(bad3, prompt="", frames=17, ref_images=[], ref_audios=[], guides=[], seed=1, prefix="p")


def test_build_music():
    g = build_music(MUS, caption="C", seconds=34.0, seed=5, prefix="m")
    assert g["404"]["inputs"]["caption"] == "C" and g["404"]["inputs"]["max_duration"] == 34.0
    assert g["405"]["inputs"]["seconds"] == 34.0 and g["409"]["inputs"]["filename_prefix"] == "m"


def test_build_shot_latent_upscale():
    g = build_shot(R2V, prompt="S", frames=17, ref_images=["a.png"], ref_audios=[], guides=[("k.png", 0)],
                   seed=5, prefix="p", upscale={"megapixels": 0.6})
    r = find_one(g, "MiniMaxH3ReferenceToVideo")
    s = [k for k in find_nodes(g, "KSampler") if g[k]["inputs"]["latent_image"] == [r, 1]][0]
    sep = find_one(g, "LTXVSeparateAVLatent")
    up = find_one(g, "MinimaxH3LatentUpscaler3D")
    cat = find_one(g, "LTXVConcatAVLatent")
    k2 = [k for k in find_nodes(g, "KSampler") if k != s][0]
    assert g[sep]["inputs"]["av_latent"] == [s, 0]
    assert g[up]["inputs"]["mode"] == "megapixels" and g[up]["inputs"]["mode.megapixels"] == 0.6
    assert g[cat]["inputs"] == {"video_latent": [up, 0], "audio_latent": [sep, 1]}
    k2i = g[k2]["inputs"]
    assert k2i["latent_image"] == [cat, 0] and k2i["denoise"] == 0.5 and k2i["steps"] == 4
    assert k2i["positive"] == g[s]["inputs"]["positive"] and k2i["model"] == g[s]["inputs"]["model"]
    assert k2i["negative"] == g[s]["inputs"]["negative"] and k2i["seed"] == 5
    assert not find_nodes(g, "VAEDecode")
    dec = find_one(g, "VAEDecodeTiled")
    assert g[dec]["inputs"]["samples"] == [k2, 0]
    assert g[find_one(g, "VAEDecodeAudio")]["inputs"]["samples"] == [k2, 0]
    # only the separator still reads the first sampler's output
    users = [k for k, n in g.items() for v in n["inputs"].values() if v == [s, 0]]
    assert users == [sep]


def test_build_shot_no_upscale_by_default():
    g = build_shot(R2V, prompt="S", frames=17, ref_images=[], ref_audios=[], guides=[], seed=1, prefix="p")
    assert not find_nodes(g, "MinimaxH3LatentUpscaler3D") and len(find_nodes(g, "KSampler")) == 1
