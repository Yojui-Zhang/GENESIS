#!/usr/bin/env python3
"""One normal-command acceptance batch. Never submits a native motor or truth.
All file copies are isolated in the supplied empty formal raw directory."""
import hashlib,json,os,struct,subprocess,sys,time
from pathlib import Path
STATE='shared.gmshared';ANCHOR='identity.gsid';TEMP='.shared-write.tmp'
MASK=(1<<64)-1
def sha(b):return hashlib.sha256(b).hexdigest()
def fnv(b):
    h=14695981039346656037
    for v in b:h=((h^v)*1099511628211)&MASK
    return h
def rehash(b,lo,hi):
    struct.pack_into('<Q',b,hi-8,fnv(b[lo:hi-8]))
def u64(b,p):return struct.unpack_from('<Q',b,p)[0]
def write(path,b,mode=0o600):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,mode)
    with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
def ticks(pid):
    s=Path(f'/proc/{pid}/stat').read_text();r=s[s.rfind(')')+2:].split()
    return dict(state=r[0],user=int(r[11]),system=int(r[12]),starttime=int(r[19]))
def input_rows(p):
    rows=[list(map(int,l.split())) for l in p.read_text().splitlines()]
    assert len(rows)==2 and all(len(r)==9 for r in rows)
    assert [r[:2] for r in rows]==[[1,0],[2,1]]
    assert rows[1][2]==(rows[0][2]+2)%4 and rows[1][3]==1-rows[0][3]
    ids=[x for r in rows for x in r[4:]]
    assert min(ids)>0 and len(set(ids))==10
    return rows
