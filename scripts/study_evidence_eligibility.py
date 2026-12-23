"""RO verify existing L04/L05 private seals and independently audit the new L06 permission ledger.
No A0 world is created or stepped. The existing source records are trusted audit inputs, not policy inputs.
"""
import os,sys,json,math,struct,subprocess,resource
from pathlib import Path
from contextlib import closing
from collections import Counter
from fractions import Fraction as F
from .study_active_gain import ROOT,PINS as A0_PINS,H,hx,i,jdump,s16,cap_bounds,train_check,read_all,near
from .study_dual_control import inspect,transformed,read_physics
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes

BASE=ROOT/'runs/private-world-receipts'
PINS=dict(A0_PINS,**{
    'native/world/active_gain.hpp':'d219b8824a3735ef514a83550004b48a55e41e4a8e7b2f575b60cbb1420380fb',
    'native/world/dual_control.hpp':'21b422a69aef60d14acead4d1090f85c94a0e9a7cd4f1d309e686e16309b1246',
    'scripts/study_active_gain.py':'d7d9254a959da919a33379ec33516ca2b7a145b8530ff71a716872697eb036d2',
    'scripts/study_dual_control.py':'e94d7c37127d8e5a9385328240cfc11d8e23f2c68b835542f82cb4437286f5f6',
    'docs/I1_L04_RESULTS.json':'96df4a61bd75d94cbde3d6408c4fec8d809cda1a0690695c41a45822e4e581b5',
    'docs/I1_L05_RESULTS.json':'5cac70e0358f0c787fbdddf7c2d575d9a0bf17ab1ba81942efb8fca356361ab2'})
MANIFEST={'l04':'f8ba3b7073618b0c05b801aeab11052f77601aee378542daef6bea315066108c','l05':'6d10c92ea66f262929e92d12e4bfa23e6b5f51ca7984facf317aeb214ced3ed9'}
NAMES={'P':'g1-+1-+1-primary-A','Z':'g1-+1-+1-already-A','C':'g1-+1--1-primary-A','X':'g1--1-+1-known-S'}
EXPECTED={'P':'86b694e21e2e31ed1d717cfbfbcc8ac5b0303f1b40fba5792cd1cba6537863cc','Z':'d1e6aef714a87735ff1a4a94fbd35b6cd5a42851dd4a7ca53eeb5744cb3da7b0','C':'cc8015c60a685e0e0f1f26562949574f90b01dc7e616b1fae414bb7bcc10df1b','X':'720d42050adb7728ccb6572928a4d52c47ac8732b8e8495bd8ba15d87b36b71e'}
SOURCE_EXPECT={'root-01':('c4698acb121b1f30c2e1731c9846552620ba19b4c0c90a665d7ba89295f59ece','af0c62724987bbf2d6461ddb334bded4177d8bd0bbe53bd7ddf14b059c4ae255'),'root-03':('1980fba3551d8d1e8f10ba37c538cd5c3aca2ff367c9276b16bad5a940b89a4b','98745c530479c5b269deab8c6c33a3cab6409629b5c477b67dc9f0c24cdbfc55')}
PURPOSE='L06-eligibility-v1'
def check_originals():
    yes(all(hx((ROOT/p).read_bytes())==h for p,h in PINS.items()),'pinned prior code/report drift')
    result={}
    for label,expected in MANIFEST.items():
        folder=BASE/label;mf=folder/'stage-manifest.json';yes(hx(mf.read_bytes())==expected,'prior custody manifest drift')
        v=json.loads(mf.read_bytes())
        rows=[(p,x['bytes'],x['sha256']) for p,x in v.items()] if label=='l04' else [(x['relative'],x['size'],x['sha256']) for x in v['files']]
        yes(len(rows)==(438 if label=='l04' else 392) and len({p for p,_,_ in rows})==len(rows),'prior custody count')
        seen={str(p.relative_to(folder)) for p in folder.rglob('*') if p.is_file() and p!=mf}
        yes(seen=={p for p,_,_ in rows},'prior custody missing/extra original')
        for p,size,sha in rows:
            q=folder/p;yes(q.is_file() and not q.is_symlink() and q.stat().st_size==size and hx(q.read_bytes())==sha,'original artifact changed')
        result[label]=dict(manifest=expected,files=len(rows),databases=sum(p.endswith('.sqlite') for p,_,_ in rows),bytes=sum(n for _,n,_ in rows))
    yes(sum(x['databases'] for x in result.values())==432,'prior original count')
    return result
