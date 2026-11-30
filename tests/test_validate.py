import json
from pathlib import Path

from comfy_studio.graph import build_music, build_shot, build_still
from comfy_studio.validate import validate

FIX = Path(__file__).parent / "fixtures"
OI = json.loads((FIX / "object_info.json").read_text())
load = lambda n: json.loads((FIX / n).read_text())


def test_object_info_loads():
    for c in ("CheckpointLoaderSimple", "UNETLoader", "CLIPLoader", "VAELoader", "LoadImage", "LoadAudio", "KSampler",
              "ConditioningZeroOut", "VAEDecode", "SaveImage", "CreateVideo", "SaveVideo", "MiniMaxH3ReferenceToVideo",
              "MiniMaxH3AddGuide", "MiniMaxH3ImageConditioning", "MiniMaxMusic3TextEncode", "EmptyMiniMaxMusic3LatentAudio"):
        assert c in OI


def test_bases_validate_clean():
    assert validate(load("h3_image_base.api.json"), OI) == []
    assert validate(load("h3_r2v_base.api.json"), OI) == []
    assert validate(load("music3_base.api.json"), OI) == []


def test_built_graphs_validate_clean():
    g = build_still(load("h3_image_base.api.json"), prompt="p", width=64, height=64, image_names=["a", "b"], seed=1, prefix="x")
    assert validate(g, OI) == []
    g = build_shot(load("h3_r2v_base.api.json"), prompt="p", frames=17, ref_images=["a"], ref_audios=["b.wav"],
                   guides=[("k", 0), ("k2", -1)], seed=1, prefix="x")
    assert validate(g, OI) == []
    assert validate(build_music(load("music3_base.api.json"), caption="c", seconds=3, seed=1, prefix="m"), OI) == []


def test_node_not_installed():
    g = load("h3_image_base.api.json")
    g["305"]["class_type"] = "MiniMaxH3Nope"
    assert any("MiniMaxH3Nope" in p and "node not installed" in p for p in validate(g, OI))


def test_unknown_input():
    g = load("h3_image_base.api.json")
    g["307"]["inputs"]["bogus"] = 1                       # frontend-only widget value: ignored, like ComfyUI
    assert not any("bogus" in p for p in validate(g, OI))
    g["307"]["inputs"]["bogus_link"] = ["305", 0]          # undeclared link: real problem
    assert any("unknown input 'bogus_link'" in p for p in validate(g, OI))
    g = load("h3_r2v_base.api.json")
    g["136"]["inputs"]["nogroup.x_0"] = ["187", 0]       # autogrow key with unknown group
    assert any("nogroup.x_0" in p for p in validate(g, OI))


def test_missing_link_target():
    g = load("h3_image_base.api.json")
    g["307"]["inputs"]["positive"] = ["12345", 0]
    assert any("links to missing node 12345" in p for p in validate(g, OI))


def test_model_file_missing():
    g = load("h3_image_base.api.json")
    g["303"]["inputs"]["unet_name"] = "not_there.safetensors"
    ps = validate(g, OI)
    assert any("model file missing" in p and "not_there.safetensors" in p for p in ps)
    g["303"]["inputs"]["unet_name"] = "minimax_h3_image.safetensors"
    assert validate(g, OI) == []
