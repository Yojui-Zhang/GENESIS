"""WF2-L1: independently verify actual per-tick file-backed publication and clean reopening."""
import argparse
from collections import Counter
import contextlib
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import selectors
import shlex
import shutil
import signal
import sqlite3
import stat
import struct
import subprocess
import sys
import time
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
PROTOCOL='dda8fb539e53131856a57ce761334b828cd8fecff6b0fb93d392c36fb1f11360'
REPORT='8066c9f9701a813ab495b3782307763d126fcba727a6f0c41414640d7db3ae2c'
BINDING=(REPORT+'/1/1000').encode('ascii')
INDEX='1073fd23a995e6a6d42f397ae9941343ae90463d22a04f44b0ca299abad4bd84'
MANIFEST='95e447c35157f88ab1ca59f4ff46805253a35ccc14a35e9bc8d0add18ad7b800'
ASSETS={'index':('workspace/ed/e4b/scores.json',INDEX),'manifest':('workspace/ed/section-model/manifest.json',MANIFEST)}
for _k,_f,_h in [('receipt','report.json',REPORT),('field','coarse.f32','c8d1d90d5a04aef9f8d381201f5badeb8cb066269650600dec929777ec97fde8'),
                     ('sleeve','mesh.obj','c77c9d5a2cfeed49c8e7ea48184ec14f2122f58da4fbbcf740d1e48830a1c15a'),('gauge','gauge/mesh.obj','343d51540eeb1f1d2866421b5c57c1bc44db98402c561cb698d6da09e20b3e44')]:
    ASSETS[_k]=('workspace/ed/e4b/29-flat-0/support/candidate/'+_f,_h)
PINS={'native/world/history.hpp':'16ac09c1df180d3bc9f9d9c3f8db23170c007dd0edc3668287c730f1050e504d',
      'native/world/gravity.hpp':'fcd0fafeb25298598ba9c21febacebaf9e131e63b7cc9395f09ef400f5d55c81','docs/WF2_DISK_HISTORY_PROTOCOL.md':PROTOCOL}
EXTRA={'native/world/bore.hpp':'0c69581918bb2faa34d6b049f392d9dcbff52a6ceabda4a8edd3029c7ba74ed3',
       'native/studio/world.cpp':'2f31fa0163bcaf4282cf0504b9ff5cd1574f0d7f027e3b8bb62bbdc671cf8ee7'}
FLAGS=['-std=c++17','-O2','-Wall','-Wextra','-Wno-deprecated-copy','-fPIC','-pthread','-Inative/world']
DRIVER='tests/world_history_long.cpp'
STATE=struct.Struct('>iddd');H0=(0,1.15,0.,-1.);BW=STATE.pack(*H0)
TYPES=('integer','integer','integer','blob','blob','blob','blob')
COLS='id,parent,branch,state,request,payload,digest'
SENTINELS=(0,60,90,600,3600,18000,35999,36000)
SQLCOLS=COLS+','+','.join('typeof('+col+')' for col in COLS.split(','))
CAPS={'wall_s':3600,'process_tree_rss_bytes':4<<30,'artifact_bytes':2<<30}
LOCAL_FS=frozenset(('ext2','ext3','ext4','xfs','btrfs','zfs','f2fs','bcachefs'))
Q=Fraction
now=time.monotonic
def need(ok,msg):
    if not ok:raise ValueError(msg)
def hdata(x):return hashlib.sha256(x).hexdigest()
def hbytes(x):return hdata(x).encode('ascii')
def wire(x):return (json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)+'\n').encode('ascii')
def H(x):return hdata(wire(x))
def uniq(pairs):
    o={}
    for k,v in pairs:need(k not in o,'duplicate JSON key');o[k]=v
    return o
def loads(b):
    return json.loads(b,object_pairs_hook=uniq,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
def save(p,o):
    with Path(p).open('xb') as f:f.write(wire(o))
def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def regular(p):return p.is_file() and not p.is_symlink()
def hexd(x):return isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x) is not None
def source_files(portable=False):
    pins=dict(PINS)
    if not portable:pins.update(EXTRA)
    names=set(pins)|{DRIVER,'scripts/audit_world_history_durability.py','scripts/test_world_history_durability.sh'}
    if not portable:names.update(('tests/test_world_history_long_native.py','tests/test_world_history_durability.py'))
    ans={}
    for n in sorted(names):
        p=ROOT/n;need(regular(p),'missing fixed source: '+n);ans[n]=digest(p)
    pins[DRIVER]='020301fb8f53078130fdff264289d41e754faff4bfc02ade6ac0d63cafdcf041'
    if not portable:pins['tests/test_world_history_long_native.py']='d44169eb44f278d47a0854e9da00b223c456105dd55452af2655f1ad8f5732ed'
    need(all(ans[k]==v for k,v in pins.items()),'frozen world/protocol or native driver changed')
    return ans

def cmd(args,**kw):
    return subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,cwd=ROOT,timeout=90,**kw).stdout.decode().strip()
