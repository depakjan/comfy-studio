"""A fake ComfyUI (http.server in a thread) good enough for comfy_studio's client and flow tests."""
from __future__ import annotations

import io
import json
import re
import subprocess
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image

FIX = Path(__file__).parent / "fixtures"


class FakeComfy:
    def __init__(self):
        self.object_info = json.loads((FIX / "object_info.json").read_text())
        self.uploads: dict[str, bytes] = {}
        self.prompts: dict[str, dict] = {}      # prompt_id -> graph
        self.history: dict[str, dict] = {}
        self.queue_ids: list[str] = []          # still "pending"
        self.polls: dict[str, int] = {}
        self.pending_polls = 0                  # history stays empty for N polls per job
        self.fail_next = False
        self.interrupted = 0
        self.tmp = Path(tempfile.mkdtemp(prefix="fakecomfy_"))
        self._video_cache: dict[int, bytes] = {}
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # quiet
                pass

            def _send(self, code, body: bytes, ctype="application/json"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _json(self, code, obj):
                self._send(code, json.dumps(obj).encode())

            def do_GET(self):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                if u.path == "/system_stats":
                    return self._json(200, {"system": {"comfyui_version": "fake"}, "devices": [
                        {"name": "Fake GPU", "vram_total": 24 * 2**30, "vram_free": 20 * 2**30}]})
                if u.path == "/object_info":
                    return self._json(200, outer.object_info)
                if u.path == "/queue":
                    return self._json(200, {"queue_running": [], "queue_pending": [
                        [i, pid, {}, {}, []] for i, pid in enumerate(outer.queue_ids)]})
                m = re.fullmatch(r"/history/(.+)", u.path)
                if m:
                    pid = m.group(1)
                    outer.polls[pid] = outer.polls.get(pid, 0) + 1
                    if pid in outer.queue_ids and outer.polls[pid] > outer.pending_polls:
                        outer.queue_ids.remove(pid)
                    return self._json(200, {pid: outer.history[pid]} if pid in outer.history and pid not in outer.queue_ids else {})
                if u.path == "/view":
                    f = outer.tmp / q["filename"][0]
                    if not f.exists():
                        return self._send(404, b"nope", "text/plain")
                    return self._send(200, f.read_bytes(), "application/octet-stream")
                self._send(404, b"{}")

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(n)
                if self.path == "/upload/image":
                    m = re.search(rb'name="image"; filename="([^"]+)"\r\n(?:[^\r\n]+\r\n)*\r\n', body, re.S)
                    if not m:
                        return self._json(400, {"error": "no image field"})
                    name = m.group(1).decode()
                    start = m.end()
                    end = body.rfind(b"\r\n--")
                    outer.uploads[name] = body[start:end]
                    return self._json(200, {"name": name, "subfolder": "", "type": "input"})
                if self.path == "/prompt":
                    j = json.loads(body)
                    bad = {nid: {"errors": [{"message": f"Cannot execute because node {n_['class_type']} does not exist."}]}
                           for nid, n_ in j["prompt"].items() if n_["class_type"] not in outer.object_info}
                    if bad:
                        return self._json(400, {"error": {"type": "invalid_prompt", "message": "Prompt outputs failed validation"},
                                                "node_errors": bad})
                    pid = uuid.uuid4().hex
                    outer._run(pid, j["prompt"])
                    return self._json(200, {"prompt_id": pid, "number": len(outer.prompts), "node_errors": {}})
                if self.path == "/interrupt":
                    outer.interrupted += 1
                    return self._json(200, {})
                self._send(404, b"{}")

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    # ---- job simulation ----
    def _video(self, frames: int) -> bytes:
        if frames not in self._video_cache:
            out = self.tmp / f"v{frames}.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size=96x168:rate=24",
                            "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000", "-af", "volume=0.05",
                            "-frames:v", str(frames), "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", str(out)], check=True)
            self._video_cache[frames] = out.read_bytes()
        return self._video_cache[frames]

    def _run(self, pid: str, graph: dict):
        self.prompts[pid] = graph
        if self.pending_polls:
            self.queue_ids.append(pid)
        if self.fail_next:
            self.fail_next = False
            self.history[pid] = {"status": {"status_str": "error", "completed": False, "messages": [
                ["execution_error", {"node_type": "KSampler", "exception_message": "CUDA out of memory"}]]}, "outputs": {}}
            return
        outputs = {}
        for nid, n in graph.items():
            cls = n["class_type"]
            seed = next((x["inputs"].get("seed") for x in graph.values() if x["class_type"] == "KSampler"), 0)
            if cls == "SaveImage":
                fn = f"img_{pid[:6]}.png"
                buf = io.BytesIO()
                Image.new("RGB", (64, 96), ((seed * 37) % 256, (seed * 91) % 256, 120)).save(buf, "PNG")
                (self.tmp / fn).write_bytes(buf.getvalue())
                outputs[nid] = {"images": [{"filename": fn, "subfolder": "", "type": "output"}]}
            elif cls == "SaveVideo":
                fn = f"vid_{pid[:6]}.mp4"
                frames = next((x["inputs"]["length"] for x in graph.values()
                               if x["class_type"] == "MiniMaxH3ReferenceToVideo"), 9)
                (self.tmp / fn).write_bytes(self._video(int(frames)))
                outputs[nid] = {"images": [{"filename": fn, "subfolder": "", "type": "output"}], "animated": [True]}
            elif cls == "SaveAudio":
                fn = f"aud_{pid[:6]}.mp3"
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=330:duration=40",
                                str(self.tmp / fn)], check=True)
                outputs[nid] = {"audio": [{"filename": fn, "subfolder": "", "type": "output"}]}
        self.history[pid] = {"status": {"status_str": "success", "completed": True, "messages": []}, "outputs": outputs}
