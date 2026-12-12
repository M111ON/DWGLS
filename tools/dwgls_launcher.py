#!/usr/bin/env python3
"""dwgls_launcher.py - the thin control plane for the DWGLS engine.

Pattern ported from I:/FGLS_new/fgls_launcher.py (owner's own, kept simple):
one HTML page + a stdlib HTTP server that spawns the engine and proxies chat.
Here the engine is `build/tesspack_server.exe` (OpenAI-compatible HTTP served
straight from a .tesspack) instead of llama-server.

Usage: python tools/dwgls_launcher.py [--port 8099]
Then open http://localhost:8099

Endpoints: GET /api/packs /api/status /api/log   POST /api/start /api/stop /api/chat
"""
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ENGINE = ROOT / "build" / "tesspack_server.exe"
LAUNCH_PORT = 8099
if "--port" in sys.argv:
    LAUNCH_PORT = int(sys.argv[sys.argv.index("--port") + 1])

PACK_DIRS = [Path("I:/model"), Path("F:/model"), ROOT / "models", HERE / "models"]
LOG_FILE = ROOT / "build" / "launcher_engine.log"

state = {"proc": None, "pack": None, "port": None, "started_at": None, "ngl": None, "ctx": None}
lock = threading.Lock()


def scan_packs():
    out = []
    for d in PACK_DIRS:
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.tesspack")):
            try:
                out.append({"path": str(f), "name": f.name,
                            "mb": round(f.stat().st_size / 1048576, 1), "src": str(d)})
            except OSError:
                pass
    return out


def port_open(port, timeout=0.3):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def engine_post(port, path, payload, timeout=300):
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return True, r.read().decode("utf-8", "replace")
    except Exception as e:
        return False, str(e)


def start_engine(pack, ngl=99, ctx=4096, batch=512, port=8080):
    with lock:
        if state["proc"] and state["proc"].poll() is None:
            return {"ok": False, "error": "already running - stop first"}
        if not ENGINE.is_file():
            return {"ok": False, "error": f"engine not built: {ENGINE}"}
        if not Path(pack).is_file():
            return {"ok": False, "error": f"pack not found: {pack}"}
        if port_open(port):
            return {"ok": False, "error": f"port {port} already in use"}
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        logf = open(LOG_FILE, "w")
        env = dict(os.environ)
        env["TESS_NGPU"] = str(ngl)
        env["TESS_CTX"] = str(ctx)
        env["TESS_BATCH"] = str(batch)
        proc = subprocess.Popen([str(ENGINE), pack, str(port)], cwd=str(ROOT),
                                stdout=logf, stderr=subprocess.STDOUT, env=env)
        state.update({"proc": proc, "pack": pack, "port": port,
                      "started_at": time.time(), "ngl": ngl, "ctx": ctx})
    for _ in range(180):
        time.sleep(1)
        if state["proc"].poll() is not None:
            tail = ""
            try:
                tail = LOG_FILE.read_text(errors="replace")[-500:]
            except OSError:
                pass
            with lock:
                state.update({"proc": None, "pack": None, "port": None, "started_at": None})
            return {"ok": False, "error": "engine exited early", "log": tail}
        if port_open(port):
            return {"ok": True, "pack": pack, "port": port, "ui": f"http://127.0.0.1:{port}"}
    return {"ok": True, "pack": pack, "port": port, "warn": "started but port not open yet",
            "ui": f"http://127.0.0.1:{port}"}


def stop_engine():
    with lock:
        proc = state["proc"]
        if not proc or proc.poll() is not None:
            state.update({"proc": None, "pack": None, "port": None, "started_at": None})
            return {"ok": True, "message": "already stopped"}
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        state.update({"proc": None, "pack": None, "port": None, "started_at": None})
        return {"ok": True, "message": "stopped"}


def status():
    with lock:
        running = state["proc"] is not None and state["proc"].poll() is None
        s = {"running": running, "pack": state["pack"], "port": state["port"],
             "ngl": state["ngl"], "ctx": state["ctx"], "launcher_port": LAUNCH_PORT,
             "engine": str(ENGINE) if ENGINE.is_file() else None}
        if running:
            s["uptime_s"] = round(time.time() - state["started_at"], 1)
            s["ui"] = f"http://127.0.0.1:{state['port']}"
            s["ready"] = port_open(state["port"])
    return s


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(HERE), **kw)

    def log_message(self, *a):
        pass

    def _json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return {}
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, OSError):
            return {}

    def do_GET(self):
        p = urlparse(self.path)
        if p.path in ("/", ""):
            self.path = "/dwgls_launcher.html"
            return super().do_GET()
        if p.path == "/api/packs":
            return self._json({"ok": True, "packs": scan_packs()})
        if p.path == "/api/status":
            return self._json({"ok": True, **status()})
        if p.path == "/api/log":
            qs = parse_qs(p.query)
            n = int(qs.get("n", ["80"])[0])
            try:
                lines = LOG_FILE.read_text(errors="replace").splitlines()[-n:]
            except OSError:
                lines = ["(no log yet)"]
            return self._json({"ok": True, "lines": lines})
        return super().do_GET()

    def do_POST(self):
        p = urlparse(self.path).path
        if p == "/api/start":
            a = self._body()
            if not a.get("pack"):
                return self._json({"ok": False, "error": "missing pack"})
            return self._json(start_engine(a["pack"], int(a.get("ngl", 99)),
                                          int(a.get("ctx", 4096)),
                                          int(a.get("batch", 512)),
                                          int(a.get("port", 8080))))
        if p == "/api/stop":
            return self._json(stop_engine())
        if p == "/api/chat":
            s = status()
            if not s["running"]:
                return self._json({"ok": False, "error": "engine not running - press Start"})
            a = self._body()
            payload = {"messages": a.get("messages", []),
                       "max_tokens": int(a.get("max_tokens", 500)),
                       "temperature": float(a.get("temperature", 0.7)),
                       "stream": False}
            ok, body = engine_post(s["port"], "/v1/chat/completions", payload)
            if not ok:
                return self._json({"ok": False, "error": body})
            try:
                return self._json({"ok": True, "data": json.loads(body)})
            except ValueError:
                return self._json({"ok": False, "error": body})
        return self._json({"error": "unknown endpoint"}, 404)


if __name__ == "__main__":
    print(f"DWGLS Launcher at http://localhost:{LAUNCH_PORT}")
    print(f"  engine: {ENGINE if ENGINE.is_file() else 'NOT BUILT'}")
    print(f"  packs : {len(scan_packs())} tesspack found")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", LAUNCH_PORT), Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        stop_engine()
        srv.shutdown()
