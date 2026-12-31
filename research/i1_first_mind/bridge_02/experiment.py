#!/usr/bin/env python3
"""BRIDGE-02 fixed source-only command protocol; actual normal native transport.
No hidden teacher file, no synthetic state/receipts and no candidate replay.
"""
from pathlib import Path
import collections
import importlib.util
import math
import os
import resource
import shutil
import subprocess
import sys
import time

TRANSPORT=Path(__file__).resolve().parent.parent/'compose_01'/'experiment.py'
_spec=importlib.util.spec_from_file_location('bridge02_preserved_transport',TRANSPORT)
_t=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_t)
_t.RAW_CAP=32*1024*1024
need,emit,file_sha,cpu_used=_t.need,_t.emit,_t.file_sha,_t.cpu_used
state,status,steps,event=_t.state,_t.status,_t.steps,_t.event
X='顯示我的目前狀態'
Y='回想我的實際學習紀錄'
Z='說明我現在的實際理由'
OTHER='這個問題尚未學會'
CHECKPOINT_CAP=256*1024

class Archive(_t.Archive):
    def __init__(self,out,binary):
        super().__init__(out,binary)
        self.parts=collections.Counter();self.cp=out/'checkpoints';self.cp.mkdir()
    def guard(self,reserve=0):
        logical=super().guard(reserve)
        allocated=0
        for directory,dirs,files in os.walk(self.out,followlinks=False):
            allocated+=Path(directory).lstat().st_blocks*512
            for f in files:
                p=Path(directory)/f
                need(not p.is_symlink(),'no original symlink')
                allocated+=p.lstat().st_blocks*512
            need(not any((Path(directory)/d).is_symlink() for d in dirs),'no original directory symlink')
        need(allocated+reserve<=_t.RAW_CAP,'actual allocated original cap')
        return logical
    def start(self,cid,scope,test=False):
        need(self.live is None,'one actual child at a time')
        self.guard(_t.LINE_CAP)
        part=self.parts[cid]+1;cwd=self.ud/cid;pid=f'{cid}-p{part:02d}'
        if part==1:cwd.mkdir()
        else:need(cwd.is_dir() and not cwd.is_symlink(),'same dedicated actual state directory')
        need(pid not in self.ids,'fresh actual archive part')
        remaining=math.floor(self.cap-cpu_used())-1
        limits=resource.getrlimit(resource.RLIMIT_CPU)
        cap=min([remaining]+[int(x) for x in limits if x!=resource.RLIM_INFINITY]);need(cap>0,'actual remaining native CPU')
        self.parts[cid]=part;self.ids.add(pid)
        child=Child(self,cid,scope,cwd,cap,part,test);self.live=child
        return child

class Child(_t.Child):
    # Preserve exact existing byte-commit/result/exit implementation. Only
    # argv, sequential part naming and actual native cwd differ.
    def __init__(self,ar,cid,scope,cwd,cap,part,test):
        self.ar=ar;self.cid=cid;self.scope=scope;self.cwd=cwd;self.id=f'{cid}-p{part:02d}'
        base=ar.pr/self.id
        self.paths={k:base.with_suffix(s) for k,s in [('commands','.commands.tsv'),('stdout','.stdout.jsonl'),('stderr','.stderr'),('exit','.exit.json')]}
        self.files={k:self.paths[k].open('xb') for k in ('commands','stdout','stderr')};self.n=0;self.lines=0;self.started=time.monotonic_ns()
        def limit():resource.setrlimit(resource.RLIMIT_CPU,(cap,cap))
        try:
            self.process=subprocess.Popen([str(ar.binary),'--bridge']+(['--test'] if test else []),cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.files['stderr'],bufsize=-1,preexec_fn=limit)
        except BaseException:
            for f in self.files.values():f.close()
            raise
        self.pid=self.process.pid
        emit('process_start',**self.common(),argv_mode='bridge-test' if test else 'bridge',part=part,cwd=ar.rel(cwd),commands_path=ar.rel(self.paths['commands']),stdout_path=ar.rel(self.paths['stdout']),stderr_path=ar.rel(self.paths['stderr']),exit_path=ar.rel(self.paths['exit']),child_cpu_cap=cap,cumulative_cpu_at_launch=cpu_used())


