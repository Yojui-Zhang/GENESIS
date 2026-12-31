# GROWTH-05 actor: locally observed movement expense

## Scope and controls

Each independent lifetime has one expense predictor per arm. A fresh navigator is constructed for **each episode**. An object ID in the hand is reduced to the indicator `int(holding!=0)`; surfaces are public integers 0–2 on visible open cells, not global labels for the true cost. No actor method accepts a layout, world, seed, law ID, absolute position, evaluator's oracle or another lifetime's history. The sole truth exception is explicit `set_known(Law)` on arm 1, the known-cost comparator; it is rejected by all other arms and cannot replace an already initialized law. The same law may be set again without changing state.

| arm | predictor for entering visible surface s while hand h |
|---|---|
| 0 (B0) | all forward edges cost one geometric step, independent of expense |
| 1 (B1) | evaluator-supplied full known law; explicitly privileged comparator |
| 2 (B2) | empirical mean of actual entries for s pooled over h, no conditional value sums |
| 3 (B3) | empirical mean of actual entries for (s,h) |
| 4 (first exact) | first actual expense for (s,h); later samples never change that value |
| 5 (B3S) | same mean mechanism as 3; evaluator supplies only its preregistered within-lifetime shuffled expense values off-line, never attributed to a factual owner |

No evidence for a condition means 3.5, except geometric B0, by definition one. A mean is not rounded. `known(s,h)` indicates an available predictor for that arm, not that a trial succeeded: true for any valid geometric B0 condition; for B1 after initialization; for B2 as soon as *any* hand state supplied an entry on s; for the rest only after an entry in that condition. `samples(s,h)` reports the count on that exact pair even for B2. B0 and B1 do not accumulate samples. Masked surface -1 has no samples and is never routed through or used for an update. The model uses only fixed counters/sums/first values; a per-slot ceiling exceeds the whole trial budget. No predictions, oracle calls, statuses or blocked steps create experience.

## Movement and causal boundary

`decide(obs,model,training_seen)` ingests only the original egocentric 5×5 visibility field and aligned surface projection. It retains its own last known geometry/object state, does not erase known cells due to occlusion and projects all cells relative to its own episode origin using observed direction. It replans on each observation. `confirm(before,after,moved)` is called only by the evaluator on an accepted, owner/step/observation-matched receipt. It advances relative position only for an actual displacement (matching prior front/current center surface). Source step budget still decreases by one; expense is measured separately. The movement model may update from a successful Forward on the **observed destination** and the **pre-step** hand indicator; the navigator cannot update the const model.

Deterministic fixed-capacity Dijkstra on (known open cell, heading) relaxes Forward, Left, Right in that order. Turning costs one; entering a cell uses that arm's predicted price. The heap orders by accumulated price then original insertion serial; a strict cost decrease updates the route while an equal cost retains the earlier route. Hence unit weights recover the original FIFO shortest-step tie order. Reach requires entering its station; Pick/Carry decisions require facing the correct adjacent object/empty station. The ready interaction adds the same unit price to every eligible goal pose. If the target is not known/reachable, seek the cheapest known pose adjacent to an unmapped cell; unobserved positions are not treated as free floor. If no frontier or legal known target exists, Stop. The local navigator does not introduce a privileged global planner, cost-driven distractor acquisition or target parking. The evaluator's exact full-state headroom need not be realizable by the common local planner, even with B1.

## Training and freeze

During T1 the evaluator supplies the six coverage flags of **actual successful entries**, indexed `3*h+s`. A non-null coverage pointer selects the same unit-weight exploration policy in every lifetime/arm: seek the nearest reachable Forward entry onto any as-yet-unsampled surface for the current hand (a turn alone does not count). If none is visible/reachable and the hand remains incomplete, explore a known frontier; if none exists, pursue the normal task. Once that hand has all three types, pursue the ordinary task, including target pickup, then explore uncovered held entries the same way. Coverage is never an instruction to fabricate missing data. In T2/T3 pass nullptr, reset the navigator, keep the same learned lifetime model, and never call update. The model's logical fingerprint covers arm, oracle initialization flag, counts, sums and first/known values; it excludes pointers, padding and episode scratch. The evaluator is responsible for prospective prediction logging, lawful update provenance, shuffle isolation and freeze checks.

## Resource accounting

`CostModel::private_bytes()` and `Navigator::private_bytes()` return complete resident C++ object sizes, including padding, fixed arrays, and all persistent pathfinding workspace. Use their **sum** per actor; they do not include external evaluator logs. All arms reserve the same container sizes, so this implementation does not show measured resident-memory savings for the simpler first-exact rule. At most 2,500 search poses/heap slots (25×25×4); indexed decrease-key creates no duplicate heap entries, recursion or dynamically growing containers. Static bounds are 8 KiB for the model and 64 KiB for navigator + model + 2 KiB reserve for scalar temporaries. No fixtures, actual seeds, world execution, learned laws or run outcomes are part of this source specification.
