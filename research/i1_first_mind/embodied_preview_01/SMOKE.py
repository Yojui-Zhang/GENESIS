#!/usr/bin/env python3
"""Research-only driver: SMOKE.py ABS_NATIVE_BINARY NEW_OUTPUT_DIR DECIMAL_UINT64.
The caller enforces resource limits and draws the one seed only after source freeze.
No compilation, no seed generation/search, no alternative path, no retry or replay.
"""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

VIEW = ("status", "look", "map", "memory")
GOOD, BAD, FINAL = "Research-01.gnle", "Truncated.gnle", "Completed.gnle"
EMPTY, UNSAFE = "NoStep.gnle", "../escape.gnle"
NATIVE = ("owner world step age entries cost hand x y dir target_object target_station "
          "remaining pending terminal success obs nav model actor_fp world_fp bins").split()
STATE_KEYS = set(NATIVE) | {"present", "pid", "paused", "dirty"}
CHECKS = []
PROC = []


def gate(label, ok):
    if not ok:
        raise ValueError(label)
    CHECKS.append(label)


def write_json(path, obj):
    with path.open("x", encoding="utf-8") as file:
        json.dump(obj, file, ensure_ascii=False, indent=2)
        file.write("\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fnv(data):  # Existing core equality checksum, not authorship authentication.
    result = 14695981039346656037
    for byte in data:
        result = ((result ^ byte) * 1099511628211) & ((1 << 64) - 1)
    return result


def fields(line, tag):
    parts = line.split()
    if not parts or parts[0] != tag:
        raise ValueError("expected " + tag)
    values = {}
    for term in parts[1:]:
        k, sep, v = term.partition("=")
        if not sep or not k or not v or k in values:
            raise ValueError("invalid or duplicate field: " + repr(term))
        values[k] = v
    return values


def decimal_list(s):
    return tuple(int(t) for t in s.split(","))


def sem(s):
    return tuple(s[k] for k in NATIVE)


def commands(seed):
    # No external movement commands. Each process runs exactly once.
    one = [f"new {seed}", f"save {EMPTY}", *VIEW, *VIEW, "resume", "until pickup 128",
           "pause", *VIEW, f"save {GOOD}", f"save {UNSAFE}", "exit"]
    two = [f"open {GOOD}", *VIEW, f"open {BAD}", f"open {UNSAFE}", *VIEW, *VIEW,
           "resume", "run 128", "run 1", "pause", *VIEW, f"save {FINAL}", "exit"]
    return one, two


def execute(binary, work, out, name, cmds):
    base = out / name
    with base.with_suffix(".commands.txt").open("xb") as f:
        f.write(("\n".join(cmds) + "\n").encode("ascii"))
    with base.with_suffix(".commands.txt").open("rb") as stdin, \
         base.with_suffix(".stdout.txt").open("xb") as stdout, \
         base.with_suffix(".stderr.txt").open("xb") as stderr:
        proc = subprocess.Popen([str(binary), "--workdir", str(work)],
                                stdin=stdin, stdout=stdout, stderr=stderr, close_fds=True)
        timed_out = False
        try:
            rc = proc.wait(timeout=120)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            rc = proc.wait()
    raw = base.with_suffix(".stdout.txt").read_bytes()
    errors = base.with_suffix(".stderr.txt").read_bytes()
    record = {"name": name, "pid": proc.pid, "returncode": rc, "timed_out": timed_out,
              "commands": len(cmds), "stdout_bytes": len(raw), "stdout_sha256": sha(raw),
              "stderr_bytes": len(errors), "stderr_sha256": sha(errors)}
    PROC.append(record)
    write_json(base.with_suffix(".process.json"), record)
    gate(name + " native process exited cleanly, no stderr", rc == 0 and not timed_out and not errors)
    return parse(raw.decode("ascii").splitlines(), cmds, proc.pid, name)


def parse(lines, cmds, pid, label):
    start = fields(lines[0], "START")
    gate(label + " real PID/version", start["pid"] == str(pid) and start["version"] == "0.1")
    gate(label + " exited by command", lines[-1] == "EXIT reason=command code=0")
    blocks = []
    i = 1
    # A static human help line may appear after START but before the first command.
    if i < len(lines) and lines[i].startswith("Commands: "):
        i += 1
    for n, cmd in enumerate(cmds, 1):
        verb = cmd.split()[0]
        b = fields(lines[i], "BEGIN")
        gate(f"{label} {n} BEGIN", b == {"seq": str(n), "cmd": verb})
        i += 1
        body = []
        while i < len(lines) and not lines[i].startswith("STATE "):
            if lines[i].startswith(("BEGIN ", "END ", "EXIT ", "START ")):
                raise ValueError(f"{label} {n} premature frame boundary")
            body.append(lines[i])
            i += 1
        s = fields(lines[i], "STATE")
        i += 1
        e = fields(lines[i], "END")
        i += 1
        gate(f"{label} {n} actual bound STATE at a settled boundary",
             set(s) == STATE_KEYS and s["present"] == "1" and s["pid"] == str(pid)
             and s["pending"] == "0" and s["owner"] != s["world"] and int(s["owner"]) > 0
             and int(s["world"]) > 0 and 0 <= int(s["step"]) <= 128
             and len(decimal_list(s["bins"])) == 6
             and sum(decimal_list(s["bins"])) == int(s["entries"]))
        gate(f"{label} {n} END", e["seq"] == str(n) and e["cmd"] == verb)
        errors = [x for x in body if x.startswith("ERROR reason=")]
        expect_bad = cmd in (f"save {EMPTY}", f"save {UNSAFE}", f"open {BAD}", f"open {UNSAFE}")
        gate(f"{label} {n} expected command result", e["ok"] == ("0" if expect_bad else "1")
             and len(errors) == (1 if expect_bad else 0))
        events = [x for x in body if x.startswith(("COMMIT ", "RECEIPT "))]
        steps = int(e["steps"])
        active = cmd in ("until pickup 128", "run 128")
        gate(f"{label} {n} paid activity only on authorized advance",
             (0 < steps <= 128 if active else steps == 0) and len(events) == 2 * steps)
        if blocks and steps == 0:
            prev = blocks[-1]["s"]
            gate(f"{label} {n} zero-step semantic equality", sem(s) == sem(prev))
            if verb in VIEW or expect_bad or cmd in ("run 1", "exit"):
                gate(f"{label} {n} unmodified including pause/dirty", s == prev)
        if expect_bad:
            if cmd.endswith(UNSAFE):
                gate(f"{label} {n} unsafe name refused before file lookup",
                     "basename" in errors[0].lower())
            elif cmd.endswith(EMPTY):
                gate(f"{label} {n} specific unsupported zero-step boundary", "zero-step" in errors[0])
            else:
                gate(f"{label} {n} damaged copy invalid, not a missing-file refusal",
                     "checksum" in errors[0].lower() or "joint length" in errors[0].lower())
        if steps:
            audit_events(events, blocks[-1]["s"], s, label + " " + str(n))
        if verb in VIEW:
            gate(f"{label} {n} actual human view rendered",
                 bool(body) and body[0].split()[0] == verb.upper())
        blocks.append({"cmd": cmd, "s": s, "body": body, "steps": steps, "events": events})
    gate(label + " complete stream/no extra native commands", i == len(lines) - 1)
    return blocks


def audit_events(events, prev, state, label):
    step, age, cost, entries = (int(prev[k]) for k in ("step", "age", "cost", "entries"))
    hand, obs = prev["hand"], prev["obs"]
    nsteps = len(events) // 2
    for j in range(0, len(events), 2):
        c = fields(events[j], "COMMIT")
        r = fields(events[j+1], "RECEIPT")
        gate(f"{label} pair {j//2+1}: genuine ordered owner/action/observation",
             c["owner"] == r["owner"] == prev["owner"] and c["world"] == r["world"] == prev["world"]
             and c["action"] == r["action"] and c["action"] in ("Forward", "Left", "Right", "Pick", "Drop", "Stop")
             and c["obs"] == obs and c["pre_hand"] == r["pre_hand"] == hand
             and int(c["step"]) == step and int(r["step"]) == step + 1 and r["accepted"] == "1"
             and r["moved"] in ("0", "1") and 1 <= int(r["cost"]) <= 6
             and int(r["total"]) == cost + int(r["cost"])
             and (j+2 == len(events) or r["terminal"] == "0"))
        step += 1
        cost += int(r["cost"])
        entries += int(r["moved"])
        hand, obs = r["hand"], r["obs"]
    gate(label + " receipts reconcile to own clock, cost, hand and last observation",
         int(state["step"]) == step and int(state["age"]) == age+nsteps and int(state["cost"]) == cost
         and int(state["entries"]) == entries and state["hand"] == hand and state["obs"] == obs
         and int(state["remaining"]) == int(prev["remaining"])-nsteps and state["pending"] == "0"
         and state["terminal"] == r["terminal"] and state["success"] == r["success"])


def group(blocks, start):
    g = blocks[start:start + len(VIEW)]
    gate(f"complete display group at PID {g[0]['s']['pid']} frame {start+1}",
         tuple(x["cmd"] for x in g) == VIEW)
    s = g[0]["s"]
    gate(f"display group has no private/UI state drift PID {s['pid']} frame {start+1}",
         all(x["s"] == s for x in g))
    return {x["cmd"]: x["body"] for x in g}


def evidence_view(views, s, name, receipt=None):
    status = fields(views["status"][0], "STATUS")
    memory = fields(views["memory"][0], "MEMORY")
    gate(name + " display identity and lifetime", status["owner"] == memory["owner"] == s["owner"]
         and status["world_id"] == s["world"] and status["step"] == s["step"]
         and status["world_cost"] == s["cost"] and status["remaining"] == s["remaining"]
         and status["rel_x"] == s["x"] and status["rel_y"] == s["y"]
         and status["heading"] == ("N","E","S","W")[int(s["dir"])]
         and status["lifetime_steps"] == memory["lifetime_steps"] == s["age"]
         and status["lifetime_entries"] == memory["lifetime_entries"] == s["entries"]
         and status["paused"] == s["paused"] and status["terminal"] == s["terminal"]
         and status["success"] == s["success"] and status["task"] == "carry"
         and status["target_object"] == s["target_object"] and status["target_station"] == s["target_station"]
         and status["known_cells"] == memory["known_cells"]
         and status["holding"] == ("empty" if s["hand"] == "0" else s["hand"]))
    look = views["look"]
    gate(name + " own ordered 5x5 current observation", look[0].startswith("LOOK dimensions=5x5 ")
         and len(look) == 6 and all(row.split()[0] == "f="+str(2-i) and len(row.split()) == 6
                                     for i, row in enumerate(look[1:]))
         and look[3].split()[3].startswith("@"))
    mp = views["map"]
    rows = [re.fullmatch(r"y=(-?\d+) \|([?#0-2]{25})\|([?#.SOB]{25})\|([?MV@]{25})\|", r)
            for r in mp[2:27]]
    gate(name + " private 25x25 remembered map, observation coverage separate",
         mp[0].startswith("MAP dimensions=25x25 ") and len(rows) == 25
         and all(m and int(m[1]) == j-12 for j, m in enumerate(rows))
         and sum(m[4].count("@") for m in rows) == 1
         and sum(25-m[2].count("?") for m in rows) == int(status["known_cells"]))
    costs = [fields(x, "COST") for x in views["memory"][1:]]
    bins = decimal_list(s["bins"])
    gate(name + " six own paid conditions, honest unknowns",
         len(costs) == 6 and all(c["surface"] == str(i % 3)
             and c["hand"] == ("empty" if i < 3 else "loaded") and int(c["samples"]) == bins[i]
             and (c["value"] == "?" if bins[i] == 0 else c["value"] in ("1","2","3","4","5","6"))
             for i,c in enumerate(costs)))
    if int(s["age"]) == 0:
        gate("blank private map, no receipt, not a world-map leak",
             status["known_cells"] == "0" and views["status"][1:] == ["LAST action=none"]
             and all(m[2] == "?"*25 and m[3] == "?"*25 for m in rows))
    else:
        last = fields(views["status"][1], "LAST")
        gate(name + " human last receipt equals actual native paid action, hands, cost and step",
             len(views["status"]) == 2 and receipt is not None
             and last["from_step"] == str(int(s["step"])-1) and last["action"] == receipt["action"].lower()
             and last["cost"] == receipt["cost"] and last["moved"] == receipt["moved"]
             and last["accepted"] == receipt["accepted"] == "1"
             and last["pre_hand"] == ("empty" if receipt["pre_hand"] == "0" else receipt["pre_hand"])
             and last["post_hand"] == ("empty" if receipt["hand"] == "0" else receipt["hand"]))


def checkpoint(path, state, label):
    data = path.read_bytes()
    gate(label + " regular private bounded save", path.is_file() and not path.is_symlink()
         and path.stat().st_nlink == 1 and (path.stat().st_mode & 0o077) == 0 and 56 < len(data) <= 131072)
    magic, version, owner, world, age, step, wlen, alen = struct.unpack_from("<8sIQQQiII", data)
    gate(label + " independent header, lengths, age and IDs", magic == b"GMGNLE1\n" and version == 1
         and int(state["owner"]) == owner and int(state["world"]) == world and int(state["age"]) == age
         and int(state["step"]) == step and 0 < alen <= 65536 and 0 < wlen and 48 + wlen + alen + 8 == len(data))
    gate(label + " canonical whole, world and actor fingerprints match actual saved bytes",
         fnv(data[:-8]) == int.from_bytes(data[-8:], "little")
         and fnv(data[48:48+wlen]) == int(state["world_fp"])
         and fnv(data[48+wlen:-8]) == int(state["actor_fp"]))
    return data


def smoke(binary, out, seed):
    work = out / "work"
    work.mkdir(mode=0o700)
    c1, c2 = commands(seed)
    a = execute(binary, work, out, "first", c1)
    blank = a[0]["s"]
    gate("explicit unique input, new owner paused and completely blank",
         a[0]["body"] == [f"NEW seed={seed} source=explicit paused=1"]
         and blank["paused"] == "1" and all(blank[k] == "0" for k in
             ("step","age","entries","cost","hand","terminal","success","x","y"))
         and decimal_list(blank["bins"]) == (0,)*6)
    av0, av1 = group(a, 2), group(a, 6)
    gate("two consecutive blank inspections are byte-identical", av0 == av1)
    evidence_view(av0, blank, "birth")
    pickup = next(b for b in a if b["cmd"] == "until pickup 128")
    cut = pickup["s"]
    rr = fields(pickup["events"][-1], "RECEIPT")
    prior_receipts = (fields(x,"RECEIPT") for x in pickup["events"][1:-1:2])
    gate("first genuine paid target pickup, task not completed",
         pickup["body"][-1] == "ADVANCE stop=pickup" and rr["action"] == "Pick" and rr["pre_hand"] == "0"
         and rr["hand"] == cut["hand"] == cut["target_object"] and cut["hand"] != "0"
         and rr["terminal"] == cut["terminal"] == "0" and cut["success"] == "0"
         and cut["paused"] == "0" and int(cut["remaining"]) > 0
         and not any(r["action"]=="Pick" and r["pre_hand"]=="0" and r["hand"]==cut["target_object"]
                     for r in prior_receipts))
    ci = c1.index("pause") + 1
    avc = group(a, ci)
    evidence_view(avc, a[ci]["s"], "pickup", rr)
    good_save = a[c1.index(f"save {GOOD}")]
    gate("paid paused cut saved under requested name",
         good_save["body"] == [f"SAVE file={GOOD} atomic=1"] and good_save["s"]["dirty"] == "0"
         and good_save["s"]["paused"] == "1" and sem(good_save["s"]) == sem(cut))
    gate("no file from refused save, no unrelated work files",
         set(p.name for p in work.iterdir()) == {GOOD} and not (out/"escape.gnle").exists())
    cut_bytes = checkpoint(work/GOOD, cut, "cut save")
    with (work/BAD).open("xb") as file:
        file.write(cut_bytes[:-1])  # intentional separate, single-byte truncation, original unchanged
    gate("truncation isolated from original", (work/BAD).read_bytes() == cut_bytes[:-1]
         and (work/GOOD).read_bytes() == cut_bytes)
    b = execute(binary, work, out, "second", c2)
    restored = b[0]["s"]
    gate("distinct real process, complete settled owner/world/observation reinstated",
         PROC[0]["pid"] != PROC[1]["pid"] and b[0]["body"] == [f"OPEN file={GOOD} paused=1"]
         and restored["paused"] == "1" and restored["dirty"] == "0" and sem(restored) == sem(cut))
    bv0, bv1, bv2 = group(b, 1), group(b, 7), group(b, 11)
    gate("cross-PID and rejected-opens: status/last receipt/view/map/cost displays byte-identical",
         avc == bv0 == bv1 == bv2)
    move = b[c2.index("run 128")]
    final = move["s"]
    delivery = fields(move["events"][-1], "RECEIPT")
    gate("bounded autonomous delivery before/at deadline, no open-loop movement script",
         move["body"][-1] == "ADVANCE stop=terminal" and final["terminal"] == final["success"] == "1"
         and delivery["action"] == "Drop" and delivery["pre_hand"] == final["target_object"]
         and delivery["hand"] == "0" and final["hand"] == "0" and int(final["step"]) <= 128)
    again = b[c2.index("run 1")]
    gate("post-terminal run has no commit, receipt, cost, knowledge or new action",
         again["steps"] == 0 and again["body"] == ["ADVANCE stop=terminal"] and again["s"] == final)
    fi = c2.index("pause") + 1
    fv = group(b, fi)
    evidence_view(fv, b[fi]["s"], "delivery", delivery)
    gate("paused successful terminal snapshot saved",
         b[c2.index(f"save {FINAL}")]["body"] == [f"SAVE file={FINAL} atomic=1"]
         and b[-1]["s"]["paused"] == "1" and b[-1]["s"]["dirty"] == "0")
    final_bytes = checkpoint(work/FINAL, final, "completed save")
    gate("prior cut and damaged copy intact, no unexpected file, final different",
         (work/GOOD).read_bytes() == cut_bytes and (work/BAD).read_bytes() == cut_bytes[:-1]
         and final_bytes != cut_bytes and set(p.name for p in work.iterdir()) == {GOOD,BAD,FINAL}
         and not (out/"escape.gnle").exists())
    return {"owner": cut["owner"], "world": cut["world"], "cut_step": int(cut["step"]),
            "cut_cost": int(cut["cost"]), "cut_hand": int(cut["hand"]), "cut_bytes": len(cut_bytes),
            "cut_sha256": sha(cut_bytes), "truncated_sha256": sha(cut_bytes[:-1]),
            "terminal_step": int(final["step"]), "terminal_cost": int(final["cost"]),
            "terminal_bytes": len(final_bytes), "terminal_sha256": sha(final_bytes),
            "terminal_success": True, "equal_readonly_and_restore": True}


def main():
    if len(sys.argv) != 4:
        raise SystemExit("SMOKE.py ABS_NATIVE_BINARY NEW_OUTPUT_DIR DECIMAL_UINT64")
    binary, out = Path(sys.argv[1]), Path(sys.argv[2])
    st = sys.argv[3]
    if (not binary.is_absolute() or not binary.is_file() or binary.is_symlink()
            or not out.is_absolute() or not re.fullmatch(r"(?:0|[1-9][0-9]{0,19})", st)
            or int(st) >= (1 << 64)):
        raise SystemExit("explicit binary, new output directory and unique authorized uint64 seed required")
    os.umask(0o077)
    out.mkdir(mode=0o700)
    result = {"formal_cases": 1, "seed": st, "binary_sha256": sha(binary.read_bytes())}
    try:
        result["case"] = smoke(binary, out, st)
        result["driver_gate"] = "PASS"
    except Exception as e:
        result["driver_gate"] = "NOT_PASS"
        result["error"] = f"{type(e).__name__}: {e}"
        raise
    finally:
        result["completed_checks"] = len(CHECKS)
        result["processes_observed"] = PROC
        write_json(out/"checks.json", CHECKS)
        write_json(out/"result.json", result)
    print("SINGLE_SMOKE_DRIVER_PASS; independent raw-only audits still required")


if __name__ == "__main__":
    main()
