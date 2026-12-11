# Sankaku lattice addressing (2026-12-11)

Scope: exploratory analysis of “Sankaku” = pick **3 points** on an **n×n lattice of points** forming a triangle, with triangle **doubled area** computed by cross product  
\( d = \left| (b-a)\times (c-a) \right| \in \mathbb{Z}_{\ge 0} \), triangle area \( A = d/2 \).

**Implementation (repro script, new file):** `experiments/sankaku-2026-12-11/lattice-addr/sankaku_lattice.py` (Python 3, stdlib only). Run from repo root:

```bash
python experiments/sankaku-2026-12-11/lattice-addr/sankaku_lattice.py
```

All numbers below are **from that run** (this machine). No visualization/graphics produced.

## Coordinate model (what was enumerated)

- “n×n lattice” here means **n×n grid points** with integer coordinates  
  \( P_n = \{(x,y)\in \mathbb{Z}^2 \mid x\in\{0..n-1\}, y\in\{0..n-1\}\},\; |P_n|=n^2 \).
- Triples are all unordered 3-subsets \( \binom{P_n}{3} \).
- For triple \((a,b,c)\), \( d=\left|(b_x-a_x)(c_y-a_y)-(b_y-a_y)(c_x-a_x)\right| \).
- **Collinear** means \( d==0 \) (degenerate “triangle”).

## 1) Enumeration results (n = 3, 4, 12)

### n = 3
- Points: 9 (grid 3×3, \(x,y\in\{0..2\}\))
- Triples \( \binom{9}{3}=84 \)
- Collinear (\(d==0\)): **8**
- Distinct \(d>0\) values: **4**, range \(d>0: 1..4\)
- Max triples sharing one \(d\): **32** (for \(d=1\))
- Full \(d\) distribution (all \(d\)):  
  - \(d=0: 8\)  
  - \(d=1: 32\)  
  - \(d=2: 32\)  
  - \(d=3: 4\)  
  - \(d=4: 8\)

**Known receipts (reproduced):** n=3 → 84 triples, 8 collinear, \(d\in\{1,2,3,4\}\) with counts 32/32/4/8. ✓

### n = 4
- Points: 16 (grid 4×4, \(x,y\in\{0..3\}\))
- Triples \( \binom{16}{3}=560 \)
- Collinear (\(d==0\)): **44**
- Distinct \(d>0\) values: **9**, range \(d>0: 1..9\) (covers **exactly 1..9**)
- Max triples sharing one \(d\): **144** (for \(d=2\))
- Full \(d\) distribution (all \(d\)):  
  - \(d=0: 44\)  
  - \(d=1: 124\)  
  - \(d=2: 144\)  
  - \(d=3: 92\)  
  - \(d=4: 64\)  
  - \(d=5: 20\)  
  - \(d=6: 48\)  
  - \(d=7: 8\)  
  - \(d=8: 4\)  
  - \(d=9: 12\)

**Known receipts (reproduced):** n=4 → 560 triples, 44 collinear, \(d\) covers exactly 1..9 with counts 124/144/92/64/20/48/8/4/12. ✓

### n = 12
- Points: 144 (grid 12×12, \(x,y\in\{0..11\}\))
- Triples \( \binom{144}{3}=487{,}344 \)
- Collinear (\(d==0\)): **10{,}332** (so non-degenerate triangles = \(487{,}344-10{,}332 = 477{,}012\))
- Distinct \(d>0\) values: **121**, range \(d>0: 1..121\)
- Max triples sharing one \(d\): **21{,}136** (for \(d=6\))
- **Max \(d\) that actually appears:** **121** (count 44). (The run enumerated all triples; distribution shows \(d=121: 44\).)

