#!/usr/bin/env python3
"""One local, externally authorized R15-A2 execution. No model, database fixture generation or network."""
import argparse
import hashlib
import json
import os
import re
import resource
import signal
import subprocess
import sys
import time
from pathlib import Path

CAP_T, CAP_R, CAP_B = 900, 2*1024**3, 128*1024**2
FIXTURE = 'e5b23374fadb167f252c926aa462a06110a74a2170f83fd79c279239d44996e9'
ROOT = Path(__file__).resolve().parents[1]
SOURCES = ['native/world/r15_a1_native_ipc.hpp','native/world/r15_a2_wire.hpp','native/world/r15_a2_io.hpp','native/world/r15_a2_policy.cpp','native/world/r15_a2_relay.cpp','native/world/r15_a2_journal.hpp','native/world/r15_a2_authority.hpp','native/world/r15_a2_writer.cpp','scripts/r15_a2_native_build.sh','scripts/r15_a2_native_gate.py','scripts/r15_a2_native_session.py','tests/test_r15_a2_native.py','docs/R15/A2_NATIVE_PROTOCOL.md','docs/R15/A2_NATIVE_CANDIDATE.md','docs/R15/A2_NATIVE_ARGV_AMENDMENT.md','docs/R15/A2_NATIVE_SOURCE_SHA256SUMS']

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<17),b''):h.update(b)
    return h.hexdigest()

def dump(p,j):
    with p.open('x') as f:json.dump(j,f,indent=2,sort_keys=True);f.write('\n')

def sizes(d):
    total=alloc=0
    for parent,_,files in os.walk(d,followlinks=False):
        # Charge the directory blocks as well as every ordinary product.
        st=Path(parent).lstat();alloc+=st.st_blocks*512
        for name in files:
            try:
                st=(Path(parent)/name).lstat()
                total+=st.st_size;alloc+=st.st_blocks*512
            except FileNotFoundError:pass
    return total,alloc

def current_mem(pid):
    try:
        fields=Path('/proc',str(pid),'stat').read_text().rsplit(')',1)[1].split()
        state=fields[0];start=int(fields[19]);rss=max(0,int(fields[21]))*os.sysconf('SC_PAGE_SIZE')
        return (start,state,rss)
    except (FileNotFoundError,ProcessLookupError):return None

def children(pid):
    try:return [int(n) for n in Path(f'/proc/{pid}/task/{pid}/children').read_text().split()]
    except (FileNotFoundError,ProcessLookupError):return []

def sample_tree(pid,seen):
    pending=[pid];checked=set();total=0
    while pending:
        q=pending.pop()
        if q in checked:continue
        checked.add(q);info=current_mem(q)
        if info is None:continue
        start,state,rss=info;total+=rss
        seen[(q,start)]=max(rss,seen.get((q,start),0))
        if state not in ('X','Z'):pending.extend(children(q))
    return total,len(checked)

