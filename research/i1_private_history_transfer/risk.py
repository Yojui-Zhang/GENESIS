"""T02: secondary exact expectations on the four public CE/5 costs, no simulation."""
import hashlib
import json
import struct
from fractions import Fraction as F
from pathlib import Path

raw = Path(__file__).with_name('T01.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '7c0da024b4c4582183d5c1d8d17f232973f4197b655b85dfb0fe7ab59dbe0318'
g = json.loads(raw)[0]
assert (g['catalog'], g['older_tick'], g['cases']) == ('CE', 5, 4)
by_mm = {}
for r in g['cases_by_mirror_mechanism']:
    tape = tuple(bytes.fromhex(f) for f in r['D_hex'])
    old = struct.unpack('>BBhHHH', tape[0])[2]
    by_mm.setdefault(old, {})[r['mech']] = (tape, r['loss_0_1'])
assert set(by_mm) == {-6, 6}
for rows in by_mm.values():
    tc, c = rows['C']; te, e = rows['E']
    assert tc == te and (c[0] < c[1]) != (e[0] < e[1])
    dc, de = c[1] - c[0], e[1] - e[0]
    print('older_mm, uniform-conditional-p indifference:', struct.unpack('>BBhHHH', tc[0])[2], F(dc, dc-de))


def endpoints(qneg, qpos, regret=True):
    # Propose probabilities conditional ONLY on old mm (-6,+6). Shared coin
    # for both members of an equal-tape pair. No sampling or case-label input.
    def avg(mech):
        total = 0
        for mm, q in [(-6, F(qneg)), (6, F(qpos))]:
            a, b = by_mm[mm][mech][1]
            total += a + (b - a) * q - (min(a, b) if regret else 0)
        return total / 2
    return avg('C'), avg('E')


def mix(ends, p):
    c, e = ends
    return (1-p)*c + p*e


pure = [(0, 0), (1, 1), (0, 1), (1, 0)]
for q in [*pure, (F(1, 2), 0)]:
    r, absolute = endpoints(*q), endpoints(*q, regret=False)
    print('q(-6,+6)=', *(str(x) for x in q), '| regret C/E', *(str(x) for x in r),
          '| absolute C/E', *(str(x) for x in absolute))
pstar = F(13, 32)
lower = min(mix(endpoints(*q), pstar) for q in pure)
assert lower == max(endpoints(F(1, 2), 0)) == F(19, 4)
assert min(max(endpoints(*q)) for q in pure) == 8
assert min(max(endpoints(*q, regret=False)) for q in pure) == F(53, 2)
print('mixed minimax regret lower=achieved', lower, '| deterministic', 8)
