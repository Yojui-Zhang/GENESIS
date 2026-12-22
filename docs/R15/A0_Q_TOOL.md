# R15 A0 Q / independent source handoff (before the first permitted execution)

Frozen design: `c6c61328f6e7f4a17e526aea9bb5bb08370187af`, public ABI `5a37b0c46833c18c9392b7c1dc294dcab5eeb3f3`, Q fixture/plan `d6a4ca56f3e7e42eb97d1f35a504509b8ba095ec`. The authoritative physics and numerical gates are in [Q core](A0_Q_PROTOCOL.md) and [fixed fixture table](A0_Q_FIXTURE_PROTOCOL.md). Implementation is two standard-library Python files: `scripts/r15_a0_oracle.py` (independent Fraction/direct-impulse-history sums, actual SQLite, captured binary policy I/O, original evidence) and `scripts/r15_a0_q_envelope.py` (serial external limits and receipts). No native/peer solver import or execution. The 243-row expected status/reason ledger is separately sealed at `53fabcdd67c72750d7eec63d5da6ddcbf974396184e278fef99a71b335bde7da`; never supply it to the actor. No outcome is claimed by this handoff. Do not run either tool before the root's written Q compute lease.

**Byte-level refinement supplied by future producer before Q was coded**: root init record revision=1 parent=0 tick=0, request ID bytes `_GenesisRoot`; `payload` UTF-8 compact JSON object with exactly `initial` and `op:init`; init force/effort zero. For committed steps, payload is the whole validated operation; struct values are three big-endian FP64 (x,v,m). Nonpolicy in/out fields are **zero-length BLOBs**, not NULL; genuine policy fields are the lowercase ASCII hexadecimal of the original 16/4 bytes. All event/private/world hash fields are 64 ASCII lowercase hex BLOBs. Q verifies semantic JSON including bindings against the actual source payload, independently pins the original file bytes, checks initial/quantitative facts against the independent fixture, and compares canonical stored causal/private commitments across matched schedules. It does not claim to re-derive unspecified serialization-to-hash functions or the absence of all OS side channels.

**Outer originality seal**: root independently pins precisely the following 22 native files, using only files already finished by N, and sends Q the separate 64-hex result. Within the native product root:

```sh
(LC_ALL=C sha256sum db/*.sqlite run.json trace.jsonl | LC_ALL=C sort -k2,2) | sha256sum
```

The inner canonical lines are `<lowercase whole-file SHA256>  <relative path>\n`, sorted lexicographically by ASCII relative path; the outer SHA covers those 22 ordinary lines, not the shell's displayed filename. All original per-slot evidence stays local; DB set must equal the 20 fixed case IDs (no active journal/WAL/symlinks). The Q wrapper will not launch or supervise the native tool. Extra native engineering / rollback monitor files are distinct, not silently counted in this 243-row sensorimotor result.

**Approved receipt command only after written lease** (run from Q tree; replace ANGLE blocks with authorized exact originals; no package install, emulator or GPU). `FRESH` must not already exist; its parent must exist and be outside N's immutable evidence. The root notes any outer command-launch failures, prior runs, wall and bytes in the aggregate A0+A1 account; this wrapper cannot retrospectively find costs of somebody else's work.

```sh
taskset -c 0,1 /usr/bin/python3 -I -S -B scripts/r15_a0_q_envelope.py \
  --lease-id <ROOT_SINGLE_Q_LEASE_ID> \
  --cases configs/r15_a0_public_cases.json \
  --ledger <Q_CUSTODIAN_FROZEN_STATUS_LEDGER> \
  --actual <SEALED_NATIVE_ORIGINALS> --actual-files-sha256 <ROOT_22FILE_SHA> \
  --out <FRESH>
```

If CPUs 0,1 are unavailable, use only an independently approved pair within the process's actual affinity. Mode selection inside the envelope is fixed: `selfcheck` first on synthetic Q-only rows/SQLite with positive and tampered controls; only if it returns 0 does a single original `score` run. All false controls are engineering tests, not additional scientific cases. The evaluator itself is also callable with `selfcheck|score --cases … --ledger … --lease-id … --out …`; actual score additionally requires `--actual … --actual-files-sha256 …`. Do not use a direct invocation to bypass the envelope, the stop, the cost limit or the registered serial lease.

**Outputs and status.** `selfcheck/controls.json` and `evidence.json`; if selfcheck permits, `score/expected.jsonl` (private until outcome), `comparison.json` (all 243 IDs or marked missing/NOT_RUN, cross-controls, per-unit numerical errors, source errors, expected rejection counts) and `evidence.json`; backing raw stdout/stderr and `outer.json` in the fresh root. Source/ledger/fixture and original/output hashes, CPU times/affinity, wall, sampled total RSS and conservative per-process high-water upper bound, sampled peak/final output bytes, return codes are reported. The envelope admits only itself plus one Q child. `PASS_PUBLIC_A0_ONLY` means Q's frozen public interface comparisons pass, not an external release. A failed, unknown, absent, insufficiently verifiable or extra record is not success. Never rerun N, never overwrite evidence, no A1 or M2 decision from this program.