Full \(d\) distribution for n=12 (all \(d\), from run):  
\(d=0:10332,\;1:12260,\;2:17944,\;3:15436,\;4:19656,\;5:13136,\;6:21136,\;7:11508,\;8:18436,\;9:13412,\;10:16184,\;11:8452,\;12:18984,\;13:7348,\;14:12568,\;15:11540,\;16:13524,\;17:6300,\;18:14256,\;19:5832,\;20:12808,\;21:8884,\;22:8176,\;23:4984,\;24:12928,\;25:6140,\;26:6584,\;27:6748,\;28:8528,\;29:3936,\;30:9912,\;31:3632,\;32:7228,\;33:4736,\;34:4768,\;35:5172,\;36:7728,\;37:2824,\;38:4032,\;39:3336,\;40:6624,\;41:2392,\;42:5568,\;43:2192,\;44:3816,\;45:3932,\;46:2856,\;47:1840,\;48:4588,\;49:2364,\;50:3360,\;51:1928,\;52:2344,\;53:1392,\;54:3280,\;55:1860,\;56:3060,\;57:1444,\;58:1624,\;59:1032,\;60:2632,\;61:936,\;62:1336,\;63:1932,\;64:1728,\;65:916,\;66:1560,\;67:680,\;68:984,\;69:752,\;70:1568,\;71:560,\;72:1632,\;73:496,\;74:688,\;75:592,\;76:600,\;77:688,\;78:584,\;79:352,\;80:1028,\;81:644,\;82:416,\;83:264,\;84:384,\;85:268,\;86:312,\;87:224,\;88:520,\;89:176,\;90:656,\;91:160,\;92:176,\;93:136,\;94:168,\;95:136,\;96:132,\;97:96,\;98:120,\;99:284,\;100:232,\;101:64,\;102:64,\;103:48,\;104:64,\;105:44,\;106:56,\;107:40,\;108:32,\;109:32,\;110:176,\;111:16,\;112:12,\;113:16,\;114:8,\;115:16,\;116:8,\;117:12,\;118:8,\;119:8,\;120:4,\;121:44\).

(Enumeration is exhaustive over all \(\binom{144}{3}\) triples; no sampling.)

## 2) Pick’s theorem verification (independent of cross product formula intent)

Pick’s theorem (simple lattice polygon): \( A = I + \frac{B}{2} - 1 \), where \( B \) = number of lattice points on the boundary, \( I \) = number of lattice points strictly inside. With \( d=2A \) (doubled area from cross product),

\( d = 2I + B - 2 \implies I = \frac{d - B + 2}{2} \).

Boundary count used (integer lattice edges): for each edge with integer delta \((\Delta x,\Delta y)\), lattice points on that closed edge segment contribute in the standard way and \( B = \sum_{edges} \gcd(|\Delta x|,|\Delta y|) \) equals the total boundary lattice-point count for a non-self-intersecting lattice polygon (verified by the identity above in this dataset). Interior \( I \) was also computed independently by **point-in-triangle tests** over all grid points (strict interior: all three edge side tests same nonzero sign).

**Result (from run, after fixing the point-in-triangle sign bug in the first script iteration):**
- n=4, non-degenerate triangles checked: **516** (of 560).  
  **Mismatches: 0.**  
  Statement: “for every non-degenerate triangle, \( d == 2I + B - 2 \) (Pick). Area \( A=d/2 \) matches \( I+B/2-1 \).”

This is an independent cross-check: the cross-product doubled area and Pick’s combinatorial boundary/interior counts agree on all non-degenerate n=4 triangles in this enumeration.

## 3) Addressing schemes (injectivity over the triangle set)

Analyzed over **non-degenerate** triangles only (d>0). For each scheme below, “key” maps a triangle (up to the scheme’s defined equality) to a bucket; injectivity means each key appears for exactly 1 triangle in that set.

### n=4 (516 non-degenerate)
- `[d only]` key = \(d\): distinct keys **9**, injective keys **0**, colliding keys **9**, max bucket size **144**. **Not lossless.**
- `[d, orient(sign)]` key = \((d,\operatorname{sign}((b-a)\times(c-a)))\), sign in \{+1,-1\} (0 excluded): distinct keys **18**, injective keys **0**, colliding keys **18**, max bucket size **72**. **Not lossless.**
- `[d, centroid*3]` key = \((d,\; s_x,s_y)\), \(s_x=a_x+b_x+c_x,\;s_y=a_y+b_y+c_y\) (integer encoding of centroid): distinct keys **260**, injective keys **112**, colliding keys **148**, max bucket size **8**. **Not lossless** (many collisions remain).
- `[d, bbox]` key = \((d,\; (\min x,\max x,\min y,\max y))\): distinct keys **93**, injective keys **0**, colliding keys **93**, max bucket size **12**. **Not lossless.**
- `[d, sorted(side^2)]` key = \((d,\; \operatorname{sort}(L_1^2,L_2^2,L_3^2))\), \(L_i^2\) squared edge lengths: distinct keys **29**, injective keys **0**, colliding keys **29**, max bucket size **48**. **Not lossless.**

