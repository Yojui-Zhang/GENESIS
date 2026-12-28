"""Offline only. Detached data for the pinned E123 module, never a live Session."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json

REV = "2911d7397f338639f18eeb0fe9bf3d5ce64cc4dc"
MANIFEST = "f9a70e7a781cadff06a840c5b0d4f80bae788ce5d1597a85ea6c92eb601e8fe2"
LIMIT = 32768


@dataclass(frozen=True)
class Cut:
    world: object
    ledger: tuple
    own: tuple
    rays: tuple
    local: tuple
    policy: str
    counters: tuple
    actions: dict
    outcomes: dict
    passive: tuple
    raw_bytes: int
    prefix_sha: str


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(n, c):
    # The pinned source's own checks require assertions, including snapshot().
    if not __debug__:
        raise RuntimeError("assertions required")
    w, l = c.world, c.ledger
    t = l.tick
    require(type(t) is int and 0 < t < n.BATCH_CAP, "cut")
    require(c.policy in ("C", "W") and n.hexid(c.prefix_sha), "binding")
    require(l.retired == (None, None) and not l.missed, "terminal")
    require(type(c.raw_bytes) is int and 0 < c.raw_bytes <= n.RAW_CAP-n.STEP_BOUND-n.FINAL_RESERVE,
            "stream budget")
    require(n.canon(c.counters) == n.canon((t, t, 2*t, 2*t, 24*(t+1), 0)), "counters")
    for counts in (c.actions, c.outcomes):
        require(type(counts) is dict and all(k and type(v) is int and v > 0
                                            for k, v in counts.items()), "counts")
    # E123 counts Choice.reason, not Choice.action.
    reasons = {"ZERO_AT_NEXT_DUE", "FULL", "LOCAL_AVAILABLE", "NO_WIDTH_CLEAR",
               "BRAKE_DIRECTION_CHANGE", "FINITE_CLEAR_CENTER", "BOUNDED_MISS_CLEAR"}
    if c.policy == "W":
        reasons.update(("LOCAL_EMPTY_IMMINENT_DUE_RECHECK", "LOCAL_EMPTY_SHORT_WINDOW_RECHECK"))
    require(c.actions.keys() <= reasons and c.actions.get("LOCAL_AVAILABLE", 0) == len(l.resolved),
            "choice reasons")
    require(sum(c.actions.values()) == 2*t and c.outcomes == Counter(x[3] for x in l.resolved),
            "accounting")
    active = (True, True)
    n.admit(w, active)
    n.snapshot(l)
    require(n.whash(w) == l.world_sha256 and c.passive == n.raw(w)[2:], "world")
    require(n.canon(c.rays) == n.canon(n.actual_rays(w, active)), "rays")
    require(n.canon(c.local) == n.canon(n.reach(w, c.rays, active)), "reach")
    for i, p in enumerate(c.own):
        obj = w.objects[i]
        require(len(obj.motion) == 1 and obj.motion_start == (t-1)*n.DT and
                obj.motion[0].velocity == n.COMMANDS[p.previous], "track")
        outcomes = [x[3] for x in l.resolved if x[1] == n.OWNERS[i] and x[4] == t]
        require(len(outcomes) == int(p.previous == "COLLECT_ONE"), "claim")
        expected = n.packet(w, l, c.rays, c.local, i, p.previous,
                            "PAID" if n.is_due(l, i, t) else "NOT_DUE",
                            outcomes[0] if outcomes else "NO_OWN_COLLECT")
        require(n.canon(p) == n.canon(expected), "owner")
    require(len(c.own) == 2, "roster")


def encode(n, c):
    validate(n, c)
    raw = n.canon(dict(schema="I1-E123-F1", source=MANIFEST, phase="POSTCOMMIT_PREDECISION",
                       world=n.value(c.world), ledger=n.snapshot(c.ledger),
                       own=[n.own_data(p) for p in c.own], rays=c.rays, local=c.local,
                       policy=c.policy, counters=c.counters, actions=c.actions,
                       outcomes=c.outcomes, passive=c.passive, raw_bytes=c.raw_bytes,
                       prefix_sha=c.prefix_sha))
    require(len(raw) <= LIMIT, "size")
    return raw


def capture(n, session, prefix_sha):
    """Caller owns the independent prefix pin and safe point after both receipts."""
    require(type(session) is n.Session and not session.role_patches and not session.terminal_raw,
            "unsupported session")
    policy = {n.select: "C", n.select_wait: "W"}[session.policy]
    return encode(n, Cut(session.w, session.l, session.own, session.rays, session.local,
                         policy, session.read_guard()[:6], session.action_counts,
                         session.outcome_counts, session.initial_passive, n.raw_bytes, prefix_sha))


def ledger(n, fields):
    d = fields.copy()
    for k in ("paid", "waste", "offsite"):
        d[k] = tuple(n.Paid(*p) for p in d[k])
    d["grants"] = tuple(n.Grant(*g) for g in d["grants"])
    if d["process"] is not None:
        sid, tick, entries, old = d["process"]
        d["process"] = n.Process(sid, tick, tuple(n.Paid(*p) for p in entries),
                                 tuple(n.Paid(*p) for p in old))
    if d["pending"] is not None:
        sid, due, entries = d["pending"]
        d["pending"] = n.Pending(sid, due, tuple(n.Paid(*p) for p in entries))
    if d["release"] is not None:
        d["release"] = n.Release(*d["release"])
    return n.Ledger(**d)


def tuples(v):
    if isinstance(v, list):
        return tuple(map(tuples, v))
    if isinstance(v, dict):
        return {k: tuples(x) for k, x in v.items()}
    return v


def decode(n, raw, expected_sha, prefix_sha):
    require(type(raw) is bytes and 0 < len(raw) <= LIMIT, "size")
    require(sha256(raw).hexdigest() == expected_sha, "digest")
    try:
        d = tuples(json.loads(raw))
        require(d.pop("schema") == "I1-E123-F1" and d.pop("source") == MANIFEST and
                d.pop("phase") == "POSTCOMMIT_PREDECISION" and d["prefix_sha"] == prefix_sha,
                "binding")
        d["world"] = n.World.model_validate(d["world"])
        d["ledger"] = ledger(n, d["ledger"])
        d["own"] = tuple(n.Own(**{**p, "channels": tuple(n.Channel(**x) for x in p["channels"])})
                         for p in d["own"])
        c = Cut(**d)
        require(encode(n, c) == raw, "canonical round trip")
        return c
    except (AssertionError, KeyError, IndexError, TypeError, AttributeError,
            OverflowError, RecursionError) as exc:
        raise ValueError("invalid E123 cut") from exc


def save(n, cut, path):
    """Publish a complete file exactly once in a caller-owned private directory."""
    import os
    from tempfile import NamedTemporaryFile

    raw = encode(n, cut)
    with NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(raw)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)
    return sha256(raw).hexdigest()


def load(n, path, expected_sha, prefix_sha):
    """Read at most LIMIT+1 bytes, without following a final symlink."""
    import os
    import stat

    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        require(stat.S_ISREG(os.fstat(f.fileno()).st_mode), "not a regular file")
        return decode(n, f.read(LIMIT+1), expected_sha, prefix_sha)


def summary(n, cut):
    """Verifier output only. No actor receives this joint view."""
    return n.canon(dict(cut=sha256(encode(n, cut)).hexdigest(),
                        ledger=n.ledger_hash(cut.ledger), tick=cut.ledger.tick,
                        world=n.whash(cut.world), charged=cut.raw_bytes,
                        people=[n.h(n.own_data(p)) for p in cut.own],
                        due=[n.due_in(cut.ledger, i) for i in range(2)]))
