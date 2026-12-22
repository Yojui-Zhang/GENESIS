# R15 A0/N1 · native engineering return, not an independent score

Frozen native source `40e9a2083efeed3d9341bc050b50be15af3dc274`; sole public fixture `8376a7f2498e824c837c22f23c419a43e5a1b04db8befc2756ad86ba5cf270a9`; root admission and separate post-INSERT witness preceded execution. One first-pass public native invocation, no retry. 20 independent per-case databases; 223 operations + 20 initial rows = 243. Trace statuses: 222 OK, 20 REJECT, 1 idempotent REPLAY. 140 stored snapshots including the 20 initial states. There were 43 actual standalone policy exchanges; each produced 16 sensor bytes in, four action bytes out, exit 0. A later read-only custody pass found that the retained DB wire columns, trace and raw transport matched. These are completeness/engineering counts; only the independently frozen Q oracle can score the causal controls.

The extra A0-TXN-FAULT1 used a distinct database. After a real SQL INSERT but before COMMIT, writer saw 3 rows / 1 N·s / new request; concurrent read-only connection still saw 2 / 0 / no such request. Deliberate failure rolled back; both immediate and reopened snapshots remained 2 / 0 / absent with the original private and event hashes. Normal retry advanced once to 3 / 1 / present; identical resubmission returned the same prior revision without a second commit or actor call. The fault executable is not the regular world binary and is not counted in the 243 rows.

| Original local receipt | SHA-256 |
|---|---|
| Canonical 22 originals: 20 complete SQLite DBs, run + trace | `fe8921bf168158b13cb9d99c398ca659bf9ab1d785965e924c89964f6c9257ae` |
| run.json | `6bc0f8042ad62ecc8bd50ca0ef7494f80ae9b80e8dc1fdded99fa74eb823f105` |
| trace.jsonl | `339bb842c0ee1919a2b99452332fbf96f439ad1bb6ff49a88fcf6939e6f4c112` |
| real policy binary / raw transport | `7f39943dad07042faf8ec54c0b3389fb0f8143770ff88b31f5483b444b8ed8f7` / `1701b7a774b13b1d5d4141b3da95367b33db4328dde26aa48d3a5526720a52ba` |
| real world binary | `1047693580bf0a6f8f4039cca65830afa0830f53625ac84b95e423c4dfbe13a6` |
| independent fault-mode binary / fault receipt | `cb42939160db8707a84d92b316ab5f1b02dad09864f8e923b21951c035713d9c` / `62205551abaf0d5918981c709762f9107c4dd0d20d986f1ae8b29813173175b4` |
| session receipt / external process evidence index | `a2e5d9898926b1a1d6dc089a9bddf38eacda23a29a5e4db387bb38211356d198` / `04f38cc490afe87f5a91701e35a608523b277d725a045797bf93221017ea1fcc` |

External wall 20.76 s, four stages (compiler, one shared run, one separate fault control, read-only custody) each exit 0. Recorded peak tree memory 339,951,616 B at compilation; the meter uses 4 ms RSS sampling plus kernel child high-water, not an exact instantaneous sum for all short-lived processes. No storage transfer, GPU, training or production writes. Local outcomes: 48 inner files / 1,108,870 B and 9 outer files / 3,990 B. All ten frozen source, protocol and how-to files: 57,034 B (54,422 charged by runner plus 2,612 B README). Total **1,169,894 B** logical before this return document; includes raw evidence and original frozen code/docs, excludes pre-existing checkout/system libraries and Git bookkeeping. Byte-level originals remain local. No general-purpose agency, intrinsic motivation, perception/identity transfer, M1/M2, A1 or production authority follows.
