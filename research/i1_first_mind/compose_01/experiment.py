"""COMPOSE-01 actual native user-command transport; no hidden teacher inside runtime."""
from pathlib import Path
import hashlib,itertools,json,math,os,re,resource,subprocess,sys,time

OPS=('STATUS','RECALL','EXPLAIN')
DEMO=('XY','YZ','XZ')
HELD=('YX','ZY','ZX','XX','YY','ZZ')
RAW_CAP=64*1024*1024
LINE_CAP=2*1024*1024


def need(ok,message):
    if not ok:raise RuntimeError(message)
def wire(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
def sha(v):return hashlib.sha256(v).hexdigest()
def file_sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(65536),b''):h.update(b)
    return h.hexdigest()
def emit(kind,**v):print(wire(dict(kind=kind,**v)).decode('utf-8'),flush=True)
def cpu_used():return sum(getattr(resource.getrusage(t),k) for t in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN) for k in ('ru_utime','ru_stime'))


def valid_token(x):return isinstance(x,str) and bool(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{2,31}',x)) and x.upper() not in OPS
def valid_epoch(x):return isinstance(x,str) and bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,55}',x))
def valid_phrase(x):return isinstance(x,str) and 1<=len(x.encode('utf-8'))<=256 and any(c!=' ' for c in x) and not any(ord(c)<32 or 127<=ord(c)<=159 for c in x)
class Fixture:
    def __init__(self,path):
        need(path.is_file() and not path.is_symlink() and path.stat().st_size<=1024*1024,'admitted bounded frozen case input required')
        obj=json.loads(path.read_text(encoding='utf-8'));need(isinstance(obj,dict) and set(obj)=={'seed','cases'} and isinstance(obj['seed'],str) and len(obj['seed'])==64 and all(c in '0123456789abcdef' for c in obj['seed']),'single blind seed/case schema')
        self.seed=obj['seed'];self.cases=obj['cases'];need(isinstance(self.cases,list) and len(self.cases)==8,'exact eight fresh formal cases')
        for j,c in enumerate(self.cases,1):
            need(isinstance(c,dict) and set(c)=={'id','owner','epoch','tokens','phrases','mapping','direction','held_order'} and c['id']==f'C{j:02d}' and c['owner'] in ('A','B','test') and valid_epoch(c['epoch']),'invalid formal case identity')
            need(len(c['tokens'])==3 and len(set(c['tokens']))==3 and all(valid_token(t) for t in c['tokens']) and len(c['phrases'])==len(set(c['phrases']))==3 and all(valid_phrase(p) for p in c['phrases']) and not(set(c['phrases'])&set(c['tokens'])) and len(c['mapping'])==3 and set(c['mapping'])==set(OPS) and c['direction'] in ('forward','reverse') and len(c['held_order'])==6 and set(c['held_order'])==set(HELD),'invalid independent case mapping/order/phrases')
        need(sum(c['direction']=='forward' for c in self.cases)==4 and len({c['epoch'] for c in self.cases})==8,'four each direction, independently scoped owners');pairs=[]
        for a,b in itertools.combinations(self.cases,2):
            if a['tokens']==b['tokens'] and (a['mapping']!=b['mapping'] or a['direction']!=b['direction']):pairs.append((a['id'],b['id']))
        need(any(len(set(a+b))==4 for a,b in itertools.combinations(pairs,2)),'at least two disjoint same-token different-rule/mapping pairs')


class Archive:
    def __init__(self,out,binary):
        self.out=out;self.binary=binary;self.pr=out/'processes';self.ud=out/'user_dirs';self.pr.mkdir();self.ud.mkdir();self.live=None;self.ids=set()
        cpu=os.environ.get('COMPOSE_STAGE_CPU','');need(cpu.isascii() and cpu.isdecimal() and 0<int(cpu)<=300,'exact COMPOSE_STAGE_CPU cumulative cap');self.cap=int(cpu)
    def rel(self,p):return p.relative_to(self.out).as_posix()
    def bytes(self):return sum((Path(d)/f).lstat().st_size for d,_,fs in os.walk(self.out,followlinks=False) for f in fs)
    def guard(self,reserve=0):
        n=self.bytes();need(n+reserve<=RAW_CAP and cpu_used()<self.cap,'aggregate original/CPU cap');return n
    def start(self,cid,scope):
        need(self.live is None and cid not in self.ids,'single fresh sequential native owner process required');self.guard(LINE_CAP);cwd=self.ud/cid;cwd.mkdir();remaining=math.floor(self.cap-cpu_used())-1;old=resource.getrlimit(resource.RLIMIT_CPU);cap=min([remaining]+[int(x) for x in old if x!=resource.RLIM_INFINITY]);need(cap>0,'no remaining native CPU');self.ids.add(cid)
        c=Child(self,cid,scope,cwd,cap);self.live=c;return c


