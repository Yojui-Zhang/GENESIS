"""M05 offline carriage apparatus, inverse-signature baseline and paired scoring.

Only .wire, never Root, cause, fault, labels, or source name, enters the native reader.
"""
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
import json
from math import sqrt
from pathlib import Path
from random import Random
from statistics import mean, stdev
import subprocess
import sys

from scripts.study_attribute_memory import world

ROOTS = range(71001, 71065)
KINDS = ('stable', 'rule', 'sensor')
MODES = ('ordinary', 'dropped', 'display', 'jig', *(f'mirror{j}' for j in range(8)))
PHASE = (1, 1, -1)
MISSING = bytes([255])*24
PRED = ('frozen', 'ordinary', 'certified_fallback')


@dataclass(frozen=True)
class Root:
    train: bytes
    held: bytes
    axis: int
    partner: int
    polarity: int
    site: int
    anchors: tuple
    noise: tuple
    fid: int


def make_root(seed):
    tr, held, ref = world(seed, 'pair')
    r = Random(seed)
    r.sample(range(128), 128); r.sample(range(256), 128)
    a, b = r.sample(range(7), 7)[:2]
    polarity = r.randrange(2)
    other = Random(20305000+seed)
    site = other.randrange(4)
    anchors = tuple(other.sample([x for _, x, _ in tr], 4))
    root = Root(bytes(t for _, x, y in tr for t in (x,y)), bytes(x for _,x in held),
                a, b, polarity, site, anchors, tuple(other.random()<.2 for _ in range(12)),
                2 if seed % 2 else 6)
    if [2*(positions(root, 'stable', i%4, x)[7] == 9)-1 for i,x in enumerate(root.held)] != ref:
        raise ValueError('gate changed baseline')
    return root


def positions(r, kind, scene, word):
    """Place the pin bank so the primary observation is word. Route an item to a bin."""
    physical = word ^ ((1 << r.axis) if kind == 'sensor' and scene == r.site else 0)
    pins = tuple(9 if physical >> j & 1 else 3 for j in range(7))
    right = r.polarity
    for diverter in (r.axis, r.partner):
        if pins[diverter] > 6:
            right = 1 - right
    if kind == 'rule' and scene == r.site:
        right = 1 - right
    return (*pins, 9 if right else 3)


def rail(position, display, fid, excitation, reversed_guide=False, copied=False):
    """Round trips from a head in local guide coordinates; the fiducial is world-fixed."""
    def local(mm):
        return 12-mm if reversed_guide else mm
    if copied:
        # A projector driven by the primary electronics: subthreshold motion is invisible.
        return (2*display, 2*display, 2*local(fid))
    displacement = (-1 if reversed_guide else 1)*excitation
    return (2*local(position), 2*local(position+displacement), 2*local(fid))


def observations(r, kind, mode):
    if kind not in KINDS or mode not in MODES:
        raise ValueError('stimulus')
    parts = []
    for step in range(12):
        phase, s = divmod(step, 4)
        w = r.anchors[s]
        pos = positions(r, kind if phase else 'stable', s, w)
        y = int(pos[7] == 9) ^ r.noise[step]
        if mode in ('ordinary','dropped'):
            sample = MISSING
        else:
            shown = w | y << 7
            sample = bytes(v for j in range(8) for v in rail(
                pos[j], 9 if shown >> j & 1 else 3, r.fid, PHASE[phase],
                bool(phase and s == r.site and mode == f'mirror{j}'), mode == 'display'))
        parts.append(bytes((w,y)) + sample)
    return r.train + b''.join(parts) + r.held


def labels(r, kind):
    return tuple(2*(positions(r,kind,i%4,x)[7] == 9)-1 for i,x in enumerate(r.held))


