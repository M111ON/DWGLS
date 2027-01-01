# SHORTREF CPU selector / factor grouping (WP2)

Experimental selector for validating box-id requests and applying the D6
factor-profile grouping policy.

- Header: [`selector.h`](selector.h)
- Tests: [`test_selector.c`](test_selector.c)
- Receipt: [`receipts/test_selector.txt`](receipts/test_selector.txt)

## Rule used in this draft

The selector canonicalizes requests to sorted unique box ids. A factor profile
changes only CPU-side group spans:

| Profile | Group block | Meaning |
|---|---:|---|
| `2:3` | `2*3 = 6` | `group_key = floor(box_id / 6)` |
| `4:3` | `4*3 = 12` | `group_key = floor(box_id / 12)` |

The canonical `box_ids` and encoded descriptor bytes are identical for both
profiles. This is the experimental interpretation of D6; WP9 owns the real
CPU/GPU/RAM-disk scheduling policy and may replace the grouping heuristic while
preserving this invariant.

## Run

```powershell
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror `
  -Iexperiments/shortref-2027-01-01/contract `
  -Iexperiments/shortref-2027-01-01/selector `
  experiments/shortref-2027-01-01/selector/test_selector.c `
  -o build/test_shortref_selector.exe

.\build\test_shortref_selector.exe
```

Latest result: **26 checks / 0 failures**.

The selector API receives no artifact byte pointer — only capacity and box ids —
so it cannot read or copy payload bytes by construction.
