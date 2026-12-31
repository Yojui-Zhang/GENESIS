"""CONTINUITY-01 bounded external actual native operation/restore transport."""
from pathlib import Path
import collections,importlib.util,json,math,os,resource,subprocess,sys,time
TRANSPORT=Path(__file__).resolve().parent.parent/'compose_01'/'experiment.py'
_spec=importlib.util.spec_from_file_location('compose_preserved_transport',TRANSPORT)
_t=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_t)
need,emit,wire,file_sha,cpu_used=_t.need,_t.emit,_t.wire,_t.file_sha,_t.cpu_used
state,status,steps,event,operation_rows=_t.state,_t.status,_t.steps,_t.event,_t.operation_rows
OPS,DEMO=_t.OPS,_t.DEMO
SCENARIOS=('complete','complete','partial','partial','correction','correction','contradiction','contradiction')
CHECKPOINT_CAP=256*1024

class Fixture:
    def __init__(self,p):
        need(p.is_file() and not p.is_symlink() and p.stat().st_size<=1024*1024,'bounded frozen fixture')
        x=json.loads(p.read_text(encoding='utf8'));need(isinstance(x,dict) and set(x)=={'seed','cases'} and isinstance(x['seed'],str) and len(x['seed'])==64 and all(c in '0123456789abcdef' for c in x['seed']),'one independent seed and input')
        self.seed=x['seed'];self.cases=x['cases'];need(isinstance(self.cases,list) and len(self.cases)==8,'exact eight cases')
        for i,c in enumerate(self.cases):
            need(set(c)=={'id','owner','epoch','tokens','phrases','mapping','direction','scenario','demo_order'} and c['id']==f'C{i+1:02d}' and c['scenario']==SCENARIOS[i] and c['owner'] in ('A','B','test') and _t.valid_epoch(c['epoch']) and len(c['epoch'])<=48,'case identity/scenario')
            t,p,m,d=c['tokens'],c['phrases'],c['mapping'],c['demo_order'];need(isinstance(t,list) and len(t)==len(set(t))==3 and all(_t.valid_token(x) for x in t) and isinstance(p,list) and len(p)==len(set(p))==3 and all(_t.valid_phrase(x) for x in p) and not(set(t)&set(p)) and isinstance(m,list) and len(m)==3 and set(m)==set(OPS) and c['direction'] in ('forward','reverse'),'exact lawful native teacher input')
            if c['scenario']=='contradiction':need(d==['XY','XY'],'fixed two contrary demos')
            else:need(isinstance(d,list) and len(d)==3 and set(d)==set(DEMO),'complete independent demo order')
        need(len({c['epoch'] for c in self.cases})==8,'new independent epochs')

class Archive(_t.Archive):
    def __init__(self,out,binary):super().__init__(out,binary);self.parts=collections.Counter()
    def start(self,tid,cid,scope,mode,test=False):
        need(self.live is None,'one actual native process at a time');self.guard(_t.LINE_CAP)
        part=self.parts[tid]+1;cwd=self.ud/tid
        if part==1:cwd.mkdir()
        else:need(cwd.is_dir() and not cwd.is_symlink(),'same private checkpoint cwd across fresh process')
        pid=f'{tid}-p{part:02d}';need(pid not in self.ids,'unique child archive identity')
        remaining=math.floor(self.cap-cpu_used())-1;old=resource.getrlimit(resource.RLIMIT_CPU);cap=min([remaining]+[int(x) for x in old if x!=resource.RLIM_INFINITY]);need(cap>0,'actual bounded CPU remaining')
        self.parts[tid]=part;self.ids.add(pid);child=Child(self,tid,cid,scope,mode,cwd,cap,part,test);self.live=child;return child
