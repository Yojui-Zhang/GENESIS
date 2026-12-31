# GNLE-06 / 01: Should ordinary activity supply another observation?

This is a decision **before** the next commitment. The caller supplies the current own 5×5 observation after a genuinely witnessed anomalous entry, the current normal Navigator next action, and the surface and binary hand condition of that receipt. The feature extractor and baseline are pure. They do not call the planner or World, observe a later frame, execute an action, read an evaluator record, or update beliefs. They do not decide whether the earlier receipt was in fact anomalous; the caller checks the actual receipt, phase and budget. No prediction is itself evidence.

## Finite legal context

| Field | Actual meaning at this instant |
|---|---|
| forward | The proposed normal action is Forward. |
| same_next (B2) | That proposal is Forward into a visible open cell of the anomalous surface (egocentric slot 17), with the same held/not-held state and a remaining action. |
| reachable | Number of visible, open matching-surface cells in the four-neighbor visible-open component containing the actor. The center is included if matching; this count is topology, **not** another observation or necessarily a paid re-entry within four steps. Range 0–25. |
| holding | A positive object ID is currently in the actor's hand; only the Boolean is returned. |
| operation | The actual proposed normal action is Pick or Drop; there is no inferred future operation phase. |

Non-live/invalid hand, invalid direction or target surface, absent legal floor, or center not matching the prior entry yields no same-next/reachable claim. The observation uses forward/right axes; current center=12, facing cell=17. Walls and unknown cells never count as open.

## B3: shortest visible completion of the present task phase

Predict fast natural re-observation if B2 does. Otherwise constrain all candidate continuations to start with exactly the actual normal next action. Using only the currently visible static 5×5 fragment, enumerate original forward/left/right motions up to four **total** actions or the smaller actual remaining budget. For Reach, finish only on entering the visible requested station. For Pick or empty-hand Carry, finish at the lawful facing pickup of the requested object; for loaded Carry, at the lawful facing drop of that object at its visibly unoccupied requested station. A hand operation consumes a slot and is a boundary: do not predict beyond it. A terminal Reach entry may furnish the observation on that very move. No teleportation, manipulation, fictitious receipt, new sightline or map expansion.

If at least one such visible task-phase completion exists and **every minimum-action completion** after the given first action includes a genuine forward-entry edge of the matching surface in that unchanged hand state, predict fast. For no completion, disagreement among tied shortest paths, insufficient remaining actions, or a first operation/Stop without a matching immediate entry, predict not-fast. This is deliberately an inference about the natural four-step outcome, not a guarantee: the unmodified Navigator can plan beyond the current view, prefer an energetically cheaper longer path, or discover new terrain with the next real observation.

B2 and B3 are not definitionally identical. For example, when the currently proposed turn faces a visible, matching-surface Reach station one step away, the immediate turn acquires no terrain receipt, yet the visible two-action completion (turn then enter station) can supply one. This is a source-level distinction, not an observed case or admission claim. If the two controls agree on this campaign, report the agreement and retain the simpler B2.

No new persistent map or parameters; flood fill uses two fixed 25-byte arrays. The bounded lookahead uses scalar-only motion enumeration (at most 40 strings of at most four motions) and existing local observation by const reference. The published logical workspace allowance is 256 bytes, not a measured compiled stack high-water mark. Old Navigator, physical laws, and observations are untouched.
