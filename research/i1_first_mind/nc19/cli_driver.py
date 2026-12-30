"""Frozen NC19 native requests and two-mode equivalence; actual IDs only."""
import json,sys,subprocess
from pathlib import Path
root=Path(sys.argv[1]); exe=root/'genesis_mind'; roles=json.loads(Path(sys.argv[2]).read_text()); p1,p2=roles['P1'],roles['P2']
class Process:
    def __init__(self,name,state,human=False):
        self.name=name; self.state=state;state.mkdir(exist_ok=True)
        self.out=(root/(name+'.stdout')).open('wb');self.cmd=(root/(name+'.commands')).open('w',encoding='utf-8');self.err=(root/(name+'.stderr')).open('wb')
        args=[str(exe),'../../i1_evidence_belief/sources',str(state)]+(['--human'] if human else [])
        self.p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err)
    def __enter__(self):return self
    def send(self,s):
        self.cmd.write(s+'\n');self.cmd.flush();self.p.stdin.write((s+'\n').encode());self.p.stdin.flush()
        for _ in range(4):
            line=self.p.stdout.readline();self.out.write(line);self.out.flush()
            if not line:raise RuntimeError('native response absent')
            v=json.loads(line)
            if v.get('kind') not in ('prediction','commit'):return v
        raise RuntimeError('too many prospective rows')
    def __exit__(self,t,v,tb):
        if t is not None and self.p.poll() is None:self.p.terminate()
        try:self.p.stdin.close()
        except BrokenPipeError:pass
        for line in self.p.stdout:self.out.write(line)
        code=self.p.wait();(root/(self.name+'.exit')).write_text(str(code)+'\n');self.out.close();self.cmd.close();self.err.close()
        if t is None and code:raise RuntimeError('native failure '+str(code))
def question(v):
    d=v.get('learning_decision') or {};q=d.get('question_id')
    if d.get('action')!='REQUEST_TEACHING' or not q:raise RuntimeError('expected actual question not emitted')
    return q
state=root/'state'
with Process('a1',state) as a:
    for s in ('create A','curiosity on','curiosity budget 4'):a.send(s)
    q1=question(a.send(p1));a.send('answer '+q1+' RECALL')
    for s in ('learned','capability RECALL','predict RECALL','experience last',p1,'experience last','why'):a.send(s)
    q2=question(a.send(p2));a.send('decline '+q2)
    for s in (f'correct "{p1}" EXPLAIN',p1,'learned','status','save','close','quit'):a.send(s)
(root/'A_after_a1.fm19').write_bytes((state/'A.fm17').read_bytes())
with Process('a2b',state) as a:
    for s in ('open A','learned','experience',p1,'save','close','create B','experience','learned',p1,'save','close','quit'):a.send(s)
mode_ids={}
for name,human in [('mode_json',False),('mode_human',True)]:
    with Process(name,root/(name+'_state'),human) as a:
        for s in ('create A','curiosity on','curiosity budget 1'):a.send(s)
        q=question(a.send(p1));mode_ids[name]=q;a.send('answer '+q+' RECALL')
        for s in ('learned','predict RECALL',p1,'experience last','status','save','close','quit'):a.send(s)
(root/'ids.json').write_text(json.dumps(dict(q1=q1,q2=q2,**mode_ids),ensure_ascii=False)+'\n')
