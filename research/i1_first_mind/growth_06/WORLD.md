# GNLE-04 world: what changes and what an individual can observe

The world still uses GNLE-03 layouts, generator, tasks, local observations, actions, horizon and ownership/step checks. The four original movement laws come unmodified from `gnle3::law(0..3)`. Only expense can change; the experiment does not add an energy reserve, death rule, teacher or route signal.

**Intervention.** Once per lifetime the evaluator fixes the target terrain to a minimum of the original empty-handed costs. Only L3 has a tie (terrain 0 or 1); the custodian's independent bit selects one. The wrapper validates membership and minimality, never draws a bit or inspects a seed. The evaluator fixes the activation episode in advance. Before activation all worlds use the original law. After activation:

| Scenario | Accepted Forward which actually enters the target with previously empty hands | Other accepted action |
|---|---|---|
| S, stable | Original entry cost, every time | Original |
| D, lasting change | 6, every time (changed native law) | Original |
| T, transient | 6 on the first such entry across eligible episodes of this lineage; original thereafter | Original |

Turns, blocked Forward, pickup/drop and Stop are not entries. Carrying anything prevents both interventions. A target underfoot is not enough: a qualifying step must end there. The first observed active target entry in D and T therefore has the same public motion and expense; subsequent target entries distinguish the two. If T first qualifies during frozen evaluation, the world still charges; the runner must not unfreeze the learner. No exposure means no evidence.

**Receipt and accounting.** The wrapper commits exactly once to TerrainWorld. The prior hand state and accepted native move/relative destination determine the charge. D uses a changed native table; T leaves that table intact, consumes the one event and books the difference between 6 and the original expense to the world's authoritative ledger. The returned cost is the settled expense, not a corrupted observation. The world invariant checks actual cumulative cost against the unchanged native ledger plus the booked one-off surcharge; effective native accounting and geometry remain subject to the native invariant. The wrapped native receipt remains an unchanged audit original. A rejected commitment has zero incremental cost, no consumption and no mutation. The rightful owner gets the unchanged actual total on rejection; a foreign commitment gets the native redaction and total zero.

**Separation and lifetime.** The evaluator owns scenario, activation boundary, chosen target, full state, native expense and anomaly flag. Do not pass RevisionWorld or RevisionReceipt wholesale to the actor: use only its own committed action, public transition/next local observation and settled incremental expense. In particular, native expense and the anomaly flag would distinguish D and T improperly. An episode starts its own cost ledger at zero. Its EventMemory must be exclusively owned by one sequential lineage and kept across its episodes, including frozen evaluation; distinct counterfactual or control branches get distinct storage with the appropriate starting value. This is a research API contract, not a hostile-process sandbox.
