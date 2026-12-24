"""Public offline H01. Not a world, wire implementation, or physical action."""
from collections import Counter
import json
import random
from struct import Struct

WIRE = Struct(">cBhHHH")  # D, own sensor channel, signed mm, capture/ready/dispatch
OLD = Struct(">h")
EMPTY = -32768  # outside +/- 2000 mm
ROOTS = ((101, 8), (113, 4), (121, 4), (129, 4))
SEEDS = (13, 29, 47)


def frame(x, t):
    assert abs(x) <= 2000
    return WIRE.pack(b"D", 1, x, t, t+1, t+1)


def measured(f):
    tag, ch, x, t, ready, delivered = WIRE.unpack(f)
    assert (tag, ch, ready, delivered) == (b"D", 1, t+1, t+1)
    return x


def predict(tape):
    """Takes successful own frames only. No condition, root, outcome, or audit ID."""
    x = measured(tape[-1])
    parser = int(len(tape) > 1 and x > measured(tape[0]))
    def bounded(prefix):
        state = OLD.pack(EMPTY)
        for sample in prefix:
            state = OLD.pack(measured(sample))
        last, = OLD.unpack(state)
        # Predict before any put of the decision-time observation into state.
        return int(last != EMPTY and x > last)
    action = bounded(tape[:-1])
    robust = None
    if len(tape) == 2:
        prev = measured(tape[0])
        # Both a continuation and an unobserved reversal are expressly in scope.
        possible = {int(future > x) for future in (2*x-prev, prev)}
        robust = next(iter(possible)) if len(possible) == 1 else None
    return dict(fixed0=0, fixed1=1, cleared=bounded(()), single_frame=bounded(()),
                parser=parser, memory2=action, sound_set=robust,
                **{f"coin{s}":random.Random(s).randrange(2) for s in SEEDS})


def one_root(m, delta):
    # Producer supplies only the one current frame and its hypothetical predecessor.
    tapes = {v:(frame(m-v*delta, 7), frame(m, 11)) for v in (-1, 1)}
    def issue(order, shift=0):
        return {v:predict(tuple(frame(x, t+shift) for x,t in
                                ((m-v*delta,7), (m,11)))) for v in order}
    actions = issue((-1, 1))
    assert actions == issue((1,-1)) == issue((-1,1), 20)
    for v,t in tapes.items():
        assert len(t[0]) == len(t[1]) == 10 and actions[v] == predict(t)
        projected = predict((t[-1],))
        assert projected['memory2'] == actions[v]['single_frame']
    assert tapes[-1][-1] == tapes[1][-1] and tapes[-1][0] != tapes[1][0]
    # Outcomes are produced only after decisions. Variants never enter the policy.
    rows = []
    for v in (-1,1):
        old = m-v*delta
        for stratum,flip in [('persistent',False), ('alias',False), ('alias',True)]:
            terminal = old if flip else 2*m-old
            label = int(terminal > m)
            rows.append((stratum, label, actions[v], v))
    for v in (-1,1):
        a,b = [r for r in rows if r[0]=='alias' and r[3]==v]
        assert a[1] != b[1] and a[2] == b[2]
        assert all(x is None or (int(x==a[1])+int(x==b[1])==1)
                   for x in a[2].values())
    return rows


def report(rows):
    out = {}
    for method in rows[0][2]:
        picks = [r[2][method] for r in rows]
        gold = [r[1] for r in rows]
        # UNKNOWN gets no credit or reservation, still pays for its scheduled frames.
        covered = sum(p is not None for p in picks)
        hits = sum(p is not None and p==y for p,y in zip(picks,gold))
        gross = sum(p*(2*y-1) if p is not None else 0 for p,y in zip(picks,gold))
        fee8 = (0 if method=='single_frame' else len(rows))
        out[method] = [len(rows), covered, hits, gross, 8*gross-fee8]
    return out


def run():
    blocks = [one_root(*params) for params in ROOTS]  # separate roots; no fit, labels never fed back
    for i,rows in enumerate(blocks):
        for stratum in ('persistent','alias'):
            seg = [row for row in rows if row[0]==stratum]
            res = report(seg)
            for c in ('fixed0','fixed1','cleared','single_frame', *(f'coin{s}' for s in SEEDS)):
                assert res[c][2] == len(seg)//2
            if stratum == 'persistent':
                assert res['memory2'] == res['parser'] == [2,2,2,1,6]
                assert res['memory2'][2]-res['cleared'][2] == 1
                assert (res['memory2'][4]-res['single_frame'][4]) >= 2*8/4
            else:
                assert res['memory2'] == res['parser'] == [4,4,2,0,-4]
            assert res['sound_set'][1:3] == [0,0]
    # Two old absolute readings each require opposite answers depending on current position.
    old_only = {}
    for m,d in ROOTS[1:]:
        for v in (-1,1):
            old_only.setdefault(m-v*d,set()).add(int(v>0))
    aliases = sorted(k for k,values in old_only.items() if len(values)>1)
    assert aliases == [117,125]
    scores = {}
    regress = {}
    pooled = sum(blocks[1:], [])
    for name,predicate in [('persistent',lambda r:r[0]=='persistent'),('alias',lambda r:r[0]=='alias'),('all',lambda r:True)]:
        part = [r for r in pooled if predicate(r)]
        scores[name]=report(part)
        delta = Counter(('improved' if (r[2]['memory2']==r[1]) else 'regressed')
                        for r in part if r[2]['memory2']!=r[2]['cleared'])
        regress[name] = dict(delta)
    return {'columns':['N','covered','correct','gross_units','net_eighth_units'],
            'dev_not_pooled':list(ROOTS[0]), 'score_roots':ROOTS[1:],
            'per_score_root':{str(m):{
                'persistent':report([r for r in rows if r[0]=='persistent']),
                'alias':report([r for r in rows if r[0]=='alias'])}
                for (m,_),rows in zip(ROOTS[1:],blocks[1:])},
            'pooled_by_stratum':scores,'matched_memory_vs_clear':regress,
            'old_only_collision_mm':aliases, 'persisted_payload_bytes':OLD.size}

if __name__ == '__main__':
    print(json.dumps(run(),sort_keys=True,indent=2))
