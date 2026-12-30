"""A1-S frozen isolated compile, then sole candidate execution. No project imports."""
import ctypes, errno, hashlib, json, os, resource, signal, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "originals"
AS = 96 * 1024**2
FS = 512 * 1024
CAP = 8 * 1024**2
DENY = ("socket", "socketpair", "io_uring_setup", "clone", "clone3", "fork", "vfork", "execveat")
CC = "/usr/libexec/gcc/x86_64-linux-gnu/14/cc1plus"
AS_BIN = "/usr/bin/as"
LD = "/usr/bin/ld"
CRT = "/usr/lib/x86_64-linux-gnu"
GCC = "/usr/lib/gcc/x86_64-linux-gnu/14"
PRE = r'''
import errno, os, resource, socket, stat, time
assert os.getpid()==1 and os.sched_getaffinity(0)=={0}
assert resource.getrlimit(resource.RLIMIT_AS)==(100663296,)*2
assert resource.getrlimit(resource.RLIMIT_CPU)==(290,)*2
assert resource.getrlimit(resource.RLIMIT_FSIZE)==(524288,)*2
assert resource.getrlimit(resource.RLIMIT_CORE)==(0,)*2
assert os.statvfs('/src/guarded_main.cpp').f_flag & os.ST_RDONLY
assert os.statvfs('/').f_flag & os.ST_RDONLY
assert not os.path.exists('/workspace') and not os.path.exists('/home/agent')
assert os.readlink('/proc/self/fd/0')=='/dev/null'
assert all(stat.S_ISREG(os.fstat(i).st_mode) for i in (1,2))
for f in os.listdir('/proc/self/fd'):
    if int(f)>2:
        try: os.fstat(int(f))
        except OSError as e: assert e.errno==errno.EBADF
        else: raise AssertionError('inherited fd')
for family in (socket.AF_UNIX,socket.AF_INET,socket.AF_INET6):
    try: s=socket.socket(family,socket.SOCK_STREAM)
    except PermissionError as e: assert e.errno==errno.EPERM
    else: s.close(); raise AssertionError('socket allowed')
try: a,b=socket.socketpair()
except PermissionError as e: assert e.errno==errno.EPERM
else: a.close();b.close();raise AssertionError('socketpair allowed')
try: p=os.fork()
except PermissionError as e: assert e.errno==errno.EPERM
else:
    if p==0: os._exit(125)
    os.waitpid(p,0); raise AssertionError('fork allowed')
print('PREFLIGHT: PID1 source/root RO, CPU0 AS96MiB, socket/pair/fork EPERM, no inherited fd',flush=True)
time.sleep(0.25)
'''

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def check_pins():
    for row in (HERE / 'FREEZE_SHA256').read_text().splitlines():
        h, name = row.split('  ', 1)
        p = Path(name) if name.startswith('/') else HERE / name
        if not p.is_file() or sha(p)!=h: raise RuntimeError('freeze mismatch: '+name)
def export_bpf(p):
    sec=ctypes.CDLL('libseccomp.so.2')
    sec.seccomp_init.argtypes=[ctypes.c_uint32];sec.seccomp_init.restype=ctypes.c_void_p
    sec.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p];sec.seccomp_syscall_resolve_name.restype=ctypes.c_int
    sec.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint];sec.seccomp_rule_add.restype=ctypes.c_int
    sec.seccomp_export_bpf.argtypes=[ctypes.c_void_p,ctypes.c_int];sec.seccomp_export_bpf.restype=ctypes.c_int
    sec.seccomp_release.argtypes=[ctypes.c_void_p];sec.seccomp_release.restype=None
    ctx=sec.seccomp_init(0x7fff0000)
    if not ctx: raise RuntimeError('seccomp init')
    try:
        for name in DENY:
            nr=sec.seccomp_syscall_resolve_name(name.encode())
            if nr<0 or sec.seccomp_rule_add(ctx,0x50000|errno.EPERM,nr,0)!=0: raise RuntimeError(name)
        with p.open('xb') as f:
            if sec.seccomp_export_bpf(ctx,f.fileno())!=0: raise RuntimeError('BPF export')
    finally: sec.seccomp_release(ctx)
    if not 0<p.stat().st_size<=4096 or p.stat().st_size%8: raise RuntimeError('BPF size')

