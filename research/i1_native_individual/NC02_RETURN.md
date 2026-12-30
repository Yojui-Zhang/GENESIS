# NC02 source-only return

## Candidate
- Preregistered: c29366cb4b540c5be85339cc2d20b6c06639872a.
- `experience.hpp` contains one private, noncopyable owner-bound slot.
  `begin` accepts actual own action at a live source tick; `receive`
  binds adjacent Own data; `mark_missing` closes the pending record as
  unknown. No late backfill after that explicit caller decision. A
  subsequent authentic live own action can replace a resolved record.
- Keep actual action label (not source ID, choice reason, target identity
  or chosen direction) and source due/reserve. Keep receipt tick,
  previous action, maintenance, grant, continuation, due/reserve and
  alive. Caller remains responsible for actual-action/receipt provenance.
- Receipt label classification is independent of invalid input: a
  false API return never mutates the record or implies action rejection.
  Terminal admitted receipts permanently close the instance.

## Static comparison and limits
E126 reference at pinned source 5af75ca6: `due_in` and `is_due`
L129–134, `Own` L188–201, `packet` L496–505, incoming previous/alive
checks L688–696, pre-debit maintenance and explicit grant results
L823–857, actual continuation labels L864–909, final own and INIT
receipts L966–978. Candidate checks due interval and maintenance/life
consistency, own identity, matching previous action, causal adjacency,
and matching explicit receipt type. This does not reimplement the
ledger or infer action success from reserve differences. Cardinal/hold
confirmed denotes receipt association, not effect efficacy.
Static reading supports source-level alignment of these boundaries;
runtime, compile, actual archive equivalence, real physics and
scientific outcomes are **UNVERIFIED** at NC02 handoff. No raw data
read, invented samples, world replay, compiler invocation, formal HOLD
release, or new learner. Prior bounded votes and delayed residual
controls remain unchanged and unrerun. No D7–D9 result or First Mind/
First Genesis acceptance claim.
