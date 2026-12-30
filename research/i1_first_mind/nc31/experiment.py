#!/usr/bin/env python3
"""NC31 one frozen, sequential native child-process experiment; no actor implementation."""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time

RAW_CAP = 128 * 1024 * 1024
PAIR_CAP = 256 * 1024
LINE_CAP = 2 * 1024 * 1024
ACTORS = ("A", "B")
OPS = {"STATUS", "RECALL", "EXPLAIN"}
CUTS = (8, 16)
SLOTS = 24
EPISODES = tuple(f"E{i:02d}" for i in range(1, 7))


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def wire(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            b = f.read(65536)
            if not b:
                return h.hexdigest()
            h.update(b)


def emit(kind, **fields):
    print(json.dumps({"kind": kind, **fields}, ensure_ascii=False,
                     sort_keys=True, separators=(",", ":"), allow_nan=False), flush=True)


def read_tsv(path, header):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 1024 * 1024,
         "expected bounded regular frozen input")
    with path.open("r", encoding="utf-8", newline="") as fp:
        r = csv.DictReader(fp, delimiter="\t")
        need(tuple(r.fieldnames or ()) == header, "input header mismatch")
        rows = list(r)
    need(all(None not in row and all(isinstance(v, str) for v in row.values()) for row in rows),
         "malformed TSV row")
    return rows


class Fixture:
    def __init__(self, forms_path, events_path, priority_path):
        self.forms = {}
        self.by_phrase = {}
        self.events = {}
        self.groups = {}
        self.priority = {}
        phrases = set()
        for r in read_tsv(forms_path, ("episode", "group", "actor", "form_id", "phrase", "op", "response", "delay")):
            e, a, f = r["episode"], r["actor"], r["form_id"]
            need(e in EPISODES and a in ACTORS and r["group"] in ("balanced", "asymmetric", "swap"),
                 "invalid episode/actor/group")
            group = self.groups.setdefault(e, r["group"])
            need(group == r["group"], "inconsistent group")
            d = self.forms.setdefault((e, a), {})
            need(f == f"F{len(d)+1:02d}" and len(d) < 10 and r["op"] in OPS and
                 0 < len(r["phrase"].encode("utf-8")) <= 256 and r["phrase"] not in phrases and
                 not any(c in r["phrase"] for c in ("\t", "\r", "\n", "\0")),
                 "invalid or duplicate independent form")
            delay = int(r["delay"])
            initial = len(d) < 3
            need((initial and r["response"] == "initial" and delay == 0) or
                 (not initial and r["response"] in ("answer", "decline") and 1 <= delay <= 3),
                 "invalid response/delay")
            row = {**r, "delay": delay}
            d[f] = row
            self.by_phrase[e, a, row["phrase"]] = row
            phrases.add(row["phrase"])
        need(len(phrases) == 120 and len(self.forms) == 12 and
             all(list(d) == [f"F{i:02d}" for i in range(1, 11)] and
                 {d[f"F{i:02d}"]["op"] for i in range(1, 4)} == OPS and
                 sum(x["response"] == "decline" for x in d.values()) == 1
                 for d in self.forms.values()), "incomplete admitted forms")
        for r in read_tsv(events_path, ("episode", "actor", "event_id", "form_id")):
            e, a = r["episode"], r["actor"]
            d = self.events.setdefault((e, a), [])
            need((e, a) in self.forms and r["event_id"] == str(len(d) + 1) and len(d) < 48 and
                 r["form_id"] in self.forms[e, a], "invalid event chronology")
            d.append(r["form_id"])
        need(set(self.events) == set(self.forms) and all(len(v) == 48 and
             len(set(v)) == 10 for v in self.events.values()), "incomplete fixed actor demands")
        for r in read_tsv(priority_path, ("episode", "priority")):
            need(r["episode"] in EPISODES and r["priority"] in ACTORS and r["episode"] not in self.priority,
                 "invalid priority row")
            self.priority[r["episode"]] = r["priority"]
        need(set(self.priority) == set(EPISODES) and
             all(sum(v == g for v in self.groups.values()) == 2 for g in ("balanced", "asymmetric", "swap")),
             "incomplete cohort")
        # Same source admission quotas; never select/reorder by outcome.
        def between(x, lo, hi):
            return lo <= x <= hi
        for e in EPISODES:
            def u(a, lo, hi):
                return sum(self.forms[e, a][f]["response"] != "initial"
                           for f in self.events[e, a][lo:hi])
            a, b = u("A", 0, 48), u("B", 0, 48)
            if self.groups[e] == "balanced":
                need(between(a, 20, 28) and between(b, 20, 28), "balanced quota")
            elif self.groups[e] == "asymmetric":
                need((between(a, 30, 36) and between(b, 8, 14)) or
                     (between(b, 30, 36) and between(a, 8, 14)), "asymmetric quota")
            else:
                need(any(between(u(x, 0, 24), 15, 18) and between(u(y, 0, 24), 4, 7) and
                         between(u(x, 24, 48), 4, 7) and between(u(y, 24, 48), 15, 18)
                         for x, y in (("A", "B"), ("B", "A"))), "swap quota")

    def create(self, e, mode, epoch):
        fields = ["create", mode, epoch]
        for a in ACTORS:
            for n in range(1, 4):
                f = self.forms[e, a][f"F{n:02d}"]
                fields.extend((f["phrase"], f["op"]))
        return fields

    def form(self, e, a, event_id):
        return self.forms[e, a][self.events[e, a][event_id - 1]]


def cpu_used():
    return sum(getattr(resource.getrusage(t), k)
               for t in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
               for k in ("ru_utime", "ru_stime"))