class Driver:
    def __init__(self,elf,raw):
        self.elf=elf;self.raw=raw;self.serial=0;self.active=None
        assert raw.is_dir() and not any(raw.iterdir()),'raw must already be empty'
        for n in ('slots','snapshots','copies'):(raw/n).mkdir(mode=0o700)
        self.log=(raw/'driver.jsonl').open('x',encoding='utf-8')
    def record(self,ty,**fields):
        self.log.write(json.dumps(dict(type=ty,time_ns=time.monotonic_ns(),**fields),sort_keys=True)+'\n');self.log.flush()
    def launch(self,slot,tag):
        assert self.active is None
        self.serial+=1;s=Session(self,self.serial,slot,tag);self.active=s;return s
    def snapshot(self,s,label):
        p=self.raw/'snapshots'/label;p.mkdir(mode=0o700)
        data=(s.slot/STATE).read_bytes();anchor=(s.slot/ANCHOR).read_bytes()
        write(p/STATE,data);write(p/ANCHOR,anchor)
        self.record('snapshot',session=s.num,label=label,state_sha=sha(data),anchor_sha=sha(anchor),size=len(data),state=s.state)
        return p
    def copy_slot(self,source,tag,transform=None):
        p=self.raw/'copies'/tag;p.mkdir(mode=0o700)
        b=(source/STATE).read_bytes();a=(source/ANCHOR).read_bytes()
        out=b if transform is None else transform(b)
        write(p/STATE,out);write(p/ANCHOR,a)
        self.record('copy',tag=tag,source=str(source.relative_to(self.raw)),source_sha=sha(b),state_sha=sha(out),anchor_sha=sha(a),bytes=len(out))
        return p
    def readonly(self,s,label,idle=False):
        s.command('status');before=s.state
        s.require('save');a=self.snapshot(s,label+'-before')
        for c in ('status','world','view A','view B','memory A','memory B','messages A','messages B','why A','why B'):
            s.command(c)
        if idle:
            t0=ticks(s.p.pid);n0=time.monotonic_ns();time.sleep(3.25);n1=time.monotonic_ns();t1=ticks(s.p.pid)
            self.record('idle',session=s.num,label=label,pid=s.p.pid,user_hz=os.sysconf('SC_CLK_TCK'),before=t0,after=t1,monotonic_before_ns=n0,monotonic_after_ns=n1,paused=before.get('paused'))
        s.command('status');after=s.state
        s.require('save');b=self.snapshot(s,label+'-after')
        self.record('readonly',session=s.num,label=label,before=before,after=after,exact_state=(a/STATE).read_bytes()==(b/STATE).read_bytes(),exact_anchor=(a/ANCHOR).read_bytes()==(b/ANCHOR).read_bytes())
    def negative_commands(self,s,cmds,label):
        for c in cmds:
            s.command('status');before=s.state
            r,_=s.command(c);s.command('status');after=s.state
            self.record('negative_command',session=s.num,label=label,cmd=c,result=r,before=before,after=after)
    def recreate(self,s,label,name,tag):
        s.require('save');p=self.snapshot(s,label);old=s.p.pid;s.close()
        n=self.launch(s.slot,tag);r,_=n.require('open '+name);n.command('status')
        self.record('cold_open',label=label,old_pid=old,new_pid=n.p.pid,session=n.num,result=r,original_sha=sha((p/STATE).read_bytes()),state_after=n.state)
        return n,p
    def one(self,row):
        i,base,rot,start,world,a,b,t,u=row;name=f'World{i}';slot=self.raw/'slots'/name;slot.mkdir(mode=0o700)
        s=self.launch(slot,name+'-birth')
        s.require('new '+name+' '+' '.join(map(str,(base,rot,start,world,a,b,t,u))))
        s.command('status');self.record('birth_seen',session=s.num,world=i,state=s.state)
        s.command('grant first');self.negative_commands(s,('grant first','run 0','run 33'),name+'-initial')
        if i==1:
            s.command('step');s.command('step');s.command('pause');s.command('status')
            self.readonly(s,name+'-ordinary-readonly',idle=True)
            s,_=self.recreate(s,name+'-ordinary-mid',name,name+'-ordinary-resume')
        for _ in range(17):
            if first_closed(s.state):break
            old=s.state['opportunities'];s.command('run 32')
            if s.state['opportunities']==old:break
        s.command('status');self.record('first_end',session=s.num,world=i,state=s.state)
        # First is not replayed even if stopped; second grant is asked exactly
        # once in the ordinary route, and a later negative duplicate is explicit.
        r,_=s.command('grant second');self.record('second_grant',session=s.num,world=i,result=r,state=s.state)
        unverified=None
        for _ in range(20):
            st=s.state
            if fresh_clue(st):
                if unverified is None:
                    s,unverified=self.recreate(s,name+'-unverified',name,name+'-unverified-resume')
                    self.readonly(s,name+'-clue-readonly')
                    # First resumed decision is the already-current opportunity.
                    self.record('resume_one',session=s.num,world=i,state=s.state)
                    s.command('step');self.record('resume_one_done',session=s.num,world=i,state=s.state)
                else:s.command('step')
                continue
            if terminal(st):break
            old=st['opportunities'];s.command('run 32')
            if s.state['opportunities']==old and not fresh_clue(s.state):break
        s.command('status');self.record('terminal_before_negative',session=s.num,world=i,state=s.state)
        if terminal(s.state):self.negative_commands(s,('grant second','run 1'),name+'-terminal')
        else:self.record('terminal_not_reached',session=s.num,world=i,state=s.state)
        s.command('pause');s.require('save');final=self.snapshot(s,name+'-final');s.close()
        return unverified,final
    def negatives(self,source,has_unverified):
        items=[('truncate',lambda b:b[:-1]),('checksum',lambda b:b[:-1]+bytes([b[-1]^1])),('wrong-id',wrong_identity),('counter',wrong_counter)]
        if has_unverified:items.append(('message-phase',wrong_message))
        else:self.record('negative_unverified_absent',name='message-phase')
        for tag,mutate in items:
            p=self.copy_slot(source,tag,mutate);before=(p/STATE).read_bytes();anchor=(p/ANCHOR).read_bytes()
            s=self.launch(p,'negative-'+tag);r,_=s.command('open World1');s.command('status');s.close()
            self.record('negative_open',tag=tag,session=s.num,result=r,state_unchanged=(p/STATE).read_bytes()==before,anchor_unchanged=(p/ANCHOR).read_bytes()==anchor)
        p=self.copy_slot(source,'write-failure')
        s=self.launch(p,'negative-write-failure');r,_=s.require('open World1');s.command('status')
        old=(p/STATE).read_bytes();a=(p/ANCHOR).read_bytes();marker=b'PREEXISTING_PRIVATE_TEMP_NO_CLOBBER\n';write(p/TEMP,marker)
        r,_=s.command('save');s.command('status');s.close()
        self.record('actual_write_failure',session=s.num,result=r,state_unchanged=(p/STATE).read_bytes()==old,anchor_unchanged=(p/ANCHOR).read_bytes()==a,temp_unchanged=(p/TEMP).is_file() and (p/TEMP).read_bytes()==marker)
    def helpers(self):
        with (self.raw/'helper.stdout').open('xb') as out,(self.raw/'helper.stderr').open('xb') as err:
            p=subprocess.Popen([str(self.elf),'--pure-helper-controls'],stdout=out,stderr=err)
            self.record('helper_launch',pid=p.pid,argv=['--pure-helper-controls'])
            rc=p.wait(timeout=20)
        self.record('helper_exit',pid=p.pid,rc=rc)
        return rc