class Child:
    def __init__(self,ar,cid,scope,cwd,cap):
        self.ar=ar;self.cid=cid;self.scope=scope;self.cwd=cwd;self.id=cid+'-p01';base=ar.pr/self.id;self.paths={k:base.with_suffix(s) for k,s in [('commands','.commands.tsv'),('stdout','.stdout.jsonl'),('stderr','.stderr'),('exit','.exit.json')]};self.files={k:self.paths[k].open('xb') for k in ('commands','stdout','stderr')};self.n=0;self.lines=0;self.started=time.monotonic_ns()
        def limit():resource.setrlimit(resource.RLIMIT_CPU,(cap,cap))
        try:self.process=subprocess.Popen([str(ar.binary)],cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.files['stderr'],bufsize=-1,preexec_fn=limit)
        except BaseException:
            for f in self.files.values():f.close()
            raise
        self.pid=self.process.pid;emit('process_start',**self.common(),argv_mode='normal',part=1,cwd=ar.rel(cwd),commands_path=ar.rel(self.paths['commands']),stdout_path=ar.rel(self.paths['stdout']),stderr_path=ar.rel(self.paths['stderr']),exit_path=ar.rel(self.paths['exit']),child_cpu_cap=cap,cumulative_cpu_at_launch=cpu_used())
    def common(self):return dict(case_id=self.cid,scope=self.scope,process_id=self.id,pid=self.pid)
    def command(self,fields,purpose):
        need(self.process.poll() is None and fields and all(isinstance(x,str) and not any(q in x for q in ('\r','\n','\t','\0')) for x in fields),'invalid actual user command transport');self.ar.guard(LINE_CAP);line=('\t'.join(fields)+'\n').encode('utf-8');need(len(line)<=8193,'bounded native line');self.n+=1;n=self.n;first=self.lines+1
        self.files['commands'].write(line);self.files['commands'].flush();meta=dict(**self.common(),command_id=n,command=fields[0],purpose=purpose,send_requested=fields,command_sha=sha(line));emit('command_commit',**meta);need(self.process.stdin.write(line)==len(line),'partial actual command submit');self.process.stdin.flush();events=[];raw=[]
        while True:
            b=self.process.stdout.readline(LINE_CAP+1)
            if b:self.files['stdout'].write(b);self.files['stdout'].flush();self.lines+=1
            need(b and len(b)<=LINE_CAP and b.endswith(b'\n'),'native output ceased or exceeded cap');r=json.loads(b.decode('utf-8'));need(isinstance(r,dict) and r.get('pid')==self.pid and r.get('command_id')==n and isinstance(r.get('kind'),str),'native actual PID/command mismatch');raw.append(b);need(len(raw)<=128,'native per-command event cap')
            if r['kind']=='result':break
            events.append(r)
        need(r.get('command')==fields[0] and r.get('status') in ('accepted','rejected','idle') and type(r.get('steps'))==int and 0<=r['steps']<=2,'native result sentinel invalid');ref=dict(**meta,stdout_first_line=first,stdout_last_line=self.lines,stdout_slice_sha=sha(b''.join(raw)),result_line_sha=sha(raw[-1]),status=r['status'],steps=r['steps']);emit('command_receipt',**ref);self.ar.guard();return dict(ref=ref,result=r,events=events,send=fields)
    def finish(self,normal):
        need(self.ar.live is self,'wrong child reap')
        try:
            if not normal and self.process.poll() is None:self.process.terminate()
            try:self.process.stdin.close()
            except BrokenPipeError:pass
            trailing=0
            while True:
                b=self.process.stdout.read(65536)
                if not b:break
                self.files['stdout'].write(b);self.files['stdout'].flush();trailing+=len(b)
                if self.ar.bytes()>RAW_CAP and self.process.poll() is None:self.process.terminate()
            rc=self.process.wait()
        finally:
            self.process.stdout.close()
            for f in self.files.values():f.close()
            self.ar.live=None
        meta=dict(**self.common(),returncode=rc,normal_exit_requested=normal,commands=self.n,stdout_lines=self.lines,trailing_bytes=trailing,elapsed_ns=time.monotonic_ns()-self.started,commands_sha=file_sha(self.paths['commands']),stdout_sha=file_sha(self.paths['stdout']),stderr_sha=file_sha(self.paths['stderr']),cumulative_cpu_after_wait=cpu_used())
        with self.paths['exit'].open('xb') as f:f.write(wire(meta)+b'\n')
        emit('process_exit',**meta,exit_path=self.ar.rel(self.paths['exit']));self.ar.guard()
        if normal:need(rc==0 and trailing==0,'actual exit wait did not finish cleanly')
    def close(self):
        r=self.command(['exit'],'actual_explicit_exit');need(status(r)=='accepted','native exit refused');self.finish(True);return r['ref']