class Archive:
    def __init__(self, out, binary):
        self.out = out
        self.binary = binary
        self.process_dir = out / "processes"
        self.checkpoint_dir = out / "checkpoints"
        self.process_dir.mkdir()
        self.checkpoint_dir.mkdir()
        cpu = os.environ.get("NC31_STAGE_CPU", "")
        need(cpu.isdecimal() and 0 < int(cpu) <= 600, "exact root cumulative CPU allowance required")
        self.cpu_limit = int(cpu)
        self.live = None
        self.used_ids = set()

    def rel(self, path):
        return path.relative_to(self.out).as_posix()

    def bytes(self):
        n = 0
        for directory, _, files in os.walk(self.out, followlinks=False):
            for name in files:
                n += (Path(directory) / name).lstat().st_size
        return n

    def guard(self, reserve=0):
        n = self.bytes()
        need(n + reserve <= RAW_CAP, "cumulative originals byte cap")
        need(cpu_used() < self.cpu_limit, "cumulative child+driver CPU allowance exhausted")
        return n

    def cwd(self, run_id):
        p = self.checkpoint_dir / run_id
        p.mkdir()
        return p

    def start(self, run_id, episode, mode, scope, part, cwd, test=False):
        need(self.live is None, "prior native child not exited/waited")
        self.guard(LINE_CAP)
        remaining = math.floor(self.cpu_limit - cpu_used()) - 1
        need(remaining > 0, "no remaining child CPU allowance")
        inherited = resource.getrlimit(resource.RLIMIT_CPU)
        bounds = [remaining] + [int(x) for x in inherited if x != resource.RLIM_INFINITY]
        child_cap = min(bounds)
        need(child_cap > 0, "invalid inherited child CPU cap")
        process_id = f"{run_id}-p{part:02d}"
        need(process_id not in self.used_ids, "duplicate process output ID")
        self.used_ids.add(process_id)
        child = Child(self, run_id, episode, mode, scope, part, cwd, test, child_cap)
        self.live = child
        return child


class Child:
    def __init__(self, ar, run_id, episode, mode, scope, part, cwd, test, cpu_cap):
        self.ar, self.cwd = ar, cwd
        self.run_id, self.episode, self.mode, self.scope, self.part = run_id, episode, mode, scope, part
        self.id = f"{run_id}-p{part:02d}"
        base = ar.process_dir / self.id
        self.commands_path = base.with_suffix(".commands.tsv")
        self.stdout_path = base.with_suffix(".stdout.jsonl")
        self.stderr_path = base.with_suffix(".stderr")
        self.exit_path = base.with_suffix(".exit.json")
        self.commands = self.commands_path.open("xb")
        self.stdout = self.stdout_path.open("xb")
        self.stderr = self.stderr_path.open("xb")
        self.command_n = 0
        self.line_n = 0
        self.started_ns = time.monotonic_ns()
        argv = [str(ar.binary)] + (["--test"] if test else [])
        self.argv_mode = "test" if test else "normal"

        def limit_cpu():
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_cap, cpu_cap))

        try:
            self.proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=self.stderr,
                                         bufsize=-1, preexec_fn=limit_cpu)
        except BaseException:
            self.commands.close()
            self.stdout.close()
            self.stderr.close()
            raise
        self.pid = self.proc.pid
        emit("process_start", **self.common(), part=part, argv_mode=self.argv_mode,
             cwd=ar.rel(cwd), commands_path=ar.rel(self.commands_path),
             stdout_path=ar.rel(self.stdout_path), stderr_path=ar.rel(self.stderr_path),
             exit_path=ar.rel(self.exit_path), child_cpu_cap=cpu_cap,
             cumulative_cpu_at_launch=cpu_used())

    def common(self):
        return dict(scope=self.scope, run_id=self.run_id, episode=self.episode,
                    mode=self.mode, process_id=self.id, pid=self.pid)

    def command(self, fields, purpose, slot, expect="accepted"):
        need(self.proc.poll() is None and fields and all(isinstance(s, str) and
             not any(c in s for c in ("\t", "\r", "\n", "\0")) for s in fields), "invalid child command")
        self.ar.guard(LINE_CAP)
        line = ("\t".join(fields) + "\n").encode("utf-8")
        self.command_n += 1
        n = self.command_n
        first = self.line_n + 1
        cmd = fields[0]
        self.commands.write(line)
        self.commands.flush()
        emit("command_commit", **self.common(), command_id=n, command=cmd, slot=slot,
             purpose=purpose, command_sha=digest(line))
        need(self.proc.stdin.write(line) == len(line), "partial actual command submission")
        self.proc.stdin.flush()
        rows = []
        lines = []
        while True:
            b = self.proc.stdout.readline(LINE_CAP + 1)
            if b:
                self.stdout.write(b)
                self.stdout.flush()
                self.line_n += 1
            need(b and len(b) <= LINE_CAP and b.endswith(b"\n"), "native stdout ended or exceeded line cap")
            r = json.loads(b.decode("utf-8"))
            need(isinstance(r, dict) and r.get("pid") == self.pid and
                 r.get("command_id") == n and isinstance(r.get("kind"), str),
                 "native actual PID/command provenance mismatch")
            rows.append(r)
            lines.append(b)
            need(len(rows) <= 256, "native per-command event cap")
            if r["kind"] == "result":
                break
        need(r.get("command") == cmd and r.get("status") in ("accepted", "rejected", "idle"),
             "invalid native result sentinel")
        ref = {**self.common(), "command_id": n, "command": cmd, "slot": slot,
               "purpose": purpose, "stdout_first_line": first, "stdout_last_line": self.line_n,
               "command_sha": digest(line), "stdout_slice_sha": digest(b"".join(lines)),
               "result_line_sha": digest(lines[-1]), "status": r["status"]}
        emit("command_receipt", **ref)
        self.ar.guard()
        need(expect is None or r["status"] == expect, f"native command {cmd} unexpectedly {r['status']}")
        return {"ref": ref, "result": r, "events": rows[:-1]}

    def finish(self, normal=True):
        need(self.ar.live is self, "attempt to reap noncurrent child")
        try:
            if not normal and self.proc.poll() is None:
                self.proc.terminate()
            if self.proc.stdin:
                try:
                    self.proc.stdin.close()
                except BrokenPipeError:
                    pass
            # Preserve unexpected trailing bytes in bounded chunks instead
            # of allocating unbounded output in memory on a faulty child.
            trailing = 0
            while True:
                part = self.proc.stdout.read(65536)
                if not part:
                    break
                self.stdout.write(part)
                self.stdout.flush()
                trailing += len(part)
                if self.ar.bytes() > RAW_CAP and self.proc.poll() is None:
                    self.proc.terminate()
            rc = self.proc.wait()
        finally:
            self.proc.stdout.close()
            self.commands.close()
            self.stdout.close()
            self.stderr.close()
            self.ar.live = None
        meta = {**self.common(), "part": self.part, "returncode": rc,
                "normal_exit_requested": normal, "commands": self.command_n,
                "stdout_lines": self.line_n, "trailing_bytes": trailing,
                "elapsed_ns": time.monotonic_ns() - self.started_ns,
                "commands_sha": file_sha(self.commands_path), "stdout_sha": file_sha(self.stdout_path),
                "stderr_sha": file_sha(self.stderr_path), "cumulative_cpu_after_wait": cpu_used()}
        with self.exit_path.open("xb") as f:
            f.write(wire(meta) + b"\n")
        emit("process_exit", **meta, exit_path=self.ar.rel(self.exit_path))
        self.ar.guard()
        if normal:
            need(rc == 0 and not trailing, "native child did not exit cleanly after actual exit command")
        return meta

    def exit(self, slot, purpose="normal_exit"):
        result = self.command(["exit"], purpose, slot)
        return result["ref"], self.finish()