def main():
    start=time.monotonic()
    a=argparse.ArgumentParser();a.add_argument('--cases',required=True,type=Path);a.add_argument('--work',required=True,type=Path)
    a.add_argument('--source-git',required=True);a.add_argument('--lease',required=True);a.add_argument('--cpu-ids',required=True);i=a.parse_args()
    if not re.fullmatch(r'R15-A2-N[0-9]+-[A-Za-z0-9_.-]+',i.lease) or not re.fullmatch(r'[0-9a-f]{40}',i.source_git):raise ValueError('invalid externally granted lease name')
    cpus=sorted(set(int(x) for x in i.cpu_ids.split(',')))
    if len(cpus)!=2 or not set(cpus)<=os.sched_getaffinity(0):raise ValueError('two available CPUs required')
    work=i.work.absolute();fixture=i.cases.resolve(strict=True)
    if i.cases.is_symlink() or work.parent.resolve(strict=True)!=work.parent or work.exists() or work.is_symlink() or not work.parent.is_dir() or sha(fixture)!=FIXTURE:raise ValueError('fresh work and exact public fixture required')
    ckdir=ROOT/'workspace'
    if work.parent!=ckdir or work.name!='r15-a2-evidence-'+i.lease.split('-')[2]:raise ValueError('one designated workspace and nonce-matched trial name required')
    os.umask(0o077);os.sched_setaffinity(0,cpus);work.mkdir();(work/'tmp').mkdir();(work/'logs').mkdir()
    env={'PATH':'/usr/bin:/bin','HOME':str(work/'tmp'),'TMPDIR':str(work/'tmp'),'LC_ALL':'C','LANG':'C',
         'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1',
         'PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1','PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1'}
    src={n:{'sha256':sha(ROOT/n),'bytes':(ROOT/n).stat().st_size} for n in SOURCES}
    expected={}
    for line in (ROOT/'docs/R15/A2_NATIVE_SOURCE_SHA256SUMS').read_text(encoding='ascii').splitlines():
        digest,name=line.split('  ',1)
        if name in expected or not re.fullmatch('[0-9a-f]{64}',digest):raise ValueError('invalid frozen source receipt')
        expected[name]=digest
    if set(expected)!=set(SOURCES)-{'docs/R15/A2_NATIVE_SOURCE_SHA256SUMS'} or any(src[name]['sha256']!=v for name,v in expected.items()):raise ValueError('changed source bytes or incomplete manifest')
    added=sum(max(x['bytes'],(ROOT/n).stat().st_blocks*512) for n,x in src.items() if ('r15_a2' in n or 'R15/A2_NATIVE' in n))
    commit=subprocess.check_output(['/usr/bin/git','rev-parse','HEAD'],cwd=ROOT,env=env,text=True).strip()
    if commit!=i.source_git or subprocess.call(['/usr/bin/git','diff','--quiet',commit,'--']+SOURCES,cwd=ROOT,env=env)!=0:
        raise ValueError('not the externally pinned clean source tree')
    claim=work.parent/('.'+i.lease+'.native-once.json')
    with claim.open('x') as claimfile:
        json.dump({'lease':i.lease,'cpu_ids':cpus,'source_git':commit,'work_leaf':work.name,'monotonic':time.monotonic()},claimfile,sort_keys=True);claimfile.write('\n');claimfile.flush();os.fsync(claimfile.fileno())
    added+=max(claim.stat().st_size,claim.stat().st_blocks*512)
    dump(work/'admission.json',{'scope':'R15-A2-native-public','external_lease':i.lease,'repo_git':commit,'source':src,'fixture_sha256':FIXTURE,
         'cpu_ids':cpus,'math_threads':1,'caps':{'wall_s':CAP_T,'rss_bytes':CAP_R,'new_bytes':CAP_B},
         'source_added_bytes_charged':added,'monotonic_start':start,'os':os.uname().release,'ps_sample_period_s':.004,'python':sys.version})
    phases=[('build',['/bin/bash',str(ROOT/'scripts/r15_a2_native_build.sh'),str(work/'bin')]),
            ('cases',[str(work/'bin/r15-a2-world'),'--cases',str(fixture),'--out',str(work/'shared')]),
            ('custody',[sys.executable,'-B',str(ROOT/'tests/test_r15_a2_native.py'),'--work',str(work),'--cases',str(fixture)])]
    phases_out=[];peak=0;high=0;overall=True
    def limits():
        # Serial flags; independent per-process fail-safe supplements tree monitor.
        resource.setrlimit(resource.RLIMIT_AS,(768*1024**2,768*1024**2))
        resource.setrlimit(resource.RLIMIT_FSIZE,(CAP_B,CAP_B))
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    with (work/'logs/tree.jsonl').open('x') as samples:
        for name,cmd in phases:
            if time.monotonic()-start>=CAP_T:overall=False;break
            t0=time.monotonic();seen={};observations=0;reason=None;phase_peak=0;max_active=0
            live=work/'logs';pathout=live/(name+'.stdout');patherr=live/(name+'.stderr')
            with pathout.open('xb') as out,patherr.open('xb') as err:
                proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True,preexec_fn=limits)
                last_disk=0.;ret=None;own=current_mem(os.getpid())[2]
                try:
                    while True:
                        elapsed=time.monotonic()-start;rss,n=sample_tree(proc.pid,seen);total=rss+own
                        phase_peak=max(phase_peak,total);max_active=max(n,max_active);observations+=1
                        if elapsed-last_disk>.08 or observations==1:
                            disk,alloc=sizes(work);high=max(high,max(disk,alloc)+added);last_disk=elapsed
                            samples.write(json.dumps({'phase':name,'t_s':elapsed,'tree_rss_bytes':total,'new_bytes':disk+added,'allocated_bytes':alloc+added,'observed_nodes':n},separators=(',',':'))+'\n');samples.flush()
                        if elapsed>=CAP_T or total>CAP_R or high>CAP_B:
                            reason='resource-cap';os.killpg(proc.pid,signal.SIGKILL);proc.wait();break
                        ret=proc.poll()
                        if ret is not None:break
                        time.sleep(.004)
                except BaseException:
                    if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
                    raise
                ret=proc.wait()
            # Kernel child high-water complements short-lived processes; it is not an unsampled tree sum.
            kernel=int(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)*1024
            observed=max(phase_peak,kernel+own);peak=max(peak,observed);disk,alloc=sizes(work);high=max(high,max(disk,alloc)+added)
            raw={'phase':name,'argv':cmd,'exit_code':ret,'wall_s':time.monotonic()-t0,'sampled_tree_peak_including_meter_bytes':phase_peak,
                 'kernel_child_peak_so_far_bytes':kernel,'peak_tree_rss_bytes':observed,'observed_identities':len(seen),'max_live_walk_nodes':max_active,
                 'samples':observations,'process_peaks':{f'{p}:{t}':m for (p,t),m in sorted(seen.items())},
                 'retained_bytes_including_source':disk+added,'allocated_bytes_including_source':alloc+added,'reason':reason,'stdout_sha256':sha(pathout),'stderr_sha256':sha(patherr)}
            phases_out.append(raw);dump(live/(name+'.outer.json'),raw)
            if ret!=0 or reason or observed>CAP_R or high>CAP_B:overall=False;break
    files={str(p.relative_to(work)): {'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(work.rglob('*')) if p.is_file()}
    dump(work/'files-before-session.json',files);disk,alloc=sizes(work);high=max(high,max(disk,alloc)+added)
    rate=time.monotonic()-start
    # A conservative 128 KiB reserve covers the final receipt itself; all starting tree products persist.
    overall=overall and len(phases_out)==3 and rate<=CAP_T and high+131072<=CAP_B
    result={'schema':'R15_A2_NATIVE_SESSION_V1','status':'COMPLETE' if overall else 'HOLD','lease':i.lease,'repo_git':commit,'source':src,
            'phases':phases_out,'aggregate_wall_s':rate,'peak_tree_rss_bytes':peak,'high_water_bytes_including_source':high,
            'final_name_reserve_bytes':131072,'peak_explanation':'4ms process-tree RSS samples plus kernel max single child; not exact continuous peak',
            'retained_bytes_before_final_receipt_including_source':disk+added,'allocated_bytes_before_final_receipt_including_source':alloc+added,'outer_nonce_sha256':sha(claim),
            'files_manifest_sha256':sha(work/'files-before-session.json'),'shared_world_invocations':sum(x['phase']=='cases' for x in phases_out),'retries':0}
    dump(work/'session.json',result);final_d,final_a=sizes(work)
    print(json.dumps({'status':result['status'],'wall_s':time.monotonic()-start,'peak_tree_rss_bytes':peak,'new_bytes_including_source':final_d+added,
                      'allocated_bytes_including_source':final_a+added,'source_and_nonce_bytes_charged':added,'receipt_sha256':sha(work/'session.json')}))
    return 0 if overall else 2
if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,subprocess.SubprocessError) as exc:print('HOLD:',exc,file=sys.stderr);raise SystemExit(2)
