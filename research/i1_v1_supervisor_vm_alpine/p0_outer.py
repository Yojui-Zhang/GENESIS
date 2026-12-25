"""Single T04-P0 outer receipt/time/custody launcher; NOT an archive/runtime launcher."""
import hashlib
import json
import os
import selectors
import signal
import stat
import subprocess
import sys
import time

COMMIT = '913732176fbb34e2ab349f6d2a1c9d02420e8cd1'
BLOB = 'research/i1_v1_supervisor_vm_alpine/p0_namespace_probe.py'
SOURCE_SHA = 'b621ca80ed6c593b437c79da25b9034583e9ca91ac55ca9b0f52b16747190744'
ENV = {'PATH':'/usr/bin:/bin:/usr/sbin:/sbin','LC_ALL':'C','TERM':'dumb'}
ROOT_ID = [2064,54067205,448,1000,1000]
ARTIFACT_N = 5
TOTAL_NEW = 128*1024
EXTERNAL_RESERVE = 32*1024
CAPS = {'pre':8*1024,'namespace':40*1024,'post':8*1024}

# Trusted inline guard runs before any unshare/mount; same host monotonic clock.
ROOT_GUARD = r'''import errno,hashlib,json,math,os,stat,sys,time
if len(sys.argv)!=8: raise SystemExit('root absolute guard arguments')
cutoff=float(sys.argv[1]); source=sys.argv[2]; root=sys.argv[3]; host_ns=sys.argv[4:]
if not math.isfinite(cutoff) or not 0 < cutoff-time.monotonic() <= 8.0:
    raise SystemExit('absolute root deadline expired/invalid before unshare')
if os.getuid()!=0 or os.geteuid()!=0 or len(os.sched_getaffinity(0))!=1:
    raise SystemExit('root guard identity/CPU')
if hashlib.sha256(source.encode('utf-8')).hexdigest()!='b621ca80ed6c593b437c79da25b9034583e9ca91ac55ca9b0f52b16747190744':
    raise SystemExit('root guard exact inner source hash')
if [os.readlink('/proc/self/ns/'+n) for n in ('mnt','net','ipc','pid')]!=host_ns:
    raise SystemExit('root guard host namespace mismatch')
st=os.lstat(root)
if os.path.realpath(root)!=root or not stat.S_ISDIR(st.st_mode) or (st.st_dev,st.st_ino,stat.S_IMODE(st.st_mode),st.st_uid,st.st_gid)!=(2064,54067205,0o700,1000,1000):
    raise SystemExit('root guard identity mismatch')
fds=[]
for x in os.listdir('/proc/self/fd'):
    try: os.fstat(int(x)); fds.append(int(x))
    except OSError as exc:
        if exc.errno!=errno.EBADF: raise
if sorted(fds)!=[0,1,2] or os.readlink('/proc/self/fd/0')!='/dev/null' or not all(stat.S_ISFIFO(os.fstat(x).st_mode) for x in (1,2)):
    raise SystemExit('root guard FD/PTY mismatch before unshare')
remaining=cutoff-time.monotonic()
if not 0.01 <= remaining <= 8.0: raise SystemExit('absolute root deadline expired before unshare')
print(json.dumps({'event':'root_deadline_guard','data':{'absolute_root_cutoff':cutoff,'remaining_s':remaining}}),flush=True)
remaining=cutoff-time.monotonic()
if not 0.01 <= remaining <= 8.0: raise SystemExit('absolute root deadline expired before timeout exec')
# Floor (never round up) relative root timeout to the remaining absolute interval.
seconds=math.floor(remaining*1000000)/1000000
argv=['/usr/bin/timeout','--signal=TERM','--kill-after=0.5s',f'{seconds:.6f}s','/usr/bin/unshare','--mount','--propagation','private','--net','--ipc','--pid','--fork','--kill-child','/usr/bin/python3','-I','-S','-B','-c',source,'namespace',root,*host_ns,sys.argv[1]]
os.execve(argv[0],argv,{'PATH':'/usr/bin:/bin:/usr/sbin:/sbin','LC_ALL':'C'})'''



def need(ok, msg):
    if not ok: raise ValueError(msg)


def sha(b): return hashlib.sha256(b).hexdigest()


def outer_deadline(*_): raise ValueError('15 s whole after-auth deadline')


def new_file(path):
    return os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb',buffering=0)


def write(f,b):
    need(f.write(b)==len(b),'short raw receipt write')


