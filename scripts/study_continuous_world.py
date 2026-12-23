"""V01 four actual life-lines with a common native World; independent SI and exact private provenance audit."""
import json,os,resource,math,struct,sys
from pathlib import Path
from contextlib import closing
from collections import Counter
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes
from .study_world_observer import hx,jdump,checkpins,PINS
from .study_g2_short_sensor import verify_assets,ASSETS,G2PINS
from .study_mounted_linear_body import ROOT,MAT,GEO,MAT_HASH,GEOM_HASH,ROLE,SHAPE,canon,f,snap
from .study_world_cutover import H,n
from .world_individual_cli import invoke,VMAT

MATERIAL_HASH='674ee20bcbafeb6d44b83b661a9f7c87e7abf34ab127a47255f567108da15e0d'
PINS_NEW={**PINS,**G2PINS,'native/world/mounted_linear_body.hpp':'b57c10994af2c1315d74fad5bfd2a267d535b4c7de74172e405de5f07d67ef4e','native/world/g2_body_properties.hpp':'3882382a67ab26524bc15ca6d3707c70907f88a3483794b081d8ffca5a63a413','native/world/world_coast_cutover.hpp':'76327faa13deda9c4cd732faa367bec1d109861c235754bf7c57ab70a8db3fa3','native/world/gravity.hpp':'fcd0fafeb25298598ba9c21febacebaf9e131e63b7cc9395f09ef400f5d55c81','native/world/history.hpp':'16ac09c1df180d3bc9f9d9c3f8db23170c007dd0edc3668287c730f1050e504d'}
RULE=b'I2V01.single-native-bounded.v1'
def close(x,y,tol=1e-12):yes(math.isfinite(x) and abs(x-y)<=tol,'independent SI mismatch')
def cmd(op,key=None,**kw):return dict(op=op,key=key or op,**kw)
def batches(density,retained):
    # Only authorization arm changes commands. The retained cold clock path does not know density.
    a=[]
    if density==400 and retained:a.extend([cmd('legacy-fence'),cmd('legacy-profile')])
    a.extend([cmd('boot'),cmd('clock','c1',tick=1),cmd('sense','initial'),cmd('propose','cal-p'),cmd('follow-deadline','cal-dwell')])
    if density==400 and retained:a.append(cmd('sense-only','early-peak'))
    a.extend([cmd('propose','cal-brake'),cmd('clock','post-peak',tick=77),cmd('sense','peak'),cmd('propose','return-p'),
              cmd('follow-deadline','return-dwell'),cmd('propose','return-brake'),cmd('clock','post-return',tick=153),cmd('sense','return'),cmd('teach','teach-once',goal=917)])
    if not retained:
        if density==400:a.extend([cmd('prepare','prewithdraw-proposal'),cmd('revoke','withdraw-peak'),cmd('submit-prepared','stale-submit')])
        else:a.append(cmd('revoke','withdraw-peak'))
    a.append(cmd('stop'))
    b=[cmd('clock','offline-first',tick=158),cmd('clock','offline-last',tick=159),cmd('boot'),cmd('sense','fresh')]
    if density==400 and retained:b.append(cmd('bad-scope','wrong-owner'))
    b.append(cmd('fault-propose' if density==400 and retained else 'propose','target-action'))
    if retained:b.extend([cmd('follow-deadline','target-dwell'),cmd('propose','target-brake')])
    b.extend([cmd('clock-until','final-state',tick=234),cmd('clock','final-delivery',tick=235),cmd('sense','terminal')])
    if density==400 and retained:b.extend([cmd('duplicate','replay-target',of='target-action'),cmd('conflict','changed-clock',of='final-delivery')])
    b.append(cmd('stop'));return a,b
