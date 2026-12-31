"""RELEARN-01 actual native external operation transport; no hidden native teacher file."""
from pathlib import Path
import collections,importlib.util,json,os,sys
TRANSPORT=Path(__file__).resolve().parent.parent/'continuity_01'/'experiment.py'
_spec=importlib.util.spec_from_file_location('continuity_preserved_transport',TRANSPORT)
_t=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_t)
Archive=_t.Archive;need,emit,file_sha,cpu_used=_t.need,_t.emit,_t.file_sha,_t.cpu_used
state,status,steps,event,operation_rows=_t.state,_t.status,_t.steps,_t.event,_t.operation_rows
OPS,DEMO=_t.OPS,_t.DEMO;legacy=_t._t
SC=('mapping_change','mapping_change','direction_change','direction_change','partial_new','partial_new','contradictory_new','contradictory_new')
PRECUT={'C01','C03','C05','C07'};CHECKPOINT_CAP=256*1024

def order(m,d,p):
    seq=[m['XYZ'.index(x)] for x in p];return seq if d=='forward' else seq[::-1]
class Fixture:
    def __init__(self,p):
        need(p.is_file() and not p.is_symlink() and p.stat().st_size<=1024*1024,'bounded admitted fixture');f=json.loads(p.read_text(encoding='utf8'));need(isinstance(f,dict) and set(f)=={'seed','cases'} and isinstance(f['seed'],str) and len(f['seed'])==64 and all(x in '0123456789abcdef' for x in f['seed']),'one fixed blind seed');self.seed=f['seed'];self.cases=f['cases'];need(isinstance(self.cases,list) and len(self.cases)==8,'exact eight formal new owners')
        for i,c in enumerate(self.cases):
            need(set(c)=={'id','owner','epoch','tokens','phrases','scenario','old_mapping','old_direction','new_mapping','new_direction','swap_ops','old_demo_order','new_demo_order','held_pair'} and c['id']==f'C{i+1:02d}' and c['scenario']==SC[i] and c['owner'] in ('A','B','test') and legacy.valid_epoch(c['epoch']) and len(c['epoch'])<=48,'formal identity/scenario')
            t,p=c['tokens'],c['phrases'];need(isinstance(t,list) and len(t)==len(set(t))==3 and all(legacy.valid_token(x) for x in t) and isinstance(p,list) and len(p)==len(set(p))==3 and all(legacy.valid_phrase(x) for x in p) and not(set(t)&set(p)),'actual independent native input grammar')
            for prefix in ('old','new'):need(isinstance(c[prefix+'_mapping'],list) and len(c[prefix+'_mapping'])==3 and set(c[prefix+'_mapping'])==set(OPS) and c[prefix+'_direction'] in ('forward','reverse'),'actual finite family')
            swap=c['swap_ops'];old=c['old_demo_order'];new=c['new_demo_order'];h=c['held_pair'];need(isinstance(swap,list) and len(swap)==len(set(swap))==2 and set(swap)<=set(OPS) and isinstance(old,list) and len(old)==len(set(old))==2 and set(old)<=set(DEMO) and h in ('YX','ZY','ZX'),'lawful correction swap/old acquisition/held expression')
            sc=c['scenario']
            if sc in ('mapping_change','direction_change'):
                need(isinstance(new,list) and len(new)==len(set(new))==2 and set(new)<=set(DEMO) and order(c['old_mapping'],c['old_direction'],h)!=order(c['new_mapping'],c['new_direction'],h),'actual divergent unseen held sequence')
                need((c['old_mapping']!=c['new_mapping'] and c['old_direction']==c['new_direction']) if sc=='mapping_change' else (c['old_mapping']==c['new_mapping'] and c['old_direction']!=c['new_direction']),'exact intended scenario')
            elif sc=='partial_new':need(isinstance(new,list) and len(new)==1 and new[0] in DEMO and set(h)!=set(new[0]),'actual partial ambiguity held different token set')
            else:need(isinstance(new,list) and len(new)==2 and new[0]==new[1] and new[0] in DEMO,'same pair actual opposite new demo')
        need(len({x['epoch'] for x in self.cases})==8 and len({t for c in self.cases for t in c['tokens']})==24 and all((c['old_mapping'],c['old_direction'])!=(c['new_mapping'],c['new_direction']) for c in self.cases),'fresh independent epochs/tokens and changed rule family')