def package_args():return [shlex.split(cmd(['pkg-config','--'+k,'Qt5Core','sqlite3'])) for k in ('cflags','libs')]
def external_manifest():
    # Commit actual transitive source-level headers and linked-toolchain content without recording home/mount paths.
    cf,lf=package_args();cc=shutil.which('g++');need(cc is not None,'no existing C++ compiler')
    paths=cmd([cc,*FLAGS,*cf,'-M','-MT','_',DRIVER]).replace('\\\n','').partition(':')[2]
    inc=[];src=[]
    for x in sorted(set(shlex.split(paths))):
        p=(ROOT/x).resolve();need(p.is_file(),'unreadable compiler input')
        try:name=str(p.relative_to(ROOT));src.append([name,digest(p)])
        except ValueError:inc.append([p.name,digest(p)])
    roots={}
    for pkg,so in [('Qt5Core','libQt5Core.so'),('sqlite3','libsqlite3.so')]:
        pp=Path(cmd(['pkg-config','--variable=libdir',pkg]))/so;need(pp.is_file(),'missing linkable '+pkg);roots[pkg]=dict(version=cmd(['pkg-config','--modversion',pkg]),binary_sha256=digest(pp.resolve()))
    c1=Path(cmd([cc,'-print-prog-name=cc1plus']));c1=c1 if c1.is_file() else Path(shutil.which(str(c1)) or '/missing')
    info=dict(schema='wf2l1.environment.v1',cpp_version=cmd([cc,'--version']).splitlines()[0],target=cmd([cc,'-dumpmachine']),compiler_sha256=digest(Path(cc).resolve()),cc1plus_sha256=digest(c1),
        packages=roots,external_header_count=len(inc),external_headers_sha256=H(sorted(inc)),project_compilation_inputs=dict(sorted(src)),python=sys.version.split()[0],python_binary_sha256=digest(Path(sys.executable).resolve()),
        python_sqlite=sqlite3.sqlite_version,sqlite_module_sha256=digest(Path(__import__('_sqlite3').__file__).resolve()),
        flags=FLAGS,package_arguments_commitment=H([cf,lf]))
    return info
def asset_check():
    result={}
    for role,(s,expected) in ASSETS.items():
        p=ROOT/s;need(regular(p) and p.stat().st_size<=16_000_000,'non-ordinary/missing/oversize source asset '+role)
        got=digest(p);need(got==expected,'asset mismatch '+role);result[role]=dict(bytes=p.stat().st_size,sha256=got)
    ix=loads((ROOT/ASSETS['index'][0]).read_bytes());candidates=[r for r in ix['rows'] if r['id']=='29-flat-0'];need(len(candidates)==1,'ambiguous registered world')
    row=candidates[0];support=row['support'];rec=loads((ROOT/ASSETS['receipt'][0]).read_bytes());request=dict(rec['request']);request.pop('wall',None)
    need(ix['manifest']==MANIFEST==rec['manifest_sha256'] and rec['status']==support['status']==rec['pin_check']['status']=='PASS' and rec['world_commit'] is False,'incorrect frozen world verification')
    need(support['report']==REPORT and rec['mesh_sha256']==support['mesh']==result['sleeve']['sha256'] and rec['field_sha256']==support['field']==result['field']['sha256'] and
         rec['gauge_sha256']==result['gauge']['sha256'] and request==row['request'] and request['pin']['radius']==.70,'wrong mesh/field/gauge/physical binding')
    return result
def filesystem(p):
    p=Path(p);need(p.is_absolute() and p.exists() and not p.is_symlink() and p.resolve()==p,'unverified or nonordinary local path')
    fs=cmd(['findmnt','-rn','--target',str(p),'-o','FSTYPE'])
    need(fs in LOCAL_FS,'unsupported, unresolved, memory, or network filesystem: '+fs[:32])
    return dict(fstype=fs,checked_by='findmnt --target (FSTYPE), ordinary private directory; storage hardware/cache not measured')
def newdir(p):
    # A new child of a verified user-owned private directory; do not chmod or remove existing objects.
    need(not p.exists() and not p.is_symlink() and p.parent.resolve()==p.parent and p.parent.stat().st_uid==os.getuid() and stat.S_IMODE(p.parent.stat().st_mode)==0o700,'new private 0700 parent required')
    filesystem(p.parent);p.mkdir(mode=0o700);need(stat.S_IMODE(p.stat().st_mode)==0o700,'private directory permissions')
def owned_db(p):
    need(regular(p) and p.stat().st_uid==os.getuid() and p.stat().st_nlink==1 and p.parent.resolve()==p.parent and p.parent.stat().st_uid==os.getuid() and stat.S_IMODE(p.parent.stat().st_mode)==0o700,'expected owned regular nonlinked private database')
def dbfile(p):owned_db(p);return dict(bytes=p.stat().st_size,sha256=digest(p))
def sidecars(p):return {s:Path(str(p)+s).stat().st_size if Path(str(p)+s).exists() else 0 for s in ('-journal','-wal','-shm')}
def copy_closed(src,dst):
    owned_db(src);need(not any(sidecars(src).values()) and not dst.exists() and not dst.is_symlink(),'refuse possible live/journaled database copy')
    with src.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b)
    need(dbfile(src)==dbfile(dst) and src.stat().st_ino!=dst.stat().st_ino,'copy not independent')
def key(tag,i):return tag+struct.pack('>Q',i)
def pl(e,b,t,act='advance'):return ('%d/%d/%d/%s'%(e,b,t,act)).encode('ascii')
def step(st,t,g=None):
    i,z,v,a=st;dt=(t-i)/60.;return (t,z+dt*(v+.5*a*dt),v+a*dt,a if g is None else g)
def revision(i,p,b,st,k,v,prev,asset):
    state=STATE.pack(*st);head=('%d/%d/%d'%(i,p,b)).encode('ascii')
    return (i,p,b,state,k,v,hbytes(prev+asset+head+state+hbytes(k)+hbytes(v)))
def logical_bitrow(r):
    fixed=struct.pack('>3q4I',*r[:3],*[len(v) for v in r[3:]]);return fixed+b''.join(r[3:])
def seal_rows(rs):
    h=hashlib.sha256()
    for r in rs:h.update(logical_bitrow(r))
    return h.hexdigest()