def actual_state(c):
    s = c["result"]["state"]
    need(isinstance(s, dict) and len(s["actors"]) == 2 and
         [a["actor"] for a in s["actors"]] == list(ACTORS), "expected actual paired state")
    native = [a["state"] for a in s["actors"]]
    for i, x in enumerate(native):
        q = x["resource"]
        need(s["actors"][i]["owner"] == ACTORS[i] and x["own_bytes"] <= 32768 and
             x["management_bytes"] <= 8192 and q["renewable"] and
             q["remaining"] + q["spent"] == q["total_granted"] <= 4 and
             q["serial"] == q["spent"] == x["activity_operations"] and
             x["sequence"] == x["evidence_order"] == x["experience_count"] == 0 and
             not x["goal_active"] and not x["native_pending_effect"],
             "actual private native conservation/authority/cap")
    pool = s["pool"]
    need(pool["allocated_a"] == native[0]["resource"]["total_granted"] and
         pool["allocated_b"] == native[1]["resource"]["total_granted"] and
         pool["shared_bytes"] <= 2048 and
         pool["unreleased"] + pool["pool"] + pool["allocated_a"] + pool["allocated_b"] == 4,
         "actual shared/native resource conservation")
    return s


def actor_state(s, actor):
    a = s["actors"][ACTORS.index(actor)]
    need(a["actor"] == a["owner"] == actor, "native owner mismatch")
    return a["state"]


def current_pending(s):
    return {a: actor_state(s, a)["resource"]["pending_id"] for a in ACTORS}


def checkpoint_info(ar, cwd, name):
    p = cwd / name
    need(p.is_file() and not p.is_symlink() and p.stat().st_size <= PAIR_CAP,
         "expected bounded actual pair checkpoint")
    return {"path": ar.rel(p), "sha256": file_sha(p), "bytes": p.stat().st_size}


def without_envelope(r):
    # Only transport envelope differs because a reopened process restarts
    # command numbering. No native state, qid, phase or details removed.
    return {k: v for k, v in r.items() if k not in ("pid", "command_id")}