def bdecode(b):
    yes(len(b)==40 and b[0]==1 and b[3]==0 and b[22:24]==b'\0\0','B codec')
    q=struct.unpack_from('>9h',b,4);lo,hi=struct.unpack_from('>dd',b,24)
    return dict(phase=b[1],peak_valid=b[2],q0=q[0],peak=q[1],rest=q[2],fresh=q[3],terminal=q[4],goal=q[5],pending=q[6],dwell=q[7],deadline=q[8],beta=(lo,hi))
def initial_b():
    return bytes((1,0,0,0))+struct.pack('>9h',-1,-1,-1,-1,-1,-1,0,0,0)+b'\0\0'+f(.25)+f(1.)
def ticket(epoch,instance,body,root,w,st,b,bd,ee,ge,version=1):
    domain=b'V02' if version==2 else b'V01'
    material=canon(epoch,instance,domain+b'-person/'+instance,body,domain+b'-private/'+instance,root,st[1],n(1),n(w),n(w),n(st[0]),n(b),bd,n(ee),n(ge))
    return material,H(material)
def raw_state(b):return struct.unpack('>iddd',b)
def read_db(p,instance,density,version=1):
    rule=b'I2V02.two-commitments.v1' if version==2 else RULE
    with closing(readonly(p)) as db:
        yes(db.execute('pragma integrity_check').fetchall()==[('ok',)] and db.execute('pragma page_size').fetchone()[0]<=4096 and db.execute('pragma page_count').fetchone()[0]<=64,'world db bound')
        r=db.execute('SELECT * FROM history').fetchall();con=db.execute('SELECT * FROM o9_contract').fetchall();w=db.execute('SELECT * FROM o9_events ORDER BY id').fetchall();j=db.execute('SELECT * FROM v01_commit ORDER BY seq').fetchall()
    yes(len(r)==len(con)==1 and r[0][:3]==(1,0,1),'single original rooted authority')
    inst=instance.encode();body=f'V01-authored-short-pin-rho{density}'.encode();mat=MATERIAL_HASH.encode()
    bind=H(rule,inst,body,mat,n(density),ROLE,SHAPE,b'96/1m/world-z/Gravity60.v1')
    s0=snap(0,2.,0.,0.);asset=hx(b'wf1-gravity60-v1/'+bind+s0).encode()
    root=hx(asset+b'1/0/1'+s0+hx(b'root').encode()+hx(asset).encode()).encode()
    yes(r[0][3:]==(s0,b'root',asset,root),'original Gravity60 root hash')
    # Binding explicit mass value decoded from composite cfg using length-prefix (not given to actor).
    cfg=con[0][1];fields=[];p0=0
    while p0<len(cfg):
        k=struct.unpack_from('>I',cfg,p0)[0];p0+=4;fields.append(cfg[p0:p0+k]);p0+=k
    mass=struct.unpack('>d',fields[7])[0]
    close(mass,density*.003830215854575,4e-12)
    yes(cfg==canon(rule,bind,asset,root,ROLE,SHAPE,mat,f(mass),body,n(96),b'fixed-pose/wf1-gravity60-v1/plane-z1m') and con[0][2]==H(cfg),'native material/profile contract')
    epoch=con[0][2];states={1:(s0,root)};byid={}
    impulse=0;positive=0.;negative=0.;coasts=0;cost={k:{"J":0,"abs_impulse_Ns":0.,"positive_work_J":0.,"negative_work_J":0.} for k in ("calibration","target")};physical=[]
    for row in w:
        id,pa,br,kind,J,raw,key,pay,dig,rc=row;old,od=states[pa];t,z,v,g=raw_state(old);tn,zn,vn,gn=raw_state(raw)
        yes((id,pa,br)==(len(states)+1,len(states),1) and gn==g==0,'not one immutable physics parent chain')
        if kind==b'C':
            dt=(tn-t)/60.;yes(tn>t and J==0,'invalid real clock');close(zn,z+dt*v);close(vn,v);coasts+=1
        else:
            yes(kind==b'J' and abs(J)==200 and tn==t,'zero typed or non-SI impulse');close(zn,z);close(vn,v+(J/1000.)/mass);impulse+=1
            work=.5*mass*(vn*vn-v*v);positive+=max(0.,work);negative+=min(0.,work)
            segment=cost["calibration" if tn<159 else "target"];segment["J"]+=1;segment["abs_impulse_Ns"]+=.2;segment["positive_work_J"]+=max(0.,work);segment["negative_work_J"]+=min(0.,work)
        close(zn,zn);yes(zn-.165>1 and zn-.165-.156846115>1.3,'free-space violation')
        yes(dig==H(epoch,n(id),n(pa),n(1),od,kind,n(J),raw,key,pay),'W digest')
        rc0=H(epoch,dig,pay,f(J/1000.),f(mass*(vn-v)),f(.5*mass*(vn*vn-v*v)))
        yes(rc==rc0,'original physical receipt drift');states[id]=(raw,dig);byid[id]=row
        physical.append(dict(id=id,parent=pa,kind=kind.decode(),tick=tn,J_mNs=J,state_hex=raw.hex(),digest=dig.decode(),physical_receipt=rc.decode(),delta_p_Ns=mass*(vn-v),signed_work_J=.5*mass*(vn*vn-v*v)))
    return {'root':root,'epoch':epoch,'mass':mass,'body':body,'instance':inst,'states':states,'byid':byid,'journal':j,'coasts':coasts,'impulses':impulse,'positive_work_J':positive,'negative_work_J':negative,'physical':physical,'segment_cost':cost}

