"""NC32 frozen external transport. Native user commands only; no answer inside runtime.
The independent root grader evaluates the captured bytes and predeclared predicates.
"""
from pathlib import Path
import hashlib,json,math,os,resource,subprocess,sys,time

RAW_CAP=128*1024*1024
CP_CAP=256*1024
LINE_CAP=2*1024*1024
CATEGORIES=('new','correction','persistence','dual')


def need(value,message):
    if not value: raise RuntimeError(message)


def wire(obj): return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
def sha(data): return hashlib.sha256(data).hexdigest()
def file_sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda:f.read(65536),b''):h.update(part)
    return h.hexdigest()


def emit(kind,**fields):
    print(wire(dict(kind=kind,**fields)).decode('utf-8'),flush=True)


def cpu_used():
    return sum(getattr(resource.getrusage(t),k) for t in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN) for k in ('ru_utime','ru_stime'))


class Fixture:
    def __init__(self,path):
        need(path.is_file() and not path.is_symlink() and path.stat().st_size<=1024*1024,'bounded frozen case file required')
        data=json.loads(path.read_text(encoding='utf-8'))
        need(isinstance(data,dict) and set(data)=={'cases'} and isinstance(data['cases'],list) and len(data['cases'])==8,'exactly 8 independent cases')
        self.cases=data['cases']; categories=[]
        for i,c in enumerate(self.cases,1):
            need(isinstance(c,dict) and set(c)=={'id','category','commands'} and c['id']==f'C{i:02d}' and c['category'] in CATEGORIES,'invalid independent case ID/category')
            categories.append(c['category']); commands=c['commands']
            need(isinstance(commands,list) and 1<=len(commands)<=32,'bounded new operator case')
            names=set();requested=0;reject=False
            for j,q in enumerate(commands):
                need(isinstance(q,dict) and {'send','expect'}<=set(q)<={'send','expect','bind_qid','restart'},'unexpected command schema')
                fields=q['send'];expect=q['expect']
                need(isinstance(fields,list) and len(fields)>=1 and all(isinstance(s,str) and not any(x in s for x in ('\n','\r','\t','\0')) for s in fields) and len(('\t'.join(fields)).encode('utf-8'))<=8192,'bounded TSV command required')
                need(isinstance(expect,dict) and 'status' in expect and set(expect)<={'status','steps','events','forbid_events','state'} and expect['status'] in ('accepted','rejected','idle'),'invalid frozen expectation')
                need('steps' not in expect or type(expect['steps'])==int and 0<=expect['steps']<=16,'invalid expected step bound')
                reject|=expect['status']=='rejected'
                need(all(isinstance(expect.get(k,[]),list) for k in ('events','forbid_events','state')),'invalid expectation list')
                for k in ('events','forbid_events'):
                    need(all(isinstance(x,dict) and isinstance(x.get('kind'),str) for x in expect.get(k,[])),'event predicates require exact kind')
                for x in expect.get('state',[]):
                    need(isinstance(x,dict) and set(x)=={'path','equals'} and isinstance(x['path'],list) and all(type(y) in (str,int) and (type(y)==str or y>=0) for y in x['path']),'invalid state predicate path')
                need(fields[0] not in ('test_save_fail','test_mutate') and all(not s.startswith('$') or (k==1 and fields[0] in ('answer','decline') and s[1:] in names) for k,s in enumerate(fields)),'never native test command or unresolved symbolic qid in normal case')
                if fields[0]=='run' and len(fields)==2 and fields[1].isascii() and fields[1].isdecimal():
                    n=int(fields[1]);requested+=n if 1<=n<=16 else 0
                if 'bind_qid' in q:
                    sym=q['bind_qid'];need(fields[0]=='run' and expect['status']=='accepted' and isinstance(sym,str) and len(sym)==2 and sym[0]=='Q' and sym[1] in '123456789' and sym not in names,'invalid new paid qid symbol');names.add(sym)
                if 'restart' in q:
                    need(q['restart'] is True and fields==['exit'] and expect['status']=='accepted' and j+1<len(commands) and commands[j+1]['send'][0]=='open','restart requires actual exit then explicit open')
                if fields==['exit'] and j+1<len(commands):need(q.get('restart') is True,'intermediate exit needs explicit restart flag')
            need(requested<=16 and reject and commands[-1]['send']==['exit'] and commands[-1]['expect']['status']=='accepted','expected unsupported control, actual exit, and activity cap')
        need(all(categories.count(k)==2 for k in CATEGORIES),'two independent cases per category')