class Session:
    def __init__(self,d,num,slot,tag):
        self.d=d;self.num=num;self.slot=slot;self.tag=tag;self.state=None;self.cmd=0;self.lines=0
        p=d.raw/f'p{num:03d}';self.ins=p.with_suffix('.stdin').open('xb');self.out=p.with_suffix('.stdout').open('xb');self.err=p.with_suffix('.stderr').open('xb')
        self.started=time.monotonic_ns()
        self.p=subprocess.Popen([str(d.elf),'--workdir',str(slot)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,bufsize=0)
        d.record('launch',session=num,tag=tag,pid=self.p.pid,slot=str(slot.relative_to(d.raw)))
        for _ in range(10000):
            z=self.readline()
            if z and z.get('type')=='ready':
                assert z['pid']==self.p.pid
                break
        else:raise RuntimeError('no ready')
    def readline(self):
        b=self.p.stdout.readline()
        if not b:raise RuntimeError(f'early stdout EOF session {self.num}')
        self.out.write(b);self.out.flush();self.lines+=1
        if b.startswith(b'@'):
            z=json.loads(b[1:])
            if z.get('type')=='state':self.state=z
            return z
        return None
    def command(self,c):
        self.cmd+=1;start=self.lines+1
        b=(c+'\n').encode();self.ins.write(b);self.ins.flush();self.p.stdin.write(b);self.p.stdin.flush()
        records=[]
        for _ in range(100000):
            z=self.readline()
            if z is None:continue
            records.append(z)
            if z.get('type')=='result':
                assert z['cmd']==c.split()[0],(c,z)
                self.d.record('command',session=self.num,pid=self.p.pid,index=self.cmd,cmd=c,start_line=start,end_line=self.lines,result=z)
                return z,records
        raise RuntimeError('result cap')
    def require(self,c):
        r,rows=self.command(c)
        if not r['ok']:raise RuntimeError(f'normal mandatory command refused: {c}: {r}')
        return r,rows
    def close(self):
        self.command('exit');self.p.stdin.close()
        tail=self.p.stdout.read()
        if tail:self.out.write(tail)
        rc=self.p.wait(timeout=5)
        for f in (self.ins,self.out,self.err):f.close()
        self.d.record('exit',session=self.num,tag=self.tag,pid=self.p.pid,rc=rc,wall_ns=time.monotonic_ns()-self.started,proc_absent=not Path(f'/proc/{self.p.pid}').exists())
        self.d.active=None
        if rc!=0:raise RuntimeError('native process nonzero')
    def abort(self):
        if self.p.poll() is None:self.p.terminate()
        try:self.p.wait(timeout=3)
        except subprocess.TimeoutExpired:self.p.kill();self.p.wait()
        for f in (self.ins,self.out,self.err):
            if not f.closed:f.close()
def minds(s):return s['minds']
def jobs(m):return m['jobs']
def actual_done(m,n):return m.get('job_count',0)>=n and jobs(m)[n-1]['result']!='ACTIVE'
def quiet(s):return s.get('quiescent',s.get('schedule',{}).get('quiescent',False))
def cap(s):return s.get('cap_reached',s.get('schedule',{}).get('cap_reached',False)) or s['paid']>=128
def first_closed(s):
    return quiet(s) or cap(s) or s['phase']=='FINISHED'
def terminal(s):
    return quiet(s) or cap(s) or s['phase']=='FINISHED'
def fresh_clue(s):
    return s.get('ready') and s.get('received') and s.get('paused') and minds(s)[int(s['next'])]['communication']['clue']['state']=='UNVERIFIED_CLUE'
def envelope(b):
    assert b[:10]==b'GMSHARED1\x01'
    n=struct.unpack_from('<H',b,10)[0];p=12+n+6;size=struct.unpack_from('<I',b,p-4)[0]
    assert b[p:p+8]==b'GN29BJT1' and p+size+8==len(b)
    return p,p+size
def wrong_identity(b):
    z=bytearray(b);assert z[12:19]==b'GMSID1\x01'
    x=u64(z,19);v=x^1;struct.pack_into('<Q',z,19,v or x^2);rehash(z,0,len(z));return bytes(z)
def wrong_counter(b):
    z=bytearray(b);p,e=envelope(z);x=u64(z,p+72);assert x>0
    struct.pack_into('<Q',z,p+72,x+1);rehash(z,p,e);rehash(z,0,len(z));return bytes(z)
def wrong_message(b):
    z=bytearray(b);p,e=envelope(z);k=p+208
    for i in range(5):
        n=u64(z,k);k+=8
        if i==4:
            assert n==221 and z[k:k+5]==b'G8C1\x01';records=[k+31,k+122]
            r=next(r for r in records if z[r]==4 and z[r+64]==1)
            z[r]=5;z[r+64]=0;rehash(z,k,k+n)
        k+=n
    assert k+8==e
    rehash(z,p,e);rehash(z,0,len(z));return bytes(z)
def main():
    if len(sys.argv)!=4:raise SystemExit('usage driver.py ELF INPUT.tsv EMPTY_RAW_DIRECTORY')
    elf,inp,raw=map(lambda s:Path(s).resolve(),sys.argv[1:]);d=Driver(elf,raw)
    try:
        rows=input_rows(inp);out=[]
        for r in rows:out.append(d.one(r))
        u,f=out[0];d.negatives(u or f,u is not None)
        rc=d.helpers();d.record('complete',native_worlds=2,helper_rc=rc,sessions=d.serial)
        return int(rc!=0)
    except BaseException as e:
        d.record('driver_stop',error=type(e).__name__,detail=str(e))
        if d.active:d.active.abort()
        raise
    finally:d.log.close()
if __name__=='__main__':raise SystemExit(main())