class Plan:
    def __init__(self,n):
        self.n=n;self.asset=hbytes(b'wf1-gravity60-v1/'+BINDING+BW);self.main=[revision(1,0,1,H0,b'root',self.asset,b'',self.asset)]
        prev=H0;mz=Q(0);mv=Q(0);itz=itv=0;d90=None;z0=Q.from_float(H0[1]);
        for i in range(1,n+1):
            st=step(prev,i);self.main.append(revision(i+1,i,1,st,key(b'WF2L1KEY',i),pl(i,i,i),self.main[-1][6],self.asset))
            t=Q(i,60);dz=abs(Q.from_float(st[1])-(z0-t*t/2));dv=abs(Q.from_float(st[2])+t)
            if dz>mz:mz,itz=dz,i
            if dv>mv:mv,itv=dv,i
            if i==90:d90=dz
            prev=st
        self.numeric=dict(analytic_ticks=n,max_z_error_m=float(mz),max_z_error_m_exact=str(mz),max_z_tick=itz,max_v_error_mps=float(mv),max_v_error_mps_exact=str(mv),
            max_v_tick=itv,t90_z_error_m=float(d90) if d90 is not None else None,t90_pass=d90 is not None and d90<Q(1,10**10),
            whole_bound_pass=mz<Q(3,10**6) and mv<Q(3,10**9),initial_z_exact=str(z0))
    def extended(self,branch):
        E=self.n+1;orig=self.main[-1]
        if not branch:
            return [revision(E+1,E,1,step(STATE.unpack(orig[3]),self.n+1),key(b'WF2L1CTL',2),pl(E,E,self.n+1),orig[6],self.asset)]
        par=self.main[60];st=step(STATE.unpack(par[3]),60,-.25)
        out=[revision(E+1,61,E+1,st,key(b'WF2L1FRK',60),pl(E,61,60,'-0.25'),par[6],self.asset)]
        for tick in range(61,91):
            prev=out[-1];i=prev[0];st=step(st,tick);out.append(revision(i+1,i,E+1,st,key(b'WF2L1FRK',tick),pl(i,i,tick),prev[6],self.asset))
        return out

@contextlib.contextmanager
def reader(p,timeout=5):
    owned_db(p);db=sqlite3.connect('file:'+quote(str(p),safe='/')+'?mode=ro',uri=True,timeout=timeout,isolation_level=None)
    try:yield db
    finally:db.close()
def only(db,sql,vals=()):
    c=db.execute(sql,vals)
    try:
        r=c.fetchall();need(len(r)==1,'expected one committed SQL row');return r[0]
    finally:c.close()
def row_check(sql,expected):
    need(tuple(sql[:7])==expected and tuple(sql[7:14])==TYPES and len(sql[3])==28 and len(sql[6])==64,'independent original row bytes, schema type, parent, state, key, payload or digest mismatch')
def visible(db,r,head):
    q=only(db,'SELECT '+SQLCOLS+',(SELECT max(id) FROM history) FROM history WHERE id=?',(r[0],))
    row_check(q,r);need(type(q[14]) is int and q[14]==head,'future, missing or wrong committed head')
    need(not db.in_transaction,'unended reader snapshot');return q[6].decode('ascii')
def full(db,rs,health=False):
    h=hashlib.sha256();count=0;c=db.execute('SELECT '+SQLCOLS+' FROM history ORDER BY id')
    try:
        for row in c:
            need(count<len(rs),'extra hidden row');row_check(row,rs[count]);h.update(logical_bitrow(row[:7]));count+=1
    finally:c.close()
    need(count==len(rs) and not db.in_transaction,'incomplete chain or reader transaction')
    ok=only(db,'PRAGMA integrity_check')==('ok',) if health else None
    if health:need(ok,'SQLite integrity_check failed')
    return dict(rows=count,logical_sha256=h.hexdigest(),head_id=rs[-1][0],head_digest=rs[-1][6].decode(),integrity_check='ok' if ok else None)

class Lines:
    def __init__(self,file):
        self.fd=file.fileno();self.buf=b'';self.sel=selectors.DefaultSelector();self.sel.register(self.fd,selectors.EVENT_READ)
    def get(self,deadline):
        while b'\n' not in self.buf:
            need(len(self.buf)<16384,'overlong native record');rem=deadline-now()
            if rem<=0 or not self.sel.select(rem):raise TimeoutError('native response time allowance exhausted')
            b=os.read(self.fd,4096);need(b,'native ended without a complete record');self.buf+=b
        line,self.buf=self.buf.split(b'\n',1);need(0<len(line)<=16384,'empty or oversized native record');return line+b'\n'
    def close(self):self.sel.close()

def sequence(mode,n,start,end,plan):
    E=n+1;zero=plan.main[0]
    initial=zero if mode=='create' else plan.main[start] if mode=='resume' else plan.main[-1]
    yield 'ready',initial,initial[0],None
    if mode in ('create','resume'):
        for i in range(start+1,end+1):yield 'commit',plan.main[i],i+1,None
    elif mode=='reopen':
        for i in sorted({x for x in (*SENTINELS,end) if x<=end}):yield 'snapshot',plan.main[i],E,None
    elif mode=='controls':
        for evt,reason in [('retry',None),('duplicate','duplicate conflict'),('stale','stale revision'),('injected','injected failure'),('wrong_binding','world binding mismatch')]:
            yield evt,plan.main[-1],E,reason
        r=plan.extended(False)[0];yield 'recovered',r,r[0],None
    elif mode=='fork':
        branch=plan.extended(True)
        for k,r in enumerate(branch):yield 'forked' if k==0 else 'fork_step',r,r[0],None
        yield 'original90',plan.main[90],branch[-1][0],None
        yield 'branch90',branch[-1],branch[-1][0],None
    else:raise ValueError('unregistered history mode')