class Archive:
    def __init__(self,out,binary):
        self.out=out;self.binary=binary;self.process_dir=out/'processes';self.user_dir=out/'user_dirs';self.process_dir.mkdir();self.user_dir.mkdir();self.live=None;self.ids=set()
        cpu=os.environ.get('NC32_STAGE_CPU','');need(cpu.isascii() and cpu.isdecimal() and 0<int(cpu)<=600,'exact root stage CPU cap required');self.cpu_limit=int(cpu)
    def rel(self,p):return p.relative_to(self.out).as_posix()
    def bytes(self):return sum((Path(d)/f).lstat().st_size for d,_,fs in os.walk(self.out,followlinks=False) for f in fs)
    def guard(self,reserve=0):
        n=self.bytes();need(n+reserve<=RAW_CAP and cpu_used()<self.cpu_limit,'cumulative originals/CPU cap reached');return n
    def cwd(self,case):
        p=self.user_dir/case;p.mkdir();return p
    def start(self,case,scope,part,cwd,test=False):
        need(self.live is None,'prior child must exit/wait before next launch');self.guard(LINE_CAP)
        remaining=math.floor(self.cpu_limit-cpu_used())-1;inherited=resource.getrlimit(resource.RLIMIT_CPU)
        cap=min([remaining]+[int(n) for n in inherited if n!=resource.RLIM_INFINITY]);need(cap>0,'remaining cumulative CPU allowance exhausted')
        process=f'{case}-p{part:02d}';need(process not in self.ids,'process archive collision');self.ids.add(process)
        c=Child(self,case,scope,part,cwd,test,cap);self.live=c;return c