def run_phase(tag,argv,out,cutoff,privileged=False):
    """Raw two-pipe total cap, no child-owned material left unaccounted by us."""
    cap=CAPS[tag]; start=time.monotonic(); chunks=[bytearray(),bytearray()]; p=None
    info={'cap':cap,'rc':None,'ended':False,'complete_pipes':False,'error':None}
    outputs=[new_file(os.path.join(out,tag+'.'+n)) for n in ('stdout','stderr')]
    sel=selectors.DefaultSelector()
    try:
        need(time.monotonic()<cutoff,'phase no remaining time')
        # Keep the same controlling PTY for sudo's timestamp, but never forward
        # its input or arbitrary FDs to these children. The root timeout below
        # controls the privileged process group independently of this caller.
        p=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                           env=ENV,close_fds=True)
        for i,pipe in enumerate((p.stdout,p.stderr)):
            os.set_blocking(pipe.fileno(),False); sel.register(pipe,selectors.EVENT_READ,i)
        while sel.get_map():
            remain=cap-sum(map(len,chunks))
            if remain<=0:
                raise ValueError('raw stage cap before proven EOF')
            delay=cutoff-time.monotonic()
            if delay<=0: raise ValueError('phase deadline')
            for key,_ in sel.select(min(delay,0.1)):
                remain=cap-sum(map(len,chunks))
                if remain<=0: raise ValueError('raw stage cap before proven EOF')
                block=os.read(key.fileobj.fileno(),min(4096,remain))
                if not block:
                    sel.unregister(key.fileobj); key.fileobj.close(); continue
                write(outputs[key.data],block); chunks[key.data].extend(block)
        info['complete_pipes']=True
    except Exception as exc:
        info['error']=str(exc)[:512]
    finally:
        for key in list(sel.get_map().values()):
            sel.unregister(key.fileobj); key.fileobj.close()
        sel.close()
        if p is not None:
            # No nonroot signal assumption for a privileged process. The
            # separately launched root-owned timeout bounds it; wait to cutoff.
            if info['error'] and not privileged and p.poll() is None: p.kill()
            if p.poll() is None:
                try: p.wait(timeout=max(0,cutoff-time.monotonic()))
                except subprocess.TimeoutExpired: pass
            if p.poll() is None and not privileged:
                p.kill()
                try: p.wait(timeout=0.1)
                except subprocess.TimeoutExpired: pass
            info['rc']=p.poll(); info['ended']=p.poll() is not None
        for f in outputs: os.fsync(f.fileno()); f.close()
    info['wall_s']=time.monotonic()-start
    for n,b in zip(('stdout','stderr'),chunks): info[n]={'bytes':len(b),'sha256':sha(b)}
    return info,bytes(chunks[0]),bytes(chunks[1])


def parse_host(info,stdout,stderr):
    need(info['rc']==0 and info['ended'] and info['complete_pipes'] and info['error'] is None and not stderr,'host snapshot failure')
    lines=stdout.splitlines(); need(len(lines)==1,'host snapshot single receipt')
    v=json.loads(lines[0]); need(v['event']=='host_snapshot' and v['data']['root_id']==ROOT_ID,'host snapshot identity')
    return v['data']


def allocation(path):
    own=os.lstat(path); size=own.st_size; blocks=own.st_blocks*512
    with os.scandir(path) as entries:
        for e in entries:
            st=e.stat(follow_symlinks=False)
            need(stat.S_ISREG(st.st_mode) and st.st_uid==1000 and st.st_nlink==1,'unexpected outer output')
            size+=st.st_size; blocks+=st.st_blocks*512
    return size,blocks


