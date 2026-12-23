# R16 N RETURN | READY for independent review (no promotion)

**Decision:** retain the conservative conditional meter and its abstentions for engineering review only. This does not establish real-world coverage, physical calibration, transfer, product safety, learning or a world commit. Q and I were not inspected. No R15/A3/P1F/A4 run, new model, external data or paid inference.

| Recovery point | Native branch commit |
|---|---|
| Common BASE | d6e7b59e67e9f8a1984792f391bbfd8f99fddef1 |
| Preregistered PLAN | 1752471cc0cbcaabd09f7adfa95a91d769216345 |
| S0 native protocol + smoke | 49c2f68d2cebe59cdb0d328c95dcce0061c232c2 |
| S1 complete implementation and exact public outputs | fdcbf125eed12a11029c0cd9a1e5fec2096114f7 |
| First immutable S1 SEAL | cace864b93fdb7b8dbd7a118e87fe79b7be972c9 |
| S2 binding and independently replayable tables | c4b570585974bbdb9f978cae1bbfe7e8f6c74fba |

## Decisions and counterexamples

- The full-mesh Sweep/projection is an exact-geometry reference, not a visible sensor. N's CLI receives only the frozen public protocol. Identifier choice changes only the echo. No hidden capacity, world operation or contact signal.
- For a minimum point the nearest sample is <=d/2 away; Lipschitz continuity and bounded read error give the stated lower bound, and the least sample bounds the minimum from above. All pairs must be feasible before the coverage check. Two adjacent comparisons alone would accept `100 104 108` with d=2,e=1; the end pair refutes it. A contradictory uncovered row is REJECT, not UNKNOWN.
- Integer nm removes ambiguity at the existing 0.1 nm engineering tolerance: lower equality is **not** a PASS; upper equality is FAIL for the requested clearance. On public rows, 17/17 statuses, reasons and numeric bounds match preregistered/manual controls. 3 supported PASS + 4 supported FAIL; 5 OVERLAP + 1 UNCOVERED UNKNOWN; 4 malformed/inconsistent REJECT. No observed unsafe definite, invalid acceptance or ID/order dependence. Always-UNKNOWN has zero supported classifications; contact measurements are absent (not scored).
- The five OVERLAPs are not five wrong answers. For flat rows `overlap_flat`, `lower_eq`, `pass_wide`, and `fail_wide`, a constant upper profile and a lower profile dipping at the midpoint can give opposite outcomes. The `slope_eq` row is a **real missed opportunity**: with d=100,e=10 and reads 0,120 the endpoints must be 10 and 110, and the Lipschitz constraint is saturated. Thus the minimum is 10>1 while the prescribed conservative lower bound is 0. Do not tune on this row. Uncovered means no full-section evidence; this fixture supplies no product authority to assert coverage.
- Eight fatal-batch cases returned nonzero with **empty stdout**, 16 distinct malformed rows rejected, 17 reordered/renamed IDs preserved per-row answers, 18 error-widening transitions never increased certainty. The 64-row, 1024-byte, 32-char ID and 33-read boundaries were tested. Empty input yields zero rows, not a passed integration batch.
- Synthetic S2: same/view/goal reused the interval (3/3 matched full fresh recomputation); the new target moves PASS to FAIL. Mesh/axis/scale/coverage/calibration/expiry all invalidated, and another reader was denied (0 stale uses). Five additional controls cover object mismatch, premature time, absent grant with mismatched geometry, invalid goal and unverified coverage (0 stale). Details in the two TSVs. Actual trust, occlusion, scale lineage and real physical observability are **not tested**.

## Reproduction and cost

Linux, nonroot, Clang 10.0.0, C++17, GNU ld; isolated worktree, no GPU, downloads or prebuilt program. Run at the S2 SHA or later:
```sh
/usr/bin/python3 -B docs/R16/N/run_native.py s0
/usr/bin/python3 -B docs/R16/N/run_native.py s1
/usr/bin/python3 -B docs/R16/N/run_binding.py
```
The first S1 and S2 captures added `--save-actual` to create receipts exclusively. Replays omit it. All three first runs and one final replay from the real entry points passed. First run wall: S0 1.2850 s, S1 1.0863 s, S2 0.7532 s. Three final replays together: 2.54 s enclosing. The supervisor verifies one CPU and a denied child fork in each phase; it and its only direct child each have hard address space <=448 MiB (aggregate <=896 MiB). Largest conservative observed sum of per-process RSS highs across firsts/replays: 119,876 KiB. Temp build allocated at most 212,992 bytes; the native program links no world runtime.

At S2 checkout was 37,838,848 allocated bytes including BASE; separate worktree metadata 110,942 logical bytes and 44,595 bytes of exclusive Git object payload, with allocation/index/receipt margin: **charge <=44 MiB** including temp build, below 144 MiB. Native command time through full replay is bounded by **120 s** conservatively charging even setup, transport and tool overhead (outer measured calls sum about 91 s, including attachment and initial sandbox failure); final audit, commit, fast-forward push and remote verification reserve <=60 additional command-seconds. Thus <=180 s charged/reserved, not a claim of 180 s actual execution. No extra budget borrowed. Commit hashes returned separately to avoid self-reference.

**First environmental error:** the default local shell sandbox failed before project execution (missing bwrap); the user-authorized reviewed local command path worked. User-systemd memory limits were separately probed and found ineffective here, so no native job relied on them. No native contract failure, acceptance relaxation, repair, paid call or GPU run. Other host/toolchains, production authorization and real-world observations remain unverified.

S2 SHA-256 at the pinned commit:
```text
0f812ca27b256e76e190a607ce26c223027d8c6420d81383595ff24c22eb4bb5  docs/R16/N/binding.tsv
e1298d37f18b1aefd7320b3761fc5d661bacc166708aa38377afb5b11252c32e  docs/R16/N/binding_extra.tsv
421a1bfd5be8dca5cfd24bd94f1d096213774c32ec56a9ec7838f5af9281467a  docs/R16/N/s2.receipt.json
```
