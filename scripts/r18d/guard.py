"""Static review only. NO admitted provider, NO active R18-D experiment in this revision."""
# This unconditional stop precedes even local imports, clocks, output, manager IPC or data reads.
# No command-line option, environment variable, self-reported digest or marker can open it.
# An independent authority must bind the immutable image and limits BEFORE Python starts.
raise SystemExit(3)
import os, sys, time
from pathlib import Path
from signal import SIGKILL
import ctypes as C, json, resource as R, re, stat, subprocess
HERE=Path(__file__).resolve().parent
OUT=Path('/r18-out');TOOLS=Path('/r18/build')
class Stop(Exception):pass
def need(ok,what):
    if not ok:raise Stop(what)
def digest(p,limit):
    import hashlib
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=limit,'attestation file')
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(65536),b''):h.update(b)
    return h.hexdigest()
def load(p):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=65536,'attestation JSON')
    return json.loads(p.read_bytes())

M=1<<20
UNIT='genesis-r18-d.service'
ELF_MANIFEST='40a40b3969928e9410478443b9b313d99d1aceb000547d2247f731b8585c1124'
STAGE='launch'
LEDGER={'status':'UNKNOWN','arms':{a:{'reservation_consumed':False,'exec_witness':'NOT_RESERVED','completion':'NOT_RESERVED'} for a in 'AC'},'coarse':{},'new_generations':0,
        'deliveries':0,'attempted_requests':1,'commands':[]}
ADMITTED_FS=False
RESERVED=False
RECEIPT_WRITES=0
RECEIPT_BYTES=0
LIBC=C.CDLL(None,use_errno=True)
def ticks():
    return int(Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19])