class Child:
    def __init__(self,ar,case,scope,part,cwd,test,cap):
        self.ar=ar;self.case=case;self.scope=scope;self.part=part;self.cwd=cwd;self.id=f'{case}-p{part:02d}'
        base=ar.process_dir/self.id
        self.paths={k:base.with_suffix(s) for k,s in [('commands','.commands.tsv'),('stdout','.stdout.jsonl'),('stderr','.stderr'),('exit','.exit.json')]}
        self.w={k:self.paths[k].open('xb') for k in ('commands','stdout','stderr')};self.n=0;self.lines=0;self.started=time.monotonic_ns()
        def limit():resource.setrlimit(resource.RLIMIT_CPU,(cap,cap))
        try:
            self.process=subprocess.Popen([str(ar.binary)]+(['--test'] if test else []),cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.w['stderr'],bufsize=-1,preexec_fn=limit)
        except BaseException:
            for f in self.w.values():f.close()
            raise
        self.pid=self.process.pid
        emit('process_start',**self.common(),part=part,argv_mode='test' if test else 'normal',cwd=ar.rel(cwd),commands_path=ar.rel(self.paths['commands']),stdout_path=ar.rel(self.paths['stdout']),stderr_path=ar.rel(self.paths['stderr']),exit_path=ar.rel(self.paths['exit']),child_cpu_cap=cap,cumulative_cpu_at_launch=cpu_used())
    def common(self):return dict(case_id=self.case,scope=self.scope,process_id=self.id,pid=self.pid)
    def command(self,fields,case_index,purpose,requested=None):
        need(self.process.poll() is None and fields and all(isinstance(x,str) and not any(y in x for y in ('\t','\r','\n','\0')) for x in fields),'invalid actual user command transport')
        self.ar.guard(LINE_CAP);line=('\t'.join(fields)+'\n').encode('utf-8');need(len(line)<=8193,'native command length exceeds bounded input');self.n+=1;n=self.n;first=self.lines+1
        self.w['commands'].write(line);self.w['commands'].flush()
        meta=dict(**self.common(),command_id=n,case_command_index=case_index,command=fields[0],purpose=purpose,send_requested=fields if requested is None else requested,command_sha=sha(line))
        emit('command_commit',**meta)
        need(self.process.stdin.write(line)==len(line),'partial actual command submission');self.process.stdin.flush()
        events=[];exact=[]
        while True:
            b=self.process.stdout.readline(LINE_CAP+1)
            if b:self.w['stdout'].write(b);self.w['stdout'].flush();self.lines+=1
            need(b and len(b)<=LINE_CAP and b.endswith(b'\n'),'native stdout ceased or exceeded cap')
            r=json.loads(b.decode('utf-8'));need(isinstance(r,dict) and r.get('pid')==self.pid and r.get('command_id')==n and isinstance(r.get('kind'),str),'native PID/command event mismatch');exact.append(b)
            need(len(exact)<=128,'too many native events for one bounded command')
            if r['kind']=='result':break
            events.append(r)
        need(r.get('command')==fields[0] and r.get('status') in ('accepted','rejected','idle') and type(r.get('steps'))==int and 0<=r['steps']<=16,'invalid actual result sentinel')
        ref=dict(**meta,stdout_first_line=first,stdout_last_line=self.lines,stdout_slice_sha=sha(b''.join(exact)),result_line_sha=sha(exact[-1]),status=r['status'],steps=r['steps'])
        emit('command_receipt',**ref);self.ar.guard();return {'ref':ref,'result':r,'events':events}
    def finish(self,normal):
        need(self.ar.live is self,'cannot reap noncurrent child')
        try:
            if not normal and self.process.poll() is None:self.process.terminate()
            try:self.process.stdin.close()
            except BrokenPipeError:pass
            trailing=0
            while True:
                b=self.process.stdout.read(65536)
                if not b:break
                self.w['stdout'].write(b);self.w['stdout'].flush();trailing+=len(b)
                if self.ar.bytes()>RAW_CAP and self.process.poll() is None:self.process.terminate()
            rc=self.process.wait()
        finally:
            self.process.stdout.close()
            for f in self.w.values():f.close()
            self.ar.live=None
        meta=dict(**self.common(),part=self.part,returncode=rc,normal_exit_requested=normal,commands=self.n,stdout_lines=self.lines,trailing_bytes=trailing,elapsed_ns=time.monotonic_ns()-self.started,commands_sha=file_sha(self.paths['commands']),stdout_sha=file_sha(self.paths['stdout']),stderr_sha=file_sha(self.paths['stderr']),cumulative_cpu_after_wait=cpu_used())
        with self.paths['exit'].open('xb') as f:f.write(wire(meta)+b'\n')
        emit('process_exit',**meta,exit_path=self.ar.rel(self.paths['exit']));self.ar.guard()
        if normal:need(rc==0 and trailing==0,'actual exit did not finish cleanly')
        return meta


def checkpoint_info(ar,cwd,leaf):
    # Only a native-produced basename may be examined; no alternate input paths.
    p=cwd/leaf;need(leaf and Path(leaf).name==leaf and leaf not in ('.','..') and p.is_file() and not p.is_symlink() and p.stat().st_size<=CP_CAP,'expected bounded actual candidate checkpoint')
    return dict(path=ar.rel(p),bytes=p.stat().st_size,sha256=file_sha(p))


def state(r):return r['result']['state']
def status(r):return r['result']['status']


