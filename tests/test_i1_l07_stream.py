"""Disjoint artificial streams only; no authorized CSV, SOURCE, or SPLIT read.
Run command manually for fixed full-length synthetic load/contract checks."""
import importlib.util
import io
import json
import math
from pathlib import Path
import struct
import sys
import zipfile
import os
import time
import tempfile
import hashlib
import numpy as np

ROOT=Path(__file__).resolve().parent.parent
spec=importlib.util.spec_from_file_location("l07",ROOT/"scripts/l07_tank_study.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

# Never route this test through production source-integrity or phase CLI.
def fixture(k,variant=0):
    q = 0 if k<5 else 50+(5*k+variant)%141
    if k>5 and k%13 in (7,8):q=0
    u=float((19*k+variant*31)%101)
    return q,u

def synthetic_zip(path,train_names,test_names):
    names=train_names+test_names
    manifest=[]
    with zipfile.ZipFile(path,"x",zipfile.ZIP_DEFLATED) as z:
        for j,name in enumerate(names):
            # All numerical values fully artificial, unrelated to real data.
            s=io.StringIO();s.write(",".join(m.HEADERS+["Time_s","Valve_Opening_pct","Sensor_Dropout"])+"\n")
            filled=False
            for k in range(m.N):
                q,u=fixture(k,j);y=q*100/255.;filled |= y>=5
                s.write(f"synthetic,99,{y:.8f},{u},17,42,9,9,9,9,9,9,{k},1,{int(filled and q==0)}\n")
            z.writestr(name,s.getvalue())
            a=z.getinfo(name);manifest.append({"path":name,"split":"train" if name in train_names else "test",
                "bytes":a.file_size,"compressed_bytes":a.compress_size,"crc32":f"{a.CRC:08x}"})
    return {"members":manifest}

def causal_prefix_check(binary,out):
    # Tiny live prefix: future label at k5 differs but k0..4 exactly same inputs.
    # k4 missing causes no direct label maturity; startup no-anchor remains prior.
    rows=[(-1,10),(-1,30),(80,15),(90,20),(-1,30),(99,40)]
    parents=bytes(320)
    a=m.Actor(binary,"test",out/"prefix-a.stderr");b=m.Actor(binary,"test",out/"prefix-b.stderr")
    try:
        for x in (a,b):assert x.call(b"B"+parents,1)==b"\1"
        for k,(q,u) in enumerate(rows):
            r=a.call(m.ROW.pack(b"Y",q,u),116)
            rr=b.call(m.ROW.pack(b"Y",q if k<5 else 150,u),116)
            ar=m.REPLY.unpack(r);br=m.REPLY.unpack(rr)
            if k<5:assert r==rr
            else:assert r!=rr and ar[-2]&16 and br[-2]&16
            if k<2:
                assert ar[:14]==(127.5,)*14 and ar[-2]&4
            if k<5:assert not ar[-2]&16 # k2/3 no warm origin; k4 label missing
    finally:a.abort();b.abort()
    # Independent exact recipe: h2 residual zero despite sufficient-stat updates.
    c=m.Actor(binary,"test",out/"zero-change.stderr")
    try:
        assert c.call(b"B"+parents,1)==b"\1"
        for k in range(5):
            r=m.REPLY.unpack(c.call(m.ROW.pack(b"Y",0,0.),116))
        assert r[-2]&16 and r[-2]&32 and r[-1]==0 # all weight/m states zero
    finally:c.abort()
    # Out of range source must fail, not impute impossible accepted y.
    d=m.Actor(binary,"test",out/"invalid.stderr")
    try:
        assert d.call(b"B"+parents,1)==b"\1"
        try:d.call(m.ROW.pack(b"Y",256,0.),116)
        except ValueError:pass
        else:raise AssertionError("invalid q accepted")
        assert d.p.wait(timeout=5)!=0
    finally:d.abort()

def numeric_reference(binary,out):
    # Independent direct normal equations (different algorithm from covariance RLS).
    # Synthetic short stream, different missingness, raw base exceeds clip.
    seq=[(-1,1),(-1,4),(40,30),(100,50),(-1,60),(80,100),(190,0),(220,27),(125,48),
         (70,13),(71,90),(-1,100),(210,87),(0,3),(5,0),(10,100)]
    fa=np.linspace(-.09,.21,16);fb=fa*.7
    aa=np.array([.04,.85,-.03,.22]);ab=aa*.8
    parents=np.r_[fb,ab,fa,aa].astype("<f8").tobytes()
    a=m.Actor(binary,"test",out/"numeric.stderr")
    dims=(16,18,18,4,4)
    gs=[np.eye(n)*.01 for n in dims];bs=[np.zeros(n) for n in dims]
    ws=[np.zeros(n) for n in dims];nl=np.zeros(18);mf=ms=0.
    last=[];qhist=[];uhist=[];proxies=[];pending={};maxerr=0.
    def add(i,x,y,ew=False):
        if ew:
            gs[i]=.995*gs[i]+.005*.01*np.eye(dims[i]);bs[i]*=.995
        gs[i]+=np.outer(x,x);bs[i]+=x*y;ws[i]=np.linalg.solve(gs[i],bs[i])
    def direct(x,w):return float(np.clip(x@w,0,1))
    def recur(w):
        one=direct(np.array([1,proxies[-1],proxies[-2],uhist[-2]]),w)
        return direct(np.array([1,one,proxies[-1],uhist[-1]]),w)
    try:
        assert a.call(b"B"+parents,1)==b"\1"
        for k,(q,u) in enumerate(seq):
            if k-2 in pending and q>=0:
                f,g,anc,b=pending[k-2];d=q/255.-anc-fa@f;e=q/255.-b
                mf=15/16*mf+e/16;ms=127/128*ms+e/128
                nl=np.clip(nl+.125*(d-nl@g)*g/(1e-6+g@g),-1,1)
                add(0,f,d);add(1,g,d);add(2,g,d,True)
            qhist.append(q);uhist.append(u/100.)
            if q>=0:last.append((k,q/255.))
            proxies.append(last[-1][1] if last else .5)
            if k>=2 and min(qhist[-3:])>=0:
                x=np.array([1,proxies[-2],proxies[-3],uhist[-3]])
                d=q/255.-aa@x;add(3,x,d);add(4,x,d,True)
            ref=np.full(14,.5)
            if k>=2 and last:
                h0,h1,h2=proxies[-1],proxies[-2],proxies[-3]
                age=k-last[-1][0]
                s=(last[-1][1]-last[-2][1])/(last[-1][0]-last[-2][0]) if len(last)>=2 else 0.
                f=np.array([1,h0,h1,h2,*uhist[-3:][::-1],*[float(x<0) for x in qhist[-3:][::-1]],
                  min(age,32)/32.,np.sqrt(h0),float(u==100),float(u==0),h0-h1,s])
                g=np.r_[f,mf,ms];base=h0+fa@f;b=np.clip(base,0,1)
                ref=np.clip([h0,h0+s*(age+2),h0+fb@f,b,base+ws[0]@f,base+ws[1]@g,base+ws[2]@g,
                     b+mf,b+ms,recur(ab),recur(aa),recur(aa+ws[3]),recur(aa+ws[4]),base+nl@g],0,1)
                pending[k]=(f,g,h0,b)
            actual=np.array(m.REPLY.unpack(a.call(m.ROW.pack(b"Y",q,u),116))[:14])
            maxerr=max(maxerr,float(np.max(np.abs(actual-ref*255))))
        assert maxerr<=1e-8,maxerr
    finally:a.abort()
    return maxerr

def main(binary,out,full):
    out.mkdir()
    causal_prefix_check(binary,out)
    numeric_maxerr=numeric_reference(binary,out)
    # Option --full is a single synthetic load at all formal row counts.
    # Small mode still uses true per-run full N and fixed protocol.
    tn=[f"Artificial/train{i:02}.csv" for i in range(15 if full else 7)]
    sn=[f"Artificial/heldout{i:02}.csv" for i in range(8 if full else 1)]
    archive=out/"artificial.zip";manifest=synthetic_zip(archive,tn,sn)
    tr=out/"synthetic-train";tr.mkdir();te=out/"synthetic-test";te.mkdir()
    original_train=m.TRAIN; m.TRAIN=tn
    start=time.monotonic()
    with zipfile.ZipFile(archive) as z:
        if full:
            r=m.train(z,manifest,binary,tr)
            parents=(tr/"parents.bin").read_bytes()
        else:
            # For full native snapshot/custody path, full mode is required;
            # a single synthetic run can be directly evaluated with generic parent.
            parents=bytes(320)
    train_seconds=time.monotonic()-start
    m.TRAIN=original_train
    start=time.monotonic();stats=[]
    with zipfile.ZipFile(archive) as z:
        members={v["path"]:v for v in manifest["members"]}
        for i,name in enumerate(sn):
            st,pid=m.test_stream(binary,te,i,m.legal_rows(z,name,members[name],score=True),parents)
            stats.append({"ipc_sent":st["ipc_sent"],"ipc_received":st["ipc_received"],"size":st["state_sizes"],"n":st["target_valid"]})
    print(json.dumps({"synthetic_only":True,"numeric_reference_maxerr_ADC":numeric_maxerr,"train_runs":len(tn) if full else 0,"test_runs":len(sn),
          "train_seconds":train_seconds,"test_seconds":time.monotonic()-start,"stats":stats},indent=2))

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]),len(sys.argv)>3 and sys.argv[3]=="--full")
