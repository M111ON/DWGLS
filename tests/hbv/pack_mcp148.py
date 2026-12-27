"""Round148: MCP (stdio, read-only) wrapper around pack_index147.

Tools for another model/agent: inspect a confined root without copy-paste.
  pack_index  {include?}            -> skeleton index + token~ summary (md text)
  pack_fetch  {file, symbol?|start?,end?} -> exact slice; refuses secret-flagged files
  pack_scan   {include?}            -> secret scan result (pattern names only)

Read-only by construction: no tool writes files. Root confinement: every path
is resolved and must stay under --root (default: env PACK_INDEX_ROOT, else cwd).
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
         "include": {"type": "array", "items": {"type": "string"}, "description": "optional glob patterns, e.g. [\"*.py\"]"}}}},
    {"name": "pack_fetch",
     "description": "Fetch an exact slice of one file under the root: by symbol (function/class) or line range. Refuses secret-flagged files.",
     "inputSchema": {"type": "object", "required": ["file"], "properties": {
         "file": {"type": "string"},
         "symbol": {"type": "string"},
         "start": {"type": "integer"},
         "end": {"type": "integer"}}}},
    {"name": "pack_scan",
     "description": "Secret scan of the root (pattern names only, values never returned).",
     "inputSchema": {"type": "object", "properties": {
         "include": {"type": "array", "items": {"type": "string"}}}}},
]


class Server:
    def __init__(self, root):
        self.root = os.path.abspath(root)

    def confined(self, rel):
        path = os.path.abspath(os.path.join(self.root, rel))
        if path != self.root and not path.startswith(self.root + os.sep):
            raise ValueError("path escapes root")
        return path

    def tool_index(self, args):
        entries, excluded = P.build_index(self.root, args.get("include") or None)
        full = sum(e["full_tokens_approx"] for e in entries)
        idx = sum(e["index_tokens_approx"] for e in entries)
        head = (f"pack_index: {len(entries)} files, full {full} tok~, index {idx} tok~"
                f" (saving {round(100 * (1 - idx / full), 1) if full else 0}%), excluded {len(excluded)}\n\n")
        return head + P.render_md(entries, excluded, "pack_index")

    def tool_fetch(self, args):
        rel = args["file"]
        path = self.confined(rel)
        if not os.path.exists(path):
            raise ValueError(f"not found: {rel}")
        raw = open(path, "rb").read()
        text = raw.decode("utf-8", errors="replace")
        bad = P.scan_secrets(text)
        if bad:
            raise ValueError(f"refused: secret-flagged file (patterns: {', '.join(bad)})")
        relroot = os.path.relpath(path, self.root).replace(os.sep, "/")
        out = P.fetch_slice(self.root, relroot, symbol=args.get("symbol"),
                            start=args.get("start"), end=args.get("end"))
        return "\n".join(out) + ("\n" if out else "")

    def tool_scan(self, args):
        _entries, excluded = P.build_index(self.root, args.get("include") or None)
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
    ap.add_argument("--root", default=os.environ.get("PACK_INDEX_ROOT", "."))
    args = ap.parse_args(argv)
    if not os.path.isdir(args.root):
        print(f"ERROR: root not a directory: {args.root}", file=sys.stderr)
        return 2
    Server(args.root).serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
