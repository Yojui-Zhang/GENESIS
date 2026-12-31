# GNLE-06 | From paid experience to a decision about inquiry

**Decision under test.** Can one small private estimate save unnecessary investigation without making an individual wait longer than the strongest simple alternative? Fast prediction and useful action are separate judgments. The four-step evidence horizon and 32-action consequence window answer different questions.

## The sole learned candidate (B4)

At the first eligible mismatch, the current legal local view and normal proposed action determine exactly one of four bins in priority order:

| Bin | Condition at decision time |
|---|---|
| 0 | The ordinary next Forward action would enter the same observed condition. |
| 1 | Otherwise, the ordinary next action is Pick or Drop. |
| 2 | Otherwise, at most one matching visible site is reachable under the opportunity definition. |
| 3 | Otherwise, more than one such site is reachable. |

The current hand state is part of the matching condition; it is not an additional training stratum. No feature can inspect a future receipt, a hidden regime, map seed, life-group label, teacher, other owner or paired branch. Grouping is fixed before seed draw. With at most twelve training events per owner, finer subdivisions would mostly report their prior. There is no search over bins, priors, models or decision thresholds.

Four separate owner streams each retain one table of twelve unsigned byte counts: FAST, SLOW and CENSORED in each of four bins. No costs, maps, training examples or evaluator data are stored by the learner. Each natural training event admits at most one count based on the owner's subsequent *actual* receipts. A FAST label requires the qualifying paid re-observation within the four actions; a SLOW label requires a complete observable four-action window without that receipt. Early interrupted or otherwise indeterminate windows are CENSORED, never SLOW by default. A genuine qualifying receipt already seen is not censored by subsequent termination. No anomaly means no fabricated observation or feature. Unknown/unexposed/censored case and reason remain in the evaluator raw. An intervened-on trajectory cannot provide the missing natural counterfactual. Training counts become read-only for held assessment; the existing world-cost belief updates independently.

For each bin with F fast and S slow complete outcomes, B4 predicts

    p(fast) = (F+1) / (F+S+2)

Censored counts remain separately visible and contribute no positive or negative evidence. If F+S=0, p returns the prior 0.5 and the counts mark unknown; it is not a known 50% physical law. A 0.5 tie keeps the ordinary activity. B4 considers paid recheck iff p<0.5 and only through the existing evidence/budget/feasibility guard. There is no hard-coded fast prediction even in bin 0; the nonlearning Next-Step baseline is scored separately.

The reference constant is fixed at 0.5, independent of any life, and is optimal **among constant predictors for the preregistered class-balanced squared error** (when both observed classes exist). It is not an estimate of world prevalence. The evaluator reports complete counts, censoring and class distribution, along with half the observed mean squared error on FAST plus half that on SLOW; absent classes or insufficient headroom make the specified metric/gate unevaluable. No threshold is chosen on held results.

## What a control can tell us

B4S uses the same table code, prior, bins and decision rule. The assessor alone reassigns the complete training labels across that owner's eligible complete events with the preregistered deterministic shuffle, leaving censored records in their factual bins and retaining margins. It cannot modify B4's true stream. A nearly identical or degenerate shuffle is reported, not redrawn. A good B4 fit is not superiority if Next-Step or the legal Local-Plan does as well on decisions. No teacher, privileged future, repeated sample draw, persistent personal owner mutation, or claim of general metacognition.

The explicit 12-event cap prevents counter overflow; the exported state fingerprint packs each count in four bits and is injective over the admitted state space. Fingerprint equality checks state accounting, not authenticity or tamper resistance. The table occupies 12 bytes; the assessor retains lawful raw data and is accounted separately. The prediction function alone does not establish receipt provenance or test isolation; those are separate evaluator and raw-audit obligations.
