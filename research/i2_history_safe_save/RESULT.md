# H2 — JSON_SAVE_BUDGET_GUARD_HELPER_PASS
2026-12-30 Taipei. Ordinary offline engineering, exact primary v1.8 GO, only the real lower-level JSON save helper and actual isolated temporary file operations. No world steps, Runtime/CLI load or authority. Root and three independent source/raw reviews. Stop after this batch.

## Decision and observed result
The same-head conservative upper bound separates definite over-cap, sufficient step budget, and UNKNOWN; former writer blindly replaces existing files. The candidate protects existing destinations for both non-FIT statuses, permits an explicit new archive with distinct warning, keeps normal FIT save and exact historical JSON encoding. New destinations publish closed/fsynced same-directory temp via atomic hardlink (no clobber), without fallback. Existing FIT remains ordinary trusted single-writer atomic replacement. No journal change, no extra physics or cache, no automatic setting increase.

| Case | B source original | C candidate actual |
|---|---|---|
| A root periodic0..3600 | replaced | FIT U3600, exact1760B legacy replacement |
| B current3601 | replaced | EXCEEDED, ValueError, exact24B prior preserved |
| C named3601/current0 | replaced | EXCEEDED, ValueError, exact prior preserved |
| D distinct heads1+1, cap1 | replaced | UNKNOWN U2, ValueError explicitly cannot prove fit, exact prior preserved |
| E aliases+active root1 | replaced | FIT U1, exact270B legacy replacement |
| F new paths, B/D metadata | saved | exact1814B and243B bytes, distinct EXCEEDED/UNKNOWN RuntimeWarnings, no overclaim |
| G preexisting publication destination | replaced | actual FileExistsError, prior intact, no temp residue |
| H 11B partial temp observed; deliberate OSError | prior intact/temp cleaned | same |

Seven save fixtures identical B/C; all inputs unchanged. 8 named cases/9 observations each, 3 expected non-FIT overwrite rejects, 2 warned archive successes, actual no-clobber and writer abort controls. Each of the 18 real isolated scratch destination bytes matched raw output by independent hash. Raw includes exact metadata, prior and after UTF-8 bytes, errors, warnings and partial temp evidence; scratch data remains local/untracked, fully represented by immutable raw.

## Provenance, source and budget
- Prereg98e30c7d7f191ff11c377461a037603ccb442a62, old freeze48e1c568 unexecuted (negative-capture refinement only), B final freeze f19a7094ccfe14646a597287d2f4c2f81403f9d6, B original archive7cdff91cad75209ffc1a673dc675d69b6370d353.
- C exact freeze45edb4c64549fd178f80789de157791c2839b3b7, C originals43410ea42119aedfd42b90705b80360f864d0a72.
- B15 rows20150B SHA12dd9d084163790b9d837636702cb85a5519472a54db0228a91062fe896abd92; C15 rows18975B SHA6ce8d6439d2d5f04395f637445ad8852770ce6b2ecb661f71f1a49a4d953efcf; no stderr, exit0 and exact once markers. Every one of 12 original files verified.
- Both 39-path freezes identical except three production digests: Timeline cc1232f5ff4729ddfbf7fde9c25e9901b3754b4ab7ac0afe07d0db9962721458, io975a179afe27685dabfbfea0a4c10096f20c1b7f24ee9499384937c19fbb2681, runtime8768e0c357472ffeb7f04a222666022d811afcb5c4468a6aeaf74955a40b05d7. Timeline class methods (including H1/03-B′) unchanged; Runtime JSON else one dump passes local max_ticks, journal path unchanged. Exact +59/-9.
- B worker .232655/launcher .165586s; C worker .234991/launcher .213649s, total .846881 CPU seconds, worker wall sum .523784s, max per-role RSS46212KiB; C peak sampled allocated233472B, before accounting237568B; evidence and scratch <8MiB. Ordinary single CPU, AS256MiB per process, no aggregate PA claim. No rerun.
- Primary v1.7 turn01a2c561-9274-7991-b05b-94e9cad096a6, v1.8 turn01a2c564-d9ba-73f3-ae8d-5492540960f9 explicitly accepts UNKNOWN legacy overwrite compatibility change. H1 source-only preview7b01a6b8 deployment HOLD. Gemini H1 dissent retained and primary rebuttal documented in recovery index. No main changes.

## Limits and next step
The U proof is a sufficient solver-step bound for trusted valid live dump and deterministic backends, not semantic validity, actual recovery or arbitrary malicious inputs. UNKNOWN may represent a perfectly restorable history; preserve old path, choose new archive or explicit trusted loader budget. No full Runtime/CLI qualification (torch dependency not substituted), live DB, physical backend, full regression, general filesystem compatibility, attacker-controlled directory or concurrent overwrite CAS/power-loss resilience. Formal deployment/HOLD and AL-1.4/M1/M2/First Mind/First Genesis remain unchanged. Recommend primary review of three exact source paths as separate rollbackable candidate; close history/save engineering work, no H3/H4 defect hunting unless actual direct data risk. Resume qualified source/environment and individual causal action/learning work.
