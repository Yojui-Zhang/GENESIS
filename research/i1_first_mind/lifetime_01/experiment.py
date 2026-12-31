#!/usr/bin/env python3
"""Fixed LIFETIME-01 normal-CLI harness; only actual raw native transport."""
from pathlib import Path
import collections, importlib.util, math, os, resource, shutil, subprocess, sys, time

TRANSPORT=Path(__file__).resolve().parent.parent/'bridge_02'/'experiment.py'
sp=importlib.util.spec_from_file_location('bridge02_actual_transport',TRANSPORT)
bridge=importlib.util.module_from_spec(sp);sp.loader.exec_module(bridge)
t=bridge._t
need,emit,file_sha,cpu_used=t.need,t.emit,t.file_sha,t.cpu_used
X='顯示我的目前狀態';Y='回想我的實際學習紀錄';Z='說明我現在的實際理由'
U=('我能感知目前的碰撞嗎','我現在有多少可用能量','我能辨認前方障礙物嗎','我是否能自主記錄世界事件','我能否辨認另一個個體','我能直接查證外部資料嗎')
RAW_CAP=32*1024*1024;CP_CAP=256*1024

class Archive(bridge.Archive):
    def start(self,cid,scope,profile,test=False,reuse=None):
        need(self.live is None,'one actual native process at a time');self.guard(t.LINE_CAP)
        part=self.parts[cid]+1;cwd=self.ud/(reuse or cid);ident=f'{cid}-p{part:02d}'
        if part==1 and reuse is None:cwd.mkdir()
        else:need(cwd.is_dir() and not cwd.is_symlink(),'actual dedicated existing directory')
        need(ident not in self.ids,'unique native process archive part')
        remaining=math.floor(self.cap-cpu_used())-1;bounds=resource.getrlimit(resource.RLIMIT_CPU);cap=min([remaining]+[int(x) for x in bounds if x!=resource.RLIM_INFINITY]);need(cap>0,'actual remaining CPU')
        self.parts[cid]=part;self.ids.add(ident);child=Child(self,cid,scope,profile,cwd,cap,part,test);self.live=child;return child

class Child(t.Child):
    def __init__(self,ar,cid,scope,profile,cwd,cap,part,test):
        self.ar=ar;self.cid=cid;self.scope=scope;self.profile=profile;self.cwd=cwd;self.id=f'{cid}-p{part:02d}';base=ar.pr/self.id
        self.paths={k:base.with_suffix(s) for k,s in [('commands','.commands.tsv'),('stdout','.stdout.jsonl'),('stderr','.stderr'),('exit','.exit.json')]};self.files={k:self.paths[k].open('xb') for k in ('commands','stdout','stderr')};self.n=0;self.lines=0;self.started=time.monotonic_ns()
        def limit():resource.setrlimit(resource.RLIMIT_CPU,(cap,cap))
        argv=[str(ar.binary),'--lifetime-a26' if profile=='A26' else '--lifetime-b']+(['--test'] if test else [])
        try:self.process=subprocess.Popen(argv,cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.files['stderr'],bufsize=-1,preexec_fn=limit)
        except BaseException:
            for f in self.files.values():f.close()
            raise
        self.pid=self.process.pid;emit('process_start',**self.common(),argv_mode=argv[1:],profile=profile,part=part,cwd=ar.rel(cwd),commands_path=ar.rel(self.paths['commands']),stdout_path=ar.rel(self.paths['stdout']),stderr_path=ar.rel(self.paths['stderr']),exit_path=ar.rel(self.paths['exit']),child_cpu_cap=cap,cumulative_cpu_at_launch=cpu_used())

def meta(child,name,archive=None):
    need(name.endswith('.lifetime') and '/' not in name and '\\' not in name,'bounded actual lifetime checkpoint name');p=child.cwd/name
    need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=CP_CAP,'actual lifetime checkpoint')
    out=dict(name=name,path=child.ar.rel(p),bytes=p.stat().st_size,sha256=file_sha(p))
    if archive:
        dst=child.ar.cp/(archive+'.lifetime')
        with p.open('rb') as src,dst.open('xb') as f:shutil.copyfileobj(src,f)
        need(file_sha(dst)==out['sha256'] and dst.stat().st_size==out['bytes'],'actual archival exact bytes outside native cwd');out.update(archive_path=child.ar.rel(dst),archive_sha=file_sha(dst))
    child.ar.guard();return out

