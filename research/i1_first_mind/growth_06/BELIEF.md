# GNLE-04: own-entry beliefs

The actor estimates the cost of **entering** each of six conditions: observed surface 0–2 × pre-entry hand empty/holding. The interface has no scenario, seed, lifetime, time, phase, change announcement, future cost, target cell, layout or world-law input. Predictions and state reads do not modify beliefs.

A fresh instance starts with no evidence for any cell. Its numerical fallback is 3.5; `known` distinguishes that fallback from a learned mean of 3.5. An unseen surface (-1) also returns 3.5 / unknown; it is not a seventh learnable cell. The first complete entry establishes a value without counting a revision. Each arm has its own state, even on paired layouts.

| Arm | Subsequent valid own entry in this condition |
| --- | --- |
| B0 Frozen | Keep the first value. |
| B1 Latest | Use the new cost immediately. |
| B2 Cumulative | Include every actual cost in the unweighted arithmetic mean, using the original GNLE-03 mode-3 sufficient statistics. |
| B3 Confirm | If the cost matches the incumbent, clear the candidate. Otherwise hold it as a candidate with support one. A different discrepant cost replaces the candidate, again with support one. The next entry **in the same condition** matching that candidate commits it and clears the candidate. Intervening entries in other conditions neither support nor cancel it. |

For example, for the same condition, costs 2, 5, 2 leave B3 at 2 with no candidate or revision. Costs 2, 5, 4, 4 produce exactly one revision to 4, not a revision to 5. These illustrate the state machine; they are not experiment results. There is no decay, variance estimator, hidden change detector or relabelled oracle.

## Receipt boundary and trace

Before a real step, the caller can read `predict`, `cell` and `fingerprint`. Only **after a successful own Forward entry** with a valid destination-surface observation, pre-entry hand condition and actual paid entry cost may the caller invoke `update` for that condition. No projected cost, failed move, fee from another action, unobserved outcome or other owner's receipt is a sample. The caller verifies receipt ownership and movement; the numeric API does not independently authenticate receipts. Unknown or unconfirmed events mean **no call**; an invalid surface/hand/cost supplied to `update` throws before mutation. The allowed cost range is 1–6; all arms share the old per-cell capacity of 65,536 real observations, after which an update fails without mutation.

`CellBelief` exposes the current numerical prediction, pending candidate (-1 for none), pending support (0/1) and two counts. `confirmed_observations` counts **all** admissible real own entries, not just matches to the incumbent. `revision_count` counts actual changes of numerical prediction **after** first acquisition. For B3 this counts commits only; the second matching observation clears pending support back to zero. Other arms have no candidate. For B2 every post-acquisition mean change counts; a genuine observation equal to the old mean increments observations only. `fingerprint` includes the arm tag, ordered cell fields and the original native mean-model fingerprint. It is a trace comparison aid, not authentication; arm-tagged fingerprints are not expected to match across strategies.

## Reuse without truth leakage

T1 navigation uses the existing geometry policy externally. Each belief independently receives only actual own entries. A post-T1 evaluator copy for a paired branch copies privately held evidence; it does not authorize new observations. `planner_view()` refuses incomplete six-cell coverage. B2 returns its original mean cost model populated from real entries, preserving exact fractional values. For B0/B1/B3, a fresh GNLE-03 mode-1 read-only integer table receives only the six private incumbent estimates. The old `Law` **type** is just the fixed table layout: no world law is passed, queried or inferred from a seed. Mode 1 of the adapter is not an oracle arm in GNLE-04. The projected model is disposable, and the original Navigator's code, search and tie-breaks are unchanged.

Private per-arm charge from `private_bytes()` is `sizeof(Belief) + sizeof(gnle3::CostModel)`: all six fixed cells, the resident cumulative model (charged even on arms not using it), and one transient planner model. Do not separately double-charge this view. Add the original navigator and the ordinary scalar-workspace reserve externally; the reserve covers the transient 2×3 table used during projection. Both the 2 KiB belief/projection bound and the 64 KiB whole actor bound including the 2 KiB scalar reserve are compile-time constraints. No dynamic allocation or growing history is used for learning. This is finite cost-belief revision, not transfer of memories to Genesis-01 or evidence for consciousness.