def audit_composite(a,teaching_goal=917):
    root,epoch,body,instance=a['root'],a['epoch'],a['body'],a['instance'];states=a['states'];byid=a['byid'];b0=initial_b()
    oldb=0;oldw=1;bd=H(epoch,b'V01.B0',b0);rawB=b0;peak=b'';ee=1;ge=0;parent=H(epoch,b'V01.commit-root');counts=Counter();readings=[];candidates=[]
    for index,r in enumerate(a['journal'],1):
        seq,ow,nw,ob,nb,ne,ng,key,kind,owner,source,intent,candidate,raw,newbd,np,dig,prev,value=r
        yes((seq,ow,ob,prev)==(index,oldw,oldb,parent),'composite ancestor order')
        old_state=raw_state(states[ow][0]);tick=old_state[0]
        tm,tag=ticket(epoch,instance,body,root,ow,(tick,states[ow][1]),ob,bd,ee,ge)
        yes(intent==canon(tm,tag,kind,n(value),owner,source,key),'historical W/B authority/payload')
        yes((owner==b'clock' if kind==b'C' else owner==b'teacher/'+instance if kind==b'T' else owner==b'steward/'+instance if kind==b'X' else owner==b'V01-person/'+instance),'private request owner')
        old=bdecode(rawB);nW=ow;nextB=bytearray(rawB);p=old['phase'];expected_source=b'';new_peak=peak;next_ee=ee;next_ge=ge;actual_kind=None;arg=0
        def put(k,value):struct.pack_into('>h',nextB,k,value)
        if kind==b'C':
            yes(candidate==raw==b'' and source==b'' and value>tick and (not old['pending'] or value<=old['deadline']),'clock must obey sealed brake horizon')
            actual_kind=b'C';arg=value;nW+=1
        elif kind==b'R':
            row=byid[ow];pid=row[1];st=raw_state(states[pid][0]);yes(row[3]==b'C' and st[0]+1==tick,'not exact delayed source')
            # Native mesh mount is fixed lower cap-center: independent geometry reference -.165 m.
            mm=math.floor(abs(st[1]-.165-1.)*1000+.5);packet=b'\1'+struct.pack('>H',mm)
            expected_source=H(epoch,tag,states[pid][1],states[ow][1],n(tick-1),n(tick),packet);yes(expected_source==source,'wrong exact post-brake provenance')
            if p==0:put(4,mm);nextB[1]=1
            elif p==3:
                delta=mm-old['q0'];lo=max(.25,math.nextafter((delta-1)/250.,-math.inf));hi=min(1.,math.nextafter((delta+1)/250.,math.inf))
                yes(lo<=hi,'empty learned range');put(6,mm);nextB[1]=4;nextB[2]=1;struct.pack_into('>dd',nextB,24,lo,hi);new_peak=source
                yes(byid[pid][3]==b'J' and byid[pid][4]==-200,'peak must be post brake')
            elif p==6:
                put(8,mm);nextB[1]=7;yes(byid[pid][3]==b'J' and byid[pid][4]==200,'rest must be post brake')
            elif p==8:put(10,mm);nextB[1]=9
            elif p==11:put(12,mm);nextB[1]=12
            else:raise ValueError('unexpected legal sample phase')
            yes(candidate==bytes(nextB),'sample update not own projected receipt');readings.append((p,tick,mm,source.decode()))
        elif kind==b'T':
            yes(p==7 and old['goal']==-1 and ng==1 and value==teaching_goal and source==b'','not single external numeric goal')
            put(14,value);nextB[1]=8;next_ge+=1;yes(candidate==bytes(nextB),'teacher recipient did not seal B')
        elif kind==b'X':
            yes(p==8 and source==peak and bool(peak) and candidate==b'','not that individual peak right')
            put(6,-1);nextB[2]=0;struct.pack_into('>dd',nextB,24,.25,1.);new_peak=b'';next_ee+=1
        elif kind==b'P':
            yes(source==b'' and len(candidate)==45,'unbound actual typed candidate')
            k,J,dwell=struct.unpack('>Bhh',candidate[:5])
            if p in (1,4):
                want=(1,200 if p==1 else -200,75);nextB[1]=2 if p==1 else 5
            elif p in (2,5,10):
                yes(old['deadline']==tick and old['pending']!=0,'brake at wrong time');want=(1,-old['pending'],0);nextB[1]={2:3,5:6,10:11}[p]
            elif p in (8,9):
                mm=old['rest'] if p==8 else old['fresh'];goal=old['goal'];lo,hi=250,1000
                if old['peak_valid']:lo=max(lo,4*(old['peak']-old['q0']-1));hi=min(hi,4*(old['peak']-old['q0']+1))
                want=(0,0,0)
                if abs(mm-goal)+.5>4:
                    for dt in (37,75):
                        for x in (200,-200):
                            if 120000*(mm-goal)-60000+2*min(x*dt*lo,x*dt*hi)>=-480000 and 120000*(mm-goal)+60000+2*max(x*dt*lo,x*dt*hi)<=480000:
                                want=(1,x,dt);break
                        if want[0]:break
                nextB[1]=10 if want[0] else 11
                candidates.append(dict(phase=p,kind=k,impulse_mNs=J,selected_dwell=dwell,before=rawB.hex(),tick=tick))
            else:raise ValueError('illegal phase proposal')
            yes((k,J,dwell)==want,'independent strong same-information action mismatch')
            if k:
                yes(abs(J)==200,'typed zero J');actual_kind=b'J';arg=J;nW+=1
                if dwell:put(16,J);put(18,dwell);put(20,tick+dwell)
                else:put(16,0);put(18,0);put(20,0)
            yes(candidate[5:]==bytes(nextB),'private state not bound to actual action')
        else:raise ValueError('unknown composite operation')
        yes(nw==nW and nb==ob+(kind!=b'C') and ne==next_ee and ng==next_ge and np==new_peak,'semantic W/B split or epoch drift')
        wr=b''
        if actual_kind:
            row=byid[nw];yes(row[3]==actual_kind and row[6]==key and (row[4]==arg if actual_kind==b'J' else raw_state(row[5])[0]==arg),'actual W effect not chosen legal candidate')
            pay=canon(b'V01.physical-intent',intent,hx(candidate).encode(),hx(raw).encode(),n(nb),kind)
            yes(row[7]==pay,'physical digest did not bind candidate B hash');wr=row[9]
        if kind!=b'C':
            yes(raw==bytes(nextB),'new private snapshot drift')
            expectbd=H(epoch,bd,raw,states[ow][1],states[nw][1],key,kind,source,np,n(nb),n(ne),n(ng))
        else:expectbd=bd
        yes(newbd==expectbd,'wrong B ancestry')
        expected=H(epoch,prev,n(seq),key,intent,hx(candidate).encode(),states[ow][1],states[nw][1],wr,n(ob),n(nb),newbd,n(ne),n(ng),np)
        yes(dig==expected,'composite receipt hash drift')
        counts[kind.decode()]+=1;oldw=nw;oldb=nb;bd=newbd;ee=ne;ge=ng;peak=np;parent=dig
        if raw:rawB=raw
    yes(oldw==len(states),'unreferenced W rows')
    return dict(W=oldw,B=oldb,receipt=parent.decode(),counts=dict(counts),final_B=bdecode(rawB),readings=readings,decision=candidates)