def cp_meta(child,name):
    need(name.endswith('.bridge') and '/' not in name and '\\' not in name,'actual safe checkpoint filename')
    p=child.cwd/name
    if not p.exists():return dict(name=name,path=child.ar.rel(p),exists=False,bytes=0,sha256=None)
    need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=CHECKPOINT_CAP,'actual bounded regular checkpoint')
    return dict(name=name,path=child.ar.rel(p),exists=True,bytes=p.stat().st_size,sha256=file_sha(p))

def archive_checkpoint(child,name,label):
    m=cp_meta(child,name);need(m['exists'],'actual save prerequisite')
    dst=child.ar.cp/(label+'.bridge')
    # Outside actual native cwd; evidence only. Never pass archived bytes or
    # archived path to native runtime or create a second live individual.
    with (child.cwd/name).open('rb') as src,dst.open('xb') as out:shutil.copyfileobj(src,out)
    need(file_sha(dst)==m['sha256'] and dst.stat().st_size==m['bytes'],'actual archival byte identity')
    child.ar.guard()
    return dict(m,archive_path=child.ar.rel(dst),archive_sha=file_sha(dst))

class Session:
    def __init__(self,ar,cid,scope,test=False):
        self.ar=ar;self.cid=cid;self.scope=scope;self.child=ar.start(cid,scope,test);self.refs=[];self.prev=None
        self.count=collections.Counter()
    def call(self,f,purpose,expected='accepted'):
        before=self.prev;z=self.child.command(f,purpose);self.prev=z;self.refs.append(z['ref'])
        self.count['commands']+=1;self.count['steps']+=steps(z)
        for x in z['events']:
            if x['kind']=='step_receipt':
                self.count['work']+=int(x['action']=='WORK')
                self.count['teaching']+=int(x['action']=='TEACH')
                self.count['valid_work']+=int(x['action']=='WORK' and x['functional']['status']=='accepted')
                self.count['unknown_work']+=int(x['action']=='WORK' and x['functional']['status']=='unknown')
        need(expected is None or status(z)==expected,f'{purpose}: actual {status(z)}, expected {expected}')
        return before,z
    def close(self):
        ref=self.child.close();self.refs.append(ref);self.count['commands']+=1
        return ref
    def fresh(self):
        self.child=self.ar.start(self.cid,self.scope,False);self.prev=None
    def query(self,purpose,kind='recall',record=None):
        _,z=self.call([kind,'A']+([str(record)] if record is not None else []),purpose);need(event(z,'experience_receipt') is not None,'actual own typed query absent');return z
    def setup(self,epoch):
        self.call(['create','A',epoch,'X','Y','Z'],'create')
        self.call(['teach',Y,'RECALL'],'teach_recall')
        self.call(['teach',Z,'EXPLAIN'],'teach_explain')
        self.call(['resume'],'resume')
        self.call(['submit',Y],'blank_recall_submit');self.call(['run','1'],'blank_recall_work')
        self.call(['submit',X],'observe_status_need')
        self.call(['grant'],'explicit_grant')
        _,q=self.call(['run','1'],'paid_request');rows=[x for x in q['events'] if x['kind']=='step_receipt' and x['action']=='TEACH']
        need(len(rows)==1 and rows[0]['learning']['action']=='REQUEST_TEACHING' and rows[0]['learning']['question_id'],'actual paid pending qid not available')
        qid=rows[0]['learning']['question_id'];emit('qid_bound',**self.child.common(),question_id=qid,question_ref=q['ref'])
        self.call(['answer',qid,'STATUS'],'teacher_answer')
        self.call(['submit',X],'future_status_submit');self.call(['run','1'],'future_status_work')
        self.call(['submit',OTHER],'observe_separate_unknown')
        self.call(['inspect'],'paid_closed_inspect')
    def demo(self,pair,purpose,expected='accepted'):
        # Real operator-selected existing exact phrases, not hidden op labels.
        # After the two real native corrections, the *same* literal inputs
        # produce changed actual demonstrated operations.
        phrase={'X':X,'Y':Y,'Z':Z};_,r=self.call(['demonstrate',*pair,phrase[pair[0]],phrase[pair[1]]],purpose,expected)
        if expected=='accepted':need(event(r,'demo_receipt') is not None and steps(r)==2,'actual complete demonstration unavailable')
        return r
    def propose(self,purpose,expected='accepted'):
        _,z=self.call(['propose','Y','Z'],purpose,expected);p=event(z,'prediction')
        need(p is not None,'actual typed prediction receipt missing')
        return z,p
    def confirm(self,pid,purpose,expected='accepted'):
        need(isinstance(pid,str) and pid,'actual prior proposal ID required, never fabricated')
        _,z=self.call(['confirm',pid],purpose,expected);return z
    def checkpoint(self,name,label,pause_epoch):
        _,paused=self.call(['pause',pause_epoch],label+'_pause')
        _,saved=self.call(['save',name],label+'_save');cp=archive_checkpoint(self.child,name,label)
        emit('checkpoint_saved',**self.child.common(),label=label,checkpoint=cp,pause_ref=paused['ref'],save_ref=saved['ref']);return paused,saved,cp
    def restart(self,name,label,old_cp,fresh_epoch):
        old_pid=self.child.pid;exit_ref=self.close();self.fresh()
        _,opened=self.call(['open',name,'A',fresh_epoch],label+'_open');cp=cp_meta(self.child,name)
        emit('restart',**self.child.common(),label=label,old_pid=old_pid,new_pid=self.child.pid,exit_ref=exit_ref,open_ref=opened['ref'],before_checkpoint=old_cp,after_checkpoint=cp)
        self.count['restores']+=1;return opened
    def finish(self):
        _,final=self.call(['inspect'],'terminal_inspect');ex=self.close()
        report=dict(self.count);emit('case_end',case_id=self.cid,scope=self.scope,command_refs=self.refs,terminal_ref=final['ref'],exit_ref=ex,**report);return report