def start_cutoff():
    # starttime is counted from boot. Floor at full tick; charge bootstrap and suspend conservatively.
    hz=os.sysconf('SC_CLK_TCK'); m=time.monotonic_ns()
    age=time.clock_gettime_ns(time.CLOCK_BOOTTIME)-ticks()*10**9//hz
    need(age>=0,'kernel start clock')
    return m-age-((10**9+hz-1)//hz)
T0=start_cutoff()
def checktime():
    need(time.monotonic_ns()-T0<24*10**9,'soft stop for receipt/cleaning')
def wall():
    need(os.uname().machine=='x86_64' and C.sizeof(C.c_void_p)==8,'timer ABI')
    class Ev(C.Structure):
        _fields_=[('value',C.c_uint64),('signo',C.c_int),('notify',C.c_int),('pad',C.c_byte*48)]
    class TS(C.Structure):_fields_=[('sec',C.c_long),('ns',C.c_long)]
    class IT(C.Structure):_fields_=[('interval',TS),('value',TS)]
    rt=C.CDLL('librt.so.1',use_errno=True);tid=C.c_void_p(); ev=Ev(0,int(SIGKILL),0)
    need(C.sizeof(ev)==64 and rt.timer_create(time.CLOCK_MONOTONIC,C.byref(ev),C.byref(tid))==0,'hard timer create')
    s,n=divmod(T0+28*10**9,10**9); it=IT(TS(0,0),TS(s,n))
    need(rt.timer_settime(tid,1,C.byref(it),None)==0,'absolute hard cutoff') # TIMER_ABSTIME
    checktime()
def status():
    return dict(l.split(':',1) for l in Path('/proc/self/status').read_text().splitlines() if ':' in l)
def minlimit(r,cap):
    soft,hard=R.getrlimit(r);h=cap if hard<0 else min(hard,cap)
    R.setrlimit(r,(h,h))
def filter_sockets():
    # Additional to PrivateNetwork. No network, device control, namespace changes or new code producers.
    sec=C.CDLL('libseccomp.so.2',use_errno=True)
    sec.seccomp_init.argtypes=[C.c_uint32];sec.seccomp_init.restype=C.c_void_p
    sec.seccomp_syscall_resolve_name.argtypes=[C.c_char_p]
    sec.seccomp_rule_add.argtypes=[C.c_void_p,C.c_uint32,C.c_int,C.c_uint]
    sec.seccomp_load.argtypes=[C.c_void_p];sec.seccomp_release.argtypes=[C.c_void_p]
    ctx=sec.seccomp_init(0x7fff0000)
    need(ctx,'seccomp unavailable')
    for name in ('socket','socketpair','connect','accept','accept4','bind','listen','sendto','recvfrom',
                 'sendmsg','recvmsg','ioctl','ptrace','mount','umount2','unshare','setns','io_uring_setup',
                 'bpf','mknod','mknodat','memfd_create','sched_setaffinity'):
        nr=sec.seccomp_syscall_resolve_name(name.encode())
        # On the pinned x86_64 ABI an old libseccomp may not name a newer syscall. Fail closed,
        # rather than interpreting an unrecognized operation as a restriction.
        need(nr>=0 and sec.seccomp_rule_add(ctx,0x00050001,nr,0)==0,'seccomp rule '+name)
    need(sec.seccomp_load(ctx)==0,'seccomp load');sec.seccomp_release(ctx)
def capsule():
    global ADMITTED_FS
    need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,'use -I -B -S')
    need(0 not in (os.getuid(),os.geteuid()) and os.getuid()==os.geteuid() and os.getgid()==os.getegid(),'unprivileged')
    st=status()
    need(all(int(st[k],16)==0 for k in ('CapEff','CapPrm','CapAmb')) and int(st['NoNewPrivs'])==1
         and int(st['Threads'])==1 and len(os.sched_getaffinity(0))==1,'initial privilege/thread/affinity')
    # No inherited output pipe, writable regular file, directory handle, GPU or service socket.
    for raw in os.listdir('/proc/self/fd'):
        try: p=os.readlink('/proc/self/fd/'+raw)
        except FileNotFoundError:continue
        need(int(raw)<3 and p=='/dev/null','ambient fd')
    rw=[]
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        a,b=line.split(' - ');m=a.split();f=b.split();opts=set(m[5].split(','))
        need(not any(k.startswith(('shared:','master:','propagate_from:')) for k in m[6:]),'mount propagation')
        if 'rw' in opts:
            rw.append(m[4]);need(m[4]==str(OUT) and m[3]=='/' and f[0]=='tmpfs' and
                 {'nodev','nosuid','noexec'}<=opts,'unconfined writable mount')
    need(rw==[str(OUT)] and not list(OUT.iterdir()),'empty exclusive quota mount')
    v=os.statvfs(OUT)
    need(0<v.f_blocks*v.f_frsize<=3*M and 0<v.f_files<=32 and v.f_frsize<=4096,'tmpfs blocks/inodes')
    need(v.f_favail>=26 and v.f_bavail*v.f_frsize>=2*24576,'no reserved receipt/inode headroom')
    need(not ({p.name for p in Path('/dev').iterdir()}-{'null','zero','random','urandom'}),
         'unexpected device or device alias')
    # In addition to the nodev writable mount, the pre-reviewed service exposes ONLY these
    # read-only system/input roots; no host home/repository/socket bind or block device.
    need(not (Path('/dev/dri').exists() or Path('/dev/nvidia0').exists()),'device isolation')
    ADMITTED_FS=True
def live_group():
    txt=Path('/proc/self/cgroup').read_text().splitlines()
    groups={c:p for line in txt for _,names,p in [line.split(':',2)] for c in (names.split(',') if names else ['unified'])}
    need(all('..' not in Path(p).parts and p.startswith('/') for p in groups.values()),'cgroup path')
    paths=list(groups.values());need(any(p.endswith('/'+UNIT) for p in paths),'not own service')
    agg=False
    if 'unified' in groups:
        p=groups['unified'];d=Path('/sys/fs/cgroup')/p.lstrip('/')
        if p.endswith('/'+UNIT) and (d/'memory.max').is_file():
            s=(d/'memory.max').read_text().strip();swap=(d/'memory.swap.max').read_text().strip()
            ids=(d/'cgroup.procs').read_text().split()
            agg=s.isdigit() and 0<int(s)<=512*M and swap=='0' and ids==[str(os.getpid())]
    if not agg and 'memory' in groups:  # hybrid: a unified membership need not carry memory
        p=groups['memory'];d=Path('/sys/fs/cgroup/memory')/p.lstrip('/')
        if p.endswith('/'+UNIT) and (d/'memory.memsw.limit_in_bytes').is_file():
            lim=int((d/'memory.limit_in_bytes').read_text())
            comb=int((d/'memory.memsw.limit_in_bytes').read_text())
            agg=(0<lim<=512*M and 0<comb<=512*M and (d/'memory.use_hierarchy').read_text().strip()=='1'
                 and (d/'cgroup.procs').read_text().split()==[str(os.getpid())])
    # Conservative fallback never assumes a 64-MiB-hard parent can give a child 384 MiB.
    # Both inherit <=64 MiB in this branch. Loading VTK may then fail: no retry.
    _,hard=R.getrlimit(R.RLIMIT_AS)
    need(agg or 0<hard<=64*M,'no kernel candidate for whole-tree memory bound')
    # Neither the AS fallback nor a naked controller file establishes kernel/cache/swap,
    # full ancestry or exclusive charging. This revision's external-proof fuse stays closed.
    if agg:
        # aggregate remains the hard authority; retain child headroom, soft-cap trusted supervisor
        soft,hard=R.getrlimit(R.RLIMIT_AS);R.setrlimit(R.RLIMIT_AS,(min(64*M,hard) if hard>0 else 64*M,hard))
    LEDGER['memory_guard']='kernel cgroup' if agg else 'inherited hard AS <=64MiB on both'
    return paths