class Teacher:
    def __init__(self, fixture, e):
        self.fixture, self.episode = fixture, e
        self.schedule = []
        self.qids = set()

    def due(self, child, slot, prior_state):
        need(all(q["due"] >= slot for q in self.schedule), "missed external actual teacher due")
        records = [q for q in self.schedule if q["due"] == slot]
        # Fixed actual paid order, then own actor order. Multiple actual old
        # or fresh qids can be due in one slot: deliver all, do not overwrite.
        records.sort(key=lambda q: (q["paid_slot"], ACTORS.index(q["actor"]), q["question_id"]))
        pending = current_pending(prior_state)
        out = []
        for q in records:
            actor = q["actor"]
            expected = "accepted" if pending[actor] == q["question_id"] else "rejected"
            if expected == "accepted":
                pending[actor] = ""
            r = child.command(["respond", actor, q["question_id"], q["response"],
                               q["op"] if q["response"] == "answer" else "STATUS"],
                              "teacher_due_queue", slot)
            item = {**q, "expected_native_status": expected, "respond_ref": r["ref"]}
            out.append(item)
            emit("teacher_submitted", **child.common(), slot=slot, teacher=item)
            self.schedule.remove(q)
        return out

    def receipts(self, child, slot, advance, due):
        ev = advance["events"]
        actual_receipts = [r for r in ev if r["kind"] == "response_receipt"]
        need(len(actual_receipts) == len(due), "actual due teacher receipt count mismatch")
        # Native loops A/B and each actor's own FIFO; incoming queue calls
        # need not globally match that actor order.
        ordered = [q for a in ACTORS for q in due if q["actor"] == a]
        delivered = []
        for q, r in zip(ordered, actual_receipts):
            need(r["actor"] == r["owner"] == q["actor"] and r["question_id"] == q["question_id"] and
                 r["response"] == q["response"] and r["op"] == q["op"] and
                 r["status"] == q["expected_native_status"], "stale/fresh actual native teacher authority mismatch")
            item = {**q, "actual_status": r["status"], "advance_ref": advance["ref"]}
            delivered.append(item)
            emit("teacher_delivery", **child.common(), slot=slot, teacher=item)
        return delivered

    def requests(self, child, slot, advance):
        steps = [r for r in advance["events"] if r["kind"] == "step_receipt"]
        need(len(steps) == 2 and [r["actor"] for r in steps] == list(ACTORS),
             "two actual own step receipts required")
        for r in steps:
            need(r["accepted"] and r["owner"] == r["actor"] and r["action"] in ("WORK", "TEACH", "WAIT"),
                 "actual legal own step rejected")
            if r["action"] != "TEACH":
                need(not r["learning"]["question_id"], "non-teach fake paid request")
                continue
            d = r["learning"]
            actor = r["actor"]
            need(d["action"] == "REQUEST_TEACHING" and d["question_id"] and
                 d["question_id"] not in self.qids and d["phrase"] == r["phrase"] and
                 d["budget_before"] == d["budget_after"] + 1, "invalid paid native teacher request")
            f = self.fixture.by_phrase[self.episode, actor, d["phrase"]]
            need(f["response"] in ("answer", "decline"), "known form requested as unknown")
            q = dict(actor=actor, question_id=d["question_id"], phrase=f["phrase"], form_id=f["form_id"],
                     paid_slot=slot, due=slot + f["delay"], delay=f["delay"],
                     response=f["response"], op=f["op"] if f["response"] == "answer" else None)
            self.qids.add(q["question_id"])
            self.schedule.append(q)
            emit("teacher_scheduled", **child.common(), slot=slot, teacher=q, advance_ref=advance["ref"])
        return steps


def do_slot(child, fixture, e, teacher, slot, previous, controlled=None):
    due = teacher.due(child, slot, previous)
    for a in ACTORS:
        for event_id in (2 * slot - 1, 2 * slot):
            f = fixture.form(e, a, event_id) if controlled is None else fixture.forms[e, a][controlled[a]]
            r = child.command(["submit", a, f["phrase"]], "external_arrival", slot)
            emit("external_arrival", **child.common(), slot=slot, actor=a, event_id=event_id,
                 form_id=f["form_id"], phrase=f["phrase"], submit_ref=r["ref"])
    result = child.command(["advance"], "one_actual_slot", slot)
    s = actual_state(result)
    need(s["slot"] == slot and s["active"], "actual slot advance mismatch")
    deliveries = teacher.receipts(child, slot, result, due)
    steps = teacher.requests(child, slot, result)
    return s, result, deliveries, steps

def state_digest(s):
    return digest(wire(s))


def normalize_advance(result):
    return {"events": [without_envelope(x) for x in result["events"]],
            "result": without_envelope(result["result"])}


def record_cut(ar, child, run_id, e, mode, slot, teacher):
    prior = child.command(["inspect"], "before_cut_inspect", slot)
    before = actual_state(prior)
    need(before["slot"] == slot and before["active"], "cut must begin with actual closed active state")
    epoch = f"NC31-{e}-cut{slot:02d}xx"  # same byte length as initial; only authorized epoch token changes
    pending_before = current_pending(before)
    schedule = [dict(q) for q in teacher.schedule]
    old = child
    cp = None
    save_ref = exit_ref = exited = open_ref = pause_ref = None
    if mode == "C1":
        pause = child.command(["pause", epoch], "same_process_pause", slot)
        pause_ref = pause["ref"]
    else:
        need(mode == "C2", "invalid cut mode")
        name = f"cut{slot:02d}.pair"
        save = child.command(["save", name], "actual_pair_checkpoint_save", slot)
        save_ref = save["ref"]
        cp = checkpoint_info(ar, child.cwd, name)
        exit_ref, exited = child.exit(slot, "actual_checkpoint_process_exit")
        child = ar.start(run_id, e, mode, "formal", old.part + 1, old.cwd)
        need(child.pid != old.pid and exited["pid"] == old.pid and exited["returncode"] == 0,
             "actual cross-process restart PID/wait mismatch")
        opened = child.command(["open", name, epoch], "actual_pair_checkpoint_open", slot)
        open_ref = opened["ref"]
        need(checkpoint_info(ar, child.cwd, name) == cp, "restore altered original checkpoint")
    paused = child.command(["inspect"], "paused_cut_inspect", slot)
    pstate = actual_state(paused)
    need(pstate["slot"] == slot and not pstate["active"] and
         not any(current_pending(pstate).values()), "actual pause/restore phase or old pending authority mismatch")
    # The external teacher schedule is intentionally *not* restored native
    # authority; old actual qids remain due in the external driver.
    need(teacher.schedule == schedule, "external due custody changed by cut")
    child.command(["resume"], "explicit_cut_resume", slot)
    resumed = child.command(["inspect"], "resumed_cut_inspect", slot)
    rstate = actual_state(resumed)
    need(rstate["slot"] == slot and rstate["active"], "explicit cut resume did not preserve closed slot")
    emit("cut", scope="formal", run_id=run_id, episode=e, mode=mode, slot=slot,
         old_process_id=old.id, old_pid=old.pid, new_process_id=child.id, new_pid=child.pid,
         true_restart=mode == "C2", epochbase=epoch, before_ref=prior["ref"],
         save_ref=save_ref, checkpoint=cp, exit_ref=exit_ref, exited=exited,
         open_ref=open_ref, pause_ref=pause_ref, paused_ref=paused["ref"], resumed_ref=resumed["ref"],
         before_state_sha=state_digest(before), paused_state_sha=state_digest(pstate),
         resumed_state_sha=state_digest(rstate), pending_before=pending_before,
         pending_after=current_pending(pstate), external_schedule=schedule)
    return child, rstate, before, pstate, resumed["ref"]