def meta(child,name):
    need(name.endswith('.relearn') and '/' not in name and '\\' not in name,'bounded explicit research filename');p=child.cwd/name
    if not p.exists():return dict(name=name,path=child.ar.rel(p),exists=False,bytes=0,sha256=None)
    need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=CHECKPOINT_CAP,'actual complete bounded research snapshot');return dict(name=name,path=child.ar.rel(p),exists=True,bytes=p.stat().st_size,sha256=file_sha(p))
class Session:
    def __init__(self,ar,c,scope='formal',test=False):
        self.ar=ar;self.c=c;self.scope=scope;self.mode='R' if scope=='formal' else 'CONTROL';self.tid=c['id'];self.child=ar.start(self.tid,self.tid,scope,self.mode,test);self.prev=None;self.refs=[];self.count=collections.Counter();self.queries=collections.Counter();self.boundaries=[]
        emit('case_start',**self.child.common(),scenario=c['scenario'],owner=c['owner'],context=c['epoch'])
        self.call(['create',c['owner'],c['epoch'],*c['tokens']],'actual_new_owner')
        for p,o in zip(c['phrases'],OPS):self.call(['teach',p,o],'explicit_native_primitive_teach')
        self.call(['resume'],'explicit_resume');need(status(self.prev)=='accepted','actual native setup')
    def call(self,f,stage):
        old=self.prev;r=self.child.command(f,stage);self.prev=r;self.refs.append(r['ref']);self.count['commands']+=1;self.count['steps']+=steps(r)
        for w in operation_rows(r):self.count['valid_work']+=int(w['valid_work']);self.count['unknown_work']+=int(w['status']=='unknown')
        return old,r
    def query(self,stage,kind='recall',seq=None,owner=None):
        f=[kind,self.c['owner'] if owner is None else owner]+([str(seq)] if seq is not None else []);old,r=self.call(f,stage);v=event(r,'experience_receipt');need(v is not None,'actual scoped query absent');self.queries[v['status']]+=1;emit('query_capture',**self.child.common(),stage=stage,prior_ref=old['ref'],query_ref=r['ref'],receipt=v,unchanged=state(old)==state(r));return r
    def history(self,stage):
        self.query(stage+'_first',seq=1);self.query(stage+'_latest');self.query(stage+'_current','explain')
    def current_phrase(self,op):
        a=[b['phrase'] for b in state(self.prev)['bindings'] if b['op']==op];need(len(a)==1,'no unique actual current native op binding');return a[0]
    def demo(self,stage,pair,phase,reverse=False):
        actual=order(self.c[phase+'_mapping'],self.c[phase+'_direction'],pair)
        if reverse:actual=actual[::-1]
        f=['demo',*legacy.tok(self.c,pair),*[self.current_phrase(op) for op in actual]];old,r=self.call(f,stage);v=event(r,'demo_receipt');need(v is not None and v['complete'] and v['admitted'],'actual required complete own demo refused');self.count[phase+'_demos']+=1;emit('demo_capture',**self.child.common(),stage=stage,phase=phase,pair=pair,prior_ref=old['ref'],demo_ref=r['ref'],actual_operations=operation_rows(r));self.query(stage+'_actual_record',seq=state(r)['ledger_count']);self.query(stage+'_current','explain');return r
    def refuse_demo_scope(self):
        # Both actual exact phrases exist, but duplicate/missing full scope
        # is intentionally real between two accepted native corrections.
        p,q=self.c['swap_ops'];f=['demo',*legacy.tok(self.c,self.c['old_demo_order'][0]),legacy.phrase(self.c,p),legacy.phrase(self.c,q)];old,r=self.call(f,'incomplete_scope_demo_refusal');emit('scope_refusal',**self.child.common(),stage='demo',prior_ref=old['ref'],ref=r['ref'],unchanged=state(old)==state(r));old,r=self.call(['work',legacy.phrase(self.c,p)],'incomplete_scope_work_refusal');emit('scope_refusal',**self.child.common(),stage='work',prior_ref=old['ref'],ref=r['ref'],unchanged=state(old)==state(r))
    def propose(self,stage,pair):
        old,r=self.call(['propose',*legacy.tok(self.c,pair)],stage);v=event(r,'prediction');need(v is not None,'actual finite prediction receipt absent');emit('proposal_capture',**self.child.common(),stage=stage,pair=pair,prior_ref=old['ref'],propose_ref=r['ref'],prediction=v);return v
    def confirm(self,stage,pid):
        need(isinstance(pid,str) and pid,'actual earlier native proposal ID required');old,r=self.call(['confirm',pid],stage);emit('confirmation_capture',**self.child.common(),stage=stage,proposal_id=pid,prior_ref=old['ref'],confirm_ref=r['ref'],actual_operations=operation_rows(r),unchanged=state(old)==state(r));return r
    def correct(self,oldop,newop):
        # Exact original phrases are the actual native teacher's two
        # existing distinct bindings. No direct memory/structure edit.
        f=['correct',legacy.phrase(self.c,oldop),newop];old,r=self.call(f,'actual_native_correction_'+oldop);need(status(r)=='accepted','actual lawful correction required');emit('correction_capture',**self.child.common(),old_op=oldop,new_op=newop,prior_ref=old['ref'],correction_ref=r['ref']);return r
    def close(self):ref=self.child.close();self.refs.append(ref);self.count['commands']+=1;return ref
    def fresh(self,test=False):self.child=self.ar.start(self.tid,self.tid,self.scope,self.mode,test);self.prev=None
    def boundary(self,stage,epoch):
        name=stage+'.relearn';old,paused=self.call(['pause',epoch],stage+'_pause');_,saved=self.call(['save',name],stage+'_save');cp=meta(self.child,name);need(status(paused)==status(saved)=='accepted' and cp['exists'],'actual valid boundary save');oldpid=self.child.pid;ex=self.close();self.fresh();_,opened=self.call(['open',name,self.c['owner']],stage+'_open');need(status(opened)=='accepted','actual legitimate restore');self.count['restores']+=1;opened_cp=meta(self.child,name);self.history(stage+'_paused');_,resume=self.call(['resume'],stage+'_resume');x=dict(stage=stage,epoch=epoch,before_ref=old['ref'],pause_ref=paused['ref'],save_ref=saved['ref'],exit_ref=ex,open_ref=opened['ref'],resume_ref=resume['ref'],checkpoint=cp,checkpoint_after_open=opened_cp,old_pid=oldpid,new_pid=self.child.pid,paused_equal=state(paused)==state(opened));self.boundaries.append(x);emit('boundary',**self.child.common(),**x)
    def end(self):
        _,t=self.call(['inspect'],'final_inspect');s=state(t);ex=self.close();m=dict(commands=self.count['commands'],steps=self.count['steps'],valid_work=self.count['valid_work'],unknown_work=self.count['unknown_work'],old_demos=self.count['old_demos'],new_demos=self.count['new_demos'],restores=self.count['restores'],retained=s['ledger_count'],dropped=s['ledger_dropped'],query_statuses=dict(self.queries));emit('case_end',case_id=self.tid,scope=self.scope,mode=self.mode,scenario=self.c['scenario'],command_refs=self.refs,boundaries=self.boundaries,terminal_ref=t['ref'],exit_ref=ex,candidate_mask=s['candidate_mask'],current_stage=s['current_stage'],current_demo_count=s['current_demo_count'],historical_demo_count=s['historical_demo_count'],**m);return m