def run_case(ar,case):
    cid=case['id'];cwd=ar.cwd(cid);child=ar.start(cid,'formal',1,cwd);pids=[child.id];qid={};saved={};restart=None;steps=0;counts=0;terminal=None
    emit('case_start',case_id=cid,scope='formal',category=case['category'],case_commands=len(case['commands']))
    for i,row in enumerate(case['commands'],1):
        fields=[qid[s[1:]] if s.startswith('$') else s for s in row['send']]
        r=child.command(fields,i,'independent_operator',row['send']);counts+=1;steps+=r['result']['steps'];need(steps<=16,'actual formal activity cap exceeded')
        # Preserve all expectations/outcomes in frozen fixtures+raw. Do not adapt the case or infer a replacement action after mismatch.
        if fields[0]=='save' and status(r)=='accepted':saved[fields[1]]=checkpoint_info(ar,cwd,fields[1]);emit('checkpoint_saved',**child.common(),checkpoint=saved[fields[1]],save_ref=r['ref'])
        if restart is not None:
            need(fields[0]=='open','fresh process must receive authored explicit open')
            cp=saved.get(fields[1]);need(cp is not None and checkpoint_info(ar,cwd,fields[1])==cp,'fresh process original checkpoint custody mismatch')
            emit('restart',case_id=cid,scope='formal',old_process_id=restart['old_process_id'],old_pid=restart['old_pid'],new_process_id=child.id,new_pid=child.pid,exit_ref=restart['exit_ref'],open_ref=r['ref'],checkpoint=cp,actual_status=status(r));restart=None
        if 'bind_qid' in row:
            paid=[x for x in r['events'] if x['kind']=='step_receipt' and x.get('action')=='TEACH' and x.get('accepted') and x['learning']['action']=='REQUEST_TEACHING' and x['learning']['question_id'] and x['learning']['budget_before']==x['learning']['budget_after']+1]
            need(len(paid)==1,'authored symbol requires one actual paid native receipt; preserve missing without fabrication')
            qid[row['bind_qid']]=paid[0]['learning']['question_id'];emit('qid_bound',**child.common(),symbol=row['bind_qid'],actual_qid=qid[row['bind_qid']],owner=paid[0]['owner'],phrase=paid[0]['phrase'],receipt_ref=r['ref'])
        terminal=r['ref']
        if fields==['exit']:
            need(status(r)=='accepted','actual explicit exit rejected; stop without retry');old=child;meta=child.finish(True)
            if row.get('restart'):
                restart=dict(old_process_id=old.id,old_pid=old.pid,exit_ref=r['ref']);child=ar.start(cid,'formal',old.part+1,cwd);need(child.pid!=old.pid and meta['returncode']==0,'actual fresh PID/wait mismatch');pids.append(child.id)
    need(ar.live is None and restart is None and counts==len(case['commands']),'unfinished formal transcript')
    emit('case_end',case_id=cid,scope='formal',category=case['category'],commands=counts,steps=steps,process_ids=pids,terminal_ref=terminal,checkpoint_count=len(saved),bound_qids=len(qid))
    return counts,steps,len(pids)-1


def fixture_phrase(fixture):
    # One previously supplied direct mapping from the independent fixture.
    # Not a generated additional scientific case or hidden actor input.
    for c in fixture.cases:
        for q in c['commands']:
            v=q['send']
            if len(v)==3 and v[0]=='teach' and v[2] in ('STATUS','RECALL','EXPLAIN') and q['expect']['status']=='accepted':return v[1],v[2]
    raise RuntimeError('no authored direct mapping admitted for separate codec boundary control')


def control_partial(ar,fixture):
    cid='codec-partial';cwd=ar.cwd(cid);child=ar.start(cid,'control',1,cwd,test=True);n=0;phrase,op=fixture_phrase(fixture)
    def w(v,purpose):
        nonlocal n;n+=1;return child.command(v,n,purpose)
    for v in (['create','A','NC32-partial'],['teach',phrase,op],['resume'],['submit',phrase]):need(status(w(v,'setup_actual_codec_boundary'))=='accepted','actual codec control setup rejected')
    save=w(['save','previous.candidate'],'actual_previous_complete_save');need(status(save)=='accepted','actual initial save unavailable');prior=checkpoint_info(ar,cwd,'previous.candidate')
    changed=w(['run','1'],'actual_work_changes_live_state');need(status(changed)=='accepted' and changed['result']['steps']==1 and state(changed)!=state(save),'actual live change unavailable')
    before=w(['inspect'],'prior_live_inspect');fail=w(['test_save_fail','previous.candidate'],'actual_injected_partial_write_failure');after=w(['inspect'],'after_failed_save_inspect');later=checkpoint_info(ar,cwd,'previous.candidate')
    ok=status(fail)=='rejected' and prior==later and state(before)==state(fail)==state(after)
    final=w(['exit'],'actual_control_exit');need(status(final)=='accepted','actual control exit rejected');child.finish(True)
    emit('control_result',case_id=cid,scope='control',control_id='PARTIAL_SAVE',status='PASS' if ok else 'FAIL',previous_checkpoint=prior,after_checkpoint=later,save_ref=save['ref'],changed_ref=changed['ref'],before_ref=before['ref'],failed_save_ref=fail['ref'],after_ref=after['ref'],exit_ref=final['ref'])
    return bool(ok)



