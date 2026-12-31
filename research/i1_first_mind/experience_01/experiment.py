"""EXPERIENCE-01 external command transport, actual receipt references; no native teacher file."""
from pathlib import Path
import collections,importlib.util,json,os,sys

# Use the exact preserved COMPOSE transport, without invoking its experiment.
TRANSPORT=Path(__file__).resolve().parent.parent/'compose_01'/'experiment.py'
_spec=importlib.util.spec_from_file_location('compose_preserved_transport',TRANSPORT)
_transport=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_transport)
Archive=_transport.Archive
need,emit,file_sha,cpu_used=_transport.need,_transport.emit,_transport.file_sha,_transport.cpu_used
OPS,DEMO=_transport.OPS,_transport.DEMO
state,status,steps,event,operation_rows=_transport.state,_transport.status,_transport.steps,_transport.event,_transport.operation_rows
valid_token,valid_epoch,valid_phrase=_transport.valid_token,_transport.valid_epoch,_transport.valid_phrase
truth,tok,phrase,demo_command=_transport.truth,_transport.tok,_transport.phrase,_transport.demo_command
SCENARIOS=('unique','unique','partial','partial','ordered_history','ordered_history','contradiction','stale_correction')
CONTROLS=('BLANK','INCOMPLETE','FOREIGN','RETENTION')

class Fixture:
    def __init__(self,path):
        need(path.is_file() and not path.is_symlink() and path.stat().st_size<=1024*1024,'bounded admitted frozen case input required')
        obj=json.loads(path.read_text(encoding='utf8'))
        need(isinstance(obj,dict) and set(obj)=={'seed','cases'} and isinstance(obj['seed'],str) and len(obj['seed'])==64 and all(x in '0123456789abcdef' for x in obj['seed']),'one blind seed/case schema')
        self.seed=obj['seed'];self.cases=obj['cases'];need(isinstance(self.cases,list) and len(self.cases)==8,'exact eight fresh cases')
        for i,c in enumerate(self.cases):
            need(isinstance(c,dict) and set(c)=={'id','owner','epoch','tokens','phrases','mapping','direction','scenario','demo_order'} and c['id']==f'C{i+1:02d}' and c['scenario']==SCENARIOS[i] and c['owner'] in ('A','B','test') and valid_epoch(c['epoch']),'invalid case identity/scenario')
            need(isinstance(c['tokens'],list) and len(c['tokens'])==len(set(c['tokens']))==3 and all(valid_token(x) for x in c['tokens']) and isinstance(c['phrases'],list) and len(c['phrases'])==len(set(c['phrases']))==3 and all(valid_phrase(x) for x in c['phrases']) and not(set(c['phrases'])&set(c['tokens'])) and isinstance(c['mapping'],list) and len(c['mapping'])==3 and set(c['mapping'])==set(OPS) and c['direction'] in ('forward','reverse'),'invalid actual teacher source grammar')
            d=c['demo_order'];need(isinstance(d,list),'demonstration order required')
            if c['scenario']=='partial':need(len(d)==1 and d[0] in DEMO,'one actual partial-source demonstration')
            elif c['scenario']=='contradiction':need(d==['XY','XY'],'actual opposite-order contradiction control')
            else:need(len(d)==3 and set(d)==set(DEMO),'exact full demo permutation')
        need(len({c['epoch'] for c in self.cases})==8,'independent owner epochs')
        a,b=self.cases[4:6];need(all(a[k]==b[k] for k in ('tokens','mapping','direction')) and a['demo_order'][0]!=b['demo_order'][0] and a['demo_order']!=b['demo_order'],'paired own histories, same final law, distinct chronological source')

