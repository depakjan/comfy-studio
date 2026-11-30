"""Validate an API graph against /object_info before queueing."""
from __future__ import annotations

from .graph import is_link

_MODEL_SUFFIX = "_name"


def _combo_options(spec):
    if not isinstance(spec, (list, tuple)) or not spec:
        return None
    first = spec[0]
    if isinstance(first, list):
        return first
    if first == "COMBO" and len(spec) > 1 and isinstance(spec[1], dict):
        return spec[1].get("options")
    return None


def validate(graph: dict, object_info: dict) -> list[str]:
    problems: list[str] = []
    for nid, node in graph.items():
        cls = node.get("class_type")
        info = object_info.get(cls)
        if info is None:
            problems.append(f"node {nid}: {cls}: node not installed")
            continue
        inp = info.get("input", {})
        specs = {**(inp.get("optional") or {}), **(inp.get("required") or {})}
        for key, val in node.get("inputs", {}).items():
            group = key.split(".", 1)[0]
            if key not in specs and not ("." in key and group in specs):
                # ComfyUI ignores undeclared literal values (frontend-only widgets such as
                # PixaromaFreeVram's FreeVramState); only an undeclared link is a real problem.
                if is_link(val):
                    problems.append(f"node {nid} ({cls}): unknown input '{key}'")
                continue
            if is_link(val):
                if val[0] not in graph:
                    problems.append(f"node {nid} ({cls}).{key}: links to missing node {val[0]}")
                continue
            if key.endswith(_MODEL_SUFFIX):
                opts = _combo_options(specs.get(key))
                if opts and val not in opts:
                    problems.append(f"node {nid} ({cls}).{key}: model file missing: '{val}' "
                                    f"(installed: {', '.join(map(str, opts[:5]))}{'...' if len(opts) > 5 else ''})")
    return problems
