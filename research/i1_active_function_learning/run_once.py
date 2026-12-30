"""Ordinary FL-02 offline run; no A1 qualifier/host changes. Two fixed roles."""
import hashlib, json, os, resource, signal, subprocess, sys, time
from pathlib import Path

HERE=Path(__file__).resolve().parent
OUT=HERE/'originals'
TMP=HERE/'.fl02-tmp'
CAP=16*1024**2
AS=256*1024**2
FS=512*1024

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def pins():
    for line in (HERE/'FREEZE_SHA256').read_text().splitlines():
        expected,name=line.split('  ',1)
        p=Path(name) if name.startswith('/') else HERE/name
        if sha(p)!=expected: raise RuntimeError('pin mismatch '+name)
def sizes():
    paths=[OUT,TMP,*OUT.rglob('*'),*TMP.rglob('*')]
    logical=sum(p.lstat().st_size for p in paths)
    allocated=sum(p.lstat().st_blocks*512 for p in paths)
    if max(logical,allocated)>CAP: raise RuntimeError('scratch cap')
    return logical,allocated

def role(name,args,deadline):
    started=time.monotonic(); peak=sizes(); result=None; usage=None; problem=None
    with (OUT/(name+'.stdout')).open('xb') as stdout,(OUT/(name+'.stderr')).open('xb') as stderr:
        p=None
        try:
            p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,cwd=HERE,
                env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':str(TMP),'TMPDIR':str(TMP),'OMP_NUM_THREADS':'1'},
                close_fds=True,start_new_session=False)
            while True:
                s=sizes();peak=tuple(max(a,b) for a,b in zip(peak,s))
                pid,status,usage=os.wait4(p.pid,os.WNOHANG)
                if pid: p.returncode=os.waitstatus_to_exitcode(status);result=p.returncode;break
                if time.monotonic()>=min(started+55,deadline): raise RuntimeError('wall deadline')
                time.sleep(.01)
        except Exception as e:
            problem=type(e).__name__+': '+str(e)
            if p is not None and p.returncode is None:
                # Keep compiler descendants in the outer timeout-owned group.
                # On an internal failure, kill that whole private group;
                # partial stdout/stderr and outer log remain as originals.
                print(problem,file=sys.stderr,flush=True)
                os.killpg(os.getpgrp(),signal.SIGKILL)
    s=sizes();peak=tuple(max(a,b) for a,b in zip(peak,s))
    metrics={'role':name,'command':args,'exit':result,'problem':problem,'wall_seconds':time.monotonic()-started,
        'user_s':usage.ru_utime if usage else None,'system_s':usage.ru_stime if usage else None,
        'maxrss_kib':usage.ru_maxrss if usage else None,'peak_sampled_scratch_logical':peak[0],
        'peak_sampled_scratch_allocated':peak[1],'stdout_sha256':sha(OUT/(name+'.stdout')),'stderr_sha256':sha(OUT/(name+'.stderr'))}
    with (OUT/(name+'.json')).open('x') as f: json.dump(metrics,f,indent=2,sort_keys=True)
    if result!=0 or problem or usage is None or usage.ru_maxrss>262144: raise RuntimeError(name+' stopped')
    return metrics

def main():
    assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
    assert os.sched_getaffinity(0)=={0}
    assert os.getpgrp()==os.getppid()  # GNU timeout owns this private group
    assert resource.getrlimit(resource.RLIMIT_AS)==(AS,AS)
    assert resource.getrlimit(resource.RLIMIT_CPU)==(55,55)
    assert resource.getrlimit(resource.RLIMIT_FSIZE)==(FS,FS)
    assert resource.getrlimit(resource.RLIMIT_CORE)==(0,0)
    deadline=time.monotonic()+112
    pins();OUT.mkdir(exist_ok=False);TMP.mkdir(exist_ok=False)
    exe=OUT/'verify.bin'
    compile_result=role('compile',['/usr/bin/g++','-std=c++17','-Wall','-Wextra','-Werror','-pedantic','-O2','verify.cpp','-o',str(exe)],deadline)
    elf_sha=sha(exe);pins()
    with (OUT/'COMPILED.json').open('x') as f: json.dump({'binary_sha256':elf_sha,'source_freeze_sha256':sha(HERE/'FREEZE_SHA256')},f,sort_keys=True)
    with (OUT/'ACTUAL_ONCE').open('x') as f: f.write(elf_sha+'\n')
    actual=role('actual',[str(exe)],deadline)
    if sha(exe)!=elf_sha: raise RuntimeError('binary changed')
    cpu=sum(x['user_s']+x['system_s'] for x in (compile_result,actual))
    if cpu>120: raise RuntimeError('CPU limit')
    with (OUT/'ACCOUNTING.json').open('x') as f: json.dump({'wait4_cpu_s':cpu,'final_scratch_logical_allocated':sizes(),'wall_limit_s':112,'as_per_process_bytes':AS,'role_peak_rss_kib':max(compile_result['maxrss_kib'],actual['maxrss_kib'])},f,sort_keys=True)
    sizes()
    print('FL02 launcher complete; independent result audit required',flush=True)
if __name__=='__main__':
    try: main()
    except Exception as e:
        print(type(e).__name__+': '+str(e),file=sys.stderr,flush=True);sys.exit(125)