def monitor(folder,seq):
    q,code,stdout,stderr=json.loads((folder/f'ipc-{seq:03}.json').read_bytes());yes(code==0 and not stderr,'prior native monitor identity');return q,json.loads(stdout)
def load_catalog():
    report4=json.loads((ROOT/'docs/I1_L04_RESULTS.json').read_bytes());report5=json.loads((ROOT/'docs/I1_L05_RESULTS.json').read_bytes())
    folder4=BASE/'l04/main-custody';folder5=BASE/'l05/main-custody';src={};sources=[];early=None;early_ids=None
    for number in (1,3):
        name=f'root-{number:02}';r=report4['cases'][number];p=folder4/(name+'-A.sqlite');q,native=monitor(folder4,4*number)
        yes(name==r['root'] and q['method']=='A' and (q['config']['actor_id'],q['config']['asset_id'],q['config']['body_id'],q['config']['sensor_id'])==('Learner','A0','Slider','Ruler'),'source scope')
        d=train_check(p,q['config'],'A',native);yes(jdump(d)==jdump(r['trained']['A']) and (d['physical_hash'],d['origin'])==SOURCE_EXPECT[name],'source not actual consumed L04 prior')
        e,tr,_,_=read_all(p,q['config']);lo,hi=d['gain_intervals'][1] if r['true_side']==1 else (-d['gain_intervals'][0][1],-d['gain_intervals'][0][0])
        src[name]=dict(name=name,sha=d['physical_hash'],origin=d['origin'],signed=d['final_gain'],lo=lo,hi=hi,m=r['true_mass_kg'],side=r['true_side'])
        evidence=H(b'L06.raw-observation.1',d['physical_hash'].encode(),d['origin'].encode(),b'Ruler',i(4),i(5),b'r4').decode()
        sources.append(dict(source=name,file=d['physical_hash'],receipt=d['origin'],evidence=evidence,withdrawable=number==1))
        if number==1:
            # Only the actually delivered PRE-withdrawn-source snapshot at t3, not the t5 48B memory with revoked r4/derived h.
            old=tr[1][4];early=(s16(old,38),s16(old,40),struct.unpack('>i',tr[0][3])[0],struct.unpack('>i',tr[1][3])[0]);yes(early==(2999,2998,8,400) and s16(old,42)==-1,'wrong still-licensed earlier own evidence')
            early_ids=[tr[k][-1].decode() for k in (0,1)]
    chosen={};children=[];frames={};role_by_name={v:k for k,v in NAMES.items()}
    for index,c in enumerate(report5['cases']):
        name=c['name'];source=c['source']
        if source!='root-01' and name!=NAMES['X']:continue
        p=folder5/(name+'.sqlite');q,native=monitor(folder5,index+1)
        z=inspect(p,src[source],q,native)
        yes(z=={k:c[k] for k in z},'child not actual original L05 consumption')
        events,origin,pr,_=read_physics(p,native['config']);g=transformed(src[source],c['method']);yes(origin[-1].decode()==native['source_binding'] and pr[0][3][:34]==g and pr[-1][5][:34]==g,'actual inherited model use')
        subject=H(b'L06.continuation.1',c['sha'].encode(),events[0][11],events[-1][11],pr[-1][-1],origin[-1],src[source]['origin'].encode()).decode()
        role=role_by_name.get(name);retained=role in ('P','Z');old_frame=b'\0'+g+struct.pack('>hh',80,10)
        child=dict(name=name,subject=subject,owner='L06-owner-'+subject,source=source,source_receipt=src[source]['origin'],file=c['sha'],
                   root=events[0][11].decode(),parent=events[-1][11].decode(),origin=origin[-1].decode(),private_receipt=pr[-1][-1].decode(),
                   first_receipt=pr[0][-1].decode(),old_frame_hash=hx(old_frame),retained=retained,renew_frame_hash='',retained_evidence=[])
        frames[subject]={'old':old_frame,'renew':b''}
        if retained:
            state=pr[-1][5];qs=struct.unpack_from('>hhhh',state,36);fs=struct.unpack_from('>hhh',state,44)
            yes(list(qs)==c['legal_mm'] and list(fs)==c['actual_forces_mN'],'not own legal measurements/committed actions')
            renew=b'\1'+struct.pack('>hhhh',*early)+struct.pack('>hhhhhhh',*qs,*fs)+struct.pack('>hh',80,10)
            yes(len(renew)==27,'renew projection shape');frames[subject]['renew']=renew
            child.update(renew_frame_hash=hx(renew),retained_evidence=early_ids+[row[-1].decode() for row in pr])
        children.append(child)
        if role:
            yes(child['file']==EXPECTED[role],'representative original changed');chosen[role]=child
    yes(len(children)==31 and Counter(c['source'] for c in children)=={'root-01':30,'root-03':1} and len(set(c['subject'] for c in children))==31,'actual consumed descendant catalog count')
    yes(set(chosen)==set(NAMES) and chosen['P']['root']==chosen['Z']['root'] and chosen['P']['origin']==chosen['Z']['origin'] and chosen['P']['parent']!=chosen['Z']['parent'] and chosen['P']['private_receipt']!=chosen['Z']['private_receipt'],'critical true identity counterexample')
    yes(frames[chosen['P']['subject']]['old']==frames[chosen['Z']['subject']]['old']==frames[chosen['C']['subject']]['old'],'critical inherited cap alias')
    return {'schema':'L06.permission.1','purpose':PURPOSE,'sources':sources,'subjects':children},frames,chosen
