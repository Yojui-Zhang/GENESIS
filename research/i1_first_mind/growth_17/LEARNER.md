# GNLE15 | What the individual can learn about its two hand controls

**Decision under test.** Once it faces an observed object or an assigned empty location, which of two opaque, payable controls is worth using first? The task specifies a desired observation: *this token is in my hand*, or *my hand is empty and this token is visible in front of me*. It does not name a control. Route finding, available buttons, object identity, goal evaluation, and the first-item exploration order are supplied. They are not learned capabilities.

## Personal information and comparison arms

The first item can generate at most four chronological hand receipts. The learner retains every one, including a paid action that achieved nothing. Each row contains actual own hand/front before, submitted number, actual own hand/front after and price. A separate external objective annotation supports the simple goal association. The native outcome flags, command names, teacher answers, world grid, later item and other owners do not enter the learner. The exact fields retained are public hand ID, front ID, front wall/visibility status, front station marker, and birth-relative front x/y. The trusted activity log preserves the complete original public views and action receipts; the individual's own memory is this smaller projection.

| Arm | Decision information | Treatment of uncertainty |
|---|---|---|
| B0 | Frozen independent cold order only | No evidence-backed recommendation. |
| B1 | Exact current hand/front IDs, visibility, station and relative front cell match in this owner's own receipts | A code is positive only if seen and all exact-matching outcomes meet the current demand. Nominated only when uniquely positive. |
| B2 | Last code that took its assigned demand from unmet to met | Remembers no context and makes no claim about a new action's outcome. |
| B2a | The same one-code association per externally specified **kind** of goal | Does not infer a conditional transition; no target ID or phase indexes the two slots. |
| B3 = B4 | Code and current hand occupancy/front category index a conditional table. Outputs express equality to the current hand/front roles. | Unseen, censored, unbound, conflicting or ambiguous outcomes do not become predicted transfers. |
| B5 | Separate upper bound with the source's known preconditions and effects at admitted cuts | Has extra engineering knowledge; not a learned capability. The learned chooser never calls it. |

If there is no unique positive recommendation, execute the independently frozen cold first code. This fallback is recorded separately from evidence-backed preference. A known mismatch for one code is *not* positive evidence for an unobserved alternative. A second, physically paid rescue can satisfy the task but does not repair the recorded first choice.

**Why merge B3/B4 before seeing results:** each qualified front is an ordinary token or empty; in these two demand contexts only one nonempty token role exists. A condition table's outcome can therefore be expressed as the before-hand token, before-front token or empty. Encoding the same facts as equality relations changes no admitted prediction or choice. The common implementation cannot produce a spurious B4 advantage; an equally successful B2a supports the simpler association.

## Frozen model

The general table's key is exactly (hand occupied, front class, numeric code). Known non-special fronts are empty, token or wall; an unknown front or station gives no generic prediction. No object ID, address, external goal, chronology, phase or navigation output is a key. Each actually observed post token contributes a set of matching roles: empty=1, pre-hand=2, pre-front=4; a novel unbound identity stays unknown. Repeated evidence intersects the sets. A pair is predicted only when both resolve unambiguously in the live local observation. Unobserved and contradictory cases cannot be promoted by elimination. Price is from actual receipts; disagreement leaves price unknown without asserting that the observed role transition changed. Deliberate priors are role equality, occupancy categories and actor-aligned observation, not the mapping from numbers to hand effects.

No owner history is pooled. Immediately after confirmed first-item relocation, the model locks; only a read-only model is available to the second-item branches. On fresh-process restoration, the history, simple projections and conditional table are all decoded directly from the saved bytes. No observation is replayed to reteach the individual. The owner/world binding is transport metadata only. The enclosing native snapshot independently binds the world, actor and received task and must be byte-identical after reopening.

**Resource and audit contract.** The C++ learner has only fixed in-object arrays and scalars, with a 2 KiB size assertion. The runner reports actual common resident research state separately from each arm's information allowance: no learned bytes for B0/B5, active exact-history projection for B1, one code for B2, two for B2a, fixed conditional array for B3/B4. These are neither CPU timings nor information-theoretic minima. There is no hidden weight file or dynamically allocated persistent model.

Individual subrecord: little-endian GL15 (version 1), owner/world, freeze/count; chronological rows [pre, code, post, price, goal kind, goal token]; three exact association codes; 12 condition cells; trailing deterministic corruption checksum. Stored observations are [hand, front, wall+1, station, x+16, y+16]. Cells encode [support, hand role mask, front role mask, projected, incomplete, conflicting, price+1]. Exactly 118 + 16 × receipt-count bytes, 182 bytes at four receipts. Unfinished prefix state may be archived for audit; it cannot be opened as a formal frozen verification cut. The enclosing world+body+learner+task file has a separate 16 KiB cap.

This candidate concerns only the choice of a hand control at qualified local cues. It is not learned navigation, a general physics model, growth of the named Genesis-01, or evidence of subjective experience. Code readiness alone establishes no acquired capability.