def old_and_swap(s):
    c=s.c;h=c['held_pair'];s.query('initial_blank_recall');s.query('initial_blank_explain','explain')
    for i,p in enumerate(c['old_demo_order']):s.demo('old_actual_demo_'+str(i+1),p,'old')
    old=s.propose('old_unique_held_proposal',h);pid=old['proposal_id'];need(pid is not None,'actual old uniquely learned proposal required');a,b=c['swap_ops'];s.correct(a,b);s.history('after_first_correction');s.refuse_demo_scope();s.propose('incomplete_scope_proposal_refusal',h);s.confirm('old_id_refusal_after_first_correction',pid);s.correct(b,a);s.history('same_scope_restored_but_no_evidence');s.propose('no_reauthorized_old_evidence',h);s.confirm('old_id_refusal_after_second_correction',pid);return pid

def formal(ar,c):
    s=Session(ar,c);old=old_and_swap(s);h=c['held_pair'];sc=c['scenario']
    if c['id'] in PRECUT:s.boundary('pre_new',c['epoch']+'-cut1');s.propose('invalidated_after_true_restore',h);s.confirm('old_id_refusal_after_invalidated_restore',old)
    for i,p in enumerate(c['new_demo_order']):
        s.demo('new_actual_demo_'+str(i+1),p,'new',reverse=(sc=='contradictory_new' and i==1))
        if i==0:
            # Both genuinely uncertain different-set and pair-consensus
            # diagnostics are read out; neither grants execution authority.
            other=next(q for q in DEMO if set(q)!=set(p));s.propose('partial_current_other_set',other);s.propose('partial_consensus_no_authority',p[::-1])
    if sc in ('mapping_change','direction_change'):
        pre=s.propose('new_unique_before_restart',h);pid=pre['proposal_id'];need(pid is not None,'actual new unique authority required');s.history('before_reacquired_restart');s.boundary('new_unique',c['epoch']+'-cut2');cur=s.propose('new_unique_after_restart',h);s.confirm('old_pre_correction_id_refusal',old);s.confirm('stale_new_pre_restart_id_refusal',pid);need(cur['proposal_id'] is not None,'actual restored new authority required');s.confirm('actual_reacquired_held_confirmation',cur['proposal_id']);s.confirm('duplicate_current_confirmation_refusal',cur['proposal_id'])
    else:s.propose('honest_current_refusal',h);s.confirm('old_id_refusal_after_new_evidence',old)
    s.history('final_current_and_old_history');return s.end()