def status(r):return r['result']['status']
def steps(r):return r['result']['steps']
def state(r):return r['result']['state']
def event(r,kind):
    a=[x for x in r['events'] if x['kind']==kind];return a[0] if len(a)==1 else None
def actual_steps(r):return [x for x in r['events'] if x['kind']=='step_receipt']
def operation_rows(r):
    return [{'owner':x['owner'],'context':x['context'],'slot':x['slot'],'work_id':x['work_id'],'op':x['op'],'status':x['functional']['status'],'valid_work':x['valid_work'],'confirmed':x['functional']['confirmed'],'cost':x['functional']['cost']} for x in actual_steps(r)]

def tok(c,pair):return [c['tokens']['XYZ'.index(t)] for t in pair]
def map_sequence(mapping,direction,pair):
    order=[mapping['XYZ'.index(t)] for t in pair];return order if direction=='forward' else list(reversed(order))
def truth(c,pair):return map_sequence(c['mapping'],c['direction'],pair)
def phrase(c,op):return c['phrases'][OPS.index(op)]
def demo_command(c,pair,reverse_actual=False):
    ops=truth(c,pair)
    if reverse_actual:ops=list(reversed(ops))
    return ['demo',*tok(c,pair),*[phrase(c,p) for p in ops]]

def setup(child,c):
    r=child.command(['create',c['owner'],c['epoch'],*c['tokens']],'fresh_independent_owner');need(status(r)=='accepted' and steps(r)==0,'genuine blank create refused');refs=[r['ref']]
    for p,o in zip(c['phrases'],OPS):
        r=child.command(['teach',p,o],'explicit_own_legal_primitive_mapping');need(status(r)=='accepted' and steps(r)==0,'actual own primitive teach refused');refs.append(r['ref'])
    r=child.command(['resume'],'explicit_native_enable');need(status(r)=='accepted' and steps(r)==0,'actual native resume refused');refs.append(r['ref']);return refs


def captured_demo(child,c,pair,reverse_actual=False):
    r=child.command(demo_command(c,pair,reverse_actual),'actual_operator_demonstration');d=event(r,'demo_receipt');rows=operation_rows(r)
    complete=bool(d and d['complete'] and d['admitted'] and len(rows)==2)
    # The observed operation labels below are derived entirely from actual
    # own step receipts. Never substitute the intended operation order.
    actual=[x['op'] for x in rows];need(not complete or (d['sequence']==actual and len(actual)==2),'complete actual demo receipt sequence mismatch')
    emit('demo_capture',**child.common(),pair=pair,token_pair=tok(c,pair),actual_sequence=actual,actual_operations=rows,complete=bool(d and d['complete']),admitted=bool(d and d['admitted']),demo_ref=r['ref'])
    return r,complete,actual

def train_demos(child,c):return [captured_demo(child,c,p) for p in DEMO]


def independent_candidates(demos):
    # External B2 only; input derived from complete actually admitted same
    # owner receipts, never case hidden direction or mapping. Runtime sees
    # neither this result nor the privileged B1 baseline.
    return [(z,d) for z in itertools.permutations(OPS) for d in ('forward','reverse') if all(map_sequence(z,d,p)==q for p,q in demos)]