def trajectory(ar, fixture, e, mode):
    run_id = f"{e}-{mode}"
    cwd = ar.cwd(run_id)
    child = ar.start(run_id, e, mode, "formal", 1, cwd)
    teacher = Teacher(fixture, e)
    epoch = f"NC31-{e}-initial"
    child.command(fixture.create(e, "B0", epoch), "create_independent_pair", 0)
    init = child.command(["inspect"], "fresh_paused_inspect", 0)
    begin_state = actual_state(init)
    need(not begin_state["active"] and begin_state["slot"] == 0, "fresh runtime not paused")
    child.command(["resume"], "initial_explicit_resume", 0)
    start = child.command(["inspect"], "initial_resumed_inspect", 0)
    s = actual_state(start)
    need(s["slot"] == 0 and s["active"], "new runtime didn't begin at slot0")
    slot_hashes = []
    state_hashes = []
    cut_hashes = []
    learned = {a: set() for a in ACTORS}
    carry = {a: {} for a in ACTORS}
    saved_learned = {a: set() for a in ACTORS}
    need_unreobserved = {a: set() for a in ACTORS}
    accepted_carried = []
    accepted_learned = []
    renewed_without_observe = []
    actual_counts = {a: {"WORK": 0, "TEACH": 0, "WAIT": 0, "valid": 0,
                         "unknown_work": 0, "other_work": 0, "teacher_answer": 0,
                         "teacher_decline": 0, "teacher_rejected": 0} for a in ACTORS}
    old_refused = []
    cut_pending = []
    process_ids = [child.id]
    for slot in range(1, SLOTS + 1):
        s, advance, deliveries, steps = do_slot(child, fixture, e, teacher, slot, s)
        slot_hashes.append(digest(wire(normalize_advance(advance))))
        state_hashes.append(state_digest(s))
        for d in deliveries:
            a = d["actor"]
            if d["actual_status"] == "accepted":
                if d["response"] == "answer":
                    learned[a].add(d["phrase"])
                    actual_counts[a]["teacher_answer"] += 1
                else:
                    actual_counts[a]["teacher_decline"] += 1
            else:
                actual_counts[a]["teacher_rejected"] += 1
                old_refused.append({"actor": a, "slot": slot, "question_id": d["question_id"]})
        for obs in (r for r in advance["events"] if r["kind"] == "observation_receipt"):
            need_unreobserved[obs["actor"]].discard(obs["phrase"])
        for r in steps:
            a, act = r["actor"], r["action"]
            actual_counts[a][act] += 1
            if act == "WORK":
                st = r["functional"]["status"]
                need(r["functional"]["cost"] == 0 and not r["functional"]["confirmed"] and
                     r["op"] in OPS and r["functional"]["operation"] == r["op"],
                     "unexpected passive native effect or operation")
                if st == "accepted":
                    actual_counts[a]["valid"] += 1
                    w = carry[a].get(r["work_id"])
                    if w and r["phrase"] == w["phrase"] and slot <= w["due"]:
                        accepted_carried.append({"actor": a, "work_id": r["work_id"], "slot": slot,
                                                 "due": w["due"], "phrase": r["phrase"]})
                    if r["phrase"] in saved_learned[a]:
                        accepted_learned.append({"actor": a, "slot": slot, "work_id": r["work_id"],
                                                 "phrase": r["phrase"]})
                elif st == "unknown":
                    actual_counts[a]["unknown_work"] += 1
                else:
                    actual_counts[a]["other_work"] += 1
            elif act == "TEACH" and r["phrase"] in need_unreobserved[a]:
                renewed_without_observe.append({"actor": a, "slot": slot, "phrase": r["phrase"],
                                                "question_id": r["learning"]["question_id"]})
        if slot in CUTS:
            if mode == "C0":
                boundary = child.command(["inspect"], "continuous_cut_boundary_no_pause", slot)
                emit("continuous_boundary", **child.common(), slot=slot, inspect_ref=boundary["ref"],
                     state_sha=state_digest(actual_state(boundary)), pending=current_pending(s),
                     external_schedule=[dict(q) for q in teacher.schedule])
            else:
                child, resumed, before, paused, ref = record_cut(ar, child, run_id, e, mode, slot, teacher)
                if mode == "C2":
                    process_ids.append(child.id)
                cut_pending.extend((slot, a, q) for a, q in current_pending(before).items() if q)
                cut_hashes.append({"slot": slot, "paused_sha": state_digest(paused),
                                   "resumed_sha": state_digest(resumed)})
                for a in ACTORS:
                    x = actor_state(before, a)
                    carry[a].update({w["id"]: dict(w) for w in x["queue"]})
                    saved_learned[a].update(b["phrase"] for b in x["bindings"] if b["phrase"] in learned[a])
                    need_unreobserved[a] = {n["phrase"] for n in x["needs"]
                                           if n["state"] in ("unresolved", "expired", "pending")}
                s = resumed
    end = child.command(["inspect"], "terminal_inspect", SLOTS)
    terminal = actual_state(end)
    need(terminal["slot"] == SLOTS and all(q["due"] > SLOTS for q in teacher.schedule),
         "terminal state or overdue external schedule")
    exit_ref, exited = child.exit(SLOTS)
    emit("trajectory_end", scope="formal", run_id=run_id, episode=e, mode=mode,
         terminal_ref=end["ref"], terminal_sha=state_digest(terminal), exit_ref=exit_ref,
         final_process_id=child.id, final_pid=exited["pid"], process_ids=process_ids,
         actual_counts=actual_counts, external_schedule=teacher.schedule,
         cut_pending=cut_pending, refused_old_questions=old_refused,
         accepted_pre_cut_work=accepted_carried, accepted_pre_cut_learned=accepted_learned,
         reconsidered_without_reobserve=renewed_without_observe,
         slot_state_sha=state_hashes, slot_event_sha=slot_hashes, cut_state_sha=cut_hashes)
    return {"mode": mode, "terminal_sha": state_digest(terminal), "state": state_hashes,
            "events": slot_hashes, "cuts": cut_hashes, "process_ids": process_ids,
            "cut_pending": cut_pending, "refused_old_questions": old_refused,
            "accepted_pre_cut_work": accepted_carried, "accepted_pre_cut_learned": accepted_learned,
            "reconsidered_without_reobserve": renewed_without_observe}