def ctrl(c,name):return dict(c,id=name,owner='A',epoch='C01-RELEARN-'+name,scenario=name.lower())
def foreign(ar,c):
    s=Session(ar,ctrl(c,'FOREIGN'),'control');old=old_and_swap(s);ep=s.c['epoch']+'-cut1';_,paused=s.call(['pause',ep],'foreign_actual_invalidated_pause');_,saved=s.call(['save','foreign.relearn'],'foreign_actual_valid_save');cp=meta(s.child,'foreign.relearn');need(status(saved)=='accepted' and cp['exists'],'actual own valid control checkpoint');s.close();s.fresh();_,wrong=s.call(['open','foreign.relearn','B'],'wrong_owner_open');emit('negative_open',**s.child.common(),checkpoint=cp,checkpoint_after=meta(s.child,'foreign.relearn'),open_ref=wrong['ref']);_,good=s.call(['open','foreign.relearn',s.c['owner']],'actual_valid_control_open');s.count['restores']+=1;emit('control_restore',**s.child.common(),control='FOREIGN',checkpoint=cp,checkpoint_after=meta(s.child,'foreign.relearn'),pause_ref=paused['ref'],open_ref=good['ref'],equal=state(paused)==state(good));_,r=s.call(['test_partial_save','foreign.relearn'],'normal_mode_test_control_refusal');emit('normal_test_refusal',**s.child.common(),ref=r['ref'],checkpoint=cp,checkpoint_after=meta(s.child,'foreign.relearn'));s.query('foreign_record_refusal',seq=1,owner='B');s.query('foreign_explanation_refusal','explain',owner='B');s.history('own_invalidated_history');s.call(['resume'],'control_resume');s.propose('invalidated_control_proposal',s.c['held_pair']);s.confirm('old_invalidated_control_id',old);return s.end()

