"""One frozen actual sequential native demo; routes only replies to real emitted IDs."""
import json,sys,subprocess,os
from pathlib import Path
root=Path(sys.argv[1]); exe=root/'genesis_mind'; roles=json.loads(Path(sys.argv[2]).read_text()); p1,p2,p3,p4=(roles[k] for k in ('P1','P2','P3','P4'))
state=root/'state';state.mkdir()
class Process:
    def __init__(self,name):
        self.name=name;self.log=(root/(name+'.stdout')).open('wb');self.cmd=(root/(name+'.commands')).open('w',encoding='utf-8');self.err=(root/(name+'.stderr')).open('wb')
        self.p=subprocess.Popen([str(exe),'../../i1_evidence_belief/sources',str(state)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err)
    def __enter__(self):return self
    def send(self,s):
        self.cmd.write(s+'\n');self.cmd.flush();self.p.stdin.write((s+'\n').encode());self.p.stdin.flush();line=self.p.stdout.readline();self.log.write(line);self.log.flush()
        if not line:raise RuntimeError('native response absent')
        return json.loads(line)
    def __exit__(self,t,v,tb):
        if t is not None and self.p.poll() is None:self.p.terminate()
        try:self.p.stdin.close()
        except BrokenPipeError:pass
        for line in self.p.stdout:self.log.write(line)
        rc=self.p.wait();(root/(self.name+'.exit')).write_text(str(rc)+'\n');self.log.close();self.cmd.close();self.err.close()
        if t is None and rc:raise RuntimeError('native process failure '+str(rc))
def question(row):
    d=row.get('learning_decision') or {};q=d.get('question_id');
    if d.get('action')!='REQUEST_TEACHING' or not isinstance(q,str) or not q:raise RuntimeError('expected actual request not emitted')
    return q
with Process('a1') as a:
    for s in ('create A','curiosity on','curiosity budget 4'):a.send(s)
    q1=question(a.send(p1));a.send(p1);a.send('answer A:wrong:999 STATUS');a.send('answer '+q1+' STATUS');a.send('answer '+q1+' STATUS');a.send(p1)
    q2=question(a.send(p2));a.send('decline '+q2);a.send(p2)
    a.send(p3);q3=question(a.send(p3));a.send('cancel '+q3);a.send(p3)
    a.send(p4);q4=question(a.send(p4));a.send('pending');a.send('status');a.send('save');a.send('close');a.send('quit')
(root/'A_after_a1.fm18').write_bytes((state/'A.fm17').read_bytes())
with Process('a2b') as b:
    for s in ('open A','pending','answer '+q4+' STATUS',p1,p4,'save','close','create B','pending','status','answer '+q4+' STATUS','curiosity on','curiosity budget 4'):b.send(s)
    qb=question(b.send(p1));b.send('cancel '+qb);b.send('save');b.send('close');b.send('quit')
(root/'ids.json').write_text(json.dumps(dict(q1=q1,q2=q2,q3=q3,q4=q4,qb=qb),ensure_ascii=False)+'\n')
