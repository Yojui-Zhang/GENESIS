# NC06-02 pure bounded recall — preregistration
Primary Codex v3.1 actual plan 01a2c6f0-8b6c-7c11-906d-b8be0f79ac42,
shared types and wire 288f88dd9f9bd07936c09294ecaa06af862cba1a.
The root grader and this component use identical frozen semantics below.
Source-only; no execution, old experiments, archive reads or invention.

- Read only the supplied owner-bound Memory via size(), at(i) oldest first,
  evicted(), owner(); terminal memory remains readable. No global/future
  source, no file I/O, no unbounded stores, no mutation. Return captured
  scope size and complete=!evicted for every memory answer; this flag is
  coverage of the captured window only (not full life or certainty).
- Last action: latest actual action, even explicit outcome rejection,
  KNOWN actual_action evidence. Latest successful collection: latest
  own GRANTED collection receipt tick; latest maintenance: latest own
  PAID/MISSED_TERMINAL label (2/3), not NOT_DUE; latest consent: latest
  own birth consent APPLIED/NOT_APPLIED label (1/2). These are KNOWN
  own_receipt evidence even when older events were evicted. If no
  matching retained event, UNKNOWN when evicted, otherwise KNOWN null
  with retained_aggregate evidence (none in the captured window).
- Collection count and direction bitmask (N,E,S,W low four bits):
  successful own collection only. KNOWN retained_aggregate with full
  capture; count PARTIAL lower bound when evicted, mask PARTIAL lower
  bound when evicted or successful collection direction unknown. Mask
  zero in a PARTIAL answer is a lower bound only, not absence.
- Any retained query intent: KNOWN 1 with intent evidence if observed;
  KNOWN 0 retained_aggregate only if full and absent; otherwise UNKNOWN.
  Confirmed query success always UNKNOWN because actual success is not a
  field in the source (neither HOLD nor optional confirmed details
  imply it). All UNKNOWN answers value null and none evidence kind.
- Current-only B0 receives final lawful CurrentOwn, retained_scope=1
  for a valid owner, complete=false. Current direct previous action and
  positive grant receipt tick, PAID/MISSED maintenance, APPLIED/NOT_APPLIED
  continuation answer latest-match queries KNOWN current_own. Collection
  count PARTIAL1 only for current actual GRANTED collection; otherwise
  UNKNOWN, never assumed zero. No direction/intent/query success guessed.
- No claim of learning, identity beyond a captured window, future facts
  or performance. Root owns one joint freeze and actual batch only.
