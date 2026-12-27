"""Round147: our own pack/index tool, borrowing the good parts of Repomix.

Kept from the Repomix trial (round146): (1) a compressed skeleton overview
instead of full file dumps, (2) token counting next to every artifact,
(3) secret scanning before anything is packed/shared.
Fixed vs Repomix: its secret filter missed an AWS-shaped example key
(AKIA + 16 chars) in our trial, so that pattern is explicit here; a hit
excludes the whole file and only the pattern name is reported, never the value.

Modes:
  index  --root DIR [--include glob ...] [--out-md f] [--out-html f] [--json f]
         Build the skeleton index: Python signatures (ast), Markdown headings,
         C prototypes, JSON keys, ZONES lines. Full bodies are NOT included;
         fetch pulls them on demand. This is the frame_seek-through-hyperlink
         idea: read the small index first, fetch only the part you need.
  fetch  --root DIR --file rel.py [--symbol name | --start N --end M]
         Print the exact slice from the original file (byte-identical lines).
  scan   --root DIR [--include glob ...]
         Secret scan only; exits 2 if any file is flagged.

Token numbers are approximations (chars/4, same rule as earlier rounds);
they are for comparing index-vs-full within this tool, not exact tokenizer counts.
"""
import argparse
import ast
import fnmatch
import html as htmlmod
import json
import os
import re
import sys

SECRET_PATTERNS = [
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("aws-secret", re.compile(r"(?i)aws(.{0,20})?(secret|access[_-]?key)\s*[:=]\s*['\"][A-Za-z0-9/+=]{20,}['\"]")),
    ("github-token", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("openai-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("generic-credential", re.compile(r"(?i)\b(api[_-]?key|auth[_-]?token|access[_-]?token|password|passwd|secret)\b\s*[:=]\s*['\"][^'\"]{8,}['\"]")),
]
TEXT_EXT = {".py", ".md", ".txt", ".html", ".c", ".h", ".json", ".csv", ".rst"}
SKIP_DIRS = {".git", "__pycache__", "node_modules"}


def approx_tokens(text):
    return (len(text) + 3) // 4


def scan_secrets(text):
    hits = []
    for name, pat in SECRET_PATTERNS:
        if pat.search(text):
            hits.append(name)
    return hits


def py_skeleton(text, name):
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return [f"(unparseable python: {e})"]
    out = []
    doc = ast.get_docstring(tree)
    if doc:
        out.append(f'module: "{doc.splitlines()[0][:100]}"')
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = ", ".join(a.arg for a in node.args.args)
            out.append(f"L{node.lineno} def {node.name}({args})")
        elif isinstance(node, ast.ClassDef):
            out.append(f"L{node.lineno} class {node.name}")
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append(f"  L{sub.lineno} def {sub.name}")
    return out


def md_skeleton(lines):
    out = [ln.rstrip()[:120] for ln in lines if ln.startswith("#")]
    return out or ["(no headings)"]


C_SIG = re.compile(r"^(?:static\s+|inline\s+)?(?:[A-Za-z_][\w\s\*]*?)\b([A-Za-z_]\w*)\s*\([^;{]*\)\s*\{?")


def c_skeleton(lines):
    out = []
    for i, ln in enumerate(lines, 1):
        s = ln.rstrip()
        if s.startswith("#include"):
            out.append(f"L{i} {s[:100]}")
            continue
        m = C_SIG.match(s)
        if m and not s.lstrip().startswith("//") and ("(" in s) and len(s) < 160:
            out.append(f"L{i} {m.group(1)}()")
    return out or ["(no signatures found)"]


def skeleton_for(path, rel):
    ext = os.path.splitext(rel)[1].lower()
    raw = open(path, "rb").read()
    if ext not in TEXT_EXT:
        return [f"(binary, {len(raw):,} B - fetch none; see file)"], raw, None
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    if ext == ".py":
        sk = py_skeleton(text, rel)
    elif ext in (".md", ".html", ".rst"):
        sk = md_skeleton(lines)
    elif ext in (".c", ".h"):
        sk = c_skeleton(lines)
    elif ext == ".json":
        try:
            keys = list(json.loads(text).keys())
            sk = [f"json keys: {', '.join(keys[:20])}"]
        except Exception:
            sk = [f"first line: {lines[0][:100] if lines else ''}"]
    elif lines and lines[0].startswith("ZONES "):
        sk = [f"ZONES {lines[0][6:]}", f"{len(lines) - 1} text lines, {sum(len(x) for x in lines[1:])} chars"]
    else:
        sk = [f"{len(lines)} lines", f"first: {lines[0][:100] if lines else ''}"]
    return sk, raw, text


def collect(root, includes):
    hits = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in sorted(filenames):
            rel = os.path.relpath(os.path.join(dirpath, fn), root).replace(os.sep, "/")
            if includes and not any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(fn, pat) for pat in includes):
                continue
            hits.append(rel)
    return hits


