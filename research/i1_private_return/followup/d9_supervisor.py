"""D9: one exact-source fixture, never run the old actor, series or stream generator."""
from hashlib import sha256
from types import ModuleType
from pathlib import Path
import subprocess
import sys
PIN = "a765d8d06f7d935d3e7c1b63215bcd2aa4618f706e535381913baffda30b065b"
assert len(sys.argv) == 3 and not sys.flags.optimize
binary, module = map(lambda p: Path(p).resolve(), sys.argv[1:])
pinned = module.read_bytes()
assert sha256(pinned).hexdigest() == PIN
sys.dont_write_bytecode = True
source = ModuleType("d9_pinned_d2")
sys.modules[source.__name__] = source
exec(compile(pinned, str(module), "exec"), source.__dict__)
O = source.Opportunity
rows = (O(True, 0, 1, 2, 0, 0, (0, 0), 1, 1, "value", False),
        O(False, 5, 6, 8, 0, 1, (1, 1), 0, 0, "value", False),
        O(False, 10, 12, 15, 0, 0, (1, 0), 1, 1, "value", False))
print("SOURCE", PIN, "j0 warm 0/1/2 slot0/gen0; j1 skipped 5/6/8 slot0/gen1; j2 current 10/12/15 slot0/gen0", flush=True)
seen, paid, pending, closed = set(), set(), {}, {}
calls = {"opening": 0, "paid": 0, "receipt": 0}
fee = 0
actor = subprocess.Popen([str(binary), "short"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, encoding="ascii")
def send(line):
    actor.stdin.write(line + "\n")
    actor.stdin.flush()
    reply = actor.stdout.readline().strip()
    print("ACTOR", line, "=>", reply, flush=True)
    assert reply
    return reply
def snap():
    tag, state, size = send("S").split()
    assert tag == "S" and size == "39" and len(state) == 78
    return bytes.fromhex(state)
def expected(issued, slot=(0, 0, 2, 2, 2), waiting=255, last=2, recent=(0,)*6):
    return bytes((0, waiting, last, 0, issued, *slot, *((0, 0, 2, 2, 2)*3), *((0,)*8), *recent))
def opening(j, x, cut):
    if rows[j] is not x or j in seen or not (x.opened <= cut < x.deadline and cut < x.due):
        print("SOURCE_REFUSE opening", j, cut, flush=True)
        return None
    seen.add(j)
    calls["opening"] += 1
    view = x.opening("active")
    print("SOURCE opening", j, cut, view, flush=True)
    kind, slot, gen, a, b, lease = view
    assert (slot, gen, lease) == (x.slot, x.generation, x.deadline-cut)
    if x.warm:
        tag, update, h = send(f"W {slot} {a} {b} {lease}").split()
        assert (kind, tag, update) == ("observe", "OK", "0")
        q = None
    else:
        assert (kind, a, b) == ("offer", 0, 1)
        tag, q, h = send(f"Q {slot} {lease} 1").split()
        assert tag == "Q" and q in ("0", "1")
        q = int(q)
    h = int(h)
    assert h == len(seen) and 1 <= h <= 18
    pending[j] = (x, h, q)
    return h, q
def claim(j, x):
    global fee
    if j not in pending or pending[j][0] is not x or j in paid or x.warm:
        print("SOURCE_REFUSE paid", j, flush=True)
        return None
    _, h, q = pending[j]
    assert q in (0, 1)
    paid.add(j)
    fee += 1
    print("CHARGE", j, h, q, fee, flush=True)
    calls["paid"] += 1
    reply = x.paid(q)
    print("SOURCE paid", j, reply, flush=True)
    status, slot, gen, selected, bit = reply
    assert (status, slot, gen, selected, bit) == ("value", x.slot, x.generation, q, 1-q)
    tag, hard, probability = send(f"C {slot} {h} {q} V {bit}").split()
    assert tag == "P" and hard == str(bit) and float(probability) == (.5625 if bit else .4375)
    return bit
def receive(j, x, cut):
    if j not in pending or pending[j][0] is not x or cut != x.due or (not x.warm and j not in paid):
        print("SOURCE_REFUSE receipt", j, cut, flush=True)
        return None
    _, h, _ = pending.pop(j)
    calls["receipt"] += 1
    reply = x.receipt("active")
    print("SOURCE receipt", j, cut, reply, flush=True)
    tag, slot, gen, val = reply
    assert (tag, slot, gen, val) == ("receipt", x.slot, x.generation, 1)
    command = f"R {slot} {h} {val}"
    assert send(command) == "OK 1"
    closed[j] = reply
    return command
try:
    warm, skipped, current = rows
    assert snap() == expected(0)
    h1, _ = opening(0, warm, 0)
    assert snap() == expected(1, (h1, 0, 2, 0, 0))
    stale = receive(0, warm, 2)
    history = (0, 1, 1, 0, 0, 0)
    assert snap() == expected(1, recent=history)
    h2, q = opening(2, current, 10)
    assert h2 != h1 and snap() == expected(2, (h2, 1, q, 2, 2), waiting=0, recent=history)
    assert opening(2, current, 10) is None
    bit = claim(2, current)
    live = expected(2, (h2, 1, q, bit if q == 0 else 2, bit if q == 1 else 2), last=q, recent=history)
    assert snap() == live and claim(2, current) is None
    assert receive(0, warm, 15) is None and receive(2, warm, 15) is None
    assert snap() == live and send(stale) == "X" and snap() == live
    assert receive(2, current, 15) and closed[0] == closed[2]
    assert receive(2, current, 15) is None and not pending
    assert snap() == expected(2, last=q, recent=(1, 2 if q == 0 else 0, 1 if q == 1 else 0, 0, 1, 1))
    assert seen == {0, 2} and paid == {2} and fee == 1 and calls == {"opening": 2, "paid": 1, "receipt": 2}
finally:
    try: actor.stdin.close(); status = actor.wait(timeout=5)
    except BaseException:
        if actor.poll() is None: actor.kill()
        actor.wait(); raise
    assert status == 0 and actor.stdout.read() == ""
print("PASS", calls, "fee", fee, "handles", h1, h2, "choice", q, flush=True)
