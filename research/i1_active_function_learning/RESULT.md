# FL02-A — actual optional functional query: bounded PASS
2026-12-30 11:46 Taipei. Research branch `dot/i1-fl-02-active-learning`; base main 457beea838c33975fde96de752dfb9693c8d16e6 unchanged. Prereg e3567d8521935af5f2ce0f019f96492683a63922; frozen a38a4c7b3fbe8fd886d5a8a9aec73766cd91f8fe; original archive 294db79aba161440d17b2bd6447f9de7832c824f. Source manifest SHA256 5fd01d4829af7c18e3e65dcdd96daa7141c07f2abad4340f95a4d813678b2295 (17 pins); actual stdout SHA256 ce0c856065d1955307dc0776741b732e509587c75ccd93a696928f32c99b3194 (6,345 bytes; 60 event rows + summary); original binary SHA256 cc071309cf0f500d0bbcf65005d8bb91d6b3b7a4919a6906ae2b7e690fe7f906 (27,104 bytes). See ORIGINAL_SHA256, raw and metrics in originals. No replay.

## Observations
Real C++17 std::stable_partition, actual anonymous before/after only, discarded returned iterator. The selected query/skip and prediction are each logged and committed before the appropriate actual operation. Eight fixed cases (not statistically independent roots):

| H | E | Task | Chosen | Actual probe | First committed | Actual result |
|---|---|---|---|---|---|---|
| H0 | − | ECD | Q0 | BAE | D | DEC |
| H0 | − | CDE | skip | — | D | DCE |
| H0 | + | ECD | Q0 | EBA | E | EDC |
| H0 | + | CDE | skip | — | D | DEC |
| H1 | − | ECD | Q1 | ABE | C | CED |
| H1 | − | CDE | skip | — | C | CDE |
| H1 | + | ECD | Q1 | EAB | E | ECD |
| H1 | + | CDE | skip | — | C | CED |

8 teaching + 4 chosen probes + 8 final =20 real calls, correct8/8, informative query4/4 and skip4/4. Teaching leaves exactly two assignments; U queried collapses to one; K leaves E unresolved (first token still unanimous; full output not necessarily known). H0/H1 masks 136/285212672; U scores [4,6,2]/[4,2,6], K [8,6,6] (denominator8). Fees: common64, optional4, total68 quarter units; task score32−4=28, normalized .875 after optional cost only. Candidate includes 4B retained mask; source16B, receipts10/9/8B. 196 learner virtual splits are deterministic audited loop count, not independently instrumented time or power.

Counterfactual mathematical comparators, no alternate actual calls: strongest same-info and recent lawful info analytic tie .875; taught no-query forced guess, always effective, U-only fixed orientation, uniform four H-aware purchases and random U orientation .75; always fixed .625. Correct-half totals [16,16,12,16,14,14,14,14], fee quarters [4,4,0,8,4,8,4,4], net quarters [28,28,24,24,24,20,24,24]. Unknown/alias cases are analytic only, not actual negative trials. Generic query utility assumes best prediction; abstention on nonunanimity outside frozen cases would need explicit revised utility, not silently generalized here. Not proof of superior method, long-memory benefit, generalized cognition, consciousness, or First Mind.

## Execution/custody
One ordinary sandbox compile and actual, each exit0, no stderr or compile stdout; single ACTUAL_ONCE marker. No escalated execution, no live world/DB/IPC/GPU, no source changes post-freeze. Outer taskset/prlimit/timeout; observed role wait4 CPU .872630s, compile wall .907296435s, actual .011093242s, max role RSS 79,884 KiB (actual 48,512 KiB), max sampled allocated scratch 118,784 bytes; final scratch 43,177 logical/61,440 allocated (plus outer launch log). 256 MiB per-process AS, measured sampled scratch not hard global quota; not aggregate A1 qualification. All pins and original SHA verification passed; full raw backup and binary included.

## Review and next decision
Codex v1.1 01a2c504-d56c-74b3-a7b8-24ad09561f78 conditional GO for an actual chosen-input interface. Gemini Neon XHigh timed out without substantive output; no completed Gemini verdict. Three native Dots independently reviewed source and the root admitted exactly this one bounded diagnostic. FL01 fixed probe schedule vs FL02 real optional chosen input: a new source interface, not a novelty claim about information value (prior D4 theory already covers paid return choice). Do not expand this easy matrix or tune weights. Further work must identify an actual downstream consumer or independently meaningful capability, with a simple equal-information control; formal HOLDs remain.

After execution, root + three independent Dot raw-only audits all PASS. Each reconstructed the eight chronological sequences, actual 20 receipt/fee/serial records, masks, exact query scores and result commitments, comparator arithmetic and custody. Auditors independently used only literal tables or finite assignment enumeration against the raw evidence (no candidate replay/import). Final allocated evidence including temporary empty directory/outer log and original index =73,728 bytes. All 11 original indexed file hashes match.