def build_index(root, includes):
    entries, excluded = [], []
    for rel in collect(root, includes):
        path = os.path.join(root, rel)
        raw = open(path, "rb").read()
        text = raw.decode("utf-8", errors="replace") if os.path.splitext(rel)[1].lower() in TEXT_EXT else ""
        bad = scan_secrets(text) if text else []
        if bad:
            excluded.append({"file": rel, "patterns": bad})
            continue
        sk, _r, _t = skeleton_for(path, rel)
        sk_text = "\n".join(sk)
        entries.append({
            "file": rel, "bytes": len(raw),
            "lines": text.count("\n") + (1 if text and not text.endswith("\n") else 0) if text else 0,
            "full_tokens_approx": approx_tokens(text) if text else 0,
            "index_tokens_approx": approx_tokens(sk_text),
            "skeleton": sk,
        })
    return entries, excluded


def render_md(entries, excluded, title):
    lines = [f"# {title}", "",
             "| file | bytes | lines | full tok~ | index tok~ |",
             "|---|---|---|---|---|"]
    for e in entries:
        lines.append(f"| [{e['file']}]({e['file']}) | {e['bytes']:,} | {e['lines']} | {e['full_tokens_approx']} | {e['index_tokens_approx']} |")
    lines.append("")
    for e in entries:
        lines.append(f"## {e['file']}")
        for s in e["skeleton"]:
            lines.append(f"- {s}")
        lines.append("")
    if excluded:
        lines.append("## excluded (secret scan)")
        for x in excluded:
            lines.append(f"- {x['file']} - patterns: {', '.join(x['patterns'])}")
    return "\n".join(lines) + "\n"


def render_html(entries, excluded, title):
    t = htmlmod.escape(title)
    rows = "\n".join(
        f'<tr><td><a href="{htmlmod.escape(e["file"], quote=True)}">{htmlmod.escape(e["file"])}</a></td>'
        f'<td>{e["bytes"]:,}</td><td>{e["lines"]}</td><td>{e["full_tokens_approx"]}</td><td>{e["index_tokens_approx"]}</td></tr>'
        for e in entries)
    body = []
    for e in entries:
        body.append(f'<h2>{htmlmod.escape(e["file"])}</h2><ul>' +
                    "".join(f"<li>{htmlmod.escape(s)}</li>" for s in e["skeleton"]) + "</ul>")
        if e["file"].lower().endswith((".png", ".jpg", ".jpeg")):
            body.append(f'<p><img src="{htmlmod.escape(e["file"], quote=True)}" alt="{htmlmod.escape(e["file"])} preview"></p>'
                        f'<p>ภาพ {htmlmod.escape(e["file"])} ({e["bytes"]:,} B) - คำบรรยายอยู่ใต้รูปนี้และในไฟล์ผลลัพธ์คู่กัน</p>')
    excl = ""
    if excluded:
        excl = "<h2>excluded (secret scan)</h2><ul>" + "".join(
            f"<li>{htmlmod.escape(x['file'])} - {htmlmod.escape(', '.join(x['patterns']))}</li>" for x in excluded) + "</ul>"
    return (f"<!DOCTYPE html><html lang=\"th\"><head><meta charset=\"utf-8\"><title>{t}</title></head>"
            f"<body><h1>{t}</h1><p>ดัชนีโครงสร้าง (index) แทนไฟล์เต็ม ใช้ index นี้ก่อนแล้วดึงเฉพาะไฟล์/ส่วนที่ต้องใช้</p>"
            f"<table border=\"1\"><tr><th>file</th><th>bytes</th><th>lines</th><th>full tok~</th><th>index tok~</th></tr>{rows}</table>"
            + "".join(body) + excl + "</body></html>\n")