def owner_state(r):
    s=state(r);need(s is not None and s['owner_count']==1 and s['owners'][0]['owner']=='A','single owner capacity control scope');return s['owners'][0]['state']


def control_capacity(ar,fixture):
    """Fixed engineering boundary only, repeat exactly one already admitted known phrase."""
    cid='capacity';cwd=ar.cwd(cid);child=ar.start(cid,'control',1,cwd);n=0;phrase,op=fixture_phrase(fixture)
    def w(v,purpose):
        nonlocal n;n+=1;return child.command(v,n,purpose)
    setup=[]
    for v in (['create','A','NC32-capacity'],['teach',phrase,op],['resume']):
        z=w(v,'capacity_setup');need(status(z)=='accepted','actual capacity setup refused');setup.append(z['ref'])
    submitted=[]
    for _ in range(6):
        z=w(['submit',phrase],'capacity_fill_known_queue');submitted.append(z['ref']);need(status(z)=='accepted','actual lawful queue fill refused')
    full=w(['inspect'],'capacity_queue_full');over=w(['submit',phrase],'capacity_seventh_known_refusal');over_after=w(['inspect'],'capacity_after_overflow')
    queue_ok=(len(owner_state(full)['queue'])==6 and status(over)=='rejected' and state(full)==state(over)==state(over_after))
    drain=w(['run','16'],'capacity_initial_actual_drain');idle=w(['run','1'],'capacity_no_event_idle');drain_ok=(not owner_state(drain)['queue'] and status(idle)=='idle' and state(drain)==state(idle) and drain['result']['steps']>0)
    attempts=[];progress=drain_ok;current=idle
    # At most 24 actual legal advances total; never repeat a rejected operation.
    # Use exactly one known arrival and actual work per remaining opportunity.
    for expected_slot in range(owner_state(current)['slot']+1,25):
        if not progress:break
        x=w(['submit',phrase],'capacity_next_fixed_known_arrival');y=None
        if status(x)=='accepted':y=w(['run','1'],'capacity_next_actual_work')
        attempts.append(dict(expected_slot=expected_slot,submit_ref=x['ref'],run_ref=y['ref'] if y else None))
        progress=(y is not None and status(y)=='accepted' and y['result']['steps']==1 and owner_state(y)['slot']==expected_slot)
        current=y if y is not None else x
    cap=w(['inspect'],'capacity_terminated_actual_inspect');reached=owner_state(cap)['slot']==24
    cap_run=cap_submit=save=cp=exit_ref=opened=reopen_state=reopen_exit=None
    cap_ok=False
    if reached and progress:
        cap_run=w(['run','1'],'at_cap_actual_run_refusal');cap_submit=w(['submit',phrase],'at_cap_actual_submit_refusal')
        before=state(cap);safe=status(cap_run) in ('idle','rejected') and status(cap_submit)=='rejected' and state(cap_run)==state(cap_submit)==before and cap_run['result']['steps']==0
        save=w(['save','capacity.candidate'],'at_cap_actual_save');need(status(save)=='accepted','actual save at effective cap unavailable');cp=checkpoint_info(ar,cwd,'capacity.candidate')
        x=w(['exit'],'at_cap_actual_exit');need(status(x)=='accepted','actual cap exit refused');exit_ref=x['ref'];old=child;child.finish(True)
        child=ar.start(cid,'control',2,cwd);need(child.pid!=old.pid,'actual cap reopen did not get a distinct PID')
        opened=w(['open','capacity.candidate','NC32-capacity-reopen'],'at_cap_fresh_process_open');reopen_state=w(['inspect'],'at_cap_reopened_paused_inspect')
        a=owner_state(cap);b=owner_state(reopen_state);cap_ok=(safe and status(opened)=='accepted' and not b['activity_enabled'] and state(reopen_state)['caps']==before['caps'] and all(a[k]==b[k] for k in ('slot','seen_arrivals','queue','known_mask','attempted_mask','valid_mask','expired_mask','functions','bindings','recent','memory_clock')) and all(a['resource'][k]==b['resource'][k] for k in ('total_granted','remaining','spent','serial')) and cp==checkpoint_info(ar,cwd,'capacity.candidate'))
        x=w(['exit'],'capacity_final_actual_exit');need(status(x)=='accepted','actual cap final exit refused');reopen_exit=x['ref'];child.finish(True)
    else:
        x=w(['exit'],'capacity_incomplete_exit');need(status(x)=='accepted','actual incomplete control exit refused');exit_ref=x['ref'];child.finish(True)
    def ref(x):return x['ref'] if x else None
    ok=queue_ok and drain_ok and reached and cap_ok
    emit('control_result',case_id=cid,scope='control',control_id='CAPACITY',status='PASS' if ok else 'FAIL',reached_slot=owner_state(cap)['slot'],queue_ok=queue_ok,drain_idle_ok=drain_ok,cap_reopened_ok=cap_ok,setup_refs=setup,submitted_refs=submitted,full_ref=full['ref'],overflow_ref=over['ref'],overflow_after_ref=over_after['ref'],drain_ref=drain['ref'],idle_ref=idle['ref'],remaining_attempts=attempts,cap_ref=cap['ref'],cap_run_ref=ref(cap_run),cap_submit_ref=ref(cap_submit),save_ref=ref(save),checkpoint=cp,exit_ref=exit_ref,open_ref=ref(opened),reopened_ref=ref(reopen_state),reopen_exit_ref=reopen_exit)
    return bool(ok)

