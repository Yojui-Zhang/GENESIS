"""E04: externally sealed prequential prediction; no forecast changes the action curriculum."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from math import floor,isfinite
from pathlib import Path
import json
import random
import resource
import sqlite3
import struct
import subprocess
import sys
import zlib
from .study_genesis_bridge import physical, readonly
from .study_genesis_gain import newconf,yes

SEEDS=(5101,6203,7307); CASES=('same','light','heavy','mirror','reverse','mask','noiseA','noiseB')
def init(k):return [1.,0.,0.,0.] if k in (0,1) else [0.,0.,0.,0.]
def arm(n,k,learn,w=None):return dict(name=n,kind=k,learn=learn,w=init(k) if w is None else w)
def armset(mode,w=None,changed=None):
    if mode=='train':return [arm('nl',0,True),arm('rls',1,True),arm('law',2,True),arm('last',3,False),arm('diff',4,False),arm('frozen0',0,False)]
    if mode=='forget':
        return [arm(base+'_'+suffix,k,False,src[base]) for base,k in [('nl',0),('rls',1),('law',2)]
                for suffix,src in [('trained',w),('after_reverse',changed)]]+[arm('last',3,False),arm('diff',4,False)]
    return [arm(base+'_'+suffix,k,learn,src) for base,k in [('nl',0),('rls',1),('law',2)]
            for suffix,learn,src in [('frozen',False,w[base]),('warm',True,w[base]),('cold',True,None)]]+[arm('last',3,False),arm('diff',4,False),arm('frozen0',0,False)]
def setup(seed,case):
    rng=random.Random(seed+(0 if case=='train' else 30011 if case=='forget' else 10009));motor=[]
    for _ in range(5):
        a=rng.choice((-80,-60,-40,40,60,80));motor.extend((a,-2*a,a))
    m=.82 if case=='light' else 1.68 if case=='heavy' else 1.2
    side=-1 if case=='mirror' else 1
    c=newconf(m,side,0,());c['beacon_x_m']=1.6*side
    noise=random.Random(seed+20011);contacts=[]
    for k,prev in enumerate([0]+motor):
        b=prev//2
        if case=='reverse' and k>=7:b=-b
        if case.startswith('noise'):
            b=noise.choice((-16,16))
            if k==6:b=16 if case=='noiseA' else -16
        contacts.append(b)
    return c,motor,contacts,([3,9] if case=='mask' else [])
def doubles(cap,i,n):return list(struct.unpack_from('>'+str(n)+'d',cap,i))
def ir(cap,i):return struct.unpack_from('>h',cap,i)[0]
def near(a,b):return abs(a-b)<=1e-8*max(1.,abs(a),abs(b))
def verify_update(old,new,kind,learn,motor,mm,k):
    w=doubles(old,0,4);P=[doubles(old,32+i*32,4) for i in range(4)]
    x=doubles(old,160,4);oldw=w.copy();d=2 if kind==2 else 4;last=ir(old,200);u1,u2=ir(old,202),ir(old,204)
    label=bool(mm>=0 and old[208]&1);upd=label and learn and bool(old[208]&2) and kind<=2
    if upd:
        eps=(mm-doubles(old,192,1)[0])/160
        if kind==0:
            gain=[.55*a/(.05+sum(b*b for b in x)) for a in x]
        else:
            px=[sum(P[i][j]*x[j] for j in range(d)) for i in range(d)]
            den=1+sum(a*b for a,b in zip(px,x[:d]))
            gain=[a/den for a in px]
            P=[[v-(gain[i]*px[j] if i<d and j<d else 0) for j,v in enumerate(rr)] for i,rr in enumerate(P)]
        for i in range(d):w[i]+=eps*gain[i]
    delta=mm-last if mm>=0 and last>=0 else 0
    xx=[delta/160,u2/160,u1/160,motor/160] if kind!=2 else [(3*u1+motor)/1280,(u2+3*u1)/1280,0,0]
    avail=mm>=0 and k<15;complete=avail and last>=0
    pred=mm+(delta if kind in (2,4) else 0)+(160*sum(a*b for a,b in zip(xx,w)) if kind<=2 else 0) if avail else 0
    yes(all(near(a,b) for i in range(4) for a,b in zip(P[i],doubles(new,32+i*32,4))) and
        all(near(a,b) for a,b in zip(w,doubles(new,0,4))) and all(near(a,b) for a,b in zip(xx,doubles(new,160,4))) and
        near(pred,doubles(new,192,1)[0]) and (ir(new,200),ir(new,202),ir(new,204))==(mm,motor,u1) and
        (new[208],new[209],new[210],new[212])==(int(avail)+2*complete,k+1,old[210]+upd,old[212]+label),'independent legal update/prediction')
    yes(new[211]-old[211]==int(new[:32]!=old[:32]),'weight change receipt')
    if not upd:yes(new[:160]==old[:160],'parameters learned without a legal label')
def physics(c,rows,motor,bg):
    x,v,m=c['x_m'],c['v_m_s'],c['mass_kg'];labs=[];continuous=[];err=0.;priv_error=0.;crossed=False
    for t,r in enumerate(rows):
        if t:
            prev=t-1;f=bg[prev//2] if prev%2==0 else motor[prev//2]
            yes(r[6]==f,'unexpected physical intervention');x+=.5*v+.125*(f/1000)/m;v+=.5*(f/1000)/m
        xx,vv,mm=physical(r);err=max(err,abs(x-xx),abs(v-vv));yes(err<=1e-12 and mm==m,'true SI')
        if t%2==0:
            dist=abs(c['beacon_x_m']-xx)*1000;crossed|=(c['beacon_x_m']-xx)*c['beacon_x_m']<=0
            continuous.append(dist);labs.append(-1 if dist>3000 else floor(dist+.5))
            if t<30:
                k=t//2
                # Privileged state-and-force score only, AFTER the actual physical trajectory has closed.
                xr=xx+vv+(.375*bg[k]+.125*motor[k])/(1000*m)
                xnext=physical(rows[t+2])[0];priv_error=max(priv_error,abs(xr-xnext))
    return labs,continuous,err,priv_error,crossed
def metric(pred,labs,sel):
    errors=[];valid=[]
    for k in sel:
        score=80 if pred[k] is None or labs[k+1]<0 else abs(pred[k]-labs[k+1]);errors.append(score)
        if pred[k] is not None and labs[k+1]>=0:valid.append(score)
    return dict(n=len(errors),answered=len(valid),mae=round(sum(errors)/len(errors),7),
                mse=round(sum(z*z for z in errors)/len(errors),7),
                answered_mae=round(sum(valid)/len(valid),7) if valid else None)
def episode(folder,bin,req,seed,name,pids,test,arc):
    db=folder/'current.sqlite'
    p=subprocess.run([str(bin/'world'),str(db),str(bin/'actor')],input=json.dumps(req).encode(),capture_output=True,timeout=12)
    yes(p.returncode==0,f'{seed}/{name} native: {p.returncode} {p.stderr.decode()}')
    res=json.loads(p.stdout);ids=[res['writer']]+res['pids']
    yes(len(ids)==len(set(ids))==len(req['arms'])+1 and not set(ids)&pids,'predictor custody');pids.update(ids)
    with closing(readonly(db)) as d:
        ev=list(d.execute('SELECT * FROM events ORDER BY revision'))
        seals=list(d.execute('SELECT * FROM e04_seals ORDER BY arm,rev'))
    yes(len(ev)==32 and res['barriers']==15 and len(seals)==17*len(req['arms']),'closed before future witness')
    labs,continuous,si,oracle,cross=physics(req['config'],ev,req['motor'],req['contact'])
    raw=[-1 if k in req['masked'] else i for k,i in enumerate(labs)];yes(raw==res['raw_mm'],'legal view')
    ret={};lineage={};checkpoints={};finger={}
    for ai,s in enumerate(req['arms']):
        n=s['name'];rr=seals[ai*17:(ai+1)*17];first=rr[0];old=first[8];tag=first[10]
        yes(first[0]==1 and first[1]==ai and doubles(old,0,4)==s['w'] and ir(old,200)==-1 and old[208:213]==bytes(5),'transfer more than weights or wrong initialization')
        p0=doubles(old,32,16)
        yes(p0==[4. if i//4==i%4 and ((s['kind']==1) or (s['kind']==2 and i//4<2)) else 0. for i in range(16)],'curvature leaked into new body')
        pred=[];versions=[];weights_trace=[];frames=[]
        for k,row in enumerate(rr[1:]):
            rev,slot,owner,physical_hash,prior,wire,motor,framehash,new,wtag,nt=row
            yes((rev,slot)==(2*k+2,ai) and prior==tag and physical_hash==ev[2*k+1][11] and
                struct.unpack('>iiii',wire)==(2*k,2*k+1,raw[k],0) and motor==(req['motor'][k] if k<15 else 0),'parent/phase mismatch')
            frame=bytes([s['kind'],int(s['learn'])])+struct.pack('>h',motor)+old+wire
            yes(sha256(frame).hexdigest().encode()==framehash and sha256(new[:32]).hexdigest().encode()==wtag,'wrong method input or weights')
            verify_update(old,new,s['kind'],s['learn'],motor,raw[k],k)
            predk=doubles(new,192,1)[0] if new[208]&1 else None
            native=res['traces'][n][k]
            yes((native[0]==predk or (predk is not None and near(native[0],predk))) and native[1:]==[new[210],new[211],new[212],new[208]],'unmatched locked forecast')
            if k<15:pred.append(predk);versions.append(new[210]);weights_trace.append(wtag.decode()[:12])
            frames.append((framehash,sha256(new).digest()));old=new;tag=nt
        checkpoints[n]=doubles(old,0,4);finger[n]=tuple(frames)
        score={label:metric(pred,labs,steps) for label,steps in [('all',range(15)),('early',range(5)),('late',range(10,15))]}
        if name=='reverse':score.update(before=metric(pred,labs,range(7)),after=metric(pred,labs,range(7,15)))
        ret[n]=dict(scores=score,pred_mm=[round(z,7) if z is not None else None for z in pred],versions=versions,
            final_updates=old[210],actual_weight_changes=old[211],received_target_labels=old[212],eligible_slots=sum(raw[k]>=0 and raw[k-1]>=0 and raw[k-2]>=0 for k in range(2,16)),
            init_w=s['w'],final_w=checkpoints[n],sealed_weight_digest_prefix=weights_trace)
        lineage[n]=sha256(rr[0][8][:32]).hexdigest()
    if 'frozen0' in ret:yes(ret['frozen0']['pred_mm']==ret['diff']['pred_mm'],'untrained and no-update did not match')
    total=dict(seed=seed,case=name,mass=req['config']['mass_kg'],beacon_side=1 if req['config']['beacon_x_m']>0 else -1,
        motor_mN=req['motor'],environment_test_mN=req['contact'],legal_raw_mm=raw,audit_target_mm=labs[1:],audit_continuous_next_range_mm=[round(z,8) for z in continuous[1:]],
        target_only_offline=sum(i<0 for i in raw[1:]),late_labels_excluded=['r32'],crossed_reference=cross,
        SI_error_m=si,privileged_hidden_state_physics_error_m=oracle,arms=ret)
    rawdb=db.read_bytes();zipdb=zlib.compress(rawdb);i,off=arc
    if off+len(zipdb)>900000:i+=1;off=0
    yes(i<24 and len(zipdb)<900000,'private retention quota');part=folder/f'worlds-{i:02}.zlibpack'
    with part.open('ab') as f:yes(f.write(zipdb)==len(zipdb),'archive failed')
    with part.open('rb') as f:f.seek(off);yes(zlib.decompress(f.read(len(zipdb)))==rawdb,'lost original')
    test.write(json.dumps([seed,name,ids,i,off,len(zipdb),sha256(rawdb).hexdigest(),lineage],separators=(',',':'))+'\n')
    arc[:]=[i,off+len(zipdb)];db.unlink();return total,checkpoints,finger
def launch(out,bin,seeds,cases=CASES,formal=True):
    f,h=resource.getrlimit(resource.RLIMIT_FSIZE);yes(0<f<=h<=1048576,'bounded files')
    out.mkdir(mode=0o700,exist_ok=False);rows=[];ids=set();arc=[0,0];pairs=[]
    with (out/'private-index.jsonl').open('x') as note:
        for seed in seeds:
            weights=None;rev=None;twins={}
            for case in ('train',)+tuple(cases)+('forget',):
                c,u,b,m=setup(seed,case);arms=armset(case,weights,rev)
                req=dict(config=c,motor=u,contact=b,masked=m,arms=arms)
                row,ww,history=episode(out,bin,req,seed,case,ids,note,arc);rows.append(row)
                if case=='train':weights=ww
                if case=='reverse':rev={n:ww[n+'_warm'] for n in ('nl','rls','law')}
                if case.startswith('noise'):twins[case]=row,history
            if twins:
                aa,ah=twins['noiseA'];bb,bh=twins['noiseB']
                yes(aa['legal_raw_mm'][:7]==bb['legal_raw_mm'][:7] and aa['motor_mN']==bb['motor_mN'] and
                   all(ah[n][:7]==bh[n][:7] for n in ah),'hidden future changed private prefix forecasts')
                a,b=aa['audit_target_mm'][6],bb['audit_target_mm'][6]
                yes(a!=b,'irreducible future test did not separate');pairs.append(dict(seed=seed,twin_target_mm=[a,b],
                    guaranteed_pair_mean_absolute_lower_bound_mm=abs(a-b)/2,identical_through_forecast_ordinal=6))
    formal_stats={}
    if formal:
        def rs(case):return [z['arms'] for z in rows if z['case']==case]
        def value(a,n,win='all'):return a[n]['scores'][win]['mae']
        a=rs('train');benefits=[value(z,'diff','late')-value(z,'nl','late') for z in a]
        hits=sum((value(z,'nl','late')<=.85*value(z,'diff','late') and value(z,'diff','late')>0) for z in a)
        transfer={};adv={}
        for c in ('same','light','heavy'):
            t=rs(c);transfer[c]=sum(value(z,'diff')-value(z,'nl_frozen') for z in t)/len(t)
            adv[c]=min(sum(value(z,n) for z in t) for n in ('rls_frozen','law_frozen'))/len(t)-sum(value(z,'nl_frozen') for z in t)/len(t)
        forget={}
        for n in ('nl','rls','law'):
            fo=[value(z,n+'_after_reverse')-value(z,n+'_trained') for z in rs('forget')]
            forget[n]={'delta_by_train_seed_mm':fo,'worsened':sum(x>1e-7 for x in fo)}
        formal_stats=dict(adaptation_abslift_mm_each=benefits,seeds_with_15pct_late=hits,adaptation_gate=hits>=2 and sum(benefits)/3>=2,
            frozen_transfer_lift_vs_untrained=transfer,transfer_gate=min(transfer.values())>=2,
            frozen_method_lift_vs_strong=adv,method_gate=min(adv.values())>=2,forgetting=forget)
        yes(len(rows)==30 and len(pairs)==3,'register denominator')
    return dict(schema='I1_L01_PREQUENTIAL_V1',episodes=rows,twins=pairs,gates=formal_stats,unique_PIDs=len(ids),
        physical_worlds=len(rows),cross_process_capsule_bytes_per_predictor=214,private_frame_bytes=234,per_reply_bytes=214,
        conservative_live_fixture_upper_MiB=29,closed_archives=arc[0]+1)
if __name__=='__main__':
    b,o=map(lambda p:Path(p).resolve(),sys.argv[1:]);r=launch(o,b,SEEDS);s=json.dumps(r,separators=(',',':'),sort_keys=True,allow_nan=False)
    yes(len(s.encode())<=1048576,'public report cap');print(s)