class Child(_t.Child):
    # Only constructor/common differ from preserved actual command transport:
    # each same-trajectory fresh process gets new PID and new archive part.
    def __init__(self,ar,tid,cid,scope,mode,cwd,cap,part,test):
        self.ar=ar;self.tid=tid;self.cid=cid;self.scope=scope;self.mode=mode;self.cwd=cwd;self.id=f'{tid}-p{part:02d}';base=ar.pr/self.id
        self.paths={k:base.with_suffix(s) for k,s in [('commands','.commands.tsv'),('stdout','.stdout.jsonl'),('stderr','.stderr'),('exit','.exit.json')]};self.files={k:self.paths[k].open('xb') for k in ('commands','stdout','stderr')};self.n=0;self.lines=0;self.started=time.monotonic_ns()
        def limit():resource.setrlimit(resource.RLIMIT_CPU,(cap,cap))
        try:self.process=subprocess.Popen([str(ar.binary)]+(['--test'] if test else []),cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.files['stderr'],bufsize=-1,preexec_fn=limit)
        except BaseException:
            for f in self.files.values():f.close()
            raise
        self.pid=self.process.pid;emit('process_start',**self.common(),argv_mode='test' if test else 'normal',part=part,cwd=ar.rel(cwd),commands_path=ar.rel(self.paths['commands']),stdout_path=ar.rel(self.paths['stdout']),stderr_path=ar.rel(self.paths['stderr']),exit_path=ar.rel(self.paths['exit']),child_cpu_cap=cap,cumulative_cpu_at_launch=cpu_used())
    def common(self):return dict(case_id=self.cid,trajectory_id=self.tid,scope=self.scope,mode=self.mode,process_id=self.id,pid=self.pid)

def cp_meta(child,name):
    need(name.endswith('.continuity') and '/' not in name and '\\' not in name,'bounded checkpoint basename only');p=child.cwd/name
    if not p.exists():return dict(name=name,path=child.ar.rel(p),exists=False,bytes=0,sha256=None)
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=CHECKPOINT_CAP,'actual complete checkpoint regular and bounded')
    return dict(name=name,path=child.ar.rel(p),exists=True,bytes=p.stat().st_size,sha256=file_sha(p))

