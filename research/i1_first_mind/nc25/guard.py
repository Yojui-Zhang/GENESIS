"""NC25 process-local bounded CPU/RSS guard. No machine configuration changes."""
import argparse,json,os,resource,signal,subprocess,sys,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('mode',choices=['qualify','formal']);p.add_argument('outdir');p.add_argument('command',nargs=argparse.REMAINDER);a=p.parse_args()
out=Path(a.outdir);out.mkdir(exist_ok=False);cmd=a.command
if cmd and cmd[0]=='--':cmd=cmd[1:]
assert cmd and cmd[0]=='/home/es912/miniconda3/envs/sd_enhance/bin/python'
cpu=90 if a.mode=='qualify' else 720
wall=120 if a.mode=='qualify' else 480
as_bytes=12*1024**3;rss_stop=8*1024**2
affinity=sorted(os.sched_getaffinity(0))[:4]
assert 1<=len(affinity)<=4
def child():
    os.setsid();os.sched_setaffinity(0,set(affinity))
    resource.setrlimit(resource.RLIMIT_AS,(as_bytes,as_bytes))
    resource.setrlimit(resource.RLIMIT_CPU,(cpu,cpu))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_FSIZE,(64*1024**2,64*1024**2))
env=os.environ.copy()
env.update(CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_DATASETS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',OMP_NUM_THREADS=str(len(affinity)),MKL_NUM_THREADS=str(len(affinity)),OPENBLAS_NUM_THREADS=str(len(affinity)),PYTHONDONTWRITEBYTECODE='1',HF_HUB_DISABLE_TELEMETRY='1',PYTHONNOUSERSITE='1')
start=time.monotonic();reason='child_exit';peak=0
with open(out/'stdout.jsonl','wb') as stdout,open(out/'stderr.log','wb') as stderr:
    proc=subprocess.Popen(cmd,stdout=stdout,stderr=stderr,env=env,preexec_fn=child)
    while True:
        try:
            status=Path('/proc',str(proc.pid),'status').read_text()
            rss=next((int(x.split()[1]) for x in status.splitlines() if x.startswith('VmRSS:')),0);peak=max(peak,rss)
        except (FileNotFoundError,ProcessLookupError):pass
        if proc.poll() is not None:break
        if peak>rss_stop or time.monotonic()-start>wall:
            reason='rss_stop' if peak>rss_stop else 'wall_stop'
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            break
        time.sleep(.25)
    code=proc.wait()
ru=resource.getrusage(resource.RUSAGE_CHILDREN)
report={'mode':a.mode,'exit':code,'reason':reason,'child_signal':-code if code<0 else None,'elapsed_s':time.monotonic()-start,'user_cpu_s':ru.ru_utime,'system_cpu_s':ru.ru_stime,'observed_rss_kib':peak,'actual_maxrss_kib':ru.ru_maxrss,'cpu_limit_s':cpu,'wall_limit_s':wall,'as_limit_bytes':as_bytes,'rss_stop_kib':rss_stop,'cpu_affinity':affinity,'gpu_visible':False}
(out/'guard_report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report),flush=True)
if code!=0 or reason!='child_exit' or ru.ru_maxrss>rss_stop or ru.ru_utime+ru.ru_stime>cpu:sys.exit(1)
