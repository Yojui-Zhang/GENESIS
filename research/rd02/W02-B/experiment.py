"""W02-B offline, exact A receipt gate and copy-only negative diagnostics."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from itertools import product
from typing import NamedTuple
import json
import math

IDS = tuple("ABCD")
OWN_FIELDS = ("id", "tick", "reserve", "alive", "pose", "velocity", "local_stock", "ray", "previous", "outcome", "amount")
PROP_FIELDS = ("id", "tick", "command", "source")
LEDGER_FIELDS = ("reserve", "body", "pool", "unreleased", "spent")
REGION = ((-8, -28, 56), (74, -12, 72))
REST = (0, 0, 0)
INPUT = "/src/research/rd02/W02-A/originals/actual.log"
SIZE = 326053
SHA = "ceffc122b69d95cc0e91b555632b27e2a28ed7f6537ac1228ad3c4a943f8f386"
CAP = 256*1024
LOG_BYTES = 0
REASONS = ("DUPLICATE", "WRONG_ACTOR", "WRONG_TICK", "SOURCE_MISMATCH", "ILLEGAL_COMMAND", "SCHEMA")
BATCH_REASONS = ("MISSING_ACTOR", "ALREADY_SETTLED")
OUTCOMES = ("COLLECT_GRANTED", "NO_STOCK", "NOT_ELIGIBLE")


class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    alive: bool
    pose: tuple
    velocity: tuple
    local_stock: int | None
    ray: None
    previous: str
    outcome: str
    amount: int


class Proposal(NamedTuple):
    id: str
    tick: int
    command: str
    source: Own


class Ledger(NamedTuple):
    reserve: tuple
    body: tuple
    pool: int
    unreleased: int
    spent: int


class Cut(NamedTuple):
    pose: tuple
    vel: tuple
    aabb: tuple
    reach: bool
    raw_hex: tuple


class Rejected(ValueError):
    pass


def emit(kind, **fields):
    global LOG_BYTES
    line = json.dumps(dict(kind=kind, **fields), sort_keys=True, separators=(",", ":"), allow_nan=False)
    size = len(line.encode("ascii"))+1
    assert size <= 8192 and LOG_BYTES+size <= CAP, "trace cap"
    LOG_BYTES += size
    print(line, flush=True)


def unique_object(pairs):
    out = {}
    for k, v in pairs:
        assert k not in out, "duplicate JSON key"
        out[k] = v
    return out


def bad_constant(value):
    raise ValueError("nonfinite JSON constant")


def rows():
    with open(INPUT, "rb") as f:
        data = f.read(SIZE+1)
    assert len(data) == SIZE and sha256(data).hexdigest() == SHA, "A original identity mismatch"
    lines = data.splitlines()
    assert len(lines) == 340 and lines[0].startswith(b"BOUNDARY: ") and lines[-1].startswith(b"peak_rss_kib=")
    records = []
    kinds = {"schema", "init", "precommit", "solver_return", "commit", "close", "summary"}
    for number, line in enumerate(lines[1:-1], 2):
        assert 0 < len(line) <= 8192
        record = json.loads(line.decode("ascii"), object_pairs_hook=unique_object, parse_constant=bad_constant)
        assert type(record) is dict and record.get("kind") in kinds
        records.append((number, record))
    assert len(records) == 338
    return records


def int_vector(value, size):
    return type(value) is list and len(value) == size and all(type(v) is int for v in value)


def decode_own(raw):
    if type(raw) is not list or len(raw) != len(OWN_FIELDS):
        raise Rejected("SCHEMA")
    i, t, reserve, alive, pose, vel, stock, ray, previous, outcome, amount = raw
    if not (type(i) is str and i in IDS and type(t) is int and 0 <= t <= 4 and
            type(reserve) is int and reserve > 0 and type(alive) is bool and alive and
            int_vector(pose, 3) and int_vector(vel, 3) and
            (stock is None or type(stock) is int and 0 <= stock <= 4) and ray is None and
            type(previous) is type(outcome) is str and type(amount) is int):
        raise Rejected("SCHEMA")
    if not ((t == 0 and previous == "INIT" and outcome == "NONE" and amount == 0) or
            (t > 0 and previous == "COLLECT" and outcome in OUTCOMES and amount == int(outcome == "COLLECT_GRANTED"))):
        raise Rejected("SCHEMA")
    return Own(i, t, reserve, alive, tuple(pose), tuple(vel), stock, ray, previous, outcome, amount)


def actor_view(route, packet):
    """This is the only actor-facing value; no evaluator wrapper or context."""
    assert type(packet) is Own and packet.id == route and Own._fields == OWN_FIELDS
    assert not hasattr(packet, "__dict__") and type(packet.pose) is type(packet.velocity) is tuple
    return packet


def decode_packets(raw, enum):
    assert type(raw) is list and len(raw) == 4
    decoded = tuple(decode_own(p) for p in raw)
    assert tuple(p.id for p in decoded) == enum and set(enum) == set(IDS)
    return {p.id: actor_view(p.id, p) for p in decoded}


def root_of(record):
    r = record["root"]
    assert type(r) is list and len(r) == 4 and all(type(v) is str for v in r[:3])
    assert r[0] in ("S", "F", "D") and r[1] in ("FIXED", "ROTATE") and r[2] in ("ABCD", "DCBA")
    assert type(r[3]) is int and r[3] in (0, 1)
    return tuple(r)


def ledger(raw):
    assert type(raw) is list and len(raw) == 5 and int_vector(raw[0], 4) and int_vector(raw[1], 4)
    assert all(type(x) is int for x in raw[2:])
    l = Ledger(tuple(raw[0]), tuple(raw[1]), *raw[2:])
    return valid_ledger(l)


def valid_ledger(l):
    cells = (*l.reserve, *l.body, l.pool, l.unreleased, l.spent)
    assert all(type(v) is int and v >= 0 for v in cells) and sum(cells) == 32
    assert l.body == (2,)*4 and all(v > 0 for v in l.reserve)
    return l


def move_reserve(l, i, delta, **kwargs):
    res = list(l.reserve)
    res[IDS.index(i)] += delta
    return valid_ledger(l._replace(reserve=tuple(res), **kwargs))


def q64_of_hex(h):
    assert type(h) is str
    v = float.fromhex(h)
    assert math.isfinite(v) and v.hex() == h and v*64 == round(v*64)
    return round(v*64)


def cuts(raw, root):
    assert type(raw) is dict and set(raw) == set(IDS)
    result = {}
    for i in IDS:
        body = raw[i]
        assert type(body) is dict and set(body) == {"pose", "vel", "aabb", "reach", "hex"}
        assert int_vector(body["pose"], 3) and int_vector(body["vel"], 3)
        pose, vel = tuple(body["pose"]), tuple(body["vel"])
        assert pose == (22*root[2].index(i), 16 if root[0] == "D" else 0, 64) and vel == REST
        assert type(body["hex"]) is list and len(body["hex"]) == 6
        assert tuple(q64_of_hex(h) for h in body["hex"]) == (*pose, *vel)
        box = body["aabb"]
        assert type(box) is list and len(box) == 2 and all(int_vector(b, 3) for b in box)
        lo, hi = (tuple(b) for b in box)
        assert (lo, hi) == tuple(tuple(v+n for v in pose) for n in (-8, 8))
        a, b = REGION
        reach = (min(hi[0], b[0])-max(lo[0], a[0]) > 0 and
                 min(hi[2], b[2])-max(lo[2], a[2]) > 0 and 0 <= lo[1]-b[1] <= 8)
        assert type(body["reach"]) is bool and body["reach"] == reach
        result[i] = Cut(pose, vel, (lo, hi), reach, tuple(body["hex"]))
    return result


def expected_own(i, tick, cut, l, previous, report):
    c = cut[i]
    return Own(i, tick, l.reserve[IDS.index(i)], True, c.pose, c.vel,
               l.pool if c.reach else None, None, previous, *report)


def audit_settlement(root, t, before_cut, after_cut, before, commit):
    eligible = tuple(i for i in IDS if before_cut[i].reach and after_cut[i].reach and
                     before_cut[i].pose == after_cut[i].pose and before_cut[i].vel == after_cut[i].vel == REST)
    ring = IDS if root[1] == "FIXED" else IDS[t-1:]+IDS[:t-1]
    order = tuple(i for i in ring if i in eligible)
    assert commit["eligible"] == list(eligible) and commit["ring"] == list(ring) and commit["order"] == list(order)
    events = commit["events"]
    releases = int(root[0] in ("S", "D") and t <= 3)
    assert type(events) is list and len(events) == 8+releases
    current = before
    reports = {}
    for i, event in zip(IDS, events[:4], strict=True):
        assert type(event) is list and len(event) == 4 and event[:2] == ["upkeep", i]
        assert type(event[2]) is int and event[2] == 1
        current = move_reserve(current, i, -1, spent=current.spent+1)
        assert ledger(event[3]) == current
    settlement_order = order+tuple(i for i in IDS if i not in eligible)
    for i, event in zip(settlement_order, events[4:8], strict=True):
        assert type(event) is list and len(event) == 5 and event[:2] == ["collection", i] and i not in reports
        outcome = "NOT_ELIGIBLE" if i not in eligible else "NO_STOCK" if current.pool == 0 else "COLLECT_GRANTED"
        amount = int(outcome == "COLLECT_GRANTED")
        assert event[2] == outcome and type(event[3]) is int and event[3] == amount
        if amount:
            current = move_reserve(current, i, 1, pool=current.pool-1)
        assert ledger(event[4]) == current
        reports[i] = (outcome, amount)
    if releases:
        event = events[8]
        assert type(event) is list and len(event) == 3 and event[0] == "release" and type(event[1]) is int and event[1] == 1
        current = valid_ledger(current._replace(pool=current.pool+1, unreleased=current.unreleased-1))
        assert ledger(event[2]) == current
    assert set(reports) == set(IDS) and ledger(commit["ledger"]) == current
    return current, reports


class Gate:
    """Narrow offline one-round candidate; caller/root comes from trusted evaluator."""
    def __init__(self, root, t, enum, sources, source_cut, before):
        self.root, self.t, self.enum = root, t, enum
        self.sources = dict(sources)
        self.source_cut, self.before = dict(source_cut), before
        self.accepted = {}
        self.settled = False
        assert set(sources) == set(IDS) and all(p.tick == t-1 and p.id == i for i, p in sources.items())

    def state(self):
        return (self.root, self.t, self.enum, tuple(self.sources[i] for i in IDS),
                tuple(self.source_cut[i] for i in IDS), self.before,
                tuple(self.accepted[i] for i in IDS if i in self.accepted), self.settled)

    def view(self, route):
        return actor_view(route, self.sources[route])

    def submit(self, route, raw):
        if self.settled:
            raise Rejected("ALREADY_SETTLED")
        if type(raw) is not list or len(raw) != 4:
            raise Rejected("SCHEMA")
        i, t, cmd, value = raw
        if not (type(i) is str and i in IDS and type(t) is int and 0 <= t <= 3 and type(cmd) is str):
            raise Rejected("SCHEMA")
        if route not in IDS or i != route:
            raise Rejected("WRONG_ACTOR")
        if t != self.t-1:
            raise Rejected("WRONG_TICK")
        if cmd != "COLLECT":
            raise Rejected("ILLEGAL_COMMAND")
        p = decode_own(value)
        if p.id != route:
            raise Rejected("WRONG_ACTOR")
        if p.tick != t:
            raise Rejected("WRONG_TICK")
        if p != self.view(route):
            raise Rejected("SOURCE_MISMATCH")
        if route in self.accepted:
            raise Rejected("DUPLICATE")
        self.accepted[route] = Proposal(i, t, cmd, p)
        return None

    def settle(self, solver, commit):
        if self.settled:
            raise Rejected("ALREADY_SETTLED")
        if set(self.accepted) != set(IDS):
            raise Rejected("MISSING_ACTOR")
        assert solver["kind"] == "solver_return" and commit["kind"] == "commit"
        for row in (solver, commit):
            assert root_of(row) == self.root and type(row["tick"]) is int and row["tick"] == self.t
        after_cut = cuts(solver["physical"], self.root)
        assert after_cut == self.source_cut, "actual A stationary-cut mismatch"
        after, reports = audit_settlement(self.root, self.t, self.source_cut, after_cut, self.before, commit)
        actual = decode_packets(commit["fresh"], self.enum)
        for i in IDS:
            p = self.accepted[i]
            f = actual[i]
            assert f == expected_own(i, self.t, after_cut, after, p.command, reports[i])
            assert f.reserve == p.source.reserve-1+f.amount
            assert f.pose == p.source.pose and f.velocity == p.source.velocity == REST and f.ray is None
        self.settled = True
        return after_cut, after, actual


def expect_rejection(gate, expected, call, **context):
    before = gate.state()
    try:
        value = call()
    except Rejected as err:
        reason = str(err)
        unchanged = gate.state() == before
        if reason != expected or not unchanged:
            emit("negative_failure", expected=expected, reason=reason, unchanged=unchanged, **context)
            raise AssertionError("wrong rejection reason or changed state") from err
        return reason
    else:
        emit("negative_failure", expected=expected, reason="ACCEPTED", unchanged=gate.state() == before,
             returned_value=value is not None, **context)
        raise AssertionError("negative unexpectedly accepted")


def actor_negatives(gate, route, raw, counts, context):
    mask = 0
    for bit, expected in enumerate(REASONS):
        fork = deepcopy(gate)
        mutation = deepcopy(raw)
        if expected == "DUPLICATE":
            assert fork.submit(route, mutation) is None
        elif expected == "WRONG_ACTOR":
            mutation[0] = IDS[(IDS.index(route)+1)%4]
        elif expected == "WRONG_TICK":
            mutation[1] = (mutation[1]+1)%4
        elif expected == "SOURCE_MISMATCH":
            mutation[3][2] += 1
        elif expected == "ILLEGAL_COMMAND":
            mutation[2] = "UNSUPPORTED"
        elif expected == "SCHEMA":
            mutation.append({"peer_reserve": 0})
        else:
            raise AssertionError("unfrozen negative")
        reason = expect_rejection(fork, expected, lambda: fork.submit(route, mutation), actor=route, **context)
        counts[reason] += 1
        mask |= 1 << bit
    return mask


def digest(packet):
    return sha256(json.dumps(packet, separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()


def check_row(row, root, kind, t=None):
    assert row["kind"] == kind and root_of(row) == root
    if t is not None:
        assert type(row["tick"]) is int and row["tick"] == t


def run_tick(root, t, enum, current, current_cut, current_ledger, source_line, pre, ret, commit,
             counts, stocks):
    pn, pr = pre
    rn, sr = ret
    cn, cr = commit
    check_row(pr, root, "precommit", t)
    check_row(sr, root, "solver_return", t)
    check_row(cr, root, "commit", t)
    assert source_line < pn < rn < cn
    assert cuts(pr["physical"], root) == current_cut and ledger(pr["ledger"]) == current_ledger
    raw = pr["proposals"]
    assert type(raw) is list and len(raw) == 4
    gate = Gate(root, t, enum, current, current_cut, current_ledger)
    empty = deepcopy(gate)
    context = dict(root=root, tick=t, rows=(source_line, pn, rn, cn))
    masks = {}
    for route, value in zip(enum, raw, strict=True):
        frozen = deepcopy(value)
        masks[route] = actor_negatives(gate, route, value, counts, context)
        assert gate.submit(route, value) is None and value == frozen
        counts["proposal"] += 1
        counts["init_source" if t == 1 else "continuity"] += 1
    assert set(gate.accepted) == set(IDS) and all(gate.accepted[i].source == current[i] for i in IDS)
    for route, value in zip(enum, raw, strict=True):
        if route != IDS[-1]:
            assert empty.submit(route, value) is None
    assert set(empty.accepted) == set(IDS[:-1])
    reason = expect_rejection(empty, BATCH_REASONS[0], lambda: empty.settle(sr, cr), **context)
    counts[reason] += 1
    after_cut, after, actual = gate.settle(sr, cr)
    counts["settlement"] += 1
    repeat = deepcopy(gate)
    reason = expect_rejection(repeat, BATCH_REASONS[1], lambda: repeat.settle(sr, cr), **context)
    counts[reason] += 1
    sources = tuple(gate.accepted[i].source for i in IDS)
    proposals = tuple(gate.accepted[i] for i in IDS)
    fresh = tuple(actor_view(i, actual[i]) for i in IDS)
    for p, f in zip(sources, fresh, strict=True):
        assert p.id == f.id and f.tick == p.tick+1 and p.pose == f.pose and p.velocity == f.velocity == REST
        assert p.ray is f.ray is None
        counts["fresh"] += 1
        counts[f.outcome] += 1
        counts["zero_motion_pair"] += 1
        counts["ray_none_pair"] += 1
        k = root[0]
        stocks[f"{k}_source_{p.local_stock}"] += 1
        stocks[f"{k}_fresh_{f.local_stock}"] += 1
        if k == "F" and t == 1:
            assert p.local_stock == 4 and f.local_stock == 0
            stocks["F_first_4_to_0"] += 1
    emit("tick", **context, enum=enum, masks=[masks[i] for i in IDS], batch_mask=3,
         source_hashes=[digest(p) for p in sources], fresh_hashes=[digest(p) for p in fresh],
         source_stock=[p.local_stock for p in sources], fresh_stock=[f.local_stock for f in fresh],
         outcome=[(f.outcome, f.amount) for f in fresh], pose_unchanged=True, velocity_zero=True, ray_unknown=True)
    return actual, after_cut, after, (sources, proposals, fresh)


def run():
    original = rows()
    it = iter(original)
    schema_line, schema = next(it)
    assert schema_line == 2 and schema["kind"] == "schema" and schema["version"] == "W02-A"
    assert tuple(schema["ids"]) == IDS and tuple(schema["own_fields"]) == Own._fields == OWN_FIELDS
    assert tuple(schema["proposal_fields"]) == Proposal._fields == PROP_FIELDS
    assert tuple(schema["ledger_fields"]) == Ledger._fields == LEDGER_FIELDS
    assert schema["region_q64"] == [list(v) for v in REGION] and schema["dt"] == 1/32
    emit("schema", version="W02-B", input_bytes=SIZE, input_sha256=SHA, input_lines=340, input_json=338,
         own_fields=OWN_FIELDS, proposal_fields=PROP_FIELDS, actor_reason_bit_order=REASONS,
         batch_reason_bit_order=BATCH_REASONS,
         masks="A,B,C,D; each set bit certifies exact rejection reason, unchanged gate state, no fresh",
         rows_order=("source_init_or_prior_commit", "precommit", "solver_return", "commit"),
         actor_payload="one immutable Own only; row and pair context evaluator-only")
    counts = Counter()
    stocks = Counter()
    histories = {}
    for root in product(("S", "F", "D"), ("FIXED", "ROTATE"), ("ABCD", "DCBA"), (0, 1)):
        source_line, init = next(it)
        check_row(init, root, "init")
        enum = tuple(reversed(root[2])) if root[3] else tuple(root[2])
        assert type(init["enum"]) is list and tuple(init["enum"]) == enum
        current_cut = cuts(init["physical"], root)
        assert set(init["slots"]) == set(IDS)
        assert all(int_vector(init["slots"][i], 3) and tuple(init["slots"][i]) == current_cut[i].pose for i in IDS)
        current_ledger = ledger(init["ledger"])
        assert current_ledger == Ledger((5,)*4, (2,)*4, 4 if root[0] == "F" else 1,
                                        0 if root[0] == "F" else 3, 0)
        current = decode_packets(init["own"], enum)
        for i in IDS:
            assert current[i] == expected_own(i, 0, current_cut, current_ledger, "INIT", ("NONE", 0))
        counts["init"] += 4
        hist = []
        for t in range(1, 5):
            pre, ret, commit = next(it), next(it), next(it)
            current, current_cut, current_ledger, observed = run_tick(root, t, enum, current, current_cut,
                current_ledger, source_line, pre, ret, commit, counts, stocks)
            counts["actual_solver_in_original"] += 1
            hist.append(observed)
            source_line = commit[0]
        close_line, close = next(it)
        check_row(close, root, "close")
        assert ledger(close["ledger"]) == current_ledger
        counts["root"] += 1
        assert root not in histories
        histories[root] = tuple(hist)
        emit("root_close", root=root, row=close_line, terminal_source_row=source_line,
             terminal_next="UNKNOWN; no subsequent actual proposal observed", terminal_fresh=4)
    footer_line, footer = next(it)
    assert footer_line == 339 and footer["kind"] == "summary" and next(it, None) is None
    differs = 0
    same_t1 = same_t2_source = same_t2_outcome = 0
    for mapping, reverse in product(("ABCD", "DCBA"), (0, 1)):
        af, ar = histories[("S", "FIXED", mapping, reverse)], histories[("S", "ROTATE", mapping, reverse)]
        src1, pp1, fresh1 = af[0]
        alt1, pq1, other1 = ar[0]
        src2, pp2, fresh2 = af[1]
        alt2, pq2, other2 = ar[1]
        first_equal = src1 == alt1 and pp1 == pq1 and fresh1 == other1
        second_equal = src2 == alt2 and pp2 == pq2
        changed = tuple(f.id for f, g in zip(fresh2, other2, strict=True) if (f.outcome, f.amount) != (g.outcome, g.amount))
        expected_swap = ((fresh2[0].outcome, fresh2[0].amount) == ("COLLECT_GRANTED", 1) and
                         (other2[0].outcome, other2[0].amount) == ("NO_STOCK", 0) and
                         (fresh2[1].outcome, fresh2[1].amount) == ("NO_STOCK", 0) and
                         (other2[1].outcome, other2[1].amount) == ("COLLECT_GRANTED", 1))
        emit("paired_counterexample", mapping=mapping, reverse=reverse, t1_all_equal=first_equal,
             t2_source_and_proposal_equal=second_equal, t2_different_outcome_ids=changed,
             t2_fixed=[(f.outcome, f.amount) for f in fresh2], t2_rotate=[(f.outcome, f.amount) for f in other2],
             scope="identical own value does not reveal allocation or root provenance")
        assert first_equal and second_equal and changed == ("A", "B") and expected_swap
        same_t1 += len(src1)
        same_t2_source += len(src2)
        differs += len(changed)
        same_t2_outcome += len(IDS)-len(changed)
    expected = Counter(root=24, init=96, init_source=96, continuity=288, proposal=384,
                       actual_solver_in_original=96, settlement=96, fresh=384,
                       COLLECT_GRANTED=64, NO_STOCK=192, NOT_ELIGIBLE=128,
                       zero_motion_pair=384, ray_none_pair=384)
    expected.update({name: 384 for name in REASONS})
    expected.update({name: 96 for name in BATCH_REASONS})
    expected_stocks = Counter({"S_source_1":128, "S_fresh_1":96, "S_fresh_0":32,
                               "F_source_4":32, "F_source_0":96, "F_fresh_0":128, "F_first_4_to_0":32,
                               "D_source_None":128, "D_fresh_None":128})
    negatives = sum(counts[name] for name in REASONS+BATCH_REASONS)
    passed = (counts == expected and stocks == expected_stocks and negatives == 2496 and
              (same_t1, same_t2_source, differs, same_t2_outcome) == (16, 16, 8, 8))
    emit("summary", counts=counts, stocks=stocks, negative_cases=negatives,
         gate_cases=counts["proposal"]+negatives, new_solver=0,
         pair_t1_equal=same_t1, pair_t2_equal_source_proposal=same_t2_source,
         pair_t2_different_actual_outcome=differs, pair_t2_same_actual_outcome=same_t2_outcome,
         unknown_next_at_horizon=96, complete_gate=passed,
         evidence_scope="offline bounded typed receipt gate, no deployed authority; selected ray unobserved")
    assert passed, "predeclared denominator or evidence mismatch; no rerun"