class Session:
    def __init__(self,ar,c,scope):
        self.c=c;self.child=ar.start(c['id'],scope);self.scope=scope;self.prev=None
        self.refs={k:[] for k in ('setup','demo','query','native_work','proposal','correction','confirmation')};self.commands=[];self.counts=collections.Counter();self.reads=collections.Counter()
        emit('case_start',case_id=c['id'],scope=scope,scenario=c['scenario'],owner=c['owner'],context=c['epoch'],demo_order=c['demo_order'])
        self.call(['create',c['owner'],c['epoch'],*c['tokens']],'fresh_independent_owner','setup')
        for p,o in zip(c['phrases'],OPS):self.call(['teach',p,o],'actual_explicit_own_primitive_mapping','setup')
        self.call(['resume'],'explicit_native_enable','setup')
        need(all(status(x)=='accepted' and steps(x)==0 for x in self.commands),'actual native setup failed')
    def common(self):return self.child.common()
    def call(self,f,purpose,category=None):
        old=self.prev;r=self.child.command(f,purpose);self.commands.append(r);self.prev=r
        self.counts['commands']+=1;self.counts['steps']+=steps(r)
        for w in operation_rows(r):
            self.counts['valid']+=int(w['valid_work']);self.counts['unknown']+=int(w['status']=='unknown')
        if category:self.refs[category].append(r['ref'])
        return old,r
    def ledger(self):return state(self.prev)['ledger_count']
    def query(self,stage,kind='recall',owner=None,sequence=None,invalid_sequence=None):
        own=self.c['owner'] if owner is None else owner
        f=[kind,own]
        if sequence is not None:f.append(str(sequence))
        if invalid_sequence is not None:f.append(invalid_sequence)
        old,r=self.call(f,stage,'query');v=event(r,'experience_receipt');need(v is not None,'actual structured experience query receipt absent')
        unchanged=state(old)==state(r);self.reads[v['status']]+=1
        emit('query_capture',**self.common(),stage=stage,query=kind.upper(),requested_owner=own,requested_sequence=sequence,invalid_sequence=invalid_sequence,receipt=v,unchanged_state=unchanged,prior_ref=old['ref'],query_ref=r['ref'])
        return r
    def b0(self,stage,op):
        # Obtain actual current exact native mapping. A correction may lawfully
        # remove an operation's binding; this is not a fake native attempt.
        current=[b['phrase'] for b in state(self.prev)['bindings'] if b['op']==op]
        if not current:
            emit('native_work_unavailable',**self.common(),stage=stage,requested_op=op,reason='no_current_exact_binding',prior_ref=self.prev['ref']);self.counts['native_work_unavailable']+=1;return None
        old,r=self.call(['work',current[0]],stage,'native_work')
        emit('native_work_capture',**self.common(),stage=stage,requested_op=op,actual_operations=operation_rows(r),ledger_before=state(old)['ledger_count'],ledger_after=state(r)['ledger_count'],prior_ref=old['ref'],work_ref=r['ref']);return r
    def b0_pair(self,stage):
        for op in ('RECALL','EXPLAIN'):self.b0(stage,op)
    def demo(self,stage,pair,reverse=False,partial=False):
        f=demo_command(self.c,pair,reverse)
        if partial:f=['demo_partial',*f[1:4]]
        old,r=self.call(f,stage,'demo');v=event(r,'demo_receipt');rows=operation_rows(r)
        emit('demo_capture',**self.common(),stage=stage,pair=pair,token_pair=tok(self.c,pair),actual_sequence=[w['op'] for w in rows],actual_operations=rows,complete=bool(v and v['complete']),admitted=bool(v and v['admitted']),ledger_before=state(old)['ledger_count'],ledger_after=state(r)['ledger_count'],prior_ref=old['ref'],demo_ref=r['ref'])
        if v and v['admitted']:self.counts['admitted_demos']+=1
        return r
    def proposal(self,stage,pair):
        old,r=self.call(['propose',*tok(self.c,pair)],stage,'proposal');v=event(r,'prediction');need(v is not None,'actual finite proposal receipt absent')
        emit('proposal_capture',**self.common(),stage=stage,pair=pair,prediction=v,prior_ref=old['ref'],propose_ref=r['ref']);return r,v
    def correction(self,stage,op,new):
        old,r=self.call(['correct',phrase(self.c,op),new],stage,'correction')
        emit('correction_capture',**self.common(),stage=stage,old_op=op,new_op=new,ledger_before=state(old)['ledger_count'],ledger_after=state(r)['ledger_count'],prior_ref=old['ref'],correction_ref=r['ref']);return r
    def stale(self,proposal):
        old,r=self.call(['confirm',proposal],'actual_stale_confirmation','confirmation')
        emit('stale_confirmation',**self.common(),proposal_id=proposal,unchanged_state=state(old)==state(r),prior_ref=old['ref'],confirm_ref=r['ref']);return r
    def repeated(self,stage):
        for kind in ('recall','explain'):
            self.query(stage,kind);self.query(stage+'_repeat',kind)
    def finish(self):
        _,t=self.call(['inspect'],'actual_final_owner_inspection');s=state(t);exit_ref=self.child.close();self.counts['commands']+=1
        emit('case_end',case_id=self.c['id'],scope=self.scope,scenario=self.c['scenario'],setup_refs=self.refs['setup'],demo_refs=self.refs['demo'],query_refs=self.refs['query'],native_work_refs=self.refs['native_work'],proposal_refs=self.refs['proposal'],correction_refs=self.refs['correction'],confirmation_refs=self.refs['confirmation'],terminal_ref=t['ref'],exit_ref=exit_ref,retained=s['ledger_count'],dropped=s['ledger_dropped'],candidate_mask=s['candidate_mask'],candidate_count=s['candidate_count'],generation=s['generation'],ledger_invalidated=s['ledger_invalidated'],steps=self.counts['steps'],valid_work=self.counts['valid'],unknown_work=self.counts['unknown'],admitted_demos=self.counts['admitted_demos'],commands=self.counts['commands'],query_statuses=dict(self.reads))
        return dict(commands=self.counts['commands'],steps=self.counts['steps'],valid_work=self.counts['valid'],unknown_work=self.counts['unknown'],retained=s['ledger_count'],dropped=s['ledger_dropped'],admitted_demos=self.counts['admitted_demos'],query_count=sum(self.reads.values()),native_work_unavailable=self.counts['native_work_unavailable'],queries=dict(self.reads))