def request(c,id,gen,epoch,frame=b'',kind='evaluate'):
    return dict(id=id,kind=kind,owner=c['owner'],subject=c['subject'],source=c['source'],source_receipt=c['source_receipt'],
                child_receipt=c['private_receipt'],purpose=PURPOSE,gen=gen,epoch=epoch,frame=frame.hex())
def revoke(s,id='withdraw',gen=1,epoch=1):
    return dict(id=id,kind='withdraw',owner='L06-steward',subject=s['evidence'],source=s['source'],source_receipt=s['receipt'],child_receipt='',purpose=PURPOSE,gen=gen,epoch=epoch,frame='')
def queries(cat,frames,c):
    def req(role,id,gen,ep,kind='evaluate'):
        t=c[role];return request(t,id,gen,ep,frames[t['subject']]['old' if kind=='evaluate' else 'renew'],kind)
    p=req('P','old-p',1,1);z=req('Z','old-z',1,1);rv=revoke(cat['sources'][0])
    # Tuple of exact request, expected status, physical calculation count, fault marker.
    initial=[(p,'ALLOW',True,False),(z,'ALLOW',True,False),(rv,'FAULT_ROLLED_BACK',False,True),(rv,'REVOKED',False,False),
             (rv,'HISTORICAL_RECEIPT',False,False),({**rv,'subject':'0'*64},'DENY_SCOPE',False,False)]
    after=[]
    for index,k in enumerate(x for x in cat['subjects'] if x['source']=='root-01'):
        after.append((request(k,f'old-fresh-{index:02}',2,1,frames[k['subject']]['old']),'DENY_STALE_SOURCE',False,False))
    after.extend([(p,'HISTORICAL_RECEIPT',False,False),(z,'HISTORICAL_RECEIPT',False,False),
                  (req('X','old-global',1,1),'DENY_STALE_GEN',False,False),
                  ({**p,'owner':c['Z']['owner']},'DENY_SCOPE',False,False),
                  ({**p,'source':c['X']['source'],'source_receipt':c['X']['source_receipt']},'DENY_SCOPE',False,False),
                  ({**req('Z','cross-child',2,2,'renew'),'child_receipt':c['P']['private_receipt']},'DENY_SCOPE',False,False),
                  ({**p,'frame':p['frame'][:-4]+'0009'},'DENY_CONFLICT',False,False),
                  (req('P','launder-epoch',2,2),'DENY_STALE_SOURCE',False,False)])
    pp=req('P','renew-p',2,2,'renew')
    after.extend([(pp,'ALLOW',True,False),(req('Z','renew-z',2,2,'renew'),'UNKNOWN',True,False),
                  (req('C','no-tape',2,2,'renew'),'DENY_NO_TAPE',False,False),(req('X','unaffected',2,1),'ALLOW',True,False),
                  (pp,'HISTORICAL_RECEIPT',False,False)])
    return initial,after
def intersections(d,q,prior):
    # Independent exact rational inequalities, including all live legal observations, not the old cap or true mass.
    from fractions import Fraction as F
    v=[]
    for allowed in prior:
        if allowed is None:v.append(None);continue
        lo,hi=map(F,allowed);bands=[(F(0),F(0),F(32000))]+[(F(t),max(F(0),F(y)-F(1,2)),min(F(3000),F(y)+F(1,2))) for t,y in zip(d,q) if y>=0];valid=True
        for x,a,_ in bands:
            for y,_,b in bands:
                k=x-y
                if k>0:hi=min(hi,(b-a)/k)
                elif k<0:lo=max(lo,(b-a)/k)
                elif b<a:valid=False
        v.append((lo,hi) if valid and lo<=hi else None)
    return v