def main():
    if len(sys.argv)!=9: raise ValueError('usage: p0_outer.py cpu root output archive audit T03-receipt T03-log R1-receipt')
    cpu=int(sys.argv[1]); root,out=sys.argv[2:4]; artifacts=sys.argv[4:]
    need(len(artifacts)==ARTIFACT_N and os.getuid()==os.geteuid()==1000 and os.getgid()==os.getegid()==1000,'outer numeric nonroot caller')
    need(os.isatty(0) and os.isatty(1) and os.isatty(2),'same controlling PTY required for separate standard auth')
    need(cpu in os.sched_getaffinity(0),'CPU unavailable')
    st=os.lstat(out); need(os.path.realpath(out)==out and stat.S_ISDIR(st.st_mode) and st.st_uid==st.st_gid==1000 and stat.S_IMODE(st.st_mode)==0o700 and not os.listdir(out),'fresh private output')
    vfs=os.statvfs(out); need(0<vfs.f_frsize<=4096 and vfs.f_bavail*vfs.f_frsize>=TOTAL_NEW,'output storage prerequisite')
    source=subprocess.check_output(['/usr/bin/git','cat-file','blob',COMMIT+':'+BLOB],env=ENV,timeout=2)
    need(sha(source)==SOURCE_SHA,'trusted exact Git blob mismatch')
    text=source.decode('utf-8'); need(len(source)<16*1024,'inline source cap')
    report={'disposition':'UNKNOWN_STOP','source_sha256':SOURCE_SHA,'phase_caps':CAPS,'privileged_attempted':False,
            'archive_code_run':False,'chroot':False,'preexisting_prep_apparent':12686594,'preexisting_prep_allocated':13025280,'auth_rc':None}
    # Standard authorized sudo prompt only, inherited actual PTY, no captured
    # authentication text or credential, no scripted password or retry.
    auth=subprocess.run(['/usr/bin/sudo','-v'],env=ENV,check=False)
    start=time.monotonic(); deadline=start+15; report['auth_rc']=auth.returncode
    signal.signal(signal.SIGALRM,outer_deadline); signal.setitimer(signal.ITIMER_REAL,15.0)
    rc=1; before=None; root_ended=True
    try:
        need(auth.returncode==0,'standard sudo authorization failed')
        os.sched_setaffinity(0,{cpu})
        base=['/usr/bin/python3','-I','-S','-B','-c',text]
        host=base+['host',root,*artifacts]
        i,stdout,stderr=run_phase('pre',host,out,min(deadline-8,time.monotonic()+3.5))
        report['pre']=i
        before=parse_host(i,stdout,stderr)
        now=time.monotonic(); end_root=deadline-3.5
        budget=min(8.0,end_root-now-0.75)
        need(budget>=1.0,'no safe root deadline with post/teardown margin')
        n=before['namespace']; ns=[n[k] for k in ('mnt','net','ipc','pid')]
        # Same PTY authorization; stdin /dev/null in run_phase. Standard root
        # timeout supervises unshare and its PID1/descendants with kill grace.
        # Root code is passed only as the verified immutable blob text arg.
        cutoff=now+budget
        report['absolute_root_cutoff_monotonic']=cutoff
        # Guard is exact reviewed inline source; delayed sudo cannot proceed
        # into unshare after the validated absolute cutoff. No time namespace.
        argv=['/usr/bin/sudo','-n','--','/usr/bin/python3','-I','-S','-B','-c',ROOT_GUARD,
              repr(cutoff),text,root,*ns]
        report['privileged_attempted']=True; root_ended=False
        i,stdout,stderr=run_phase('namespace',argv,out,end_root,privileged=True)
        report['namespace']=i; root_ended=i['ended'] and i['complete_pipes']
        need(root_ended,'privileged process/pipe teardown not proven; no further phase')
        if i['rc']==0:
            events=[json.loads(line) for line in stdout.splitlines()]
            need(events and events[0]['event']=='root_deadline_guard' and events[0]['data']['absolute_root_cutoff']==cutoff and 0 < events[0]['data']['remaining_s']<=8.0,'root absolute cutoff guard receipt absent')
            need(events[-1]=={'event':'END','data':{'disposition':'NAMESPACE_RO_DROP_METADATA_ONLY','archive_code_run':False,'no_chroot':True}},'expected exact END receipt absent')
            report['namespace_end']=True
    except Exception as exc:
        report['error']=str(exc)[:512]
    finally:
        # Even a root nonzero/deny/unknown result gets a host snapshot if the
        # launched root process has ended, a prebaseline exists and time permits.
        if before is not None and root_ended and time.monotonic()<deadline-0.5:
            try:
                i,stdout,stderr=run_phase('post',host,out,deadline-0.5)
                report['post']=i; after=parse_host(i,stdout,stderr)
                report['host_snapshots_equal']=(after==before)
                need(after==before,'host snapshots changed')
            except Exception as exc:
                report['post_error']=str(exc)[:512]
        elif report['privileged_attempted']:
            report['post_error']='post snapshot unsafe or no remaining time'
    ns=report.get('namespace',{})
    if ns.get('rc')==0 and ns.get('ended') and ns.get('complete_pipes') and ns.get('error') is None and ns.get('stderr',{}).get('bytes')==0 and report.get('namespace_end') and report.get('host_snapshots_equal') and 'error' not in report and 'post_error' not in report:
        # root independently checks END metadata, true timeout/group/namespace
        # teardown, and entire outer storage/wall envelope before any admission.
        report['disposition']='P0_METADATA_CANDIDATE_ONLY'; rc=0
    report['elapsed_before_receipt_s']=time.monotonic()-start
    size,blocks=allocation(out)
    report['pre_receipt_apparent']=size; report['pre_receipt_allocated']=blocks
    if max(size,blocks)+8*1024+EXTERNAL_RESERVE>TOTAL_NEW or time.monotonic()>=deadline:
        report['disposition']='UNKNOWN_STOP'; report['final_error']='receipt/control/storage or time margin exhausted'; rc=1
    raw=json.dumps(report,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode()+b'\n'
    need(len(raw)<=8*1024,'outer receipt cap')
    with new_file(os.path.join(out,'outer.json')) as f: write(f,raw); os.fsync(f.fileno())
    size,blocks=allocation(out)
    if max(size,blocks)+EXTERNAL_RESERVE>TOTAL_NEW or time.monotonic()>deadline: rc=1
    signal.setitimer(signal.ITIMER_REAL,0)
    return rc


if __name__=='__main__':
    sys.exit(main())
