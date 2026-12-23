#!/usr/bin/env python3
"""L07 trusted custodian. Explicit one-time train then separately authorized held-out.
No source access at module import. Never extract or inspect an unselected member."""
import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

# One CPU and deterministic scalar native arithmetic; no nested BLAS threads.
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "runs/public-research-sources/two-tank-v2/Dataset_v2.zip"
SPLIT = ROOT / "docs/I1_TWOTANK_SOURCE_SPLIT.json"
SOURCE_SHA = "e31b41da2376d885774891606d346b26926d93db8483d9d7ac6bfcc23e24128e"
SPLIT_SHA = "10c7e892d780073b57de167de975ae7d38139481ee4b127875e0b00e0816aab7"
N = 30600
METHODS = ("PERSIST","SECANT","FB","FA","R16","R18","E18","EF","ES","AB","AA","AR","AE","NL")
UPDATES = ("EMA","NL","R16","R18","E18","AR","AE")
ROW = struct.Struct("<chd")
REPLY = struct.Struct("<14dHH")
REC = struct.Struct("<Ib")
INPUT = np.dtype([("op","S1"),("q","<i2"),("u","<f8")], align=False)
RAW = np.dtype([("k","<u4"),("flag","i1"),("in",INPUT),("pred","<f8",(14,)),("flags","<u2"),("changed","<u2")],align=False)
assert (ROW.size,REPLY.size,RAW.itemsize)==(11,116,132)
SNAPSHOT=2512
END=9074
HEADERS=["Timestamp","Valve_Closure_pct","Level_pct","Control_Signal_pct","Setpoint_pct","Error_pct","Kp","Ki","Kd","b1","a1","a2"]
TRAIN = [f"Dataset/Baseline/Baseline_{i}pct.csv" for i in (10,30,40,60,70,90)] + [f"Dataset/PassiveOutflow/PassiveOutflow_{i}pct.csv" for i in (0,10,30,40,60,70,90)] + [
    "Dataset/Disturbance/Disturbance_HighOutflow_100pct.csv",
    "Dataset/Disturbance/Disturbance_LowOutflow_50pct.csv"]
TEST = [f"Dataset/Baseline/Baseline_{i}pct.csv" for i in (20,80,100)] + [f"Dataset/PassiveOutflow/PassiveOutflow_{i}pct.csv" for i in (20,80,100)] + [
    "Dataset/Disturbance/Disturbance_HighOutflow_10pct.csv",
    "Dataset/Disturbance/Disturbance_LowOutflow_40pct.csv"]

def check(x,msg):
    if not x: raise ValueError(msg)