def compare(e, c0, c1, c2):
    state_equal = [a == b for a, b in zip(c1["state"], c2["state"])]
    event_equal = [a == b for a, b in zip(c1["events"], c2["events"])]
    need(len(state_equal) == len(event_equal) == SLOTS, "comparison slot denominator")
    equal = (all(state_equal) and all(event_equal) and c1["cuts"] == c2["cuts"] and
             c1["terminal_sha"] == c2["terminal_sha"])
    emit("trajectory_compare", scope="formal", episode=e, mode="C1_vs_C2",
         state_equal_by_slot=state_equal, event_equal_by_slot=event_equal,
         cut_state_equal=c1["cuts"] == c2["cuts"], terminal_equal=c1["terminal_sha"] == c2["terminal_sha"],
         exact_continuity=equal, c0_raw_state_equal_by_slot=[a == b for a, b in zip(c0["state"], c1["state"])],
         c1_actual_cut_pending=c1["cut_pending"], c2_actual_cut_pending=c2["cut_pending"])
    return equal


def same_except_authorized_epoch(s, base):
    # Replace only exact new current epoch base-A/B fields, never a
    # substring of an old/new question ID or retained historical record.
    v = json.loads(json.dumps(s, ensure_ascii=False))
    for a in ACTORS:
        actor = v["actors"][ACTORS.index(a)]
        q = actor["state"]["resource"]
        expected = base + "-" + a
        need(actor["context"] == q["epoch"] == expected, "missing explicit authorized fresh epoch")
        actor["context"] = q["epoch"] = "AUTHORIZED_CURRENT-" + a
    return v


def control_result(case, ok, **fields):
    emit("control_result", scope="control", control_id=case,
         status="PASS" if ok else "FAIL", **fields)
    return int(ok)