def audit_wires(native,a):
    # Monitor is not the actor. Independently bind every actual IPC cell and ack to archived legal state/proposal.
    rows={r[7].decode():r for r in a['journal']};epoch=a['epoch'];b0=initial_b()
    bs={0:(b0,H(epoch,b'V01.B0',b0),1,0,b'')}
    for r in a['journal']:
        if r[4]>r[3]:bs[r[4]]=(r[13],r[14],r[5],r[6],r[15])
    def snapcheck(s):
        raw,tag,ee,ge,peak=bs[s['B']];w,d=a['states'][s['W']];t,x,v,g=raw_state(w)
        yes(s['private']==raw.hex() and s['Bdigest']==tag.decode() and s['evidence_epoch']==ee and s['goal_epoch']==ge and s['peak']==peak.decode() and s['Wdigest']==d.decode() and s['Wgen']==s['W'] and s['tick']==t,'monitor not persisted true W/B')
        close(s['z'],x);close(s['v'],v);close(s['g'],g)
    seen=set();proposals=0;reads=0;acks=0;teachers=0;stale=0
    for run in native:
        ix=0;wires=run['wires'];pid=None;pending=None;prior=run['initial'];snapcheck(prior)
        def consume(who,i,o):
            nonlocal ix
            yes(ix<len(wires),'missing actual IPC cell');x=wires[ix];ix+=1
            yes(x['pid']==who and bytes.fromhex(x['in'])==i and bytes.fromhex(x['out'])==o,'actual individual/teacher wire not bound to persisted candidate')
        def short(x):return struct.pack('>h',x)
        for op in run['ops']:
            k=op['op'];key=op['key'];old=op['before'];new=op['after'];snapcheck(old);snapcheck(new);yes(old==prior,'operator did not continue current held W/B');prior=new
            row=rows.get(key)
            if row:
                yes(op['success'] and key not in seen and (row[1],row[3],row[2],row[4])==(old['W'],old['B'],new['W'],new['B']) and op.get('receipt')==row[16].decode(),'native operation receipt mismatch');seen.add(key)
            if k=='boot':
                yes(pid is None,'duplicate resident start');pid=op['born_pid'];consume(pid,b'B'+bytes.fromhex(old['private']),b'\1')
            elif k=='stop':yes(pid==op['exited_pid'] and pending is None,'real resident lifetime damaged');pid=None
            elif k=='sense' and op['success']:
                yes(row is not None and row[8]==b'R' and row[10].decode()==op['source'],'not own committed sensor receipt')
                consume(pid,b'R'+bytes.fromhex(op['packet'])+short(old['tick']),row[12]);consume(pid,b'\1',b'');reads+=1;acks+=1
            elif k=='teach' and op['success']:
                yes(row is not None and row[8]==b'T','teacher receipt missing');g=short(row[-1]);tp=op['teacher_pid'];yes(tp!=pid,'teacher not independent')
                consume(tp,g,g);consume(pid,b'T'+g,row[12]);consume(pid,b'\1',b'');acks+=1;teachers+=1
            elif k in ('propose','fault-propose') and op['success']:
                yes(row is not None and row[8]==b'P','missing actual action receipt')
                c=row[12];kind,j,dwell=struct.unpack('>Bhh',c[:5]);yes((kind,j,dwell)==(op['proposal_kind'],op['proposal_J_mNs'],op['proposal_dwell']),'monitor choice mismatch')
                consume(pid,b'P'+short(old['tick']),c);consume(pid,b'\1',b'');proposals+=1;acks+=1
            elif (k=='prepare' and op['success']) or k=='forge-zero':
                yes(pending is None and row is None and pid is not None,'stale candidate improperly committed')
                b=bdecode(bytes.fromhex(old['private']));lo=max(250,4*(b['peak']-b['q0']-1));hi=min(1000,4*(b['peak']-b['q0']+1));mm=b['fresh'] if b['phase']==9 else b['rest'];goal=b['goal'];want=(0,0,0)
                for dt in (37,75):
                    for j in (200,-200):
                        if 120000*(mm-goal)-60000+2*min(j*dt*lo,j*dt*hi)>=-480000 and 120000*(mm-goal)+60000+2*max(j*dt*lo,j*dt*hi)<=480000:
                            want=(1,j,dt);break
                    if want[0]:break
                yes(want[0]==1,'stale proposal did not have valid actionable preceding belief')
                candidate=bytearray(bytes.fromhex(old['private']));candidate[1]=10
                struct.pack_into('>hhh',candidate,16,want[1],want[2],old['tick']+want[2])
                consume(pid,b'P'+short(old['tick']),struct.pack('>Bhh',*want)+candidate);proposals+=1
                if k=='forge-zero':
                    yes(not op['success'] and old==new,'typed zero J changed state');consume(pid,b'\0',b'');acks+=1
                else:pending=old
            elif k=='submit-prepared':
                yes(pending is not None and not op['success'] and old['W']==pending['W'] and old['B']>pending['B'] and old['evidence_epoch']>pending['evidence_epoch'],'not genuine invalidated proposal with W unchanged')
                consume(pid,b'\0',b'');pending=None;acks+=1;stale+=1
        yes(pid is None and pending is None and ix==len(wires) and prior==run['final'],'unmatched private wire/ack/lifecycle')
    yes(seen==set(rows),'committed row without actual native operation')
    return dict(actor_proposals=proposals,legal_reads=reads,acknowledgments=acks,teacher_deliveries=teachers,stale_candidates=stale)
