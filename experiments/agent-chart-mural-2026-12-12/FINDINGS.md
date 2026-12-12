# Agent chart mural - can an agent pick it up and read history? (2026-12-12)

Goal (owner): not a poster for humans. A checkpoint an agent opens and understands
prior work from, like a hospital chart (what the patient had, how it was treated).

## What was built

`chart_mural.py` parses `docs/HANDOFF-CURRENT.md` into chart entries
(`STATE / DID / NEXT / GOTCHA`), gives each entry an epicycle fingerprint, and renders
one tile per entry plus a JSON sidecar. The PNG is rendered from the sidecar only.

- fingerprint = DFT of the entry's character histogram (the embedding sidecar on
  :18095 was down; swap in real embeddings when it is up)
- per-tile leading digit = `dr9` checksum, re-derived from the sidecar and asserted
- deterministic: render twice, PNG bytes equal

## Receipts

```
entries        5  (docs/HANDOFF-CURRENT.md, newest 5 sections)
png            1660x952  sha efc8e89 (v1; final run printed in the session)
checksums      consistent True
deterministic  True
```

## The actual test - fresh agent reads the mural

Spawned a fresh-context subagent with only the PNG path and "answer from the image".

Result: **the agent could not read it.** The subagent runtime reported
"this model does not support image input". All five questions came back `unreadable`.

The main session CAN read it (verified: titles, STATE lines, NEXT, GOTCHA and the
epicycle webs are legible at 1660x952), so the failure is the consumer runtime,
not the mural.

## Conclusion

- A mural alone is NOT a reliable agent checkpoint in this harness: whether it works
  depends on the consumer being vision-capable.
- The guaranteed channel is the text companion: the same chart as `.md` (written next
  to the PNG) and the JSON sidecar - any agent can read those.
- So the design is: **sidecar = the chart (source of truth), PNG = optional compressed
  view for vision-capable sessions, fingerprint = visual identity key per entry.**
- The "hospital chart" structure holds: STATE (diagnosis) / DID (treatment) /
  NEXT (plan) / GOTCHA (allergies), ordered by section recency, not alphabet.

## Next if continued

- Order tiles by anchor route so related entries cluster.
- Scale to more entries and a smaller tile; keep font >= 12 px for legibility.
- Re-test with a vision-capable fresh session when one is available.