class Session:
    def __init__(self,ar,cid,scope,profile,test=False,reuse=None):
        self.ar=ar;self.cid=cid;self.scope=scope;self.profile=profile;self.reuse=reuse;self.child=ar.start(cid,scope,profile,test,reuse);self.prev=None;self.refs=[];self.count=collections.Counter()
    def call(self,f,purpose,expected='accepted'):
        z=self.child.command(f,purpose);self.prev=z;self.refs.append(z['ref']);self.count['commands']+=1;self.count['steps']+=t.steps(z)
        for v in z['events']:
            if v['kind']=='step_receipt':
                self.count['work']+=int(v['action']=='WORK');self.count['teaching']+=int(v['action']=='TEACH');self.count['valid_work']+=int(v['action']=='WORK' and v['functional']['status']=='accepted');self.count['unknown_work']+=int(v['action']=='WORK' and v['functional']['status']=='unknown')
        need(expected is None or t.status(z)==expected,f'{self.cid}/{purpose}: native {t.status(z)} != {expected}')
        return z
    def close(self):
        ref=self.child.close();self.refs.append(ref);self.count['commands']+=1;return ref
    def fresh(self,test=False):
        self.child=self.ar.start(self.cid,self.scope,self.profile,test,self.reuse);self.prev=None
    def end(self,inspect=True):
        terminal=self.call(['inspect'],'terminal_inspect')['ref'] if inspect else None;ex=self.close();emit('case_end',case_id=self.cid,scope=self.scope,profile=self.profile,command_refs=self.refs,terminal_ref=terminal,exit_ref=ex,**dict(self.count));return dict(self.count)
    def work(self,phrase,purpose):
        self.call(['submit',phrase],purpose+'_input');return self.call(['run','1'],purpose+'_work')
    def question(self,stage):
        r=self.call(['run','1'],stage);v=[x for x in r['events'] if x['kind']=='step_receipt' and x['action']=='TEACH'];need(len(v)==1 and v[0]['learning']['action']=='REQUEST_TEACHING' and v[0]['learning']['question_id'],'actual native paid request prerequisite');qid=v[0]['learning']['question_id'];emit('qid_bound',**self.child.common(),question_id=qid,question_ref=r['ref']);return qid
    def setup(self):
        self.call(['create','A','lifetime-origin','X','Y','Z'],'create')
        self.call(['teach',Y,'RECALL'],'teach_recall');self.call(['teach',Z,'EXPLAIN'],'teach_explain');self.call(['resume'],'resume')
        self.work(Y,'blank_recall');self.call(['submit',X],'observe_status_need');self.call(['grant'],'grant');qid=self.question('paid_ask');self.call(['answer',qid,'STATUS'],'actual_answer');self.work(X,'future_status');self.call(['submit',U[0]],'unknown_u1');self.call(['inspect'],'paid_closed')
    def demo(self,pair,purpose):
        phrase={'X':X,'Y':Y,'Z':Z};return self.call(['demonstrate',*pair,phrase[pair[0]],phrase[pair[1]]],purpose)
    def propose(self,purpose):
        z=self.call(['propose','Y','Z'],purpose);v=t.event(z,'prediction');need(v and v['proposal_id'],'actual definite proposal ID absent');return v['proposal_id']
    def confirm(self,pid,purpose,expected='accepted'):
        need(isinstance(pid,str) and pid,'actual observed proposal id only');return self.call(['confirm',pid],purpose,expected)


def formal(ar,profile):
    cid='A26' if profile=='A26' else 'B';s=Session(ar,cid,'formal',profile);s.setup()
    s.demo('XY','old_xy');s.demo('XZ','old_xz');old=s.propose('old_yz_propose');s.confirm(old,'old_yz_confirm')
    s.call(['correct',Y,'EXPLAIN'],'correct_y');s.call(['correct',Z,'RECALL'],'correct_z')
    s.demo('XY','new_xy');s.demo('XZ','new_xz')
    stale=None
    for i,phrase in enumerate(U[1:],2):
        s.call(['submit',phrase],f'unknown_u{i}');s.work(Z,f'u{i}_recall')
        if i==6:stale=s.propose('real_unconsumed_precut_proposal')
        s.work(Y,f'u{i}_explain')
    s.work(X,'slot24_inventory');s.call(['inspect'],'precut_inspect')
    # Same accepted workload for both paths. B-only cap-refusal is explicit
    # negative, not an extra accepted external input or synthetic event.
    s.call(['run','1'],'closed_idle','idle')
    if profile!='A26':s.call(['submit',X],'old_segment_cap_refusal','rejected')
    paused=s.call(['pause','lifetime-paused'],'boundary_pause')
    switched=None
    if profile!='A26':switched=s.call(['switch'],'explicit_one_segment_switch')
    clock=time.monotonic_ns();saved=s.call(['save','mind.lifetime'],'boundary_save');save_elapsed_ns=time.monotonic_ns()-clock;cp=meta(s.child,'mind.lifetime',cid+'-cut')
    emit('boundary_saved',**s.child.common(),profile=profile,checkpoint=cp,pause_ref=paused['ref'],switch_ref=switched['ref'] if switched else None,save_ref=saved['ref'],save_elapsed_ns=save_elapsed_ns)
    previous=s.child.pid;ex=s.close();s.fresh();clock=time.monotonic_ns();opened=s.call(['open','mind.lifetime','A','lifetime-fresh'],'boundary_open');open_elapsed_ns=time.monotonic_ns()-clock
    emit('restart',**s.child.common(),profile=profile,old_pid=previous,new_pid=s.child.pid,exit_ref=ex,open_ref=opened['ref'],before=cp,after=meta(s.child,'mind.lifetime'),open_elapsed_ns=open_elapsed_ns)
    if profile!='A26':s.call(['switch'],'duplicate_switch_refusal','rejected')
    s.call(['grant'],'no_new_grant_after_open','rejected');s.call(['recall','A','1'],'old_typed_record');s.call(['recall','A','6'],'new_typed_record');s.call(['explain','A'],'current_retained_evidence')
    s.call(['resume'],'resume_after_restore');s.confirm(stale,'old_proposal_after_boundary','rejected')
    pid=s.propose('fresh_learned_yz');s.confirm(pid,'fresh_yz_confirm')
    return s.end()


