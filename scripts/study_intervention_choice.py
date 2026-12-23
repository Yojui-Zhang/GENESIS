"""L03: signed causal intervention audit using actually committed native sibling worlds."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from math import copysign, floor
from pathlib import Path
import json
import os
import resource
import struct
import subprocess
import sys
import zlib
from .study_skill_recall import source, SOURCE_SHA
from .study_online_forecast import SEEDS
from .study_genesis_gain import newconf, yes
from .study_genesis_bridge import readonly, physical

F=(-80,-40,0,40,80); NAMES=('nl','rls','law','init','direction','secant')
GOALS=((1560,1),(1593,2),(1599,3),(1600,3),(1601,3),(1607,2),(1640,1))
A=(60,-80,100);EPS=1e-9
def close(a,b):return abs(a-b)<=1e-9
def sha(b):return sha256(b).hexdigest()
def H(*seq):return sha(b''.join(struct.pack('>I',len(v))+v for v in seq)).encode()
def s32(i):return struct.pack('>i',i)
def compact(p):return json.dumps(p,separators=(',',':'),sort_keys=True,allow_nan=False)
def wire(t,mm):return struct.pack('>4i',t,t+1,mm,0)
def rawmm(x,c):return floor(1000*abs(c['beacon_x_m']-x)+.5)
def best(pred,g,ix):
    v=min(abs(pred[j]-g) for j in ix)
    return min((j for j in ix if abs(pred[j]-g)<=v+EPS),key=lambda j:(abs(F[j]),F[j]))
def otp(dat,base,n):
    return (int.from_bytes(dat,'little')^int.from_bytes(base[:n],'little')).to_bytes(n,'little')
def pack(folder,arc,note,key,raw,base=b''):
    # Losslessly encode each true SQLite specimen against the closed physical parent;
    # original size is carried in the index (parent and children need not have the same length).
    n=len(raw);yes(0<n<=32*4096 and raw.startswith(b'SQLite format 3\0'),'DB size/type')
    compressed=zlib.compress(otp(raw,base,n),1);i,off=arc
    if off+len(compressed)>900000:i+=1;off=0
    yes(i<24 and len(compressed)<900000,'archive exhaustion')
    path=folder/f'worlds-{i:02}.zlibpack'
    with path.open('ab') as f:yes(f.write(compressed)==len(compressed),'archive incomplete')
    with path.open('rb') as f:
        f.seek(off);restored=otp(zlib.decompress(f.read(len(compressed))),base,n)
    yes(restored==raw,'lossless physical DB restoration');digest=sha(raw)
    note.write(compact([key,i,off,len(compressed),n,digest])+'\n');arc[:]=[i,off+len(compressed)];return restored

def check_prefix(db,c,m,actor_hash):
    with closing(readonly(db)) as d:
        ev=list(d.execute('SELECT * FROM events ORDER BY revision'))
        history=list(d.execute('SELECT * FROM l3_history ORDER BY t'))
        de=list(d.execute('SELECT * FROM l3_choice ORDER BY method,gid'))
        material=d.execute("SELECT v FROM meta WHERE k='initial'").fetchone()[0]
    yes(len(ev)==12 and len(history)==5,'prefix length');x,v=c['x_m'],c['v_m_s'];mass=c['mass_kg']
    rr=[];h=bytes(90);scope=H(b'I1L03.action.v1',material,actor_hash.encode());leg=[]
    for t,row in enumerate(ev):
        if t:
            prev=t-1;k=prev//2
            f=m[k] if prev%2 else m[k-1]//2 if k else 0
            yes((row[0],row[1],row[2],row[6])==(t+1,t,t,f),'timeline')
            if prev%2:
                tag,head,cap,stamp=history[k];ww=wire(2*k,rr[k]);ee=bytearray(h);ee[18*k:18*k+18]=ww+struct.pack('>h',f);h=bytes(ee)
                yes((tag,head,cap,stamp)==(prev,ev[prev][11],h,H(scope,ev[prev][11],h)) and
                    row[8:10]==(ww.hex().encode(),s32(f).hex().encode()),'private/source/physical action coupling')
                leg.append((ww+struct.pack('>h',f)).hex())
            else:yes(row[8:10]==(b'',b''),'privileged external input seen')
            x+=.5*v+.125*(f/1000)/mass;v+=.5*(f/1000)/mass
        xx,vv,mm=physical(row);yes(max(abs(xx-x),abs(vv-v))<1e-10 and mm==mass,'prefix SI')
        if t%2==0:rr.append(rawmm(x,c))
    yes(abs(x)<1e-10 and abs(v)<1e-10 and len(rr)==6,'physical parent did not return to rest')
    return ev,history,de,rr,h,scope,leg

def ref(me,ww,rr,m):
    dr=rr[-1]-rr[-2];u1,u2=m[-1],m[-2]
    s=next(((rr[k+1]-rr[k])/u for k,u in enumerate(m) if u),0.)
    if me==4:s=copysign(1,s)/(8*1.2) if s else 0.
    if me<=1:return [rr[-1]+ww[0]*dr+ww[1]*u2+ww[2]*u1+ww[3]*f for f in F]
    if me==2:return [rr[-1]+dr+ww[0]*(3*u1+f)/8+ww[1]*(u2+3*u1)/8 for f in F]
    if me==3:return [rr[-1]+dr]*5
    return [rr[-1]+s*f for f in F]
def check_terminal(db,ev,c,f,policy,expect):
    with closing(readonly(db)) as d:rows=list(d.execute('SELECT * FROM events ORDER BY revision'))
    yes(len(rows)==13 and rows[:12]==ev,'different counterfactual prefix')
    end=rows[-1];prev=rows[-2];x,v,m=physical(prev);xx,vv,m2=physical(end);fn=f/1000
    yes((end[0],end[1],end[2],end[6],end[7])==(13,12,12,f,prev[7]+abs(f)) and
        max(abs(xx-x-.5*v-.125*fn/m),abs(vv-v-.5*fn/m),abs(m-m2))<1e-10,'bad actual terminal SI')
    op=json.loads(end[4]);yes(op['mode']==('policy' if policy else 'control') and op['principal']==('actor' if policy else 'test'),'wrong branch authority')
    if policy:
        yes(op['i2_intent']['phase']=='use_sealed' and [op['i2_intent'][k] for k in ('method','gid','menu')]==list(expect)
            and end[8:10]==(wire(10,rawmm(x,c)).hex().encode(),s32(f).hex().encode()),'actor did not commit its real decision')
    else:yes(op['force_mN']==f and end[8:10]==(b'',b''),'intervention controls leaked')
    return [1000*abs(c['beacon_x_m']-xx),rawmm(xx,c),abs(.5*fn),fn*(xx-x),xx,vv]
def episode(bin,out,seq,seed,mass,side,a,weights,goals,note,arc,ids,actorhash):
    folder=out/'current';folder.mkdir();m=[a,-a,-a,a,0];c=newconf(mass,side,0,());c['beacon_x_m']=1.6*side
    ws=[weights['nl'],weights['rls'],weights['law'],[1.,0.,0.,0.],[0.]*4,[0.]*4]
    req=dict(config=c,motor=m,goals=goals,weights=ws)
    p=subprocess.run([str(bin/'world'),str(folder),str(bin/'actor')],input=compact(req).encode(),capture_output=True,timeout=12)
    yes(p.returncode==0,f'world {seq} {p.returncode}: {p.stderr.decode()}');e=json.loads(p.stdout)
    pp=[e['writer_pid'],e['actor_pid']];yes(len(set(pp))==2 and not set(pp)&ids,'PID reuse');ids.update(pp)
    nsel=6*sum(int(bool(mask&1))+int(bool(mask&2)) for _,mask in goals)
    yes([e[k] for k in ('prefix','choices','barriers','actual','offline')]==[5,6*len(goals),nsel,nsel,5],'early-exit barrier, action or count')
    path=folder/'parent.sqlite';ev,history,de,rr,own,scope,leg=check_prefix(path,c,m,actorhash)
    yes(len(de)==6*len(goals),'missing frozen decisions')
    base=pack(out,arc,note,[seq,'parent'],path.read_bytes());raw_go=wire(10,rr[-1]);terms=[];native={}
    for j,f in enumerate(F):
        db=folder/f'c{f}.sqlite';z=check_terminal(db,ev,c,f,False,())
        yes(close(z[0],1600-side*f/(8*mass)),'independent analytic comparator');terms.append(z)
        pack(out,arc,note,[seq,db.stem],db.read_bytes(),base);db.unlink()
    tr=[q[0] for q in terms];roundtr=[q[1] for q in terms];signed=tr[4]-tr[0]
    report={};signs={};lawful=[]
    for me,name in enumerate(NAMES):
        answers=[];common=None;rule=ref(me,ws[me],rr,m);same=[]
        for gi,(g,mask) in enumerate(goals):
            r=de[me*len(goals)+gi];frame=b'D'+bytes((me,))+struct.pack('>h4d',g,*ws[me])+own+raw_go
            yes((r[0],r[1],r[2],r[3])==(me,gi,ev[-1][11],frame) and
                r[5]==H(scope,ev[-1][11],s32(me),s32(gi),frame,r[4]),'scope/selection receipt')
            y=list(struct.unpack('>5d',r[4][:40]));ff=struct.unpack('>2h',r[4][40:])
            yes(all(close(v,b) for v,b in zip(y,rule)) and
                tuple(F[best(y,g,ix)] for ix in [(0,4),range(5)])==ff,'independent learned candidate/selection')
            if common is None:common=y
            yes(common==y,'goal changed pre-action effect predictions');same.append(sha(frame+r[4]))
            for menu,ix in enumerate(((0,4),tuple(range(5)))):
                if not mask&(1<<menu):continue
                f=ff[menu];db=folder/f's{me}_{gi}_{menu}.sqlite'
                z=check_terminal(db,ev,c,f,True,(me,gi,menu));yes(all(close(v,b) for v,b in zip(z,terms[F.index(f)])),'not the committed do(f) outcome')
                with closing(readonly(db)) as ds:
                    cp=ds.execute('SELECT frame,reply,tag FROM l3_choice WHERE method=? AND gid=?',(me,gi)).fetchone()
                    yes(cp==(r[3],r[4],r[5]) and not list(ds.execute("PRAGMA foreign_key_check")),'missing durable selection in true world')
                errors={F[j]:abs(tr[j]-g) for j in ix};mini=min(errors.values());other=sorted(errors.values())
                realbest=[v for v,e0 in errors.items() if e0-mini<=EPS]
                quant={F[j]:abs(roundtr[j]-g) for j in ix};qb=[v for v,ee in quant.items() if ee==min(quant.values())]
                answers.append([g,menu,f,realbest,round(errors[f],8),round(max(0.,errors[f]-mini),8),
                    round(other[1]-other[0],8),qb,round(z[2],8),round(z[3],10)])
                pack(out,arc,note,[seq,db.stem],db.read_bytes(),base);db.unlink()
        contrast=common[4]-common[0];signs[name]=[round(contrast,8),round(signed,8),int(contrast*signed>EPS)]
        report[name]=dict(predicted_mm=[round(v,8) for v in common],contrast_error_mm=round(abs(contrast-signed),8),decisions=answers)
        lawful.append(same)
    note.write(compact([seq,'processes',pp])+'\n');path.unlink();yes(not list(folder.iterdir()),'unexpected loose database');folder.rmdir()
    return dict(source=seed,mass=mass,side=side,excited=bool(a),own_motor_mN=m,local_mm=rr,
        true_leaves=[[round(float(v),10) for v in t] for t in terms],effect=signs,arms=report),lawful
def aggregate(rows):
    groups={'all':rows,'positive':[],'mirror':[],'zero_history':[]}
    for r in rows:groups['zero_history' if not r['excited'] else 'positive' if r['side']==1 else 'mirror'].append(r)
    out={}
    for label,rs in groups.items():
        if not rs:continue
        per={}
        for name in NAMES:
            data=defaultdict(list)
            for r in rs:
                for d in r['arms'][name]['decisions']:
                    g,menu=d[:2];data['pair_all' if menu==0 else 'five_all'].append(d)
                    tag='far' if abs(g-1600)>=20 else 'amplitude' if abs(g-1600)>=5 else 'near' if g!=1600 else 'center'
                    data[('pair_' if menu==0 else 'five_')+tag].append(d)
            metrics={}
            for key,dd in data.items():
                n=len(dd);metrics[key]=dict(n=n,optimal=sum(d[2] in d[3] for d in dd),
                    unique=sum(len(d[3])==1 for d in dd),quantized_optimal=sum(d[2] in d[7] for d in dd),
                    error_mm=round(sum(d[4] for d in dd)/n,8),regret_mm=round(sum(d[5] for d in dd)/n,8),
                    worst_regret_mm=max(d[5] for d in dd),total_abs_impulse_Ns=round(sum(d[8] for d in dd),8),
                    total_work_J=round(sum(d[9] for d in dd),10))
            per[name]=dict(sign_correct=sum(r['effect'][name][2] for r in rs),physical_parents=len(rs),
                mean_contrast_error_mm=round(sum(r['arms'][name]['contrast_error_mm'] for r in rs)/len(rs),8),groups=metrics)
        out[label]=per
    return out
def run(out,bin,design=None,goals=GOALS):
    f,h=resource.getrlimit(resource.RLIMIT_FSIZE);yes(0<f<=h<=1048576,'hard per-file cap');out.mkdir(mode=0o700,exist_ok=False)
    w=source();spec=design if design is not None else [(s,m,si,A[j] if m!=1.2 else 0) for j,s in enumerate(SEEDS) for m in (.91,1.47,1.2) for si in (1,-1)]
    actorhash=sha((bin/'actor').read_bytes());rows=[];arc=[0,0];ids=set();fingers={}
    with (out/'private-index.jsonl').open('x') as note:
        for i,(s,m,si,a) in enumerate(spec):
            r,hist=episode(bin,out,i,s,m,si,a,w[s],goals,note,arc,ids,actorhash);rows.append(r);fingers[s,m,si]=hist
    eq=0
    if design is None:
        for s in SEEDS:
            h1,h2=(fingers[s,1.2,si] for si in (1,-1))
            yes(h1==h2,'unexcited mirror classified secretly');eq+=sum(len(h) for h in h1)
    score=aggregate(rows);gates={}
    if design is None:
        d=score['positive'];best0=min(z['groups']['five_amplitude']['regret_mm'] for z in d.values());init=d['init']['groups']['five_amplitude']['regret_mm']
        for n in ('nl','rls','law'):
            x=d[n];z=x['groups']['five_amplitude'];dif=init-z['regret_mm']
            other=min(v['groups']['five_amplitude']['regret_mm'] for k,v in d.items() if k!=n)
            cond=[z['optimal']>=10,dif>=2,z['regret_mm']<=other+1,x['sign_correct']>=5,x['groups']['pair_far']['optimal']>=10]
            gates[n]=dict(all=all(cond),components=cond,improvement_over_init_mm=round(dif,8),
                regret_minus_best_other_mm=round(z['regret_mm']-other,8),method_advantage=all(cond) and z['regret_mm']<other-1)
        yes(best0>=0 and eq==126,'root mirror instrumentation')
    return dict(schema='I1L03.v1',source_sha=SOURCE_SHA,forces_mN=F,goals_and_funded_mask=goals,
        row_layout=['goal_mm','menu_0_pair_1_five','selected_mN','true_best_mN','actual_error_mm','regret_mm','second_minus_first_mm',
                    'rounded_ruler_best_mN','absolute_impulse_Ns','work_J'],leaf_layout=['true_range_mm','ruler_mm','absolute_impulse_Ns','work_J','x_m','v_m_s'],
        parents=len(rows),process_count=len(ids),funded_selections=sum(len(a['decisions']) for row in rows for a in row['arms'].values()),
        sealed_goal_methods=len(rows)*6*len(goals),counterfactuals=len(rows)*5,equal_mirror_goal_method=eq,gate=gates,score=score,episodes=rows)
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('BIN NEW_CUSTODY')
    print(compact(run(Path(sys.argv[2]),Path(sys.argv[1]))))