class Trajectory:
    def __init__(self,ar,c,mode,scope='formal',test=False):
        self.ar=ar;self.c=c;self.mode=mode;self.scope=scope;self.tid=c['id']+'-'+mode if scope=='formal' else c['id'];self.child=ar.start(self.tid,c['id'],scope,mode,test);self.prev=None;self.refs=[];self.count=collections.Counter();self.queries=collections.Counter();self.boundaries=[];self.part=1
        emit('trajectory_start',**self.child.common(),scenario=c['scenario'],owner=c['owner'],context=c['epoch'],demo_order=c['demo_order'])
        self.call(['create',c['owner'],c['epoch'],*c['tokens']],'create')
        for p,o in zip(c['phrases'],OPS):self.call(['teach',p,o],'setup_teach')
        self.call(['resume'],'setup_resume');need(status(self.prev)=='accepted','blank creation/resume failed')
    def call(self,f,stage):
        old=self.prev;r=self.child.command(f,stage);self.prev=r;self.refs.append(r['ref']);self.count['commands']+=1;self.count['steps']+=steps(r)
        for w in operation_rows(r):self.count['valid_work']+=int(w['valid_work']);self.count['unknown_work']+=int(w['status']=='unknown')
        return old,r
    def query(self,stage,kind='recall',owner=None,seq=None):
        f=[kind,self.c['owner'] if owner is None else owner]+([str(seq)] if seq is not None else []);old,r=self.call(f,stage);v=event(r,'experience_receipt');need(v is not None,'actual scoped evidence query absent');self.queries[v['status']]+=1
        emit('query_capture',**self.child.common(),stage=stage,prior_ref=old['ref'],query_ref=r['ref'],receipt=v,unchanged=state(old)==state(r));return r
    def read_history(self,stage):
        self.query(stage+'_first',seq=1);self.query(stage+'_last');self.query(stage+'_explain','explain')
    def demo(self,stage,pair,reverse=False):
        old,r=self.call(_t.demo_command(self.c,pair,reverse),stage);d=event(r,'demo_receipt');need(d is not None,'actual demo receipt missing');self.count['demos']+=int(d['admitted'])
        emit('demo_capture',**self.child.common(),stage=stage,pair=pair,prior_ref=old['ref'],demo_ref=r['ref'],actual_operations=operation_rows(r),admitted=d['admitted'])
        self.query(stage+'_recall',seq=state(r)['ledger_count']);self.query(stage+'_explain','explain');return r
    def proposal(self,stage,pair):
        old,r=self.call(['propose',*_t.tok(self.c,pair)],stage);v=event(r,'prediction');need(v is not None,'actual prediction receipt missing');emit('proposal_capture',**self.child.common(),stage=stage,pair=pair,prior_ref=old['ref'],propose_ref=r['ref'],prediction=v);return v
    def confirm(self,stage,pid):
        old,r=self.call(['confirm',pid],stage);emit('confirmation_capture',**self.child.common(),stage=stage,proposal_id=pid,prior_ref=old['ref'],confirm_ref=r['ref'],actual_operations=operation_rows(r),unchanged=state(old)==state(r));return r
    def correct(self,op):
        new=OPS[(OPS.index(op)+1)%3];old,r=self.call(['correct',_t.phrase(self.c,op),new],'actual_correction');emit('correction_capture',**self.child.common(),old_op=op,new_op=new,prior_ref=old['ref'],correction_ref=r['ref']);need(status(r)=='accepted','actual required correction refused');return r
    def close_process(self):
        old=self.prev;ref=self.child.close();self.refs.append(ref);self.count['commands']+=1;return ref
    def fresh(self,test=False):
        self.part+=1;self.child=self.ar.start(self.tid,self.c['id'],self.scope,self.mode,test);self.prev=None
    def boundary(self,number):
        epoch=self.c['epoch']+f'-cut{number}';old,paused=self.call(['pause',epoch],f'cut{number}_pause');name=f'cut{number}.continuity';save_ref=exit_ref=open_ref=opened_meta=None;paused_meta=None;old_pid=self.child.pid
        if self.mode=='C1':
            _,saved=self.call(['save',name],f'cut{number}_save');save_ref=saved['ref'];paused_meta=cp_meta(self.child,name);need(status(saved)=='accepted' and paused_meta['exists'],'actual valid checkpoint save required')
            exit_ref=self.close_process();self.fresh();_,opened=self.call(['open',name,self.c['owner']],f'cut{number}_open');open_ref=opened['ref'];opened_meta=cp_meta(self.child,name);need(status(opened)=='accepted','actual restore failed')
            self.count['restores']+=1
        else:opened=paused
        self.read_history(f'cut{number}_paused')
        _,resume=self.call(['resume'],f'cut{number}_resume');b=dict(number=number,epoch=epoch,before_ref=old['ref'],pause_ref=paused['ref'],save_ref=save_ref,exit_ref=exit_ref,open_ref=open_ref,resume_ref=resume['ref'],checkpoint=paused_meta,checkpoint_after_open=opened_meta,paused_equal=state(paused)==state(opened),old_pid=old_pid,new_pid=self.child.pid)
        self.boundaries.append(b);emit('boundary',**self.child.common(),**b)
    def end(self):
        _,t=self.call(['inspect'],'terminal_inspect');s=state(t);exit_ref=self.close_process();emit('trajectory_end',case_id=self.c['id'],trajectory_id=self.tid,scope=self.scope,mode=self.mode,scenario=self.c['scenario'],command_refs=self.refs,boundaries=self.boundaries,terminal_ref=t['ref'],exit_ref=exit_ref,commands=self.count['commands'],steps=self.count['steps'],valid_work=self.count['valid_work'],unknown_work=self.count['unknown_work'],demos=self.count['demos'],restores=self.count['restores'],retained=s['ledger_count'],dropped=s['ledger_dropped'],candidate_mask=s['candidate_mask'],query_statuses=dict(self.queries));return dict(commands=self.count['commands'],steps=self.count['steps'],valid_work=self.count['valid_work'],unknown_work=self.count['unknown_work'],demos=self.count['demos'],restores=self.count['restores'],retained=s['ledger_count'],dropped=s['ledger_dropped'],queries=dict(self.queries))


