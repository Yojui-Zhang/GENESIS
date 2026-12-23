"""V02 finite commitments: trusted native world orchestration and independent
fraction-valued planning/physical audit. No case-based native action selection.
Formal invocation is restricted to root-approved frozen code and six roots."""
import json,os,resource,math,struct,sys
from fractions import Fraction as F
from pathlib import Path
from collections import Counter
from .study_continuous_world import (cmd,read_db,ticket,raw_state,initial_b,bdecode,close,
                                      PINS_NEW,MATERIAL_HASH)
from .study_world_observer import hx,jdump
from .study_g2_short_sensor import verify_assets,ASSETS
from .study_genesis_gain import yes
from .study_mounted_linear_body import ROOT,MAT,GEO,MAT_HASH,GEOM_HASH,canon,f
from .study_world_cutover import H,n
from .world_individual_cli import invoke,VMAT
from functools import lru_cache

# Independent Fraction reference, not actor; constraints x*r+y*beta<=z.
def short(x):return struct.pack('>h',x)
def get(s,k):return struct.unpack_from('>h',s,k)[0]
def put(s,k,x):struct.pack_into('>h',s,k,x)
def initial2():return initial_b()+bytes((2,))+bytes(55)
def goal(s,i):return tuple(get(s,60+i*6+j) for j in (0,2,4))
def value(s,mask):return sum(goal(s,i)[2] for i in range(2) if mask&(1<<i))
def mark(s,mask,q,t):
    for i in range(2):
        g,dl,_=goal(s,i)
        if t<=dl and abs(q-g)<=3:mask|=1<<i
    return mask

def cell(a,b,q,width):return ((a,b,q+width),(-a,-b,-q+width))
def support(s):
    q=bdecode(s[:40]);h=((0,1,1),(0,-4,-1))+cell(2,0,2*q['q0'],1)+cell(2,0,2*q['rest'],1)
    if q['peak_valid']:h+=cell(2,500,2*q['peak'],1)
    for i in range(s[45]):k=72+6*i;h+=cell(6,20*get(s,k),6*get(s,k+2),3)
    return h
@lru_cache(maxsize=8192)
def corners(h):
    pts=set()
    for i,(a,b,c) in enumerate(h):
        for d,e,f in h[i+1:]:
            det=a*e-b*d
            if not det:continue
            r,v=F(c*e-b*f,det),F(a*f-c*d,det)
            if all(x*r+y*v<=z for x,y,z in h):pts.add((r,v))
    return tuple(sorted(pts))
def extent(pts,net):
    values=[r+F(10*net,3)*beta for r,beta in pts]
    return min(values),max(values)
def options(s,pts,net,now,mask,legs):
    res=[(0,0,mask,now,0,0)]
    if not legs or not pts:return res
    for sign in (-1,1):
        for duration in range(1,76):
            t=now+duration+1
            if t>300:continue
            lo,hi=extent(pts,net+sign*duration);m=mask
            for i in range(2):
                g,dl,_=goal(s,i)
                if t<=dl and lo>g-F(7,2) and hi<g+F(7,2):m|=1<<i
            if m!=mask:res.append((sign,duration,m,t,math.ceil(lo-F(1,2)),math.floor(hi+F(1,2))))
    return res
# strongest comparator enumerates all permitted contingent second actions and
# chooses minimum resource/time for globally guaranteed value, not local greed.
def min_tail(s,ops,required):
    good=[(value(s,m),400*bool(sign),t,t,sign,d) for sign,d,m,t,_,_ in ops if value(s,m)>=required]
    if not good:return None
    return min(good,key=lambda a:(a[1],a[2],a[5],a[4]))
