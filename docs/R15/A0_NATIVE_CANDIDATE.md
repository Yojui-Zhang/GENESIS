# R15 A0 native engineering candidate (pre-execution)

This is source only. No A1, formal world or learning claim. Prospective native ABI: `docs/R15/A0_NATIVE_PROTOCOL.md`; separate real rollback test: `docs/R15/A0_NATIVE_TXN_CONTROL.md`. Source and sole public stimulus are frozen before any compilation/test. Positive and negative operations in the single public run share neither the answer set nor private scoring code with the actor.

Only the root can issue the serial compute lease. The fixed public command when granted, from this worktree, is:

```sh
/usr/bin/python3 -B scripts/r15_a0_native_session.py --cases "$PUBLIC_CASES" --work "$NEW_LOCAL_RUN" --lease "$ROOT_LEASE" --cpu-ids "$ROOT_CPUS"
```

The session compiles a standalone 16-byte sensor/4-byte intent policy; one C++ world; a separate fault binary compiled from the same authority source (the injection is absent from the normal binary). It runs the 20 public cases once, the independent post-INSERT failure once, then reads those immutable artifacts for custody only. No command can fetch data. Parent holds/assigns the larger shared budget; local cap 1,200 s, 2 CPU, 2 GiB tree, 128 MiB new. Session and work dir must be new. The fixture hash is independently pinned by the session and included by the numerical driver. Stdout/stderr and unmodified failures retained.

Key products: `shared/{trace.jsonl,run.json,db/*.sqlite,policy-transport.bin,policy-process.jsonl}`, `fault/{txn.sqlite,fault.json,policy-transport.bin,policy-process.jsonl}`, `bin/{r15-a0-*,BINARY_SHA256SUMS}`, `logs/{build,cases,fault,custody}.{stdout,stderr,outer.json}`, `logs/tree.jsonl`, `admission.json`, `files-before-session.json`, `session.json`. Each real policy exchange is appended as the raw input and raw output frames in invocation order, distinct from JSON reporting. Only anonymous, separately reviewed evidence may leave the local research environment.

SQLite DELETE/FULL, all statements/connections closed before hashing, no WAL/sidecar accepted. `tests/test_r15_a0_native.py` verifies all 20 original DBs via mode=ro&immutable=1 without rerunning experiments. State is three big-endian binary64 x,v,m. Digests are framed fields (4-byte big-endian length followed by bytes) in `r15_a0_native_io.hpp`; ancestry binds original request, canonical JSON payload, state, true I/O and private chain. Derived read-only sensor samples can be reconstructed from committed revisions after restart. Rendering here is a 1D front/rear projection, not pixel or photorealistic evidence. No privileged host-isolation or resistance to hostile binaries is asserted.