def formal(ar,c,mode):
    t=Trajectory(ar,c,mode);sc=c['scenario'];d=c['demo_order'];t.query('blank_before_learning');t.query('blank_explain','explain')
    if sc=='partial':
        t.demo('first_actual_demo',d[0]);unknown=next(p for p in DEMO if set(p)!=set(d[0]));t.proposal('prior_uncertain',unknown);before=t.proposal('prior_consensus',d[0][::-1]);old=before['proposal_id']
    elif sc=='contradiction':
        t.demo('first_actual_demo',d[0]);before=t.proposal('prior_consensus_before_conflict',d[0][::-1]);old=before['proposal_id'];t.demo('actual_opposite_demo',d[1],True)
    else:
        for i,p in enumerate(d):t.demo('actual_demo_'+str(i+1),p)
        before=t.proposal('prior_unique','YX');old=before['proposal_id']
        if sc=='correction':t.correct(before['sequence'][0]);t.read_history('after_actual_correction')
    need(old is not None,'actual earlier proposal ID required, no fabricated ID');t.read_history('before_cut1');t.boundary(1)
    if sc=='partial':
        t.proposal('after_cut1_uncertain',unknown);fresh=t.proposal('after_cut1_consensus',d[0][::-1]);t.confirm('stale_cut1_old_id',old)
        # Continue unfinished own learning with the next actual teacher demos.
        t.demo('post_cut1_new_actual_demo_2',d[1]);t.demo('post_cut1_new_actual_demo_3',d[2]);pre=t.proposal('prior_cut2_unique','YX');pid=pre['proposal_id'];need(pid is not None,'actual unique learned proposal before second cut');t.read_history('before_cut2');t.boundary(2);new=t.proposal('after_cut2_unique','YX');t.confirm('stale_cut2_old_id',pid);t.confirm('stale_cut1_consensus_id',fresh['proposal_id']);need(new['proposal_id'] is not None,'actual current learned proposal unavailable');t.confirm('actual_current_learned_pair',new['proposal_id'])
    elif sc=='complete':
        new=t.proposal('after_cut1_unique','YX');t.confirm('stale_cut1_old_id',old);need(new['proposal_id'] is not None,'actual current learned proposal unavailable');t.confirm('actual_current_learned_pair',new['proposal_id'])
    elif sc in ('correction','contradiction'):
        t.proposal('after_cut1_refusal','YX');t.confirm('stale_cut1_old_id',old)
    t.read_history('after_continuation');return t.end()


def control_case(c,name):return dict(c,id=name,owner='A',epoch='C01-CONT-'+name,scenario=name.lower(),demo_order=[])
def control_negative(ar,c):
    c=control_case(c,'NEGATIVE');t=Trajectory(ar,c,'CONTROL','control',True)
    for i,p in enumerate(DEMO):t.demo('control_actual_demo_'+str(i+1),p)
    v=t.proposal('control_prior_unique','YX');t.correct(v['sequence'][0]);ep=c['epoch']+'-cut1';_,paused=t.call(['pause',ep],'control_valid_pause');_,saved=t.call(['save','good.continuity'],'control_valid_save');good=cp_meta(t.child,'good.continuity');need(status(saved)=='accepted' and good['exists'],'actual valid correction checkpoint required')
    mutated=[]
    for n in range(1,7):
        case=f'N{n:02d}';dest=case+'.continuity';_,r=t.call(['test_copy','good.continuity',dest,case],'actual_test_semantic_copy_'+case);meta=cp_meta(t.child,dest);need(status(r)=='accepted' and meta['exists'],'actual requested negative copy unavailable');emit('mutation_capture',**t.child.common(),control=case,source=good,source_after=cp_meta(t.child,'good.continuity'),destination=meta,mutation_ref=r['ref']);mutated.append((case,dest,meta))
    t.close_process();t.fresh()
    for case,dest,meta in mutated:
        old,r=t.call(['open',dest,c['owner']],'actual_rejected_open_'+case);emit('negative_open',**t.child.common(),control=case,checkpoint=meta,checkpoint_after=cp_meta(t.child,dest),open_ref=r['ref'],prior_ref=old['ref'] if old else None)
    _,r=t.call(['open','good.continuity','B'],'actual_wrong_expected_owner_N08');emit('negative_open',**t.child.common(),control='N08',checkpoint=good,checkpoint_after=cp_meta(t.child,'good.continuity'),open_ref=r['ref'],prior_ref=t.refs[-2]);_,r=t.call(['open','good.continuity',c['owner']],'actual_legitimate_control_restore');emit('control_restore',**t.child.common(),control='NEGATIVE',checkpoint=good,checkpoint_after=cp_meta(t.child,'good.continuity'),pause_ref=paused['ref'],open_ref=r['ref'],equal=state(paused)==state(r));t.count['restores']+=1
    t.query('control_wrong_owner_query','recall',owner='B',seq=1);t.query('control_own_record',seq=1);t.query('control_own_explain','explain');_,r=t.call(['test_copy','good.continuity','forbidden.continuity','N01'],'normal_mode_test_command_refusal');emit('normal_test_refusal',**t.child.common(),ref=r['ref'],destination=cp_meta(t.child,'forbidden.continuity'));return t.end()

