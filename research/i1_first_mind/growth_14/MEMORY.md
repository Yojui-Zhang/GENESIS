# GNLE12: one personal activity and bounded movement history

**Purpose.** Remember a physical change that this individual made, so it can resume its already-authorized return task after a process exit. One external request is accepted after both objects are seen. The request has no coordinates, object order, route, map seed or hidden world goal. A single static activity kind means temporary borrowing; a grant tick and closure status bind it to this life. This is a persistent externally supplied goal, not a self-generated obligation.

## How an event is admitted

The recorder observes the real public Carry view and relative body before each actual operation. After native Carry.apply, Memory binds the actual paid effect to the same owner/world, pre-view checksum, actor pose, step and accumulated cost. Every accepted navigation or no-effect hand command advances the witnessed clock once. Only a real Pick with the indicated object present at the seen front, hand empty→object, front object→empty, and a matching held origin opens a transient record. Holding or navigating adds no completed event.

Only the following real changed Drop can append the event: identity remains bound, hand contains the same ID, destination is visible ordinary open floor, front empty→same ID, hand ID→empty, and the destination differs from the witnessed source. The event records sequence, activity, object ID, original witnessed source, witnessed new position, both native pre-action steps and post-fee totals, actual effect and the four pre/post observation checksums. Repeated picks for an already moved ID must start from its last observed placement. A paid failed attempt creates no event. Only the existing birth-relative observation frame is used; neither initial map nor evaluator truth is available to the historical selector. World time, steps, costs and hand contents are not synthesized by memory.

## Identical physical cut, different historical information

The single paid prefix is retained in full for audit and restart. At the branching point the controller gives the exact same navigator only the permitted, newly constructed view for its arm; no target cache goes into a checkpoint. Stored task, identity and observation fields do not encode destinations.

| Arm | Permitted historical payload | Rule |
|---|---|---|
| B0 | 0 bytes | No position evidence. Neither current locations nor an unfinished-task bit establishes former locations. |
| B1 | 1-byte presence mask + 2 bytes per observed object | Latest personally witnessed source by object. May attempt the wrong place after a second move; cannot certify an original merely because its latest candidate is occupied by that object. |
| B2 | Same format and number of bytes as B1 | First actual Pick source for each object, never overwritten. At a settled cut all successful Picks have their matching real Drops. |
| B3 | 1-byte count + 50 bytes per historical move | Reverse the object's actual changed transfers back to the activity start. Refuse contradictory links. |
| B4 | Same personal evidence as B3 | Independent chronological first-source query. Check agreement with B3 before merging identical physical suffixes. |

With 2 items and 3 moves, the representation supplied by B2 costs 5 history bytes and B3 151; this is a **representation** comparison, not a measured saving in energy or process RSS. The physical recorder and joint checkpoint are shared engineering evidence. The reference implementation keeps a common full ledger and materializes the restricted arm view; it is not a deployed standalone 5-byte individual. External scoring independently observes the actual endpoints even when a weak policy does not claim completion. Reaching a latest-only nominee does not grant an oracle for deciding whether it was the original.

When the certified own sources and settled current own observations match both objects, completion closes the goal without a world step or new authorisation. A closure read after reload cannot spend another activity fee. A missing destination, occupancy conflict, transient hand, or absent original-source evidence cannot certify completion. The objective is restoring the original arrangement, **not** demonstrating event-log superiority over the two-anchor baseline.

## Persistence, caps and limitations

The existing native settled world and actor encodings are preserved byte-for-byte in a new research-only `GMREST1` joint envelope. The runner uses the existing atomic-file writer; decoding restores the serialized current world and never calls the birth generator. The unchanged authoritative native decoder validates the immutable original layout subsection embedded in that same snapshot; it does not read an external birth configuration or provide original coordinates to the policy. Actor and memory must agree on owner, world, clock, charge, visible last positions and no open hand or uncommitted native action. Closed work must have each object's first source equal to its last verified destination. A checksum covers the envelope (corruption detection only). Decoding rejects malformed version, foreign identity, invalid coordinates, impossible clocks, disconnected transfers, overlaps, oversized counts and inconsistent claims. It is not an authenticity or adversarial-storage guarantee.

Private wire: little-endian `GAM1`, v1, owner/world, current/grant/close ticks and charges, count: 40 bytes; 50 per event (max 8; 440 bytes total). Only completed changes serialize. There is no hidden first-position table or route in the task. The actual fixed-size Memory object, including any open Pick witness, is statically capped at 1 KiB. Same limits as preregistration: 64 KiB private total, 16 KiB per joint save; transient codec buffers, policy projections, and common evaluator storage are distinct from the persistent historical payload. Grant and completion do not fabricate paid actions or new unbounded memories.

Scope: one actor in a bounded Carry world with two lawful physical IDs; no teaching, language, personality, database, shared social state, autonomous moral goal, generalized autobiographical recall, or migration of Genesis-01. Foreign data, missing lawful evidence and resource-stopped lives are not replaced.
