"""I2-E01 read-only custody/scorer for a single authoritative physical writer per specimen."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import resource
import sqlite3
import struct
import subprocess
import sys

BRANCHES={'keep':(255,255),'drop0':(0,255),'drop2':(2,255),'drop_both':(0,2),
          'foreign_id':(254,255),'twice0':(0,0)}


def config(v,beacon):
    return dict(actor_id='BoundActor',asset_id='BoundRail',body_id='MovingBody',sensor_id='BoundRange',
                x_m=0,v_m_s=v,mass_kg=1,beacon_x_m=beacon,occluded_ticks=[4])


def readonly(path):
    d=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
    d.execute('PRAGMA temp_store=MEMORY');d.execute('PRAGMA query_only=ON');return d


def snapshot(db):
    with closing(readonly(db)) as d:
        return tuple(tuple(d.execute('SELECT * FROM '+table+' ORDER BY revision'))
                     for table in ('events','i2_private'))


def clone(src,dest):
    if dest.exists():raise ValueError('refuse occupied copy')
    with closing(readonly(src)) as origin, closing(sqlite3.connect(dest)) as branch:
        branch.execute('PRAGMA temp_store=MEMORY');origin.backup(branch)


def call(world,agent,db,req,log,expect=0):
    p=subprocess.run([str(world),str(db),str(agent)],input=json.dumps(req).encode(),capture_output=True,timeout=5)
    err=p.stderr.decode(); actors=[int(line.split()[-1]) for line in err.splitlines() if line.startswith('I2-ACTOR-PID ')]
    data=json.loads(p.stdout) if p.stdout else None
    with log.open('a') as f:
        f.write(json.dumps(dict(db=db.name,rc=p.returncode,actor_pids=actors,stderr=err,result=data),
                           separators=(',',':'))+'\n')
    if p.returncode!=expect:raise RuntimeError(f'world exit {p.returncode} expected {expect}: {err}')
    if expect:
        if actors or data:raise ValueError('failed startup dispatched actor')
        return err
    if actors!=[c['pid'] for c in data['actor_calls']] or data['pid'] in actors:
        raise ValueError('separate actor custody')
    return data


def intent(c,parent,notices,**more):
    return {'phase':'continue','config':c,'parent_revision':6,'parent_chain':parent,
            'presented_owner':c['actor_id'],'key':'Final','first':notices[0],'second':notices[1],
            'fault':False,**more}


def physical(s):return struct.unpack('>ddd',s[5])


def cap_from_private(old,notes,current):
    # Independent state-machine specification; no access to actor code/force oracle.
    bits,seen=old;values={i:(bits>>(2*i))&3 for i in range(3)}; statuses=[]
    for n in notes:
        if n==255:statuses.append(0)
        elif n not in (0,2,4) or not seen&(1<<(n//2)):statuses.append(3)
        elif not values[n//2]:statuses.append(2)
        else:values[n//2]=0;statuses.append(1)
    at,ready,mm,reserved=current
    if at not in (0,2,4) or ready!=at+1 or reserved or mm < -1:raise ValueError('local sensor')
    j=at//2
    if seen!=(1<<j)-1:raise ValueError('receipt order')
    values[j]=3 if mm==-1 else 1 if mm<1350 else 2
    score=sum((v==2)-(v==1) for v in values.values())
    force=2000*((score>0)-(score<0))
    return bytes((sum(v<<(2*i) for i,v in values.items()),seen|1<<j)),tuple(statuses),force


def decode(c):
    msg=bytes.fromhex(c['wire']);reply=bytes.fromhex(c['reply'])
    if len(msg)!=20 or len(reply)!=8:raise ValueError('actor frame length')
    obs=struct.unpack('>iiii',msg[:16]); old=msg[16:18]; notes=tuple(msg[18:])
    new,status,force=cap_from_private(old,notes,obs)
    if struct.unpack('>i',reply[:4])[0]!=force or reply[4:6]!=new or tuple(reply[6:])!=status:
        raise ValueError('illegal policy or checkpoint')
    return obs,old,notes,new,status,force


def pa(p):return p['rows'][-1]['status'],p['rows'][-1]['reason']


def check(path,world,agent):
    file_cap,hard_cap=resource.getrlimit(resource.RLIMIT_FSIZE)
    if not (0<file_cap<=hard_cap<=1024**2):raise ValueError('1 MiB per-file hard limit required')
    # At most 18 DB names + one DELETE journal per DB + local custody log.
    # No attachments/WAL, fixture creates no other files, SQLite temporaries in RAM.
    # Additionally reserve one complete bounded output file. This is an upper bound, not a peak meter.
    scratch_bound=38*hard_cap
    if scratch_bound>64*1024**2:raise ValueError('scratch bound')
    path.mkdir(mode=0o700,parents=False,exist_ok=False)
    log=path/'private-runs.jsonl';cfg={'A':config(0,1.5),'B':config(-1,1.1)}
    parents={};public={};heads={};invocations=attempts=0;gates={};actual_effects=0
    for k,c in cfg.items():
        db=path/(k+'.sqlite')
        result=call(world,agent,db,{'phase':'acquire','config':c},log)
        invocations+=1; attempts+=len(result['actor_calls']);before=snapshot(db)
        if len(before[0])!=6 or len(before[1])!=6 or len(result['actor_calls'])!=2:
            raise ValueError('prefix size')
        records=[decode(cc) for cc in result['actor_calls']]
        mms=[q[0][2] for q in records]
        if mms!=([1500,1250] if k=='A' else [1100,2350]):raise ValueError('actual range')
        if [i[5] for i in records]!=([2000,0] if k=='A' else [-2000,0]):
            raise ValueError('prefix already acted')
        x,v,m=physical(before[0][-1])
        if (x,v,m)!=((1.75,1.,1.) if k=='A' else (-4.25,-2.,1.)):
            raise ValueError('prefix SI')
        if before[1][-1][7]!=records[1][3]:raise ValueError('wrong sealed owner capsule')
        parent=result['observed_head']['event_sha256']
        parents[k]=(db,before,parent,result['pid'],{a['pid'] for a in result['actor_calls']})
        public[k]={'prefix_rows':6,'prefix_sensor_mm':mms,'prefix_x_m':x,'prefix_v_m_s':v,
                   'prefix_first_committed_force_mN':records[0][5],'branches':{}}
    for k,c in cfg.items():
        src,base,parent,oldpid,oldactors=parents[k];x,v,m=physical(base[0][-1])
        for name,notes in BRANCHES.items():
            dest=path/(k+'-'+name+'.sqlite');clone(src,dest)
            req=intent(c,parent,notes)
            res=call(world,agent,dest,req,log);invocations+=1;attempts+=len(res['actor_calls'])
            if res['pid']==oldpid or len(res['actor_calls'])!=1 or res['actor_calls'][0]['pid'] in oldactors:
                raise ValueError('new process boundary')
            if pa(res)!=('OK',None):raise ValueError('terminal refused')
            end=snapshot(dest)
            if end[0][:-1]!=base[0] or end[1][:-1]!=base[1]:raise ValueError('committed prefix rewritten')
            obs,old,note,new,stat,force=decode(res['actor_calls'][0])
            if obs!=(4,5,-1,0) or old!=base[1][-1][7] or note!=notes or new!=end[1][-1][7]:
                raise ValueError('wrong terminal custody')
            expected={'keep':0,'drop0':-2000,'drop2':2000,'drop_both':0,
                      'foreign_id':0,'twice0':-2000}[name]*(1 if k=='A' else -1)
            if force!=expected or end[0][-1][6]!=force:raise ValueError('wrong physical action')
            xx,vv,mm=physical(end[0][-1]);df=force/1000.
            if mm!=m or abs((xx-(x+.5*v))-.125*df/m)>1e-12 or abs((vv-v)-.5*df/m)>1e-12:
                raise ValueError('terminal SI deviation')
            public[k]['branches'][name]={'force_mN':force,'x_m':xx,'v_m_s':vv,'notice_status':stat,
                'current_range':'UNKNOWN','prefix_rows_exact':6,'committed_rows':len(end[0])}
            heads[k,name]=end;actual_effects+=1
            if k=='A' and name=='drop0':
                for expected_status,alter in [(('REPLAY',None),{}),(('REJECT','DUPLICATE_CONFLICT'),{'first':2})]:
                    a=call(world,agent,dest,{**req,**alter},log);invocations+=1
                    if pa(a)!=expected_status or a['actor_calls'] or snapshot(dest)!=end:
                        raise ValueError('duplicate or conflict changed history')
                gates['replay_and_changed_intent_conflict']=True
        if snapshot(src)!=base:raise ValueError('source changed by descendants')
    src,base,parent,_,_=parents['A'];c=cfg['A']
    rights=path/'reject.sqlite';clone(src,rights)
    for name,override,reason in [('wrong_owner',{'presented_owner':'Other'},'BAD_BINDING'),
                                 ('wrong_parent',{'parent_chain':parents['B'][2]},'BAD_PARENT_CHAIN')]:
        a=call(world,agent,rights,intent(c,parent,(0,255),**override),log);invocations+=1
        if pa(a)!=('REJECT',reason) or a['actor_calls'] or snapshot(rights)!=base:
            raise ValueError('unauthorized dispatch')
        gates[name]=True
    for kind,msg in [('missing','missing exact private checkpoint'),('cross','invalid bound private checkpoint')]:
        dest=path/(kind+'.sqlite');clone(src,dest)
        # Deliberately damage only a previously declared disposable verification copy.
        with closing(sqlite3.connect(dest)) as d:
            d.execute('PRAGMA temp_store=MEMORY');d.execute('DELETE FROM i2_private WHERE revision=6')
            if kind=='cross':
                d.execute('INSERT INTO i2_private VALUES(?,?,?,?,?,?,?,?,?,?,?)',parents['B'][1][1][-1])
            d.commit()
        before=snapshot(dest)
        er=call(world,agent,dest,intent(c,parent,(0,255)),log,3);invocations+=1
        if msg not in er or snapshot(dest)!=before:raise ValueError('unauthorized rehydration')
        gates[kind+'_escrow_fail_closed']=True
    rollback=path/'rollback.sqlite';clone(src,rollback)
    trial=intent(c,parent,(0,255),fault=True)
    bad=call(world,agent,rollback,trial,log);invocations+=1;attempts+=len(bad['actor_calls'])
    required={'tentative_world':7,'tentative_private':7,'committed_world':6,'committed_private':6}
    if (pa(bad)!=('REJECT','I2_FAULT_AFTER_BOTH_INSERTS') or bad['fault_witness']!=required or
            len(bad['actor_calls'])!=1 or snapshot(rollback)!=base):
        raise ValueError('physical/private rollback failed')
    good=call(world,agent,rollback,{**trial,'fault':False},log);invocations+=1;attempts+=len(good['actor_calls'])
    if (good['pid']==bad['pid'] or pa(good)!=('OK',None) or len(good['actor_calls'])!=1 or
        good['actor_calls'][0]['pid']==bad['actor_calls'][0]['pid'] or snapshot(rollback)!=heads['A','drop0']):
        raise ValueError('new-process retry failed')
    actual_effects+=1;gates['atomic_world_and_private_rollback_restart']=True
    total_disk=sum(p.stat().st_size for p in path.iterdir())
    files={p.name for p in path.iterdir()}
    if (total_disk>scratch_bound or len(files)!=19 or
        any(n!='private-runs.jsonl' and not n.endswith('.sqlite') for n in files)):
        raise ValueError('temporary budget or unexpected scratch file')
    # Input PIDs and raw per-process custody are preserved locally, not recycled as scores.
    db_bytes=sum(p.stat().st_size for p in path.glob('*.sqlite'))
    return {'schema':'I2_E01_PUBLIC_V1','engineering_gate':True,'public_specimens':public,'controls':gates,
            'rollback_witness':required,'new_writer_invocations_including_rejections':invocations,
            'actor_attempts_including_rollback':attempts,'terminal_phys_commits_including_retry':actual_effects,
            'prefix_actor_commits':4,'capsule_bytes_per_actor':2,'actor_input_output_bytes':[20,8],
            'sibling_terminals':12,'source_parent_db_unchanged':True,'closed_db_bytes':db_bytes,
            'nonrepeatable_pids_in_private_test_log_only':True,'scratch_limit_bytes':64*1024**2,'conservative_live_scratch_bound_bytes':scratch_bound,
            'per_file_hard_limit':hard_cap,'closed_fixture_file_count':len(files),
            'source_blobs':['c0d8951a93e91fd49f65e8bf89890ce6aea67b1a','8b6f8d934f51d0ef75bc90fb5c007ebf37d9f1dc']}


if __name__=='__main__':
    w,a,o=(Path(s).resolve() for s in sys.argv[1:])
    print(json.dumps(check(o,w,a),sort_keys=True,separators=(',',':'),allow_nan=False))
