# SHORTREF WP4-contract verification report (partial)

Date: 2027-01-01

## Scope

This is the **contract/fixture portion** of WP4. It does not yet verify a real
`.tesspack`/GGUF artifact or a GPU consumer. It independently parses the WP1
binary formats in Python and checks the synthetic byte store.

Oracle: [`oracle_contract.py`](oracle_contract.py)
Receipt: [`receipts/oracle_contract.txt`](receipts/oracle_contract.txt)

## Results

| Area | Result |
|---|---|
| Descriptor wire layout | PASS — hand-derived offsets and exact framing |
| Registry wire layout + CRC-64/ECMA-182 trailer | PASS |
| Canonical records / expected table | PASS — 4/4 records |
| Synthetic artifact bytes | PASS — every written locator range matches `box_store.bin` pattern |
| Content checksums | PASS — CRC-64 (tess params) of each located byte range |
| Hit resolution | PASS — raw box10 and encoded box12 |
| Empty / unknown / out-of-range | PASS — `EMPTY`, `NOT_FOUND`, `RANGE` |
| Contract/registry/engine version drift | PASS |
| Trailing payload rejection | PASS — descriptor length must equal message length |
| Registry corruption | PASS — byte mutation fails checksum |
| Semantic record validation | PASS — reserved flags and stale empty-record locators rejected after CRC recomputation |
| Semantic mapping mutation | PASS — checksum recomputation does not hide the wrong locator from the independent expected table |
| Factor equivalence | Covered separately by WP2 C test: 26/26 PASS |

Total independent Python checks: **70 / 0 failures**.

## Mutation note

Two mutation classes are demonstrated:

1. **Integrity mutation:** flip one registry byte without recomputing the
   trailer -> `CHECKSUM`.
2. **Semantic mapping mutation:** flip a locator offset and recompute the
   registry trailer -> the registry is internally valid, but the independent
   expected record table and store-byte checks detect the wrong mapping. The
   resolver itself follows the mutated locator, so the test is not comparing
   the resolver to itself.
3. **Semantic schema mutation:** set a reserved flag bit or a nonzero offset on
   an unwritten record, then recompute the trailer -> checksum passes but
   semantic validation rejects the record as `REGISTRY`.

## Remaining WP4 work

- Independent reader for a real `.tesspack`/GGUF-backed box.
- AC2 byte equality against pack bytes, not only the synthetic store.
- AC5 cross-process/device resolution with a real resolver.
- AC8 transfer bytes and resolve latency.
- AC10–AC13 after WP6/WP7 codec artifacts exist.
