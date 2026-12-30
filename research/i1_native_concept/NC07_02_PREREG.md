# NC07-02 active minimax inquiry and explicit correction — preregistration
Codex v3.2 actual 01a2c6fa-c4d9-73a0-a0b0-a64fc7277cc5; shared
types and scope at 1b084a876a4bf364e222286130ec06ee9876f8a9.
This lane supplies inquiry.hpp only, template-compatible with NC07-01
ConceptBook. The main learner and existing Memory/OwnEvent unchanged.
No archive opened, test/compile/run performed, or new data created.

- `clarify(book,memory,word)` queries only live owner-bound retained
  own events and the current finite `ConceptView` candidates of that
  defined word. Exclude a source already effectively marked for this
  word. Evaluate each predicate against that event: YES survives yes,
  NO survives no, UNKNOWN survives both. Compute worst remaining.
  Choose only strict reduction compared to current candidate count,
  minimizing worst remaining; exact tie preserves oldest retained
  iteration order, not a concept feature. No useful split, undefined
  concept, no candidates, wrong owner or terminal -> no useful inquiry
  (default structure); no fabricated label, no action/automatic teaching.
- `ConceptBook::correct(memory,id,new_label)` matches only that existing
  stable owner-local teaching ID, whose event remains retained. Require
  live same owner, changed label, not previously corrected. One explicit
  correction per mark in this initial bounded scope. Preserve id, source
  tick, original label, and all true own events; set current label and
  corrected flag only, consume no extra ID/slot. Invalid/missing/evicted/
  terminal/foreign/repeated or unchanged requests fail without mutation.
  No inference of lies, retroactive world correction, or automatic
  inconsistency cleanup. New views recompute from effective marks.
- Pure bounded C++17 source; no hidden target rule, no world/IPC,
  no new learning model, no persistent additional state. Actual shared
  engineering batch and independent review belong to root. No claims of
  natural language, cognition or concept generalization beyond tested
  finite hypotheses.
