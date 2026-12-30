# NC02 private action/receipt experience — preregistration
Codex primary planning v2.8 turn 01a2c6ca-6305-7010-8e46-dfd5f98ff875.
Base: 3a56e7b544ff29e92bd9354ef001977a2b319fce, shared interface unchanged.
E126 source: 5af75ca6cdeb3271c5195a0f8700cf675999f5c0
`research/rd01/common_life_body_return/experiment.py` (Own, due_in,
packet, select/probe_select, adjudicate, fresh/owner_row).
Archive pinned by the shared README; no archive opened or world replayed.

## Minimal candidate and static admission criteria
- Header within this directory only; C++17, one instance for one nonzero
  opaque own identity, one action slot, one optional adjacent receipt. No
  world lookup, collection, global history, hidden labels, weights, model,
  scores, prediction, policy change, external effects, or new learning.
- Only an actual own action may open pending at its live source Own tick.
  Source must have valid E126 capacity, reserve and due interval; INIT
  isn't an action. Unresolved pending cannot be overwritten. Ticks
  strictly increase for new actions; no wrapping adjacency.
- Receipt admission requires the same owner, exact next tick, matching
  previous action and valid E126 local receipt structure. Preserve
  previous/maintenance/grant/continuation/due_in/reserve and alive
  exactly. Validate label/action consistency, next due interval and
  terminal/maintenance consistency. These are boundary checks, not
  recomputation of grant, donation, physical motion or world authority.
- Pending -> confirmed for actual GRANTED or APPLIED; pending ->
  rejected for explicit negative corresponding grant/continuation labels.
  For hold/cardinal actions, confirmed means the matching Own receipt
  arrived (NO_OWN_COLLECT/NONE), not that motion, query or intended
  physical outcome succeeded. Source/receipt are caller-provided actual
  world data; this component cannot establish authenticity itself.
- Pending -> unknown when explicitly closed without receipt; no negative
  reward, fabricated receipt or backfill. Invalid/cross-owner/mismatched/
  gapped receipt is refused without changing state. Every admitted
  terminal receipt closes the instance permanently, independent of
  action outcome. No update after closure or reuse for a new identity.
- Exact candidate static review against this interface and source.
  No runtime execution, replay, synthetic examples, source extraction
  of raw results, or compiler invocation by NC02; coordinator separately
  controls ordinary compile-only checks within the inherited budgets.
  No experimental acceptance or scientific claims.

Existing controls: main 457beea native/world/bounded_votes.hpp maintains
finite keyed signed votes; native/world/delayed_residual.hpp binds forecasts
to timed actual feedback and treats missing/uncertain separately; their
mechanisms operate on a different learning consumer. Use only bounded
storage and explicit missing-feedback principles here; do not instantiate
either or promote prior D7–D9 memory evidence into new learning without a
lawful consumer. Prior evidence remains unchanged and unrerun.
