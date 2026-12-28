"""D3 supervisor only: frozen projections in, native predictions out.
No actor sees a Stream, root, timestamp, unchosen answer, score, or output file.
"""
import argparse
import csv
from dataclasses import asdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import statistics
import subprocess
import tempfile
from collections import Counter, defaultdict
import d2_data as d2

BASE = Path(__file__).resolve().parent
DATA_SHA = "a765d8d06f7d935d3e7c1b63215bcd2aa4618f706e535381913baffda30b065b"
STREAM_SHA = "e75e40d443a001e794ff73d270ff100c8f0a016db94a8bcd3c6fa2a9acfdd5f2"
MODES = ("full","clear","recent2","last2_valid","last_source","sum","analytic")
FIELDS = "seed root case mirror policy hard probability prefers valid_pairs warm_pairs missing_receipts restart_states restart_rejects snapshot_sha final_sha".split()


def hash_bytes(s):
    return sha256(s).hexdigest()


def streams():
    assert hash_bytes((BASE/"d2_data.py").read_bytes()) == DATA_SHA
    raw=(BASE/"d2_streams.tsv").read_bytes()
    assert hash_bytes(raw) == STREAM_SHA
    manifest=list(csv.DictReader(raw.decode("ascii").splitlines(), delimiter="\t"))
    assert len(manifest)==384
    all_keys=set()
    for row in manifest:
        k=(int(row["seed"]),int(row["root"]),row["case"],int(row["mirror"]))
        assert k not in all_keys
        all_keys.add(k)
        stream=d2.series(*k[:3],bool(k[3]))
        rec=json.dumps(asdict(stream),separators=(",",":"),sort_keys=True).encode("ascii")
        assert hash_bytes(rec)==row["sha256_evaluator_record"]
        yield k,stream
    assert all_keys=={(s,r,c,m) for s in d2.DEV for r in range(16) for c in d2.CASES for m in (0,1)}


