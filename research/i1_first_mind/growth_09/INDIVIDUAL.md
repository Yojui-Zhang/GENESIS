# GNLE-07 · private research individual

The owner is a stable unsigned 64-bit identity, independent of a particular generated world. A new world can start only before the first episode or after a terminal one, with a different world ID. New episodes reset private spatial memory, pose, current receipt and episode cost/steps; they do not reset lifetime steps, actual entry count, or any acquired First Exact values. This is a resource-bounded navigation individual, not a language model, a claim of subjective experience, or owner-private Genesis-01.

## Decisions, experience and the control

1. Read only the stored matching 5×5 body-relative public observation (surface, actually visible walls/objects/stations, hand, heading, horizon and Carry task). The map is remembered in a world-aligned relative grid, initially centered at the world's starting position; no absolute board or law reaches the decision. Preserve occluded cells as unknown. On a decision, the existing Navigator ingests visible cells; on receipt it advances relative position only for a confirmed movement. The latest projection is retained separately: after a Pick the last pre-Pick map can still show the item until the next normal observation ingestion. Saving does not give a free perception or force a decision.
2. The unchanged finite First Exact implementation is **arm 4** (arm 3 is cell mean). Index = 3×prior hand occupied + surface. An unobserved entry costs 3.5 *in prediction*, not as a world charge. Each confirmed move records its actual expense/count, with the first observed value retained; a legal no-move charges one but adds no cost experience. Initial prescribed exploration uses unchanged unit-cost navigation with actual per-owner coverage; held navigation uses the owner's current predictor. No law injection, answer key, action replay, teacher or counterfactual learning.
3. A registered pending commit must match the accepted base and terrain receipt, old owner, step, hashes and action. Check the pre/post public motion, orientation, transfer, cost/time and terminal flags; only then update experience. Save refuses pending work. The last accepted event is represented by its actual precommit, before hand/front surface, actual expense/moved and post-projection hashes; the full current observation, step/cost/terminal and world ID supply its resulting state. The two hashes are corruption/equality aids, not authentication.
4. The C2 comparison is a separate, **nonpersistable** individual copy made only just after the paid successful nonterminal target Pick. It preserves the cut's own spatial map, observation/task/hand, world cost/step, lifetime and last receipt, but resets its six learned cells only. Subsequent genuine C2 receipts can teach those cells again. The C1 instance is not mutated. This intentional removal is not normal restoration.

## Canonical payload (all offsets zero-based; LE)

| Offset | Data |
|--:|--|
| 0 | `GI7`, one-byte version 1 |
| 4, 12 | owner and world ID (u64 each) |
| 20, 28 | actual lifetime accepted actions and successful entries (u64) |
| 36, 40 | current episode step, total cost (i32) |
| 44, 45, 46 | success, terminal, has-last (strict 0/1) |
| 47 | 107-byte local observation: direction, initial direction, hand, remaining, task, target object, target station (1 byte each), then 25 four-byte cells [wall+1, station, object, surface+1] |
| 154 | if has-last: 49 bytes = owner u64, step i32, base pre-hash u64, action u8, terrain pre-hash u64, cost u8, pre-hand u8, front-surface+1 u8, moved bool, base and terrain post-hashes u64 each |
| next | model length u32=32; version=1, arm=4, six [count u32, first expense u8]. Unknown encodes exactly zero/zero; a known value is 1..6. Sums/initialized are inactive, deterministically zero/false. Count cap 65,536 per condition. |
| next | navigator length u32=2,503; version, x, y as u8, then 625 four-byte cells in relative map order. `relative_pos()` = {x−12,y−12}, with north −y and east +x; check against the current bodily position minus initial physical start outside the actor. |

Private payload is 2,697 bytes before the first decision, or 2,746 bytes with the last receipt. Exact encoding compares full semantic state, not discounted prediction alone. Version/role/IDs/lengths, legal unknowns, nonnegative time/cost and tally, visible current projection, postchecks, sensible pose bounds and record consistency are checked before returning a restored owner. Matching with a world uses only the public observation, expense and terminal flags; detached world decoding and conservation belong to the trusted evaluator. Not an adversarial-authentication mechanism; changing both histories coherently is outside this test.

The resident individual (including the existing fixed Dijkstra workspace) is reported by `private_bytes()=sizeof(Individual)` and constrained at compile time to ≤64 KiB. No heap/index/serial/distances, pointers, raw C++ padding or alternate world state enter the stored private payload. Scratch is recomputed when the next real decision invokes the unchanged search; encoding/decoding generates no action. Byte accounting for joint files, evaluator buffers, and process resources is separate.