def run(binary,assets,out):
    yes(len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_AS)==(536870912,536870912) and resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'locked budget')
    yes(all(hx((ROOT/k).read_bytes())==v for k,v in PINS_NEW.items()),"pinned source drift");verify_assets(assets);yes(hx(VMAT.read_bytes())==MATERIAL_HASH and hx(MAT.read_bytes())==MAT_HASH and hx(GEO.read_bytes())==GEOM_HASH,'wrong material pins')
    out.mkdir(mode=0o700,exist_ok=False)
    results=[];ids=set();allwire=0;dbhash={};rawcounts=0;actorcalls=0
    for d in (400,800):
        for keep in (True,False):
            instance='V01-world-%02d'%len(results);path=out/(instance+'.sqlite');warm,cold=batches(d,keep);native=[]
            for tag,ops in [('warm',warm),('cold',cold)]:
                if tag=='cold' and d==400 and keep:
                    teacher=next(x for x in native[0]['ops'] if x['key']=='teach-once')
                    ops=[cmd('replay-exact','historical-teacher',token=teacher['request_token'])]+list(ops)
                q=dict(instance=instance,material='uniform-'+str(d),create=tag=='warm',ops=ops);p=invoke(binary,assets,path,q)
                prefix=out/(instance+'-'+tag)
                for suffix,data in (('-request.json',jdump(q).encode()),('-stdout.json',p.stdout),('-stderr.txt',p.stderr)):
                    if len(data)>131072:
                        (out/'overflow.txt').write_bytes(data);raise ValueError('private custody bound')
                    Path(str(prefix)+suffix).write_bytes(data)
                yes(p.returncode==0,'native V01 failed: '+p.stderr.decode());r=json.loads(p.stdout);native.append(r)
                yes(r['writer_pid']>0 and r['writer_pid'] not in ids,'writer was not genuinely new');ids.add(r['writer_pid'])
                local={x['pid'] for x in r['wires']};yes(not ids&local and len(local)==(2 if tag=='warm' else 1),'warm/teacher/cold process scope');ids|=local
                allwire+=sum((len(x['in'])+len(x['out']))//2 for x in r['wires'])
                yes(len(r['ops'])==len(ops),'operation result count')
                for instruction,ob in zip(ops,r['ops']):
                    fail=instruction['op'] in ('legacy-fence','legacy-profile','sense-only','submit-prepared','bad-scope','conflict')
                    yes(ob['success']!=fail,'registered V01 typed action/denial: '+str(ob))
                    if fail or instruction['op'] in ('duplicate','replay-exact','prepare','stop','boot') or ob.get('already_at_tick'):
                        yes(ob['before']==ob['after'],'rejection/uncommitted proposal/history changed W/B')
                    if fail and instruction['op']=='legacy-fence':yes(ob['legacy_insert_attempts']==ob['legacy_trigger_hits']==1 and ob['rejected']=='retired legacy writer fenced','legacy writer not SQL fenced')
                    if fail and instruction['op']=='legacy-profile':yes(ob.get('legacy_profile_denied') and ob['rejected']=='incompatible legacy profile refused','wrong old profile acceptance')
                    if fail and instruction['op']=='submit-prepared':yes('stale W/B cursor' in ob['rejected'],'wrong rejection cause')
                    if instruction['op']=='revoke':yes(ob['after']['W']==ob['before']['W'] and ob['after']['B']==ob['before']['B']+1 and ob['after']['evidence_epoch']==ob['before']['evidence_epoch']+1,'withdrawal changed physics')
                    if instruction['op']=='fault-propose':
                        a=ob['rollback_witness'];yes(a[0]==a[4]+1 and a[1]==a[5]+1 and a[2]==a[6]+1 and a[3]==1 and a[7]==0 and ob['rollback_preserved'],'bad atomic fault witness')
                    if instruction['op'] in ('duplicate','replay-exact'):yes(ob['historical'],'exact request did not return history')
            yes(native[0]['final']==native[1]['initial'],'restart changed committed identity/W/B')
            # No new actor existed for the first two cold batch clocks. The sole boot occurs after real offline commits.
            cold_ops=[ob for ob in native[1]['ops'] if ob['op']!='replay-exact'];yes([ob['after']['tick'] for ob in cold_ops[:2]]==[158,159] and cold_ops[2]['before']['tick']==159 and cold_ops[2]['op']=='boot','offline stage')
            a=read_db(path,instance,d);x=audit_composite(a);wire_audit=audit_wires(native,a)
            yes(all(abs(r['volume']-.003830215854575)<1e-13 and abs(r['min_local']+.165)<1e-12 and abs(r['sleeve_top']-.156846115)<1e-6 and abs(r['mass']-a['mass'])<1e-12 for r in native),'geometry or licensed material mismatch')
            final=raw_state(a['states'][x['W']][0]);yes(final[0]==235 and abs(final[2])<1e-12,'final clock/velocity')
            error=abs(abs(final[1]-.165-1.)*1000-917);yes((error<=4)==keep and len(x['decision'])==1,'registered target result')
            yes(x['decision'][0]['selected_dwell']==(37 if d==400 and keep else 75 if keep else 0),'wrong chosen actual menu window')
            yes(a['impulses']==(6 if keep else 4),'no zero-action physics')
            old=a['states'];rest=[raw_state(v[0]) for v in old.values() if raw_state(v[0])[0]==152][-1];close(rest[1],2);close(rest[2],0)
            yes([y[2] for y in x['readings'][:4]]==[835,998 if d==400 else 917,835,835] and x['readings'][-1][1]==235,'actual source ruler trajectory')
            last_row=a['byid'][x['W']];sample=a['byid'][last_row[1]]
            yes(raw_state(sample[5])[0]==234 and sample[3]==(b'J' if keep and d==800 else b'C'),'terminal exact post-brake or coast source')
            dbhash[path.name]=hx(path.read_bytes());rawcounts+=x['W']-1;actorcalls+=a['impulses']
            def sanitized(r):
                return {k:([dict((i,v) for i,v in z.items() if i not in ('born_pid','exited_pid','teacher_pid')) for z in val] if k=='ops' else [dict((i,v) for i,v in z.items() if i!='pid') for z in val] if k=='wires' else val) for k,val in r.items() if k!='writer_pid'}
            results.append(dict(instance=instance,density=d,retained=keep,world_steps=x['W']-1,truth_terminal_mm=abs(final[1]-.165-1.)*1000,error_mm=error,terminal_v_m_s=final[2],impulses=a['impulses'],coasts=a['coasts'],positive_work_J=a['positive_work_J'],negative_work_J=a['negative_work_J'],abs_impulse_Ns=.2*a['impulses'],
                                audit=x,wire_audit=wire_audit,physical_rows=a['physical'],segment_costs=a['segment_cost'],physics_prefix=[[row['kind'],row['J_mNs'],row['state_hex']] for row in a['physical'][:11]],sha=dbhash[path.name],native=[sanitized(r) for r in native]))
    yes(sum(x['wire_audit']['actor_proposals'] for x in results)==23 and sum(x['wire_audit']['legal_reads'] for x in results)==20 and sum(x['wire_audit']['acknowledgments'] for x in results)==47 and sum(x['wire_audit']['teacher_deliveries'] for x in results)==4 and sum(x['wire_audit']['stale_candidates'] for x in results)==1,'actual person IRC attempt denominator')
    yes(rawcounts==57 and actorcalls==20 and sum(x['coasts'] for x in results)==37 and len(ids)==20 and allwire==2595 and sum(sum(x['audit']['counts'].values()) for x in results)==85 and all(x['audit']['B']==12 for x in results),'registered full W/B/receipt denominator, wire/PID')
    z=[x for x in results if not x['retained']];yes(z[0]['audit']['decision'][0]['before']==z[1]['audit']['decision'][0]['before'] and z[0]['native'][1]['wires']==z[1]['native'][1]['wires'],'revoked complete cold private input/response not identical')
    for d in (400,800):
        p,q=[x for x in results if x['density']==d]
        yes(p['physics_prefix']==q['physics_prefix'] and p['audit']['readings'][:3]!=[] and [x[2] for x in p['audit']['readings'][:3]]==[x[2] for x in q['audit']['readings'][:3]],'calibration arms not equal physical readings')
    yes(all(hx((ROOT/k).read_bytes())==v for k,v in PINS_NEW.items()),"pinned source drift");verify_assets(assets)
    return dict(schema='I2-V01.1',status='ACCEPT_BOUNDED_SINGLE_AUTHORITY_INDIVIDUAL_INTEGRATION_ONLY',frozen_sources=PINS_NEW,asset_pins=ASSETS,material_sha=MATERIAL_HASH,worlds=results,closed_db_hashes=dbhash,
        accounting=dict(individual_worlds=4,actual_physics_steps=57,normal_coasts=37,nonzero_impulses=20,distinct_pids=20,actor_teacher_ipc_bytes=allwire,conservative_scratch_mib=16))
if __name__=='__main__':print(jdump(run(*(Path(x).resolve() for x in sys.argv[1:]))))