@lru_cache(maxsize=4096)
def planner(s,now):
    mask=s[42];net=get(s,50);legs=min(2-s[44],(get(s,46)-get(s,48))//400)
    base=(value(s,mask),0,now,now,0,0);h=support(s);pts=corners(h)
    if not legs or not pts:return base
    opts=options(s,pts,net,now,mask,legs)
    if s[44]:return min_tail(s,opts,get(s,94)) or base
    allplans=[base]
    for sign,d,m,t,lo,hi in opts[1:]:
        D=net+sign*d;branches=[]
        for q in range(lo,hi+1):
            v=corners(h+cell(6,20*D,6*q,3))
            if v:branches.append(options(s,v,D,t,mark(s,mask,q,t),legs-1))
        yes(bool(branches),'empty contingent planner')
        G=min(max(value(s,b[2]) for b in branch) for branch in branches)
        tails=[min_tail(s,branch,G) for branch in branches]
        yes(all(p is not None for p in tails),'no guaranteed tail')
        allplans.append((G,400+max(p[1] for p in tails),max(p[2] for p in tails),t,sign,d))
    return min(allplans,key=lambda a:(-a[0],a[1],a[2],a[3],a[5],a[4]))

def expected_proposal(raw,t):
    s=bytearray(raw);warm=bdecode(s[:40]);phase=warm['phase'];svc=s[41]
    if not svc:
        if phase in (1,4):want=(1,200 if phase==1 else -200,75);s[1]=2 if phase==1 else 5
        elif phase in (2,5):
            yes(warm['deadline']==t and warm['pending']!=0,'calibration brake timing')
            want=(1,-warm['pending'],0);s[1]=3 if phase==2 else 6
        else:raise ValueError('invalid calibration proposal')
        put(s,16,want[1] if want[2] else 0);put(s,18,want[2]);put(s,20,t+want[2] if want[2] else 0)
        return want,bytes(s),None
    if svc==2:
        j,d=get(s,52),get(s,54);yes(get(s,56)==t and abs(j)==200,'service brake timing')
        put(s,50,get(s,50)+(d if j>0 else -d));put(s,52,0);put(s,54,0);put(s,48,get(s,48)+200);s[41]=3
        return (1,-j,0),bytes(s),None
    yes(svc==1 and (s[45] or (t==get(s,58) and mark(s,s[42],warm['rest'],t)==s[42])),'noncurrent/no-sample service proposal or needs fresh credit')
    # Prevent repeated verification from inflating scientific trial count: memoized
    # pure algebra, never returns result to actual policy.
    plan=planner(bytes(s),t);G,cost,end,first,sign,d=plan
    if not s[44]:put(s,94,G)
    if sign:
        s[44]+=1;s[41]=2;put(s,52,sign*200);put(s,54,d);put(s,56,t+d);put(s,48,get(s,48)+200)
        want=(1,sign*200,d)
    else:
        s[41]=4;s[43]=1 if s[42]==3 else 2 if get(s,46)-get(s,48)<400 else 3
        want=(0,0,0)
    return want,bytes(s),plan

def canonical_teacher(raw):
    yes(len(raw)==18,'typed teacher raw size')
    a,b=struct.unpack('>Hhhh',raw[:8]),struct.unpack('>Hhhh',raw[8:16]);q=get(raw,16)
    yes(a[0]>0 and b[0]>0 and a[0]!=b[0] and q in (400,800),'teacher identities/quota')
    for _,g,d,v in (a,b):yes(600<=g<=1200 and 0<d<=300 and 0<v<=1000,'goal type')
    order=sorted((a,b),key=lambda x:(x[2],x[1],x[3],x[0]))
    full=b''.join(struct.pack('>Hhhh',*x) for x in order)+short(q)
    sem=b''.join(struct.pack('>hhh',*x[1:]) for x in order)+short(q)
    return full,sem

def audit_composite(a):
    root,epoch,body,instance=a['root'],a['epoch'],a['body'],a['instance'];states=a['states'];byid=a['byid']
    oldw=1;oldb=0;rawB=initial2();bd=H(epoch,b'V02.B0',rawB);peak=b'';ee=1;ge=0;parent=H(epoch,b'V02.commit-root')
    counts=Counter();reads=[];decisions=[];credits=[];wire_expect={}
    for seq,row in enumerate(a['journal'],1):
        index,ow,nw,ob,nb,ne,ng,key,kind,owner,source,intent,candidate,raw,newbd,np,dig,prev,arg=row
        yes((index,ow,ob,prev)==(seq,oldw,oldb,parent),'composite ancestor chain')
        tick,z,v,g=raw_state(states[ow][0]);tm,tag=ticket(epoch,instance,body,root,ow,(tick,states[ow][1]),ob,bd,ee,ge,2)
        yes(intent==canon(tm,tag,kind,n(arg),owner,source,key),'historical typed intent')
        yes(owner==(b'clock' if kind==b'C' else b'teacher/'+instance if kind==b'T' else b'steward/'+instance if kind==b'X' else b'V02-person/'+instance),'wrong owner')
        s=bytearray(rawB);warm=bdecode(s[:40]);expected_w=None;expected_arg=0;frame=b'';out=b'';new_peak=peak;e2=ee;g2=ge
        if kind==b'C':
            pending=warm['pending'] if not s[41] else get(s,52);due=warm['deadline'] if not s[41] else get(s,56)
            yes(not candidate and not raw and not source and arg>tick and (not pending or arg<=due) and (s[41]!=3 or arg<=due+1),'clock crossed committed horizon')
            expected_w=b'C';expected_arg=arg
        elif kind==b'R':
            r=byid[ow];pa=r[1];st=raw_state(states[pa][0]);yes(r[3]==b'C' and st[0]+1==tick and abs(st[2])<1e-12 and abs(v)<1e-12,'not exact stopped source')
            mm=math.floor(abs(st[1]-.165-1.)*1000+.5);pkt=b'\1'+short(mm)
            yes(source==H(epoch,tag,states[pa][1],states[ow][1],n(tick-1),n(tick),pkt),'wrong source digest')
            frame=b'R'+pkt+short(tick);phase=warm['phase'];svc=s[41]
            if not svc:
                if phase==0:put(s,4,mm);s[1]=1
                elif phase==3:
                    yes(byid[pa][3]==b'J' and byid[pa][4]==-200,'not actual peak brake')
                    delta=mm-warm['q0'];put(s,6,mm);s[2]=1;s[1]=4
                    struct.pack_into('>dd',s,24,max(.25,math.nextafter((delta-1)/250.,-math.inf)),min(1.,math.nextafter((delta+1)/250.,math.inf)));new_peak=source
                elif phase==6:yes(byid[pa][3]==b'J' and byid[pa][4]==200,'not actual return brake');put(s,8,mm);s[1]=7;put(s,58,tick)
                else:raise ValueError('illegal calibration R')
            else:
                yes((svc==1 and s[45]==0 and s[44]==0) or (svc==3 and tick==get(s,56)+1 and byid[pa][3]==b'J'),'illegal service R')
                at=72+6*s[45];put(s,at,get(s,50));put(s,at+2,mm);put(s,at+4,tick);s[45]+=1;s[41]=1;put(s,56,0)
                m=mark(s,s[42],mm,tick)
                for i in range(2):
                    if (m&~s[42])&(1<<i):
                        g,dl,val=goal(s,i);error=abs(abs(st[1]-.165-1.)*1000-g)
                        yes(error<=4 and tick<=dl,'false true completion')
                        put(s,90+2*i,tick);credits.append(dict(slot=i,goal=g,deadline=dl,value=val,tick=tick,sample=mm,true_error_mm=error,source=source.decode()))
                s[42]=m;yes(corners(support(s)),'empty joint lawful support')
            out=bytes(s);reads.append(dict(tick=tick,mm=mm,source=source.decode(),phase=phase,service=svc))
        elif kind==b'T':
            full,sem=canonical_teacher(bytes.fromhex(source.decode()));yes(source==full.hex().encode() and get(sem,12)==arg and not ge and warm['phase']==7 and get(s,58)==tick,'noncanonical/wrong teacher')
            s[60:72]=sem[:12];put(s,46,arg);s[41]=1;g2+=1;frame=b'T'+sem;out=bytes(s)
            yes(corners(support(s)),'empty initial legal support')
        elif kind==b'X':
            yes(source==peak and bool(peak) and not candidate and s[41]==1 and not s[44],'wrong withdrawn peak')
            put(s,6,-1);s[2]=0;struct.pack_into('>dd',s,24,.25,1.);new_peak=b'';e2+=1
        elif kind==b'P':
            yes(not source and arg==0,'private proposal source');want,new,plan=expected_proposal(bytes(s),tick);s=bytearray(new)
            frame=b'P'+short(tick);out=struct.pack('>Bhh',*want)+new
            if want[0]:expected_w=b'J';expected_arg=want[1]
            if plan is not None:decisions.append(dict(tick=tick,kind=want[0],J=want[1],dwell=want[2],reference=list(plan),before=rawB.hex(),after=new.hex()))
        else:raise ValueError('unknown operation')
        yes(candidate==out and nw==ow+bool(expected_w) and nb==ob+(kind!=b'C') and ne==e2 and ng==g2 and np==new_peak,'candidate/semantic W/B advancement')
        wr=b''
        if expected_w:
            w=byid[nw];yes(w[3]==expected_w and w[6]==key and (w[4]==expected_arg if expected_w==b'J' else raw_state(w[5])[0]==expected_arg),'actual W not logical candidate')
            yes(w[7]==canon(b'V02.physical-intent',intent,hx(candidate).encode(),hx(raw).encode(),n(nb),kind),'W digest prior-B/candidate bind');wr=w[9]
        if kind!=b'C':
            yes(raw==bytes(s),'new B raw mismatch');expected_bd=H(epoch,bd,raw,states[ow][1],states[nw][1],key,kind,source,np,n(nb),n(ne),n(ng))
        else:expected_bd=bd
        yes(newbd==expected_bd and dig==H(epoch,parent,n(seq),key,intent,hx(candidate).encode(),states[ow][1],states[nw][1],wr,n(ob),n(nb),newbd,n(ne),n(ng),np),'composite hashes')
        wire_expect[key.decode()]=(kind,frame,out)
        oldw=nw;oldb=nb;rawB=bytes(s);bd=newbd;ee=ne;ge=ng;parent=dig;peak=np;counts[kind.decode()]+=1
    yes(oldw==len(states),'composite W tip')
    return dict(W=oldw,B=oldb,counts=dict(counts),reads=reads,decisions=decisions,credits=credits,final_B=rawB.hex(),wire_expect=wire_expect)

def audit_wires(batches,audit):
    expected=audit['wire_expect'];seen=set();counts=Counter();teachers=Counter();teacher_tokens={}
    for batch in batches:
        wires=batch['wires'];ix=0;pid=None;staged=None;prev=batch['initial']
        def take(who,frame,out):
            nonlocal ix
            yes(ix<len(wires),'missing actual actor wire')
            w=wires[ix];ix+=1
            yes(w['pid']==who and bytes.fromhex(w['in'])==frame and bytes.fromhex(w['out'])==out,'incorrect real actor wire/prior B/ACK')
            counts['bytes']+=len(frame)+len(out)
        for o in batch['ops']:
            k=o['op'];key=o['key'];old=o['before'];new=o['after'];yes(old==prev,'operation continuity');prev=new
            if k=='boot':
                yes(pid is None and o['success'] and old==new,'invalid birth')
                pid=o['born_pid'];take(pid,b'B'+bytes.fromhex(old['private']),b'\1');counts['boot']+=1
            elif k=='stop':
                yes(pid==o['exited_pid'] and old==new and staged is None,'invalid true exit');pid=None
            elif key in expected:
                kind,frame,resp=expected[key];yes(o['success'] and key not in seen,'duplicate real mutation')
                seen.add(key)
                if k=='teach-commitments':
                    quote=wires[ix];teacher=o['teacher_pid'];full=bytes.fromhex(o['request_token']['source'])
                    raw=bytes.fromhex(quote['in']);canonical,sem=canonical_teacher(raw)
                    yes(canonical==full and b'T'+sem==frame,'teacher did not supply same goal terms')
                    take(teacher,raw,raw);teachers[teacher]+=1;counts['teachers']+=1;teacher_tokens[o['request_token']['key']]=o['request_token']
                if frame:
                    take(pid,frame,resp);take(pid,b'\1',b'');counts['ack']+=1
                    counts[{b'P':'P',b'R':'R',b'T':'T'}[frame[:1]]]+=1
                if k=='revoke':yes(old['W']==new['W'] and old['B']+1==new['B'] and old['evidence_epoch']+1==new['evidence_epoch'],'revoke changed W')
                if k in ('fault-serve-next','fault-propose'):
                    w=o['rollback_witness'];yes(w==[old['W']+1,old['B']+1,w[6]+1,1,old['W'],old['B'],w[6],0] and o['rollback_preserved'],'non-atomic fault')
            elif k=='forge-zero':
                yes(not o['success'] and old==new,'illegal typed zero wrote W/B')
                raw=bytes.fromhex(old['private']);want,nb,_=expected_proposal(raw,old['tick']);yes(want[0]==1,'unit had no real proposal')
                take(pid,b'P'+short(old['tick']),struct.pack('>Bhh',*want)+nb);take(pid,b'\0',b'')
                counts['P']+=1;counts['ack']+=1
            elif k=='prepare':
                yes(o['success'] and old==new and staged is None,'unexpected staged rejection')
                raw=bytes.fromhex(old['private']);want,nb,plan=expected_proposal(raw,old['tick'])
                yes(want[0]==1 and want[2]>0,'stale candidate not ordinarily actionable')
                take(pid,b'P'+short(old['tick']),struct.pack('>Bhh',*want)+nb);counts['P']+=1;staged=old
            elif k=='submit-prepared':
                yes(staged is not None and not o['success'] and 'stale W/B cursor' in o['rejected'] and old==new and old['W']==staged['W'] and old['evidence_epoch']>staged['evidence_epoch'] and old['B']>staged['B'],'wrong rejection not invalidated prior legal candidate')
                take(pid,b'\0',b'');counts['ack']+=1;counts['stale']+=1;staged=None
            elif k in ('replay-exact','duplicate'):
                yes(o['success'] and o['historical'] and old==new,'historical returned new permission')
            elif k=='conflict-commitments':
                yes(not o['success'] and old==new and o['rejected']=='duplicate changed private material','wrong historical changed teacher rejection')
                changed=o['request_token'];original=teacher_tokens[changed['key']]
                full,sem=canonical_teacher(bytes.fromhex(changed['source']))
                oldfull,oldsem=canonical_teacher(bytes.fromhex(original['source']))
                yes(full.hex()==changed['source'] and get(sem,12)==changed['value'] and all(get(sem,j)>=changed['tick'] for j in (2,8)) and oldfull!=full and oldsem!=sem and
                    {k:v for k,v in changed.items() if k not in ('source','value')}=={k:v for k,v in original.items() if k not in ('source','value')},'not same historical K and another lawful semantic teacher material')
            elif k in ('bad-scope','conflict','legacy-fence','legacy-profile','other-profile'):
                yes(not o['success'] and old==new,'invalid scope changed state')
                if k=='legacy-fence':yes(o['legacy_insert_attempts']==o['legacy_trigger_hits']==1 and o['rejected']=='retired legacy writer fenced','old SQL fence not actually exercised')
                if k=='other-profile':yes(o['rejected']=='incompatible private profile refused','wrong cross profile rejection')
            elif k in ('serve-next','fault-serve-next','finish-service','propose') and not o['success']:
                yes(old==new and o['rejected'] in ('V02 serve-next requires ready service phase',
                    'V02 finish-service requires closed state or completed service leg',
                    'fresh post-teaching R required for already-at-goal commitment'),'preflight rejection altered authority or wrong reason')
            elif k in ('finish-service','inspect') or o.get('already_at_tick'):
                yes(o['success'] and old==new,'trusted macro altered authority itself')
            else:raise ValueError(f'unmatched command {k} {key}')
        yes(pid is None and staged is None and prev==batch['final'] and ix==len(wires),'unmatched true pid/IPC/operation')
    yes(seen==set(expected) and all(n==1 for n in teachers.values()),'unbacked composite receipt')
    return dict(counts)

def batches(goals,quota,keep,stale,fault):
    # Formal teacher inputs and authorization arms only; no window selected here.
    a=[]
    if fault:a.extend([cmd('legacy-fence'),cmd('other-profile')])
    a+= [cmd('boot'),cmd('clock','c1',tick=1),cmd('sense','initial'),cmd('propose','cal-p'),cmd('follow-deadline','cal-dwell'),
         cmd('propose','cal-brake'),cmd('clock','post-peak',tick=77),cmd('sense','peak'),cmd('propose','return-p'),cmd('follow-deadline','return-dwell'),
         cmd('propose','return-brake'),cmd('clock','post-return',tick=153),cmd('sense','return'),cmd('teach-commitments','teach-once',goals=goals,quota=quota)]
    if not keep:
        if stale:a.append(cmd('prepare','prewithdraw-proposal'))
        a.append(cmd('revoke','withdraw'))
        if stale:a.append(cmd('submit-prepared','stale-submit'))
    a.append(cmd('stop'))
    b=[cmd('clock','offline-one',tick=158),cmd('clock','offline-two',tick=159),cmd('boot'),cmd('sense','fresh')]
    if fault:b.append(cmd('bad-scope','wrong-owner'))
    b.extend([cmd('fault-serve-next' if fault else 'serve-next','serve-one'),cmd('finish-service','finish-one',tick=277),cmd('stop')])
    c=[cmd('boot'),cmd('serve-next','serve-two'),cmd('finish-service','finish-two',tick=277),cmd('stop')]
    return a,b,c
def sanitize(r):
    return {k:([dict((i,v) for i,v in z.items() if i not in ('born_pid','exited_pid','teacher_pid')) for z in val] if k=='ops'
               else [dict((i,v) for i,v in z.items() if i!='pid') for z in val] if k=='wires' else val) for k,val in r.items() if k!='writer_pid'}

def verify_sources(assets):
    # The added private codec/World compatibility layer intentionally changes.
    yes(all(hx((ROOT/k).read_bytes())==v for k,v in PINS_NEW.items()),'pinned physical source drift')
    yes(hx((ROOT/'native/world/continuous_individual.hpp').read_bytes())=='34b4e0605831c4e8245bf16935f683ab3d253bc9576bd3d43a2b1620bd41550f','old private codec drift')
    verify_assets(assets);yes(hx(VMAT.read_bytes())==MATERIAL_HASH and hx(MAT.read_bytes())==MAT_HASH and hx(GEO.read_bytes())==GEOM_HASH,'authored material pin')

def run(binary,assets,out):
    # Formal driver deliberately not invoked by disjoint unit tests.
    yes(len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_AS)==(536870912,536870912) and resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'locked budget')
    verify_sources(assets);out.mkdir(mode=0o700,exist_ok=False);results=[];pids=set();dbhash={}
    defs=[(400,True,800,False),(800,True,800,False),(400,True,400,False),(400,False,800,False),(800,False,800,False),(400,True,400,True)]
    for ix,(density,keep,quota,overlap) in enumerate(defs):
        instance=f'V02-world-{ix:02}';path=out/(instance+'.sqlite')
        goals=[dict(id=11,goal=835 if overlap else 916,deadline=236,value=1),
               dict(id=97,goal=837 if overlap else 753,deadline=276,value=2)]
        warm,cold,second=batches(goals,quota,keep,ix==3,ix==0);native=[]
        def batch(tag,ops):
            q=dict(profile='V02',instance=instance,material=f'uniform-{density}',create=tag=='warm',ops=ops)
            prefix=out/(instance+'-'+tag);Path(str(prefix)+'-request.json').write_text(jdump(q))
            p=invoke(binary,assets,path,q)
            for suffix,data in (('-stdout.json',p.stdout),('-stderr.txt',p.stderr)):
                Path(str(prefix)+suffix).write_bytes(data)
            yes(p.returncode==0,'native V02 failed '+p.stderr.decode());r=json.loads(p.stdout)
            pid=r['writer_pid'];local={w['pid'] for w in r['wires']}
            yes(pid not in pids and pid>0 and not pids&local and pid not in local and len(local)==(2 if tag=='warm' else 1),'real new writer/person')
            pids.add(pid);pids.update(local)
            if native:yes(native[-1]['final']==r['initial'],'restart W/B/identity drift')
            native.append(r)
            return r
        batch('warm',warm)
        if ix==0:
            old=next(o for o in native[0]['ops'] if o['op']=='teach-commitments')
            cold=[cmd('replay-exact','historic-teacher',token=old['request_token']),
                  cmd('conflict-commitments','altered-historic-teacher',token=old['request_token'],goals=[dict(goals[0],value=3),goals[1]],quota=quota)]+cold
        r=batch('cold',cold);more=next(o for o in r['ops'] if o['op']=='finish-service')['more']
        if more:
            r=batch('second',second)
            yes(not next(o for o in r['ops'] if o['op']=='finish-service')['more'],'more than two bounded service legs')
        # Source/physics and exact reference audit after all legitimate execution,
        # no reference values fed to native driver; condition more comes from committed B.
        a=read_db(path,instance,density,2);x=audit_composite(a);wires=audit_wires(native,x)
        x.pop('wire_expect')
        final=raw_state(a['states'][x['W']][0]);yes(final[0]==277 and abs(final[2])<1e-12,'final stopped world clock')
        rawB=bytes.fromhex(x['final_B']);yes(rawB[41]==4 and get(rawB,48)<=quota and (rawB[42].bit_count()==len(x['credits'])),'closed / actual quota and credit')
        yes(a['segment_cost']['calibration']['J']==4 and 200*a['segment_cost']['target']['J']==get(rawB,48),'true actual J vs private debit')
        rest=[raw_state(v[0]) for v in a['states'].values() if raw_state(v[0])[0]==152][-1];close(rest[1],2.);close(rest[2],0.)
        actual=x['counts'];yes(sum(v['value'] for v in x['credits'])==value(rawB,rawB[42]),'credit once')
        earn=sum(v['value'] for v in x['credits'])
        yes([y['mm'] for y in x['reads'][:4]]==[835,998 if density==400 else 917,835,835],'lawful own calibration/return/cold reading')
        yes(all(abs(r['volume']-.003830215854575)<1e-13 and abs(r['min_local']+.165)<1e-12 and abs(r['sleeve_top']-.156846115)<1e-6 and abs(r['mass']-a['mass'])<1e-12 for r in native),'source material')
        dbhash[path.name]=hx(path.read_bytes())
        results.append(dict(instance=instance,density=density,retained=keep,quota_mNs=quota,goals=goals,
                            reached=len(x['credits']),earned=earn,world_steps=x['W']-1,impulses=a['impulses'],coasts=a['coasts'],
                            cost=a['segment_cost'],final_z=final[1],final_v=final[2],private=x,wire_audit=wires,
                            physical_rows=a['physical'],native=[sanitize(r) for r in native],db_sha=dbhash[path.name]))
    # Hard engineering denominators; legitimate unexplained prediction failure is
    # retained truth, not a reason to silently re-score or run more roots.
    got=[(v['reached'],v['earned']) for v in results]
    expected=[(2,3),(1,2),(1,2),(0,0),(0,0),(2,3)]
    yes(got==expected,'registered finite commitment truth outcome')
    ys=results;yes([v['world_steps'] for v in ys]==[20,16,16,12,12,12] and [v['private']['B'] for v in ys]==[16,13,13,11,11,10],'registered W/B scopes')
    yes([v['impulses'] for v in ys]==[8,6,6,4,4,4] and sum(v['coasts'] for v in ys)==56 and len(pids)==32,'registered nonzero J/clock/process denominator')
    total=Counter()
    for y in ys:total.update(y['wire_audit'])
    yes(dict(total)=={'bytes':9141,'boot':13,'P':39,'R':28,'T':6,'teachers':6,'ack':73,'stale':1},'registered actual actor/teacher IPC denominator')
    yes(ys[3]['native'][1]['wires']==ys[4]['native'][1]['wires'],'revoked current cold complete wire equivalence')
    for density in (400,800):
        prefixes=[[(r['kind'],r['J_mNs'],r['state_hex']) for r in y['physical_rows'][:11]] for y in ys if y['density']==density]
        yes(all(p==prefixes[0] for p in prefixes),'same-density calibration/offscreen prefix mismatch')
    yes(sum(sum(y['private']['counts'].values()) for y in ys)==130,'composite denominator')
    verify_sources(assets)
    return dict(schema='I2-V02.1',registered_engineering=True,worlds=results,actual_credit_count=sum(x[0] for x in got),
                actual_value=sum(x[1] for x in got),total_commitments=12,total_external_value=18,
                frozen_sources=PINS_NEW,asset_pins=ASSETS,material_sha=MATERIAL_HASH,closed_db_hashes=dbhash,
                accounting=dict(world_steps=88,coasts=56,nonzero_J=32,calibration_J=24,service_J=8,B_revisions=74,
                                composite=130,B_only=42,distinct_pids=len(pids),wires=dict(total),conservative_scratch_mib=32))

if __name__=='__main__':
    yes(len(sys.argv)==5 and sys.argv[4]=='V02_FROZEN_FORMAL','explicit phase authorization required')
    print(jdump(run(*(Path(x).resolve() for x in sys.argv[1:4]))))
