# NC29 lane02 fixed competing activity policies
Primary v5.4, exact NC29 CONTRACT. This candidate only consumes a current lawful Controller `View`; no teacher labels/delay, source/hidden state, future arrivals, native session internals or evaluator link. It selects at most one action, with the driver committing before the actual native action. Controller independently rechecks legality and the single-slot boundary. Candidate choice itself grants no action, teaching or completion authority.

- B0 work-only: legal work or wait, never teaching (including when teaching is the sole legal opportunity).
- B1 teaching first and B2 work first: common sole legal activity, otherwise the stated priority; wait only if neither legal.
- B3 rotate only actual both-legal choices, starts WORK, then TEACH, and no change on single or no legal activity. The driver calls choose exactly once for each actual real slot and halts on rejected/invalid results; no lookahead calls. Copyable for exact snapshot custody.
- B4 fixed stateless priority: when both legal and at least one queued work due now, WORK. Else if the controller's actual teaching candidate appears at least twice among last12 demand arrivals, TEACH. Else WORK. Sole legal activity or WAIT otherwise. No tuning or alternative thresholds. Forced initial alternatives in intervention copy B4 with no independent policy-state change; later slots use the same policy.
- Persistent policy bytes `sizeof(Policy)` (strategy enum and one boolean); emitted reason is temporary, part of controller/evaluator bounded scratch budget. No history duplication, state beyond B3 rotation, new native functionality, learned model, or effect beyond the existing controller API.

Source-only before independent teacher freeze; no actual input or experiment executed in this lane.
