# R14 Q: v1 formal language entry stopped before decoding

**Engineering failure; full denominators retained; do not retry or score this group.** Q did not open its semantic answers after the failure. The existing structured results remain private, sealed, and do not demonstrate an improvement. This record exposes no prompts, answers, membership keys, case IDs, execution paths or per-row results.

| Stage | Actual action | What it proves |
|---|---|---|
| Structured | Single authorized run, 96/96 native calls; 29.256 s, 575,705,088 B sampled peak, 35,362,694 B products. Ledger SHA-256 `df9f97d6980dc94c54862d335314c8c7b921d8c87dbbbefceb2c4b926a1d232c`. | Three batches sealed. No structural or joint scores released. |
| Language base | Q made its one authorized launch; exit 1 after 0.151 s. Manifest present, no model runtime, **0/48 row starts, 0/48 completed**, no prediction seal. | The existing environment failed before the first model row. |
| Language candidate | Never launched, **0/48 attempted**. | No prediction seal and no performance claim. |
| Joint scoring | 0 rows scored; no new N calls on L plans, no score authorization and no world write. | No denominator reduction or double-run workaround. |

Frozen Q `6ff36b66997b6b620658030e9728c07b48203768`; L `57161246981658acd256d9eb891e6b032ef0f15c`; N `57654a1b15db6681958dee9696a790a1d96289ce`. L exit evidence: stderr SHA-256 `2d676acb49ecc3094217d290ca4bcf8f69f3bda869b6d7c370d2173f10bbf28d`, empty stdout SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`. Q preserved the irreversible claim and the original artifacts. No isolated private result was used to change L, N or an outcome threshold.

**Root cause independently reproduced without model data.** The v1 Q subprocess disables user-site with `PYTHONNOUSERSITE=1`, unlike the earlier public L runs. On the same project interpreter, a sterile import then raises `ModuleNotFoundError: No module named 'psutil'`; PyTorch is hidden as well. The public control's psutil 7.0.0 and torch 2.7.1+cu126 are existing packages outside the project venv. Turning user-site back on is not the proposed solution. First validate a strict, allowlisted dependency projection against the actual saved public runtime, in a separate branch and a real 8-row public run on both arms. Do not download, modify global packages or start a second v1 confirmation. Any later confirmation requires a different prospectively registered and isolated cohort and an explicit adjudicator decision.
