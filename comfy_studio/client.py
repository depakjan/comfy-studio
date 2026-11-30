"""Thin sync client for the ComfyUI HTTP API."""
from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path

import httpx

from . import config


class ComfyError(RuntimeError):
    def __init__(self, msg: str, node_errors: dict | None = None):
        super().__init__(msg)
        self.node_errors = node_errors or {}


class ComfyClient:
    def __init__(self, base_url: str | None = None, client_id: str | None = None):
        self.base = (base_url or config.comfy_url()).rstrip("/")
        self.client_id = client_id or uuid.uuid4().hex
        self._http = httpx.Client(timeout=config.REQUEST_TIMEOUT_S)
        self._object_info: dict | None = None

    def _req(self, method: str, path: str, **kw) -> httpx.Response:
        last: Exception | None = None
        for _ in range(config.RETRIES):
            try:
                return self._http.request(method, self.base + path, **kw)
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                last = e
        raise ComfyError(f"Cannot reach ComfyUI at {self.base} ({last}). Is it running with --listen/port 8188?")

    def _json(self, method: str, path: str, **kw):
        r = self._req(method, path, **kw)
        if r.status_code >= 400:
            raise ComfyError(f"{method} {path} -> HTTP {r.status_code}: {r.text[:300]}")
        return r.json()

    def system_stats(self) -> dict:
        return self._json("GET", "/system_stats")

    def object_info(self, refresh: bool = False) -> dict:
        if self._object_info is None or refresh:
            self._object_info = self._json("GET", "/object_info")
        return self._object_info

    def upload(self, path: str | Path, overwrite: bool = True, name: str | None = None) -> str:
        """Upload an image or audio file to ComfyUI's input folder. Returns the stored name."""
        p = Path(path)
        name = name or p.name
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        r = self._req("POST", "/upload/image", files={"image": (name, p.read_bytes(), mime)},
                      data={"overwrite": "true" if overwrite else "false", "type": "input"})
        if r.status_code >= 400:
            raise ComfyError(f"upload of {p.name} failed: HTTP {r.status_code}: {r.text[:300]}")
        j = r.json()
        sub = j.get("subfolder") or ""
        return f"{sub}/{j['name']}" if sub else j["name"]

    def queue(self, graph: dict) -> str:
        r = self._req("POST", "/prompt", json={"prompt": graph, "client_id": self.client_id})
        if r.status_code == 400:
            try:
                j = r.json()
            except ValueError:
                j = {}
            ne = j.get("node_errors") or {}
            err = j.get("error")
            msg = err.get("message") if isinstance(err, dict) else err
            raise ComfyError(f"ComfyUI rejected the graph: {msg}; node_errors={ne}", ne)
        if r.status_code >= 400:
            raise ComfyError(f"POST /prompt -> HTTP {r.status_code}: {r.text[:300]}")
        return r.json()["prompt_id"]

    def history(self, prompt_id: str) -> dict | None:
        """The history entry for a prompt, or None while ComfyUI has none."""
        j = self._json("GET", f"/history/{prompt_id}")
        return j.get(prompt_id) or None

    def download(self, file: dict, dest: str | Path) -> Path:
        r = self._req("GET", "/view", params={"filename": file["filename"],
                                              "subfolder": file.get("subfolder", ""),
                                              "type": file.get("type", "output")})
        if r.status_code >= 400:
            raise ComfyError(f"GET /view {file} -> HTTP {r.status_code}")
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(r.content)
        return dest

    def interrupt(self) -> None:
        self._req("POST", "/interrupt")

    def queue_state(self) -> dict:
        return self._json("GET", "/queue")

    def queue_position(self, prompt_id: str) -> int | None:
        """0 = running, n = n-th waiting, None = not queued."""
        q = self.queue_state()
        if any(len(x) > 1 and x[1] == prompt_id for x in q.get("queue_running", [])):
            return 0
        for i, x in enumerate(q.get("queue_pending", [])):
            if len(x) > 1 and x[1] == prompt_id:
                return i + 1
        return None


_clients: dict[str, ComfyClient] = {}


def get_client() -> ComfyClient:
    url = config.comfy_url()
    if url not in _clients:
        _clients[url] = ComfyClient(url)
    return _clients[url]
