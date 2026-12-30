"""NC20 one actual native event-driven scenario, real emitted IDs only."""
import json,sys,subprocess
from pathlib import Path
root=Path(sys.argv[1]);exe=root/'genesis_mind';roles=json.loads(Path(sys.argv[2]).read_text());p1,p2,p3,p4=(roles[k] for k in ('P1','P2','P3','P4'))
class Process:
    def __init__(self,name,state,human=False):
        self.name=name;state.mkdir(exist_ok=True);self.log=(root/(name+'.stdout')).open('wb');self.cmd=(root/(name+'.commands')).open('w',encoding='utf-8');self.err=(root/(name+'.stderr')).open('wb')
        self.p=subprocess.Popen([str(exe),'../../i1_evidence_belief/sources',str(state)]+(['--human'] if human else []),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err)
    def __enter__(self):return self
    def read(self):
        x=self.p.stdout.readline();self.log.write(x);self.log.flush()
        if not x:raise RuntimeError('native response absent')
        return json.loads(x)
    def send(self,s):
        self.cmd.write(s+'\n');self.cmd.flush();self.p.stdin.write((s+'\n').encode());self.p.stdin.flush();rows=[]
        for _ in range(4):
            x=self.read();rows.append(x)
            if x.get('kind') not in ('prediction','commit'):break
        else:raise RuntimeError('expected regular command response')
        if x.get('activity_wake'):
            for _ in range(40):
                x=self.read();rows.append(x)
                if x.get('kind')=='activity_end':break
            else:raise RuntimeError('bounded wake sentinel absent')
        return rows
    def __exit__(self,t,v,tb):
        if t is not None and self.p.poll() is None:self.p.terminate()
        try:self.p.stdin.close()
        except BrokenPipeError:pass
        for x in self.p.stdout:self.log.write(x)
        rc=self.p.wait();(root/(self.name+'.exit')).write_text(str(rc)+'\n');self.log.close();self.cmd.close();self.err.close()
        if t is None and rc:raise RuntimeError('native failure '+str(rc))
def question(rows,phrase,autonomous=False):
    for x in rows:
        if not autonomous:
            d=x.get('learning_decision') or {}
            if d.get('action')=='REQUEST_TEACHING' and d.get('phrase')==phrase and d.get('question_id'):return d['question_id']
        elif x.get('kind')=='activity_receipt':
            d=x.get('learning') or (x.get('activity_receipt') or {}).get('learning') or {}
            if d.get('action')=='REQUEST_TEACHING' and d.get('phrase')==phrase and d.get('question_id'):return d['question_id']
    raise RuntimeError('expected actual request not emitted')
state=root/'state'
with Process('a1',state) as a:
    for s in ('create A','curiosity on','curiosity budget 1','activity on'):a.send(s)
    q1=question(a.send(p1),p1)
    for s in (p2,p3,'learn AL12','learn AL14','goal architecture mainline','budget 1','answer '+q1+' RECALL','activity status','needs','pending','activity step'):a.send(s)
    q2=question(a.send('curiosity budget 2'),p2,True)
    q3=question(a.send('decline '+q2),p3,True)
    a.send('cancel '+q3);a.send(p4);q4=question(a.send('curiosity budget 1'),p4,True)
    for s in ('pending','save','close','quit'):a.send(s)
(root/'A_after_a1.fm20').write_bytes((state/'A.fm17').read_bytes())
with Process('a2b',state) as a:
    for s in ('open A','activity status','pending','needs','answer '+q4+' STATUS','activity step','activity on','save','close','create B','needs','pending','activity status','answer '+q4+' STATUS','save','close','quit'):a.send(s)
mode_ids={}
for name,human in [('mode_json',False),('mode_human',True)]:
    with Process(name,root/(name+'_state'),human) as a:
        for s in ('create A','curiosity on','curiosity budget 2','activity on'):a.send(s)
        q=question(a.send(p1),p1);a.send(p2);qnext=question(a.send('answer '+q+' RECALL'),p2,True);mode_ids[name]=[q,qnext]
        for s in ('answer '+qnext+' STATUS','activity status','needs','save','close','quit'):a.send(s)
(root/'ids.json').write_text(json.dumps(dict(q1=q1,q2=q2,q3=q3,q4=q4,**mode_ids),ensure_ascii=False)+'\n')