def partial_save(ar,c):
    s=Session(ar,ctrl(c,'PARTIAL_SAVE'),'control',True);old_and_swap(s);ep=s.c['epoch']+'-cut1';_,prior_state=s.call(['pause',ep],'prior_invalidated_pause');_,saved=s.call(['save','prior.relearn'],'actual_prior_valid_save');cp=meta(s.child,'prior.relearn');need(status(saved)=='accepted' and cp['exists'],'actual valid prior save');s.call(['resume'],'resume_actual_new_learning');
    for i,p in enumerate(s.c['new_demo_order']):s.demo('actual_new_demo_before_failure_'+str(i+1),p,'new')
    pre=s.propose('actual_new_authority_before_failed_save',s.c['held_pair']);pid=pre['proposal_id'];need(pid is not None,'actual current new evidence unique for N10');_,new=s.call(['pause',s.c['epoch']+'-cut2'],'actual_new_paused_state');_,fail=s.call(['test_partial_save','prior.relearn'],'actual_failed_partial_write');after=meta(s.child,'prior.relearn');emit('partial_save_control',**s.child.common(),prior=cp,after=after,prior_pause_ref=prior_state['ref'],prior_save_ref=saved['ref'],new_pause_ref=new['ref'],failure_ref=fail['ref'],unchanged_live=state(new)==state(fail));s.close();s.fresh();_,op=s.call(['open','prior.relearn',s.c['owner']],'actual_prior_restore_after_failed_write');s.count['restores']+=1;emit('control_restore',**s.child.common(),control='PARTIAL_SAVE',checkpoint=cp,checkpoint_after=meta(s.child,'prior.relearn'),pause_ref=prior_state['ref'],open_ref=op['ref'],equal=state(prior_state)==state(op));s.history('prior_actual_invalidated_restored');s.call(['resume'],'prior_resume');s.propose('prior_has_no_new_authority',s.c['held_pair']);s.confirm('newer_unsaved_proposal_refusal',pid);return s.end()

def totals(seq):
    q=collections.Counter()
    for x in seq:q.update(x['query_statuses'])
    return dict(**{k:sum(x[k] for x in seq) for k in ('commands','steps','valid_work','unknown_work','old_demos','new_demos','restores','retained','dropped')},query_statuses=dict(q))
def main(argv):
    need(len(argv)==4,'usage experiment.py originals/genesis_relearn cases.json originals/');binary,cp,out=map(lambda x:Path(x).resolve(),argv[1:]);need(binary.is_file() and os.access(binary,os.X_OK) and out.is_dir() and not out.is_symlink(),'actual bounded executable/output');cap=os.environ.get('RELEARN_STAGE_CPU','');need(cap.isascii() and cap.isdecimal() and 0<int(cap)<=300,'actual cumulative stage cap');os.environ['COMPOSE_STAGE_CPU']=cap;f=Fixture(cp);ar=Archive(out,binary)
    emit('configuration',cases_sha=file_sha(cp),native_binary_sha=file_sha(binary),transport_sha=file_sha(TRANSPORT),prior_transport_sha=file_sha(_t.TRANSPORT),seed=f.seed,formal_cases=8,formal_scenarios=list(SC),pre_new_restore_ids=sorted(PRECUT),control_cases=['FOREIGN','PARTIAL_SAVE'],checkpoint_cap=CHECKPOINT_CAP,raw_cap=legacy.RAW_CAP,stage_cpu_cap=ar.cap,formal_fixture_in_native=False)
    try:
        a=[formal(ar,c) for c in f.cases];b=[foreign(ar,f.cases[0]),partial_save(ar,f.cases[0])];emit('summary',formal_cases=len(a),control_cases=len(b),formal=totals(a),controls=totals(b),child_processes=len(ar.ids),originals_bytes=ar.guard(),cumulative_cpu=cpu_used(),formal_fixture_in_native=False);return 0
    finally:
        if ar.live is not None:ar.live.finish(False)
if __name__=='__main__':sys.exit(main(sys.argv))