def controls(ar, fixture):
    e = "E01"
    run_id = "controls"
    cwd = ar.cwd(run_id)
    teacher = Teacher(fixture, e)
    child = ar.start(run_id, e, "B1", "control", 1, cwd, test=True)
    passed = 0
    child.command(fixture.create(e, "B1", "NC31-CTL-initial"), "control_actual_create", 0)
    child.command(["resume"], "control_explicit_resume", 0)
    s = actual_state(child.command(["inspect"], "control_initial_inspect", 0))
    # Existing admitted form only; engineering fixture, never scientific
    # demand scoring. A remains unknown until a genuine paid request at2.
    for slot in (1, 2):
        s, result, _, _ = do_slot(child, fixture, e, teacher, slot, s, {"A": "F04", "B": "F01"})
    old = current_pending(s)["A"]
    due = [dict(q) for q in teacher.schedule if q["actor"] == "A" and q["question_id"] == old]
    need(old and len(due) == 1 and due[0]["due"] in (3, 4, 5),
         "actual pending control source unavailable")
    save = child.command(["save", "control-pending.pair"], "N08_N09_actual_save", 2)
    pending_cp = checkpoint_info(ar, cwd, "control-pending.pair")
    old_id, old_pid = child.id, child.pid
    xref, exited = child.exit(2, "N08_N09_actual_process_exit")
    child = ar.start(run_id, e, "B1", "control", 2, cwd, test=True)
    need(child.pid != old_pid and exited["returncode"] == 0, "control actual restart PID mismatch")
    op = child.command(["open", "control-pending.pair", "NC31-CTL-restored"], "N08_N09_actual_load", 2)
    rest = child.command(["inspect"], "N08_N09_restored_paused", 2)
    restored = actual_state(rest)
    need(restored["slot"] == 2 and not restored["active"] and not current_pending(restored)["A"] and
         checkpoint_info(ar, cwd, "control-pending.pair") == pending_cp,
         "actual control load/old authority failure")
    child.command(["resume"], "N09_resume", 2)
    before_idle = child.command(["inspect"], "N09_before_idle", 2)
    idle = child.command(["run"], "N09_no_new_input_idle", 2, expect="idle")
    after_idle = child.command(["inspect"], "N09_after_idle", 2)
    bs, az = actual_state(before_idle), actual_state(after_idle)
    idle_equal = bs == az == actual_state(idle)
    s = az
    stale = None
    next_ref = None
    next_pool = None
    # Fixed engineering continuation only: A's four previously retained
    # F04 observations outrank each distinct F05/F06/F07/F08 (two each).
    # Do not re-observe F04 before the real earliest release6 request.
    later_request = None
    later_delivery = None
    reconsidered = False
    after_cut_arrivals = []
    for slot in range(3, 7):
        a_form = f"F{slot+2:02d}"
        s, result, delivered, step_rows = do_slot(child, fixture, e, teacher, slot, s,
                                                 {"A": a_form, "B": "F01"})
        after_cut_arrivals.extend(obs["phrase"] for obs in result["events"]
                                  if obs["kind"] == "observation_receipt" and obs["actor"] == "A")
        if slot == 3:
            next_ref = result["ref"]
            next_pool = s["pool"]
        for d in delivered:
            if d["question_id"] == old:
                stale = d
        if slot == 6:
            a_step = next(r for r in step_rows if r["actor"] == "A")
            actual_id = a_step["learning"]["question_id"]
            if a_step["action"] == "TEACH" and actual_id:
                later_request = {"question_id": actual_id, "phrase": a_step["phrase"],
                                 "slot": slot, "advance_ref": result["ref"]}
                reconsidered = (later_request["phrase"] == due[0]["phrase"] and
                                actual_id != old and due[0]["phrase"] not in after_cut_arrivals)
    # Fixed through slot9, irrespective of answer or selected need; all
    # actual possible delay1..3 responses to the slot6 request are due.
    # Known own F01 work yields real live queue/completed IDs for semantic
    # corruption controls, never counted as natural formal work.
    for slot in range(7, 10):
        s, result, delivered, _ = do_slot(child, fixture, e, teacher, slot, s, {"A": "F01", "B": "F01"})
        for d in delivered:
            if later_request and d["question_id"] == later_request["question_id"]:
                later_delivery = d
    terminal_slot = 9
    inspect_boundary = child.command(["inspect"], "N08_retained_need_private_boundary_inspect", terminal_slot)
    s = actual_state(inspect_boundary)
    private_learned = False
    if later_delivery and later_delivery["actual_status"] == "accepted" and later_delivery["response"] == "answer":
        p = later_delivery["phrase"]
        mapped_a = {b["phrase"]: b["op"] for b in actor_state(s, "A")["bindings"]}
        mapped_b = {b["phrase"]: b["op"] for b in actor_state(s, "B")["bindings"]}
        private_learned = mapped_a.get(p) == later_delivery["op"] and p not in mapped_b
    emit("control_boundary", scope="control", control_id="N08-BOUNDARY",
         engineering_only=True, old_question_id=old, old_paid_phrase=due[0]["phrase"],
         post_cut_arrivals_before_reconsideration=after_cut_arrivals,
         later_actual_request=later_request, later_actual_delivery=later_delivery,
         reconsidered_without_reobserve=reconsidered, distinct_private_learned=private_learned,
         reconsideration_status="OBSERVED" if reconsidered else "UNVERIFIED",
         private_learning_status="OBSERVED" if private_learned else "UNVERIFIED",
         terminal_inspect_ref=inspect_boundary["ref"])
    claimed = next_pool is not None and all(next_pool[k] == bs["pool"][k] for k in
                ("unreleased", "pool", "reserved_a", "reserved_b", "allocated_a", "allocated_b",
                 "last_transfer_slot")) and next_pool["slot"] == 3
    passed += control_result("N08", stale is not None and stale["actual_status"] == "rejected",
                            old_process_id=old_id, old_pid=old_pid, new_process_id=child.id, new_pid=child.pid,
                            save_ref=save["ref"], exit_ref=xref, open_ref=op["ref"], checkpoint=pending_cp,
                            restored_ref=rest["ref"], actual_stale_delivery=stale, old_question_id=old)
    passed += control_result("N09", idle_equal and claimed,
                            checkpoint=pending_cp, before_ref=before_idle["ref"], idle_ref=idle["ref"],
                            after_ref=after_idle["ref"], next_actual_slot_ref=next_ref,
                            before_state_sha=state_digest(bs), after_state_sha=state_digest(az),
                            before_pool=bs["pool"], next_pool=next_pool)
    # At least one actual A known job attempted and live A queue with
    # distinct own phrase is required for semantic N07 and N12 malicious
    # copies to reach native validation. Fixed two admitted F01 inputs
    # per slot guarantee a remaining A job without fabricated state.
    qa = actor_state(s, "A")
    need(qa["queue"] and qa["attempted_mask"] != 0 and all(w["phrase"] not in
         {b["phrase"] for b in actor_state(s, "B")["bindings"]} for w in qa["queue"]),
         "actual semantic queue/control precondition absent")
    qsave = child.command(["save", "control-queue.pair"], "semantic_control_actual_save", terminal_slot)
    good = checkpoint_info(ar, cwd, "control-queue.pair")
    # All invalid copies in separate paths, same real original queue source.
    for n in (1, 2, 3, 4, 5, 6, 7, 12):
        case = f"N{n:02d}"
        name = f"invalid-{case}.pair"
        before = child.command(["inspect"], f"{case}_before_invalid_load", terminal_slot)
        mutate = child.command(["test_mutate", "control-queue.pair", name, case],
                               f"{case}_actual_negative_copy", terminal_slot)
        bad = checkpoint_info(ar, cwd, name)
        invalid = child.command(["open", name, f"NC31-CTL-{case}"], f"{case}_actual_invalid_load",
                                terminal_slot, expect=None)
        after = child.command(["inspect"], f"{case}_after_invalid_load", terminal_slot)
        b, a = actual_state(before), actual_state(after)
        ok = (invalid["result"]["status"] == "rejected" and b == a and
              checkpoint_info(ar, cwd, "control-queue.pair") == good and
              invalid["result"].get("state") == b)
        passed += control_result(case, ok, valid_checkpoint=good, invalid_checkpoint=bad,
                                source_save_ref=qsave["ref"], before_ref=before["ref"],
                                mutate_ref=mutate["ref"], rejected_open_ref=invalid["ref"],
                                after_ref=after["ref"], before_state_sha=state_digest(b),
                                after_state_sha=state_digest(a), rejection_reason=invalid["result"]["reason"])
        need(ok, "actual invalid-load control failed; no later action on uncertain state")
    # Explicit partial write injection on an isolated copy, not an original
    # formal checkpoint. Prior file content and valid runtime must survive.
    partial = cwd / "control-partial.pair"
    with (cwd / "control-queue.pair").open("rb") as src, partial.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    pre_file = checkpoint_info(ar, cwd, partial.name)
    b = child.command(["inspect"], "N10_before_save_failure", terminal_slot)
    fail = child.command(["test_save_fail", partial.name], "N10_actual_partial_save_failure",
                         terminal_slot, expect=None)
    a = child.command(["inspect"], "N10_after_save_failure", terminal_slot)
    post_file = checkpoint_info(ar, cwd, partial.name)
    partial_ok = (fail["result"]["status"] == "rejected" and pre_file == post_file and
                  actual_state(b) == actual_state(a) and
                  checkpoint_info(ar, cwd, "control-queue.pair") == good)
    passed += control_result("N10", partial_ok,
                            before_file=pre_file, after_file=post_file, valid_checkpoint=good,
                            before_ref=b["ref"], failed_save_ref=fail["ref"], after_ref=a["ref"],
                            before_state_sha=state_digest(actual_state(b)),
                            after_state_sha=state_digest(actual_state(a)))
    need(partial_ok, "actual partial-save control failed; no later native action")
    # Repeated load of actual valid no-pending source, explicit fresh
    # epoch only. No open/inspect/idle command acts or releases.
    first_base = "NC31-CTL-open1"
    second_base = "NC31-CTL-open2"
    o1 = child.command(["open", "control-queue.pair", first_base], "N11_first_actual_open", terminal_slot)
    i1 = child.command(["inspect"], "N11_first_paused_inspect", terminal_slot)
    o2 = child.command(["open", "control-queue.pair", second_base], "N11_second_actual_open", terminal_slot)
    i2 = child.command(["inspect"], "N11_second_paused_inspect", terminal_slot)
    s1, s2 = actual_state(i1), actual_state(i2)
    repeated_equal = (not s1["active"] and not s2["active"] and
                      same_except_authorized_epoch(s1, first_base) ==
                      same_except_authorized_epoch(s2, second_base))
    child.command(["resume"], "N11_explicit_resume", terminal_slot)
    i3 = child.command(["inspect"], "N11_before_no_input", terminal_slot)
    idle = child.command(["advance"], "N11_no_event_no_activity", terminal_slot, expect="idle")
    i4 = child.command(["inspect"], "N11_after_no_input", terminal_slot)
    idle_equal = actual_state(i3) == actual_state(idle) == actual_state(i4)
    passed += control_result("N11", repeated_equal and idle_equal and
                            checkpoint_info(ar, cwd, "control-queue.pair") == good,
                            valid_checkpoint=good, first_open_ref=o1["ref"], first_inspect_ref=i1["ref"],
                            second_open_ref=o2["ref"], second_inspect_ref=i2["ref"],
                            first_epochbase=first_base, second_epochbase=second_base,
                            before_idle_ref=i3["ref"], idle_ref=idle["ref"], after_idle_ref=i4["ref"],
                            before_idle_sha=state_digest(actual_state(i3)),
                            after_idle_sha=state_digest(actual_state(i4)), normalized_reopen_equal=repeated_equal)
    child.exit(terminal_slot, "control_final_exit")
    return passed