def sha(path):
    with open(path,"rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def dump(path,obj):
    with open(path,"x",encoding="utf-8") as f: json.dump(obj,f,sort_keys=True,indent=2,allow_nan=False);f.write("\n")

def bytes_out(path,data):
    with open(path,"xb") as f: check(f.write(data)==len(data),"short raw output")

def read_exact(f,n):
    out=bytearray()
    while len(out)<n:
        d=f.read(n-len(out))
        check(d,"native prematurely closed output")
        out.extend(d)
    return bytes(out)

class Actor:
    def __init__(self,binpath,mode,err):
        self.err=open(err,"xb",buffering=0)
        self.p=subprocess.Popen([str(binpath),mode],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,bufsize=0)
        self.sent=0;self.got=0
    def call(self,raw,n):
        check(self.p.stdin.write(raw)==len(raw),"short input write")
        self.sent+=len(raw)
        r=read_exact(self.p.stdout,n);self.got+=len(r);return r
    def finish(self,tail=b""):
        if tail:
            check(self.p.stdin.write(tail)==len(tail),"terminal input write");self.sent+=len(tail)
        self.p.stdin.close();check(self.p.wait(timeout=5)==0,"native nonzero exit")
        check(not self.p.stdout.read(1),"extra native output")
        self.p.stdout.close();self.err.close()
    def abort(self):
        if self.p.poll() is None: self.p.kill()
        self.p.wait()
        self.p.stdin.close();self.p.stdout.close();self.err.close()

def source_integrity():
    check(SOURCE.stat().st_size==35517324 and sha(SOURCE)==SOURCE_SHA,"source SHA")
    check(sha(SPLIT)==SPLIT_SHA,"split SHA")
    return json.loads(SPLIT.read_text())

def exact_integer(text):
    v=float(text)
    check(math.isfinite(v) and v==int(v),"nonintegral source flag/time")
    return int(v)

def legal_rows(z,member,rec,*,score):
    """Each yielded row selected and validated at time k, no look-ahead."""
    info=z.getinfo(member)
    check((info.file_size,info.compress_size,f"{info.CRC:08x}")==(rec["bytes"],rec["compressed_bytes"],rec["crc32"]),"member metadata differs")
    perturb="/Disturbance/" in member
    columns=HEADERS+(["perturbation"] if perturb else [])+["Time_s","Valve_Opening_pct","Sensor_Dropout"]
    filled=False;n=0
    with z.open(info,"r") as binary,io.TextIOWrapper(binary,encoding="utf-8-sig",newline="") as f:
        r=csv.reader(f);check(next(r)==columns,"unexpected source header")
        iy=columns.index("Level_pct");iu=columns.index("Control_Signal_pct");it=columns.index("Time_s");im=columns.index("Sensor_Dropout")
        for k,row in enumerate(r):
            check(k<N and len(row)==len(columns) and exact_integer(row[it])==k,"row width/time/count")
            y=float(row[iy]);u=float(row[iu]);mask=exact_integer(row[im])
            check(math.isfinite(y) and 0<=y<=100 and math.isfinite(u) and 0<=u<=100,"nonphysical source value")
            q=round(y*255/100)
            check(0<=q<=255 and abs(q*100/255-y)<=1e-6,"ADC lattice")
            filled |= y>=5
            check(mask==int(filled and q==0),"source mask not reproduced by causal rule")
            # perturbation never parsed for train, never in policy frame.
            flag=exact_integer(row[columns.index("perturbation")]) if score and perturb else -1
            check(flag in (-1,0,1) and (not score or not perturb or flag!=-1),"scorer flag")
            n+=1
            yield k,flag,ROW.pack(b"Y",-1 if mask else q,u)
    check(n==N,"member row count") # complete consumption includes ZipExtFile CRC verification

def independent_features(proj):
    """Offline custody verifier only. Past-index vectorization, never used via actor."""
    q=proj["q"].astype(np.int32)
    u=proj["u"]/100.
    idx=np.arange(N);valid=q>=0
    last=np.maximum.accumulate(np.where(valid,idx,-1))
    prev=np.maximum.accumulate(np.where(valid,idx,-1))
    prev_idx=np.where(last>=1,prev[np.maximum(last-1,0)],-1)
    anchor=np.where(last>=0,q[np.maximum(last,0)]/255.,.5)
    age=np.where(last>=0,idx-last,32)
    slope=np.where(prev_idx>=0,(q[np.maximum(last,0)]-q[np.maximum(prev_idx,0)])/255./np.maximum(last-prev_idx,1),0.)
    # Only warm rows used. Each slot's proxy is its historical anchor, not today's.
    f=np.column_stack((np.ones(N-2),anchor[2:],anchor[1:-1],anchor[:-2],u[2:],u[1:-1],u[:-2],
                       ~valid[2:],~valid[1:-1],~valid[:-2],np.minimum(age[2:],32)/32.,
                       np.sqrt(anchor[2:]),u[2:]==1.,u[2:]==0.,anchor[2:]-anchor[1:-1],slope[2:]))
    ar=np.column_stack((np.ones(N-2),anchor[1:-1],anchor[:-2],u[:-2]))
    h2mask=(last[2:-2]>=0)&valid[4:]
    armask=valid[2:]&valid[1:-1]&valid[:-2]
    return q,valid,last,anchor,age,slope,f,ar,h2mask,armask

def gram_update(proj,acc):
    q,valid,last,anchor,age,s,f,ar,hm,am=independent_features(proj)
    X=f[:-2][hm]; y=q[4:][hm]/255.-anchor[2:-2][hm]
    A=ar[am]; z=q[2:][am]/255.
    acc[0]+=X.T@X;acc[1]+=X.T@y;acc[2]+=A.T@A;acc[3]+=A.T@z
    return [int(hm.sum()),int(am.sum())]

def gram_receipt(raw,acc,counts):
    check(len(raw)==SNAPSHOT,"snapshot byte length")
    p=np.frombuffer(raw[:160],dtype="<f8");g=np.frombuffer(raw[160:2208],dtype="<f8").reshape(16,16)
    b=np.frombuffer(raw[2208:2336],dtype="<f8");a=np.frombuffer(raw[2336:2464],dtype="<f8").reshape(4,4)
    z=np.frombuffer(raw[2464:2496],dtype="<f8")
    check(list(struct.unpack("<QQ",raw[2496:]))==counts,"native/independent train counts")
    discrepancies=[];residual=[]
    for x,y in zip((g,b,a,z),acc):
        delta=float(np.max(np.abs(x-y)))
        # Bounded scalar sequential versus separate vectorized double accumulation.
        # Verify normalized forward error, not fit quality; fixed before any train.
        bound=1e-8*max(1.,float(np.max(np.abs(y))))
        check(delta<=bound,"independent Gram accumulation mismatch")
        discrepancies.append({"max_abs":delta,"bound":bound})
    for G,rhs,w in ((g,b,p[:16]),(a,z,p[16:])):
        check(np.isfinite(w).all() and np.array_equal(G,G.T),"invalid frozen parent")
        error=float(np.max(np.abs(G@w-rhs)))
        bound=1e-10*max(1.,float(np.max(np.abs(G)))*float(np.max(np.abs(w)))*len(w),float(np.max(np.abs(rhs))))
        check(error<=bound,"normal equation residual")
        residual.append({"max_abs":error,"bound":bound})
    return {"raw_sha256":hashlib.sha256(raw).hexdigest(),"parent_sha256":hashlib.sha256(raw[:160]).hexdigest(),
            "counts":counts.copy(),"independent_gram":discrepancies,"normal_equation":residual}

def train(z,manifest,binpath,out):
    members={m["path"]:m for m in manifest["members"]}
    check(set(TRAIN)=={k for k,v in members.items() if v["split"]=="train"},"train allowlist")
    a=Actor(binpath,"train",out/"train.stderr")
    dump(out/"train.pid.json",{"pid":a.p.pid})
    acc=[np.eye(16)*.01,np.zeros(16),np.eye(4)*.01,np.zeros(4)]
    counts=[0,0];records=[];parents=[];allhash=hashlib.sha256()
    try:
        for i,name in enumerate(TRAIN):
            print(f"open train {i} {name}",file=sys.stderr,flush=True)
            check(a.call(b"B",1)==b"\x01","train reset ACK")
            pp=out/f"train-{i:02}.projection"
            replies=out/f"train-{i:02}.ack"
            with open(pp,"xb",buffering=0) as pf,open(replies,"xb",buffering=0) as rf:
                for k,flag,frame in legal_rows(z,name,members[name],score=False):
                    r=a.call(frame,1);check(r[0]<=3,"invalid train row flags")
                    check(pf.write(frame)==11 and rf.write(r)==1,"train original write")
                    allhash.update(frame)
            proj=np.fromfile(pp,dtype=INPUT);expected=gram_update(proj,acc)
            ack=np.fromfile(replies,dtype="u1")
            _,_,_,_,_,_,_,_,hm,am=independent_features(proj)
            expected_ack=np.zeros(N,dtype="u1");expected_ack[4:]=hm;expected_ack[2:]|=2*am.astype("u1")
            check(np.array_equal(ack,expected_ack),"train per-row future/missing maturity mismatch")
            native=list(struct.unpack("<QQ",a.call(b"E",16)))
            check(native==expected==[int((ack&1!=0).sum()),int((ack&2!=0).sum())],"train label receipt counts")
            counts=[x+y for x,y in zip(counts,native)]
            records.append({"member":name,"crc32":members[name]["crc32"],"n":N,"missing":int((proj["q"]<0).sum()),
                "counts":native,"projection_sha256":sha(pp),"ack_sha256":sha(replies)})
            if i in (5,14):
                raw=a.call(b"S",SNAPSHOT);tag="baseline" if i==5 else "all"
                bytes_out(out/f"{tag}.gram",raw)
                parents.append(gram_receipt(raw,acc,counts));parents[-1]["tag"]=tag
        a.finish(b"X")
    except BaseException:
        a.abort();raise
    p=(out/"baseline.gram").read_bytes()[:160]+(out/"all.gram").read_bytes()[:160]
    bytes_out(out/"parents.bin",p)
    return {"phase":"train","source_sha256":SOURCE_SHA,"split_sha256":SPLIT_SHA,
            "binary_sha256":sha(binpath),"cpp_sha256":sha(ROOT/"tests/i1_l07_predictor.cpp"),
            "driver_sha256":sha(Path(__file__)),"train_order":TRAIN,"runs":records,"parents":parents,
            "parents_sha256":sha(out/"parents.bin"),"projection_order_sha256":allhash.hexdigest(),
            "test_member_opens":0,"ipc_sent":a.sent,"ipc_received":a.got,"counts":counts}

def metrics(pred,target,selection,noanchor):
    errors=pred[selection]-target[selection,None]
    n=len(errors)
    if not n:return {"n":0,"mae":None,"rmse":None,"bias":None,"p95":None,"fullscale_noanchor_mae":None}
    absolute=np.abs(errors)
    k=math.ceil(.95*n)-1
    full=absolute.copy();full[noanchor[selection]]=255.
    return {"n":n,"mae":absolute.mean(axis=0).tolist(),"rmse":np.sqrt((errors**2).mean(axis=0)).tolist(),
            "bias":errors.mean(axis=0).tolist(),"p95":np.partition(absolute,k,axis=0)[k,:].tolist(),
            "fullscale_noanchor_mae":full.mean(axis=0).tolist()}

def assess(raw,end,parents):
    """Independent scoring/causal flag audit from raw row custody, not actor scores."""
    check(len(raw)==N and np.array_equal(raw["k"],np.arange(N)),"wire sequence")
    check((raw["in"]["op"]==b"Y").all(),"raw opcode")
    q,valid,last,anchor,age,s,f,ar,hm,am=independent_features(raw["in"])
    flags=raw["flags"];changed=raw["changed"];pred=raw["pred"]
    check(np.isfinite(pred).all() and (pred>=0).all() and (pred<=255).all(),"nonfinite/out-of-range prediction")
    mature=np.zeros(N,dtype=bool);mature[4:]=hm
    ar_eligible=np.zeros(N,dtype=bool);ar_eligible[2:]=am
    expected=((last>=0).astype(np.uint16)+2*(~valid).astype(np.uint16)+4*(last<0).astype(np.uint16)
              +8*(np.arange(N)>=2).astype(np.uint16)+16*mature.astype(np.uint16)+32*ar_eligible.astype(np.uint16)
              +sum(1<<(6+i) for i in range(5))*mature.astype(np.uint16)
              +((1<<11)+(1<<12))*ar_eligible.astype(np.uint16))
    check(np.array_equal(flags,expected),"causal opportunity flags")
    check((changed<=127).all() and ((changed&~(flags>>6))==0).all(),"changed without eligibility")
    count=[int(((flags>>(6+i))&1).sum()) for i in range(7)]
    diff=[int(((changed>>i)&1).sum()) for i in range(7)]
    sizes=struct.unpack("<II",end[:8]);check(0<sizes[0]<=16384 and 0<sizes[1]<=16384,"configured private capacity")
    check(list(struct.unpack("<7I",end[8:36]))==count and list(struct.unpack("<7I",end[36:64]))==diff,"final update counters")
    check(end[128:448]==parents,"frozen parent bytes changed")
    # Independently reproduce persistence, elapsed secant, both direct and recursive
    # fixed references. For EMA use only already sealed clipped FA prediction.
    p=np.frombuffer(parents,dtype="<f8")
    ref=np.full((N,8),127.5)
    a=anchor[2:];fb=np.clip(a+f@p[:16],0,1);fa=np.clip(a+f@p[20:36],0,1)
    rec=[]
    for w in (p[16:20],p[36:40]):
        y1=np.clip(w[0]+w[1]*f[:,1]+w[2]*f[:,2]+w[3]*f[:,5],0,1)
        rec.append(np.clip(w[0]+w[1]*y1+w[2]*a+w[3]*f[:,4],0,1))
    active=last[2:]>=0
    core=np.column_stack((a,np.clip(a+s[2:]*(age[2:]+2),0,1),fb,fa,rec[0],rec[1]))
    ref[2:,:6]=np.where(active[:,None],255*core,127.5)
    mf=ms=0.
    for k in range(N):
        if mature[k]:
            e=q[k]/255.-pred[k-2,3]/255.
            mf=15/16*mf+e/16;ms=127/128*ms+e/128
        if k>=2 and last[k]>=0:
            ref[k,6]=255*np.clip(pred[k,3]/255.+mf,0,1)
            ref[k,7]=255*np.clip(pred[k,3]/255.+ms,0,1)
    error=float(np.max(np.abs(ref-pred[:,[0,1,2,3,9,10,7,8]])))
    check(error<=1e-8,"independent fixed/EMA predictor mismatch")
    # Full target-valid denominator. Missing target excluded identically.
    origin=np.arange(2,N-2)
    target=q[origin+2];avail=target>=0
    pr=pred[origin];none=last[origin]<0
    subsets={"all":avail,"origin_missing":avail&~valid[origin],"no_anchor":avail&none,
             "u_zero":avail&(raw["in"]["u"][origin]==0),"u_full":avail&(raw["in"]["u"][origin]==100),
             "u_interior":avail&(raw["in"]["u"][origin]>0)&(raw["in"]["u"][origin]<100)}
    great=valid[origin]&valid[origin-2]
    delta=np.abs(q[origin]-q[origin-2])
    subsets.update({"recent_delta0":avail&great&(delta==0),"recent_delta1_2":avail&great&(delta>=1)&(delta<=2),
                    "recent_delta_ge3":avail&great&(delta>=3),"recent_delta_unknown":avail&~great})
    flag=raw["flag"]
    changes_at=np.flatnonzero((flag[1:]!=flag[:-1])&(flag[1:]>=0)&(flag[:-1]>=0))+1
    if (flag>=0).any():
        check((flag>=0).all(),"scorer flag mixed absence")
        trans=np.zeros(N,dtype=bool)
        for k in changes_at:trans[k:k+120]=True
        subsets.update({"perturbation_transition120":avail&trans[origin],
                        "perturbation_other":avail&~trans[origin],"perturbation_on":avail&(flag[origin]==1),
                        "perturbation_off":avail&(flag[origin]==0)})
    # longest consecutive missing observed tick (including pre-anchor missing).
    missing_runs=np.diff(np.r_[False,~valid,False].astype(np.int8))
    starts=np.flatnonzero(missing_runs==1);stops=np.flatnonzero(missing_runs==-1)
    longest=int(max(stops-starts,default=0))
    results={name:metrics(pr,target,mask,none) for name,mask in subsets.items()}
    return {"n":N,"prediction_rows":N,"scored_origins":len(origin),"target_valid":int(avail.sum()),
            "target_missing":int((~avail).sum()),"origin_missing":int((~valid[origin]).sum()),
            "no_anchor_origins":int(none.sum()),"max_missing_gap":longest,
            "all_source_masked":int((~valid).sum()),"perturbation_change_indices":changes_at.tolist(),
            "update_opportunities":dict(zip(UPDATES,count)),"changed":dict(zip(UPDATES,diff)),
            "fixed_and_ema_reference_max_abs_ADC":error,"state_sizes":{"test":sizes[0],"train":sizes[1],"serialized_test":len(end)},
            "metrics_ADC":results}

def test_stream(binpath,out,i,rows,parents):
    a=Actor(binpath,"test",out/f"test-{i:02}.stderr")
    volumes=[];fd=None;last_frame=None;last_reply=None
    try:
        check(a.call(b"B"+parents,1)==b"\x01","boot ACK")
        for k,flag,frame in rows:
            last_frame=frame;last_reply=None
            if k%4096==0:
                if fd:fd.close()
                path=out/f"test-{i:02}-{k//4096:02}.raw";volumes.append(path)
                fd=open(path,"xb",buffering=0)
            answer=a.call(frame,REPLY.size);last_reply=answer
            record=REC.pack(k,flag)+frame+answer
            check(fd.write(record)==len(record),"raw forecast seal short write")
            # No next row requested from generator until full return and raw seal.
        check(fd is not None,"empty source");fd.close();fd=None
        end=a.call(b"E",END)
        bytes_out(out/f"test-{i:02}.state",end)
        a.finish()
        volumes_desc=[{"file":v.name,"bytes":v.stat().st_size,"sha256":sha(v)} for v in volumes]
        raw=np.concatenate([np.fromfile(v,dtype=RAW) for v in volumes])
        stats=assess(raw,end,parents)
        stats.update({"volumes":volumes_desc,"raw_sha256":hashlib.sha256(raw.tobytes()).hexdigest(),
                    "state_sha256":sha(out/f"test-{i:02}.state"),"ipc_sent":a.sent,"ipc_received":a.got})
        return stats,a.p.pid
    except BaseException:
        if fd:fd.close()
        dump(out/f"test-{i:02}.incomplete.json",{"last_input":last_frame.hex() if last_frame else None,
               "last_output":last_reply.hex() if last_reply else None,"pid":a.p.pid,"sent":a.sent,"received":a.got})
        a.abort();raise

def macro_results(runs):
    a=np.array([r["metrics_ADC"]["all"]["mae"] for r in runs])
    check(a.shape==(8,14) and np.isfinite(a).all(),"all 8 runs required")
    macro=a.mean(axis=0);compare=int(np.argmin(macro[:-1]));groups=np.vstack((a[:3].mean(axis=0),a[3:6].mean(axis=0),a[6],a[7]))
    gain=float(macro[compare]-macro[-1])
    relative=gain/float(macro[compare]) if macro[compare]>0 else None
    gate={"gain_ADC":gain,"gain_percent":relative*100 if relative is not None else None,
          "gain_gate":gain>=.05 and relative is not None and relative>=.10,
          "group_differences_ADC":(groups[:,-1]-groups[:,compare]).tolist(),
          "groups_gate":bool(((groups[:,-1]-groups[:,compare])<=.1).all())}
    gate["method_pass"]=bool(gate["gain_gate"] and gate["groups_gate"])
    adaptation={}
    for j,base in ((4,3),(5,3),(6,3),(7,3),(8,3),(11,10),(12,10),(13,3)):
        improve=float(macro[base]-macro[j]);rel=improve/float(macro[base]) if macro[base]>0 else None
        diffs=groups[:,j]-groups[:,base]
        adaptation[METHODS[j]]={"frozen_parent":METHODS[base],"gain_ADC":improve,"gain_percent":rel*100 if rel is not None else None,
                               "group_differences_ADC":diffs.tolist(),"same_gate":bool(improve>=.05 and rel is not None and rel>=.10 and (diffs<=.1).all())}
    return {"methods":list(METHODS),"strongest_preregistered_baseline":METHODS[compare],"macro_MAE_ADC":macro.tolist(),
            "macro_MAE_mm":(macro*250/255).tolist(),"groups":["Baseline","Passive","High","Low"],
            "groups_macro_MAE_ADC":groups.tolist(),"adaptation_vs_own_frozen_parent":adaptation,
            "gate":gate}

def test(z,manifest,binpath,out,parents):
    members={m["path"]:m for m in manifest["members"]}
    check(set(TEST)=={k for k,v in members.items() if v["split"]=="test"},"test allowlist")
    runs=[];pids=[]
    for i,name in enumerate(TEST):
        print(f"open heldout {i} {name}",file=sys.stderr,flush=True)
        stats,pid=test_stream(binpath,out,i,legal_rows(z,name,members[name],score=True),parents)
        stats.update({"member":name,"crc32":members[name]["crc32"]})
        runs.append(stats);pids.append(pid)
        dump(out/f"test-{i:02}.receipt.json",stats)
        dump(out/f"test-{i:02}.pid.json",{"pid":pid})
    check(len(set(pids))==8,"true new policy processes")
    return {"phase":"test","source_sha256":SOURCE_SHA,"split_sha256":SPLIT_SHA,"parents_sha256":hashlib.sha256(parents).hexdigest(),
            "binary_sha256":sha(binpath),"train_member_opens":0,"dev_member_opens":0,
            "tests":runs,"totals":macro_results(runs)}

def training_custody(path,receipt_sha,parent_sha,binpath):
    receipt=path/"receipt.json";check(sha(receipt)==receipt_sha,"attested train receipt SHA required")
    r=json.loads(receipt.read_text())
    check(r["phase"]=="train" and r["source_sha256"]==SOURCE_SHA and r["split_sha256"]==SPLIT_SHA and r["test_member_opens"]==0,
          "wrong phase/source/receipt")
    check(r["test_member_opens"]==0 and r["train_order"]==TRAIN and len(r["runs"])==15,"incomplete training")
    check(r["binary_sha256"]==sha(binpath) and r["cpp_sha256"]==sha(ROOT/"tests/i1_l07_predictor.cpp")
          and r["driver_sha256"]==sha(Path(__file__)),"train/test program changed")
    p=(path/"parents.bin").read_bytes()
    check(len(p)==320 and r["parents_sha256"]==parent_sha==hashlib.sha256(p).hexdigest(),"different frozen parents")
    check((path/"baseline.gram").read_bytes()[:160]+(path/"all.gram").read_bytes()[:160]==p,"snapshot mismatch")
    for name,info in zip(("baseline","all"),r["parents"]):
        check(info["tag"]==name and sha(path/f"{name}.gram")==info["raw_sha256"],"parent Gram receipt mismatch")
    orderhash=hashlib.sha256()
    for i,(name,info) in enumerate(zip(TRAIN,r["runs"])):
        projection=path/f"train-{i:02}.projection";ack=path/f"train-{i:02}.ack"
        check(info["member"]==name and sha(projection)==info["projection_sha256"] and sha(ack)==info["ack_sha256"],"train custody mismatch")
        orderhash.update(projection.read_bytes())
    check(orderhash.hexdigest()==r["projection_order_sha256"],"train projection order hash mismatch")
    return p

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("train","test"));p.add_argument("--binary",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--authorization",required=True)
    p.add_argument("--trained",type=Path);p.add_argument("--receipt-sha");p.add_argument("--parents-sha")
    a=p.parse_args()
    check(a.authorization==("L07_TRAIN_ONLY" if a.phase=="train" else "L07_FROZEN_PARENT_TEST"),"phase authorization")
    check(a.binary.is_file(),"missing native executable")
    if a.phase=="train":
        check(not (a.trained or a.receipt_sha or a.parents_sha),"training must not consume test artifacts")
    else:check(a.trained and a.receipt_sha and a.parents_sha,"separate frozen parent authorization required")
    os.umask(0o077);a.out.mkdir(mode=0o700,parents=False,exist_ok=False)
    # This proof is for the trusted driver, not an access-control sandbox.
    parents=training_custody(a.trained,a.receipt_sha,a.parents_sha,a.binary) if a.phase=="test" else None
    manifest=source_integrity()
    with zipfile.ZipFile(SOURCE,"r") as z:
        r=train(z,manifest,a.binary.resolve(),a.out) if a.phase=="train" else test(z,manifest,a.binary.resolve(),a.out,parents)
    check(source_integrity()==manifest,"post source integrity")
    r["source_post_sha256"]=SOURCE_SHA
    total=sum(f.stat().st_size for f in a.out.iterdir() if f.is_file());check(total<64*1024**2,"round file budget")
    dump(a.out/"receipt.json",r)
    sizes={f.name:f.stat().st_size for f in a.out.iterdir()}
    dump(a.out/"custody-size.json",{"files":sizes,"bytes_before_size_receipt":sum(sizes.values())})
    check(sum(f.stat().st_size for f in a.out.iterdir())<=64*1024**2 and max(f.stat().st_size for f in a.out.iterdir())<=1024**2,"round resource receipt budget")

if __name__=="__main__":main()
