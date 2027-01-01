#!/usr/bin/env python3
"""Independent WP1/WP4 contract oracle for SHORTREF fixtures.

This parser deliberately does NOT import the C header or share its encode/decode
functions. It reads the wire layout from SHORTREF-DESIGN-2027-01-01.md /
contract.md and checks the generated fixtures against a hand-written expected
table. It proves protocol/lookup behavior only; real artifact byte equality
(AC2) starts when a real box store/pack is attached.

Run from repo root or this directory:
    python experiments/shortref-2027-01-01/verify/oracle_contract.py
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE_DIR = HERE.parent / "contract" / "fixtures"

DESC_MAGIC = b"SREF"
REG_MAGIC = b"SREG"
DESC_HEADER = 76
REG_HEADER = 64
REG_RECORD = 96
REG_TRAILER = 8
ENGINE = b"SHORTREF-FIXTURE"

FAILURES: list[str] = []
CHECKS = 0


def check(cond: bool, msg: str) -> None:
    global CHECKS
    CHECKS += 1
    if cond:
        print(f"  PASS {msg}")
    else:
        FAILURES.append(msg)
        print(f"  FAIL {msg}")


class ContractError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def crc64(data: bytes) -> int:
    """CRC-64/ECMA-182, non-reflected, init/xorout all-ones (tess_crc64 params).
    Catalogue check: crc64(b"123456789") == 0x62EC59E3F1A4F00A."""
    crc = 0xFFFFFFFFFFFFFFFF
    poly = 0x42F0E1EBA9EA3693
    for b in data:
        crc ^= b << 56
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & 0xFFFFFFFFFFFFFFFF if crc & (1 << 63) \
                else (crc << 1) & 0xFFFFFFFFFFFFFFFF
    return crc ^ 0xFFFFFFFFFFFFFFFF


def parse_descriptor(data: bytes) -> dict:
    if len(data) < 8:
        raise ContractError("SHORT")
    if data[0:4] != DESC_MAGIC:
        raise ContractError("MAGIC")
    version, header_size = struct.unpack_from("<HH", data, 4)
    if version != 1:
        raise ContractError("VERSION")
    if len(data) < DESC_HEADER:
        raise ContractError("SHORT")
    if header_size != DESC_HEADER:
        raise ContractError("LENGTH")
    total, registry_version = struct.unpack_from("<II", data, 8)
    box_count = struct.unpack_from("<I", data, 48)[0]
    if box_count == 0 or box_count > 20736:
        raise ContractError("COUNT")
    if total != DESC_HEADER + box_count * 4:
        raise ContractError("LENGTH")
    if len(data) != total:
        raise ContractError("LENGTH")  # exact framing: no trailing payload
    snapshot = struct.unpack_from("<Q", data, 16)[0]
    engine = data[24:40]
    short_ref = struct.unpack_from("<Q", data, 40)[0]
    count = struct.unpack_from("<I", data, 48)[0]
    request_id = struct.unpack_from("<Q", data, 52)[0]
    expected_len = struct.unpack_from("<Q", data, 60)[0]
    expected_checksum = struct.unpack_from("<Q", data, 68)[0]
    boxes = [struct.unpack_from("<I", data, DESC_HEADER + 4 * i)[0]
             for i in range(count)]
    return {
        "version": version,
        "registry_version": registry_version,
        "snapshot": snapshot,
        "engine": engine,
        "short_ref": short_ref,
        "request_id": request_id,
        "expected_len": expected_len,
        "expected_checksum": expected_checksum,
        "boxes": boxes,
        "total": total,
    }


RECORD_FMT = "<QIIIHHIIQQQQQIIQQ"
assert struct.calcsize(RECORD_FMT) == REG_RECORD


def validate_record(r: dict, capacity: int) -> None:
    """Spec-derived semantic checks, independent of the C validator."""
    if r["box_id"] >= capacity:
        raise ContractError("RANGE")
    if r["encoding"] > 2:
        raise ContractError("REGISTRY")
    if r["flags"] & ~1:
        raise ContractError("REGISTRY")

    if r["flags"] & 1:
        if r["length"] == 0:
            raise ContractError("REGISTRY")
        if r["offset"] > (1 << 64) - 1 - r["length"]:
            raise ContractError("RANGE")
        if r["encoding"] == 0:
            if (r["codec_version"] != 0 or r["setting_ref"] != 0 or
                    r["timeline_ref"] != 0):
                raise ContractError("REGISTRY")
        else:
            if r["codec_version"] == 0 or r["setting_ref"] == 0:
                raise ContractError("REGISTRY")
            if r["encoding"] == 1 and r["timeline_ref"] != 0:
                raise ContractError("REGISTRY")
            if r["encoding"] == 2 and r["timeline_ref"] == 0:
                raise ContractError("REGISTRY")
    else:
        if (r["codec_version"] != 0 or r["view_id"] != 0 or
                r["offset"] != 0 or r["length"] != 0 or
                r["setting_ref"] != 0 or r["timeline_ref"] != 0 or
                r["content_checksum"] != 0):
            raise ContractError("REGISTRY")


def parse_registry(data: bytes, verify_checksum: bool = True) -> dict:
    if len(data) < REG_HEADER + REG_TRAILER:
        raise ContractError("SHORT")
    if data[0:4] != REG_MAGIC:
        raise ContractError("MAGIC")
    format_version, header_size = struct.unpack_from("<HH", data, 4)
    if format_version != 1:
        raise ContractError("VERSION")
    if header_size != REG_HEADER:
        raise ContractError("LENGTH")
    total, count, registry_version = struct.unpack_from("<III", data, 8)
    snapshot = struct.unpack_from("<Q", data, 20)[0]
    engine = data[28:44]
    source_id, capacity, record_bytes = struct.unpack_from("<III", data, 44)
    if count > 20736:
        raise ContractError("COUNT")
    if capacity == 0 or capacity > 20736:
        raise ContractError("RANGE")
    if struct.unpack_from("<Q", data, 56)[0] != 0:
        raise ContractError("REGISTRY")
    if record_bytes != REG_RECORD * count:
        raise ContractError("LENGTH")
    expected_total = REG_HEADER + record_bytes + REG_TRAILER
    if total != expected_total or len(data) != expected_total:
        raise ContractError("LENGTH")
    stored_crc = struct.unpack_from("<Q", data, expected_total - 8)[0]
    actual_crc = crc64(data[:expected_total - 8])
    if verify_checksum and stored_crc != actual_crc:
        raise ContractError("CHECKSUM")

    records = []
    for i in range(count):
        off = REG_HEADER + i * REG_RECORD
        vals = struct.unpack_from(RECORD_FMT, data, off)
        (short_ref, box_id, source, capo, encoding, codec_version, view_id,
         flags, offset, length, setting_ref, timeline_ref, content_crc,
         dtype, fmt, _r0, _r1) = vals
        records.append({
            "short_ref": short_ref,
            "box_id": box_id,
            "source_id": source,
            "capo_index": capo,
            "encoding": encoding,
            "codec_version": codec_version,
            "view_id": view_id,
            "flags": flags,
            "offset": offset,
            "length": length,
            "setting_ref": setting_ref,
            "timeline_ref": timeline_ref,
            "content_checksum": content_crc,
            "dtype": dtype,
            "format": fmt,
        })
    for record in records:
        validate_record(record, capacity)
        if record["source_id"] != source_id:
            raise ContractError("REGISTRY")
    for i in range(count):
        off = REG_HEADER + i * REG_RECORD
        if struct.unpack_from("<QQ", data, off + 80) != (0, 0):
            raise ContractError("REGISTRY")

    keys = [(r["short_ref"], r["box_id"]) for r in records]
    if keys != sorted(keys) or len(set(keys)) != len(keys):
        raise ContractError("DUPLICATE_OR_ORDER")
    return {
        "format_version": format_version,
        "registry_version": registry_version,
        "snapshot": snapshot,
        "engine": engine,
        "source_id": source_id,
        "capacity": capacity,
        "records": records,
        "total": total,
    }


def resolve(reg: dict, short_ref: int, box_id: int) -> dict:
    if box_id >= reg["capacity"]:
        raise ContractError("RANGE")
    for r in reg["records"]:
        if r["short_ref"] == short_ref and r["box_id"] == box_id:
            if not (r["flags"] & 1):
                raise ContractError("EMPTY")
            return r
    raise ContractError("NOT_FOUND")


EXPECTED_RECORDS = [
    dict(short_ref=1001, box_id=10, source_id=7, capo_index=10, encoding=0,
         codec_version=0, view_id=0, flags=1, offset=4096, length=340,
         setting_ref=0, timeline_ref=0,
         content_checksum=0x1111222233334444, dtype=0, format=0),
    dict(short_ref=1001, box_id=11, source_id=7, capo_index=11, encoding=0,
         codec_version=0, view_id=0, flags=0, offset=0, length=0,
         setting_ref=0, timeline_ref=0, content_checksum=0,
         dtype=0, format=0),
    dict(short_ref=1001, box_id=12, source_id=7, capo_index=12, encoding=1,
         codec_version=1, view_id=2, flags=1, offset=8192, length=256,
         setting_ref=5001, timeline_ref=0,
         content_checksum=0x5555666677778888, dtype=0, format=0),
    dict(short_ref=2002, box_id=20, source_id=7, capo_index=20, encoding=2,
         codec_version=1, view_id=3, flags=1, offset=12288, length=128,
         setting_ref=5002, timeline_ref=6002,
         content_checksum=0x9999AAAABBBBCCCC, dtype=0, format=0),
]


def read_fixture(name: str) -> bytes:
    path = FIXTURE_DIR / name
    check(path.exists(), f"fixture exists: {name}")
    return path.read_bytes()


def main() -> int:
    print("== CRC-64 known vectors (spec values) ==")
    check(crc64(b"") == 0, "crc64 empty = 0")
    check(crc64(b"123456789") == 0x62EC59E3F1A4F00A,
          "crc64 catalogue check value for 123456789")

    print("== independent registry oracle ==")
    reg_bytes = read_fixture("registry.srefreg")
    reg = parse_registry(reg_bytes)
    check(reg["registry_version"] == 42, "registry version is 42")
    check(reg["snapshot"] == 0x20270101, "registry snapshot id")
    check(reg["engine"] == ENGINE, "registry engine fingerprint")
    check(reg["source_id"] == 7 and reg["capacity"] == 128,
          "registry source/capacity")

    store = read_fixture("box_store.bin")
    check(len(store) == 12416, "synthetic box store is 12416 bytes")
    expected_without_crc = [
        {k: v for k, v in rec.items() if k != "content_checksum"}
        for rec in EXPECTED_RECORDS
    ]
    actual_without_crc = [
        {k: v for k, v in rec.items() if k != "content_checksum"}
        for rec in reg["records"]
    ]
    check(actual_without_crc == expected_without_crc,
          "all 4 registry records match hand-written expected fields")
    for rec in reg["records"]:
        if rec["flags"] & 1:
            chunk = store[rec["offset"]:rec["offset"] + rec["length"]]
            pattern = bytes(
                ((i * 73 + 17) & 0xFF)
                for i in range(rec["offset"], rec["offset"] + rec["length"])
            )
            check(len(chunk) == rec["length"],
                  f"box {rec['box_id']} locator range is inside the store")
            check(chunk == pattern,
                  f"box {rec['box_id']} bytes match independent store pattern")
            check(rec["content_checksum"] == crc64(chunk),
                  f"box {rec['box_id']} content_checksum matches its bytes")
    check(reg["total"] == 456 and len(reg_bytes) == 456,
          "registry wire size = 64 + 4*96 + 8 = 456")

    bad_crc = read_fixture("registry_bad_checksum.srefreg")
    try:
        parse_registry(bad_crc)
        check(False, "corrupt registry checksum rejected")
    except ContractError as e:
        check(e.code == "CHECKSUM", "corrupt registry checksum rejected")

    wrong_ver = parse_registry(read_fixture("registry_wrong_version.srefreg"))
    check(wrong_ver["registry_version"] == 43,
          "wrong-version registry is parseable but carries version 43")

    print("== independent descriptor oracle ==")
    hit = parse_descriptor(read_fixture("hit.srefd"))
    check(hit["version"] == 1 and hit["registry_version"] == 42,
          "hit descriptor versions")
    check(hit["engine"] == ENGINE, "hit engine fingerprint")
    check(hit["short_ref"] == 1001 and hit["boxes"] == [10],
          "hit key = (1001, box 10)")
    check(hit["request_id"] == 0x4242 and hit["expected_len"] == 340,
          "trace/diagnostic fields")
    check(hit["total"] == 80, "one-box descriptor is exactly 80 bytes")

    multi = parse_descriptor(read_fixture("multi_hit.srefd"))
    check(multi["boxes"] == [10, 12] and multi["total"] == 84,
          "two-box descriptor is exactly 84 bytes")

    empty = parse_descriptor(read_fixture("miss_empty.srefd"))
    check(empty["boxes"] == [11], "empty fixture targets box 11")
    unknown = parse_descriptor(read_fixture("miss_unknown_ref.srefd"))
    check(unknown["short_ref"] == 9999, "unknown-ref fixture uses short_ref 9999")
    oor = parse_descriptor(read_fixture("out_of_range.srefd"))
    check(oor["boxes"] == [9999], "out-of-range fixture targets box 9999")

    for name, code in [
        ("bad_contract_version.srefd", "VERSION"),
        ("trailing_payload.srefd", "LENGTH"),
    ]:
        try:
            parse_descriptor(read_fixture(name))
            check(False, f"{name} rejected with {code}")
        except ContractError as e:
            check(e.code == code, f"{name} rejected with {code}")

    wrong_reg = parse_descriptor(read_fixture("wrong_registry_version.srefd"))
    check(wrong_reg["registry_version"] == 99,
          "wrong registry descriptor carries version 99")
    wrong_engine = parse_descriptor(read_fixture("wrong_engine.srefd"))
    check(wrong_engine["engine"] != ENGINE,
          "wrong engine descriptor fingerprint differs")

    print("== independent resolution matrix ==")
    r10 = resolve(reg, hit["short_ref"], hit["boxes"][0])
    check({k: v for k, v in r10.items() if k != "content_checksum"} ==
          {k: v for k, v in EXPECTED_RECORDS[0].items() if k != "content_checksum"},
          "hit resolves to expected raw locator fields")
    r12 = resolve(reg, multi["short_ref"], multi["boxes"][1])
    check({k: v for k, v in r12.items() if k != "content_checksum"} ==
          {k: v for k, v in EXPECTED_RECORDS[2].items() if k != "content_checksum"},
          "multi descriptor second box resolves to expected fields")

    try:
        resolve(reg, empty["short_ref"], empty["boxes"][0])
        check(False, "unwritten box returns EMPTY")
    except ContractError as e:
        check(e.code == "EMPTY", "unwritten box returns EMPTY")
    try:
        resolve(reg, unknown["short_ref"], unknown["boxes"][0])
        check(False, "unknown short_ref returns NOT_FOUND")
    except ContractError as e:
        check(e.code == "NOT_FOUND", "unknown short_ref returns NOT_FOUND")
    try:
        resolve(reg, oor["short_ref"], oor["boxes"][0])
        check(False, "out-of-range box returns RANGE")
    except ContractError as e:
        check(e.code == "RANGE", "out-of-range box returns RANGE")
    check(hit["snapshot"] == reg["snapshot"],
          "hit descriptor snapshot matches registry snapshot")
    check(hit["registry_version"] != wrong_reg["registry_version"],
          "version mismatch is visible before resolution")
    check(hit["engine"] != wrong_engine["engine"],
          "engine mismatch is visible before resolution")

    print("== independent mapping mutation (checksum recomputed) ==")
    mutated = bytearray(reg_bytes)
    # First sorted record is (1001,10). Mutate its byte_offset low byte at
    # record offset +32, preserving key order so only the locator mapping moves.
    mutated[REG_HEADER + 32] ^= 0x01
    new_crc = crc64(bytes(mutated[:-8]))
    struct.pack_into("<Q", mutated, len(mutated) - 8, new_crc)
    mutated_reg = parse_registry(bytes(mutated))  # checksum now valid
    check(mutated_reg["records"][0]["offset"] == 4097,
          "mutated locator parses after checksum recomputation")
    strip = lambda rs: [{k: v for k, v in r.items() if k != "content_checksum"}
                        for r in rs]
    check(strip(mutated_reg["records"]) != strip(EXPECTED_RECORDS),
          "independent expected table catches semantic mapping mutation")
    mutated_hit = resolve(mutated_reg, 1001, 10)
    check(mutated_hit["offset"] == 4097,
          "resolver follows the mutated locator, proving the oracle is not the resolver")
    check({k: v for k, v in mutated_hit.items() if k != "content_checksum"} !=
          {k: v for k, v in EXPECTED_RECORDS[0].items() if k != "content_checksum"},
          "mutated resolution differs from the independent source-of-truth record")

    print("== independent semantic validation mutations ==")
    reserved = bytearray(reg_bytes)
    reserved[REG_HEADER + 28] |= 0x80  # first record flags
    struct.pack_into("<Q", reserved, len(reserved) - 8,
                     crc64(bytes(reserved[:-8])))
    try:
        parse_registry(bytes(reserved))
        check(False, "reserved flag rejected after checksum recomputation")
    except ContractError as e:
        check(e.code == "REGISTRY",
              "reserved flag rejected after checksum recomputation")

    stale_empty = bytearray(reg_bytes)
    stale_empty[REG_HEADER + REG_RECORD + 32] = 1  # second record offset
    struct.pack_into("<Q", stale_empty, len(stale_empty) - 8,
                     crc64(bytes(stale_empty[:-8])))
    try:
        parse_registry(bytes(stale_empty))
        check(False, "nonzero empty-record locator rejected")
    except ContractError as e:
        check(e.code == "REGISTRY",
              "nonzero empty-record locator rejected")

    reserved_bytes = bytearray(reg_bytes)
    reserved_bytes[REG_HEADER + 80] = 1  # first record reserved u64
    struct.pack_into("<Q", reserved_bytes, len(reserved_bytes) - 8,
                     crc64(bytes(reserved_bytes[:-8])))
    try:
        parse_registry(bytes(reserved_bytes))
        check(False, "nonzero record reserved bytes rejected")
    except ContractError as e:
        check(e.code == "REGISTRY",
              "nonzero record reserved bytes rejected")

    print("== size ledger (protocol only; no artifact payload in descriptor) ==")
    print(f"  descriptor hit: {hit['total']} B; registry: {reg['total']} B; "
          f"record: {REG_RECORD} B")
    check(hit["total"] == DESC_HEADER + 4, "descriptor size formula")
    valid_names = [
        "hit.srefd", "multi_hit.srefd", "miss_empty.srefd",
        "miss_unknown_ref.srefd", "out_of_range.srefd",
        "wrong_registry_version.srefd", "wrong_engine.srefd",
    ]
    exact_framing = True
    for name in valid_names:
        raw = read_fixture(name)
        parsed = parse_descriptor(raw)
        exact_framing = exact_framing and len(raw) == parsed["total"]
    check(exact_framing,
          "all valid descriptors have exact framing with no trailing bytes")

    print(f"\n{'PASS' if not FAILURES else 'FAIL'}: {CHECKS} checks, "
          f"{len(FAILURES)} failures")
    if FAILURES:
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