def validate_record(obj,evt,seq,row,reason):
    need(type(obj) is dict and obj.get('event')==evt and type(obj.get('seq')) is int and obj['seq']==seq,'missing, unordered or unexpected native event')
    state=STATE.unpack(row[3])
    for k,exp in [('id',row[0]),('tick',state[0]),('parent',row[1]),('branch',row[2])]:
        need(type(obj.get(k)) is int and obj[k]==exp,'native revision metadata mismatch: '+k)
    need(obj.get('state_hex')==row[3].hex() and obj.get('digest')==row[6].decode(),'independent expected state bytes or receipt differ')
    if evt=='ready':
        need(obj.get('binding')==BINDING.decode() and isinstance(obj.get('qt_version'),str) and isinstance(obj.get('sqlite_version'),str),'incorrect native binding or dependency receipt')
    if reason is not None:need(obj.get('reason')==reason,'wrong native refusal cause')
    if evt=='retry':need(type(obj.get('returned_id')) is int and obj['returned_id']==2,'retry did not return original id')
    if evt in ('commit','recovered','forked','fork_step'):need(type(obj.get('submit_ns')) is int and obj['submit_ns']>=0,'missing actual native submit duration')

def timing(v):
    if not v:return dict(n=0)
    w=sorted(v);pick=lambda p:w[max(0,math.ceil(len(w)*p)-1)]
    return dict(n=len(w),sum_ns=sum(w),min_ns=w[0],p50_ns=pick(.5),p95_ns=pick(.95),p99_ns=pick(.99),max_ns=w[-1])

def process_identity(pid):
    # Browser/host identifiers not retained in the published scientific table. These private local
    # receipts distinguish actual Popen children, including a possible Linux PID reuse.
    fields=Path('/proc/%d/stat'%pid).read_text().rsplit(') ',1)[1].split()
    return [pid,int(fields[19])]

def exercise(label,mode,d,exe,path,plan,start,end,deadline,dep):
    out=d/'steps'/label;out.mkdir(mode=0o700)
    args=[str(exe),mode,str(path),*([str(start),str(end)] if mode in ('create','resume') else [str(end)])]
    began=now();submitted=verified=acked=lasthead=0;details=[];native_ns=[];read_ns=[];ack_ns=[];handshake_ns=[];chain=hashlib.sha256();rdb=None;stream=None;p=None;failure=None
    with (out/'writer.stderr').open('xb') as err,(out/'writer.jsonl').open('xb') as stdout,(out/'witness.jsonl').open('xb') as log:
        try:
            p=subprocess.Popen(args,cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,bufsize=0)
            worker_id=process_identity(p.pid);observer_id=process_identity(os.getpid());need(worker_id!=observer_id,'reader not independent of writer process');stream=Lines(p.stdout);stages=list(sequence(mode,plan.n,start,end,plan));snapshots={};pragma=None;versions={}
            for seq,(evt,r,head,reason) in enumerate(stages):
                line=stream.get(deadline);arrival=time.monotonic_ns();stdout.write(line);stdout.flush();obj=loads(line);ts=time.monotonic_ns()
                if mode in ('create','resume') and evt=='commit' and obj.get('event')=='commit':
                    submitted+=1;log.write(wire(dict(phase='returned',seq=seq,reported_id=obj.get('id'),expected_id=r[0],reported_digest=obj.get('digest'))));log.flush()
                validate_record(obj,evt,seq,r,reason)
                if rdb is None:
                    need(obj.get('mode')==mode,'wrong process mode');rctx=reader(path);rdb=rctx.__enter__()
                    pragma=dict(journal_mode=only(rdb,'PRAGMA journal_mode')[0],reader_synchronous=only(rdb,'PRAGMA synchronous')[0],
                                database_file_mode=oct(stat.S_IMODE(path.stat().st_mode)),reader_independent=True,no_shared_cache_or_immutable_hint=True)
                    versions={k:obj[k] for k in ('qt_version','sqlite_version')}
                    need(obj['qt_version']==dep['packages']['Qt5Core']['version'] and obj['sqlite_version']==dep['packages']['sqlite3']['version'],'runtime and frozen Qt/SQLite versions disagree')
                seen=visible(rdb,r,head)
                extra=None
                if evt=='ready' and mode in ('create','resume','reopen','controls','fork'):
                    extra=full(rdb,plan.main[:head])
                    need(extra['logical_sha256']==seal_rows(plan.main[:head]),'reopen prefix differs from all independently expected bytes');snapshots['ready_prefix']=extra
                elif mode=='controls':
                    ext=plan.extended(False) if evt=='recovered' else []
                    extra=full(rdb,plan.main+ext);snapshots[evt]=extra
                    if evt in ('stale','injected'):
                        needle=key(b'WF2L1CTL',1 if evt=='stale' else 2)
                        need(only(rdb,'SELECT count(*) FROM history WHERE request=?',(needle,))==(0,),'rejected reserved request still exists')
                    if evt=='recovered':
                        need(only(rdb,'SELECT count(*) FROM history WHERE request=?',(key(b'WF2L1CTL',2),))==(1,),'missing recovered request')
                elif mode=='fork' and evt in ('forked','original90','branch90'):
                    want=plan.extended(True);extra=full(rdb,plan.main+(want[:1] if evt=='forked' else want));snapshots[evt]=extra
                if evt=='snapshot' or (mode=='fork' and evt in ('forked','original90','branch90')):
                    details.append(dict(event=evt,seq=seq,id=r[0],tick=STATE.unpack(r[3])[0],state_hex=r[3].hex(),digest=seen))
                endread=time.monotonic_ns();need(not rdb.in_transaction,'holding a read transaction at ACK')
                if evt=='commit':verified+=1;native_ns.append(obj['submit_ns']);read_ns.append(endread-ts)
                response=('ACK %d %d %s\n'%(seq,r[0],seen)).encode('ascii')
                # Log the verified external observation BEFORE permission to perform the next request. A received
                # ACK is further established by the next event, or the clean post-last done/exit.
                log.write(wire(dict(phase='read',event=evt,seq=seq,id=r[0],tick=STATE.unpack(r[3])[0],head=head,key_hex=r[4].hex(),state_hex=r[3].hex(),digest=seen,
                                   row_sha256=hdata(logical_bitrow(r)),payload_sha256=hdata(r[5]),submit_ns=obj.get('submit_ns'),read_ns=endread-ts)))
                log.flush();tack=time.monotonic_ns();need(p.stdin.write(response)==len(response),'partial native ACK');p.stdin.flush()
                ack_flushed=time.monotonic_ns()
                if evt=='commit':acked+=1;ack_ns.append(ack_flushed-tack);handshake_ns.append(ack_flushed-arrival);chain.update(logical_bitrow(r))
                log.write(wire(dict(phase='ack_written',event=evt,seq=seq,id=r[0],digest=seen,receive_line_to_ack_flush_ns=ack_flushed-arrival)));log.flush()
                lasthead=head
            done=stream.get(deadline);stdout.write(done);stdout.flush()
            val=loads(done);need(val=={'event':'done','seq':len(stages),'id':lasthead},'writer did not acknowledge the last tick and cleanly close its handle')
            p.stdin.close();need(p.wait(timeout=max(.01,deadline-now()))==0,'native clean close failed')
            need(not stream.buf and p.stdout.read()==b'','unexpected events after final done')
            if mode in ('create','resume'):
                need(submitted==verified==acked==end-start,'unmatched submitted/read/ACK counts')
            rec=dict(stage=label,mode=mode,ok=True,writer_process_instance=label,private_writer_id=worker_id,private_observer_id=observer_id,expected_serial_range=[start+1,end] if mode in ('create','resume') else None,
                     actual_submit_returns=submitted,external_read_matches=verified,ack_writes=acked,writer_clean_exit_after_last_ack=True,head_at_close=lasthead,
                     events_with_ready=len(stages),witness_rows_commit_only_sha256=chain.hexdigest(),state_observations=details,prefix_and_controls=snapshots,reader_pragmas=pragma,writer_versions=versions,
                     submit=timing(native_ns),query=timing(read_ns),ack_pipe_write=timing(ack_ns),native_line_received_to_external_ack_flush=timing(handshake_ns))
        except (ValueError,OSError,KeyError,TypeError,sqlite3.Error,subprocess.SubprocessError,TimeoutError) as e:
            failure=e;rec=dict(stage=label,mode=mode,ok=False,last_observed_head=lasthead,actual_submit_returns=submitted,external_read_matches=verified,ack_writes=acked,
                               cause=type(e).__name__,diagnostic=str(e).splitlines()[0].replace(str(d),'<private>')[:200])
        finally:
            if rdb is not None:rctx.__exit__(None,None,None)
            if stream is not None:stream.close()
            if p is not None:
                if p.poll() is None:
                    p.terminate()
                    try:p.wait(timeout=1)
                    except subprocess.TimeoutExpired:p.kill();p.wait()
                if p.stdin and not p.stdin.closed:p.stdin.close()
                if p.stdout and not p.stdout.closed:p.stdout.close()
    rec.update(wall_s=now()-began,writer_sha256=digest(out/'writer.jsonl'),witness_sha256=digest(out/'witness.jsonl'),
               stderr_sha256=digest(out/'writer.stderr'),source_db_name=path.name)
    save(out/'stage.json',rec)
    if failure:raise ValueError('check failed during '+label+': '+rec['diagnostic'])
    return rec

