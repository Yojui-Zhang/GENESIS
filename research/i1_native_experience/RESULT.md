# NC05-03 — independent same-output experience audit

**Result: ARCHIVED_ASSOCIATION_CONFIRMED / MEMORY_NECESSITY_UNVERIFIED.** Codex v3.0 primary 01a2c6e4-4ca7-7d31-aff8-8d412d5623b5, audit prereg e6142505794907b3cae92ff269d7a265447baa84. The sole shared actual archived integration is raw commit `73a81d36460eaf758058867a7d66e3bbd4d0203a` from freeze `12406f02bb9e05b51992370c71d7ed16157c568e`. All 13 freeze entries and 20 original entries verified with SHA256; ACTUAL_ONCE matches freeze, source/compile/reader/consumer and outer status all 0. Audit used only saved wire/consumer outputs with Python standard-library read-only row checks; original source log was hashed only, not parsed or rerun. No new experiment, model, input, replay or algorithm.

| Pinned output | SHA256 |
|---|---|
| source.log (same original E126) | 8e0c371e7b36cd6b13f9fe564d33157202c200491c82db15e416a18674b5c74b |
| consumer.stdout (65,840 bytes) | d2591215837fafdfd3dd6db34ba60b56b8c262b2514961368ea7e0bb1a6eaed9 |
| observations.tsv | 565217d583c44f284236008795aa403abc7521a86111f1b4180d0b6b0bf8d66d |
| expected.tsv | b0a61391749c367915bee61e87f227c2e2153b3ac579ff939e5c25ea34dac146 |
| execution.tsv | 152f8cfc1d2cc66322f31f0a2b1abb2196583792922eba73465d6993e08ef1ae |
| evidence.jsonl | 3546cd0a4525ec5c393e26a2e64cb28865a3cc84e2e42c21fab98e5f1cc33257 |

## Source association and actual labels

Unique ordered Own keys match consumer 44/44; decision/evidence/execution/expected keys match exactly 41/41. Every decision is matched and independently marked verified by the frozen reader; after_decision stores only matching actual action, source tick/due/reserve, intent separately, confirmed optional details, and a pending record until the next actual adjacent Own. Every one of 41 real adjacent receipts matches its source and the wire's current Own fields. No unknown, mismatched, unconsumed, stopped or inferred-positive action in this particular actual batch. Three nondecision cuts and three INIT without prior experience are not missing actions. Receipt status and physical success are distinct.

| Owner tag | Own | actual actions + associated receipts | GRANTED | APPLIED | NOT_APPLIED | H association only | cardinal association only | next actual decision / overwrite |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17 | 16 | 7 | 1 | 1 | 2 | 5 | 15 |
| 2 | 13 | 12 | 3 | 1 | 0 | 1 | 7 | 11 |
| 3 | 14 | 13 | 3 | 0 | 0 | 10 | 0 | 12 |
| Total | 44 | 41 | 13 | 2 | 1 | 13 | 12 | 38 |

All cardinal moves are N. No explicit negative grant; one explicit negative continuation. The experience status counts are 40 confirmed and 1 rejected; **25/41** confirmed statuses (13 H, 12 cardinal) signify receipt association only, not goal attainment. Maintenance 31 NOT_DUE, 9 PAID, 1 MISSED_TERMINAL. The latter accompanies owner 2's final H without successful survival, notwithstanding its ordinary association-confirmed status.

The single negative: owner 1 source tick 1 BIRTH_CONSENT E, receipt tick 2 NOT_APPLIED with reserve 4 and due 2. Reader evidence reports UNMATCHED consent as evaluator-only reason; actor sees NOT_APPLIED, not that detailed reason. New current Own yields the same E consent at tick 2, later APPLIED as observed at tick 3. Its actual confirmation overwrites the prior negative slot; no evidence that prior rejection was read to make the new choice. Two APPLIED are per-parent receipt labels, not two birth events.

Reader/consumer scope: consumer.cpp L233–269 passes current Own to Lifecycle.observe and takes after_observe snapshot before loading the matching evaluator choice/execution rows; L287–299 then matches Choice and applies independent execution confirmation. reader.py L220–310 binds actual adjacent outcomes to accepted track/native delta/velocity and action-specific claim/consent evidence; original Choice reason is not confirmation. Hashes, full source IDs, peer/material labels, actual native PV and detailed evaluator reason remain evaluator-only; no global/future/expected input to native decision found by source review. Global world/ledger evidence here is linked hash evidence after the mount, not full reconstructed world state or independent physical rerun.

## Current-Own redundancy and one-slot retention