def formal(ar):
    s=Session(ar,'FORMAL','formal');s.setup('bridge-formal-0')
    s.demo('XY','old_demo_xy');s.demo('XZ','old_demo_xz')
    s.query('old_evidence','recall',1);s.query('old_current','explain')
    _,old=s.propose('old_unseen_yz');old_id=old['proposal_id'];s.confirm(old_id,'old_confirm')
    # Genuine unconsumed old proposal to discriminate stale epoch/authority
    # from duplicate use of the first already-consumed proposal.
    _,unconsumed=s.propose('old_unconsumed_yz');stale=unconsumed['proposal_id'];need(stale and stale!=old_id,'distinct real unconsumed proposal required')
    s.call(['correct',Y,'EXPLAIN'],'correction_y')
    s.demo('XY','intermediate_duplicate_scope_refusal','rejected')
    s.confirm(stale,'old_authority_refusal_intermediate','rejected')
    s.call(['correct',Z,'RECALL'],'correction_z')
    s.propose('corrected_without_fresh_evidence','rejected')
    s.query('invalidated_old_record','recall',1);s.query('invalidated_current','explain')
    _,_,cp=s.checkpoint('mind.bridge','formal_cut1','bridge-formal-p1')
    s.restart('mind.bridge','formal_cut1',cp,'bridge-formal-r1')
    s.query('restart1_old_evidence','recall',1);s.query('restart1_invalidated','explain')
    s.confirm(stale,'old_confirmation_after_new_pid','rejected')
    s.call(['resume'],'resume_after_first_open')
    s.demo('XY','new_demo_xy');s.demo('XZ','new_demo_xz')
    s.query('new_evidence','recall',6);s.query('new_current','explain')
    _,new=s.propose('new_unseen_yz');new_id=new['proposal_id'];s.confirm(new_id,'new_confirm')
    s.confirm(new_id,'duplicate_consumed_confirmation','rejected')
    _,_,cp=s.checkpoint('mind.bridge','formal_cut2','bridge-formal-p2')
    s.restart('mind.bridge','formal_cut2',cp,'bridge-formal-r2')
    s.query('final_old_evidence','recall',1);s.query('final_new_evidence','recall',6);s.query('final_current','explain')
    # Final third PID intentionally remains paused/read-only; no further work.
    return s.finish()


