# 03-H1 — HISTORY_NAMED_RESTORE_BUDGET_PASS
2026-12-30 Taipei. Bounded ordinary engineering candidate; root + three independent Dot raw reviews agree. No further run.

## Decision
Recommend selective source-only adoption of the single Timeline.load block in candidate freeze 5745dcfdb61e8aa23991438d316b5db07b10337c. A legitimate exported timeline could be accepted while a named restore immediately failed under the same local cap. Now all distinct named and active pairs are checked at load in deterministic order against the existing shared charge, retaining only the requested active world and existing periodic/frame caches. No new persistent named snapshot, schema, authority or naming changes. Prior 03-B′ edit preserved exactly.

| Preregistered case | Baseline B | Candidate C |
|---|---|---|
| A/B genuine root2 bookmark, max1 | accepts; both later checkout2 fail before any call | both reject at import before any call |
| C same raw, max2 | accepts without calls; checkout2 uses 2 | import uses 2; active root0 preserved; checkout2 independently uses 2 |
| D two aliases+active root1, max1 | verified frame1 uses 1; aliases 0 | identical |
| E distinct P1/Q1, max1 | accepts, each checkout1 | rejects after one +3 marker; second not called |
| E max2 | accepts; each checkout1 | accepts after +3 then -3; active Q0/eye−3 preserved; each checkout1 |
| F reversed branch order, max1 | accepts | same first +3 and shared-budget rejection as E |

Six genuine exported histories matched B/C byte-for-byte in ordered representation; permutations change ordered digest but not canonical content. All eight load input digests per role unchanged. All keyframe, world-root and event hashes independently checked. B16/C20 inert copy callbacks, B2 later checkout failures, C4 expected admission failures, C0 failed checkout. B's intermediate loaded frame1 and live restore2 were genuine, not manufactured. Negative evidence retained.

## Immutable custody and resources
- Prereg da91dc37e5703f4a1a1c5cdfdc7ab00090e91c66; B freeze 8b5782a43222dbc7f2fbddeeeb3f1827e5f9f4b1; B originals ef8ef234d80155c03448ce705d167ecc00cf7112.
- C freeze 5745dcfdb61e8aa23991438d316b5db07b10337c; C originals aef960b783d4e32bbb11de7fc86d2392b4f7d4f5.
- B raw52 rows/72942 bytes SHA6671d63020a1fcd905769afeb9c5ca76ed6a4b0782cb1d67b324f5679db92019; C raw48 rows/61632 bytes SHAb5c78c826423a1fbb9d8042f3fc40848bc4d0452dd4003c65399fbdad78bc98d. All 12 original indexed files and 37 source paths verified; C only Timeline digest changes from 847935b2cbf53027d57d1fe49a96a4daf2646b46a4efed61857b706d44740c1f to dc28cd0abe28233a1981bf6643d027fa46cdbe902d9b7ecd8ce0ece66ecf616a. Two sole roles exit0, empty stderr, exact markers.
- B worker .241804 + launcher .177181 CPU seconds; C .234598 + .209360; total .862943 CPU seconds; worker walls .255285 + .249255=.504541s; max per-process RSS 46212 KiB, sampled peak allocated184320B; final evidence/scratch including freezes/indexes221184B under 8MiB. Per-process AS256MiB, not an aggregate PA qualification.
- Primary planning turns 01a2c54e-0549-7622-b65b-1f9c99f547a9 and 01a2c550-544a-7bb3-a55a-592f75d79a16; Gemini H1 timed out before substantive response, not a completed reverse review. Root and three independent Dot source and raw-only reviews agree; no test rerun.

## Limits, costs and recommendation
Accepted imported target ticks are within the existing cap on later standalone replay (given the deterministic backend contract). Admission can now legitimately reject a previously accepted overbudget history; no silent highwater expansion, dropping branches or cache amplification by named snapshots. This is the actual joint-work budget, not necessarily optimal replay cost; branch pair index grows with names, periodic caching remains as before. Real physics determinism, arbitrary large histories, malicious schemas, full Runtime/HTTP/storage/concurrency, AL-1.4/First Mind/First Genesis remain unverified. No HOLD or main change. Return exact source digest for primary review; no additional historical microtest unless distinct demonstrated defect changes a real consumer decision.
