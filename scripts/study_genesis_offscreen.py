"""One actual persistent writer; independent read-only E03 physics/epoch/partial-information scorer."""
from contextlib import closing
from hashlib import sha256
import json
from math import floor
from pathlib import Path
import resource
import struct
import sys
import zlib
from .study_genesis_bridge import clone, physical, readonly
from .study_genesis_gain import call, newconf, yes

GRID=tuple(range(-1000,1001,20)); NAMES=('feedback','paid_mask','open','catalog','catalog_mask','interval','interval_mask')
PERT=((7,0),(7,80),(7,-80),(10,240),(10,-240),(9,140),(9,-140))
EARLY=(1,3); LATE=(13,15,17,19,21,23)
def snap(p):
    with closing(readonly(p)) as d:return tuple(tuple(d.execute(f'SELECT * FROM {tab} ORDER BY 1')) for tab in ('events','e03_private'))
def body(db,c):
    x,v,m=c['x_m'],c['v_m_s'],c['mass_kg'];res=[];err=0.
    for idx,row in enumerate(db[0]):
        tick=row[2];f=row[6];req=json.loads(row[4])
        yes(tick==idx and row[0]==tick+1 and db[1][idx][0]==tick+1,'monotone committed clock')
        if tick:
            dx=.5*v+.125*(f/1000)/m;x+=dx;v+=.5*(f/1000)/m
        else:dx=0.
        xx,vv,mm=physical(row);err=max(err,abs(x-xx),abs(v-vv))
        yes(err<=1e-12 and m==mm and c['beacon_x_m']>xx,'physics/support crossed')
        r=1000*abs(c['beacon_x_m']-xx)
        res.append((r,1000*vv,f,f*dx/1000,req.get('mode','genesis')))
    return res,err
def optimum(states,last):
    # Four linear envelope limits; independent direct fixed-grid objective. Cache by visible support below.
    a=[e-v for e,v in states];b=[e-2*v for e,v in states];vel=[v for _,v in states]
    al,ah,bl,bh,vl,vh=min(a),max(a),min(b),max(b),min(vel),max(vel)
    best=None
    for f in GRID:
        z=f/2;u=f/8;first=max(abs(al-u)/8,abs(ah-u)/8,abs(vl+z)/10,abs(vh+z)/10)
        for h in (0,) if last else GRID:
            pos=(5*f+h)/8;vo=(f+h)/2
            finish=first if last else max(abs(bl-pos)/8,abs(bh-pos)/8,abs(vl+vo)/10,abs(vh+vo)/10)
            key=(round(finish,7),round(first,7),abs(f)+abs(h),abs(f),f,h)
            if best is None or key<best:best=key
    return best[-2]
def history_states(method,g,r0,f1,tape):
    # Reconstruct only from each legally delivered raw sample and the actor's own earlier forces.
    base=r0-f1/2;cx=cv=0;hist=[]
    for at,mm,f in tape:
        hist.append((at,mm,cx,cv));cx+=4*cv+f;cv+=f
    at,_,cx,cv=hist[-1];states=[]
    ec=[(d,float(lo),float(hi)) for d,lo,hi in (
        [(d,a,a) for d,a in PERT[:5]] if method in (3,4) else [(d,-240,240) for d in range(7,11)])]
    for d,lo,hi in ec:
        for k,q,xx,_ in hist:
            if q<0:continue
            l=2*(k-d)-1;center=8*(base-q)-xx
            if method in (3,4):
                if abs(center-l*lo)>4+1e-7:hi=lo-1;break
            else:lo=max(lo,(center-4-1e-8)/l);hi=min(hi,(center+4+1e-8)/l)
        if lo<=hi:
            for amp in set([lo,hi]):
                states.append((base-g-(cx+(2*(at-d)-1)*amp)/8,(cv+amp)/2))
    return states
def longest(xs):
    m=k=0
    for v in xs:k=k+1 if v else 0;m=max(m,k)
    return m
def parse(a):
    p=bytes.fromhex(a['wire']);q=bytes.fromhex(a['reply']);yes(len(q)==90,'reply length')
    return p,q,int.from_bytes(q[:4],'big',signed=True)