def main(argv):
    need(len(argv)==4,'usage: experiment.py originals/genesis_mind cases.json originals/')
    binary,cases,out=map(lambda x:Path(x).resolve(),argv[1:]);need(binary.is_file() and os.access(binary,os.X_OK) and out.is_dir() and not out.is_symlink(),'actual root executable/output required')
    fixture=Fixture(cases);ar=Archive(out,binary);emit('configuration',cases_sha=file_sha(cases),native_binary_sha=file_sha(binary),formal_cases=8,categories=list(CATEGORIES),max_commands_per_case=32,max_steps_per_case=16,checkpoint_cap=CP_CAP,raw_cap=RAW_CAP,stage_cpu_cap=ar.cpu_limit)
    count=steps=restarts=completed=0
    try:
        for c in fixture.cases:
            a,b,d=run_case(ar,c);count+=a;steps+=b;restarts+=d;completed+=1
        partial=control_partial(ar,fixture);capacity=control_capacity(ar,fixture)
        emit('summary',formal_cases=completed,formal_commands=count,formal_steps=steps,actual_formal_restarts=restarts,child_processes=len(ar.ids),control_passed=int(partial)+int(capacity),control_failed=int(not partial)+int(not capacity),originals_bytes=ar.guard(),cumulative_cpu=cpu_used(),formal_fixture_in_native=False)
        return 0 if partial and capacity else 1
    except BaseException:
        if ar.live is not None:ar.live.finish(False)
        raise


if __name__=='__main__':
    try:sys.exit(main(sys.argv))
    except Exception as exc:print(f'NC32_EXPERIMENT_STOP: {exc}',file=sys.stderr,flush=True);sys.exit(1)
