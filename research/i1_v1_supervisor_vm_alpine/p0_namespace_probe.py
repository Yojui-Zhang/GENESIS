"""T04-P0 infrastructure metadata only; run exact reviewed text inline, never archive code."""
import errno
import hashlib
import json
import math
import os
import re
import signal
import stat
import subprocess
import sys
import time

ROOT_ID = (2064, 54067205, 0o700, 1000, 1000)
NS = ('mnt', 'net', 'ipc', 'pid')
ARTIFACTS = (
    ('T01_archive', 3722961, 'b1382140c8e6c1b83d2aa7a1e2f1ea96d049110e9e75f79ea64af63ec0fa5a53'),
    ('T02_audit', 47613, 'e4a2fb5597acc2954e5931514564368755c5bcc3a917964c9165b57fa246099d'),
    ('T03_failure', 644, 'f074cbdb56d60cec96fb61ee6875874d8fc0b3279c1c55e64e73a3bbfc654722'),
    ('T03_tar_log', 148, 'ce85dc3a22a06bfaa3cb446b13ee44f887fda8c52ece432e4e62a8aa231ea4e2'),
    ('T03R1_receipt', 4763, 'd66cd38b54bb18fccdd7bd4a2dbf1b6e35c081393042e85045c4fcf3469eeb1f'),
)
ENV = {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LC_ALL': 'C'}
EMITTED = 0
EMIT_CAP = 48 * 1024
ROOT_DEADLINE = None


def need(ok, message):
    if not ok:
        raise ValueError(message)


def deadline(*_):
    raise ValueError('inner deadline')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def emit(tag, data):
    global EMITTED
    raw = json.dumps({'event':tag, 'data':data}, sort_keys=True, separators=(',',':')) + '\n'
    n = len(raw.encode('ascii'))
    need(EMITTED+n <= EMIT_CAP-(0 if tag == 'STOP' else 1024), 'emission cap')
    sys.stdout.write(raw); sys.stdout.flush(); EMITTED += n


def stable(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def root_id(path):
    need(path.startswith('/') and os.path.realpath(path) == path and not any(c.isspace() for c in path), 'root path canonicality')
    st = os.lstat(path)
    need(stat.S_ISDIR(st.st_mode), 'root not directory')
    found = (st.st_dev, st.st_ino, stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid)
    need(found == ROOT_ID, 'root identity mismatch')
    return found


def ns_ids():
    return {n:os.readlink('/proc/self/ns/'+n) for n in NS}


def mounts():
    with open('/proc/self/mountinfo','rb') as f:
        raw=f.read(1024*1024+1)
    need(len(raw)<=1024*1024,'mountinfo cap')
    table=[]
    for line in raw.decode('ascii').splitlines():
        a,b=line.split(' - ',1); x=a.split(); y=b.split()
        need(len(x)>=6 and len(y)>=3,'mountinfo malformed')
        table.append({'id':x[0],'parent':x[1],'device':x[2],'root':x[3],'target':x[4],
                      'vfs':x[5].split(','),'optional':x[6:],'fs':y[0],'super':y[2].split(',')})
    return raw,table


def at_or_under(table,path):
    return [m for m in table if m['target']==path or m['target'].startswith(path+'/')]


def parent_mount(table,path):
    ancestors=[m for m in table if path.startswith(m['target'].rstrip('/')+'/')]
    need(bool(ancestors),'underlying mount absent')
    best=max(len(m['target']) for m in ancestors)
    wins=[m for m in ancestors if len(m['target'])==best]
    need(len(wins)==1,'ambiguous underlying mount')
    return wins[0]


def private(table):
    return all(not any(x.startswith(('shared:', 'master:', 'propagate_from:')) or x=='unbindable' for x in m['optional']) for m in table)


def fd_check():
    live=[]
    for x in os.listdir('/proc/self/fd'):
        try:
            os.fstat(int(x))
            live.append(int(x))
        except OSError as exc:
            if exc.errno != errno.EBADF: raise
    need(sorted(live)==[0,1,2], 'unexpected inherited FD')
    need(os.readlink('/proc/self/fd/0')=='/dev/null', 'stdin not /dev/null')
    need(all(stat.S_ISFIFO(os.fstat(x).st_mode) for x in (1,2)), 'stdout/stderr not bounded external pipes')


def file_hash(path, expected_size=None):
    st=os.lstat(path)
    need(stat.S_ISREG(st.st_mode) and st.st_uid==1000 and st.st_nlink==1,'file identity/type')
    if expected_size is not None:
        need(st.st_size==expected_size,'file length')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    h=hashlib.sha256()
    with os.fdopen(fd,'rb') as f:
        need(stable(st)==stable(os.fstat(f.fileno())),'file changed before read')
        for b in iter(lambda:f.read(65536),b''):
            h.update(b)
        need(stable(st)==stable(os.fstat(f.fileno())),'file changed after read')
    return h.hexdigest(),st


def host_snapshot(root, paths):
    need(os.getuid()==os.geteuid()==1000 and len(os.sched_getaffinity(0))==1,'host snapshot nonroot one CPU')
    root_id(root)
    need(len(paths)==len(ARTIFACTS),'artifact count')
    artifact_hashes={}
    for p,(tag,n,h) in zip(paths,ARTIFACTS):
        need(os.path.realpath(p)==p,'artifact canonical path')
        actual,st=file_hash(p,n)
        need(actual==h and not st.st_mode&0o077,'artifact hash/private ownership')
        artifact_hashes[tag]=actual
    with open(paths[1],'rb') as f:
        audit_raw=f.read(47613)
    need(sha(audit_raw)==ARTIFACTS[1][2],'audit reread hash')
    audit=json.loads(audit_raw); expected={r[0]:r for r in audit['members']}
    need(len(expected)==521,'audit count')
    todo=['.']; rows=[]; seen=set(); nfiles=0; apparent=allocated=0
    while todo:
        p=todo.pop(); need(p in expected and p not in seen,'extra/duplicate tree member'); seen.add(p)
        path=root if p=='.' else root+'/'+p; st=os.lstat(path); row=expected[p]
        mode=stat.S_IMODE(st.st_mode); kind=('dir' if stat.S_ISDIR(st.st_mode) else 'file' if stat.S_ISREG(st.st_mode) else 'symlink' if stat.S_ISLNK(st.st_mode) else 'other')
        need(kind==row[1] and st.st_uid==st.st_gid==1000 and not mode&0o6000,'tree kind/owner/mode')
        leaf=''
        if kind=='dir':
            need(mode&0o777==int(row[3],8)&0o700,'directory mode')
            with os.scandir(path) as children:
                for c in children: todo.append(c.name if p=='.' else p+'/'+c.name)
        elif kind=='file':
            need(mode&0o777==int(row[3],8)&0o700,'file mode')
            leaf,st=file_hash(path,row[2]); nfiles+=1
            if p in audit['selected']: need(leaf==audit['selected'][p]['sha256'],'selected content SHA')
        else:
            leaf=os.readlink(path); need(leaf==row[6] and st.st_size==len(os.fsencode(leaf)),'symlink changed')
        rows.append([p,kind,mode,st.st_uid,st.st_gid,st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,leaf])
        apparent+=st.st_size; allocated+=st.st_blocks*512
    need(seen==set(expected) and nfiles==84,'tree coverage')
    raw,table=mounts(); need(not at_or_under(table,root),'host root/submount unexpectedly present')
    cover=parent_mount(table,root); need('rw' in cover['vfs'] and 'rw' in cover['super'],'host underlying root not rw')
    emit('host_snapshot',{'namespace':ns_ids(),'mountinfo_sha256':sha(raw),'cover':cover,'root_id':root_id(root),
                          'member_count':len(seen),'file_count':nfiles,'tree_sha256':sha(json.dumps(sorted(rows),ensure_ascii=True,separators=(',',':')).encode()),
                          'tree_apparent_bytes':apparent,'tree_allocated_bytes':allocated,'artifacts':artifact_hashes})


def remaining_root_time():
    need(ROOT_DEADLINE is not None, 'absolute root deadline absent')
    seconds=ROOT_DEADLINE-time.monotonic()
    need(math.isfinite(seconds) and 0 < seconds <= 8.0, 'absolute root deadline expired/invalid')
    return seconds


def run(argv, tag):
    # Check immediately before every child (including bind/remount and drop).
    r=subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=ENV,timeout=min(2,remaining_root_time()),close_fds=True,check=False)
    if len(r.stdout)+len(r.stderr)>4096:
        emit(tag,{'rc':r.returncode,'stdout_sha256':sha(r.stdout),'stderr_sha256':sha(r.stderr),'output_bytes':len(r.stdout)+len(r.stderr),'prefix':(r.stdout+r.stderr)[:256].decode('ascii','replace')})
        need(False,tag+' output cap')
    emit(tag,{'rc':r.returncode,'stdout':r.stdout.decode('ascii','replace'),'stderr':r.stderr.decode('ascii','replace')})
    need(r.returncode==0 and not r.stderr,tag+' failure')
    return r.stdout.decode('ascii','strict').splitlines()


def check_net():
    ip='/usr/sbin/ip'
    links=run([ip,'-o','link','show'],'net_link')
    need(len(links)==1 and re.match(r'^\d+: lo:',links[0]),'non-loopback interface')
    addresses=run([ip,'-o','addr','show'],'net_addr')
    need(all(re.match(r'^\d+: lo\s',a) for a in addresses),'non-loopback address')
    for opt in ('-4','-6'):
        routes=run([ip,opt,'-o','route','show','table','all'],'net_route'+opt)
        need(all(re.search(r'\bdev lo(?:\s|$)',r) and ' via ' not in r for r in routes),'non-loopback/ambiguous route')


DROP_CODE = r'''import errno,os,stat
with open('/proc/self/status') as f:
    fields={l.split(':',1)[0]:l.split(':',1)[1].split() for l in f if ':' in l}
if any(fields.get(k)!=['1000']*4 for k in ('Uid','Gid')) or fields.get('Groups')!=[] or fields.get('NoNewPrivs')!=['1'] or any(fields.get(k)!=['0000000000000000'] for k in ('CapInh','CapPrm','CapEff','CapBnd','CapAmb')):
    raise SystemExit('nonroot numeric groups/caps/NNP gate failed')
fds=[]
for x in os.listdir('/proc/self/fd'):
    try:
        os.fstat(int(x));fds.append(int(x))
    except OSError as exc:
        if exc.errno!=errno.EBADF: raise
if sorted(fds)!=[0,1,2] or os.readlink('/proc/self/fd/0')!='/dev/null' or not all(stat.S_ISFIFO(os.fstat(x).st_mode) for x in (1,2)):
    raise SystemExit('post-drop FD gate failed')
print('verified Uid/Gid:',fields['Uid'],fields['Gid'],'Groups:',fields['Groups'],'NNP:',fields['NoNewPrivs'],'all five Cap fields zero',flush=True)
os.execv('/usr/bin/setpriv',['/usr/bin/setpriv','--dump'])'''


def namespace(root, host_ns, cutoff):
    global ROOT_DEADLINE
    ROOT_DEADLINE=float(cutoff)
    need(math.isfinite(ROOT_DEADLINE), 'nonfinite absolute root deadline')
    signal.setitimer(signal.ITIMER_REAL, remaining_root_time())
    need(os.getuid()==os.geteuid()==0 and os.getpid()==1 and len(os.sched_getaffinity(0))==1,'standard root infrastructure PID1 one CPU')
    need(len(host_ns)==4 and all(re.fullmatch(k+r':\[\d+\]',v) for k,v in zip(NS,host_ns)),'host namespace argument')
    before=ns_ids(); need(all(before[k]!=v for k,v in zip(NS,host_ns)),'namespace not distinct')
    fd_check(); root_id(root)
    raw,table=mounts(); need(private(table),'mount propagation not private BEFORE bind'); need(not at_or_under(table,root),'existing root/submount')
    cover=parent_mount(table,root); need('rw' in cover['vfs'] and 'rw' in cover['super'],'underlying view not rw')
    emit('before_bind',{'namespace':before,'root_id':root_id(root),'cover':cover,'private':True,'absolute_root_deadline':ROOT_DEADLINE})
    check_net(); root_id(root)
    run(['/usr/bin/mount','--internal-only','--no-mtab','--bind',root,root],'bind')
    root_id(root)
    run(['/usr/bin/mount','--internal-only','--no-mtab','-o','remount,bind,ro,nosuid,nodev,noexec',root,root],'remount_ro')
    _,table=mounts(); hits=at_or_under(table,root)
    need(private(table) and len(hits)==1 and hits[0]['target']==root and set(('ro','nosuid','nodev','noexec')).issubset(hits[0]['vfs']) and 'rw' not in hits[0]['vfs'],'private exact RO VFS flags/submounts')
    need(ns_ids()==before and root_id(root)==ROOT_ID,'post-bind namespace or identity')
    emit('after_bind',{'namespace':before,'root_id':ROOT_ID,'mount':hits[0],'private':True})
    check_net()
    run(['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups','--inh-caps=-all','--ambient-caps=-all','--bounding-set=-all','--no-new-privs','/usr/bin/python3','-I','-S','-B','-c',DROP_CODE],'privilege_drop')
    need(ns_ids()==before and root_id(root)==ROOT_ID,'post-drop namespace or identity')
    remaining_root_time()
    emit('END',{'disposition':'NAMESPACE_RO_DROP_METADATA_ONLY','archive_code_run':False,'no_chroot':True})


def main():
    signal.signal(signal.SIGALRM,deadline); signal.alarm(10)
    if len(sys.argv)<3: raise ValueError('mode and root required')
    if sys.argv[1]=='host': host_snapshot(sys.argv[2],sys.argv[3:])
    elif sys.argv[1]=='namespace':
        need(len(sys.argv)==8,'namespace args including absolute root deadline')
        namespace(sys.argv[2],sys.argv[3:7],sys.argv[7])
    else: raise ValueError('unknown mode')
    signal.setitimer(signal.ITIMER_REAL,0)


if __name__=='__main__':
    try: main()
    except Exception as exc:
        emit('STOP',{'disposition':'UNKNOWN_STOP','error':str(exc)[:512]})
        sys.exit(1)
