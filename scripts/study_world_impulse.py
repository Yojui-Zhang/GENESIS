"""Independent SI, SQLite-envelope and temporal channel checks for the O03 typed-impulse study."""
import json
from contextlib import closing
from math import floor, isfinite
from pathlib import Path
import resource
import shutil
import struct
import subprocess
import sys
from .study_genesis_bridge import readonly
from .study_genesis_gain import yes
from .study_world_observer import checkpins, rows, step, worldcheck, jdump, hx
from .study_world_cutover import H, n, frame, fp, verify_tail, BIND

ROOT=Path(__file__).resolve().parents[1]
BODIES=ROOT/'configs/i2_o03_research_bodies.json'
BODY_SHA='aaa34414f16f0bd1078d6d117aab28540017d89c7e8da3c33edac842c471e195'
SOURCES=('5591956ee29029c18a79bd3979532160afc3cbf8a27c817a7110f0ce2670dc37','ddad601ac0c0e40ebf10193e9b68e5d797c2c3007a920b3ad7f620557416c32b')
SRC_TIPS=('17106764f7de5a76723bfc8f41bde2efccaa4fe3570aec6a4f339433badd90ac','8c11a388810ea10318b497dd9f97d6d6eebe729ebae4fd22d73afef9daf481ee')
ADAPTERS={'native/world/world_coast_cutover.hpp':'76327faa13deda9c4cd732faa367bec1d109861c235754bf7c57ab70a8db3fa3',
          'native/world/bounded_world_observer.hpp':'698258e98d3bb1c3614051b4586b791d85a47ba905e9e27035cd627afcf77965'}
SC=b'I2O03.Gravity60.SI.v3';OWNER=b'ResearchPilot';FRAME=b'Gravity60.world.z_positive_up_m';UNIT=b'mN.s';ACT=b'ideal_external_short_impulse'
BODY={1000:'O03PointOne',2000:'O03PointTwo'}
def pack(*args):return b''.join(map(frame,args))
def unpack(state):return struct.unpack('>iddd',state)
def at(s,t):return (t,*step(s[1],s[2],s[3],(t-s[0])/60),s[3])
def wire(z):
    return struct.pack('>BH',1,floor(1000*abs(z)+.5)) if abs(z)<=2.0 else b'\x02\xff\xff'
def physical_close(a,b,tol=1e-10):
    yes(len(a)==len(b) and all(isfinite(x) and abs(x-y)<=tol for x,y in zip(a,b)),'independent chronological SI disagreement')
def oldtables(path):
    with closing(readonly(path)) as db:
        return (rows(path),db.execute('SELECT * FROM o2_handoff ORDER BY epoch').fetchall(),db.execute('SELECT * FROM o2_tail ORDER BY id').fetchall())
def current(path):
    with closing(readonly(path)) as db:
        return (db.execute('SELECT * FROM o3_contract ORDER BY epoch').fetchall(),db.execute('SELECT * FROM o3_tail ORDER BY id').fetchall(),
                db.execute('SELECT * FROM o3_receipt ORDER BY revision').fetchall())
def original(p,expected,config):
    yes(p.is_file() and not p.is_symlink() and not any(Path(str(p)+s).exists() for s in ('-wal','-shm','-journal')),'requires closed named original')
    v=oldtables(p);old,meta,tail=v;source=p.read_bytes();yes(hx(source)==expected and len(meta)==1 and len(tail)==2,'unregistered O02 source')
    z,v0,g,side,bind=config;base=worldcheck(old,z,v0,g,side,bind);law=[]
    for t,row in zip((66,72),tail):
        ss=at(base[-1] if not law else unpack(law[-1]),t);physical_close(unpack(row[3]),ss);law.append(row[3])
    fields=('instance','file_sha','root','tip','prefix','asset','solver')
    m=dict(zip(fields,(x.decode() for x in meta[0][4:11])));yes(m['prefix']==fp(old) and m['root']==old[0][6].decode() and m['tip']==old[-1][6].decode(),'unbound original prefix')
    verify_tail(m,meta,tail,old,law)
    return v,source
