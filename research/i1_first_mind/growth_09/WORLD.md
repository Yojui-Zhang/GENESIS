# GNLE-07 canonical world state (evaluator only)

This is a local copy of the existing GNLE-01 World and GNLE-03 TerrainWorld. Physics, costs, observation projection/redaction, action acceptance, the unchanged generators and structural/oracle methods are not reimplemented. Only semantic world snapshot access was added. No policy/actor can inspect the payload, immutable layout, hidden objects, terrain or cost law. The evaluator binds a nonzero stable world identifier into the physical world exactly once, while the native step is zero, via `bind_world_id(world_id)`. The private resident ID survives the physical world's normal copies and is initialized on restore from the separately verified expected world ID before mutable state restoration. The joint writer owns the envelope (including semantic generation and accidental-corruption checksum), and cross-checks physical world identity with the actor's independent identity and lawful view. The native world owns the stable individual ID. Both IDs are exact unsigned 64-bit values, not process IDs or pointers.

**API.** `TerrainWorld::export_state(expected_world_id)` returns canonical bytes only when the expected ID equals the physical world’s existing resident binding. It never stamps an actor-provided ID into an already-running world. `TerrainWorld::restore_state(bytes,expected_world_id,expected_owner)` returns a new validated value or throws, leaving any caller's previous value untouched. The two native World continuation helpers are evaluator-only; they transfer only the native mutable portion and immutable baseline checks within the TerrainWorld codec. No pointer bytes, C++ object representation, next action, RNG state or complete episode log are serialized. Restoring a value does not call `generate`, `oracle`, a search planner, `apply`, or advance time. The native constructor establishes original immutable walls, stations and the conservation inventory from the saved literal birth layout, not a seed or the current scene. A token may legitimately be dropped onto a station.

## World payload v1

Offsets are **relative to byte 0 of the world subpayload**. Fixed little-endian i32/u32/u64. Flags are one byte, exactly 0 or 1. Cell order is row-major; entries/law order: hand empty then occupied; within each row surfaces 0,1,2. For n=7,9,11 exactly, N=n². No internal padding/checksum/trailing data.

| Offset | Encoding and meaning |
|---:|---|
| 0 | u32 world schema 1 |
| 4, 12 | u64 world ID, u64 native owner ID |
| 20, 24 | i32 accumulated true cost, i32 number of accepted nonmovement actions |
| 28..51 | six i32 actual forward-entry counts |
| 52..75 | six i32 stable true entry costs |
| 76,80,84,88 | i32 n, birth x, birth y, birth heading |
| 92,96,100 | i32 task (0 Reach, 1 Pick, 2 Carry), goal object, goal station |
| 104..104+4N-1 | N records: u8 original wall, station, object, terrain+1 (0 = wall; 1..3 = floor) |
| B=104+4N | five i32: current x, y, direction, held object, accepted steps |
| B+20..22 | u8 success, terminal, stopped |
| B+23..B+22+N | N u8 current token IDs (0 = empty); immutable walls/stations are shared with birth layout |

Exact size: **127+5N**, i.e. 372, 532 or 732 bytes. Remaining actions are exactly 128 minus accepted steps. Limits before accounting arithmetic: cost 0..768; nonmoves and each bin 0..128. Valid snapshots must also satisfy both independent equations: nonmoves + sum(entries) = accepted steps; nonmoves + sum(entries×corresponding law cost) = total. Each of the four existing stable movement laws is allowed. No cost resets or reconstruction from a policy estimate.

**Checks.** Original layout, goal pair, birth pose, object IDs 1/2 and station IDs 1/2 each present exactly once; walls/borders/surfaces legal, original inventory distinct from current map+hand. Body pose legal, hand/current inventory conserved (including tokens on stations), task win consistent with actual reach/pick/delivery, stopping/terminal/horizon consistent. At step zero we also require unchanged birth pose/heading, empty hand, no flags and original token placement. Export checks the saved original against the live native immutable baseline; restore validates the body and then both cost/count equations. This is semantic validation plus the outer corruption checksum, not historical authentication or proof that every malicious self-consistent replacement has a reachable past.

**Negative controls for joint runner.** After editing a separate legal fixture only, recompute the enclosing checksum. To isolate an actual conserving-ID failure at a successful pickup cut (tokens 1/2): set holding at **116+4N** from original 1/2 to the *other* valid ID (3-original). The new hand duplicates the other still-present map token and loses its original one; reject independently of outer integrity. Alternatively zero at this held cut leaves a missing token; a value 3 instead tests only range, not conservation. For a distinct debit contradiction, add 1 to the i32 total at **20** without touching the bins/count/step, or increment nonmoves at **24**: reject. Change world binding at **4** vs expected ID to isolate a wrong identity control. Other specified joint failure controls belong to the envelope/pending/atomic layer.
