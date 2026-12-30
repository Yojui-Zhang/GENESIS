"""Ordinary lightweight colorspace validation; one frozen role, no world."""
import hashlib,json,os,resource,signal,subprocess,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
OUT=HERE/'originals'; TMP=HERE/'.scratch'
CAP=16*1024**2; AS=256*1024**2; FS=512*1024

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def pins(manifest,expected):
    if sha(manifest)!=expected: raise RuntimeError('manifest hash mismatch')
    names=set(); interpreter=False
    for line in manifest.read_text().splitlines():
        digest,name=line.split('  ',1)
        p=Path(name) if name.startswith('/') else HERE/name
        key=p.resolve()
        if key in names or sha(p)!=digest: raise RuntimeError('pin mismatch or duplicate '+name)
        names.add(key)
        interpreter |= key==Path(sys.executable).resolve()
    if not interpreter or not {Path(__file__).resolve(),(HERE/'probe.py').resolve()}<=names:
        raise RuntimeError('missing launcher/probe/interpreter pin')

def sizes():
    paths=[p for root in (OUT,TMP) if root.exists() for p in (root,*root.rglob('*'))]
    if any(p.is_symlink() or (not p.is_dir() and (not p.is_file() or p.stat().st_size>FS)) for p in paths):
        raise RuntimeError('unexpected scratch object or file cap')
    a=sum(p.lstat().st_size for p in paths); b=sum(p.lstat().st_blocks*512 for p in paths)
    if max(a,b)>CAP: raise RuntimeError('scratch cap')
    return a,b

def main():
    assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
    assert len(sys.argv)==3 and sys.argv[1] in ('B','C')
    assert os.sched_getaffinity(0)=={0} and os.getpgrp()==os.getppid()
    assert resource.getrlimit(resource.RLIMIT_AS)==(AS,AS)
    assert resource.getrlimit(resource.RLIMIT_CPU)==(55,55)
    assert resource.getrlimit(resource.RLIMIT_FSIZE)==(FS,FS)
    assert resource.getrlimit(resource.RLIMIT_CORE)==(0,0)
    name,expected=sys.argv[1:]; manifest=HERE/('FREEZE_'+name+'_SHA256')
    pins(manifest,expected)
    OUT.mkdir(exist_ok=True); TMP.mkdir(exist_ok=True); out=OUT/name; tmp=TMP/name
    out.mkdir(exist_ok=False); tmp.mkdir(exist_ok=False)
    peak=sizes(); started=time.monotonic(); p=None; status=None; usage=None; problem=None
    args=[sys.executable,'-I','-S','-B',str(HERE/'probe.py'),name]
    env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':str(tmp),'TMPDIR':str(tmp),**{k:'1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS')}}
    with (out/'ACTUAL_ONCE').open('x') as f: f.write(expected+'\n')
    with (out/'stdout').open('xb') as stdout,(out/'stderr').open('xb') as stderr:
        try:
            p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,cwd=HERE,env=env,close_fds=True,start_new_session=False)
            while True:
                peak=tuple(max(a,b) for a,b in zip(peak,sizes()))
                pid,st,usage=os.wait4(p.pid,os.WNOHANG)
                if pid: status=os.waitstatus_to_exitcode(st); p.returncode=status; break
                if time.monotonic()-started>=55: raise RuntimeError('wall deadline')
                time.sleep(.01)
        except Exception as e:
            problem=type(e).__name__+': '+str(e)
            if p is not None and p.returncode is None:
                print(problem,file=sys.stderr,flush=True)
                os.killpg(os.getpgrp(),signal.SIGKILL)
    peak=tuple(max(a,b) for a,b in zip(peak,sizes()))
    own=resource.getrusage(resource.RUSAGE_SELF)
    metrics={'role':name,'manifest_sha256':expected,'command':args,'exit':status,'problem':problem,'wall_seconds':time.monotonic()-started,
      'worker_user_s':usage.ru_utime if usage else None,'worker_system_s':usage.ru_stime if usage else None,'worker_maxrss_kib':usage.ru_maxrss if usage else None,
      'launcher_user_s':own.ru_utime,'launcher_system_s':own.ru_stime,'launcher_maxrss_kib':own.ru_maxrss,
      'peak_sampled_logical_allocated':peak,'stdout_sha256':sha(out/'stdout'),'stderr_sha256':sha(out/'stderr')}
    with (out/'metrics.json').open('x') as f: json.dump(metrics,f,indent=2,sort_keys=True)
    pins(manifest,expected)
    with (out/'ACCOUNTING.json').open('x') as f: json.dump({'before_accounting_final_logical_allocated':sizes(),'as_per_process_bytes':AS},f,sort_keys=True)
    sizes()
    if status!=0 or problem or usage is None or usage.ru_maxrss>262144: raise RuntimeError(name+' stopped')
    print(name+' complete; independent raw audit required',flush=True)
if __name__=='__main__':
    try: main()
    except Exception as e:
        print(type(e).__name__+': '+str(e),file=sys.stderr,flush=True);sys.exit(125)