def runhost(b,mode,cp,q,ids,sessions,log,invalid=False):
    p=subprocess.run([str(b/'world'),mode,str(cp),str(BODIES),str(b/'actor')],input=jdump(q).encode(),capture_output=True,timeout=8)
    if invalid:
        yes(p.returncode==2 and not p.stdout and p.stderr==b'O03: missing or mismatched authored body mass\n','invalid mass was not cleanly rejected before dispatch')
        log.write(jdump([cp.name,mode,p.stderr.decode().strip()])+'\n');return
    yes(p.returncode==0,f'{mode} {cp.name}: {p.returncode}, {p.stderr.decode()}')
    r=json.loads(p.stdout);pid={r['writer_pid'],r['actor_pid']};s=r['private_session']
    yes(len(pid)==2 and min(pid)>0 and not pid&ids and len(s)==32 and s not in sessions,'expected separate real writer/actor and fresh session')
    ids.update(pid);sessions.add(s);log.write(jdump([cp.name,mode,r])+'\n');log.flush()
    return r
def receipt(cp,olds,q,initial,final):
    old,meta,tt=olds;mt=meta[0];p7,p8=tt;origin=unpack(p8[3]);grams=q['mass_g'];mass=grams/1000.;who=q['body'].encode()
    j=(0,200,-200)[q['intent']];J=j/1000.;before=wire(at(unpack(p7[3]),71)[1])
    material=pack(SC,q['instance'].encode(),q['source_file'].encode(),mt[6],mt[7],p8[6],mt[8],mt[9],mt[10],
                  BODY_SHA.encode(),who,OWNER,FRAME,n(grams),UNIT,ACT);epoch=H(material)
    initial_src=H(epoch,p7[6],p8[6],n(71),before)
    yes(initial['private_initial_source'].encode()==initial_src and bytes.fromhex(initial['actor_input_hex'])==bytes([q['intent']])+before
        and bytes.fromhex(initial['actor_output_hex'])==(b'J' if j else b'S')+struct.pack('>h',j),'initial sensor provenance/causality or proposal wire')
    contracts,tail,recs=current(cp);yes(contracts==[(3,material,epoch)] and len(tail)==(3 if j else 2) and len(recs)==bool(j),'duplicate, missing or foreign world / body / physical receipt')
    p=8;prev=origin;ptag=p8[6];si=[];work=None
    for row in tail:
        ident,par,br,kind,mj,blob,key,pay,tag=row;state=unpack(blob);expect_imp=(ident==9 and j!=0)
        yes((ident,par,br)==(p+1,p,5) and kind==(b'impulse' if expect_imp else b'coast'),'broken current revision chain')
        if expect_imp:
            expected=(72,origin[1],origin[2]+J/mass,origin[3]);yes(mj==j and key==b'authored-intent' and
                pay==pack(SC,b'act',key,OWNER,who,UNIT,n(3),n(5),n(8),p8[6],n(72),initial_src,n(j)),'canonical operation envelope')
            rr=recs[0];dJ,dp,dK=[struct.unpack('>d',x)[0] for x in rr[5:8]]
            physical_close((dJ,dp,dK),(J,J,origin[2]*J+J*J/(2.*mass)))
            physical_close((dp,dK),(mass*(state[2]-origin[2]),.5*mass*(state[2]**2-origin[2]**2)))
            yes(rr[:5]==(ident,key,who,OWNER,grams) and rr[8]==H(epoch,tag,who,OWNER,n(grams),*rr[5:8]),'wrong signed flux provenance/receipt ownership')
            work=dK
        else:
            t=78 if prev[0]==72 else 79;expected=at(prev,t)
            yes(mj==0 and key==f'clock-to-{t}'.encode() and pay==pack(SC,b'clock',n(p),n(t)),'wrong clock/coast payload')
        physical_close(state,expected)
        yes(tag==H(epoch,n(ident),n(p),n(br),ptag,kind,n(mj),blob,key,pay),'independent v3 digest reconstruction')
        si.append([ident,par,br,*state,tag.decode()]);p=ident;prev=state;ptag=tag
    stamp=tail[-2][8];r=wire(si[-2][4]);local=H(epoch,stamp,n(78),r)
    yes(final['pending']=='04ffff' and final['data_projections']==1 and final['actual_delivery_tick']==79 and
        final['source_id']==tail[-2][0] and final['source_digest'].encode()==stamp and final['local_source'].encode()==local and
        bytes.fromhex(final['actor_input_hex'])==b'\x03'+r and bytes.fromhex(final['actor_output_hex'])==b'R'+r[1:],'late local physical evidence wrong')
    if j:yes(initial['same_session_replay']==final['new_session_replay']==9,'idempotent impulse or actual restart')
    else:yes(initial['skip_no_write'] and p==10 and not recs,'wait created an impulse')
    return dict(source=q['source_file'],body=q['body'],intent=('SKIP','+J','-J')[q['intent']],mass_kg=mass,
        get_r71_mm=struct.unpack('>BH',before)[1],get_r78_at_79_mm=struct.unpack('>BH',r)[1],r71_source=initial_src.decode(),r78_source=local.decode(),
        old_v1_v2_heads=[6,8],actual_new_v3_rows=si,initial_t_z_v_g=origin,impulse_Ns=J,delta_p_kg_m_s=None if not j else dp,
        external_work_J=work,impulse_receipts=len(recs),new_session_replay_revision=9 if j else None,final_file_sha=hx(cp.read_bytes()))