def pred(cands,p):
    vals={tuple(map_sequence(z,d,p)) for z,d in cands}
    return {'status':'KNOWN' if len(vals)==1 else 'UNKNOWN' if vals else 'CONTRADICTION','sequence':list(next(iter(vals))) if len(vals)==1 else None,'candidates':len(cands)}


def run_case(ar,c):
    child=ar.start(c['id'],'formal');emit('case_start',case_id=c['id'],scope='formal',direction=c['direction'],owner=c['owner'],held_order=c['held_order']);setup_refs=setup(child,c);rr=train_demos(child,c);observed=[(p,a) for p,(_,ok,a) in zip(DEMO,rr) if ok];cand=independent_candidates(observed);lookup=dict(observed);preds=[];hrows=[];completed=0
    for i,p in enumerate(c['held_order'],1):
        z=child.command(['propose',*tok(c,p)],'all_held_prospective_prediction');v=event(z,'prediction');need(v is not None and steps(z)==0,'missing actual held prediction or prospective side effect');b0={'status':'KNOWN' if p in lookup else 'UNKNOWN','sequence':lookup.get(p),'candidates':0};b1={'status':'KNOWN','sequence':map_sequence(c['mapping'],'forward',p),'extra_information':'true_mapping_fixed_forward_outside_native'};b2=pred(cand,p)
        emit('held_prediction',**child.common(),index=i,pair=p,prediction=v,b0=b0,b1=b1,b2=b2,propose_ref=z['ref']);preds.append((p,z,v))
    # The loop above MUST complete all six actual prediction records and
    # flushed commitments before any current native held action is possible.
    ids=[v['proposal_id'] for _,_,v in preds if v['proposal_id'] is not None];need(len(set(ids))==len(ids),'duplicate actual frozen proposal ID')
    for i,(p,z,v) in enumerate(preds,1):
        pid=v['proposal_id']
        if v['status']!='KNOWN' or pid is None:
            emit('held_confirmation',**child.common(),index=i,pair=p,proposal_id=pid,status='UNCONFIRMED',actual_sequence=[],actual_operations=[],confirm_ref=None);continue
        w=child.command(['confirm',pid],'explicit_actual_frozen_proposal_confirmation');rows=operation_rows(w);hrows.extend(rows);cr=event(w,'confirm_receipt');completed+=bool(status(w)=='accepted' and cr and cr['completed'] and len(rows)==2);emit('held_confirmation',**child.common(),index=i,pair=p,proposal_id=pid,status=status(w),actual_sequence=[x['op'] for x in rows],actual_operations=rows,confirm_ref=w['ref'])
    terminal=child.command(['inspect'],'actual_terminal_owner_inspect');exit_ref=child.close();drows=[x for z,_,_ in rr for x in operation_rows(z)];
    emit('case_end',case_id=c['id'],scope='formal',setup_refs=setup_refs,demos=sum(ok for _,ok,_ in rr),predictions=len(preds),confirmation_attempts=len(ids),confirmed_proposals=completed,demo_steps=len(drows),held_steps=len(hrows),formal_steps=len(drows)+len(hrows),functional_accepted=sum(x['valid_work'] for x in drows+hrows),functional_unknown=sum(x['status']=='unknown' for x in drows+hrows),terminal_ref=terminal['ref'],exit_ref=exit_ref)
    return dict(demos=sum(ok for _,ok,_ in rr),predictions=len(preds),confirmed=completed,confirmation_attempts=len(ids),demo_steps=len(drows),held_steps=len(hrows),valid=sum(x['valid_work'] for x in drows+hrows),unknown=sum(x['status']=='unknown' for x in drows+hrows))


