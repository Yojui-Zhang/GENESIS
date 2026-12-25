"""One standard GNU tar preparation of the audited public base; no payload execution."""
import hashlib
import json
import os
import resource
import signal
import stat
import subprocess
import sys
import time

ARCHIVE_SIZE = 3722961
ARCHIVE_SHA = 'b1382140c8e6c1b83d2aa7a1e2f1ea96d049110e9e75f79ea64af63ec0fa5a53'
AUDIT_SIZE = 47613
AUDIT_SHA = 'e4a2fb5597acc2954e5931514564368755c5bcc3a917964c9165b57fa246099d'
RETAINED_APPARENT = 3746906 + 51768 + 13177  # retained failed T03
RETAINED_ALLOCATED = 3788800 + 61440 + 28672  # retained failed T03
BUDGET = 20 * 1024**2
CONTROL_RESERVE = 256 * 1024
MAX_FILE = 4997904
LOG_CAP = 16 * 1024
TAR = '/usr/bin/tar'
TAR_ARGS = ['--extract', '--gzip', '--file=-', '--no-same-owner', '--no-same-permissions',
            '--keep-old-files', '--no-acls', '--no-xattrs', '--no-selinux', '--restrict']


def fail(message):
    raise ValueError(message)


def deadline(*_):
    fail('inner deadline')


def identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_ctime_ns, st.st_mtime_ns


def opened(path, size):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    f = os.fdopen(fd, 'rb')
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077 or st.st_size != size:
        f.close()
        fail('unexpected private retained file')
    return f, st


def hash_file(f):
    h = hashlib.sha256()
    for b in iter(lambda: f.read(65536), b''):
        h.update(b)
    return h.hexdigest()


def write_exact(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb', buffering=0) as f:
        if f.write(data) != len(data):
            fail('short write')
        os.fsync(f.fileno())


def read_audit(path):
    f, st = opened(path, AUDIT_SIZE)
    with f:
        b = f.read(AUDIT_SIZE)
        if hashlib.sha256(b).hexdigest() != AUDIT_SHA or identity(st) != identity(os.fstat(f.fileno())):
            fail('audit hash/identity')
    a = json.loads(b)
    if a['disposition'] != 'STATIC_BASE_SHAPE_AND_TOOL_METADATA_ONLY' or a['input_sha256'] != ARCHIVE_SHA or not a['input_verified'] or a['counts'] != {'dir':97,'file':84,'symlink':340} or a['setid_members'] or a['regular_payload_bytes'] != 8459479:
        fail('audit outcome mismatch')
    rows = {}
    for row in a['members']:
        p, kind, size, mode, _, _, link, *_ = row
        if p in rows or p.startswith('/') or (p != '.' and any(c in ('', '.', '..') for c in p.split('/'))) or kind not in ('dir','file','symlink') or size < 0:
            fail('unexpected audited member')
        if p != '.':
            pp = p.rpartition('/')[0] or '.'
            if pp not in rows or rows[pp][1] != 'dir':
                fail('archive parent not earlier explicit directory')
        rows[p] = row
    if len(rows) != 521 or max(r[2] for r in rows.values()) != MAX_FILE:
        fail('audit row geometry')
    return a, rows


def extract(f, root, output, result):
    # No host environment options, hooks, ownership restore or archive execution.
    log = os.path.join(output, 'tar.log')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(log, flags, 0o600)
    n = 0
    with os.fdopen(fd, 'wb', buffering=0) as logf:
        proc = subprocess.Popen([TAR, *TAR_ARGS, '--directory='+root], stdin=f,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                cwd=output, env={'PATH':'/usr/bin:/bin', 'LC_ALL':'C'})
        try:
            while True:
                if n >= LOG_CAP:
                    fail('tar log cap before proven EOF')
                b = os.read(proc.stdout.fileno(), min(4096, LOG_CAP-n))
                if not b:
                    break
                if logf.write(b) != len(b):
                    fail('short tar log write')
                n += len(b)
            result['tar_rc'] = proc.wait()
            if result['tar_rc']:
                fail('GNU tar returned nonzero')
        finally:
            result['tar_log_bytes'] = n
            os.fsync(logf.fileno())
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=1)
            proc.stdout.close()


