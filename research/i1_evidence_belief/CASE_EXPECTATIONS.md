# NC15-03 fixed native interaction and expected observations

This is a direct, explicitly allowlisted, versioned evidence acquisition interface. It does not retrieve from the NC14 task table, infer facts from natural language, use a model, or claim knowledge of the latest world outside the acquired formal source chain.

Root compiles the frozen native CLI with source.cpp and actor.cpp; startup accepts only the coordinator-supplied trusted `sources/` directory. All evidence is acquired by an explicit allowlisted `learn` command, not read ahead or automatically refreshed. Run `cli sources < commands.txt` once and retain exact stdout. The separate frozen `grade_cli.py commands.txt <saved-cli-stdout>` checks the saved response records only and never invokes the parser or actor a second time.

The preregistered 32-command sequence checks:

1. Empty initial state and unknown initial direct claim. AL12 explicit actual formal evidence gives WORLD_CORE_G2. Unrelated scope and missing claim remain unresolved.
2. AL13 formal supersession changes current architecture belief to G; historical AL12 remains inspectable with original value and version. AL13C is an actual distinct source revision corroborating the same AL-1.3 value, not an independent semantic majority vote.
3. AL14 changes current belief to I; historical AL12 and AL13 remain separately preserved with their source reference, source revision, digest, authority line and exact original line. Supported current evidence never includes a superseded version in its support.
4. PLAN14 is actual PROJECT_PLAN.md evidence for research_plan/first_mind_sequence=M>C>R. Its acquisition must not alter the architecture claim; research_plan/missing_claim stays unknown.
5. Reacquire old AL12 after AL14/PLAN14: latest-arrival B1 regresses to WORLD_CORE_G2; B0 first remains WORLD_CORE_G2; semantic-version-deduplicated B2 has tied votes and is unknown; B3 authority-aware current belief remains I. The distinct source ledger contains only five original references, observed orders 1–5; duplicate order6 is a new acquisition observation, not a new evidence vote or rewritten first receipt.
6. AL99 is not allowlisted and cannot be read; explicit wrong-scope/missing-key/missing-version lookups stay unresolved; current architecture is unchanged. Inspect returns only actually acquired records. Private actor logical state <=16 KiB, no external operation.

Expected status labels: `supported`, `superseded` (prior value preserved), `unknown`, `out_of_scope`. Empty values are output as JSON null. For an out-of-scope request, the returned support field contains the already observed but explicitly outside-scope references as diagnostic provenance only; the requested claim remains unresolved and all four baseline values are null. The weak finite comparison is only evidence-authority handling, not natural-language comprehension, external current facts, or consciousness. Source-extraction format and samples are fixed before execution.

Native commands: `learn <bundle ID>`, `ask|believe|why <scope> <key>`, `review <scope> <key> <version>`, `history <scope> <key>`, `inspect`, `status`, `quit`. They accept no arbitrary file path, command execution, URL, or natural-language question. Five explicit current corpus bundles are AL12/AL13/AL13C/AL14/PLAN14.