### n=12 (477,012 non-degenerate)
- `[d only]`: distinct **121**, injective **0**, colliding **121**, max bucket **21,136**. **Not lossless.**
- `[d, orient(sign)]`: distinct **242**, injective **0**, colliding **242**, max bucket **10,568**. **Not lossless.**
- `[d, centroid*3=(sumx,sumy)]`: distinct **42,604**, injective **6,108**, colliding **36,496**, max bucket **140**. **Not lossless.**
- `[d, bbox(minx,maxx,miny,maxy)]`: distinct **66,235**, injective **0**, colliding **66,235**, max bucket **44**. **Not lossless.**
- `[d, sorted(side^2)]`: distinct **3,195**, injective **0**, colliding **3,195**, max bucket **1,192**. **Not lossless.**

### Honest verdict (usability)
- **Lossless (among tested schemes): none.** For both n=4 and n=12, every tested key scheme produces collisions (max bucket size ≥ 8 at n=4, ≥ 44 at n=12). In particular \(d\) alone is highly ambiguous; adding orientation helps only to split signed area degeneracies in effect? No: orientation gives +/− of the same \(|d|\) class split into two keys but still many collisions remain. Adding centroid/bbox/side^2 reduces collisions substantially in counts but still leaves **zero** fully injective keys in all tested combinations and large max buckets (e.g. centroid*3 still has max bucket 140 at n=12).
- **Most discriminating among these (by distinct keys / fewer collisions observed):** `[d, centroid*3]` is the strongest of the five tested (largest distinct-key count; some injective keys appear at n=4: 112, n=12: 6,108) but it is **still not lossless** and is only a coarse positional fingerprint (centroid integer encoding), not a canonical triangle identity.
- **If a unique triangle identity is required** on this lattice, none of these five schemes is sufficient; a lossless address would need to encode the triple/orbit unambiguously (e.g. a canonicalized triple key over the grid, or a full combinatorial code) rather than these area/shape/placement summaries.

## 4) Connection to existing triangle axes in this repo (from headers only)

From `core/geo_box_axes.h` (read directly): the project models a larger field as **six deterministic paths overlaid on the same immutable local box of `GBA_BOX_SIZE = 20736` slots** (`OCT_FULL`). The axes are split into **square/cube tessellation axes** `xyz` = `GBA_AXIS_X,Y,Z` and **triangle/tetra tessellation axes** `ijk` = `GBA_AXIS_I,J,K` (`GBA_AXIS_COUNT=6`). A field address is `GBA_Address { axis, position, local }` with bijective lane flattening `gba_to_flat` / `gba_from_flat` as `lane = position*6 + axis`, `flat = lane*20736 + local` (stated as bijective for `(axis,position,local)`, “not x*y*z volume”). Helpers expose `gba_is_triangle_axis` for I/J/K.

What is **not stated in `core/geo_box_axes.h`** (based on that header content): any formula “zero-sum i+j+k in {0,1} with up/down parity”. The header describes `ijk` only as the triangle/tetra tessellation axis set/path family in that 6-axis overlay; it does **not** specify an i+j+k zero-sum constraint or an explicit up/down parity rule inside that header. Any such convention, if it exists elsewhere in the repo, is outside what this header asserts.

**Relevance of this Sankaku (lattice-triple, \(d=|cross|\)) exploration:** it is a small, explicit combinatorial model of triangles on integer grids (counts, \(d\) spectra, Pick agreement, and weak/non-lossless summary keys). It is conceptually adjacent to “triangle axes / triangle tessellation” language in `geo_box_axes.h` (ijk as triangle/tetra paths), but the header-level contract here is about **address-path decomposition and flattening over a fixed 20736-slot local box**, not about enumerating lattice-point triples nor about using \(d\) as a global ijk coordinate law. No claim is made here that Sankaku \(d\)-triples map directly onto `GBA_AXIS_I/J/K` addressing without additional, header-defined rules (none of which are shown above).

## Appendix: quick numeric checklist (for copy/paste)
- n=3: triples 84, collinear 8, \(d>0\in\{1..4\}\) counts 32,32,4,8.
- n=4: triples 560, collinear 44, \(d>0\) covers 1..9 counts 124,144,92,64,20,48,8,4,12; Pick OK on all 516 non-degenerate.
- n=12: triples 487344, collinear 10332, \(d>0\) distinct 121 (1..121), max share at \(d=6\) (21136), max \(d\) observed 121.