def control(ar):
    s=Session(ar,'CONTROL','control',True);s.setup('bridge-control-0')
    s.demo('XY','control_demo_xy');s.demo('XZ','control_demo_xz')
    paused,saved,good=s.checkpoint('control.bridge','control_prior','bridge-control-p1')
    _,mut=s.call(['test_copy','control.bridge','bad.bridge'],'semantic_bad_evidence_copy')
    bad=archive_checkpoint(s.child,'bad.bridge','control_bad')
    emit('mutation_capture',**s.child.common(),source=good,source_after=cp_meta(s.child,'control.bridge'),destination=bad,mutation_ref=mut['ref'])
    s.call(['resume'],'control_resume_for_newer_state')
    s.call(['correct',Y,'EXPLAIN'],'control_real_newer_correction')
    _,new=s.call(['pause','bridge-control-p2'],'control_newer_pause')
    _,fail=s.call(['test_partial_save','control.bridge'],'actual_partial_write_failure','rejected')
    emit('partial_save_control',**s.child.common(),prior=good,after=cp_meta(s.child,'control.bridge'),prior_pause_ref=paused['ref'],prior_save_ref=saved['ref'],new_pause_ref=new['ref'],failure_ref=fail['ref'])
    oldpid=s.child.pid;ex=s.close();s.fresh()
    _,wrong=s.call(['open','control.bridge','B','bridge-control-wrong'],'foreign_owner_wrong_file','rejected')
    _,corrupt=s.call(['open','bad.bridge','A','bridge-control-bad'],'semantic_bad_evidence_open','rejected')
    emit('negative_open',**s.child.common(),foreign_ref=wrong['ref'],semantic_ref=corrupt['ref'],prior=good,prior_after=cp_meta(s.child,'control.bridge'),mutated=bad,mutated_after=cp_meta(s.child,'bad.bridge'))
    _,opened=s.call(['open','control.bridge','A','bridge-control-r1'],'legitimate_prior_open')
    emit('restart',**s.child.common(),label='control_prior',old_pid=oldpid,new_pid=s.child.pid,exit_ref=ex,open_ref=opened['ref'],before_checkpoint=good,after_checkpoint=cp_meta(s.child,'control.bridge'))
    s.count['restores']+=1;s.query('control_retained_prior','recall',1);return s.finish()


def main(argv):
    need(len(argv)==3,'usage experiment.py originals/genesis_mind originals')
    binary,out=map(lambda x:Path(x).resolve(),argv[1:]);need(binary.is_file() and os.access(binary,os.X_OK) and out.is_dir() and not out.is_symlink(),'actual fixed executable and output path required')
    cap=os.environ.get('BRIDGE02_STAGE_CPU','');need(cap.isascii() and cap.isdecimal() and 0<int(cap)<=180,'actual BRIDGE02_STAGE_CPU')
    os.environ['COMPOSE_STAGE_CPU']=cap
    ar=Archive(out,binary)
    emit('configuration',native_binary_sha=file_sha(binary),transport_sha=file_sha(TRANSPORT),fixed_protocol='BRIDGE-02-v1',formal_owners=1,formal_restores=2,formal_slots=15,formal_arrivals=16,formal_grant=1,formal_ledger=6,controls=7,checkpoint_cap=CHECKPOINT_CAP,raw_cap=_t.RAW_CAP,stage_cpu_cap=ar.cap,teacher_fixture_in_native=False,phrases=dict(X=X,Y=Y,Z=Z,OTHER=OTHER))
    try:
        f=formal(ar);c=control(ar)
        emit('summary',formal=f,control=c,child_processes=len(ar.ids),originals_bytes=ar.guard(),cumulative_cpu=cpu_used(),teacher_fixture_in_native=False)
        return 0
    finally:
        if ar.live is not None:ar.live.finish(False)

if __name__=='__main__':sys.exit(main(sys.argv))
