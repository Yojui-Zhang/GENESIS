# NC05-02 archived lifecycle consumer — source preregistration
Codex primary v3.0 turn 01a2c6e4-4ca7-7d31-aff8-8d412d5623b5.
Shared wire prereg cfe40802519f14196e9d51ddda3737f3bd9f8a88 and
NC04_SOURCE_SHA256 are normative. This lane implements only a new C++17
consumer, not the reader, any old actor/world, or a new learner. Six
NC04-B headers remain byte-identical. Source-only by Dot02; coordinator
controls one joint frozen actual batch, no independent compile/run here.

- CLI: observations.tsv execution.tsv expected.tsv, in that order. Stream
  current Own into one of three independent fixed Lifecycle objects.
  Route owner tag/tick and decision/final classification outside the
  actor. New owner requires initial alive INIT source; evidence reader
  establishes birth. Only then compare a decision proposal to its keyed
  archival Choice in external evaluator. Only exact parity permits a
  separately verified current execution confirmation. Never infer from
  expected, synthesize action/receipt, backfill or execute an unconfirmed
  proposal. No fallback. Unverified execution, mismatch, refused observe
  or refused confirmation stops that owner's stream (other owners remain
  independent), retaining existing experience. Thus contained mismatches
  and unknown are distinct from malformed input or unresolved wire
  integrity errors. Final live cap Own may be accepted, but no action is
  confirmed, and terminal Own never generates an action.
- Strict keyed source agreement for 44 observations/41 decision
  evaluation and independent execution rows, no extras, no duplicates,
  no repeated INIT or row after owner final. Every valid source row
  accounted even after stopped; evaluator rows consumed for bookkeeping
  only, not applied. Malformed/key/denominator error exits nonzero.
- Emit ASCII JSONL one own row per source plus summary. Separate
  after_observe and after_decision snapshots, including actual accepted
  metadata, proposal/intent/confirmed and candidate state, full private
  record plus separate detail/receipt, so resolving the previous
  experience remains visible before the next confirmation replaces it.
  External match and decision status, expected/verified evidence kept
  distinct from actor state. Summary counts each disposition and owner;
  label NC05_ARCHIVED_INDIVIDUAL_EXPERIENCE_INTEGRATION only when
  source denominators/joins complete and scope respected. This is
  bounded engineering integration, not policy superiority/learning,
  actual cognition, world-effect or milestone acceptance.
- Denominator is pinned; no predicted all-confirm count. Retain positives,
  failures, unknowns and censoring, even stopped/final cases. No old raw
  archive opened in this lane, no invented fixtures, no rerun.