def run(out,bin,goals,perts,formal=True):
    cap,hard=resource.getrlimit(resource.RLIMIT_FSIZE);yes(0<cap<=hard<=1048576,'1MiB per-file enforced')
    out.mkdir(mode=0o700,exist_ok=False); db0,base,sleep,end=(out/(n+'.sqlite') for n in ('teacher','prepared','offline','terminal'))
    c=newconf(1.,1,0,());ids=set();rows=[];earlywire={};blind={};cache={};maxerr=0.;idx=0;calls=0;writers=0;extsteps=0;chunk=offset=0
    buf=open(out/'process-and-wire.jsonl','x');loc=open(out/'db-index.jsonl','x')
    def invoke(path,req):
        nonlocal writers,calls
        rr=call(bin,path,dict(config=c,**req),ids);writers+=1;calls+=len(rr['actor_calls'])
        buf.write(json.dumps([idx,req['phase'],rr],separators=(',',':'))+'\n');return rr
    for goal in goals:
        teacher=invoke(db0,dict(phase='teach',goal_mm=goal));prior=snap(db0)
        yes(teacher['commits']==0 and len(prior[0])==len(prior[1])==1 and len(teacher['actor_calls'])==1,'teach once')
        wire,teachout,force=parse(teacher['actor_calls'][0])
        yes(wire==b'T'+goal.to_bytes(2,'big') and force==0 and prior[1][0][6]==teachout[4:-1],'teacher only numerical g')
        clone(db0,base);prep=invoke(base,dict(phase='prepare',parent_chain=teacher['head']));root=snap(base);pre,_=body(root,c)
        yes(prep['commits']==6 and len(prep['actor_calls'])==2 and root[0][:1]==prior[0] and root[1][:1]==prior[1],'early private chain')
        r0=None; f1=0
        for j,entry in enumerate(prep['actor_calls']):
            wire,rep,f=parse(entry);at,ready,rr,zero=struct.unpack('>iiii',wire[-16:]);r0=rr if j==0 else r0
            desired=2*(r0-goal) if j==0 else -f1
            yes(f==desired and wire[:1]==b'P' and wire[1:86]==root[1][at+1][6] and
               root[1][at+2][6]==rep[4:-1] and (at,ready,zero)==(2*j,2*j+1,0) and rr==floor(pre[at][0]+.5),'prepare per receipt')
            if j==0:f1=f
        yes(abs(pre[-1][0]-goal)<1e-8 and abs(pre[-1][1])<1e-8,'prepared actual target')
        for d,amp in perts:
            clone(base,sleep);asleep=invoke(sleep,dict(phase='sleep',parent_chain=prep['head'],when=d,pulse_mN=amp))
            prefix=snap(sleep);pstate,_=body(prefix,c);yes(asleep['commits']==6 and not asleep['actor_calls'] and len(prefix[0])==13 and
                prefix[0][:7]==root[0] and prefix[1][:7]==root[1] and all(z[6]==root[1][-1][6] for z in prefix[1][7:]),'offline changed private knowledge or invoked actor')
            for t in range(6,12):
                rr=prefix[0][t+1];req=json.loads(rr[4]);mm=rr[6]
                yes((req['mode'],req['principal'],mm)==(('control','test',amp if t==d else 0) if 7<=t<=10 else ('coast','clock',0)),'background true authority')
            extsteps+=6
            methods=(0,1,2,3,4,5,6) if (d,amp) in PERT[:5] else (0,1,2,5,6)
            for method in methods:
                clone(sleep,end);res=invoke(end,dict(phase='resume',parent_chain=asleep['head'],method=method))
                after=snap(end);s,err=body(after,c);maxerr=max(maxerr,err)
                yes(res['commits']==12 and len(res['actor_calls'])==6 and after[0][:13]==prefix[0] and after[1][:13]==prefix[1] and len(s)==25,'resume or earlier rows')
                tape=[];frames=[];prev=-1;pf=0
                for k,ae in enumerate(res['actor_calls']):
                    t=12+2*k;p,q,f=parse(ae);frames.append((p,q))
                    yes(p[1:86]==after[1][t+1][6] and q[4:-1]==after[1][t+2][6] and f==s[t+2][2] and f in GRID,'bound chosen action')
                    if method==2:
                        yes(p==b'O'+p[1:86]+bytes([t]),'unpaid open-loop received a measurement');mm=-1
                    else:
                        yes(len(p)==103 and p[0]==ord('P') and p[86]==method,'typed clock')
                        at,ready,mm,zero=struct.unpack('>iiii',p[-16:]);yes((at,ready,zero)==(t,t+1,0),'sensor availability')
                        yes(mm==(-1 if method in (1,4,6) else floor(s[t][0]+.5)),'illicit/offline tape')
                    tape.append((t,mm,f))
                    if method<=2:
                        desired=0
                        if k and prev>=0 and mm>=0 and method==0:
                            vf=prev-mm+3*pf/8;desired=min(GRID,key=lambda f:(abs(2*(mm-goal)-3.5*vf-f),abs(f),f))
                    else:
                        states=history_states(method,goal,r0,f1,tape);yes(states,'valid readings excluded true family')
                        key=tuple(sorted(set((round(x,6),round(y,6)) for x,y in states))),t==22
                        if k and key not in cache:cache[key]=optimum(states,t==22)
                        desired=cache[key] if k else 0
                    yes(f==desired,'independent private-history force mismatch');prev=mm;pf=f
                if method in (1,2,4,6):
                    key=goal,method
                    if key in blind:yes(frames==blind[key],'invisible external pulse affected full policy history')
                    blind[key]=frames
                if d in (7,10) and amp:
                    key=goal,int(amp>0),method
                    if key in earlywire:yes(earlywire[key]==frames[0],'same first late measurement split')
                    earlywire[key]=frames[0]
                good=[abs(r-goal)<=8+1e-8 and abs(v)<=10+1e-8 for r,v,*_ in s]
                onset=next((t for t in range(12,23) if all(good[t:])),None)
                stats=dict(g=goal,when=d,pulse=amp,method=NAMES[method],within6_24=sum(good[6:]),within12_24=sum(good[12:]),
                    max_out6_24=longest([not z for z in good[6:]]),max_out12_24=longest([not z for z in good[12:]]),
                    sustained_from_tick=onset,all18_24=all(good[18:]),late_reads=0 if method==2 else 6,
                    final_v_mm_s=round(s[-1][1],8),terminal_momentum_kg_m_s=round(s[-1][1]/1000,10))
                for which in ('policy','control'):
                    selected=[z for z in s if z[4]==which]
                    stats[which+'_abs_impulse_Ns']=round(sum(.0005*abs(z[2]) for z in selected),9)
                    stats[which+'_positive_work_J']=round(sum(max(0.,z[3]) for z in selected),9)
                    stats[which+'_negative_work_J']=round(sum(min(0.,z[3]) for z in selected),9)
                stats['ticks_range_mm_velocity_mm_s_force_mN_work_J']=[[round(z[0],8),round(z[1],8),z[2],round(z[3],9)] for z in s]
                rows.append(stats)
                src=end.read_bytes();packed=zlib.compress(src);h=sha256(src).hexdigest()
                if offset+len(packed)>900000:chunk+=1;offset=0
                yes(chunk<24 and len(packed)<900000,'private scratch budget')
                arc=out/f'roots-{chunk:02}.zlibpack'
                with arc.open('ab') as af:yes(af.write(packed)==len(packed),'archive write')
                with arc.open('rb') as af:af.seek(offset);yes(zlib.decompress(af.read(len(packed)))==src,'verified archived database')
                loc.write(json.dumps([idx,goal,d,amp,method,chunk,offset,len(packed),h],separators=(',',':'))+'\n')
                offset+=len(packed);idx+=1;end.unlink()
            yes(snap(sleep)==prefix,'mutated offscreen parent');sleep.unlink()
        yes(snap(base)==root and snap(db0)==prior,'mutated taught parent');base.unlink();db0.unlink()
    buf.close();loc.close()
    r=dict(schema='I2_E03_OFFSCREEN_V1',results=rows,writer_invocations=writers,actor_invocations=calls,
        unique_verified_PIDs=len(ids),offscreen_tick_commits=extsteps,offscreen_actor_invocations=0,
        max_abs_SI_error=maxerr,capsule_bytes=85,late_wire_bytes={'clock_only':87,'paid':103,'reply':90},
        conservative_live_scratch_upper_MiB=36,originals_archived=len(rows))
    if formal:
        cnt=lambda method,cond:sum(z['all18_24'] for z in rows if z['method']==method and cond(z))
        nz=lambda z:(z['when'],z['pulse']) in PERT[1:5]
        a=cnt('feedback',nz);b=cnt('paid_mask',nz);c0=cnt('open',nz);zero=cnt('feedback',lambda z:not z['pulse'])
        r.update(preregistered_eight={'feedback':a,'paid_mask':b,'openloop':c0,'catalog':cnt('catalog',nz),'interval':cnt('interval',nz),'zero_disturbance_control':zero},
            passed_recovery_gate=a>=7 and zero==2 and a>=b+5 and a>=c0+5)
        yes(len(rows)==90 and len(earlywire)==28,'missing registered cases')
    return r
if __name__=='__main__':
    bin,out=map(lambda p:Path(p).resolve(),sys.argv[1:]);r=run(out,bin,[1460,1540],PERT)
    s=json.dumps(r,sort_keys=True,separators=(',',':'),allow_nan=False);yes(len(s.encode())<1048576,'output cap');print(s)
