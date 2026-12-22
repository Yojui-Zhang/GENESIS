#!/usr/bin/env python3
"""Only supported A2 Q entry. One fresh fixed lease claim, self-controls then read-only score; no retry."""
import argparse,hashlib,json,os,re,resource,signal,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from r15_a2_q_common import Hold,need,eq,raw,pin,dig,unjson,write_new,tool_manifest,child,keys,trusted_runtime,TRUSTED_RUNTIME
LIMIT={'wall_s':360,'rss_bytes':1073741824,'new_bytes':67108864,'cpu':2}
def sized(root):
    fs=[root,*root.rglob('*')];logical=blocks=0
    for f in fs:
        try:t=f.lstat()
        except FileNotFoundError:continue
        logical+=t.st_size if f.is_file() else 0;blocks+=512*t.st_blocks
    return logical,blocks
def tree(pid):
    seen=set();stack=[pid];rss=0
    while stack:
        n=stack.pop()
        if n in seen:continue
        seen.add(n)
        try:
            stat=Path('/proc',str(n),'status').read_text().splitlines()
            rss+=sum(int(x.split()[1])*1024 for x in stat if x.startswith('VmRSS:'))
            stack.extend(map(int,Path('/proc',str(n),'task',str(n),'children').read_text().split()))
        except (FileNotFoundError,ProcessLookupError):pass
    return len(seen),rss