class Actor:
    def __init__(self, binary, mode, cwd):
        self.p=subprocess.Popen([str(binary),mode],cwd=cwd,env={"LC_ALL":"C","PATH":"/usr/bin:/bin"},
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                text=True,bufsize=1)
    def request(self, line):
        assert "\n" not in line and len(line)<=96
        self.p.stdin.write(line+"\n")
        self.p.stdin.flush()
        raw=self.p.stdout.readline()
        if not raw:
            raise RuntimeError("actor exited before receipt")
        return raw.rstrip("\n")
    def state(self):
        tag,raw,retained=self.request("S").split()
        assert tag=="S" and len(bytes.fromhex(raw))==20 and int(retained)<=256
        assert int(retained)==21
        return raw
    def reject(self, line):
        old=self.state()
        assert self.request(line)=="X", ("accepted malformed",line)
        assert self.state()==old, ("rejection changed state",line)
    def close(self):
        self.p.stdin.close()
        rc=self.p.wait(timeout=3)
        err=self.p.stderr.read()
        tail=self.p.stdout.read()
        self.p.stderr.close()
        self.p.stdout.close()
        assert rc==0 and not err and not tail, (rc,err,tail)
    def abort(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()


def contract(binary,cwd):
    # Engineering controls only. These are not D2 roots and do not enter scores.
    a=Actor(binary,"full",cwd)
    b=None
    count=0
    try:
        a.reject("L badhex")
        a.reject("R 0 0 1")
        a.reject("R 4 0 1")
        a.reject("O 0 0 1 -1 1")
        assert a.request("O 0 0 0 1 1").startswith("P ")
        a.reject("O 0 1 1 1 2")
        a.reject("R 0 1 0")
        a.reject("R 0 0 2")
        a.reject("R 1 0 0")
        assert a.request("O 1 1 -1 -1 2").startswith("P ")
        a.reject("O 2 0 0 0 1") # three pending
        assert a.request("R 1 1 0")=="OK 0" # missing source observation: no evidence
        a.reject("R 1 1 0")
        assert a.request("E 0 0")=="OK 0"
        a.reject("R 0 0 0") # expired
        a.reject("O 0 0 0 1 1") # repeated generation
        assert a.request("O 0 1 1 0 2").startswith("P ")
        good=a.state()
        a.reject("L "+good)
        b=Actor(binary,"full",cwd)
        b.reject("L "+("ff"+good[2:])) # wrong version
        b.reject("L "+(good[:4]+"ff"+good[6:])) # wrong slot status
        b.reject("L "+(good[:28]+"ff"+good[30:])) # impossible count
        b.reject("L "+(good[:2]+"01"+good[4:])) # wrong mode
        assert b.request("L "+good)=="OK 0" and b.state()==good
        assert a.request("R 0 1 1")==b.request("R 0 1 1")=="OK 1"
        assert a.state()==b.state()
        b.reject("R 0 1 1")
        # Two-slot overlap and truly out-of-order accepted above; arbitrary ABA
        # after tag wraps outside contract is not distinguishable, not claimed.
        count=18
        a.close()
        b.close()
    except BaseException:
        a.abort()
        if b is not None: b.abort()
        raise
    return count


def project(stream):
    events=[]
    for ordinal,x in enumerate(stream.opportunities):
        # opening and receipt records are evaluator-only until this event.
        st,slot,gen,a,b,lease=x.opening("passive")
        assert st=="observe"
        events.append((x.opened,2,ordinal,"O %d %d %d %d %d"%(slot,gen,-1 if a is None else a,-1 if b is None else b,lease),x))
        tag,slot2,gen2,truth=x.receipt("passive")
        assert (slot,gen)==(slot2,gen2)
        close=f"E {slot} {gen}" if tag=="expire" else f"R {slot} {gen} {truth}"
        assert tag in ("expire","receipt")
        events.append((x.due,0,ordinal,close,x))
    for t in stream.neutral_ticks:
        events.append((t,1,-1,"N",None))
    return sorted(events,key=lambda z:z[:3])


def run_one(binary,cwd,k,stream,mode):
    a=Actor(binary,mode,cwd)
    b=None
    hard=[]; prob=[]; pref=[]
    valid=warm=missing=states=rejections=0
    snapshot="-"
    injected_after_close=False
    initial_slot=initial_gen=-1
    try:
        for tick,kind,ordinal,line,x in project(stream):
            status=a.request(line)
            if b is not None:
                assert b.request(line)==status, ("restart response",mode,k,ordinal)
                assert a.state()==b.state(), ("restart update",mode,k,ordinal)
                states+=1
                if not injected_after_close and kind==0 and x.slot==initial_slot and x.generation==initial_gen:
                    # Replay a settled receipt after the slot closes in the new process.
                    b.reject(f"R {initial_slot} {initial_gen} 0")
                    rejections+=1
                    assert a.state()==b.state()
                    injected_after_close=True
            if kind==2:
                token,pred,p,prefers=status.split()
                pred,p,prefers=int(pred),float(p),int(prefers)
                assert token=="P" and pred in (-1,0,1) and prefers in (-1,0,1) and 0<=p<=1 and math.isfinite(p)
                if not x.warm:
                    hard.append("?" if pred==-1 else str(pred))
                    prob.append(p)
                    pref.append("?" if prefers==-1 else str(prefers))
                if mode=="full" and ordinal==2:
                    assert b is None
                    init=a.state()
                    snapshot=hash_bytes(bytes.fromhex(init))
                    b=Actor(binary,mode,cwd)
                    assert b.request("L "+init)=="OK 0"
                    assert b.state()==init
                    initial_slot,initial_gen=x.slot,x.generation
                    for bad in (f"R {(x.slot+1)%4} {x.generation} 0",
                                f"R {x.slot} {1-x.generation} 0",
                                f"E {x.slot} {1-x.generation}",
                                f"O {x.slot} {x.generation} 0 1 1",
                                f"R {x.slot} {x.generation} 2"):
                        b.reject(bad)
                        rejections+=1
                    assert a.state()==b.state()
            elif kind==0:
                expected=int(not x.missing_receipt and x.disposition=="value")
                assert status==f"OK {expected}", ("unexpected close",k,ordinal,status)
                valid+=expected
                warm+=expected*int(x.warm)
                missing+=int(x.missing_receipt)
            else:
                assert status=="OK 0"
        final=hash_bytes(bytes.fromhex(a.state()))
        assert len(hard)==16 and warm==2
        if b is not None:
            assert b.state()==a.state() and states and rejections==6 and injected_after_close
            b.close()
        else:
            assert mode!="full"
        a.close()
    except BaseException:
        a.abort()
        if b is not None: b.abort()
        raise
    return [*map(str,k),mode,"".join(hard),",".join(float.hex(p) for p in prob),"".join(pref),
            str(valid),str(warm),str(missing),str(states),str(rejections),snapshot,final]


def collect(binary,path):
    assert not path.exists(), "will not overwrite prior evidence"
    with tempfile.TemporaryDirectory(prefix="d3_actor_",dir=path.parent) as cwd:
        contract_count=contract(binary,cwd)
        rows=[]
        for key,stream in streams():
            root_rows=[run_one(binary,cwd,key,stream,m) for m in MODES]
            rows.extend(root_rows)
        # Validate before publish; no result file is accessible as live actor input.
        report=summarize([dict(zip(FIELDS,r,strict=True)) for r in rows])
        with path.open("x",encoding="ascii",newline="") as f:
            writer=csv.writer(f,delimiter="\t",lineterminator="\n")
            writer.writerow(FIELDS)
            writer.writerows(rows)
        print("engineering controls rejected:",contract_count)
        print("result bytes:",path.stat().st_size,"sha256:",hash_bytes(path.read_bytes()))
        return report


def recovery(k,stream,prefs):
    seed,root,case,mirror=k
    rng=random.Random(256*seed+root)
    initial=rng.randrange(2)^mirror
    reversal=5+rng.randrange(4)
    if case not in ("reverse","drift"): return None
    new=1-initial
    start=reversal+(2 if case=="drift" else 0)
    test=stream.opportunities[2:]
    def received(i):
        return sum(x.due<=test[i].opened and not x.missing_receipt and x.disposition=="value" for x in test[start:i+1])
    first=next((received(i) for i in range(start,len(test)) if prefs[i]==str(new)),None)
    pair=next((received(i+1) for i in range(start,len(test)-1) if prefs[i]==prefs[i+1]==str(new)),None)
    # Alignment is not necessarily a belief change: report pre-shift
    # preference and whether fresh legitimate evidence was even available.
    return dict(first=first,pair=pair,pre=prefs[start-1],old=str(initial),new=str(new))


def sample(values):
    n=len(values)
    mean=statistics.mean(values)
    radius=(2.0117405 if n==48 else 2.1314495)*statistics.stdev(values)/math.sqrt(n)
    assert n in (16,48)
    return [round(mean,8),round(mean-radius,8),round(mean+radius,8)]


def summarize(rows):
    all_streams=dict(streams())
    by={}
    total=Counter()
    case_agg=defaultdict(Counter)
    stable_halves=defaultdict(lambda:[0.,0.])
    recovery_agg=defaultdict(list)
    warmth=Counter()
    for row in rows:
        k=(int(row["seed"]),int(row["root"]),row["case"],int(row["mirror"]))
        m=row["policy"]
        assert m in MODES and (k,m) not in by
        stream=all_streams[k]
        targets=stream.opportunities[2:]
        hard=row["hard"]; pref=row["prefers"]; p=[float.fromhex(v) for v in row["probability"].split(",")]
        assert len(hard)==len(p)==len(pref)==16 and set(hard)<=set("01?") and set(pref)<=set("01?")
        assert int(row["warm_pairs"])==2
        assert int(row["valid_pairs"])==sum(not x.missing_receipt and x.disposition=="value" for x in stream.opportunities)
        assert int(row["missing_receipts"])==sum(x.missing_receipt for x in stream.opportunities)
        assert len(row["final_sha"])==64
        if m=="full":
            assert len(row["snapshot_sha"])==64 and int(row["restart_states"])>0 and int(row["restart_rejects"])==6
            total["restart"]+=1
            total["restart_state_checks"]+=int(row["restart_states"])
            total["restart_rejections"]+=int(row["restart_rejects"])
        else:
            assert row["snapshot_sha"]=="-" and row["restart_states"]==row["restart_rejects"]=="0"
        losses=[]; brier=[]
        cnt=Counter()
        for i,(got,pr,target) in enumerate(zip(hard,p,targets,strict=True)):
            assert 0<=pr<=1 and math.isfinite(pr)
            assert got==("?" if abs(pr-.5)<=1e-12 else str(int(pr>.5)))
            if target.disposition!="value":
                assert got=="?" and pr==.5
            if target.disposition=="value" and target.claims[0]==target.claims[1]:
                assert pr==(.75 if target.claims[0] else .25)
            truth=target.local_z
            result="unknown" if got=="?" else "correct" if int(got)==truth else "wrong"
            cnt[result]+=1
            losses.append(0.5 if result=="unknown" else float(result=="wrong"))
            brier.append((pr-truth)**2)
        loss=statistics.mean(losses)
        bs=statistics.mean(brier)
        by[k,m]=(loss,bs,hard,p,pref)
        case_agg[m,k[2]].update(cnt)
        case_agg[m,k[2]]["brier_sum"]+=sum(brier)
        if k[2]=="stable":
            stable_halves[m][0]+=sum(losses[:8])
            stable_halves[m][1]+=sum(losses[8:])
        if k[2] in ("reverse","drift"):
            recovery_agg[m,k[2]].append(recovery(k,stream,pref))
        # no-reply has no legal current value even after earlier evidence
        if k[2]=="no_reply": assert cnt["unknown"]==16 and loss==bs*2==.5
    assert len(by)==384*len(MODES)
    eq=0
    for k in all_streams:
        full=by[k,"full"]
        for m in ("sum","analytic"):
            row=by[k,m]
            assert row[2]==full[2] and row[4]==full[4] and max(abs(x-y) for x,y in zip(row[3],full[3]))<=1e-12
            eq+=1
        if k[3]==0:
            mirror=(*k[:3],1)
            for m in MODES:
                a,b=by[k,m],by[mirror,m]
                assert a[2]==b[2] and max(abs(x-y) for x,y in zip(a[3],b[3]))<=1e-12
                assert "".join("?" if x=="?" else str(1-int(x)) for x in a[4])==b[4]
    # Per seed+root score is mean over its paired mirrors and cases.
    def root_score(s,r,m,case=None):
        return statistics.mean(by[(s,r,c,mirror),m][0] for c in (d2.CASES if case is None else (case,)) for mirror in (0,1))
    report={"streams":len(all_streams),"root_rows":len(by),"independent_roots":48,
            "full_equal_sum_analytic_pairs":eq,**total,"policies":{}}
    for m in MODES:
        per_case={}
        for c in d2.CASES:
            counts=case_agg[m,c]
            denom=sum(counts[x] for x in ("correct","wrong","unknown"))
            per_case[c]={x:counts[x] for x in ("correct","wrong","unknown")}
            per_case[c].update(loss=(counts["wrong"]+.5*counts["unknown"])/denom,
                               brier=counts["brier_sum"]/denom,coverage=1-counts["unknown"]/denom)
            if c in ("reverse","drift"):
                options=recovery_agg[m,c]
                first=[x["first"] for x in options if x["first"] is not None]
                pair=[x["pair"] for x in options if x["pair"] is not None]
                per_case[c].update(first_alignment=len(first),first_alignment_median_valid_receipts=statistics.median(first) if first else None,
                                   first_before_new_evidence=first.count(0),two_alignment=len(pair),two_censored=len(options)-len(pair),
                                   two_alignment_median_valid_receipts=statistics.median(pair) if pair else None,
                                   two_before_new_evidence=pair.count(0),
                                   already_favored_new=sum(x["pre"]==x["new"] for x in options),
                                   two_after_old_with_new_evidence=sum(x["pre"]==x["old"] and x["pair"] is not None and x["pair"]>0 for x in options))
        diffs=[root_score(s,r,"full")-root_score(s,r,m) for s in d2.DEV for r in range(16)]
        root_values=[root_score(s,r,m) for s in d2.DEV for r in range(16)]
        report["policies"][m]=dict(cases=per_case,
            avg_loss=statistics.mean(root_values),worst_root=max(root_values),
            worst_case=max(x["loss"] for x in per_case.values()),
            full_minus_this_CI=sample(diffs),
            full_minus_this_by_case={c:sample([root_score(s,r,"full",c)-root_score(s,r,m,c) for s in d2.DEV for r in range(16)]) for c in d2.CASES},
            seed_avg={str(s):statistics.mean(root_score(s,r,m) for r in range(16)) for s in d2.DEV},
            seed_diff_CI={str(s):sample([root_score(s,r,"full")-root_score(s,r,m) for r in range(16)]) for s in d2.DEV},
            stable_first8_loss=stable_halves[m][0]/(96*8),stable_last8_loss=stable_halves[m][1]/(96*8))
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
        print("verified result SHA256",hash_bytes(opt.output.read_bytes()))
    print(json.dumps(report,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
