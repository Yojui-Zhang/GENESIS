# GNLE18 isolated single native build

The new source is the six-file unified diff `native_overlay.patch` plus `body.cpp`/`body.hpp` and evaluator-only `control_authority.cpp`/`control_authority.hpp`. The original world/terrain/carry directories are not changed. The two SHA manifests pin all 13 input and output files; the remaining seven files are byte-identical copies. `prepare_native.py` materializes only one new exclusive, off-repository directory, without network or native activity; changed source paths are whitelisted and every file is hash-checked again. Save its stdout, manifests and patch with the formal originals.

From `growth_20` (formal launcher only), once, before compiling the single authorized target:

```sh
python3 prepare_native.py "$OUT/native-src"
```

Use `-std=c++17 -I "$OUT/native-src"` and exactly these native translation units, plus the stage's one evaluator and policy code:

```text
$OUT/native-src/native20/growth_09/world.cpp
$OUT/native-src/native20/growth_09/terrain.cpp
$OUT/native-src/native20/growth_09/learner.cpp
$OUT/native-src/native20/growth_10/adapter.cpp
$OUT/native-src/native20/growth_10/meaning.cpp
$OUT/native-src/native20/growth_13/carry.cpp
growth_20/body.cpp
growth_20/control_authority.cpp
```

Do not also link/include old World/TerrainWorld/Carry classes. Actor navigation is the same owned Carry map, BFS, native public observations, hand and receipts. Only the birth-relative route-to-source helper is added. Native DRAW is a distinct seventh opcode; the existing native `World::apply` accepts it only at the original birth cell in a live Carry body with an empty hand then advances its ordinary clock exactly once. The enclosing TerrainWorld preflights the unexposed exact actual tariff, vetoes funds/net-invalid cases before `Carry::begin`, independently rechecks before the original physical commit, then debits the same fee and updates original native counters/conserved source. D aliases the actual native charge aggregate. The finite world stock, individual reserve and draw count are saved in the isolated terrain schema v18; body snapshot routes through validated canonical native restore and rejects spent disagreement, invalid conserved vectors, phantom/missing draw counts, stale current public state, foreign owner/world, and denial-guard disagreement. This is integrity/consistency, not authentication or global rollback prevention.

A genuine resource denial latches an unchanged-cut refractory guard, saved on reopen; subsequent different blind action probes at the same cut are barred. Receipt fee is zero on refusal and the hypothetical tariff never leaves authority. A repeated stale commit cannot spend twice. Deterministic mechanical controls instantiate a documented explicit non-cohort map through the *same* authority with real birth R/S/D and native moves. No reserve/stock/clock mutator exists. The formal runner calls `authority_control_row(i)` for i=0…8 exactly once, flushing each original before the next; do not also invoke convenience aggregates. Four genuine/forged case-6 buffers and exact guarded/post-DRAW restore pairs are exported for independent byte-level audit. Per-action before/after authenticated-by-identity state, canonical physical hashes, body hashes, returned codes, steps, fees and transferred quantity are available in `trace`. Hash is a nonsecurity checksum: compare canonical bytes in verification.