def queue_control(ar):
    s=Session(ar,'QUEUE','control','B24x2');s.call(['create','A','queue-epoch','X','Y','Z'],'create');s.call(['teach',X,'STATUS'],'explicit_known_mapping');s.call(['resume'],'resume');s.call(['submit',X],'known_live_queue');s.call(['pause','queue-paused'],'queue_pause_refusal','rejected');s.call(['switch'],'switch_live_queue_refusal','rejected');return s.end()


def pending_control(ar):
    s=Session(ar,'PENDING','control','B24x2');s.call(['create','A','pending-origin','X','Y','Z'],'create');s.call(['resume'],'resume');s.call(['submit',X],'real_unknown');s.call(['grant'],'grant');qid=s.question('pending_actual_ask');s.call(['pause','pending-expiry'],'pause_actual_expiry');s.call(['answer',qid,'STATUS'],'expired_qid_rejection','rejected');s.call(['grant'],'no_refund_or_second_grant','rejected');return s.end()


def retired_control(ar):
    # A separate actual native test process only reads the real B boundary
    # checkpoint to create a rehashed semantic negative. No owner is opened,
    # no formal native activity/usable resource is duplicated or replayed.
    s=Session(ar,'RETIRED','control','B24x2',True,reuse='B');prior=meta(s.child,'mind.lifetime');z=s.call(['test_negative_retired','mind.lifetime','bad.lifetime'],'actual_semantic_retired_copy');bad=meta(s.child,'bad.lifetime','retired-bad');emit('mutation_capture',**s.child.common(),source=prior,source_after=meta(s.child,'mind.lifetime'),destination=bad,mutation_ref=z['ref']);s.close();s.fresh();r=s.call(['open','bad.lifetime','A','retired-bad-epoch'],'actual_retired_mismatch_refusal','rejected');emit('negative_open',**s.child.common(),open_ref=r['ref'],prior=prior,prior_after=meta(s.child,'mind.lifetime'),mutated=bad,mutated_after=meta(s.child,'bad.lifetime'));return s.end(False)


def main(argv):
    need(len(argv)==3,'usage experiment.py originals/genesis_mind originals');binary,out=[Path(x).resolve() for x in argv[1:]];need(binary.is_file() and os.access(binary,os.X_OK) and out.is_dir() and not out.is_symlink(),'actual fixed native executable/output')
    cap=os.environ.get('LIFETIME01_STAGE_CPU','');need(cap.isascii() and cap.isdecimal() and 0<int(cap)<=180,'actual cumulative LIFETIME01_STAGE_CPU');os.environ['COMPOSE_STAGE_CPU']=cap;t.RAW_CAP=RAW_CAP
    ar=Archive(out,binary);emit('configuration',protocol='LIFETIME-01-v1',native_binary_sha=file_sha(binary),transport_sha=file_sha(TRANSPORT),compose_transport_sha=file_sha(bridge.TRANSPORT),profiles=['A26','B24x2'],expected_slots=26,expected_arrivals=32,expected_grant=1,expected_records=6,raw_cap=RAW_CAP,checkpoint_cap=CP_CAP,stage_cpu_cap=ar.cap,phrases={'X':X,'Y':Y,'Z':Z,'unknown':list(U)},no_dataset=True)
    try:
        a=formal(ar,'A26');b=formal(ar,'B24x2');q=queue_control(ar);p=pending_control(ar);r=retired_control(ar);emit('summary',formal={'A26':a,'B24x2':b},controls={'QUEUE':q,'PENDING':p,'RETIRED':r},child_processes=len(ar.ids),logical_originals_bytes=ar.guard(),cumulative_cpu=cpu_used());return 0
    finally:
        if ar.live is not None:ar.live.finish(False)
if __name__=='__main__':sys.exit(main(sys.argv))
