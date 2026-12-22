#!/usr/bin/env python3
"""Serial first-run envelope: first Q's synthetic selfcheck, then one independent read-only original score."""
import argparse,hashlib,json,os,re,resource,signal,subprocess,sys,time
from pathlib import Path
LIMITS={'wall_s':600,'rss_bytes':1073741824,'new_bytes':67108864,'cpu':2}
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as fd:
        for b in iter(lambda:fd.read(1<<17),b''):h.update(b)
    return h.hexdigest()
def writex(p,d):
    with p.open('x',encoding='utf8') as f:json.dump(d,f,sort_keys=True,separators=(',',':'),allow_nan=False);f.write('\n')
def sized(root):
    paths=[root,*root.rglob('*')];sl=sa=0
    for p in paths:
        try:
            a=p.stat();sa+=a.st_blocks*512
            if p.is_file():sl+=a.st_size
        except FileNotFoundError:pass
    return sl,sa
def tree(pid):
    seen=set();stack=[pid];rss=0
    while stack:
        n=stack.pop()
        if n in seen:continue
        seen.add(n)
        try:
            state=Path('/proc',str(n),'status').read_text()
            fields=[i.split() for i in state.splitlines() if i.startswith('VmRSS:')]
            if fields:rss+=int(fields[0][1])*1024
            stack.extend(int(v) for v in Path('/proc',str(n),'task',str(n),'children').read_text().split())
        except FileNotFoundError:pass
    return len(seen),rss
def limits():
    resource.setrlimit(resource.RLIMIT_AS,(768<<20,768<<20));resource.setrlimit(resource.RLIMIT_FSIZE,(64<<20,64<<20));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('cases','ledger','actual','relay-root','out'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('lease-id','actual-files-sha256','transport-sha256','process-sha256','tool-files-sha256'):p.add_argument('--'+k,required=True)
    z=p.parse_args();pins={k:getattr(z,k) for k in ('actual_files_sha256','transport_sha256','process_sha256','tool_files_sha256')};aff=sorted(os.sched_getaffinity(0));root=z.out
    if not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,79}',z.lease_id) or any(not re.fullmatch('[0-9a-f]{64}',v) for v in pins.values()):raise ValueError('lease_or_pin')
    if not 1<=len(aff)<=2 or root.exists() or root.is_symlink() or z.actual.is_symlink() or z.relay_root.is_symlink() or any(r.resolve() in (root.resolve(),*root.resolve().parents) for r in (z.actual,z.relay_root)):raise ValueError('affinity_or_not_fresh_isolated')
    root.mkdir(mode=0o700);start=time.monotonic(); stages=[];peak_rss=peak_log=peak_alloc=peak_tree=0;rc=0;reason=None;tool=Path(__file__).resolve().with_name('r15_a1_oracle.py');env={'PATH':'/usr/bin:/bin','LC_ALL':'C','TZ':'UTC','PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1','CUDA_VISIBLE_DEVICES':'','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
    for mode in ('selfcheck','score'):
        if rc:break
        cmd=[sys.executable,'-I','-S','-B',str(tool),mode,'--cases',str(z.cases.resolve()),'--ledger',str(z.ledger.resolve()),'--tool-files-sha256',z.tool_files_sha256,'--out',str((root/mode).resolve()),'--lease-id',z.lease_id]
        if mode=='score':cmd+=['--actual',str(z.actual.resolve()),'--relay-root',str(z.relay_root.resolve()),'--actual-files-sha256',z.actual_files_sha256,'--transport-sha256',z.transport_sha256,'--process-sha256',z.process_sha256]
        began=time.monotonic();samples=0
        with (root/(mode+'.stdout')).open('xb') as stdout,(root/(mode+'.stderr')).open('xb') as stderr:
            proc=subprocess.Popen(cmd,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,preexec_fn=limits,start_new_session=True)
            while True:
                n,r=tree(os.getpid());lo,al=sized(root);samples+=1;peak_rss=max(peak_rss,r);peak_log=max(peak_log,lo);peak_alloc=max(peak_alloc,al);peak_tree=max(peak_tree,n)
                if n>2 or r>LIMITS['rss_bytes'] or max(al,lo)+16384>LIMITS['new_bytes'] or time.monotonic()-start>LIMITS['wall_s']:
                    rc=2;reason='process_tree_or_budget'
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                if proc.poll() is not None:break
                time.sleep(.015)
            code=proc.wait();rc=2 if code or rc else 0
        rp=root/mode/'evidence.json'
        try:
            rv=json.loads(rp.read_bytes());assert rv['mode']==mode and rv['exit']==code and rv['lease_id']==z.lease_id and rv['source_bundle_sha256']==z.tool_files_sha256 and rv['native_actor_calls_by_Q']==rv['solver_calls']==0
        except Exception:rc=2;reason='missing_or_inconsistent_inner_receipt'
        stages.append({'mode':mode,'exit':code,'wall_s':time.monotonic()-began,'samples':samples,'inner_receipt_sha256':digest(rp) if rp.is_file() else None,'stdout_sha256':digest(root/(mode+'.stdout')),'stderr_sha256':digest(root/(mode+'.stderr'))})
    w=time.monotonic()-start;s=resource.getrusage(resource.RUSAGE_SELF);c=resource.getrusage(resource.RUSAGE_CHILDREN);upper=(s.ru_maxrss+c.ru_maxrss)*1024;lo,al=sized(root)
    if upper>LIMITS['rss_bytes'] or w>LIMITS['wall_s'] or max(lo,al)+16384>LIMITS['new_bytes']:rc=2;reason='terminal_budget'
    r={'schema':'R15_A1_Q_OUTER_V1','scope':'public-A1-only','lease_id':z.lease_id,'limits':LIMITS,'affinity':aff,'exit':rc,'reason':reason,'pins':pins,'stages':stages,'wall_s_before_final_receipt':w,'monitor_cpu_s':s.ru_utime+s.ru_stime,'serial_children_cpu_s':c.ru_utime+c.ru_stime,'peak_process_tree_count':peak_tree,'peak_sampled_tree_rss_bytes':peak_rss,'conservative_tree_rss_upper_bytes':upper,'sampled_peak_logical_bytes':max(lo,peak_log),'sampled_peak_allocated_including_dirs_bytes':max(al,peak_alloc),'reserve_final_receipt_bytes':16384,'A2':'NOT_RUN','native_calls_by_Q':0,'formal_P1F':0}
    writex(root/'outer.json',r);print(json.dumps({'exit':rc,'stages':len(stages),'wall_s':w,'final_logical_and_allocated_including_directories_bytes':sized(root)}));return rc
if __name__=='__main__':
    try:sys.exit(main())
    except (ValueError,OSError) as e:print(str(e),file=sys.stderr);sys.exit(2)