def build_driver(out,dep):
    cf,lf=package_args();args=['g++',*FLAGS,DRIVER,*cf,*lf,'-o',str(out)]
    with (out.parent/'compile.stdout').open('xb') as s,(out.parent/'compile.stderr').open('xb') as e:
        r=subprocess.run(args,cwd=ROOT,stdout=s,stderr=e,timeout=120)
    need(r.returncode==0 and regular(out),'failed private build with existing libraries')
    ld=cmd(['ldd',str(out)]);actual={}
    for pkg,soname in [('Qt5Core','libQt5Core.so.'),('sqlite3','libsqlite3.so.')]:
        lines=[x.split('=>',1)[1].strip().split()[0] for x in ld.splitlines() if x.strip().startswith(soname) and '=>' in x]
        need(len(lines)==1 and Path(lines[0]).is_file(),'cannot resolve native linked library '+pkg)
        actual[pkg]=digest(Path(lines[0]).resolve());need(actual[pkg]==dep['packages'][pkg]['binary_sha256'],'actual native binary library differs from prior lock')
    return {'verified_actually_linked_sha256':actual,'source_sha256':digest(ROOT/DRIVER),'binary_sha256':digest(out),'flags':FLAGS,'link_packages':['Qt5Core','sqlite3'],
            'stdout_sha256':digest(out.parent/'compile.stdout'),'stderr_sha256':digest(out.parent/'compile.stderr')}