def controls(ar,source):
    # Seven separate, actual normal owners. Every explicit phrase and token
    # comes from the first already admitted independent case; no formal
    # owner state, skill, prediction, or additional fixture is imported.
    def start(kind):
        c=dict(source,id=kind,owner='A',epoch='C01-CTL-'+kind);child=ar.start(kind,'control');refs=setup(child,c);return child,c,refs
    def done(child,kind,ok,refs,**fields):
        end=child.close();emit('control_result',case_id=kind,scope='control',control_id=kind,status='PASS' if ok else 'FAIL',refs=refs,exit_ref=end,**fields);return bool(ok)
    outcomes=[]
    child,c,refs=start('PARTIAL');before=child.command(['propose',*tok(c,'YZ')],'prior_uncertain');v=event(before,'prediction');d,ok,a=captured_demo(child,c,'XY');after=child.command(['propose',*tok(c,'YZ')],'partial_distinct_set_uncertain');w=event(after,'prediction');cons=child.command(['propose',*tok(c,'YX')],'partial_all_compatible_agree');k=event(cons,'prediction')
    good=bool(v and w and k and v['status']=='UNKNOWN' and v['sequence'] is None and v['candidates']==12 and v['proposal_id'] is None and ok and w['status']=='UNKNOWN' and w['sequence'] is None and w['proposal_id'] is None and w['candidates']==2 and k['status']=='KNOWN' and k['sequence']==list(reversed(a)) and k['candidates']==2 and k['proposal_id'] and not steps(before) and not steps(after) and not steps(cons));outcomes.append(done(child,'PARTIAL',good,dict(setup=refs,prior_ref=before['ref'],demo_ref=d['ref'],uncertain_ref=after['ref'],consensus_ref=cons['ref'])))
    child,c,refs=start('UNKNOWN_TOKEN');ds=train_demos(child,c);before=child.command(['inspect'],'before_unknown_token');unknown='UNKNOWN_CONTROL_TOKEN'
    while unknown in c['tokens']:unknown+='X'
    z=child.command(['propose',unknown,c['tokens'][0]],'unknown_token_no_knowledge');p=event(z,'prediction');after=child.command(['inspect'],'after_unknown_token');good=all(ok for _,ok,_ in ds) and status(z)=='rejected' and not steps(z) and not actual_steps(z) and (p is None or p['proposal_id'] is None and p['sequence'] is None) and state(before)==state(z)==state(after);outcomes.append(done(child,'UNKNOWN_TOKEN',good,dict(setup=refs,demos=[r['ref'] for r,_,_ in ds],before_ref=before['ref'],rejected_ref=z['ref'],after_ref=after['ref']),unknown_token=unknown))
    child,c,refs=start('INCOMPLETE');before=child.command(['propose',*tok(c,'XY')],'incomplete_before_knowledge');a=event(before,'prediction');z=child.command(['demo_partial',*tok(c,'XY'),phrase(c,truth(c,'XY')[0])],'actual_native_incomplete_one_step');d=event(z,'demo_receipt');rows=operation_rows(z);after=child.command(['propose',*tok(c,'XY')],'incomplete_not_admitted');b=event(after,'prediction');good=bool(a and b and d and len(rows)==1 and steps(z)==1 and d['complete'] is False and d['admitted'] is False and a['status']==b['status']=='UNKNOWN' and a['candidates']==b['candidates']==12 and b['proposal_id'] is None and d['demonstrations']==0);outcomes.append(done(child,'INCOMPLETE',good,dict(setup=refs,before_ref=before['ref'],partial_ref=z['ref'],after_ref=after['ref'])))
    child,c,refs=start('CONTRADICTION');z,ok,a=captured_demo(child,c,'XY');w,ok2,b=captured_demo(child,c,'XY',True);p=child.command(['propose',*tok(c,'XZ')],'contradictory_actual_demonstrations');v=event(p,'prediction');good=bool(ok and ok2 and a==list(reversed(b)) and v and v['status']=='CONTRADICTION' and v['candidates']==0 and v['sequence'] is None and v['proposal_id'] is None and not steps(p));outcomes.append(done(child,'CONTRADICTION',good,dict(setup=refs,first_demo_ref=z['ref'],contradictory_demo_ref=w['ref'],prediction_ref=p['ref'])))
    child,c,refs=start('STALE');ds=train_demos(child,c);z=child.command(['propose',*tok(c,'YX')],'freeze_before_explicit_correction');p=event(z,'prediction');need(p is not None and p['proposal_id'] is not None,'actual stale control proposal not available');oldop=truth(c,'YX')[0];newop=OPS[(OPS.index(oldop)+1)%len(OPS)];cor=child.command(['correct',phrase(c,oldop),newop],'explicit_actual_mapping_correction');before=child.command(['inspect'],'stale_before_confirmation');w=child.command(['confirm',p['proposal_id']],'stale_confirmation_refused');after=child.command(['inspect'],'stale_after_confirmation');good=all(ok for _,ok,_ in ds) and status(cor)=='accepted' and not steps(cor) and status(w)=='rejected' and not steps(w) and not actual_steps(w) and state(before)==state(w)==state(after);outcomes.append(done(child,'STALE',good,dict(setup=refs,demos=[r['ref'] for r,_,_ in ds],prediction_ref=z['ref'],correction_ref=cor['ref'],before_ref=before['ref'],rejected_ref=w['ref'],after_ref=after['ref']),old_op=oldop,new_op=newop))
    child,c,refs=start('CAP');ds=train_demos(child,c);z=child.command(['propose',*tok(c,'YX')],'freeze_two_step_proposal_before_actual_capacity');p=event(z,'prediction');need(p is not None and p['proposal_id'] is not None,'actual cap control proposal not available');works=[];progress=all(ok for _,ok,_ in ds)
    for _ in range(17):
        if not progress:break
        r=child.command(['work',phrase(c,'STATUS')],'one_lawful_capacity_work');works.append(r);progress=status(r)=='accepted' and steps(r)==1 and len(operation_rows(r))==1
    before=child.command(['inspect'],'capacity_before_confirmation');w=child.command(['confirm',p['proposal_id']],'capacity_lacks_two_steps_refused');after=child.command(['inspect'],'capacity_after_confirmation');good=progress and len(works)==17 and sum(steps(r) for r,_,_ in ds)+sum(steps(r) for r in works)==23 and state(before)['slot']==state(before)['arrivals']==23 and status(w)=='rejected' and not steps(w) and not actual_steps(w) and state(before)==state(w)==state(after);outcomes.append(done(child,'CAP',good,dict(setup=refs,demos=[r['ref'] for r,_,_ in ds],prediction_ref=z['ref'],work_refs=[r['ref'] for r in works],before_ref=before['ref'],rejected_ref=w['ref'],after_ref=after['ref'])))
    child,c,refs=start('UNSUPPORTED');before=child.command(['inspect'],'before_unsupported_native_teaching');z=child.command(['teach',phrase(c,'STATUS'),'VERIFY'],'unsupported_native_op_refused');after=child.command(['inspect'],'after_unsupported_native_teaching');good=status(z)=='rejected' and not steps(z) and not actual_steps(z) and state(before)==state(z)==state(after);outcomes.append(done(child,'UNSUPPORTED',good,dict(setup=refs,before_ref=before['ref'],rejected_ref=z['ref'],after_ref=after['ref'])))
    return outcomes