def inverse(wire, use_old_parity=False):
    """Independent algebra: undo each orientation assignment, then decode world signatures.

    This is exact for the declared difference-signature model, not an optimized statistical
    classifier for the noisy training record or a full physical-world posterior.
    """
    frames = [wire[i:i+26] for i in range(192, 504, 26)]
    states, fids, anchors = [], [], []
    for t, frame in enumerate(frames):
        rest, excite, marks = frame[2::3], frame[3::3], frame[4::3]
        if (not all(p in (6,18) and e-p == 2*PHASE[t//4] for p,e in zip(rest,excite,strict=True))
            or not all(v in (4,12,20) for v in marks) or (12 in marks and any(v!=12 for v in marks))):
            return 511
        bits = sum((p==18)<<j for j,p in enumerate(rest))
        orientation = -1 if marks[0]==12 else sum((v==20)<<j for j,v in enumerate(marks))
        if t < 4 and (orientation > 0 or (bits & 127) != frame[0]):
            return 511
        anchors.append(frame[0]); states.append(bits); fids.append(orientation)
    if (anchors[:4] != anchors[4:8] or anchors[4:8]!=anchors[8:] or
        states[4:8]!=states[8:] or fids[4:8]!=fids[8:] or
        any((a<0)!=(b<0) for a,b in zip(fids[:4],fids[4:8],strict=True))):
        return 511
    axes = 127
    if use_old_parity:
        axes = 0
        for i in range(7):
            for j in range(i+1,7):
                for polarity in (0,1):
                    if all((v>>7)==(polarity ^ (v>>i & 1) ^ (v>>j & 1)) for v in states[:4]):
                        axes |= (1<<i) | (1<<j)
        if not axes:
            return 0
    observed = [a^b for a,b in zip(states[:4],states[4:8],strict=True)]
    mask=0
    for index in range(-1,32):
        s,j = divmod(index,8)
        flips = [1<<j if k==s else 0 for k in range(4)]
        if any(f>=0 and f!=m for f,m in zip(fids[4:8],flips,strict=True)):
            continue
        corrected = [a^b for a,b in zip(observed,flips,strict=True)]
        active = [k for k,x in enumerate(corrected) if x]
        if not active:
            mask |= 1
        elif len(active)==1:
            k=active[0]; x=corrected[k]
            if x==128:
                mask |= 2<<k
            elif x & 128 and (x&127).bit_count()==1 and (x&axes):
                mask |= 32<<k
    return mask


@contextmanager
def reader(binary):
    with subprocess.Popen([str(binary)], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            yield proc
        finally:
            proc.stdin.close()
            if proc.wait(timeout=3):
                raise RuntimeError('native reader failed')


def run(p, wire):
    if len(wire) != 536:
        raise ValueError('episode length')
    # Custody is enforced by the scorer, not only by C++ ordering. The first
    # prediction must arrive before even the current receipt enters the pipe.
    p.stdin.write(wire[:192]); history=bytearray()
    for i in range(192,504,26):
        p.stdin.write(wire[i:i+1]); p.stdin.flush()
        pre=p.stdout.read(1)
        if not pre:
            raise RuntimeError('missing pre-receipt decision')
        history.extend(pre)
        p.stdin.write(wire[i+1:i+26])
    p.stdin.flush()
    history.extend(p.stdout.read(3))  # verdict sealed before any held-word read
    p.stdin.write(wire[504:]); p.stdin.flush()
    reply=bytes(history)+p.stdout.read(96)
    if len(reply)!=111:
        raise ValueError('short reply')
    mask=int.from_bytes(reply[12:14], 'little')
    verdict=reply[14]
    if (mask>511 or verdict!=(mask.bit_length() if mask.bit_count()==1 else 0)
            or any(n>2 for n in reply[:12]+reply[15:])):
        raise ValueError('native reply')
    return reply


def stats(xs):
    return {'mean':mean(xs),'SE_root':stdev(xs)/sqrt(len(xs))}


def study(binary):
    sizes=tuple(map(int,subprocess.check_output([str(binary),'--sizes']).split()))
    if not (sizes[:2]==(29,32) and 0<=sizes[2]-32<=48):
        raise ValueError('memory budget')
    attr=Counter(); pred=Counter(); rule_gain=defaultdict(list); masks=Counter()
    eq=Counter(); wrong=disagree=0; per_root=[]
    parity_attr=Counter(); parity_delta=defaultdict(list); parity_diff=Counter()
    with reader(binary) as p:
        for seed in ROOTS:
            r=make_root(seed); arm_util={}; traces={}
            geo='offset' if r.fid==2 else 'central'
            truth={kind:labels(r,kind) for kind in KINDS}
            if truth['sensor']!=truth['rule']:
                raise ValueError('held world pair')
            for mode in MODES:
                vals=[]; parity_vals=[]
                for kind in KINDS:
                    wire=observations(r,kind,mode)
                    out=run(p,wire)
                    traces[mode,kind]=(wire,out)
                    m=int.from_bytes(out[12:14],'little'); ref=inverse(wire)
                    disagree += m != ref
                    exact=1 if kind=='stable' else (2 if kind=='rule' else 6)+r.site
                    if not m & (1 << (exact-1)):
                        raise ValueError('excluded true signature')
                    v=out[14]
                    bucket='abstain' if not v else ('correct' if v==exact else 'wrong')
                    wrong += bucket=='wrong'
                    pm=inverse(wire, use_old_parity=True)
                    if pm & ~m or not pm & (1 << (exact-1)):
                        raise ValueError('old-anchor feasibility')
                    pv=pm.bit_length() if pm.bit_count()==1 else 0
                    pb='abstain' if not pv else ('correct' if pv==exact else 'wrong')
                    parity_attr[mode,geo,kind,pb] += 1
                    parity_vals.append({'correct':1,'abstain':0,'wrong':-4}[pb])
                    parity_diff[mode,geo] += pm != m
                    u={'correct':1,'abstain':0,'wrong':-4}[bucket]; vals.append(u)
                    attr[mode,geo,kind,bucket]+=1
                    masks[mode,geo,m.bit_count()]+=1
                    for i,y in enumerate(truth[kind]):
                        g='stable' if kind=='stable' else ('affected' if i%4==r.site else 'other')
                        for arm,value in zip(PRED,out[15+3*i:18+3*i],strict=True):
                            pred[mode,arm,g,(value-1)*y] += 1
                arm_util[mode]=sum(vals)/3
                parity_delta[mode].append(arm_util[mode]-sum(parity_vals)/3)
                rule_gain[mode].append(arm_util[mode])  # UNKNOWN utility identically zero
            def same(tag,a,b):
                if traces[a]!=traces[b]:
                    raise ValueError('full private wire/action/output mismatch: '+tag)
                eq[tag]+=1
            for mode in ('ordinary','dropped','display'):
                same(mode+'_rule_sensor',(mode,'rule'),(mode,'sensor'))
                if traces[mode,'rule'][1][14]:
                    raise ValueError('unsupported unique verdict')
            for k in KINDS:
                same('ordinary_paid_missing',('ordinary',k),('dropped',k))
            if r.fid==6:
                for a,b in (('rule','sensor'),('sensor','rule')):
                    same('healthy_mirror_alias',('jig',a),(f'mirror{r.axis}',b))
                    if traces['jig',a][1][14]:
                        raise ValueError('central alias named uniquely')
            per_root.append([seed,*(round(arm_util[m],6) for m in MODES)])
    def arow(m,g,k):
        return [attr[m,g,k,b] for b in ('correct','wrong','abstain')]
    conditions={}
    for mode in MODES:
        conditions[mode]={
            'cause_correct_wrong_abstain':{g:{k:arow(mode,g,k) for k in KINDS}
                                            for g in ('offset','central')},
            'utility_minus_unknown':stats(rule_gain[mode]),
            'native_utility_minus_old_anchor_parity':stats(parity_delta[mode]),
            'old_anchor_signature_narrowed':{g:parity_diff[mode,g] for g in ('offset','central')},
            'old_anchor_parity_correct_wrong_abstain':{g:{k:[parity_attr[mode,g,k,b]
                    for b in ('correct','wrong','abstain')] for k in KINDS} for g in ('offset','central')},
            'utility_minus_inverse':{'mean':0.0,'SE_root':0.0} if not disagree else None,
            'signature_count_histogram':{g:{n:masks[mode,g,n] for n in range(10) if masks[mode,g,n]}
                                          for g in ('offset','central')},
            'prediction_correct_wrong_unknown':{a:{g:[pred[mode,a,g,v] for v in (1,-1,0)]
                        for g in ('stable','affected','other')} for a in PRED},
        }
    cov={k:sum(arow('jig',g,k)[0]+arow('jig',g,k)[1] for g in ('offset','central'))/len(ROOTS)
         for k in KINDS}
    delta=conditions['jig']['utility_minus_unknown']
    pass_gate=(min(cov.values())>=.45 and wrong==disagree==0 and delta['mean']>=.40
               and delta['mean']-2*delta['SE_root']>.20)
    return {'root_count':len(ROOTS),'root_range':[ROOTS.start,ROOTS.stop-1],
            'wire_and_response_bytes':[536,111], 'persistent_bytes_fit_ordinary_full':sizes,
            'per_episode_scans':12,'secondary_attempted_slots_except_ordinary':288,
            'complete_equivalences':dict(eq),'unsupported_or_wrong_unique':wrong,
            'inverse_support_mismatches':disagree,'nominal_coverage_by_cause':cov,
            'nominal_engineering_gate':pass_gate,'conditions':conditions,
            'per_root_utility_columns':['root',*MODES],'per_root_utility':per_root}


if __name__=='__main__':
    print(json.dumps(study(Path(sys.argv[1]).resolve(strict=True)),
                     sort_keys=True,separators=(',',':'),allow_nan=False))