def fetch_slice(root, rel, symbol=None, start=None, end=None):
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        raise FileNotFoundError(f"not found under root: {rel}")
    lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    if symbol:
        tree = ast.parse("\n".join(lines))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == symbol:
                return lines[node.lineno - 1:node.end_lineno]
        raise ValueError(f"symbol not found: {symbol}")
    if start is None:
        start = 1
    if end is None:
        end = len(lines)
    if not (1 <= start <= len(lines)) or end < start:
        raise ValueError(f"bad range {start}-{end} (file has {len(lines)} lines)")
    return lines[start - 1:end]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Confined pack/index + fetch + secret scan (round147)")
    sub = ap.add_subparsers(dest="cmd")
    pi = sub.add_parser("index")
    pi.add_argument("--root", required=True)
    pi.add_argument("--include", nargs="*", default=None)
    pi.add_argument("--title", default="Index")
    pi.add_argument("--out-md")
    pi.add_argument("--out-html")
    pi.add_argument("--json")
    pf = sub.add_parser("fetch")
    pf.add_argument("--root", required=True)
    pf.add_argument("--file", required=True)
    pf.add_argument("--symbol")
    pf.add_argument("--start", type=int)
    pf.add_argument("--end", type=int)
    ps = sub.add_parser("scan")
    ps.add_argument("--root", required=True)
    ps.add_argument("--include", nargs="*", default=None)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "fetch":
            out = fetch_slice(args.root, args.file, args.symbol, args.start, args.end)
            sys.stdout.write("\n".join(out) + ("\n" if out else ""))
            return 0
        if args.cmd == "scan":
            entries, excluded = build_index(args.root, args.include)
            print(json.dumps({"scanned": len(entries) + len(excluded), "excluded": excluded}, indent=1))
            return 2 if excluded else 0
        # index (default when no subcommand handled above by argparse: require it)
        if args.cmd != "index":
            ap.print_help()
            return 2
        entries, excluded = build_index(args.root, args.include)
        full_tok = sum(e["full_tokens_approx"] for e in entries)
        idx_tok = sum(e["index_tokens_approx"] for e in entries)
        if args.out_md:
            open(args.out_md, "w", encoding="utf-8", newline="\n").write(render_md(entries, excluded, args.title))
        if args.out_html:
            open(args.out_html, "w", encoding="utf-8", newline="\n").write(render_html(entries, excluded, args.title))
        summary = {"files": len(entries), "excluded": excluded,
                   "full_tokens_approx": full_tok, "index_tokens_approx": idx_tok,
                   "saving_pct": round(100 * (1 - idx_tok / full_tok), 1) if full_tok else 0,
                   "entries": entries}
        if args.json:
            json.dump(summary, open(args.json, "w", encoding="utf-8"), indent=1)
        print(json.dumps({k: summary[k] for k in ("files", "excluded", "full_tokens_approx", "index_tokens_approx", "saving_pct")}, indent=1))
        return 0
    except (ValueError, FileNotFoundError, OSError, SyntaxError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