SLOT_BYTES=24576
def prepare_slots():
    for n in (0,1):
        path=OUT/('receipt.slot%d'%n)
        with path.open('xb') as f:
            os.posix_fallocate(f.fileno(),0,SLOT_BYTES)
            need(os.fstat(f.fileno()).st_blocks*512>=SLOT_BYTES,'receipt space not reserved')
def stage(name):
    global STAGE
    STAGE=name;LEDGER['stage']=name;flush()
def flush():
    global RECEIPT_WRITES,RECEIPT_BYTES
    if not RESERVED:return
    import hashlib
    need(RECEIPT_WRITES<64,'receipt write count')
    seq=RECEIPT_WRITES+1;LEDGER['snapshot_seq']=seq
    LEDGER['elapsed_to_snapshot_ns']=time.monotonic_ns()-T0
    LEDGER['prior_receipt_bytes_written']=RECEIPT_BYTES
    data=(json.dumps(LEDGER,sort_keys=True,separators=(',',':'))+'\n').encode()
    header=('%d %d %s\n'%(seq,len(data),hashlib.sha256(data).hexdigest())).encode()
    need(len(data)+len(header)<=SLOT_BYTES,'receipt bound')
    block=(header+data).ljust(SLOT_BYTES,b' ')
    # No truncate, fresh inode or out-of-quota copy. Earlier valid slot remains intact.
    with (OUT/('receipt.slot%d'%(seq%2))).open('r+b',buffering=0) as f:
        need(os.pwrite(f.fileno(),block,0)==SLOT_BYTES,'partial receipt');os.fsync(f.fileno())
    RECEIPT_WRITES=seq;RECEIPT_BYTES+=SLOT_BYTES