def custody():
    paths=[OUT]+list(OUT.rglob('*'))
    allocated=0; logical=0
    for p in paths:
        st=p.lstat()
        if p.is_symlink() or not (p.is_file() or p.is_dir()): raise RuntimeError('unexpected artifact type')
        allocated+=st.st_blocks*512;logical+=st.st_size
    if max(allocated,logical)>CAP: raise RuntimeError('original custody cap')
    return {'allocated':allocated,'logical':logical}

def children(pid):
    try: return [int(x) for x in Path(f'/proc/{pid}/task/{pid}/children').read_text().split()]
    except FileNotFoundError: return []
def tree(pid):
    return [pid]+[q for c in children(pid) for q in tree(c)]

def phase(role, command, mounts, deadline):
    # One actual isolated child at a time; bwrap v0.12.0 --as-pid-1
    # initial clone, no reaper fork; conservative bound <=5 total processes.
    bpf=OUT/'preexec.bpf'
    with bpf.open('rb') as f, (OUT/(role+'.stdout')).open('xb') as stdout, (OUT/(role+'.stderr')).open('xb') as stderr:
        args=['/usr/bin/bwrap','--unshare-pid','--as-pid-1','--unshare-ipc','--die-with-parent','--new-session',
            '--seccomp',str(f.fileno()),'--ro-bind','/usr','/usr','--symlink','usr/bin','/bin',
            '--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64',
            '--ro-bind','/etc/ld.so.cache','/etc/ld.so.cache','--proc','/proc','--dev','/dev',
            '--size','1048576','--tmpfs','/tmp','--clearenv','--setenv','PATH','/usr/bin',
            '--setenv','HOME','/tmp','--setenv','TMPDIR','/tmp','--setenv','LC_ALL','C',*mounts,
            '--remount-ro','/','--chdir','/tmp','--',*command]
        started=time.monotonic(); max_live=0; status=None; usage=None; problem=None
        p=None
        try:
            p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,close_fds=True,pass_fds=(f.fileno(),),start_new_session=True)
            while True:
                ids=tree(p.pid);max_live=max(max_live,1+len(ids))
                if max_live>4 or time.monotonic()>=deadline: raise RuntimeError('process bound/deadline')
                pid,status,usage=os.wait4(p.pid,os.WNOHANG)
                if pid: p.returncode=os.waitstatus_to_exitcode(status);break
                time.sleep(.01)
        except Exception as e:
            problem=type(e).__name__+': '+str(e)
            if p is not None and p.returncode is None:
                # kill monitor and all observed descendants, then reap monitor;
                # bwrap die-with-parent terminates the private PID namespace.
                for pid in reversed(tree(p.pid)):
                    try: os.kill(pid,signal.SIGKILL)
                    except ProcessLookupError: pass
                _,status,usage=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(status)
        record={'role':role,'args':args,'elapsed_s':time.monotonic()-started,'exit':p.returncode if p else 125,'problem':problem,
            'observed_max_processes':max_live,'wait4_maxrss_kib':usage.ru_maxrss if usage else None,
            'wait4_cpu_s':usage.ru_utime+usage.ru_stime if usage else None,
            'stdout_sha256':sha(OUT/(role+'.stdout')),'stderr_sha256':sha(OUT/(role+'.stderr')),'bpf_sha256':sha(bpf)}
        with (OUT/(role+'.json')).open('x') as log: json.dump(record,log,indent=2,sort_keys=True)
    custody()
    if record['exit']!=0 or problem: raise RuntimeError(role+' stopped; preserve original')
    return record

