#!/usr/bin/python3 -B
"""Trusted custody only: split existing neutral input, launch native phases serially, never formulate a policy or solve a tank."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time

FIXTURE='e5b23374fadb167f252c926aa462a06110a74a2170f83fd79c279239d44996e9'
MONO=time.monotonic_ns
def ck(ok,msg):
    if not ok: raise ValueError(msg)
def h(b):return hashlib.sha256(b).hexdigest()
def canonical(obj):return (json.dumps(obj,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False)+'\n').encode()
def records(path):return [json.loads(x) for x in path.read_bytes().splitlines()]
def immutable(p,data):
    with p.open('xb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    p.chmod(0o400)
    fd=os.open(str(p.parent),os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def descriptor(p,root):
    data=p.read_bytes()
    return {'path':str(p.relative_to(root)), 'sha256':h(data), 'bytes':len(data)}
def proc_birth(pid):return int(Path('/proc',str(pid),'stat').read_text().rsplit(')',1)[1].split()[19])
def livefds(pid):
    result={}
    for p in Path('/proc',str(pid),'fd').iterdir():
        try:result[p.name]=os.readlink(str(p))
        except FileNotFoundError:pass
    return result
def live_writer_identity(exe,pid,born,argv,startup):
    # Called with stdin still completely withheld. Read the executable *kernel object*, not only its pathname.
    manifest=exe.parent/'BINARY_SHA256SUMS';ck(not manifest.is_symlink() and manifest.is_file(),'missing build image receipt')
    original=manifest.read_bytes();bound={}
    for ln in original.splitlines(keepends=True):
        match=re.fullmatch(rb'([0-9a-f]{64})  (r15-a2-[a-z]+)\n',ln);ck(match is not None,'malformed build image receipt')
        name=match[2].decode('ascii');ck(name not in bound,'duplicate built binary');bound[name]=match[1].decode('ascii')
    ck(set(bound)=={'r15-a2-policy','r15-a2-relay','r15-a2-writer','r15-a2-world'},'unexpected build image list')
    pr=Path('/proc',str(pid));raw=(pr/'cmdline').read_bytes();kernel_exe=os.readlink(str(pr/'exe'));want=b'\0'.join(os.fsencode(x) for x in argv)+b'\0'
    ck(raw==want and startup['argv']==argv and len(argv)==4 and argv[0]==kernel_exe==str(exe.resolve(strict=True)) and exe.name=='r15-a2-writer','complete native/external/kernel argv or exe mismatch')
    image=(pr/'exe').read_bytes();sha=h(image);ck(sha==bound['r15-a2-writer']==h(exe.read_bytes()) and proc_birth(pid)==born==startup['proc_start'] and startup['pid']==pid,'running writer image or process identity mismatch')
    return {'schema':'R15_A2_LIVE_WRITER_IDENTITY_V1','pid':pid,'proc_start':born,'argv':argv,'proc_cmdline_hex':raw.hex(),'proc_exe_path':kernel_exe,'proc_exe_sha256':sha,'build_writer_sha256':bound['r15-a2-writer'],'build_manifest_sha256':h(original),'observed_monotonic_ns':MONO()}
def phase(exe,which,out,projection):
    custody=out.parent/'custody';tmp=out.parent/'tmp';data=canonical(projection);cwd=tmp
    env={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C','HOME':str(tmp),'TMPDIR':str(tmp),'CUDA_VISIBLE_DEVICES':'','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    args=[str(exe),which,'--out',str(out)];t0=MONO()
    with (custody/(which+'.stdout')).open('xb') as so,(custody/(which+'.stderr')).open('xb') as se:
        with subprocess.Popen(args,cwd=cwd,env=env,close_fds=True,stdin=subprocess.PIPE,stdout=so,stderr=se) as c:
            # Writer first records its FDs, then blocks until our narrowed stdin arrives.
            birth=proc_birth(c.pid)
            for _ in range(2000):
                if c.poll() is not None:break
                if (custody/(which+'-writer-start.json')).exists() and set(livefds(c.pid))=={'0','1','2'}:break
                time.sleep(.002)
            fds=livefds(c.pid);ck(set(fds)=={'0','1','2'} and fds['0'].startswith('pipe:['),'unexpected inherited writer fd')
            startup=json.loads((custody/(which+'-writer-start.json')).read_bytes());identity=live_writer_identity(exe,c.pid,birth,args,startup)
            print(json.dumps(identity,sort_keys=True,separators=(',',':')),flush=True) # existing outer cases.stdout; no new Q or scientific fields.
            c.communicate(data);rc=c.returncode;end=MONO();r={'pid':c.pid,'proc_start':birth,'exit_code':rc,'start_monotonic_ns':t0,'exit_monotonic_ns':end,
                 'initial_fds':fds,'argv':args,'stdin_sha256':h(data)}
    immutable(custody/(which+'-process.json'),canonical(r))
    ck(rc==0,'native '+which+' nonzero; original stderr retained');return r,identity
def snapshot(g,projs,run):
    custody=run/'custody';out=run/'shared';folder=custody/'pregoal-db';folder.mkdir();rows=[]
    for p in projs:
        pid=p['id'];original=out/'db'/(pid+'.sqlite');ck(original.is_file() and not original.is_symlink(),'missing early db')
        for ext in ('-wal','-shm','-journal'):ck(not Path(str(original)+ext).exists(),'unmerged database sidecar')
        cp=folder/(pid+'.sqlite');original_b=original.read_bytes();immutable(cp,original_b);d=descriptor(cp,run);ck(d['sha256']==h(original_b),'snapshot changed')
        with sqlite3.connect(cp.resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as db:
            ck(db.execute('PRAGMA integrity_check').fetchone()==('ok',),'early sqlite integrity')
            meta=dict(db.execute('SELECT k,v FROM meta'));ck(set(meta)=={'schema','geometry_json','apparatus_json','acquisition_parent_json'} and
                meta['schema']==b'R15_A2_DB_V1' and json.loads(meta['geometry_json'])==p['geometry'] and json.loads(meta['apparatus_json'])==g and json.loads(meta['acquisition_parent_json'])==p,'early meta not original limited input')
            tables=['steps','probes','currents','memories','intents','routes','intent_proposals','authorized_requests']
            n={t:db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in tables}
            ck(n==dict(zip(tables,(9,4,2,8,0,0,0,9))),'early/late rows mixed')
            schemas=[{'name':k,'sql':sql} for k,sql in db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' ORDER BY name")]
        db.close();rows.append({'parent_id':pid,'original_db_sha256':h(original_b),'copy':d,'meta_raw_hex':{k:v.hex() for k,v in meta.items()},'sqlite_schema':schemas,'rows':n})
    return rows
def latch(root,master,proj,early,identity):
    out=root/'shared';c=root/'custody';drows=snapshot(master['apparatus'],proj['parents'],root)
    stream=(out/'relay-stream.bin').read_bytes();frames=records(out/'relay-frames.jsonl');procs=records(out/'relay-process.jsonl');mem=records(out/'memory.jsonl')
    ck(len(stream)==21120 and len(frames)==240 and len(procs)==40,'early stream denominator');ck(Counter(r['op'] for r in frames)=={0:40,1:80,2:80,3:40},'early frame ops')
    fi={r['ordinal']:r for r in frames};pr={r['process_ordinal']:r for r in procs}
    ck(list(fi)==list(range(1,241)) and len(pr)==40 and set(pr)==set(range(1,41)), 'ordinal discontinuity')
    ck(len({(r['pid'],r['proc_start']) for r in procs})==40 and all(p['role']=='ONLINE' and p['exit_code']==0 and p['frame_count']==6 for p in procs),'online exits incomplete')
    for r in frames:
        raw=stream[88*(r['ordinal']-1):88*r['ordinal']];p=pr[r['process_ordinal']]
        ck(h(raw[:66])==r['input_sha256'] and h(raw[66:])==r['output_sha256'] and (p['pid'],p['proc_start'])==(r['pid'],r['proc_start']) and
           p['start_monotonic_ns']<=r['input_monotonic_ns']<=r['output_monotonic_ns']<=p['exit_monotonic_ns']<=early['exit_monotonic_ns'],'unbound early real exchange')
    ck(Counter(x['kind'] for x in mem)=={'INIT':40,'UPDATE':80,'SEAL':40},'early bank count');seals=[]
    for m in mem:
        r=fi[m['frame_ordinal']];p=pr[r['process_ordinal']];prefix=stream[88*(r['ordinal']-1):88*r['ordinal']]
        ck(prefix[-2:].hex()==m['after_hex'],'bank not actual reply');
        if m['kind']!='SEAL':continue
        path=out/'seals'/m['parent_id']/(str(m['owner'])+'.bin');raw=path.read_bytes()
        ck(len(raw)==2 and raw==prefix[-2:] and r['op']==3 and p['last_ordinal']==r['ordinal'],'seal binding')
        fd=os.open(str(path),os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
        dd=os.open(str(path.parent),os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(dd)
        finally:os.close(dd)
        seals.append({'parent_id':m['parent_id'],'owner':m['owner'],'source_memory_id':m['memory_id'],'generation':m['generation'],'source_revision':m['source_revision'],
                     'bytes':2,'sha256':h(raw),'online_process_ordinal':r['process_ordinal'],'online_pid':r['pid'],'proc_start':r['proc_start'],'online_exit_code':p['exit_code'],
                     'online_exit_monotonic_ns':p['exit_monotonic_ns'],'seal_seq':m['seq']})
    ck(len(seals)==40 and len({(s['parent_id'],s['owner']) for s in seals})==40 and len(list((out/'seals').glob('*/*.bin')))==40,'seal multiplicity')
    # Seal genuine early-only copies of artifacts that the late recorder will append to.
    name_map={}; earlydir=c/'early-evidence';earlydir.mkdir()
    for name in ('acquire-writer-start.json','acquire-writer-close.json','acquire-process.json','early-open-fds.jsonl','actor-fds.jsonl','writer-relay-waits.jsonl','relay-lifetimes.jsonl','seal-durability.jsonl'):
        original=c/name;copy=earlydir/name;immutable(copy,original.read_bytes());name_map[name]=descriptor(copy,root)
    af=records(earlydir/'actor-fds.jsonl');wf=records(earlydir/'early-open-fds.jsonl');rl=records(earlydir/'relay-lifetimes.jsonl');wait=records(earlydir/'writer-relay-waits.jsonl')
    ck(len(af)==40 and len({z['process_ordinal'] for z in af})==40 and len(wf)==20,'descriptor coverage')
    def allowedfd(x,procpid,dbpath=None):
        return x.startswith('pipe:[') or x in {str(c/'acquire.stdout'),str(c/'acquire.stderr'),'/dev/null','/proc/'+str(procpid)+'/fd'} or (dbpath is not None and x==str(dbpath))
    for row in wf:
        dbpath=out/'db'/(row['parent_id']+'.sqlite');ck(row['pid']==early['pid'] and str(dbpath) in row['fd'].values() and all(allowedfd(v,row['pid'],dbpath) for v in row['fd'].values()),'acquisition fd outside allowed projection/world')
    st=json.loads((earlydir/'acquire-writer-start.json').read_bytes());cl=json.loads((earlydir/'acquire-writer-close.json').read_bytes());ck(st['pid']==cl['pid']==early['pid'] and st['proc_start']==early['proc_start'] and st['monotonic_ns']<=cl['monotonic_ns']<=early['exit_monotonic_ns'] and all(allowedfd(v,st['pid']) for v in st['fd'].values()),'acquisition entry/close FD')
    ck(st['argv']==early['argv']==identity['argv'] and bytes.fromhex(identity['proc_cmdline_hex'])==b'\0'.join(os.fsencode(x) for x in st['argv'])+b'\0' and
       st['argv'][0]==identity['proc_exe_path'] and identity['proc_exe_sha256']==identity['build_writer_sha256'] and st['monotonic_ns']<=identity['observed_monotonic_ns']<=early['exit_monotonic_ns'],'unbound cold writer argv or original image')
    ck(all(allowedfd(v,rl[0]['pid']) for v in rl[0]['fd'].values()),'relay acquired more than pipes')
    ck(all(set(a['fd'])=={'0','1','2'} and a['proc_start']==pr[a['process_ordinal']]['proc_start'] and a['pid']==pr[a['process_ordinal']]['pid'] for a in af),'actor inherited more than pipes')
    ck(len(rl)==2 and len(wait)==1 and wait[0]['exit_code']==0 and wait[0]['relay_pid']==rl[0]['pid']==rl[1]['pid'] and
       rl[0]['event']=='start' and rl[1]['event']=='finished' and rl[0]['phase']==rl[1]['phase']=='early' and
       rl[0]['mono_ns']<=rl[1]['mono_ns']<=wait[0]['wait_monotonic_ns']<=early['exit_monotonic_ns'],'relay early lifetime')
    dur={z['frame_ordinal']:z for z in records(earlydir/'seal-durability.jsonl')};ck(len(dur)==40,'missing actual durable seal before exit')
    for z in seals:
        ordinal=pr[z['online_process_ordinal']]['last_ordinal'];dr=dur[ordinal];ck(dr['parent_id']==z['parent_id'] and dr['owner']==z['owner'] and dr['sha256']==z['sha256'] and dr['source_memory_id']==z['source_memory_id'] and fi[ordinal]['output_monotonic_ns']<=dr['fsync_monotonic_ns']<=z['online_exit_monotonic_ns'],'original 2B not durable before encoder exit')
    mark=MONO();l={'schema':'R15_A2_PREGOAL_V1','fixture_sha256':FIXTURE,'phase':'SEALED_BEFORE_GOALS','complete':True,'online_processes':40,'online_frames':240,
       'online_inits':40,'online_probes':80,'online_updates':80,'online_seals':40,'terminal_processes':0,'terminal_frames':0,'stream_prefix_bytes':21120,
       'stream_prefix_sha256':h(stream),'frame_prefix_sha256':h((out/'relay-frames.jsonl').read_bytes()),'process_prefix_sha256':h((out/'relay-process.jsonl').read_bytes()),'seals':seals,'barrier_monotonic_ns':mark}
    immutable(out/'pregoal-index.json',canonical(l));receipt={'schema':'R15_A2_PREGOAL_CUSTODY_V1','fixture_sha256':FIXTURE,'phase':'ACQUISITION_ONLY','early_writer':early,
        'projection':descriptor(c/'acquisition-projection.json',root),'databases':drows,'attachments':name_map,'pregoal_index_sha256':h((out/'pregoal-index.json').read_bytes()),'closed_monotonic_ns':MONO()}
    immutable(c/'pregoal-phase.json',canonical(receipt));return l
def main():
    a=argparse.ArgumentParser();a.add_argument('--cases',required=True,type=Path);a.add_argument('--out',type=Path,required=True);v=a.parse_args()
    out=v.out.absolute();root=out.parent;ck(out.name=='shared' and root.resolve(strict=True)==root and not out.exists() and not out.is_symlink() and not v.cases.is_symlink(),'fresh shared')
    raw=v.cases.read_bytes();ck(len(raw)==25181 and h(raw)==FIXTURE,'sole public input mismatch');m=json.loads(raw);ck(set(m)=={'schema','units','apparatus','parents'} and m['schema']=='R15_A2_CASES_V1','neutral header')
    ps=m['parents'];ck(len(ps)==20 and len({p['id'] for p in ps})==20 and all(re.fullmatch(r'[A-Za-z0-9_-]+',p['id']) for p in ps),'neutral IDs')
    os.umask(0o077);c=root/'custody';c.mkdir();out.mkdir();(out/'db').mkdir();(out/'seals').mkdir()
    for n in ('physical','probes','current','memory','terminals','admin'):(out/(n+'.jsonl')).open('xb').close()
    projection={'schema':'R15_A2_ACQUISITION_V1','apparatus':m['apparatus'],'parents':[{**{k:p[k] for k in ('id','geometry','actors','schedule')},'early_admin':[x for x in p['admin'] if x['op']=='EARLY']} for p in ps]}
    immutable(c/'acquisition-projection.json',canonical(projection));exe=Path(__file__).resolve().with_name('r15-a2-writer')
    early,identity=phase(exe,'acquire',out,projection);l=latch(root,m,projection,early,identity)
    # Only NOW is the second process created; the acquisition process and its complete family no longer exist.
    initial=json.loads((c/'acquire-writer-close.json').read_text())['last_seq']
    late=phase(exe,'decide',out,{'schema':'R15_A2_LATE_V1','apparatus':m['apparatus'],'parents':ps,'initial_seq':initial})
    files={n:records(out/(n+'.jsonl')) for n in ('physical','probes','current','memory','terminals','admin')};f=records(out/'relay-frames.jsonl');g=records(out/'relay-process.jsonl')
    ck((len(f),len(g),(out/'relay-stream.bin').stat().st_size)==(376,176,33088) and len({(x['pid'],x['proc_start']) for x in g})==176,'complete original transport');ck(all(x['start_monotonic_ns']>l['barrier_monotonic_ns'] for x in g if x['role']=='DECISION') and len([x for x in g if x['role']=='DECISION'])==136 and all(x['input_monotonic_ns']>l['barrier_monotonic_ns'] for x in f[240:]),'late before true barrier')
    ar=Counter(x['status'] for x in files['admin']);ts=files['terminals'];p=files['physical'];ni=sum(x['parent_revision']==0 for x in p);d=sum(x['task'] in ('UP','DOWN') for x in ts);j=sum(x['task']=='SPAN' for x in ts)
    ck([len(files[n]) for n in ('physical','probes','current','memory','terminals','admin')]==[454,80,40,176,136,48] and ni==20 and (d,j)==(90,46) and ar=={'REJECT':32,'REPLAY':4,'OFF':4,'READ':8},'incomplete engineering collection')
    summary={'schema':'R15_A2_RUN_V1','status':'COMPLETE','fixture_sha256':FIXTURE,'n_parents':len(ps),'n_root_initials':ni,'n_physical_steps':len(p)-ni,'n_physical_snapshots':len(p),'n_probe_excursions':len(files['probes']),'n_sealed_individuals':len(l['seals']),'n_terminal_branches':len(ts),'n_terminal_D':d,'n_terminal_J':j,'n_admin_reject':ar['REJECT'],'n_admin_replay':ar['REPLAY'],'n_view_off':ar['OFF'],'n_view_reads':ar['READ'],'n_policy_processes':len(g),'n_policy_frames':len(f)}
    immutable(out/'run.json',canonical(summary));print('COMPLETE engineering collection only');return 0
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:print('HOLD:',str(e),file=sys.stderr);sys.exit(2)