def case(b,src,out,olds,raw,con,i,grams,cue,kind,ids,sessions,log,controls=False):
    cp=out/f'{i}-{grams}-{cue}-{kind}.sqlite';yes(not cp.exists(),'occupied copy');shutil.copyfile(src,cp);yes(cp.read_bytes()==raw,'initial copy not exact')
    z,v,g,side,bind=con;rr,m,tt=olds;tip=tt[-1][6].decode()
    q=dict(source_file=hx(raw),source_tip=tip,instance=f'O03-{i}-{grams}-{cue}-{kind}',body=BODY[grams],mass_g=grams,z=z,v=v,g=g,binding=bind,intent=cue,controls=controls)
    if kind in ('missing','wrong'):
        if kind=='missing':del q['mass_g']
        else:q['mass_g']=2000
        runhost(b,'invalid',cp,q,ids,sessions,log,True)
        yes(cp.read_bytes()==raw and oldtables(cp)==olds,'failed mass modified data')
        return dict(kind=kind,final_file_sha=hx(raw),actor_calls=0,impulse_receipts=0)
    mode='fault' if kind=='fault' else 'start';first=runhost(b,mode,cp,q,ids,sessions,log)
    yes(first['old_v1']=={'ordinary_insert':1,'observed_o2_fence_trigger':1,'legacy_api_error':'database step failed'}
        and first['old_v2_fence']==first['old_v2_insert']==1 and first['old_duplicates']==2,'true original v1/v2 insertion not fenced')
    handles=[first]
    if mode=='fault':
        yes(first['tentative_then_concurrent']==[1,1,0,0] and first['current_head']==8 and current(cp)[1:]==([],[]) and oldtables(cp)==olds,'non-atomic failed impulse')
        initial=runhost(b,'retry',cp,q,ids,sessions,log);handles.append(initial)
        yes(first['actor_input_hex']==initial['actor_input_hex'] and first['actor_output_hex']==initial['actor_output_hex'],'fault retry reissued different act')
    else:initial=first
    yes(oldtables(cp)==olds and len(current(cp)[1])==bool(cue) and len(current(cp)[2])==bool(cue),'between-process temporary state/physical effects')
    q['previous_session']=initial['private_session']
    final=runhost(b,'resume',cp,q,ids,sessions,log);handles.append(final)
    if controls:yes(initial['pre_action_denials']==13 and final['old_session_refused'] and final['clock_receipts_replayed']==final['clock_contents_refused']==2,'authority/coast negative controls')
    for h in handles:yes(h['old_world_roots']==[rr[0][6].decode(),tt[0][6].decode(),tip] and [h['v1_archive_head'],h['v2_archive_head']]==[6,8],'archived source views drifted')
    yes(oldtables(cp)==olds and src.read_bytes()==raw,'modified immutable prefix or original')
    result=receipt(cp,olds,q,initial,final)
    result.update(kind=kind,active_world_and_actor_processes=2*len(handles),original_SQL_insert_fences=[1,1],
        invalid_initial_requests=13 if controls else 0,replayed_clock_receipts=2 if controls else 0,
        rejected_clock_key_collisions=2 if controls else 0,retired_true_session_denied=controls,
        inside_then_separate_RO_counts=first.get('tentative_then_concurrent'))
    return result
