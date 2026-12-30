# NC32 independent raw-only audit 01 — C01–C04

**Disposition:** PASS for these four bounded candidate operation cases, not formal First Mind acceptance, human usability validation, generic semantic understanding or world operation.

Raw source commit `7e694bf7380ac15678edb7654e8452b0fe50a2c4` (unchanged). Audit on the exact frozen `cases.json`, `originals/activity.stdout`, four normal child command/stdout/stderr/exit archives, and relevant manifest records. The independent Python stdlib read-only audit was invoked once via an inline heredoc; no separate script file was created. This note records its actual method and terminal result rather than reconstructing or rerunning it. The auditor did not read or use `grade.*` output, the existing grading model or driver implementation, and did not build, execute, replay or edit the candidate/raw sources. No post-result fixture change.

## Original custody

- `cases.json` SHA256 `c4a4e09fc06d79ce098be923636ff5f7fd74109415196014192245464c032ebc`.
- `ORIGINALS_SHA256` SHA256 `10e20b23827a6f9823cca877b28d5eedafcab0c4550d4cc9e05e6568e8f48a0f`.
- `originals/activity.stdout` SHA256 `d52c07aff9c537b32556ca607b8bd126aab2889b4ac8767437ed1dfacc021432`.
- Verified 21 relevant raw manifest entries and one case input pin; all 60 operator command commits, receipt stdout byte slices and terminal result hashes, order and exact frozen expanded commands. Four genuine independent normal child PIDs, all explicit exit rc0, empty stderr, no trailing unaccounted bytes. 149 native JSONL rows in the four cases.

| Case | PID | Commands | Native stdout rows | Command SHA256 | Stdout SHA256 |
|---|---:|---:|---:|---|---|
| C01 | 507874 | 13 | 29 | `5fe85d5083b062964a0033c12bdc8088e4948559fad87c8d5764c6faf44e1c25` | `14936b199161a4dadfd93e6c812ca9f9fc34fc013367e87a388cb8159f5b7a69` |
| C02 | 507875 | 13 | 29 | `81da0e6af3c548b1c2e0d6e5e058f53912601fbb38770c5f79664e1088ea3ca4` | `b9517e461038f23b877f95498ec3edf97fefd60600b4db4210ec83fea2d6b7e4` |
| C03 | 507876 | 17 | 47 | `4c6f145b2d94ec7845ce56564cdade3871b18572bfcf7032d8c43a4dac7fdb13` | `8c4e53bf124cf4c06216ecbeb1a6c05fcdfd89a2ef468458b73d023cdb2f424d` |
| C04 | 507877 | 17 | 44 | `0fdff8965c69ce59d01e3780ca07d27840ea774fb62851454c9cc4e391217a97` | `9660c08f3b915295b0e69cb7373885802205326a0c2a34feb358fa4de14d7d61` |

## Independent method and actual result

Read exact line bytes and verify SHA256 against custody metadata. For every frozen authored command independently compare exact expected status, step count where specified, required/prohibited events (typed recursive subsets), and explicit state paths. Resolve `$Q1` only from actual previously emitted paid native question receipt. Starting from actual blank owner, reconstruct only operator-observed exact phrases, native retained need order/count/status, recent list, known jobs keyed by genuine input ID and inclusive deadline, grant/spend/serial/pending custody, and native action history. Verify commit precedes receipt and all owner/epoch labels match actual selected identity. Apply no guessed operation to unknown demands. Accepted actual WORK item must be earliest lawful queue job, same retained exact mapping, unique ID, timely, passive with no source/confirmed effect/cost; `valid_work` only on accepted functional receipt. Paid TEACH only actual existing retained unknown, real decrement, serial and current question ID. Direct teach/correction only from actual operator receipt; correction resets the affected binding counts, not global function history. Accepted answer matches actual current pending question, changes mapping but no retroactive queue; rejected old response unchanged. Exact per-command state check for masks, queues, counters, learning summaries and correlated answer/correction provenance, `G=S+A`, Native/state caps, idle/refusal identical state, no invented source/world/confirmed experiences. The audit is external reconstruction of immutable observed receipts, not another actor execution.

**Actual terminal audit:** 1,109 independent assertions; 0 errors. 60 commands: 49 accepted, 7 idle, 4 rejected. 15 actual observed demands: 8 known, 7 unknown. Three explicit grants, three actual paid teaching requests, three valid answers; all three spent with no refunds. Eight actual WORK attempts: seven accepted, one honest UNKNOWN. Three direct teaches, two corrections, one refused same-op correction, one rejected duplicate/stale response. All seven idle operations exact unchanged. Peak actual own 2,445B, management 2,053B, shared 40B.

| Case | Actual steps | Known / unknown observed arrivals | Grant / spend | Actual WORK receipts (arrival ID, op, status) |
|---|---:|---|---|---|
| C01 | 2 | 1 / 2 | 1 / 1 | 2 STATUS accepted |
| C02 | 2 | 1 / 2 | 1 / 1 | 2 RECALL accepted |
| C03 | 4 | 4 / 1 | 0 / 0 | 1 RECALL unknown; 3 STATUS accepted; 4 RECALL accepted; 5 RECALL accepted |
| C04 | 3 | 2 / 2 | 1 / 1 | 2 STATUS accepted; 3 EXPLAIN accepted |

C01 A and C02 test: blank independent owner, unknown demand, one actual paid QID serial1, exact authorized answer, idle before second actual input (no backfill), then exact job ID2 lawful accepted STATUS/RECALL; distinct similar phrase remains unknown; idle and unsupported command rejected. C03 B: genuine direct mapping to RECALL with no retained own history yielded `no confirmed own experience or retained learning summary` on actual ID1, valid false. Then actual unknown/directed STATUS/work ID3, actual correction, idle, future exact ID4 RECALL accepted; same-op correction rejection leaves state unchanged. Later original ID5 RECALL accepted from actual retained learning summary; prior honest UNKNOWN preserved in native counters. C04 A: unknown/directed STATUS/actual work ID2 accepted, correction to EXPLAIN, idle and future ID3 accepted; paid unknown retained question then explicit STATUS answer, duplicate same ID with RECALL refused, unchanged, idle no retro-work. All accepted RECALL/EXPLAIN claims tied to actual retained learning summaries, never to nonexistent confirmed external experiences.

## Boundaries

This lane scopes C01–C04 only. Persistence dual-owner and capacity/partial-save controls handled by other audit lanes. These cases establish only limited exact-binding and truthful native action behavior under this independent synthetic operator workload and resource caps. They do not establish arbitrary-language generalization, subjective awareness, autonomous world interaction, real-human usage, safety against adversarial process/file rollback, or formal architecture acceptance. No new study, rerun or threshold change authorized.