def main():
    assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
    assert os.sched_getaffinity(0)=={0} and resource.getrlimit(resource.RLIMIT_AS)==(AS,AS)
    assert resource.getrlimit(resource.RLIMIT_FSIZE)==(FS,FS) and resource.getrlimit(resource.RLIMIT_CPU)==(290,290)
    assert resource.getrlimit(resource.RLIMIT_CORE)==(0,0) and resource.getrlimit(resource.RLIMIT_NOFILE)==(1024,1024)
    assert len(sys.argv)==2 and sys.argv[1] in ('compile','run')
    deadline=time.monotonic()+140  # both phases <=280s on CPU0, 20s total margin
    check_pins()
    if sys.argv[1]=='compile':
        OUT.mkdir(exist_ok=False)
        export_bpf(OUT/'preexec.bpf')
        src=sum((['--ro-bind',str(HERE/name),'/src/'+name] for name in ('guarded_main.cpp','processor.hpp','verify.cpp')),[])
        r=phase('preflight',['/usr/bin/python3','-I','-S','-B','-c',PRE],src,deadline)
        if r['observed_max_processes']<3 or (OUT/'preflight.stdout').read_text().strip()!='PREFLIGHT: PID1 source/root RO, CPU0 AS96MiB, socket/pair/fork EPERM, no inherited fd': raise RuntimeError('preflight evidence incomplete')
        asm,obj,exe=(OUT/n for n in ('candidate.s','candidate.o','candidate.bin'))
        for p in (asm,obj,exe):
            with p.open('xb'): pass
        phase('cc1plus',[CC,'-quiet','-imultiarch','x86_64-linux-gnu','-D_GNU_SOURCE','/src/guarded_main.cpp','-quiet','-dumpbase','guarded_main.cpp','-mtune=generic','-march=x86-64','-O0','-std=c++17','-fasynchronous-unwind-tables','-o','/out/candidate.s'],src+['--bind',str(asm),'/out/candidate.s'],deadline)
        phase('as',[AS_BIN,'--64','-o','/out/candidate.o','/src/candidate.s'],['--ro-bind',str(asm),'/src/candidate.s','--bind',str(obj),'/out/candidate.o'],deadline)
        phase('ld',[LD,'--build-id','--eh-frame-hdr','-m','elf_x86_64','--hash-style=gnu','--as-needed','-dynamic-linker','/lib64/ld-linux-x86-64.so.2','-pie','-o','/out/candidate.bin',CRT+'/Scrt1.o',CRT+'/crti.o',GCC+'/crtbeginS.o','-L'+GCC,'-L'+CRT,'-L/usr/lib','/src/candidate.o','-lstdc++','-lm','-lgcc_s','-lgcc','-lc','-lgcc_s','-lgcc',GCC+'/crtendS.o',CRT+'/crtn.o'],['--ro-bind',str(obj),'/src/candidate.o','--bind',str(exe),'/out/candidate.bin'],deadline)
        if exe.read_bytes()[:4]!=b'\x7fELF' or not all(p.stat().st_size>0 for p in (asm,obj,exe)): raise RuntimeError('missing compiled output')
        exe.chmod(0o500)
        with (OUT/'COMPILE_READY.json').open('x') as f: json.dump({'binary_sha256':sha(exe),'asm_sha256':sha(asm),'object_sha256':sha(obj),'freeze_sha256':sha(HERE/'FREEZE_SHA256'),'bpf_sha256':sha(OUT/'preexec.bpf'),'custody':custody()},f,sort_keys=True,indent=2)
    else:
        ready=json.loads((OUT/'COMPILE_READY.json').read_text());exe=OUT/'candidate.bin'
        if ready['binary_sha256']!=sha(exe) or ready['bpf_sha256']!=sha(OUT/'preexec.bpf') or ready['freeze_sha256']!=sha(HERE/'FREEZE_SHA256'): raise RuntimeError('compiled candidate pin mismatch')
        with (OUT/'ACTUAL_ONCE').open('x') as f: f.write(ready['binary_sha256']+'\n')
        phase('actual',['/candidate'],['--ro-bind',str(exe),'/candidate'],deadline)
        if sha(exe)!=ready['binary_sha256'] or 'BOUNDARY: PID1 CPU0 AS96MiB' not in (OUT/'actual.stderr').read_text(): raise RuntimeError('boundary/output pin missing')
    print(json.dumps(custody(),sort_keys=True),flush=True)
if __name__=='__main__':
    try: main()
    except Exception as e:
        # Marker and per-role originals remain; no automatic retry.
        print(type(e).__name__+': '+str(e),file=sys.stderr,flush=True);sys.exit(125)