def run(b,source,out):
    yes(resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'hard per-file cap')
    checkpins();yes(hx(BODIES.read_bytes())==BODY_SHA and all(hx((ROOT/p).read_bytes())==v for p,v in ADAPTERS.items()),'immutable registry / prior authority changed')
    out.mkdir(exist_ok=False,mode=0o700);ids=set();sessions=set();ans=[]
    with (out/'native-custody.jsonl').open('x') as log:
        for i,side in enumerate((1,-1)):
            src=source/f'{i}-active.sqlite';con=(1.2*side,.3*side,-.6*side,side,BIND);olds,raw=original(src,SOURCES[i],con)
            yes(olds[2][-1][6].decode()==SRC_TIPS[i],'wrong physical source parent')
            for grams in (1000,2000):
                triples=[]
                for cue in (0,1,2):
                    x=case(b,src,out,olds,raw,con,i,grams,cue,'primary',ids,sessions,log,i==0 and grams==1000 and cue==1)
                    expect=891+(0,1,-1)[cue]*side*(20000//grams)
                    yes(x['get_r71_mm']==995 and x['get_r78_at_79_mm']==expect,'predeclared private clock/physical consequence')
                    triples.append(x);ans.append(x)
                for jj,k in [(1,1),(-1,2)]:
                    physical_close((triples[k]['actual_new_v3_rows'][-2][4]-triples[0]['actual_new_v3_rows'][-2][4],),(jj*.020/(grams/1000.),))
            if i==0:
                ans.append(case(b,src,out,olds,raw,con,i,2000,1,'fault',ids,sessions,log))
                for kind in ('missing','wrong'):ans.append(case(b,src,out,olds,raw,con,i,1000,1,kind,ids,sessions,log))
            yes(oldtables(src)==olds and hx(src.read_bytes())==SOURCES[i],'unchanged O02 source')
    yes(len(ids)==54 and len(sessions)==27 and len(ans)==15 and sum(x['impulse_receipts'] for x in ans)==9,'registered denominator or world budget')
    files=list(out.iterdir());yes(len(files)==16 and all(p.stat().st_size<=1048576 for p in files),'unexpected file')
    return dict(schema='I2O03.v1',scope='Named synthetic point bodies, unchanged gravity, externally instructed J or SKIP, local delayed effect. No learned controller, no production geometry/GSC or untrusted SQL guarantee.',
        prior_sources=SOURCES,body_definition_sha=BODY_SHA,accepted_activations=13,true_distinct_successful_PIDs=54,relative_sessions=27,
        original_v1_v2_SQL_fences=[13,13],primary_leaves=12,all_owned_copies=15,accepted_impulses=9,no_effect_skips=4,
        actual_coasts=26,premature_denials=13,delayed_actor_results=13,same_process_and_restarted_impulse_replays=[9,9],
        fault_tentative_included_in_committed_effects=False,nontransactional_force_actor_attempts=10,private_exchange_bytes=27*7,records=ans)
if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('BIN CLOSED_O02_DIR NEW_CUSTODY')
    print(jdump(run(*(Path(x) for x in sys.argv[1:]))))