def outward_exact(x,expected,upper):
    expected=F(expected);nearest=float(expected)
    if (F(nearest)<expected if upper else F(nearest)>expected):
        nearest=math.nextafter(nearest,math.inf if upper else -math.inf)
    yes(x==nearest,'not exact single directed rounding of the licensed rational bound')
def compare(g,z):
    for native,expected in zip(cap_bounds(g),z):
        yes((native is None)==(expected is None),'support membership mismatch')
        if native is not None:
            outward_exact(native[0],expected[0],False);outward_exact(native[1],expected[1],True)
def direct_answer(frame,answer):
    if frame[0]==0:
        yes(len(frame)==39 and len(answer)==51 and answer[:34]==frame[1:35],'old permission legitimate exact cap')
        h=cap_bounds(answer[:34]);up=None
    else:
        a,b,f,u,*tail=struct.unpack('>13h',frame[1:]);q=tail[:4];x,y,z=tail[4:7];yes(f==8 and abs(u)==400,'wrong licensed upstream projection')
        up=intersections([0,1],[a,b],[(-4,-.125),(.125,4)]);compare(answer[:34],up)
        yes(up==[None,(F(1,8),F(2))],'upstream reconstruction did not remove r4 constraint')
        h=intersections([F(0),F(x,8),F(5*x+y,8),F(9*x+5*y+z,8)],q,[(-2,-.125),(.125,2)])
        compare(answer[34:68],h)
    magnitudes=[v if v[0]>=0 else (-v[1],-v[0]) for v in h if v is not None];lo=10*F(min(x[0] for x in magnitudes));hi=10*F(max(x[1] for x in magnitudes))
    obs=struct.unpack('>Bdd',answer[-17:]);outward_exact(obs[1],lo,False);outward_exact(obs[2],hi,True)
    expected=1 if hi<=10 else 2 if lo>10 else 0;yes(obs[0]==expected,'wrong bounded information eligibility')
    return dict(rebuilt_upstream=cap_bounds(answer[:34]) if up is not None else None,lawful_support=cap_bounds(answer[-51:-17]),abs_effect_mm=list(obs[1:]),verdict=expected)