def run_formal(ar,c):
    s=Session(ar,c,'formal');s.b0_pair('before_learning_native_B0');s.query('blank_learning_memory');s.query('blank_learning_reason','explain')
    for i,p in enumerate(c['demo_order']):
        old=s.ledger();s.demo('actual_demo_'+str(i+1),p,reverse=(c['scenario']=='contradiction' and i==1))
        # Use only actual observed newly retained record count as handle.
        # Never create a guessed or backfilled historical record.
        now=s.ledger()
        if now>old:s.query('after_demo_record_'+str(i+1),sequence=now)
        else:s.query('after_demo_missing_record_'+str(i+1),sequence=old+1)
        s.query('after_demo_explain_'+str(i+1),'explain')
    if c['scenario']=='partial':
        p=c['demo_order'][0];other=next(x for x in DEMO if set(x)!=set(p));s.proposal('partial_other_set',other);s.proposal('partial_consensus_reversal',p[::-1])
    elif c['scenario']=='contradiction':s.proposal('contradictory_current_proposal','XZ')
    s.b0_pair('after_learning_native_B0');s.repeated('after_learning');s.query('historical_first',sequence=1)
    if c['scenario']=='stale_correction':
        _,v=s.proposal('before_correction_frozen_proposal','YX');pid=v['proposal_id'];need(pid is not None,'actual stale test requires a definite pre-correction proposal')
        op=v['sequence'][0];new=OPS[(OPS.index(op)+1)%len(OPS)]
        s.correction('actual_explicit_correction',op,new);s.query('correction_record',sequence=s.ledger());s.query('history_after_correction',sequence=1);s.repeated('after_correction');s.stale(pid);s.proposal('after_correction_current_attempt','YX');s.b0_pair('after_correction_native_B0')
    return s.finish()