def run(tag,argv, *,manager=None):
    global STAGE
    STAGE=tag;LEDGER['stage']=tag;checktime();parent=os.getpid()
    op=OUT/(tag+'.out');err=OUT/(tag+'.err')
    env=dict(PATH='/usr/bin:/bin',LC_ALL='C',LANG='C',HOME='/nonexistent',TMPDIR=str(OUT),
             CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
             VTK_SMP_MAX_THREADS='1',TBB_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    if manager=='user':
        uid=os.getuid(); env.update(XDG_RUNTIME_DIR='/run/user/'+str(uid),
             DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
    def protect():
        if LIBC.prctl(1,int(SIGKILL),0,0,0)!=0 or os.getppid()!=parent:os._exit(125)
        minlimit(R.RLIMIT_AS,384*M);minlimit(R.RLIMIT_NPROC,0);minlimit(R.RLIMIT_CORE,0)
        minlimit(R.RLIMIT_FSIZE,4*M)
    t=time.monotonic_ns()
    rec={'tag':tag,'start_request_ns':t-T0,'exec_witness':'UNCONFIRMED','completion':'UNKNOWN',
         'returncode':None,'elapsed_ns':None,'stdout_bytes':None,'stderr_bytes':None}
    LEDGER['commands'].append(rec);flush()
    arm=tag[-1] if tag in ('extract-A','extract-C') else None
    proc=None;code=None
    try:
        with op.open('xb') as out,err.open('xb') as e:
            proc=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=out,stderr=e,env=env,
                                  cwd=OUT,close_fds=True,preexec_fn=protect)
            rec['created_pid']=proc.pid  # Popen returning is NOT an exec witness.
            try:
                st=os.stat('/proc/%d/exe'%proc.pid); wanted=os.stat(argv[0])
                if (st.st_dev,st.st_ino)==(wanted.st_dev,wanted.st_ino):
                    rec['exec_witness']='observed matching executable inode'
                    if arm:LEDGER['arms'][arm]['exec_witness']=rec['exec_witness']
            except (FileNotFoundError,PermissionError,ProcessLookupError):pass
            flush()
            try:code=proc.wait(timeout=max(.001,(T0+23*10**9-time.monotonic_ns())/10**9))
            except subprocess.TimeoutExpired:
                rec['timeout']=True
                try:proc.kill()
                except ProcessLookupError:pass
                remaining=min(.15,max(0,(T0+25*10**9-time.monotonic_ns())/10**9))
                if remaining>0:
                    try:code=proc.wait(timeout=remaining)
                    except subprocess.TimeoutExpired:pass
                raise Stop('command timeout; outer verified reclaim required: '+tag)
        need(code==0 and err.stat().st_size==0,'command integrity: '+tag);checktime()
    finally:
        rec['returncode']=code;rec['completion']='REAPED' if code is not None else 'UNCONFIRMED'
        rec['elapsed_ns']=time.monotonic_ns()-t
        for k,p in (('stdout_bytes',op),('stderr_bytes',err)):
            if p.exists():rec[k]=p.stat().st_size
        if arm:LEDGER['arms'][arm]['child_completion']=rec['completion']
        flush()
    if err.stat().st_size==0:err.unlink()   # accounted; keep space for failure receipts
    return op
def dur(s):
    if s=='0':return 0
    m=re.fullmatch(r'(\d+)(us|ms|s)',s);need(m is not None,'unrecognized timer unit')
    return int(m[1])*{'us':1,'ms':1000,'s':1000000}[m[2]]
def service(mode,paths):
    # A local manager status read, never a unit creation/edit or Internet call. This is the
    # only child allowed to use local IPC, and only against a pre-reviewed manager endpoint.
    props='Id MainPID ControlGroup Type ActiveState RuntimeMaxUSec RuntimeRandomizedExtraUSec TimeoutStartUSec TimeoutStopUSec KillMode KillSignal SendSIGKILL Restart PrivateNetwork ExecStartPre ExecStartPost ExecStop ExecStopPost StandardOutput StandardError'
    p=run('manager',['/bin/systemctl','--'+mode,'--no-pager','--all','show',UNIT,*['--property='+k for k in props.split()]],manager=mode)
    need(p.stat().st_size<=8192,'unit reply length')
    vals=dict(l.split('=',1) for l in p.read_text().splitlines() if '=' in l)
    need(vals['Id']==UNIT and vals['MainPID']==str(os.getpid()) and vals['ControlGroup'] in paths
         and vals['Type']=='simple' and vals['ActiveState']=='active','wrong outer deadline owner')
    need(vals['KillMode']=='control-group' and vals['KillSignal'] in ('9','SIGKILL','KILL')
         and vals['SendSIGKILL']=='yes' and vals['Restart']=='no' and vals['PrivateNetwork']=='yes'
         and vals['StandardOutput']==vals['StandardError']=='null','service containment')
    need(all(k in vals and not vals[k] for k in ('ExecStartPre','ExecStartPost','ExecStop','ExecStopPost')),'extra service commands')
    # An absent property (including older 245.x managers) is not 0. Accepting such a
    # manager requires independently verified exact manager build/schema + whole-job bound.
    need('RuntimeRandomizedExtraUSec' in vals and dur(vals['RuntimeRandomizedExtraUSec'])==0,
         'no independently attested compatible manager deadline schema')
    a,b,c=(dur(vals[k]) for k in ('TimeoutStartUSec','RuntimeMaxUSec','TimeoutStopUSec'))
    need(0<a<=2000000 and 0<b<=24000000 and 0<c<=2000000 and a+b+c<=28000000,'unit wall envelope')
    LEDGER['reported_service_limits_us']=[a,b,c];LEDGER['single_cpu']=list(os.sched_getaffinity(0));p.unlink()
def libs():
    manifest=HERE/'elf_pins.json';need(digest(manifest,32768)==ELF_MANIFEST,'ELF manifest seal')
    pins=load(manifest);loader=Path('/lib64/ld-linux-x86-64.so.2')
    need(digest(loader.resolve(),4*M)==pins['loader'] and not Path('/etc/ld.so.preload').exists(),'loader/preload')
    for tool in ('genesis-inspect','genesis-check'):
        result=run('libs-'+tool,[str(loader),'--list',str(TOOLS/'runtime/bin'/tool)])
        need(result.stat().st_size<=16384,'loader trace size')
        found={}
        for line in result.read_text().splitlines():
            s=line.strip()
            if s.startswith('linux-vdso.so.1 ('):continue
            m=re.fullmatch(r'(\S+) => (/\S+) \(0x[0-9a-fA-F]+\)',s)
            if m:son,path=m.groups()
            else:
                m=re.fullmatch(r'(/\S+) \(0x[0-9a-fA-F]+\)',s);need(m,'unresolved dependency')
                path=m[1];son=os.path.basename(path)
            need(son not in found and son in pins[tool],'unexpected library')
            found[son]=digest(Path(path).resolve(),128*M)
        need(found==pins[tool],'resolved ELF library identity');result.unlink()
    LEDGER['elf_manifest']=ELF_MANIFEST
def main():
    global RESERVED,STAGE
    need(len(sys.argv)==3 and re.fullmatch('[0-9a-f]{64}',sys.argv[2]) and sys.argv[1] in ('--approved-system','--approved-user'),'controller approval mode')
    mode=sys.argv[1].split('-')[-1]
    proof=HERE/'source_seal.json';need(digest(proof,4096)==sys.argv[2],'reviewed source seal')
    pins=load(proof);need(set(pins)=={'guard.py','case.py','measure.py','elf_pins.json'},'source seal paths')
    for k,v in pins.items():need(digest(HERE/k,131072)==v,'sealed source: '+k)
    LEDGER['source_seal']=sys.argv[2]
    # Secondary consistency check only. It cannot authenticate this interpreter/guard.
    sys.path.insert(0,str(HERE))
    from case import verify,run_case
    wall();capsule();paths=live_group();checktime()
    os.umask(0o077)
    # Single invocation in this capsule, with a nonrenewable external controller reservation.
    with (OUT/'attempt.lock').open('xb') as f:f.write(b'R18-D-01\n')
    prepare_slots();RESERVED=True;flush()
    service(mode,paths);filter_sockets();checktime()
    stage('sealed-inputs');original=verify(checktime);stage('ELF-libraries');libs();checktime()
    result=run_case(run,checktime,LEDGER,flush,stage,original)
    # No unaccounted cleanup process: remove only bounded transient stdout/stderr, retain two
    # arms, proofs and receipt in the quota mount. No copy to another filesystem.
    stage('local-result-not-outer-handoff');checktime()
    LEDGER.update(status='PENDING_OUTER_HANDOFF',local_result=result)
    v=os.statvfs(OUT);LEDGER['filesystem_capacity']=v.f_blocks*v.f_frsize
    LEDGER['allocated_before_final_receipt']=(v.f_blocks-v.f_bfree)*v.f_frsize
    LEDGER['self_peak_RSS_KiB']=R.getrusage(R.RUSAGE_SELF).ru_maxrss
    LEDGER['largest_sequential_child_peak_RSS_KiB']=R.getrusage(R.RUSAGE_CHILDREN).ru_maxrss
    LEDGER['sum_of_peaks_is_only_an_upper_bound']=True
    LEDGER['retained_bytes_before_final_receipt']={str(p.relative_to(OUT)):p.stat().st_size
         for p in OUT.rglob('*') if p.is_file()}
    flush()
    return 3  # never certify complete retention/reclamation from inside a tree
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        # Nonadmitted invocations must not open/write files, start tools or read case data.
        if RESERVED:
            try:
                LEDGER.update(status='UNKNOWN',stage=STAGE,reason=str(e)[:200]);flush()
            except Exception:
                sys.exit(4)  # no verified last receipt: outer witness must report it
        sys.exit(3)
