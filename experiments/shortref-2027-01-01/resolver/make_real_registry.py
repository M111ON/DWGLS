#!/usr/bin/env python3
"""Build a SHORTREF registry+descriptor over a REAL .tesspack (WP3 real slice).

Parses the TPAK index per core/geo_tess_container.h (tess_capo_open_pack):
  header u32[16]: word0 magic "TPAK", word2 n_capos, word3|word11<<32 index_offset
  entry: u8 name_len, name, u32 capo_id, u64 offset, u32 size
Each capo becomes one RAW registry record whose byte range points INTO the
pack file itself (the resolver reads ranges from the pack; nothing is copied).
content_checksum = CRC-64/ECMA-182 (tess params) of the capo bytes.

Usage: python make_real_registry.py <pack.tesspack> <out_dir> [max_boxes]
Emits: <out_dir>/real_registry.srefreg, <out_dir>/real_hit.srefd, prints ledger.
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
from oracle_contract import crc64  # noqa: E402  (independent spec impl, tess params)

DESC_HEADER = 76
REG_HEADER = 64
REG_RECORD = 96
REG_TRAILER = 8
ENGINE = b"SHORTREF-REAL001"  # 16 bytes
SHORT_REF = 424242
REG_VERSION = 1
SNAPSHOT = 0x20270102
assert len(ENGINE) == 16


def parse_pack_index(data: bytes):
    hdr = struct.unpack_from("<16I", data, 0)
    if hdr[0] != 0x5450414B:  # TPAK_MAGIC as stored LE u32 (bytes "KTAP")
        raise ValueError("bad TPAK magic")
    n_capos = hdr[2]
    index_offset = hdr[3] | (hdr[11] << 32)
    entries = []
    p = index_offset
    for _ in range(n_capos):
        name_len = data[p]
        p += 1
        if name_len == 0:
            break
        name = data[p:p + name_len].decode("utf-8", "replace")
        p += name_len
        capo_id, offset, size = struct.unpack_from("<IQI", data, p)
        p += 4 + 8 + 4
        entries.append((name, capo_id, offset, size))
    return entries


def build(pack_path: Path, out_dir: Path, max_boxes: int) -> dict:
    data = pack_path.read_bytes()
    entries = [e for e in parse_pack_index(data) if e[3] > 0][:max_boxes]
    if not entries:
        raise ValueError("no sized capos in pack index")
    if len(entries) > 20736:
        raise ValueError("too many capos for one registry capacity")
    capacity = len(entries)
    records = []
    for box_id, (name, capo_id, offset, size) in enumerate(entries):
        chunk = data[offset:offset + size]
        if len(chunk) != size:
            raise ValueError(f"capo {name} range outside pack")
        records.append(struct.pack(
            "<QIIIHHIIQQQQQIIQQ",
            SHORT_REF, box_id, 1, capo_id, 0, 0, 0, 1,  # raw, written
            offset, size, 0, 0, crc64(chunk), 0, 0, 0, 0))
    total = REG_HEADER + REG_RECORD * len(records) + REG_TRAILER
    header = b"SREG" + struct.pack("<HHIII", 1, REG_HEADER, total,
                                    len(records), REG_VERSION)
    header += struct.pack("<Q", SNAPSHOT) + ENGINE
    header += struct.pack("<IIIQ", 1, capacity, REG_RECORD * len(records), 0)
    assert len(header) == REG_HEADER, len(header)
    body = header + b"".join(records)
    registry = body + struct.pack("<Q", crc64(body))

    boxes = list(range(len(entries)))
    dtotal = DESC_HEADER + 4 * len(boxes)
    desc = b"SREF" + struct.pack("<HHII", 1, DESC_HEADER, dtotal, REG_VERSION)
    desc += struct.pack("<Q", SNAPSHOT) + ENGINE
    desc += struct.pack("<Q", SHORT_REF)
    desc += struct.pack("<IQQQ", len(boxes), 0x1001, 0, 0)
    desc += b"".join(struct.pack("<I", b) for b in boxes)
    assert len(desc) == dtotal

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "real_registry.srefreg").write_bytes(registry)
    (out_dir / "real_hit.srefd").write_bytes(desc)
    payload = sum(e[3] for e in entries)
    return {
        "capos": len(entries),
        "pack_bytes": len(data),
        "registry_bytes": len(registry),
        "descriptor_bytes": len(desc),
        "payload_bytes": payload,
        "first": entries[0][0],
    }


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    pack = Path(sys.argv[1])
    out = Path(sys.argv[2])
    max_boxes = int(sys.argv[3]) if len(sys.argv) > 3 else 512
    info = build(pack, out, max_boxes)
    control = info["registry_bytes"] + info["descriptor_bytes"]
    print(f"pack={pack} capos={info['capos']} first={info['first']}")
    print(f"registry={info['registry_bytes']}B descriptor={info['descriptor_bytes']}B "
          f"payload={info['payload_bytes']}B control/pack={control}/{info['pack_bytes']} "
          f"ratio={control / info['pack_bytes']:.6f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
