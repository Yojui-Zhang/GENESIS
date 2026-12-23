"""I2-E02 independent physical/packet custody and endpoint scoring. Only the native writer acts."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from itertools import combinations
import json
from math import floor
from pathlib import Path
import resource
import sqlite3
import struct
import subprocess
import sys
import zlib
from .study_genesis_bridge import clone, config, physical, readonly

G=(-2000,2000); GRID=tuple(range(G[0],G[1]+1,50)); GOALS=(1439,1463,1500,1537,1561)
NAMES=('finite','onebit','minimax','frozen'); NA=-32768
def yes(c,msg):
    if not c:raise ValueError(msg)
def snap(db):
    with closing(readonly(db)) as d:
        return tuple(tuple(d.execute('SELECT * FROM '+q)) for q in
                     ('events ORDER BY revision','e02_private ORDER BY revision, stage'))
def newconf(m,s,v,oc):
    r=config(v,1.5*s);r['mass_kg']=m;r['occluded_ticks']=list(oc);return r
def capsule(raw):
    yes(len(raw)==14,'capsule length')
    return struct.unpack('>BBhhhhhBB',raw)
def frame(a):
    wire=bytes.fromhex(a['wire']);rep=bytes.fromhex(a['reply'])
    yes(len(rep)==19 and wire and len(wire)<34,'actor exchange width')
    return chr(wire[0]),wire[1:15],wire[15:],int.from_bytes(rep[:4],'big',signed=True),rep[4:18],rep[18]
def call(bin,db,req,ids,expect=0):
    p=subprocess.run([str(bin/'world'),str(db),str(bin/'actor')],input=json.dumps(req).encode(),
                     capture_output=True,timeout=4)
    yes(p.returncode==expect,f'{req["phase"]}: {p.returncode}/{expect}: {p.stderr.decode()}')
    if expect:return p.stderr.decode()
    r=json.loads(p.stdout); q=[r['pid']]+[a['pid'] for a in r['actor_calls']]
    yes(len(set(q))==len(q) and not (set(q)&ids),'nonfresh writer/actor PID')
    ids.update(q);return r
def si(rows,c):
    x,v,m=c['x_m'],c['v_m_s'],c['mass_kg'];workp=workn=impulse=0.;pos=[]
    err=0
    for j,row in enumerate(rows):
        if j:
            f=row[6]/1000;d=.5*v+.125*f/m;x+=d;v+=.5*f/m;w=f*d
            workp+=max(w,0);workn+=min(w,0);impulse+=.5*abs(f)
        xx,vv,mm=physical(row)
        err=max(err,abs(xx-x),abs(v-vv));yes(abs(xx-x)<=1e-12 and abs(v-vv)<=1e-12 and mm==m,'SI replay')
        yes((c['beacon_x_m']-xx)*c['beacon_x_m']>0,'trajectory crossed range cusp');pos.append(xx)
    return pos,x,v,impulse,workp,workn,err

def lower_vertex(r,d2,d4,f):
    # Independent solver: in (b,u), intersect all envelope break lines for box/observations.
    # At each feasible 2-D vertex use the lower and upper remaining k endpoints.
    vs=[]
    for kl,kh in [(-250.,-62.5),(62.5,250.)]:
        # A*b+B*u <= C; k bounded below/above by affine functions of (b,u).
        bounds=[(1,0,r+.5),(-1,0,-r+.5),(0,1,60),(0,-1,60)]
        if d2!=NA:bounds.extend([(1,-1,r-d2+.5),(-1,1,-r+d2+.5)])
        lows=[(0,0,kl)];highs=[(0,0,kh)]
        if d4!=NA:
            y=r-d4
            if not f:bounds.extend([(1,-2,y+.5),(-1,2,-y+.5)])
            else:
                lows.append((1/f,-2/f,(-y-.5)/f));highs.append((1/f,-2/f,(-y+.5)/f))
        for l in lows:
            for h in highs:bounds.append((l[0]-h[0],l[1]-h[1],h[2]-l[2]))
        lines=list(bounds)
        for side in [lows,highs]:
            for a,b in combinations(side,2):lines.append((a[0]-b[0],a[1]-b[1],b[2]-a[2]))
        for (a,b,c),(h,i,j) in combinations(lines,2):
            det=a*i-b*h
            if abs(det)<1e-12:continue
            x=(c*i-b*j)/det;u=(a*j-c*h)/det
            if any(aa*x+bb*u>cc+1e-7 for aa,bb,cc in bounds):continue
            lf=max(a*x+b*u+c for a,b,c in lows);hf=min(a*x+b*u+c for a,b,c in highs)
            if lf<=hf+1e-6:vs.extend([(x,u,lf),(x,u,hf)])
    yes(vs,'public model incompatible with actual observations');return tuple(set(vs))
def best(values):
    m=min(values.values());return min((f for f,y in values.items() if y<=m+1e-8),key=lambda f:(abs(f),f)),m
def predicted(cap,g,method,vertices):
    _,bought,r,d2,d4,a,_,_,_=capsule(cap); probe=.2*bought
    if method==2:
        vals={f:max(abs(b-3*u-k*(5*probe+f/1000)-g) for b,u,k in vertices) for f in GRID}
        f,m=best(vals);return f,2 if m<=8+1e-8 else 3
    if method==3:
        vote=sum(1 if n>=1350 else -1 for n in (r,)+(tuple(r-d for d in (d2,d4) if d!=NA)))
        return 2000*((vote>0)-(vote<0)),4
    if not probe or a==NA or abs(a)<=2 or d2==NA:return -1000*bought,0
    k=(a/probe) if method==0 else (125 if a>0 else -125)
    return best({f:abs(r-3*d2-k*(5*probe+f/1000)-g) for f in GRID})[0],1
def envs():
    for m in (.73,1.37,1.83):
        for s in (-1,1):
            for price in (10,110):
                for buyer in (0,1,2):
                    arms=(0,1,2,3) if price==10 and buyer==0 else (0,2) if buyer==0 else (0,)
                    yield 'nom',m,s,0,(),price,buyer,GOALS,arms
            yield 'masked',m,s,0,(2,4),10,0,GOALS,(0,2)
            for oc in ((2,),(4,)):
                yield 'single',m,s,0,oc,10,0,GOALS,(0,2)
    for m in (.73,1.83):
        for s in (-1,1):yield 'drift',m,s,s*.02,(),10,0,GOALS,(0,2)
    for s in (-1,1):yield 'alias',1.,s,-.0125,(2,),10,0,GOALS,(0,2)
    for m in (.9732,.9735):yield 'quant',m,1,0,(),10,0,(1439,),(0,2)

def run(tmp,bin,settings):
    filecap,hard=resource.getrlimit(resource.RLIMIT_FSIZE)
    yes(0<filecap<=hard<=1024**2,'requires hard 1MiB file limit')
    tmp.mkdir(mode=0o700,exist_ok=False)
    p,t,e=(tmp/(n+'.sqlite') for n in ('parent','teach','end'))
    pid=set(); rows=[]; totals=Counter(); measures=Counter(); calhist={};guard=0.; aliases=defaultdict(list); memdup={}
    # Keep custody digest per terminal instead of retaining all disposable duplicate DBs. Any failed DB stays.
    custody=open(tmp/'verified-terminals.jsonl','x');prefix_log=open(tmp/'verified-prefixes.jsonl','x');latest=0;chunk=0;offset=0
    for ix,(series,m,s,v,mask,price,buyer,goals,methods) in enumerate(settings):
        c=newconf(m,s,v,mask);req={'phase':'acquire','config':c,'price':price,'buyer':buyer}
        pre=call(bin,p,req,pid);base=snap(p);sensors=[];records=[frame(a) for a in pre['actor_calls']]
        yes(pre['pending_at4'] and [f[0] for f in records]==['A','A','S'],'scheduled, no early receipt')
        yes(len(base[0])==6 and len(base[1])==7 and [q[0:2] for q in base[1]][-2:]==[(6,0),(6,1)],'private seal did not advance authority')
        positions,*_=si(base[0],c);probe=200*int(buyer==1 or (buyer==0 and price==10)); paid=price/100 if probe else 0
        for j,(op,cap,obs,force,out,st) in enumerate(records):
            at,ready,mm,zero=struct.unpack('>iiii',obs);real=floor(abs(c['beacon_x_m']-positions[at])*1000+.5)
            yes((at,ready,zero)==(j*2,j*2+1,0) and mm==(-1 if at in mask else real),'private range source')
            yes(force==(probe if j==1 else 0),'acquire/teach-independent purchase')
            expected_parent=(base[1][1],base[1][3],base[1][5])[j]
            yes(cap==expected_parent[7],'applied actual previous capsule')
            sensors.append(mm)
        b,r2,r4=sensors;d2=NA if r2<0 else b-r2;d4=NA if r4<0 else b-r4
        resp=NA if NA in (d2,d4) or not probe else d4-2*d2
        cal=records[-1][4]; yes(capsule(cal)==(3,int(bool(probe)),b,d2,d4,resp,0,price,buyer)
            and cal==base[1][-1][7] and base[1][-1][5]==base[1][-2][8],'calibration sealed prior to goals')
        vertices=lower_vertex(b,d2,d4,probe/1000);totals['calibrated_prefixes']+=1;totals['writer_acquire']+=1
        totals['prefix_policy_and_pure_seal_actor_exchanges']+=3; prefix=pre['head']
        fx=base[0][-1];xx,vv,_=physical(fx);physical_signature=tuple(row[5:8] for row in base[0])
        # Compare same price, mass, initial sign and actual own early actions even if masks/arm tags differ.
        if series in ('nom','masked','single'):
            k=m,s,v,probe
            if k in memdup:yes(memdup[k]==physical_signature,'dose-matched prefix differs physically')
            memdup[k]=physical_signature
        calhist[ix]=(tuple(sensors),cal)
        prefix_log.write(json.dumps([ix,pre['pid'],pre['actor_calls'],prefix,cal.hex()],separators=(',',':'))+'\n')
        for g in goals:
            clone(p,t);tr=call(bin,t,{'phase':'teach','config':c,'goal_mm':g,'parent_chain':prefix,'owner':c['actor_id']},pid)
            middle=snap(t);yes(tr['head']==prefix and middle[0]==base[0] and middle[1][:-1]==base[1],'teaching mutated earlier authority')
            yes(len(tr['actor_calls'])==1,'single teacher');op,icap,gwire,ff,goalcap,st=frame(tr['actor_calls'][0])
            yes(op=='T' and icap==cal and int.from_bytes(gwire,'big')==g and ff==0 and
                middle[1][-1][7]==goalcap and middle[1][-1][5]==base[1][-1][8] and capsule(goalcap)==(4,*capsule(cal)[1:6],g,price,buyer),'separate teaching and bound memory')
            totals['writer_teach']+=1
            for method in methods:
                clone(t,e);end=call(bin,e,{'phase':'finish','config':c,'method':method,'parent_chain':prefix},pid)
                final=snap(e);yes(final[0][:-1]==base[0] and final[1][:-1]==middle[1] and len(final[0])==7,'changed immutable prefix')
                yes(len(end['actor_calls'])==1,'single terminal action');op,cap,wire,force,new,status=frame(end['actor_calls'][0])
                yes(op=='F' and cap==goalcap and wire==bytes([method]) and final[1][-1][7]==new and
                    final[1][-1][5]==middle[1][-1][8],'terminal wire was not exclusively bound taught capsule + method')
                gold=predicted(cal,g,method,vertices)
                yes((force,status)==gold and final[0][-1][6]==force,'independent permitted-information policy mismatch')
                _,x,z,impulse,wp,wn,err=si(final[0],c);guard=max(guard,err)
                distance=1000*abs(c['beacon_x_m']-x);ae=abs(distance-g)
                # Physical oracle for the realized parent only; never sent to native actor.
                options={f:abs(1000*abs(c['beacon_x_m']-(xx+.5*vv+.125*(f/1000)/m))-g) for f in GRID}
                opt,oe=best(options);joined=series=='nom' and price==10 and buyer==0
                step=dict(p=ix,arm=NAMES[method],g=g,f=force,status=status,x_m=round(x,12),range_mm=round(distance,9),ae=round(ae,8),best=opt,
                          oe=round(oe,8),hit=int(ae<=8+1e-9),util=round((ae<=8+1e-9)-paid,2),
                          impulse=round(impulse,8),Wp=round(wp,9),Wn=round(wn,9),
                          v=round(z,9),momentum=round(m*z,9))
                rows.append(step);totals['writer_terminal']+=1
                if joined and method in (0,1) and g!=1500:
                    measures[NAMES[method]+'_hits']+=step['hit'];measures[NAMES[method]+'_error']+=ae
                if series in ('alias','quant'):
                    aliases[series,g,method].append((cal,force,status,opt,ae,tuple(f for f,y in options.items() if y<=8+1e-9)))
                # Preserve every byte of the actual terminal DB (including every scientific miss)
                # before recycling a scratch name. Self-created files only; restore+hash is checked.
                rawdb=e.read_bytes();packed=zlib.compress(rawdb);dbhash=sha256(rawdb).hexdigest()
                if offset+len(packed)>900000:chunk+=1;offset=0
                yes(chunk<32 and len(packed)<900000,'private custody budget')
                arc=tmp/f'terminal-{chunk:02d}.zlibpack'
                with arc.open('ab') as f:yes(f.write(packed)==len(packed),'local archive write')
                with arc.open('rb') as f:
                    f.seek(offset);yes(zlib.decompress(f.read(len(packed)))==rawdb,'lossless original verification')
                loc=[chunk,offset,len(packed),dbhash];offset+=len(packed)
                line=[loc,ix,g,method,pre['pid'],tr['pid'],end['pid'],end['actor_calls'][0]['pid'],sha256(bytes.fromhex(end['actor_calls'][0]['wire'])).hexdigest(),str(final[0][-1][11],'ascii')]
                custody.write(json.dumps(line,separators=(',',':'))+'\n');latest=max(latest,e.stat().st_size)
                e.unlink()
            yes(snap(t)==middle,'sibling mutated teaching copy');t.unlink()
        yes(snap(p)==base,'descendant mutated calibration parent');p.unlink()
    custody.close();prefix_log.close()
    return rows,totals,measures,calhist,guard,aliases,len(pid),latest
def summarize(settings,raw):
    rows,tot,measures,hist,guard,pairs,pids,largest=raw
    parents=[]
    for i,(s,m,side,v,mask,price,buyer,gs,methods) in enumerate(settings):
        vals,cap=hist[i];fields=capsule(cap)
        parents.append(dict(i=i,series=s,m=m,side=side,v0=v,mask=mask,price=price,buyer=buyer,
                            mm=vals,probe_mN=200*fields[1],signed_gain_mm_per_N=None if fields[5]==NA else 5*fields[5],
                            goal_count=len(gs)))
    groups=defaultdict(list)
    for r in rows:
        p=parents[r['p']];name='/'.join(map(str,(p['series'],p['price'],p['buyer'],','.join(map(str,p['mask'])) or 'clear',r['arm'])))
        groups[name].append(r)
    stat={}
    for k,a in groups.items():
        n=len(a);stat[k]=dict(n=n,hit=sum(r['hit'] for r in a),mean_error_mm=round(sum(r['ae'] for r in a)/n,6),
            mean_net=round(sum(r['util'] for r in a)/n,6),unknown=sum(r['status']==0 for r in a),
            minimax_certified=sum(r['status']==2 for r in a),unreachable=sum(r['oe']>8+1e-9 for r in a),
            nearest=sum(r['f']==r['best'] for r in a),mean_abs_impulse_Ns=round(sum(r['impulse'] for r in a)/n,6))
    al={}
    for (typ,g,meth),ys in pairs.items():
        yes(len(ys)==2 and ys[0][:3]==ys[1][:3],'indistinguishable histories split terminal')
        al[f'{typ}/{g}/{NAMES[meth]}']=dict(same_capsule_and_action=True,chosen_mN=ys[0][1],
            individual_nearest=[a[3] for a in ys],both_within_tolerance=sorted(set(ys[0][5])&set(ys[1][5])))
    yes(all(len(set(v['individual_nearest']))==2 and v['both_within_tolerance'] for k,v in al.items() if k.startswith('quant/')),'quantization witness absent')
    subs=[r for r in rows if parents[r['p']]['series']=='nom' and parents[r['p']]['price']==10 and parents[r['p']]['buyer']==0]
    def gap():return (measures['onebit_error']-measures['finite_error'])/24.
    variation=any(len({r['f'] for r in subs if r['arm']=='finite' and r['g']==g and parents[r['p']]['side']==s and r['f']})>=2 for g in (1439,1463,1537,1561) for s in (-1,1))
    low=stat['nom/10/0/clear/finite'];other=stat['nom/10/2/clear/finite'];high=stat['nom/110/0/clear/finite']
    high_always=stat['nom/110/1/clear/finite']
    # At a fixed physical parent and all surviving measurements, the declared minimax terminal
    # objective has no dependence on the printed price or the public buyer tag. Use registered
    # low/high native minimax rows as the opposite fixed procurement arm's strong terminal control.
    def crossed(have,want):
        aa=[r for r in rows if parents[r['p']]['series']=='nom' and parents[r['p']]['buyer']==0 and
            parents[r['p']]['price']==have and r['arm']=='minimax']
        target=[p for p in parents if p['series']=='nom' and p['price']==want and p['buyer']==(1 if have==10 else 2)]
        mapped={(p['m'],p['side']):p for p in target};utility=[]
        for r in aa:
            p=parents[r['p']];q=mapped[(p['m'],p['side'])]
            if p['mm']!=q['mm'] or p['probe_mN']!=q['probe_mN']:raise ValueError('nonidentical crossover observations')
            utility.append(r['hit']-want/100*int(bool(p['probe_mN'])))
        return dict(n=len(aa),hit=sum(r['hit'] for r in aa),mean_net=round(sum(utility)/len(aa),6),
            physically_verified_fixed_buyer_prefixes=len(target),direct_minimax_from_price=have)
    crossover={'always_at_high':crossed(10,110),'never_at_low':crossed(110,10)}
    nstruct=(measures['finite_hits']>=20 and gap()>=5 and variation)
    return dict(schema='I2_E02_PUBLIC_V1',capsule_bytes=14,wire_bytes={'acquire_or_seal':31,'teach':17,'finish':16,'response':19},
        parents=parents,rows=rows,summary=stat,process_counts=dict(tot),verified_unique_writer_actor_pids=pids,
        physics_max_abs_error=guard,largest_single_closed_fixture_db_bytes=largest,
        aliases=al,attribution='finite fixed synthetic numeric targets on one A0 force law only',
        scratch_conservative_upper_MiB=42,registered_nonzero_low={'n':24,'finite_hits':int(measures['finite_hits']),
            'onebit_hits':int(measures['onebit_hits']),'finite_MAE_mm':round(measures['finite_error']/24,9),
            'onebit_MAE_mm':round(measures['onebit_error']/24,9),'MAE_advantage_mm':round(gap(),9),
            'same_direction_and_goal_nonzero_magnitude_varies':variation,'passes':nstruct},
        fixed_procurement_same_info_minimax_crossover=crossover,engineering_pass=True,price_gate=low['mean_net']>other['mean_net'] and
            all(not p['probe_mN'] for p in parents if p['price']==110 and p['buyer']==0) and high['mean_net']>=high_always['mean_net'] and low['mean_net']>crossover['never_at_low']['mean_net'] and high['mean_net']>=crossover['always_at_high']['mean_net'])
def main(args):
    bin=Path(args[0]).resolve();dst=Path(args[1]).resolve()
    settings=list(envs()); data=summarize(settings,run(dst,bin,settings))
    out=json.dumps(data,separators=(',',':'),sort_keys=True,allow_nan=False)
    yes(len(out.encode())<1024**2,'public output budget')
    # At most 32 lossless DB archive chunks, 3 fresh DBs plus their 3 DELETE journals, 2 private logs, public stdout and time.
    # Per-file hard RLIMIT 1MiB; all SQLite temporary sorts in memory/transactions on one writer.
    names={p.name for p in dst.iterdir()};logs={'verified-terminals.jsonl','verified-prefixes.jsonl'}
    yes(logs<names and names-logs<=set(f'terminal-{i:02d}.zlibpack' for i in range(32)),'unexpected scratch file')
    print(out)
if __name__=='__main__':main(sys.argv[1:])