def verify(root, a, rows, result):
    todo = ['.']; observed = set(); size = alloc = files = 0
    while todo:
        p = todo.pop()
        if p in observed or p not in rows:
            fail('extra/duplicate extracted path')
        observed.add(p)
        actual = root if p == '.' else os.path.join(root, p)
        st = os.lstat(actual)
        row = rows[p]
        kind = ('dir' if stat.S_ISDIR(st.st_mode) else 'file' if stat.S_ISREG(st.st_mode)
                else 'symlink' if stat.S_ISLNK(st.st_mode) else 'unexpected')
        if kind != row[1] or st.st_uid != os.getuid() or st.st_gid != os.getgid() or st.st_mode & 0o6000:
            fail('extracted type/owner/set-ID mismatch')
        mode = stat.S_IMODE(st.st_mode)
        if kind == 'symlink':
            if os.readlink(actual) != row[6] or st.st_size != len(os.fsencode(row[6])):
                fail('symlink text/size changed')
        elif mode & 0o777 != int(row[3],8) & 0o700:
            fail('owner-only umask mode mismatch')
        if kind == 'file':
            if st.st_size != row[2] or st.st_nlink != 1:
                fail('file size/link count mismatch')
            files += st.st_size
        if kind == 'dir':
            with os.scandir(actual) as children:
                for c in children:
                    todo.append(c.name if p == '.' else p+'/'+c.name)
        size += st.st_size; alloc += st.st_blocks*512
        result['observed_count'] = len(observed)
        result['tree_apparent_bytes'] = size; result['tree_allocated_bytes'] = alloc
        if size + RETAINED_APPARENT + CONTROL_RESERVE > BUDGET or alloc + RETAINED_ALLOCATED + CONTROL_RESERVE > BUDGET:
            fail('aggregate storage estimate exceeded')
    if observed != set(rows) or files != a['regular_payload_bytes']:
        fail('missing member or file byte sum')
    selected = {}
    for p, meta in a['selected'].items():
        if rows[p][1] != 'file':
            fail('selected leaf is not regular')
        fd = os.open(os.path.join(root,p), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(fd,'rb') as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size != meta['bytes']:
                fail('selected file type/size')
            h = hash_file(f)
            if h != meta['sha256'] or identity(st) != identity(os.fstat(f.fileno())):
                fail('selected hash/identity')
        selected[p] = {'bytes':meta['bytes'], 'sha256':h}
    result['selected_verified'] = selected
    result['disposition'] = 'PRIVATE_BASE_EXTRACTED_STATICALLY_VERIFIED_ONLY'


def main():
    if len(sys.argv) != 4:
        fail('usage: base_prepare.py archive audit.json new-private-output-directory')
    src, audit, output = map(os.path.abspath,sys.argv[1:])
    if os.getuid() == 0 or os.getuid() != os.geteuid() or os.getgid() != os.getegid() or len(os.sched_getaffinity(0)) != 1:
        fail('one nonroot CPU and equal real/effective IDs required')
    st = os.lstat(output)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_gid != os.getgid() or stat.S_IMODE(st.st_mode) != 0o700 or os.listdir(output):
        fail('fresh private empty output directory required')
    vfs = os.statvfs(output)
    if not 0 < vfs.f_frsize <= 4096 or vfs.f_bavail*vfs.f_frsize < BUDGET:
        fail('storage prerequisite')
    os.umask(0o077)
    # Inherited finite normal-file ceiling; not a global crash-output proof.
    resource.setrlimit(resource.RLIMIT_FSIZE,(MAX_FILE,MAX_FILE))
    root = os.path.join(output,'rootfs')
    result = {'disposition':'UNKNOWN_STOP','archive_sha256':ARCHIVE_SHA,'audit_sha256':AUDIT_SHA,
              'extracted':False,'executed_payload':False,'observed_count':0,
              'retained_apparent_bytes':RETAINED_APPARENT,'retained_allocated_bytes':RETAINED_ALLOCATED,
              'tar_argv':TAR_ARGS}
    start=time.monotonic(); rc=1
    signal.signal(signal.SIGALRM,deadline); signal.alarm(27)
    try:
        a, rows=read_audit(audit)
        f, st0=opened(src,ARCHIVE_SIZE)
        with f:
            if hash_file(f) != ARCHIVE_SHA or identity(st0) != identity(os.fstat(f.fileno())):
                fail('archive hash/identity mismatch')
            f.seek(0)
            os.mkdir(root,0o700)
            result['extraction_attempted']=True
            extract(f,root,output,result)
            if identity(st0) != identity(os.fstat(f.fileno())):
                fail('archive changed during extraction')
        result['extracted']=True
        verify(root,a,rows,result)
        rc=0
    except Exception as exc:
        result['disposition']='UNKNOWN_STOP'
        result['error']=f'{type(exc).__name__}: {exc}'[:512]
    signal.alarm(0)
    result['wall_s']=time.monotonic()-start
    raw=json.dumps(result, ensure_ascii=True,separators=(',',':')).encode()+b'\n'
    if len(raw)>64*1024:
        fail('receipt length cap')
    write_exact(os.path.join(output,'prepare.json'),raw)
    return rc


if __name__=='__main__':
    sys.exit(main())
