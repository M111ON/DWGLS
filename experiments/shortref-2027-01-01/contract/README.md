# SHORTREF contract/registry (WP1)

Experimental control-plane contract for `(short_ref, box_id)` descriptors and a
versioned box locator registry.

- Full specification: [`contract.md`](contract.md)
- Header: [`shortref_contract.h`](shortref_contract.h)
- C tests + fixture writer: [`test_contract.c`](test_contract.c)
- Generated fixtures: [`fixtures/`](fixtures/)
- Independent Python oracle: [`../verify/oracle_contract.py`](../verify/oracle_contract.py)

## Run

From repo root:

```powershell
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror `
  -Iexperiments/shortref-2027-01-01/contract `
  experiments/shortref-2027-01-01/contract/test_contract.c `
  -o build/test_shortref_contract.exe

.\build\test_shortref_contract.exe
.\build\test_shortref_contract.exe --write-fixtures `
  experiments/shortref-2027-01-01/contract/fixtures

python experiments/shortref-2027-01-01/verify/oracle_contract.py
```

Latest receipts:

- C normal test mode: 66 checks / 0 failures (`receipts/test_contract.txt`)
- C fixture-writer mode: 67 checks / 0 failures (`receipts/test_contract_fixture_write.txt`)
- Python oracle: 70 checks / 0 failures (`../verify/receipts/oracle_contract.txt`)

This is not production wiring. It proves the wire contract, canonical registry
ordering, explicit misses, exact descriptor framing, checksum mutation detection,
and byte lookup against a small synthetic store. Real `.tesspack` bytes and GPU
resolution remain WP3/WP4/WP5.