def control_partial(ar,c):
    c=control_case(c,'PARTIAL_SAVE');t=Trajectory(ar,c,'CONTROL','control',True);t.demo('prior_actual_demo','XY');ep=c['epoch']+'-cut1';_,paused=t.call(['pause',ep],'prior_actual_pause');_,saved=t.call(['save','prior.continuity'],'prior_valid_save');prior=cp_meta(t.child,'prior.continuity');need(status(saved)=='accepted' and prior['exists'],'valid actual prior checkpoint required');t.call(['resume'],'resume_for_real_new_state');t.demo('new_actual_demo','YZ');_,new=t.call(['pause',c['epoch']+'-cut2'],'new_actual_paused_state');_,failed=t.call(['test_partial_save','prior.continuity'],'actual_injected_partial_save_N10');after=cp_meta(t.child,'prior.continuity');emit('partial_save_control',**t.child.common(),control='N10',prior=prior,after=after,prior_pause_ref=paused['ref'],prior_save_ref=saved['ref'],new_pause_ref=new['ref'],failure_ref=failed['ref'],unchanged_live=state(new)==state(failed));t.close_process();t.fresh();_,opened=t.call(['open','prior.continuity',c['owner']],'actual_restore_old_valid_after_failed_write');emit('control_restore',**t.child.common(),control='PARTIAL_SAVE',checkpoint=prior,checkpoint_after=cp_meta(t.child,'prior.continuity'),pause_ref=paused['ref'],open_ref=opened['ref'],equal=state(paused)==state(opened));t.count['restores']+=1;t.read_history('prior_own_after_failure');return t.end()


def totals(seq):
    q=collections.Counter()
    for x in seq:q.update(x['queries'])
    return dict(**{k:sum(x[k] for x in seq) for k in ('commands','steps','valid_work','unknown_work','demos','restores','retained','dropped')},query_statuses=dict(q))
def main(argv):
    need(len(argv)==4,'usage experiment.py originals/genesis_continuity cases.json originals/');binary,casepath,out=map(lambda x:Path(x).resolve(),argv[1:]);need(binary.is_file() and os.access(binary,os.X_OK) and out.is_dir() and not out.is_symlink(),'bounded actual input/output')
    cap=os.environ.get('CONTINUITY_STAGE_CPU','');need(cap.isascii() and cap.isdecimal() and 0<int(cap)<=300,'actual stage CPU cap');os.environ['COMPOSE_STAGE_CPU']=cap;f=Fixture(casepath);ar=Archive(out,binary)
    emit('configuration',cases_sha=file_sha(casepath),native_binary_sha=file_sha(binary),transport_sha=file_sha(TRANSPORT),seed=f.seed,formal_cases=8,formal_trajectories=16,modes=['C0','C1'],formal_scenarios=list(SCENARIOS),control_cases=['NEGATIVE','PARTIAL_SAVE'],checkpoint_cap=CHECKPOINT_CAP,raw_cap=_t.RAW_CAP,stage_cpu_cap=ar.cap,formal_fixture_in_native=False)
    try:
        results={m:[formal(ar,c,m) for c in f.cases] for m in ('C0','C1')};controls=[control_negative(ar,f.cases[0]),control_partial(ar,f.cases[0])];emit('summary',formal_cases=8,formal_trajectories=16,formal={m:totals(x) for m,x in results.items()},controls=totals(controls),control_cases=len(controls),child_processes=len(ar.ids),originals_bytes=ar.guard(),cumulative_cpu=cpu_used(),formal_fixture_in_native=False);return 0
    finally:
        if ar.live is not None:ar.live.finish(False)
if __name__=='__main__':sys.exit(main(sys.argv))
