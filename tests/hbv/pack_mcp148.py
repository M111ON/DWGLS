"""Round148: MCP (stdio, read-only) wrapper around pack_index147.

Tools for another model/agent: inspect a confined root without copy-paste.
  pack_index  {include?}            -> skeleton index + token~ summary (md text)
  pack_fetch  {file, symbol?|start?,end?} -> exact slice; refuses secret-flagged files
  pack_scan   {include?}            -> secret scan result (pattern names only)

Read-only by construction: no tool writes files. Root confinement: every path
is resolved and must stay under the selected root. Roots: --root may repeat
(allowlist); a tool call may select one allowed root via its optional "root"
argument. With no --root, auto-detect: env PACK_INDEX_ROOT, else walk up from
cwd/script-dir to a .git or WORKSTATE.md marker, else cwd.
Minimal stdio JSON-RPC MCP implementation (protocol 2024-11-05), no SDK needed.

Register example (mcpServers):
  {"pack-index": {"command": "python", "args": ["<abs path>/pack_mcp148.py", "--root", "<abs root>"]}}
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pack_index147 as P

PROTOCOL = "2024-11-05"

TOOLS = [
    {"name": "pack_index",
     "description": "Skeleton index of a confined folder (signatures/headings/keys, token~ counts). Read this first, fetch only what you need.",
     "inputSchema": {"type": "object", "properties": {
         "root": {"type": "string", "description": "optional allowed root to index (default root if omitted)"},
         "include": {"type": "array", "items": {"type": "string"}, "description": "optional glob patterns, e.g. [\"*.py\"]"}}}},
    {"name": "pack_fetch",
     "description": "Fetch an exact slice of one file under the root: by symbol (function/class) or line range. Refuses secret-flagged files.",
     "inputSchema": {"type": "object", "required": ["file"], "properties": {
         "root": {"type": "string", "description": "optional allowed root (default root if omitted)"},
         "file": {"type": "string"},
         "symbol": {"type": "string"},
         "start": {"type": "integer"},
         "end": {"type": "integer"}}}},
    {"name": "pack_scan",
     "description": "Secret scan of the root (pattern names only, values never returned).",
     "inputSchema": {"type": "object", "properties": {
         "root": {"type": "string", "description": "optional allowed root (default root if omitted)"},
         "include": {"type": "array", "items": {"type": "string"}}}}},
]


def auto_detect_root():
    env = os.environ.get("PACK_INDEX_ROOT")
    if env:
        return os.path.abspath(env)
    starts = [os.getcwd(), os.path.dirname(os.path.abspath(__file__))]
    for start in starts:
        cur = os.path.abspath(start)
        while True:
            if os.path.exists(os.path.join(cur, ".git")) or os.path.exists(os.path.join(cur, "WORKSTATE.md")):
                return cur
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    return os.path.abspath(os.getcwd())


class Server:
    def __init__(self, roots):
        if isinstance(roots, (str, os.PathLike)):
            roots = [roots]
        self.roots = [os.path.abspath(r) for r in roots]
        self.root = self.roots[0]

    def resolve_root(self, requested=None):
        if not requested:
            return self.root
        req = os.path.abspath(requested)
        for allowed in self.roots:
            if req == allowed or req.startswith(allowed + os.sep):
                return req
        raise ValueError(f"root not in allowlist: {requested} (allowed: {', '.join(self.roots)})")

    def confined(self, rel, root=None):
        root = root or self.root
        path = os.path.abspath(os.path.join(root, rel))
        if path != root and not path.startswith(root + os.sep):
            raise ValueError("path escapes root")
        return path

    def tool_index(self, args):
        root = self.resolve_root(args.get("root"))
        entries, excluded = P.build_index(root, args.get("include") or None)
        full = sum(e["full_tokens_approx"] for e in entries)
        idx = sum(e["index_tokens_approx"] for e in entries)
        head = (f"pack_index: {len(entries)} files, full {full} tok~, index {idx} tok~"
                f" (saving {round(100 * (1 - idx / full), 1) if full else 0}%), excluded {len(excluded)}\n\n")
        return head + P.render_md(entries, excluded, "pack_index")

    def tool_fetch(self, args):
        root = self.resolve_root(args.get("root"))
        rel = args["file"]
        path = self.confined(rel, root)
        if not os.path.exists(path):
            raise ValueError(f"not found: {rel}")
        raw = open(path, "rb").read()
        text = raw.decode("utf-8", errors="replace")
        bad = P.scan_secrets(text)
        if bad:
            raise ValueError(f"refused: secret-flagged file (patterns: {', '.join(bad)})")
        relroot = os.path.relpath(path, root).replace(os.sep, "/")
        out = P.fetch_slice(root, relroot, symbol=args.get("symbol"),
                            start=args.get("start"), end=args.get("end"))
        return "\n".join(out) + ("\n" if out else "")

    def tool_scan(self, args):
        root = self.resolve_root(args.get("root"))
        _entries, excluded = P.build_index(root, args.get("include") or None)
        return json.dumps({"excluded": excluded}, indent=1)

    def handle(self, msg):
        method = msg.get("method", "")
        mid = msg.get("id")
        params = msg.get("params") or {}
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "pack-index", "version": "1.0"}}}
        if method.startswith("notifications/"):
            return None
        if method == "ping":
            return {"jsonrpc": "2.0", "id": mid, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            name = params.get("name", "")
            args = params.get("arguments") or {}
            try:
                if name == "pack_index":
                    text = self.tool_index(args)
                elif name == "pack_fetch":
                    text = self.tool_fetch(args)
                elif name == "pack_scan":
                    text = self.tool_scan(args)
                else:
                    raise ValueError(f"unknown tool {name}")
                return {"jsonrpc": "2.0", "id": mid, "result": {
                    "content": [{"type": "text", "text": text}], "isError": False}}
            except Exception as e:
                return {"jsonrpc": "2.0", "id": mid, "result": {
                    "content": [{"type": "text", "text": f"ERROR: {e}"}], "isError": True}}
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}

    def serve(self, fin=None, fout=None):
        fin = fin or sys.stdin
        fout = fout or sys.stdout
        for line in fin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except Exception:
                continue
            resp = self.handle(msg)
            if resp is not None:
                fout.write(json.dumps(resp) + "\n")
                fout.flush()


def main(argv=None):
    ap = argparse.ArgumentParser(description="pack-index MCP server (read-only, stdio)")
    ap.add_argument("--root", action="append", default=None,
                    help="allowed root (repeatable); default root is the first. Omit to auto-detect.")
    args = ap.parse_args(argv)
    roots = args.root or [auto_detect_root()]
    for r in roots:
        if not os.path.isdir(r):
            print(f"ERROR: root not a directory: {r}", file=sys.stderr)
            return 2
    Server(roots).serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