def main(argv):
    need(len(argv) == 6, "usage: experiment.py originals/genesis_mind forms.tsv events.tsv priorities.tsv originals/")
    binary, forms, events, priorities, out = (Path(x).resolve() for x in argv[1:])
    need(binary.is_file() and os.access(binary, os.X_OK) and out.is_dir() and not out.is_symlink(),
         "dedicated actual native executable/output missing")
    fixture = Fixture(forms, events, priorities)
    ar = Archive(out, binary)
    emit("configuration", forms_sha=file_sha(forms), events_sha=file_sha(events),
         priorities_sha=file_sha(priorities), episodes=6, modes=["C0", "C1", "C2"], cuts=list(CUTS),
         native_allocator="B0", control_allocator="B1", events_per_actor=48, slots_per_actor=24,
         pair_checkpoint_cap=PAIR_CAP, raw_cap=RAW_CAP, stage_cpu_cap=ar.cpu_limit,
         native_binary_sha=file_sha(binary))
    completed = 0
    restarts = 0
    equal = 0
    natural_learned = 0
    natural_carried = 0
    natural_stale = 0
    natural_reconsidered = 0
    try:
        for e in EPISODES:
            runs = {}
            for mode in ("C0", "C1", "C2"):
                runs[mode] = trajectory(ar, fixture, e, mode)
                completed += 1
            restarts += len(runs["C2"]["process_ids"]) - 1
            equal += compare(e, runs["C0"], runs["C1"], runs["C2"])
            c = runs["C2"]
            natural_learned += bool(c["accepted_pre_cut_learned"])
            natural_carried += bool(c["accepted_pre_cut_work"])
            natural_stale += bool(c["refused_old_questions"])
            natural_reconsidered += bool(c["reconsidered_without_reobserve"])
        passed = controls(ar, fixture)
        need(completed == 18 and restarts == 12 and ar.live is None, "actual formal process denominator")
        emit("summary", formal_trajectories=completed, formal_individual_sessions=completed*2,
             formal_demands=completed*96, formal_acts=completed*48, true_formal_restarts=restarts,
             exact_c1_c2_episodes=equal, natural_restored_learned_episodes=natural_learned,
             natural_carried_work_episodes=natural_carried, natural_stale_episodes=natural_stale,
             natural_reconsidered_episodes=natural_reconsidered, control_passed=passed,
             control_failed=12-passed, child_processes=len(ar.used_ids), originals_bytes=ar.guard(),
             cumulative_cpu=cpu_used(), source_effects=False, extra_formal_opportunities=False)
        return 0
    except BaseException:
        if ar.live is not None:
            ar.live.finish(normal=False)
        raise


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as exc:
        print(f"NC31_EXPERIMENT_STOP: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