def cap():
    for k,x in [(resource.RLIMIT_AS,768<<20),(resource.RLIMIT_FSIZE,56<<20),(resource.RLIMIT_CORE,0)]:resource.setrlimit(k,(x,x))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('grant','cases','ledger','actual','custody','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--grant-sha256',required=True);z=p.parse_args()
    need(not any(v.is_symlink() for v in (z.grant,z.cases,z.ledger,z.actual,z.custody,z.out)),'symlink_argument')
    grant=raw(z.grant,16384);eq(dig(grant),pin(z.grant_sha256),'root_grant_digest');g=unjson(grant)
    fixed='schema lease_id tool_sha256 affinity limits runtime science_sha256 relay_sha256 barrier_sha256 phase_sha256 n_session_sha256 charged_static_bytes'.split()
    keys(g,fixed,'proper_single_root_grant',True);eq(g['schema'],'R15_A2_Q_RELEASE_V2','root_authority_schema');eq(g['runtime'],TRUSTED_RUNTIME,'signed_interpreter_pin');actual_runtime=trusted_runtime()
    lid=g['lease_id'];need(re.fullmatch(r'R15-A2[A-Za-z0-9_-]{1,70}',lid),'root_lease_name')
    eq(g['limits'],LIMIT,'fixed_Q_limits');aff=sorted(os.sched_getaffinity(0));eq(aff,g['affinity'],'signed_cpu_set');need(1<=len(aff)<=2,'two_cpu_limit')
    eq(tool_manifest(),pin(g['tool_sha256']),'entire_tool_bundle_pin')
    for k in ('science','relay','barrier','phase','n_session'):pin(g[k+'_sha256'])
    charged=g['charged_static_bytes'];need(type(charged) is int and 0<charged<64<<20,'static_retained_cost_required')
    out=z.out.resolve();ws=Path(__file__).resolve().parent.parent/'workspace';need(ws.resolve() in out.parents,'output_outside_own_Q_workspace')
    for inp in (z.actual,z.custody,z.grant,z.cases,z.ledger):need(inp.resolve() not in (out,*out.parents) and out not in inp.resolve().parents,'overlaps_input')
    need(not out.exists(),'fresh_Q_output_required');started=time.monotonic()
    claimdir=ws/'r15-a2-q-claims';claimdir.mkdir(mode=0o700,exist_ok=True);name=claimdir/(lid+'.json')
    write_new(name,{'schema':'R15_A2_Q_CLAIM','lease':lid,'grant_sha256':z.grant_sha256,'source_sha256':g['tool_sha256']})
    out.mkdir(mode=0o700);env={'PATH':'/usr/bin:/bin','TZ':'UTC','LC_ALL':'C','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1','CUDA_VISIBLE_DEVICES':''}
    entry=Path(__file__).resolve().with_name('r15_a2_q_entry.py');stages=[];peakrss=peakn=peakb=peakl=0;rc=0;reason=None
    for mode in ('selfcheck','score'):
        if rc:break
        cmd=[sys.executable,'-I','-S','-B',str(entry),mode,'--out',str(out/mode),'--tool-sha256',g['tool_sha256'],'--lease-id',lid]
        if mode=='score':
            for k in ('actual','custody','ledger','cases'):cmd+=['--'+k,str(getattr(z,k).resolve())]
            for k in ('science','relay','barrier','phase'):cmd+=['--'+k+'-sha256',g[k+'_sha256']]
        start=time.monotonic();samples=0
        with (out/(mode+'.stdout')).open('xb') as stdout,(out/(mode+'.stderr')).open('xb') as stderr:
            pr=subprocess.Popen(cmd,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True,preexec_fn=cap,close_fds=True)
            while True:
                n,r=tree(os.getpid());l,b=sized(out);samples+=1;peakn=max(peakn,n);peakrss=max(peakrss,r);peakb=max(peakb,b);peakl=max(peakl,l)
                if n>2 or r>LIMIT['rss_bytes'] or max(b,l)+charged+32768>LIMIT['new_bytes'] or time.monotonic()-started>LIMIT['wall_s']:
                    rc=2;reason='resource_limit'
                    try:os.killpg(pr.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                if pr.poll() is not None:break
                time.sleep(.015)
            ec=pr.wait()
        receipt=out/mode/'evidence.json'
        try:
            rawr=raw(receipt);rr=unjson(rawr);eq(rr['runtime'],actual_runtime,'actual_child_interpreter')
            eq((rr['exit'],rr['mode'],rr['lease_id'],rr['tool_files_sha256'],rr['native_calls_by_Q']),(ec,mode,lid,g['tool_sha256'],0),'inner_receipt')
        except Exception:rc=2;reason='inner_receipt_incomplete'
        if ec:rc=2;reason=reason or 'first_inner_failure'
        stages.append({'mode':mode,'exit':ec,'wall_s':time.monotonic()-start,'n_monitor_samples':samples,'evidence_sha256':dig(raw(receipt)) if receipt.is_file() else None,'stdout_sha256':dig(raw(out/(mode+'.stdout'))),'stderr_sha256':dig(raw(out/(mode+'.stderr')))})
    w=time.monotonic()-started;s=resource.getrusage(resource.RUSAGE_SELF);c=resource.getrusage(resource.RUSAGE_CHILDREN);upr=(s.ru_maxrss+c.ru_maxrss)*1024;l,b=sized(out)
    if upr>LIMIT['rss_bytes'] or w>LIMIT['wall_s'] or max(peakb,peakl,b,l)+charged+32768>LIMIT['new_bytes']:rc=2;reason='final_resource_limit'
    record={'schema':'R15_A2_Q_OUTER_V1','scope':'finite public duplicate-free engineering audit','lease_id':lid,'exit':rc,'reason':reason,'stages':stages,'runtime':actual_runtime,'limits':LIMIT,'affinity':aff,'grant_sha256':z.grant_sha256,'claim_sha256':dig(raw(name)),'N_original_session_digest_supplied_by_root':g['n_session_sha256'],'tool_files_sha256':g['tool_sha256'],'wall_s_before_final_receipt':w,'monitor_cpu_s':s.ru_utime+s.ru_stime,'children_cpu_s':c.ru_utime+c.ru_stime,'maximum_process_tree_count':peakn,'sampled_peak_RSS_bytes':peakrss,'conservative_upper_RSS_bytes':upr,'new_logical_bytes_before_final':max(peakl,l),'allocated_bytes_including_dirs_before_final':max(peakb,b),'charged_static_bytes':charged,'reserved_for_claim_and_final_bytes':32768,'originals_rerun':0,'formal_P1F':0,'A3':'NOT_RUN'}
    write_new(out/'outer.json',record);print(json.dumps({'exit':rc,'stages':len(stages),'allocated_and_logical_logical_first_after_return':sized(out)}));return rc
if __name__=='__main__':
    try:sys.exit(main())
    except (Hold,OSError,ValueError,KeyError) as e:print(type(e).__name__+': '+(str(e) if isinstance(e,Hold) else 'entry or evidence unavailable'),file=sys.stderr);sys.exit(2)