def control_case(c,name):return dict(c,id=name,owner='A',epoch='C01-EXP-CTL-'+name,scenario=name.lower(),demo_order=[])
def run_controls(ar,source):
    res=[]
    s=Session(ar,control_case(source,'BLANK'),'control');s.repeated('blank');s.query('missing_legal_record',sequence=8);s.b0_pair('blank_native_B0');s.repeated('blank_after_native_reads');res.append(s.finish())
    s=Session(ar,control_case(source,'INCOMPLETE'),'control');s.query('incomplete_before',sequence=1);s.demo('actual_incomplete_demo','XY',partial=True);s.query('incomplete_missing',sequence=1);s.repeated('incomplete_after');res.append(s.finish())
    s=Session(ar,control_case(source,'FOREIGN'),'control');s.demo('foreign_control_own_actual_demo','XY');s.query('own_known_record',sequence=1);s.query('foreign_owner_record',owner='B',sequence=1);s.query('foreign_owner_explain','explain',owner='B');s.query('missing_legal_record',sequence=8);s.query('invalid_nonsequence_no_log_lookup',invalid_sequence='external-log.txt');s.repeated('own_after_foreign');res.append(s.finish())
    s=Session(ar,control_case(source,'RETENTION'),'control')
    for i in range(8):s.demo('actual_bounded_retention_'+str(i+1),'XY')
    s.query('first_before_full_refusal',sequence=1);s.query('last_before_full_refusal',sequence=8);s.demo('ninth_refused_before_activity','XY');s.query('first_still_retained',sequence=1);s.query('last_still_retained',sequence=8);s.repeated('bounded_retention');res.append(s.finish())
    return res


def totals(results):
    k=('commands','steps','valid_work','unknown_work','retained','dropped','admitted_demos','query_count','native_work_unavailable')
    q=collections.Counter()
    for r in results:q.update(r['queries'])
    return dict(**{x:sum(r[x] for r in results) for x in k},query_statuses=dict(q))
def main(argv):
    need(len(argv)==4,'usage: experiment.py originals/genesis_experience cases.json originals/')
    binary,casepath,out=map(lambda x:Path(x).resolve(),argv[1:]);need(binary.is_file() and os.access(binary,os.X_OK) and out.is_dir() and not out.is_symlink(),'actual executable/output directory required')
    cap=os.environ.get('EXPERIENCE_STAGE_CPU',os.environ.get('COMPOSE_STAGE_CPU',''));need(cap.isascii() and cap.isdecimal() and 0<int(cap)<=300,'bounded existing stage CPU cap required');os.environ['COMPOSE_STAGE_CPU']=cap
    f=Fixture(casepath);ar=Archive(out,binary)
    emit('configuration',cases_sha=file_sha(casepath),native_binary_sha=file_sha(binary),transport_sha=file_sha(TRANSPORT),seed=f.seed,formal_cases=8,formal_scenarios=list(SCENARIOS),control_cases=list(CONTROLS),max_actual_slots=24,max_actual_arrivals=48,ledger_capacity=8,raw_cap=_transport.RAW_CAP,stage_cpu_cap=ar.cap,formal_fixture_in_native=False)
    try:
        result=[run_formal(ar,c) for c in f.cases];controls=run_controls(ar,f.cases[0]);emit('summary',formal_cases=len(result),control_cases=len(controls),formal=totals(result),controls=totals(controls),child_processes=len(ar.ids),originals_bytes=ar.guard(),cumulative_cpu=cpu_used(),formal_fixture_in_native=False)
        return 0
    finally:
        if ar.live is not None:ar.live.finish(False)
if __name__=='__main__':sys.exit(main(sys.argv))
