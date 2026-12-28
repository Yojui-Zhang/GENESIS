"""D4 offline supervisor; all target labels/counterfactuals stay outside native participants."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import statistics
import tempfile

import d2_data as d2
from d3_eval import Actor, streams, sample

MODES = ("short", "full", "full_analytic", "last_source", "clear", "fixed_a", "fixed_b",
         "uniform", "retry", "none")
FIELDS = "seed root case mirror policy chosen replies received hard probability fee valid_updates warm_updates final_sha".split()
STATUS = {"value": "V", "refused": "R", "timeout": "T"}


def private_state(a):
    tag, s, n = a.request("S").split()
    assert tag == "S" and len(bytes.fromhex(s)) == int(n) == 38
    return s


def reject(a, op):
    before = private_state(a)
    assert a.request(op) == "X", ("accepted illicit event", op)
    assert private_state(a) == before


def contract(binary, cwd):
    a = Actor(binary, "short", cwd)
    b = None
    count = 0
    try:
        for cmd in ("C 0 0 0 V 1", "R 0 0 0", "Q 0 0 1 -1", "W 0 0 0 -1 1"):
            reject(a, cmd); count += 1
        assert a.request("W 0 0 0 0 1") == "OK 0"
        assert a.request("R 0 0 0") == "OK 1"
        assert a.request("Q 0 1 2 1") == "Q 1"  # tied warm evidence
        for cmd in ("R 0 1 1", "E 0 1", "Q 1 0 1 0", "N", "C 0 1 0 V 1",
                    "C 0 0 1 V 1", "C 1 1 1 V 1", "C 0 1 1 R 0", "C 0 1 1 V -1"):
            reject(a, cmd); count += 1
        assert a.request("C 0 1 1 V 1") == "P 1 0.5625"
        reject(a, "C 0 1 1 V 0"); count += 1
        assert a.request("R 0 1 1") == "OK 1"  # own Y only
        reject(a, "R 0 1 1"); count += 1
        reject(a, "Q 0 1 1 0"); count += 1
        assert a.request("Q 1 0 1 0") == "Q 1"  # B now slightly more probable
        assert a.request("C 1 0 1 T -1") == "P -1 0.5"
        assert a.request("R 1 0 0") == "OK 0"
        reject(a, "C 1 0 1 V 0"); count += 1
        b = Actor(binary, "none", cwd)
        assert b.request("Q 0 1 1 0") == "Q -1 -1 0.5"
        reject(b, "C 0 1 0 V 0"); count += 1
        assert b.request("R 0 1 1") == "OK 0"
        a.close(); b.close()
    except BaseException:
        a.abort()
        if b is not None: b.abort()
        raise
    return count


def coin(k, i):
    seed, root, _, mirror = k
    # Isolated randomness, never send the root or case to the actor. Paired
    # variants share it, a mirrored source label flips the tie decision.
    key = f"i1-d4-coin-20261229-v1/{seed}/{root}/{i}".encode("ascii")
    return (sha256(key).digest()[0] & 1) ^ mirror


def timeline(s):
    events = []
    for i, x in enumerate(s.opportunities):
        events.extend(((x.opened, 2, i, x), (x.due, 0, i, x)))
    events.extend((t, 1, -1, None) for t in s.neutral_ticks)
    return sorted(events, key=lambda e:e[:3])


def run_one(binary, cwd, k, stream, policy):
    a = Actor(binary, policy, cwd)
    chosen, replies, received, hard, probability = [], [], [], [], []
    observed = {}
    fee = valid = warm = 0
    try:
        for _, kind, i, x in timeline(stream):
            if kind == 1:
                assert a.request("N") == "OK 0"
                continue
            if kind == 0:
                tag, slot, gen, y = x.receipt("active")
                line = f"E {slot} {gen}" if tag == "expire" else f"R {slot} {gen} {y}"
                # Each line originates exclusively in the authorised event projection.
                had_observation = observed.pop(i)  # even expiry closes the supervisor slot
                expected = int(y is not None and had_observation)
                assert a.request(line) == f"OK {expected}"
                valid += expected
                warm += expected*int(x.warm)
                continue
            tag, slot, gen, u, v, lease = x.opening("active")
            if tag == "observe":
                assert x.warm and a.request(f"W {slot} {gen} {u} {v} {lease}") == "OK 0"
                observed[i] = True
                continue
            assert tag == "offer" and not x.warm and (u, v) == (0, 1)
            answer = a.request(f"Q {slot} {gen} {lease} {coin(k, i-2)}").split()
            assert answer[0] == "Q" and answer[1] in ("-1", "0", "1")
            q = int(answer[1])
            if q < 0:
                assert policy == "none" and answer == ["Q", "-1", "-1", "0.5"]
                status, bit, pred, p = "N", None, -1, .5
            else:
                assert len(answer) == 2 and policy != "none"
                fee += 1       # irreversible before issuing the single authorised query
                taken, s2, g2, q2, bit = x.paid(q)
                assert (s2, g2, q2) == (slot, gen, q)
                status = STATUS[taken]
                resp = a.request(f"C {slot} {gen} {q} {status} {-1 if bit is None else bit}").split()
                assert len(resp) == 3 and resp[0] == "P"
                pred, p = int(resp[1]), float(resp[2])
            assert (pred == -1 and p == .5) if bit is None else (pred == bit and (p>.5)==bool(bit) and abs(p-.5)<=.125)
            assert math.isfinite(p)
            observed[i] = bit is not None
            chosen.append("-" if q < 0 else str(q))
            replies.append(status)
            received.append("-" if bit is None else str(bit))
            hard.append("?" if pred < 0 else str(pred))
            probability.append(p)
        assert not observed and warm == 2 and len(chosen) == 16
        assert fee == (0 if policy == "none" else 16)
        final = sha256(bytes.fromhex(private_state(a))).hexdigest()
        a.close()
    except BaseException:
        a.abort()
        raise
    return [*map(str, k), policy, "".join(chosen), "".join(replies), "".join(received),
            "".join(hard), ",".join(float.hex(v) for v in probability), str(fee), str(valid), str(warm), final]


def evaluator_stronger(k, i):
    seed, root, case, mirror = k
    rng = random.Random(256*seed+root)
    h, reversal = rng.randrange(2)^mirror, 5+rng.randrange(4)
    if i < reversal or case in ("stable", "no_reply"):
        return h
    if case == "reverse":
        return 1-h
    n = min(4, i-reversal+1)
    return h if n < 2 else None if n == 2 else 1-h


def collect(binary, output):
    assert not output.exists(), "do not overwrite original receipts"
    with tempfile.TemporaryDirectory(prefix="d4_actor_", dir=output.parent) as cwd:
        n = contract(binary, cwd)
        rows = []
        for key, stream in streams():  # verify D2 source/manifest hash before each frozen stream
            rows.extend(run_one(binary, cwd, key, stream, m) for m in MODES)
        report = summarize([dict(zip(FIELDS, r, strict=True)) for r in rows])
        with output.open("x", encoding="ascii", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(FIELDS); w.writerows(rows)
    print("atomic rejected protocol cases", n)
    print("actor state 38 B; atomic copy 76 B; fresh-process load not part of D4")
    print("result bytes", output.stat().st_size, "sha256", sha256(output.read_bytes()).hexdigest())
    return report


def summarize(rows):
    all_streams = dict(streams())
    by, expected_uniform = {}, {}
    totals = defaultdict(Counter)
    for row in rows:
        k = (int(row["seed"]), int(row["root"]), row["case"], int(row["mirror"]))
        m = row["policy"]
        assert m in MODES and (k,m) not in by
        ts = all_streams[k].opportunities[2:]
        q, status, received, hard = (row[n] for n in ("chosen", "replies", "received", "hard"))
        prob = [float.fromhex(x) for x in row["probability"].split(",")]
        assert len(q)==len(status)==len(received)==len(hard)==len(prob)==len(ts)==16
        count = Counter()
        losses, brier, u_losses = [], [], []
        updates = 2
        for i,(source, mask, bit, pred, p, target) in enumerate(zip(q,status,received,hard,prob,ts,strict=True)):
            # This is an offline score check after the native run, not a second query.
            if source == "-":
                assert m == "none" and mask == "N" and bit == "-"
                n = None
            else:
                n = int(source)
                assert n in (0,1) and m != "none"
                kind, _, _, asked, val = target.paid(n)
                assert asked == n and mask == STATUS[kind] and bit == ("-" if val is None else str(val))
                count["fee"] += 1
                count["paid_"+mask] += 1
                stronger = evaluator_stronger(k,i)
                if stronger is None:
                    count["equal_source_strength"] += 1
                else:
                    count["stronger_source_n"] += 1
                    count["selected_stronger_source"] += int(n==stronger)
                if bit != "-" and not target.missing_receipt:
                    updates += 1
            assert pred == ("?" if bit=="-" else bit) and math.isfinite(p)
            assert p == .5 if pred=="?" else (.5 < p <= .625 if pred=="1" else .375<=p<.5)
            if n is not None and bit != "-":
                count["received_valid"] += 1
                count["used_valid_bit"] += int(pred==bit)
            truth = target.local_y    # evaluator-only (never hidden local_z for active analysis)
            outcome = "unknown" if pred=="?" else "correct" if int(pred)==truth else "wrong"
            count[outcome] += 1
            losses.append(.5 if outcome=="unknown" else float(outcome=="wrong"))
            brier.append((p-truth)**2)
            # One predeclared attribution, conditional on exactly this frozen stream:
            # chosen and not-chosen potential replies are seen by scoring only.
            if target.disposition != "value":
                count["attribution_no_reply"] += 1
                u_losses.append(.5)
            elif target.claims[0] == target.claims[1]:
                count["attribution_no_choice_difference"] += 1
                u_losses.append(float(target.claims[0]!=truth))
            else:
                count["attribution_choice_difference"] += 1
                u_losses.append(.5)
                if n is not None:
                    count["attribution_selected_correct"] += int(target.claims[n] == truth)
                    count["attribution_missed_correct"] += int(target.claims[n] != truth)
        assert m!="none" or count["unknown"]==16
        assert k[2]!="no_reply" or count["unknown"]==16
        assert count["fee"]==int(row["fee"])==(0 if m=="none" else 16)
        assert int(row["warm_updates"])==2 and int(row["valid_updates"])==updates
        assert len(row["final_sha"])==64
        assert sum(count[x] for x in ("unknown","correct","wrong"))==16
        assert count["received_valid"]==count["used_valid_bit"]
        if m=="fixed_a": assert q=="0"*16
        if m=="fixed_b": assert q=="1"*16
        if m in ("uniform","clear"):
            assert q=="".join(str(coin(k,i)) for i in range(16))
        if m=="retry":
            assert int(q[0])==coin(k,0)
            for prev,new,kind in zip(q,q[1:],status):
                assert int(new)==(1-int(prev) if kind=="V" else int(prev))
        by[k,m]= (statistics.mean(losses),statistics.mean(brier),q,status,received,hard,prob)
        count["brier_sum"] += sum(brier)
        totals[m,k[2]].update(count)
        u=statistics.mean(u_losses)
        assert k not in expected_uniform or expected_uniform[k] == u
        expected_uniform[k]=u
    assert len(by)==384*len(MODES)
    full_equiv=0
    mirror_equiv=0
    for k in all_streams:
        f,a=by[k,"full"],by[k,"full_analytic"]
        assert f[2:6]==a[2:6] and max(abs(x-y) for x,y in zip(f[6],a[6]))<=1e-12
        full_equiv+=1
        # Half of fixed-A and fixed-B losses is the exact uniform hard expectation.
        assert expected_uniform[k] == (by[k,"fixed_a"][0]+by[k,"fixed_b"][0])/2
        if k[3]==0:
            flipped=(*k[:3],1)
            for m in MODES:
                mm={"fixed_a":"fixed_b","fixed_b":"fixed_a"}.get(m,m)
                a,b=by[k,m],by[flipped,mm]
                assert "".join("-" if q=="-" else str(1-int(q)) for q in a[2])==b[2]
                assert a[3:6]==b[3:6] and max(abs(x-y) for x,y in zip(a[6],b[6]))<=1e-12
                mirror_equiv+=1

    def root_score(s,r,m,case=None):
        keys=[(s,r,c,flip) for c in (d2.CASES if case is None else (case,)) for flip in (0,1)]
        return statistics.mean(expected_uniform[k] if m=="uniform_exact" else by[k,m][0] for k in keys)
    roots=[(s,r) for s in d2.DEV for r in range(16)]
    report=dict(streams=len(all_streams),independent_roots=len(roots),actor_rows=len(by),
                full_equals_analytic=full_equiv,mirrored_pairs=mirror_equiv,policies={})
    for m in (*MODES,"uniform_exact"):
        rvals=[root_score(s,r,m) for s,r in roots]
        losses={c:statistics.mean(root_score(s,r,m,c) for s,r in roots) for c in d2.CASES}
        record=dict(mean_loss=statistics.mean(rvals),worst_root=max(rvals),worst_case=max(losses.values()),
                    loss_by_case=losses,short_minus_this_CI=sample([root_score(s,r,"short")-root_score(s,r,m) for s,r in roots]),
                    seed_loss={str(s):statistics.mean(root_score(s,r,m) for r in range(16)) for s in d2.DEV},
                    seed_diff_CI={str(s):sample([root_score(s,r,"short")-root_score(s,r,m) for r in range(16)]) for s in d2.DEV},
                    case_diff_CI={c:sample([root_score(s,r,"short",c)-root_score(s,r,m,c) for s,r in roots]) for c in d2.CASES})
        if m!="uniform_exact":
            record["cases"]={}
            for c in d2.CASES:
                t=totals[m,c]
                den=sum(t[n] for n in ("correct","wrong","unknown"))
                assert den==1536
                record["cases"][c]={**t,"coverage":(den-t["unknown"])/den,
                                   "brier":t["brier_sum"]/den,
                                   "mean_fee":t["fee"]/den}
            all_counts=sum((totals[m,c] for c in d2.CASES),Counter())
            record["overall"]={**all_counts,"brier":all_counts["brier_sum"]/6144,
                               "coverage":(6144-all_counts["unknown"])/6144}
        report["policies"][m]=record
    return report


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--binary",type=Path)
    p.add_argument("--output",type=Path,required=True)
    opt=p.parse_args()
    if opt.binary:
        report=collect(opt.binary.resolve(),opt.output.resolve())
    else:
        with opt.output.open(encoding="ascii",newline="") as f:
            rows=list(csv.DictReader(f,delimiter="\t"))
        report=summarize(rows)
        print("verified receipt SHA256",sha256(opt.output.read_bytes()).hexdigest())
    print(json.dumps(report,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