def process_tree(pid):
    todo=[pid];seen=set();rss=0
    while todo:
        k=todo.pop()
        if k in seen:continue
        seen.add(k)
        try:
            rss+=int(Path('/proc/%s/statm'%k).read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
            todo.extend(map(int,Path('/proc/%s/task/%s/children'%(k,k)).read_text().split()))
        except (FileNotFoundError,ProcessLookupError):pass
    return rss
def dirsize(d):
    z=0
    for root,_,files in os.walk(d,followlinks=False):
        for f in files:
            try:z+=(Path(root)/f).lstat().st_size
            except FileNotFoundError:pass
    return z
def partial(d,deadline=None):
    inspected=True;counter=0;counts=Counter();last={'returned':0,'read':0,'ack_written':0};closed_heads=[];bad=0
    for phase in ('01-first','02-second'):
        p=d/'steps'/phase/'witness.jsonl';file=d/'steps'/phase/'stage.json'
        if file.is_file():
            try:
                r=loads(file.read_bytes())
                if r.get('writer_clean_exit_after_last_ack'):closed_heads.append(r['head_at_close'])
            except (ValueError,OSError):pass
        if not p.is_file():continue
        with p.open('rb') as f:
            for line in f:
                counter+=1
                if deadline is not None and counter%256==0 and now()>=deadline:inspected=False;break
                try:
                    x=loads(line);tag=x['phase']
                    if tag in last and (x.get('event')=='commit' or tag=='returned'):
                        i=x['reported_id'] if tag=='returned' else x['id']
                        expected=(last[tag]+1) if last[tag] else 2
                        if type(i) is not int or i!=expected:bad+=1;continue
                        counts[tag]+=1;last[tag]=i
                except (KeyError,ValueError,TypeError):bad+=1
    observed=None;p=d/'data'/'history.db'
    if p.exists():
        try:
            with reader(p,timeout=.1) as c:observed=only(c,'SELECT max(id) FROM history')[0]
        except (ValueError,OSError,sqlite3.Error):pass
    return dict(contiguous_log_scan_completed=inspected,native_returns_logged=counts['returned'],external_reads_logged=counts['read'],acks_written_logged=counts['ack_written'],last_logged_id=last,
                actual_committed_nonroot_if_readable=observed-1 if type(observed) is int else None,latest_clean_closed_main_heads=closed_heads,
                apparent_extra_committed_after_logged_ack=None if observed is None else observed-1-counts['ack_written'],incomplete_or_out_of_order_log_lines=bad,
                scope='post-stop source visibility only; a missing trailing acknowledgment is not counted as accepted or sustained; never resume to fill a gap')

def final_reader_child(db_path,n):
    # Fresh interpreter. No expected rows or digest, producer transcript, or previous DB reader
    # can be inherited: this is an exec, and inputs are only the named original DB and length.
    plan=Plan(n)
    with reader(db_path) as db:
        cert=full(db,plan.main,health=True)
        for tick in sorted({x for x in (*SENTINELS,n) if x<=n}):
            visible(db,plan.main[tick],n+1)
    need(cert['logical_sha256']==seal_rows(plan.main) and plan.numeric['whole_bound_pass'] and plan.numeric['t90_pass'],'independent fresh-read evidence mismatch')
    print(wire(dict(schema='wf2l1.fresh-python.v1',private_process_id=process_identity(os.getpid()),protocol_sha256=PROTOCOL,
                    certified=cert,numeric=plan.numeric,sentinel_ticks=sorted({x for x in (*SENTINELS,n) if x<=n}))).decode(),end='',flush=True)

def exec_final_reader(d,db_path,plan,deadline):
    raw=d/'fresh-python.stdout.json';err=d/'fresh-python.stderr';t=now()
    with raw.open('xb') as out,err.open('xb') as ef:
        p=subprocess.Popen([sys.executable,'-B','-m','scripts.audit_world_history_durability','--final-read',str(db_path),str(plan.n)],cwd=ROOT,stdout=out,stderr=ef)
        identity=process_identity(p.pid)
        try:rc=p.wait(timeout=max(.02,deadline-now()))
        finally:
            if p.poll() is None:p.kill();p.wait()
    need(rc==0,'fresh Python read-only verifier failed')
    j=loads(raw.read_bytes());need(j['private_process_id']==identity and identity!=process_identity(os.getpid()) and j['schema']=='wf2l1.fresh-python.v1' and j['protocol_sha256']==PROTOCOL,'independent fresh reader identity mismatch')
    need(j['numeric']==plan.numeric and j['sentinel_ticks']==sorted({x for x in (*SENTINELS,plan.n) if x<=plan.n}) and j['certified']['logical_sha256']==seal_rows(plan.main),'fresh independent result inconsistent')
    receipt=dict(fresh_python_exec=True,private_token=identity,exit_code=rc,stdout_sha256=digest(raw),stderr_sha256=digest(err),wall_s=now()-t,rows=j['certified']['rows'],integrity_check=j['certified']['integrity_check'])
    save(d/'fresh-python-receipt.json',receipt)
    return j['certified'],receipt

def run_inner(d,mode,hs,hd,deadline):
    begin=now();replica=mode=='replica';formal=mode!='engineering';N,cut=(36000,18000) if formal else (127,53)
    for k in ('steps','data','copies','build'):(d/k).mkdir(mode=0o700)
    source=source_files(replica);need(H(source)==hs,'wrong externally locked source');save(d/'sources.json',source)
    dep=external_manifest();need(H(dep)==hd,'environment differs from external preflight');save(d/'environment.json',dep)
    fs=filesystem(d);save(d/'filesystem.json',fs)
    primary=not replica;assets=asset_check() if primary else None
    save(d/'binding.json',dict(binding=BINDING.decode(),require_current_asset_bytes=primary,checked_six_assets=assets,
                               scope='same ASCII binding only; no primary-machine asset verification in replica' if replica else 'source receipts, manifest, meshes and field checked on this host; geometry not regenerated'))
    t=now();exe=d/'build'/'history-long';b=build_driver(exe,dep);b['wall_s']=now()-t;save(d/'build.json',b)
    t=now();plan=Plan(N);expected=seal_rows(plan.main)
    save(d/'prior-expected.json',dict(ticks=N,split=cut,initial=BW.hex(),asset=plan.asset.decode(),root_digest=plan.main[0][-1].decode(),
                                         expected_logical_sha256=expected,key_bytes=16,created_without_writer=True));plan_s=now()-t
    p=d/'data'/'history.db';stages={}
    def step_run(name,method,loc,lo=0,hi=N):
        val=exercise(name,method,d,exe,loc,plan,lo,hi,deadline,dep);stages[name]=val;return val
    first=step_run('01-first','create',p,0,cut)
    midfile=dbfile(p);midspace=sidecars(p);need(not any(midspace.values()),'first writer closed with nonempty journal(s)')
    with reader(p) as c:mid=full(c,plan.main[:cut+1],health=True)
    need(mid['logical_sha256']==seal_rows(plan.main[:cut+1]),'first half closed prefix mismatch')
    save(d/'mid-closed.json',dict(file=midfile,sidecars=midspace,all_rows=mid,closed=True))
    second=step_run('02-second','resume',p,cut,N)
    need(first['private_writer_id']!=second['private_writer_id'] and second['prefix_and_controls']['ready_prefix']['logical_sha256']==mid['logical_sha256'],'fresh writer/reader saw different midpoint')
    closed=dbfile(p);need(not any(sidecars(p).values()),'second writer may have a nonempty journal')
    reopened=step_run('03-reopen','reopen',p,0,N)
    need(len({tuple(v['private_writer_id']) for v in (first,second,reopened)})==3,'distinct initial writer, resume and clean-reopen processes not established')
    all_verified,fresh_python=exec_final_reader(d,p,plan,deadline)
    need(all(fresh_python['private_token']!=v['private_writer_id'] for v in (first,second,reopened)),'fresh Python verifier not separate from native writer/reader')
    need(all_verified['logical_sha256']==expected and dbfile(p)==closed,'fresh independent full-file verification mismatch')
    cp1=d/'copies'/'controls.db';cp2=d/'copies'/'branch.db';copy_closed(p,cp1);copy_closed(p,cp2)
    ctrl=step_run('04-controls','controls',cp1);br=step_run('05-fork','fork',cp2)
    with reader(cp1) as c:after_control=full(c,plan.main+plan.extended(False),health=True)
    bnew=plan.extended(True)
    with reader(cp2) as c:
        after_branch=full(c,plan.main+bnew,health=True)
        rz=STATE.unpack(only(c,'SELECT state FROM history WHERE id=91')[0]);fz=STATE.unpack(only(c,'SELECT state FROM history WHERE id=?',(bnew[-1][0],))[0])
        old60=only(c,'SELECT state FROM history WHERE id=61')[0];fresh60=only(c,'SELECT state FROM history WHERE id=?',(bnew[0][0],))[0]
    quantities={'original_z_m':rz[1],'branch_z_m':fz[1],'delta_z_m':fz[1]-rz[1],'delta_v_mps':fz[2]-rz[2]}
    target=(.025,.11875,.09375,.375);branch_nums=all(abs(x-y)<1e-10 for x,y in zip(quantities.values(),target))
    need(dbfile(p)==closed and STATE.unpack(old60)[:3]==STATE.unpack(fresh60)[:3],'closed original bytes or fork initial state modified')
    g1=first['actual_submit_returns']+second['actual_submit_returns']==first['ack_writes']+second['ack_writes']==first['external_read_matches']+second['external_read_matches']==N
    cpfx=ctrl['prefix_and_controls']
    nochange=all(cpfx[k]['rows']==N+1 and cpfx[k]['logical_sha256']==expected for k in ('retry','duplicate','stale','injected','wrong_binding'))
    g2=all_verified['rows']==N+1 and all_verified['integrity_check']=='ok' and plan.numeric['t90_pass'] and plan.numeric['whole_bound_pass'] and len(reopened['state_observations'])==len({i for i in (*SENTINELS,N) if i<=N})
    g3=nochange and after_control['rows']==N+2 and after_branch['rows']==N+32 and branch_nums
    need((not primary or asset_check()==assets) and H(source_files(replica))==hs and H(external_manifest())==hd and digest(exe)==b['binary_sha256'],'frozen environment, source, world or executable changed')
    save(d/'branches.json',dict(expected_original_logical_sha256=expected,source_file_unchanged=True,copied_original_prefix_rows=N+1,recovered=after_control,branch=after_branch,
                      original_source_row_count=N+1,branch_added_rows=31,root_tick60_byte_equivalent_except_gravity=old60[:20]==fresh60[:20],all_four_T90_values=quantities,
                      branch_distinct_from_source=True,near_t90=branch_nums,negative_controls_match_documented_reasons=nochange,control_receipts=cpfx))
    res=dict(schema='wf2-l1.study.v1',mode=mode,formal=formal,protocol_sha256=PROTOCOL,source_sha256=hs,portable_source_sha256=H(source_files(True)),environment_sha256=hd,
        original_binding=BINDING.decode(),same_host_original_asset_files_independently_verified=6 if primary else 0,worlds=1,main_ticks=N,actual_native_submit_returns=N if g1 else None,external_committed_rows_verified=first['external_read_matches']+second['external_read_matches'],
        actual_ack_writes=first['ack_writes']+second['ack_writes'],clean_writer_segments=[[1,cut],[cut+1,N]],distinct_native_main_writer_processes=2,distinct_final_native_reopen_process=True,independent_final_python_process=True,normal_reopens=2,all_committed_rows_including_root=N+1,
        original_file=closed,source_logical_sha256=expected,final_head_digest=all_verified['head_digest'],midpoint_logical_sha256=mid['logical_sha256'],midpoint_head_digest=mid['head_digest'],
        observations=reopened['state_observations'],independent_full_read_integrity=all_verified,analytic_comparison=plan.numeric,branch_values=quantities,extra_control_rows_excluded_from_main=1,
        extra_fork_rows_excluded_from_main=31,selected_filesystem=fs['fstype'],writer_configuration='unmodified frozen native constructor executes PRAGMA synchronous=FULL; observer value is distinct',
        no_power_loss_test=True,no_concurrent_writer_test=True,source_artifacts_unchanged=True,stages={k:digest(d/'steps'/k/'stage.json') for k in stages},
        evidence={s:digest(d/s) for s in ('sources.json','environment.json','filesystem.json','binding.json','prior-expected.json','build.json','mid-closed.json','branches.json','fresh-python-receipt.json')},
        native_and_observer_wall_s={k:v['wall_s'] for k,v in stages.items()},main_submit_latency_ns_per_segment=[first['submit'],second['submit']],main_reader_latency_ns_per_segment=[first['query'],second['query']],main_receive_to_ack_flush_ns_per_segment=[first['native_line_received_to_external_ack_flush'],second['native_line_received_to_external_ack_flush']],
        build_s=b['wall_s'],expectation_s=plan_s,inner_wall_s=now()-begin,gates={'published_read_ack':g1,'fresh_reopen_full_numeric':g2,'branches_and_refusals':g3})
    save(d/'result.json',res)
    print(json.dumps(dict(main_ticks=N,acknowledged=res['actual_ack_writes'],gates=res['gates'],result_sha256=digest(d/'result.json'))),flush=True)

def supervise(d,mode,hs,hd):
    start=now();need(hexd(hs) and hexd(hd),'missing independent source/environment anchor')
    newdir(d);(d/'tmp').mkdir(mode=0o700);free=shutil.disk_usage(d).free
    need(free>=CAPS['artifact_bytes'],'less than the registered maximum allowance of free space on this filesystem')
    cpu=sorted(os.sched_getaffinity(0))[:2];need(0<len(cpu)<=2,'no allowed cores');os.sched_setaffinity(0,cpu)
    overflow=None;peak=largest=0;deadline=start+CAPS['wall_s'];env=dict(os.environ,TMPDIR=str(d/'tmp'),LC_ALL='C',PYTHONDONTWRITEBYTECODE='1',CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    args=['/usr/bin/time','-f','%e\\t%M\\t%x','-o',str(d/'outer.time'),sys.executable,'-B','-m','scripts.audit_world_history_durability','--inner',str(d),mode,hs,hd,str(deadline-3.)]
    with (d/'stdout').open('xb') as f,(d/'stderr').open('xb') as e,(d/'resource-samples.tsv').open('x') as t:
        t.write('elapsed_s\tprocess_tree_rss_bytes\tlogical_artifact_bytes\n')
        proc=subprocess.Popen(args,cwd=ROOT,env=env,stdout=f,stderr=e,start_new_session=True)
        try:
            while proc.poll() is None:
                elapsed=now()-start;rss=process_tree(os.getpid());size=dirsize(d);peak=max(peak,rss);largest=max(largest,size)
                t.write('%.4f\t%d\t%d\n'%(elapsed,rss,size));t.flush()
                if now()>=deadline-.5 or rss>=CAPS['process_tree_rss_bytes'] or size>=CAPS['artifact_bytes']:
                    overflow='wall, process-tree, or artifact hard limit';os.killpg(proc.pid,signal.SIGKILL);break
                time.sleep(.15)
            rc=proc.wait()
        finally:
            if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
    r=loads((d/'result.json').read_bytes()) if (d/'result.json').is_file() else None
    met=dict(schema='wf2-l1.outer.v1',mode=mode,source_sha256=hs,environment_sha256=hd,caps=CAPS,cpu_count=len(cpu),resource_sample_period_s=.15,
        wall_s=now()-start,exit_code=rc,reason=overflow or ('normal' if rc==0 else 'worker failed'),tree_peak_rss_bytes=peak,max_sampled_artifact_bytes=largest,
        artifact_bytes_before_outer_receipt=dirsize(d),initial_free_bytes=free,gnu_time=(d/'outer.time').read_text().strip() if (d/'outer.time').exists() else None)
    if r is None or rc or overflow:met['prefix']=partial(d,deadline-.12)
    met['wall_s']=now()-start
    met['resources_within_limits']=not overflow and met['wall_s']<=CAPS['wall_s'] and max(largest,met['artifact_bytes_before_outer_receipt'])<CAPS['artifact_bytes'] and peak<CAPS['process_tree_rss_bytes']
    met['result_sha256']=digest(d/'result.json') if r else None;met['all_four_gates']=bool(r and rc==0 and all(r['gates'].values()) and met['resources_within_limits'])
    save(d/'metrics.json',met)
    if not met['all_four_gates']:raise SystemExit(2)

def main():
    os.umask(0o077);v=sys.argv[1:]
    if v and v[0]=='--final-read':
        need(len(v)==3,'invalid fresh-read arguments');final_reader_child(Path(v[1]),int(v[2]));return
    if v and v[0]=='--inner':
        run_inner(Path(v[1]),v[2],v[3],v[4],float(v[5]));return
    parse=argparse.ArgumentParser(description=__doc__);sub=parse.add_subparsers(dest='mode',required=True)
    p=sub.add_parser('source-lock');p.add_argument('--portable',action='store_true');p.add_argument('--manifest',action='store_true')
    p=sub.add_parser('environment-lock');p.add_argument('--manifest',action='store_true')
    for m in ('engineering','run','replica'):
        p=sub.add_parser(m);p.add_argument('newdir',type=Path);p.add_argument('--source-sha256',required=True);p.add_argument('--environment-sha256',default=os.environ.get('WF2L1_ENVIRONMENT_SHA256'))
    args=parse.parse_args()
    if args.mode in ('source-lock','environment-lock'):
        data=source_files(args.portable) if args.mode=='source-lock' else external_manifest();print(wire(data).decode().strip() if args.manifest else H(data));return
    supervise(args.newdir.absolute(),args.mode,args.source_sha256,args.environment_sha256)
if __name__=='__main__':main()
