#!/usr/bin/env python3
from pathlib import Path
import importlib.util, os, sys
P=Path(__file__).resolve().parent.parent/'bridge_02'/'experiment.py'
spec=importlib.util.spec_from_file_location('release_preserved_bridge_transport',P);b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
b._t.RAW_CAP=8*1024*1024
need,emit=b.need,b.emit
X,Y,Z=b.X,b.Y,b.Z
def main(argv):
 need(len(argv)==3,'exact args binary/output');binary,out=map(lambda x:Path(x).resolve(),argv[1:]);need(b.file_sha(binary)=='adf2de4fb392e2820672d396b0300201eafcf7dbe54734178466a6cbaa2d14b8','exact adopted original ELF')
 cap=os.environ.get('RELEASE_STAGE_CPU','');need(cap.isdecimal() and int(cap)<=30 and int(cap)>0,'exact CPU cap');os.environ['COMPOSE_STAGE_CPU']=cap
 ar=b.Archive(out,binary);emit('configuration',protocol='RELEASE-03',binary_sha=b.file_sha(binary),case='RELEASE',max_steps=10,cap=ar.cap,phrases=dict(X=X,Y=Y,Z=Z))
 try:
  s=b.Session(ar,'RELEASE','formal')
  s.call(['create','A','release-origin','X','Y','Z'],'create')
  s.call(['teach',Y,'RECALL'],'teach_y');s.call(['teach',Z,'EXPLAIN'],'teach_z');s.call(['resume'],'resume');s.call(['grant'],'grant')
  _,_,cp=s.checkpoint('mind.bridge','unspent','release-paused-unspent')
  s.restart('mind.bridge','unspent',cp,'release-fresh-unspent')
  s.call(['resume'],'resume_unspent');s.call(['submit',X],'unknown_x')
  _,ask=s.call(['run','1'],'paid_ask');r=[e for e in ask['events'] if e['kind']=='step_receipt'];need(len(r)==1 and r[0]['action']=='TEACH' and r[0]['learning']['question_id'],'actual paid request')
  qid=r[0]['learning']['question_id'];emit('qid_bound',**s.child.common(),question_id=qid,question_ref=ask['ref'])
  s.call(['answer',qid,'STATUS'],'real_answer');s.call(['submit',X],'future_x');s.call(['run','1'],'actual_status')
  s.demo('XY','demo_xy');s.demo('XZ','demo_xz')
  _,_,cp2=s.checkpoint('mind.bridge','learned','release-paused-learned')
  s.restart('mind.bridge','learned',cp2,'release-fresh-learned')
  s.call(['resume'],'resume_learned');_,p=s.propose('unseen_yz');s.confirm(p['proposal_id'],'confirm_held')
  result=s.finish();need(result['steps']<=10,'actual slot cap');emit('summary',result=result,child_processes=len(ar.ids),bytes=ar.guard(),cpu=b.cpu_used());return 0
 finally:
  if ar.live is not None:ar.live.finish(False)
if __name__=='__main__':sys.exit(main(sys.argv))
