# Embodied Individual Preview v0.3 — native interface

The Linux command opens an **existing, owner-private directory** (0700). An individual is created **only after** the operator types `new`; the process never assigns a job at startup. One command per line; one flushed JSON reply per line. No network, teacher, external model, graphics service, or prerecorded individual is required.

## Quick start / 快速操作

```sh
STATE=$(mktemp -d "$HOME/genesis-embodied.XXXXXXXX")
./START.sh "$STATE"
```

At the native prompt:

1. `new` creates a blank individual and its new Carry world. `inspect` shows its identity, body and remaining steps. `observe` shows only its own local field of view. A blank individual has no task or past movement records; it can have observations immediately at birth.
2. `explore` pays for physical scouting until the individual has located two objects, or returns a limit. It **does not** assign the job or move either object. When the phase is `AWAIT_ASSIGN`, type **`assign`** once. `activity` now identifies the single externally assigned job.
3. `run` runs up to one physically completed relocation. In the ordinary case, three successive `run` commands complete the three temporary moves. Look at `phase` after each. `memory` shows the individual’s recorded Pick/Drop receipts in condensed form. Coordinates are relative to its own birth position, not a privileged world map. `why` explains the current decision using only the available evidence. `observe.view.objects` shows the last witnessed floor locations from its own map, not a fresh global lookup.
4. At `phase: RESTORE` and `stable: true`, type `pause`, `save`, then `quit`. Retain the directory path. A stable save is also possible after initial exploration, immediately after the grant, after each finished placement, or at completion. In the middle of a physical action/approach or while holding an object, save/pause may be rejected. There is no forced drop and no all-times crash-recovery claim.
5. Launch the same program with the same directory. Type `open`, then `inspect`, `memory` or `why`. The recovered session is paused. **Do not type `assign` again.** Type `resume` to perform the next recovery segment; use `run` again as needed. `COMPLETE` requires evidence of both original locations. If the world is inaccessible or steps are exhausted, the job can remain unfinished. Closing the process freezes the program: it does not age or act while closed.

**Only `save` writes the checkpoint.** `new` binds the empty directory to one owner/world; it does not create a usable birth checkpoint. `quit`/EOF do not implicitly save or throw away earlier valid saves. If there is no save at all, create a *different empty directory* for another new individual. An existing bound directory cannot be overwritten with `new`. The operator is responsible for keeping the directory private and choosing whether to continue an explicitly saved state. A terminal failure may leave unsaved, unfinished work. There is no history replay or cross-instance transfer interface.

## Commands / 回應

| Command | Native behavior |
|---|---|
| `new` | Create a new blank owner/world from independent operating-system randomness. No job implicit. |
| `inspect` | Owner/world IDs, PID, time, paid cost, hand/body/direction, remaining steps and phase. |
| `observe` | Actual public 5×5 egocentric sight; 25 cells in native back-to-front, left-to-right order. A cell is `[wall,station,object,surface]`; negative wall means unavailable/occluded. The front cell is index 17 (zero based). |
| `explore [N]` | Up to N native paid primitives, at most 128 total per life; stops when both items have been seen. |
| `assign` | The only operation issuing the pre-defined temporary-move + original-location return job. Requires both items observed, no prior grant, and a live unpaused individual. |
| `activity` | Granted task type and original grant step. |
| `memory` | Completed own movement events (ID, relative source/destination, actual Pick/Drop step and cumulative cost), first completed source per object, plus pending-move flag. No incomplete move is presented as completed. |
| `why` | Explanation derived from current body, goal state, observed constraints and (during restoration) B2 first-origin projection. Does not advance the world. |
| `run [N]` | Up to N paid primitives, at most one placement; explicit grant required. Running when already complete is a zero-cost no-op. |
| `pause` | Pause an existing session only at a supported stable boundary. No implied save. |
| `save` | At a stable boundary atomically replace `individual.gpv3`. Accepted regardless of paused state. |
| `open [OWNER WORLD]` | No active session only. Decode existing checkpoint under its registered identity, optionally checking both supplied IDs. Always paused after open. No task reissue. |
| `resume [N]` | Unpause and take the next bounded segment of a granted job. Resuming an unassigned paused checkpoint only unpauses it; no job is created. |
| `quit` | Exit without implicit save. |
| `help` | List command forms. |

Each response includes `ok`, `cmd`, `status`, and `state` (null without a session). Own state includes `owner`, `world` (decimal strings), `step`, `cost`, `remaining`, `hand`, `body`, `dir`, `granted`, `finished`, `events`, `phase`, `ready`, `stable`, `paused`, and `pid`. For bounded `explore/assign/run/resume` operations, `delta` reports paid actions, actual charge and newly completed movement records. Successful parsing or a completed command does **not** imply task success: `UNKNOWN`, `BLOCKED`, `INCOMPLETE`, or a bounded `LIMIT` is not `COMPLETE`. A limit defaults to 128; an explicit value must be in 1–128. Every query is zero-step, and no old task, world or movement is regenerated by a query. The bounded 128-step ceiling applies even across reopen.

A supported reproducibility input is `new OWNER WORLD SEED REF SWAP LAW FIRST THIRD S1 S2 S3` (unsigned decimal). This is the *same* birth code path as ordinary `new`, with supplied creation parameters. OWNER and WORLD must be nonzero; REF, FIRST and THIRD are 1 or 2; SWAP is 0 or 1; LAW is 0–3. The release does not include smoke tickets or maps. Neither the ticket nor hidden map/target/route/physical truth is echoed. No UI command accepts arbitrary coordinates or changes a world rule. There is no assessed sufficiency for arbitrary public writes or adversarial multi-user hosting. Use a directory the operator owns and can keep private; one live process at a time. State slots/identity are fixed names, opened relative to the locked directory. Ordinary replacement uses a bounded 16-KiB staging file, fsync, rename and directory sync, not a database or host-power-loss guarantee.
