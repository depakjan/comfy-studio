"""CLI: python -m comfy_studio <tool> [args] [--name value] [--fake-tts]"""
from __future__ import annotations

import inspect
import os
import sys
import typing


def _conv(raw: str, ann):
    ann = str(ann)
    if "bool" in ann:
        return raw.lower() in ("1", "true", "yes", "on")
    if "int" in ann and "str" not in ann:
        return int(raw)
    if "float" in ann:
        return float(raw)
    return raw


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--fake-tts" in argv:
        argv.remove("--fake-tts")
        os.environ["COMFY_FAKE_TTS"] = "1"
    from . import server
    tools = {f.__name__: f for f in server.TOOLS}
    if not argv or argv[0] in ("-h", "--help") or argv[0] not in tools:
        print("usage: python -m comfy_studio <tool> [args] [--fake-tts]\n")
        for n, f in tools.items():
            print(f"  {n}{inspect.signature(f)}\n      {(f.__doc__ or '').strip().splitlines()[0] if f.__doc__ else ''}")
        return 0 if not argv or argv[0] in ("-h", "--help") else 2
    fn = tools[argv[0]]
    params = list(inspect.signature(fn).parameters.values())
    hints = typing.get_type_hints(fn)
    pos, kw, it = [], {}, iter(argv[1:])
    for a in it:
        if a.startswith("--"):
            kw[a[2:].replace("-", "_")] = next(it, "")
        else:
            pos.append(a)
    args = {}
    for prm, raw in zip(params, pos):
        args[prm.name] = _conv(raw, hints.get(prm.name, str))
    for k, raw in kw.items():
        if k not in {p.name for p in params}:
            print(f"unknown option --{k}", file=sys.stderr)
            return 2
        args[k] = _conv(raw, hints.get(k, str))
    try:
        print(fn(**args))
    except Exception as e:  # keep CLI errors short and actionable
        print(f"ERROR ({type(e).__name__}): {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
