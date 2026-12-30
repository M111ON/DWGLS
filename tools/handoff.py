#!/usr/bin/env python3
"""handoff.py — cross-session / cross-platform session handoff.

Push a session summary to BOTH channels:
  1. cloud-memory worker (remote): POST /mcp memory_remember — server-side
     embedding (Workers AI bge-m3) -> D1 + Vectorize. Searchable from ANY
     platform/client that has the API key (opencode MCP: search_memory).
  2. Obsidian vault (local): obsidian_mem endsession — project-convention
     note under [[Memory/Sessions/...]] on this machine.

Usage:
  python tools/handoff.py --summary "done X, next Y"
  python tools/handoff.py --file handoff.md
  python tools/handoff.py --summary "..." --proj DWGLS-native-fs --vault-only
  python tools/handoff.py --summary "..." --proj DWGLS-native-fs --cloud-only

Env:
  CLOUD_MEMORY_API_KEY — cloud-memory key (defaults to
  I:/tools/cloud-workspace/.cloud_memory_key)
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

WORKER_URL = "https://cloud-memory-worker.aexid03.workers.dev"
DEFAULT_PROJ = "DWGLS-native-fs"
KEY_CANDIDATES = [
    "I:/tools/cloud-workspace/.cloud_memory_key",
    r"C:\Users\Administrator.AVENTADOR\.config\opencode\tools\.env",
]
OBSIDIAN_VENV = "I:/tools/obsidian-memory/.venv/Scripts/python.exe"
OBSIDIAN_PY = "I:/tools/obsidian-memory/obsidian_mem.py"


def load_key():
    k = os.environ.get("CLOUD_MEMORY_API_KEY", "").strip()
    if k:
        return k
    for p in KEY_CANDIDATES:
        if os.path.isfile(p):
            for line in open(p, encoding="utf-8"):
                line = line.strip()
                if line.startswith("CLOUD_MEMORY_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
                if len(line) == 32 and "=" not in line:  # raw key file
                    return line
    raise RuntimeError("CLOUD_MEMORY_API_KEY not found (env or key files)")


def mcp_call(key, name, args):
    body = {"jsonrpc": "2.0", "method": "tools/call", "id": 1,
            "params": {"name": name, "arguments": args}}
    req = urllib.request.Request(f"{WORKER_URL}/mcp",
                                 data=json.dumps(body).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-API-Key", key)
    req.add_header("User-Agent", "Handoff/1.0")
    with urllib.request.urlopen(req, timeout=30) as resp:
        j = json.loads(resp.read())
    err = j.get("error")
    if err:
        raise RuntimeError(f"MCP {name}: {err}")
    content = j.get("result", {}).get("content", [{}])
    return content[0].get("text", "") if content else ""


def push_cloud(key, summary, proj):
    # Vectorize caps chunk ids at 64 bytes and memory_remember builds
    # id = f"{source}/{ts}_{hash16}" (ts=13 + '_' + 16 hex + '/' = 31 bytes),
    # so source must stay well under ~33 bytes.
    slug = proj.lower().replace("-", "")[:12]
    source = f"shf/{slug}/{datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
    out = mcp_call(key, "memory_remember",
                   {"text": summary, "source": source, "api_key": key})
    print(f"[cloud-memory] pushed to '{source}'")
    print(f"               {out.strip()[:300]}")
    return source


def push_obsidian(summary, proj):
    if not (os.path.isfile(OBSIDIAN_VENV) and os.path.isfile(OBSIDIAN_PY)):
        print("[obsidian] skipped: obsidian_mem not found at expected paths")
        return False
    cmd = [OBSIDIAN_VENV, OBSIDIAN_PY, "endsession", summary, "--proj", proj]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        print(f"[obsidian] FAILED rc={r.returncode}: {r.stderr[-400:]}")
        return False
    print(f"[obsidian] note written: {r.stdout.strip()[-300:]}")
    return True


def verify(key, term):
    out = mcp_call(key, "search_memory", {"q": term, "k": 3})
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        print(f"[verify] raw: {out[:300]}")
        return
    hits = data.get("results", [])
    print(f"[verify] search '{term}' -> {len(hits)} hits")
    for h in hits[:3]:
        print(f"         {h.get('score', 0):.3f}  {h.get('source_file')}: {h.get('text', '')[:90]}")


# --- parallel-session claims -------------------------------------------------
# A claim is a row in HANDOFF-CURRENT.md between the markers below. It only
# reserves its own task/area: another agent's claim is NOT a reason to stop.
CLAIM_START = "<!-- claims:start -->"
CLAIM_END = "<!-- claims:end -->"


def default_handoff_path():
    for p in (os.path.join("docs", "HANDOFF-CURRENT.md"), "HANDOFF-CURRENT.md"):
        if os.path.isfile(p):
            return p
    return os.path.join("docs", "HANDOFF-CURRENT.md")


def default_agent():
    a = os.environ.get("AGENT_NAME", "").strip()
    if a:
        return a
    sid = os.environ.get("OPENCODE_SESSION_ID", "") or os.environ.get("OPENBOT_SESSION_ID", "")
    return "opencode-" + (sid[-8:] if sid else "unknown")


def _lock(path, timeout=10.0):
    lock = path + ".lock"
    deadline = time.time() + timeout
    while True:
        try:
            return os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY), lock
        except FileExistsError:
            if time.time() > deadline:
                raise RuntimeError(f"claim lock busy: {lock}")
            time.sleep(0.1)


def _unlock(fd, lock):
    os.close(fd)
    try:
        os.remove(lock)
    except OSError:
        pass


def _expiry(row):
    try:
        t = datetime.fromisoformat(row[1].replace("Z", "+00:00"))
        return t + timedelta(hours=float(row[2]))
    except (ValueError, IndexError):
        return datetime.min.replace(tzinfo=timezone.utc)


def _read_claims(path):
    if not os.path.isfile(path):
        return []
    text = open(path, encoding="utf-8").read()
    if CLAIM_START not in text or CLAIM_END not in text:
        return []
    block = text.split(CLAIM_START, 1)[1].split(CLAIM_END, 1)[0]
    rows = []
    for line in block.splitlines():
        line = line.strip()
        if not line.startswith("|") or set(line) <= set("|-: "):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4 or cells[0].lower() == "agent":
            continue
        rows.append(cells[:4])
    return rows


def _render_claims(rows):
    out = [CLAIM_START,
           "## Session claims (parallel agents) — a claim only blocks its own task",
           "| agent | claimed (UTC) | ttl h | task |",
           "|---|---|---|---|"]
    for r in rows:
        out.append("| " + " | ".join(r) + " |")
    out.append(CLAIM_END)
    return "\n".join(out)


def _write_claims(path, rows):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    text = open(path, encoding="utf-8").read() if os.path.isfile(path) else "# HANDOFF-CURRENT\n"
    block = _render_claims(rows)
    if CLAIM_START in text and CLAIM_END in text:
        text = text.split(CLAIM_START, 1)[0] + block + text.split(CLAIM_END, 1)[1]
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def cmd_claims(path):
    rows = _read_claims(path)
    if not rows:
        print(f"[claims] none ({path})")
        return
    now = datetime.now(timezone.utc)
    for r in rows:
        exp = _expiry(r)
        state = "ACTIVE" if exp > now else "STALE "
        print(f"[claims] {state} {r[0]:28} exp {exp:%Y-%m-%d %H:%M}Z  {r[3]}")


def cmd_claim(path, agent, task, ttl):
    fd, lock = _lock(path)
    try:
        now = datetime.now(timezone.utc)
        keep = []
        for r in _read_claims(path):
            if r[0] == agent:
                continue
            if _expiry(r) > now:
                keep.append(r)
            else:
                print(f"[claims] dropped stale: {r[0]} ({r[3]})")
        keep.append([agent, now.strftime("%Y-%m-%dT%H:%M:%SZ"), f"{ttl:g}", task or "-"])
        _write_claims(path, keep)
    finally:
        _unlock(fd, lock)
    print(f"[claims] claimed by {agent} (ttl {ttl:g}h) in {path}")
    cmd_claims(path)


def cmd_release(path, agent):
    fd, lock = _lock(path)
    try:
        keep = [r for r in _read_claims(path) if r[0] != agent]
        _write_claims(path, keep)
    finally:
        _unlock(fd, lock)
    print(f"[claims] released {agent} in {path}")
    cmd_claims(path)


def main():
    ap = argparse.ArgumentParser(description="cross-session/cross-platform handoff")
    ap.add_argument("--summary", default="", help="handoff summary text")
    ap.add_argument("--file", default=None, help="read summary from file")
    ap.add_argument("--proj", default=DEFAULT_PROJ)
    ap.add_argument("--cloud-only", action="store_true")
    ap.add_argument("--vault-only", action="store_true")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--claim", action="store_true", help="claim this workspace in HANDOFF-CURRENT.md")
    ap.add_argument("--release", action="store_true", help="release your claim")
    ap.add_argument("--claims", action="store_true", help="show active/stale claims")
    ap.add_argument("--handoff", default=None, help="HANDOFF-CURRENT.md path (default: docs/HANDOFF-CURRENT.md)")
    ap.add_argument("--agent", default=None, help="agent name (default: env AGENT_NAME or opencode-<session tail>)")
    ap.add_argument("--task", default="", help="one-line task for the claim")
    ap.add_argument("--ttl", type=float, default=6.0, help="claim lifetime in hours (default 6)")
    args = ap.parse_args()

    if args.claim or args.release or args.claims:
        path = args.handoff or default_handoff_path()
        if args.claims:
            cmd_claims(path)
            return
        agent = args.agent or default_agent()
        if args.release:
            cmd_release(path, agent)
        else:
            cmd_claim(path, agent, args.task, args.ttl)
        return

    summary = args.summary
    if args.file:
        summary = open(args.file, encoding="utf-8").read().strip()
    if not summary.strip():
        ap.error("need --summary or --file")

    key = load_key()
    if not args.vault_only:
        push_cloud(key, summary, args.proj)
    if not args.cloud_only:
        push_obsidian(summary, args.proj)

    if not args.no_verify and not args.vault_only:
        term = summary.strip().splitlines()[0][:60].strip() or "handoff"
        verify(key, term)
    print("[done]")


if __name__ == "__main__":
    main()