def run(binary,out):
    yes(len(os.sched_getaffinity(0))==1 and resource.getrlimit(resource.RLIMIT_AS)==(536870912,536870912) and resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'locked resource')
    out.mkdir(mode=0o700,exist_ok=False);originals=check_originals();catalog,frames,chosen=load_catalog();before,after=queries(catalog,frames,chosen)
    ledger=out/'eligibility.sqlite';ids=set();ops=[];accepted={};raw_results=[];wire=0;calls=0;hist={}
    def preserve(p,data):
        if len(data)>131072:
            (out/'overflow-private.bin').write_bytes(data);raise ValueError('custody segment too large')
        p.write_bytes(data)
    for label,items in [('init',before),('open',after)]:
        data=jdump(dict(catalog=catalog,ops=[dict(req=r,fault=f) for r,_,_,f in items])).encode()
        preserve(out/(label+'-requests.json'),data)
        p=subprocess.run([str(binary/'ledger'),label,str(ledger),str(binary/'actor')],input=data,capture_output=True,timeout=12)
        preserve(out/(label+'-stdout.json'),p.stdout);preserve(out/(label+'-stderr.txt'),p.stderr)
        yes(p.returncode==0,'native permission host failure: '+p.stderr.decode());raw=json.loads(p.stdout);raw_results.append(raw)
        host=raw['writer_pid'];yes(host>0 and host not in ids,'not true new host PID');ids.add(host)
        yes(len(raw['ops'])==len(items),'permission response denominator')
        for (r,want,actor,fault),z in zip(items,raw['ops']):
            yes(z['status']==want and z['actor_called']==actor and z['current_grant']==(want=='ALLOW'),'wrong authorization/replay status')
            client={'status':want,'current_grant':want=='ALLOW'}
            if 'receipt' in z:client['receipt']=z['receipt']
            yes(z['client']==client and (want in ('ALLOW','UNKNOWN','REVOKED','HISTORICAL_RECEIPT') or 'receipt' not in client),'client projection leaking trusted custody/other receipt')
            if actor:
                pid=z['actor_pid'];yes(pid>0 and pid not in ids,'actor reused across requests');ids.add(pid);calls+=1
                fi=bytes.fromhex(z['actor_in']);fo=bytes.fromhex(z['actor_out']);yes(fi.hex()==r['frame'] and z['before_short_transaction']==z['before'],'proposal not locked outside')
                wire+=len(fi)+len(fo);verdict=direct_answer(fi,fo);accepted[r['id']]=fo
            else:
                yes(not any(k in z for k in ('actor_pid','actor_in','actor_out')),'denied/historical request received a new actor');verdict=None
            if want in ('ALLOW','UNKNOWN','REVOKED'):
                yes(z['after']['receipts']==z['before']['receipts']+1 and z['after']['request_present'],'missing committed receipt');hist[r['id']]=z['receipt']
            else:
                yes(z['before']==z['after'],'denied/repeated or rolled-back operation mutated rights')
                if want=='HISTORICAL_RECEIPT':yes(z['receipt']==hist[r['id']] and not z['current_grant'],'history did not return exact old receipt')
            if fault:
                yes(z['tentative']['gen']==2 and z['tentative']['source_epochs']['root-01']==2 and z['tentative']['old_cap_stale_children']==30 and z['tentative']['receipts']==3 and z['tentative']['request_present'] and z['concurrent_ro']==z['before'],'half-written rights visible or missing tentative transaction')
            if want=='REVOKED':yes(z['after']['gen']==2 and z['after']['source_epochs']=={'root-01':2,'root-03':1} and z['after']['old_cap_stale_children']==30,'not full descendant invalidation')
            pub={k:v for k,v in z.items() if k not in ('actor_pid','actor_in','actor_out')}
            ops.append(dict(id=r['id'],source=r['source'],subject=r['subject'],kind=r['kind'],auth=pub,lawful_answer=verdict,request_payload_sha=hx(jdump(r).encode())))
    yes(raw_results[0]['final']==raw_results[1]['initial'] and raw_results[1]['final']['receipts']==6 and raw_results[1]['final']['gen']==2 and calls==5 and wire==494 and len(ids)==7,'true close/reopen or resource/protocol count')
    yes(sum(o['auth']['status']=='DENY_STALE_SOURCE' and o['id'].startswith('old-fresh-') for o in ops)==30,'not all actual old descendants denied')
    with closing(readonly(ledger)) as db:
        yes(db.execute('pragma integrity_check').fetchall()==[('ok',)] and db.execute('pragma page_count').fetchone()[0]<=64 and db.execute('pragma page_size').fetchone()[0]<=4096,'new ledger size/integrity')
        rows=db.execute('SELECT * FROM receipt ORDER BY seq').fetchall()
        catkey=hx(jdump(catalog).encode()).encode();yes(db.execute('SELECT contract FROM meta').fetchall()==[(catkey,)],'catalog digest inconsistent')
        yes(db.execute('SELECT gen FROM rights').fetchall()==[(2,)] and dict((a.decode(),b) for a,b in db.execute('SELECT name,epoch FROM source'))=={'root-01':2,'root-03':1},'authority gen persisted')
    prev=b'';expected_names=['old-p','old-z','withdraw','renew-p','renew-z','unaffected']
    yes([v[1].decode() for v in rows]==expected_names,'unexpected receipt rows')
    for v in rows:
        seq,id,owner,subject,source,kind,ph,gen,ep,verdict,answer,parent,digest=v;name=id.decode()
        yes(parent==prev and digest.decode()==hist[name] and answer==accepted.get(name,b'') and digest==H(b'L06.receipt.1',catkey,prev,i(seq),id,owner,subject,source,kind,ph,i(gen),i(ep),verdict,hx(answer).encode()),'independent persisted receipt/digest')
        yes(ph.decode()==next(o['request_payload_sha'] for o in ops if o['id']==name and o['auth']['status'] in ('ALLOW','UNKNOWN','REVOKED')),'wrong persisted request')
        prev=digest
    yes(check_originals()==originals,'prior immutable seals or reports changed')
    return dict(schema='I1-L06.1',status='ACCEPT_SCOPED_SOURCE_WITHDRAWAL_AND_LAWFUL_RECONSTRUCTION_ONLY',catalog=catalog,representatives={k:v['subject'] for k,v in chosen.items()},originals=originals,
                operations=ops,decision_counts=dict(Counter(o['auth']['status'] for o in ops)),final=raw_results[1]['final'],ledger_sha=hx(ledger.read_bytes()),
                accounting=dict(new_permission_db=1,new_worlds=0,new_physics_steps=0,new_physical_actions=0,writer_pids=2,actor_pids=5,ipc_bytes=wire,conservative_scratch_mib=16,read_only_originals=830))
if __name__=='__main__':print(jdump(run(*(Path(v).resolve() for v in sys.argv[1:]))))
