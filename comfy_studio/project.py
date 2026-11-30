"""A /video-script project: prompts.json (v3) + render/state.json."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from . import config

STATUSES = ("todo", "queued", "candidates", "approved", "done", "failed")


class ProjectError(RuntimeError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def norm_key(key: str | int) -> str:
    """'3', 'shot3', 'shot_3', 'S3' -> 'shot3'; other ids unchanged."""
    k = str(key).strip()
    m = re.fullmatch(r"(?:shot|s)?[_ ]?(\d+)", k, re.I)
    return f"shot{int(m.group(1))}" if m else k


class Project:
    def __init__(self, slug: str, root: Path | None = None):
        self.slug = slug
        self.root = Path(root) if root else config.printdrip_root()
        self.dir = self.root / "video-scripts" / slug
        pj = self.dir / "prompts.json"
        if not pj.exists():
            raise ProjectError(f"{pj} not found. Run /video-script first (prompts.json v3).")
        self.data = json.loads(pj.read_text(encoding="utf-8"))
        self.refs = {r["id"]: r for r in self.data.get("references", [])}
        self.keyframes = {k["id"]: k for k in self.data.get("keyframes", [])}
        self.shots = {int(s["shot"]): s for s in self.data.get("shots", [])}
        self.render_dir = self.dir / "render"
        self.state_path = self.render_dir / "state.json"
        self.state = self._load_state()

    # ---- state ----
    def _load_state(self) -> dict:
        if self.state_path.exists():
            st = json.loads(self.state_path.read_text(encoding="utf-8"))
        else:
            st = {"slug": self.slug, "base_seed": 1000, "assets": {}}
        st.setdefault("assets", {})
        return st

    def save(self) -> None:
        self.render_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        os.replace(tmp, self.state_path)

    @property
    def base_seed(self) -> int:
        return int(self.state.get("base_seed", 1000))

    def kind_of(self, key: str) -> str:
        if key in self.refs:
            return "ref"
        if key in self.keyframes:
            return "keyframe"
        if re.fullmatch(r"shot\d+", key) and int(key[4:]) in self.shots:
            return "shot"
        if key in ("voiceover", "music", "final"):
            return key
        raise ProjectError(f"Unknown asset '{key}'. Use project_status to list ids.")

    def asset(self, key: str) -> dict:
        key = norm_key(key)
        kind = self.kind_of(key)
        a = self.state["assets"].get(key)
        if a is None:
            a = {"kind": kind, "status": "todo", "candidates": [], "chosen": None, "prompt_ids": [],
                 "seed": None, "error": None, "updated": now()}
            self.state["assets"][key] = a
        return a

    def update(self, key: str, **kw) -> dict:
        a = self.asset(key)
        a.update(kw)
        a["updated"] = now()
        self.save()
        return a

    # ---- files ----
    def path(self, rel: str) -> Path:
        return self.dir / rel

    def target_file(self, key: str) -> Path:
        key = norm_key(key)
        kind = self.kind_of(key)
        if kind == "ref":
            return self.path(self.refs[key]["file"])
        if kind == "keyframe":
            return self.path(self.keyframes[key]["file"])
        if kind == "shot":
            return self.render_dir / "shots" / f"shot_{int(key[4:])}.mp4"
        if kind == "final":
            return self.render_dir / f"final_{self.slug}.mp4"
        raise ProjectError(f"{key} has no single target file")

    def upload_name(self, rel_or_path: str | Path) -> str:
        return f"{self.slug}__{Path(rel_or_path).name}"

    # ---- readiness ----
    def still_spec(self, sid: str) -> dict:
        if sid in self.refs:
            return self.refs[sid]
        if sid in self.keyframes:
            return self.keyframes[sid]
        raise ProjectError(f"'{sid}' is neither a reference nor a keyframe id")

    def usable(self, sid: str) -> bool:
        """A picture a later job may use: owner's file, or a generated still that is approved."""
        spec = self.still_spec(sid)
        if not self.path(spec["file"]).exists():
            return False
        if sid in self.refs and spec.get("have"):
            return True
        return self.state["assets"].get(sid, {}).get("status") in ("approved", "done")

    def _why(self, sid: str) -> str:
        spec = self.still_spec(sid)
        if sid in self.refs and spec.get("have") and not self.path(spec["file"]).exists():
            return f"{sid} (file missing: {spec['file']})"
        return f"{sid} (not approved)"

    def blockers(self, key: str, mid_guides: str = "auto") -> list[str]:
        key = norm_key(key)
        kind = self.kind_of(key)
        out: list[str] = []
        if kind in ("ref", "keyframe"):
            for i in self.still_spec(key).get("images", []):
                if not self.usable(i):
                    out.append(self._why(i))
        elif kind == "shot":
            sh = self.shots[int(key[4:])]
            for p in sh.get("pictures", []):
                rid = p.get("ref")
                if rid in self.refs or rid in self.keyframes:
                    if not self.usable(rid):
                        out.append(self._why(rid))
                elif not self.path(p["file"]).exists():
                    out.append(f"{p['file']} (file missing)")
            for g in sh.get("guides", []):
                kid = g["keyframe"]
                if g.get("optional"):
                    if mid_guides == "on" and not self.usable(kid):
                        out.append(self._why(kid))
                elif not self.usable(kid):
                    out.append(self._why(kid))
            for a in sh.get("audio_refs", []):
                if not self.path(a["file"]).exists():
                    out.append(f"{a['file']} (file missing)")
        elif kind == "final":
            for n in sorted(self.shots):
                if not self.shot_file(n).exists():
                    out.append(f"shot{n} (no approved video)")
        return out

    def shot_file(self, n: int) -> Path:
        up = self.render_dir / "upscaled" / f"shot_{n}.mp4"
        return up if up.exists() else self.render_dir / "shots" / f"shot_{n}.mp4"

    # ---- report ----
    def rows(self) -> list[dict]:
        keys = [r for r, s in self.refs.items() if not s.get("have")]
        keys += list(self.keyframes)
        keys += [f"shot{n}" for n in sorted(self.shots)]
        keys += ["voiceover", "music", "final"]
        rows = []
        for k in keys:
            a = self.asset(k)
            blocked = self.blockers(k) if a["status"] == "todo" and a["kind"] in ("ref", "keyframe", "shot") else []
            rows.append({"id": k, "kind": a["kind"], "status": "blocked" if blocked else a["status"],
                         "blocked_by": blocked, "chosen": a.get("chosen"),
                         "candidates": len(a.get("candidates", [])), "error": a.get("error")})
        return rows

    def status_text(self) -> str:
        lines = [f"{self.slug}  base_seed={self.base_seed}  dir={self.dir}"]
        lines.append(f"{'id':<22}{'kind':<10}{'status':<12}notes")
        for r in self.rows():
            note = ""
            if r["blocked_by"]:
                note = "blocked by " + ", ".join(r["blocked_by"])
            elif r["candidates"] and r["status"] == "candidates":
                note = f"{r['candidates']} candidate(s) - approve one"
            elif r["chosen"] is not None:
                note = f"seed {r['chosen']}"
            if r["error"]:
                note += f" ERROR: {r['error']}"
            lines.append(f"{r['id']:<22}{r['kind']:<10}{r['status']:<12}{note}")
        return "\n".join(lines)
