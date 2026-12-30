# A1-S independent hand expectations — source qualification only

Supervisor-only token IDs below: R=1, X=2 (work1), Y=3 (work2), locked body L=4. Material Q4 always partitions into the listed raw FIFO, at most one active/output, reserve FIFO, paid sink, and L; C is independent finite work capacity, not a material token. Maximum reserve 2. Each accepted activation uses one fresh local handle; C is debited only when old active work actually advances, one unit per cut. Old due → old claim → existing work → new start; local movement/observation qualification as specified. All observations below are from the abstract source interface: no native world, no learned estimates, no actual physical dynamics or cognition. Expected table was derived before any compilation/execution; the harness must not derive expectations from the live source state.

| After cut | Accepted command | raw | active (ID,handle,remaining) | output | C | reserve | paid | local/own observation | Own stock/current claim key |
|---|---|---|---|---|---:|---|---|---|---|
| 0 | mount | X,Y | none | none | 3 | R | none | local/none | 0/0 |
| 1 | start X | Y | X,1,1 | none | 3 | R | none | local/tracking handle1 elapsed0 | 0/0 |
| 2 | hold/old work | Y | none | X | 2 | R | none | local/complete handle1 elapsed1 | 1/34 |
| 3 | fresh claim X | Y | none | none | 2 | R,X | none | local/complete handle1 elapsed1 | 0/0 |
| 4 | hold/due | Y | none | none | 2 | X | R | local/complete handle1 elapsed1 | 0/0 |
| 5 | start Y | none | Y,2,2 | none | 2 | X | R | local/tracking handle2 elapsed0 | 0/0 |
| 6 | hold/old work | none | Y,2,1 | none | 1 | X | R | local/tracking handle2 elapsed1 | 0/0 |
| 7 | leave/old work | none | none | Y | 0 | X | R | away/censored handle2 elapsed lower bound1 | 255/0 |
| 8 | return/due | none | none | Y | 0 | none | R,X | local/censored handle2 lower bound1 | 1/40 |
| 9 | fresh claim Y | none | none | none | 0 | Y | R,X | local/censored handle2 lower bound1 | 0/0 |

Every row remains alive, including cut8: existing reserve X pays the due and leaves zero; there is no claim in the same cut as release, nor retroactive latency observation upon return. No remote stock (255=unknown) or completion receipt is returned at cut7; old work completes independently. Output remains bound to activation handle1 at p2 (and throughout the zero-reserve ready/terminal fixture), or handle2 at p7/p8, and is zero/absent whenever stock is empty. Next activation handle starts at1, then2 at cut1, then3 at cut5; it never changes on denial or claim. An activation handle (2) is not a fresh claim key (40). Busy START and guessed claim before release both reject at p1; output occupied START rejects at p2; old claim key34 rejects at p3; stale handle2 rejects at p8; exhausted START rejects at p9. Rejection is atomic, including cursor/receipt and all token/capacity state; a rejected request does not advance the abstract elapsed cut or spend C. Only the subsequent accepted Hold/Leave (or other legal update) advances scheduled old work independently of the local observer; this isolated source has no autonomous external world clock. At p4, old payment neither duplicates completion nor spends C.

Additional fixed control sequences (no source-dependent case generation):

- **nonlocal:** after Leave at cut1 from normal mount, no token or C changes, stock255 unknown. START and CLAIM reject without update. Return reaches cut2 with stock0, no receipt or debit.
- **invalid:** wrong cut, quantity0/2 on START, wrong START claim key, CLAIM empty output, wrong HOLD quantity, wrong Leave key, unknown action code each reject with exact normal mount unchanged.
- **insufficient raw:** fixed controlled mount raw empty, paid X,Y, reserve R, C3, body L; START rejects, no debit.
- **insufficient capacity:** fixed controlled mount raw Y,X, reserve R, no paid, C1; first Y needs2 work units, START rejects with no debit or change.
- **zero-reserve due:** fixed controlled mount paid R, reserve none, raw X,Y, C3. Start X at cut1; cut2 old work spends1 C and exposes X key34; cut3 leaves X available key35 and no extra spend. CLAIM from p3 with key35 is pre-state-qualified but old due at cut4 has no reserve, terminal before claim; X remains output, Y raw, R paid, C2, last local completion handle1 elapsed1 unchanged, stock255 unknown and no claim key returned. A later CLAIM or HOLD rejects exactly terminal cut4.

If every gate passes, all six sequences are fresh finite controlled mounts; 15 accepted updates total and 41 rows including initial snapshots and rejection receipts. Exactly 6/6 sequences must finish and all 41 rows match literal supervisor state and own interface; any mismatch stops the entire batch at its first mismatched row. All emitted rows are flushed, partial counts are reported, and subsequent sequences are not executed. No retry, altered fixture, hidden scoring label, or policy optimization. Snapshot output exposes all internal fields only to offline engineering supervision; the actor-visible `Own` structure is separately checked. The check independently counts the entire Q4 partition on every row and compares actual C to each hand-expected expenditure. Pass does not imply A2/A3/First Mind or native integration authorization.