On each complete associated record `after_observe.record`, directly compared serialized receipt to the current observation wire and compared source scalars both to previous actual Own and to the frozen E126 current-only accounting. All 41/41 match, 0 disagreements, 0 unknown:
```text
source tick = current tick - 1
source action = current previous
source due = 1 if current due == 4 else current due + 1
source reserve = current reserve + [maintenance == PAID]
                                 - [grant == GRANTED]
                                 + 3*(continuation == APPLIED)
```
The full adjacent receipt's tick/previous/maintenance/grant/continuation/due/reserve/alive are themselves 41/41 identical to current Own. This relation uses precisely the pinned one-step E126 rules (source L129–132,496–505,826–908,955–978), not a general memory reconstruction technique or prediction. INIT excluded. These fields do not establish extra decision information relative to an allowed current-Own plus known-rule comparator.

Actual confirmed direction present 28/41, absent 13/41 (all H); actual confirmed reason absent 41/41. Of the 28 directions, 12 cardinal are already implied by the same Action. Remaining 16 noncardinal directions (13 collect, 3 consent) are genuinely archived direction fields, but their necessity over current information is not established: all 16 following Own packets have exactly one currently qualifying material (status not UNAVAILABLE, including EMPTY) or peer channel, matching that direction; 14/16 have an actual next decision (11 collect, 3 consent; two cap cuts). This is a retrospective observed coincidence under this source, not proof that current qualification generally identifies the old source; source identity still belongs to the independent trusted evidence. No actual confirmed reason and no independent query-side fact to read. Prior proposed Choice direction/reason is intent, not independently observed action detail. Earlier rays/stock/peer history is not kept by this private record.

Precisely 38/41 (92.68%) complete receipt records were present at after_observe with a legal next actual decision, then replaced by the next pending record on independently verified confirmation: 11 grants positive, 2 continuation positive, 1 continuation negative, 12 H association, 12 cardinal association. No old record persisted past the next actual confirmation. The three final local slots remain:
- owner 2 tick 12 terminal: retained source 11 H association, closed terminal, no proposal, no new action.
- owner 1 tick 16 cap: retained source 15 COLLECT_ONE E GRANTED; next N proposal only, no factual action/experience.
- owner 3 tick 16 cap: retained source 15 COLLECT_ONE S GRANTED; next BIRTH_CONSENT E proposal only, no factual action/experience.

All 38 verified overwrite transitions were determined from after_observe resolved record with receipt followed by after_decision new pending record of a later source; final snapshots retained record/detail. Archived evaluator rows are not private memory retained inside the native individual. NC01 still applies current Own plus short previous-close/confirmed-latch continuity; no learner or policy scoring path reads DetailedExperience's old record/detail. Current closure/receipt validation and action confirmation use it as a continuity gate, which is an engineering function, not learning benefit.

## Actual query sequence and cutoff

One historical/NATIVE matched active-perpendicular query intent exists (owner 1, tick 13, H, E, ACTIVE_NEW_PERPENDICULAR_QUERY). The actual execution is confirmed H only with neither direction nor reason; candidate latch 2 was narrowed to confirmed latch 0. Reader's source and native own PV show unchanged position and N velocity 2 -> 0; no separate query operation or useful query effect is authenticated. The following actual Own tick 14 reports E channel rays [NO_RETURN, .1875, .1875] unchanged from tick 13, E local status UNAVAILABLE -> AVAILABLE with stock 2, previous H, NO_OWN_COLLECT, continuation NONE, reserve 2. The current-only E126 selector then proposes/actually executes E COLLECT_ONE at tick 14; receipt tick 15 GRANTED, reserve 3. This is a genuine ordered archived observation, not evidence the optional query detail happened or that early memory caused the collection. The later action follows the new current local qualification; no alternative action, branch or counterfactual was executed.

## Decision limits

No source integrity discrepancy found in this same-output audit: the native path preserves independently supported fact vs proposed intent vs missing optional detail, and one-slot association/overwrite behavior is observable. All 41 rows are verified here, so behavior on real unverified/mismatch/missing paths is NOT exercised in NC05 (NC04 engineered negative fixtures, never a substitute for actual source failures). No extra historical information shown necessary for any new outcome; no equal-information counterfactual or memory reader in policy, no long-history retention, no source proving query-side efficacy, no causal learning or First Mind/First Genesis acceptance. Conditional evidence only: a future separately authorized consumer would need genuinely decision-changing information not already exposed by lawful current Own/recent state, independent repeated sources and the strongest same-information control. This result does not select or implement a subsequent stage; Codex decides. Main and all formal HOLDs remain untouched.