def main(argv):
    need(len(argv)==4,'usage: experiment.py originals/genesis_compose cases.json originals/');binary,casepath,out=map(lambda x:Path(x).resolve(),argv[1:]);need(binary.is_file() and os.access(binary,os.X_OK) and out.is_dir() and not out.is_symlink(),'actual executable/output required');f=Fixture(casepath);ar=Archive(out,binary);emit('configuration',cases_sha=file_sha(casepath),native_binary_sha=file_sha(binary),seed=f.seed,formal_cases=8,formal_directions={'forward':4,'reverse':4},demo_pairs=list(DEMO),held_pairs=list(HELD),held_predictions=48,max_actual_slots=24,max_actual_arrivals=48,raw_cap=RAW_CAP,stage_cpu_cap=ar.cap,formal_fixture_in_native=False)
    result=[]
    try:
        for c in f.cases:result.append(run_case(ar,c))
        cs=controls(ar,f.cases[0]);total=lambda k:sum(x[k] for x in result)
        emit('summary',formal_cases=len(result),formal_demos=total('demos'),formal_predictions=total('predictions'),formal_confirmed=total('confirmed'),formal_confirmation_attempts=total('confirmation_attempts'),formal_demo_steps=total('demo_steps'),formal_held_steps=total('held_steps'),formal_steps=total('demo_steps')+total('held_steps'),formal_valid_work=total('valid'),formal_unknown_work=total('unknown'),control_passed=sum(cs),control_failed=len(cs)-sum(cs),child_processes=len(ar.ids),originals_bytes=ar.guard(),cumulative_cpu=cpu_used(),formal_fixture_in_native=False)
        return 0 if all(cs) else 1
    except BaseException:
        if ar.live is not None:ar.live.finish(False)
        raise


if __name__=='__main__':
    try:sys.exit(main(sys.argv))
    except Exception as exc:print(f'COMPOSE_EXPERIMENT_STOP: {exc}',file=sys.stderr,flush=True);sys.exit(1)
