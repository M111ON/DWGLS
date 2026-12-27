# LCC mural round144-145 index

| file | bytes | lines | full tok~ | index tok~ |
|---|---|---|---|---|
| [lcc_pair16.py](lcc_pair16.py) | 3,837 | 99 | 960 | 112 |
| [stack144_lcc_mural144.manifest.json](stack144_lcc_mural144.manifest.json) | 504 | 13 | 126 | 28 |
| [stack144_lcc_mural144.png](stack144_lcc_mural144.png) | 71,574 | 0 | 0 | 11 |
| [stack144_lcc_mural144.py](stack144_lcc_mural144.py) | 18,899 | 431 | 4725 | 136 |
| [stack144_lcc_mural144_decoded.txt](stack144_lcc_mural144_decoded.txt) | 9,742 | 79 | 2436 | 28 |
| [stack144_lcc_mural144_results.json](stack144_lcc_mural144_results.json) | 1,052 | 37 | 263 | 71 |
| [stack144_lcc_mural145_test.py](stack144_lcc_mural145_test.py) | 5,290 | 116 | 1323 | 44 |

## lcc_pair16.py
- module: "LCC pair16 codec (round111): one split rule for writer AND reader (round102 rule)."
- L23 def token_label(token)
- L30 def _check(S, C)
- L35 def encode_components(token, symbol, colour, S, C)
- L42 def decode_components(code, S, C)
- L52 def split_components(codes, S, C)
- L63 def join_components(token, symbol, colour, S, C)
- L75 def pair_bytes(code16)
- L81 def from_pair_bytes(hi, lo)
- L85 def seedbytes_of(codes)
- L94 def codes_of_seedbytes(stream)

## stack144_lcc_mural144.manifest.json
- json keys: format, version, png, png_bytes, png_sha256, decoded_sha256, lcc_cells, chars, lines, zones, codec

## stack144_lcc_mural144.png
- (binary, 71,574 B - fetch none; see file)

## stack144_lcc_mural144.py
- module: "LCC mural (round144, production-hardened round145): every text character is"
- L102 def token_char(tok)
- L110 def load_source(path)
- L142 def encode_records(zones, text)
- L165 def render(recs, out_png)
- L184 def decode_png(png)
- L217 def records_to_text(recs)
- L257 def sha256_file(path)
- L265 def decode_file(png, manifest)
- L282 def write_text_file(path, zones, lines)
- L288 def schema_text()
- L303 def build(input_path, png_path, x3_path, decoded_path, results_path, schema_path, manifest_path)
- L373 def cmd_build_default()
- L388 def main(argv)

## stack144_lcc_mural144_decoded.txt
- ZONES HPPPHPPPPPPPPHPPPPPPPHPPPPPPRRRHRRRHPPPPPPPPPPPPPPPHRPPPPPPPPPHPPPPPPRRHPPPRPP
- 78 text lines, 9579 chars

## stack144_lcc_mural144_results.json
- json keys: round, format_version, wall, codec, source_chars, lcc_cells, esc_extra_cells, rows_used, chars_logical_lines, png_bytes, png_sha256, decoded_sha256, decoded_chars, zones_match, lines_match, char_mismatches, code16_roundtrip_bad, pixel_colors, text_only_reading, integrity

## stack144_lcc_mural145_test.py
- module: "Round145 production checks for the LCC mural tool (stack144_lcc_mural144.py)."
- L21 def check(name, cond, detail)
- L27 def expect_raise(name, fn, needle)
- L36 def main()

