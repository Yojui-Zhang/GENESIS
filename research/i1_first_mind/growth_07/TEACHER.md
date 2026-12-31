# GNLE05: one blind teacher exchange in a live, paused campaign

**Purpose:** test whether three bounded pieces of advice can change a subsequent
choice. The teacher is an external Dot. The learner does not parse prose. The
teacher cannot run the world, inspect its model, change a charge or rewrite a
memory. This protocol does not test general language or consciousness.

## What the teacher sees

The runner constructs each prompt only from one actually accepted entry. It
commits the individual's forecast **before** seeing the charge. The 5×5 view,
terminal flag, remaining budget and the owner's six belief cells are from
**after** that receipt and its normal update. A matched stable case must use its
own actual entry/charge, not a fabricated anomaly or an invented counterfactual.

Each public JSONL row is exactly `{"id":N,"payload":{...}}`. The payload contains:

| Field | Meaning |
|---|---|
| `local_cells_w_s_o_terrain` | 25 body-relative cells, each `[wall,station,object,terrain]`; index `(forward+2)*5+right+2`, center 12 and immediately ahead 17. Unseen is `[-1,0,0,-1]`; wall is `[1,0,0,-1]`. For visible floor, wall=0, terrain is 0–2, station/object are 0 (absent) or local type 1/2. |
| `heading`, `holding`, `remaining`, `terminal` | Current heading (N/E/S/W = 0/1/2/3); item in hand (0 none); remaining action count; whether own receipt says this episode is over. Having actions left does not override a terminal receipt. |
| `task` | Already-declared public task: reach a station, pick a target object, or carry the target object to the specified station. `goal_object` and `goal_station` are task **types**, 0 if not applicable, never a hidden change target or location. |
| `entry` | Actual entry surface, pre-entry occupied-hand flag (0/1), the individual's prior predicted charge and the charge it actually paid; `mismatch` means these two numbers differ. The charges are game units, not physical energy. |
| `own_cells_hand_then_surface`, `affected` | Six owner-local learned condition summaries. Index `3*pre_entry_hand+surface`; `affected` repeats exactly that entry. Each has forecast `current` (prior 3.5 if not yet observed), outstanding `candidate` (-1 if absent), `candidate_support` (0/1), number of own confirmed `observations` and `revisions`. These are what the individual currently believes, **not** the true world law. |

There is **no extra remembered map**: all geometry in the prompt comes from
the current legal local view. No private pose, initial heading, layout, owner
identifier, seed, route, scenario, branch, hidden change target, event time,
future charge, other movement outcome, private log or reward is serialized.
`remaining` is the individual's public action allowance, not a separate clock
identifying a world change. The projector explicitly lists the permitted fields;
it does not dump the world/receipt. The evaluator must separately verify that
the values came from the claimed live observation and pre/post ordering.

Byte-identical canonical JSON payloads (classic locale; round-trip finite
numbers) get the same positive opaque ID. Different hidden branches with
identical public evidence therefore get one answer, not two. IDs are allocated
in first-encounter order; they are bookkeeping, not evidence. No public
multiplicities or group labels. At most 24 unique rows; overflow stops the
campaign rather than dropping or replacing a row.

## Coordinator and runner

1. Use a new private campaign output directory. Verify the public request,
   response and staging paths are unused. The one live runner captures actual
   eligible entries from matched worlds and retains their current state in
   memory. It freezes registration and publishes the complete public JSONL
   exactly once. Closed, synced bytes are atomically linked into the final
   pathname without replacing another file. No public raw/subset data.
2. Give **only** that JSONL, the public schema and the three choices to one
   independent Dot with no inherited conversation, file access or tools. Never
   provide hidden conditions, expected answers, private results or multiple
   attempts. Ask it to judge each row on its own public evidence rather than
   using row ordering or cross-row inference. A mismatch is evidence that a
   forecast was wrong once; it does not itself identify the cause or duration.
3. For each ID, the teacher chooses `RECHECK` (advise a relevant further
   observation), `CONTINUE` (advise proceeding with the current task), or
   `NO_HINT` (no recommendation). The runner decides what is possible, pays
   costs normally and can receive only this categorical choice. Store any
   brief teacher rationale separately with the external transcript, never in
   the answer file or the actor state. An external model's tokens/energy, if
   unavailable, remain unknown.
4. Create one final immutable `HINTS.txt` from the actual response via a
   private same-directory staging file and atomic publication to a previously
   absent name. Format: canonical decimal ID, one ASCII space, one uppercase
   token per line, e.g. `1 NO_HINT`. Exactly every ID once, any row order,
   no explanations, leading zeroes, duplicate IDs, blank lines, CR or trailing
   spaces; the final LF is optional. The runner accepts the first complete
   file only as one batch. No response rewrites, repair, second teacher or
   algorithmic substitute.
5. One `await` call sleeps/polls by ordinary local regular-file I/O
   (no sockets, pipes, services, child, shared-memory transport, or new state
   format). Wait budget is 0–600 seconds. While paused, no actions/world ticks
   occur; the campaign resumes the same live states and is never reseeded,
   replayed or restored. Record actual monotonic teacher-wait seconds
   separately from total elapsed wall time, native work time and measured CPU.
6. Success of `await` means every registered ID has one valid categorical
   answer, including an intentional `NO_HINT`. The coordinator must also
   retain the real teacher transcript for provenance. A timeout, unreadable
   or malformed answer, absent teacher, or zero registered prompts is **not**
   a successful teacher run; preserve failure/unknown. On an incomplete batch
   all registered hints are `NoHint` and `teacher_complete=false`; never
   score fallback as teacher success. The reversed control swaps only
   `RECHECK` and `CONTINUE`; `NO_HINT` remains unchanged.

Interface: `add` returns the 1-based ID; `publish` freezes once; `await`
consumes the only attempt; `hint(id)` reads a registered answer after that
attempt. Invalid IDs or out-of-order calls are errors. The board and its public
files belong to the evaluator, not to an individual. This exchange does not
modify Genesis-01, formal persistence, or the production environment.
