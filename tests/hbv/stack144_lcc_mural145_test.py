"""Round145 production checks for the LCC mural tool (stack144_lcc_mural144.py).

Covers: round-trip on the round144 dataset, CLI encode/decode, manifest
verification, and loud failures for corrupt PNG, wrong size, empty line,
over-long line, and unsupported character. Run: python stack144_lcc_mural145_test.py
Exits 0 only if every check passes.
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stack144_lcc_mural144 as M
from PIL import Image

FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILS.append(name)


def expect_raise(name, fn, needle):
    try:
        fn()
    except Exception as e:
        check(name, needle in str(e), f"raised {e!r}, want substring {needle!r}")
        return
    check(name, False, "no exception raised")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "stack144_mural143_text.txt")
    if not os.path.exists(src):
        src = os.path.join(here, "stack144_lcc_mural144_decoded.txt")
    with tempfile.TemporaryDirectory() as td:
        png = os.path.join(td, "mural.png")
        dec = os.path.join(td, "decoded.txt")
        res, man = M.build(src, png, x3_path=os.path.join(td, "x3.png"),
                           decoded_path=dec,
                           results_path=os.path.join(td, "results.json"),
                           manifest_path=os.path.join(td, "mural.manifest.json"))
        check("build round-trip exact", res["zones_match"] and res["lines_match"]
              and res["char_mismatches"] == 0 and res["code16_roundtrip_bad"] == 0, str(res))
        check("manifest hashes present", len(man["png_sha256"]) == 64
              and len(man["decoded_sha256"]) == 64, str(man)[:120])

        z1, t1 = M.load_source(src)
        z2, l2, _ = M.decode_file(png, manifest=os.path.join(td, "mural.manifest.json"))
        check("decode_file+manifest == source", z2 == z1 and l2 == t1)

        # CLI decode must reproduce the decoded file byte-for-byte
        out = os.path.join(td, "cli.txt")
        r = subprocess.run([sys.executable, os.path.join(here, "stack144_lcc_mural144.py"),
                            "decode", "--png", png, "--out", out,
                            "--manifest", os.path.join(td, "mural.manifest.json")],
                           capture_output=True, text=True)
        check("CLI decode exit 0", r.returncode == 0, r.stderr[-300:])
        check("CLI decode == build decoded",
              open(out, encoding="utf-8").read() == open(dec, encoding="utf-8").read())

        # flipped cell must fail manifest verification
        img = Image.open(png).convert("RGB")
        img.putpixel((1, 1), M.PAL[1] if img.getpixel((1, 1)) != M.PAL[1] else M.PAL[0])
        bad_png = os.path.join(td, "bad.png")
        img.save(bad_png)
        expect_raise("flipped cell + manifest -> sha mismatch",
                     lambda: M.decode_file(bad_png, manifest=os.path.join(td, "mural.manifest.json")),
                     "sha256 mismatch")

        # wrong image size must fail loud
        small = os.path.join(td, "small.png")
        Image.new("RGB", (100, 100), M.BG).save(small)
        expect_raise("wrong size rejected", lambda: M.decode_file(small), "wrong image size")

        # JPEG-transcoded PNG content (non-palette) must fail loud
        jpg = os.path.join(td, "mural.jpg")
        Image.open(png).convert("RGB").save(jpg, quality=95)
        _im, _n, _r, err = M.decode_png(jpg)
        check("JPEG content rejected (non-palette)", err is not None and err[0] == "non-palette pixel", str(err))

        # input validation
        def write(name, body):
            p = os.path.join(td, name)
            open(p, "w", encoding="utf-8", newline="\n").write(body)
            return p

        expect_raise("empty line rejected",
                     lambda: M.load_source(write("empty.txt", "ZONES PP\nabc\n\n")), "empty")
        expect_raise("over-long line rejected",
                     lambda: M.load_source(write("long.txt", "ZONES P\n" + "a" * 256 + "\n")), "exceeds max")
        expect_raise("unsupported char rejected",
                     lambda: M.load_source(write("thai.txt", "ZONES P\nabc\u0e01\n")), "not in the 83-char")
        expect_raise("zones mismatch rejected",
                     lambda: M.load_source(write("zm.txt", "ZONES PPP\nabc\n")), "ZONES has")
        expect_raise("missing input rejected",
                     lambda: M.load_source(os.path.join(td, "nope.txt")), "not found")

        # tiny synthetic round-trip incl. ESC chars and all zones
        tiny = write("tiny.txt", "ZONES HPR\nTitle _x\nflag | pipe\nbody 123\n")
        tp = os.path.join(td, "tiny.png")
        M.build(tiny, tp, manifest_path=os.path.join(td, "tiny.manifest.json"))
        zt, lt, _ = M.decode_file(tp, manifest=os.path.join(td, "tiny.manifest.json"))
        check("tiny synthetic round-trip", zt == "HPR" and lt == ["Title _x", "flag | pipe", "body 123"], f"{zt} {lt}")

    print(f"\n{len(FAILS)} failures" if FAILS else "\nALL PASS")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
