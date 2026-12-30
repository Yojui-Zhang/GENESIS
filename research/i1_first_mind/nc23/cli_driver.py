"""Frozen actual native resource demo, only actual emitted question IDs."""
import csv,json,sys,subprocess
from pathlib import Path
root=Path(sys.argv[1]);exe=root/'genesis_mind';state=root/'demo_state';state.mkdir()
forms=[r for r in csv.DictReader(open('forms.tsv',encoding='utf-8'),delimiter='\t') if r['response']=='answer'][:7]
assert len(forms)==7
def quoted(s):return json.dumps(s,ensure_ascii=False)
class Process:
    def __init__(self,name):
        self.name=name;self.log=(root/(name+'.stdout')).open('wb');self.err=(root/(name+'.stderr')).open('wb');self.cmd=(root/(name+'.commands')).open('w',encoding='utf-8')
        self.p=subprocess.Popen([str(exe),'../../i1_evidence_belief/sources',str(state),'--human'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err)
    def __enter__(self):return self
    def read(self):
        line=self.p.stdout.readline();self.log.write(line);self.log.flush()
        if not line:raise RuntimeError('missing native output')
        return json.loads(line)
    def send(self,s):
        self.cmd.write(s+'\n');self.cmd.flush();self.p.stdin.write((s+'\n').encode());self.p.stdin.flush();rows=[]
        for _ in range(6):
            r=self.read();rows.append(r)
            if r['kind'] not in ('model_candidate','prediction','commit'):break
        else:raise RuntimeError('expected native command output')
        if r.get('activity_wake'):
            for _ in range(40):
                r=self.read();rows.append(r)
                if r['kind']=='activity_end':break
            else:raise RuntimeError('wake sentinel absent')
        return rows
    def __exit__(self,t,v,tb):
        if t and self.p.poll() is None:self.p.terminate()
        try:self.p.stdin.close()
        except BrokenPipeError:pass
        for x in self.p.stdout:self.log.write(x)
        rc=self.p.wait();(root/(self.name+'.exit')).write_text(str(rc)+'\n');self.log.close();self.err.close();self.cmd.close()
        if t is None and rc:raise RuntimeError('actual native process failure')
def ask(a,f):return a.send('ask '+quoted(f['phrase']))
def qid(rows,phrase,activity=False):
    for r in rows:
        if activity and r['kind']=='activity_receipt':d=r.get('learning') or {}
        elif not activity and r['kind']=='ask':d=r.get('learning_decision') or {}
        else:continue
        if d.get('action')=='REQUEST_TEACHING' and d.get('phrase')==phrase and d.get('question_id'):return d['question_id']
    raise RuntimeError('actual native teaching request absent')
def answer(a,q,f):return a.send('answer '+q+' '+f['op'])
ids=[]
with Process('a1') as a:
    for c in ('create A renewable','resource status','resource grant 4','resource grant 1','resource grant -1','resource grant 99999999999999999999999999','resource grant abc','curiosity budget 4','curiosity on','activity on'):a.send(c)
    for f in forms[:4]:
        q=qid(ask(a,f),f['phrase']);ids.append(q);answer(a,q,f);ask(a,f)
    answer(a,ids[0],forms[0])
    ask(a,forms[4]);ask(a,forms[5])
    for c in ('activity status','resource status','save','close','quit'):a.send(c)
(root/'A_after_a1.fm23').write_bytes((state/'A.fm23').read_bytes())
with Process('a2') as a:
    for c in ('open A','resource status','activity status','activity on'):a.send(c)
    q5=qid(a.send('resource grant 2'),forms[4]['phrase'],True);ids.append(q5)
    q6=qid(answer(a,q5,forms[4]),forms[5]['phrase'],True);ids.append(q6)
    answer(a,q6,forms[5]);ask(a,forms[4]);ask(a,forms[5])
    a.send('resource status');a.send('resource grant 4');a.send('resource grant 1')
    q7=qid(ask(a,forms[6]),forms[6]['phrase']);ids.append(q7)
    for c in ('resource status','save','close','quit'):a.send(c)
(root/'A_after_a2.fm23').write_bytes((state/'A.fm23').read_bytes())
with Process('a3b') as a:
    for c in ('open A','resource status','activity status'):a.send(c)
    answer(a,q7,forms[6])
    q8=qid(a.send('activity on'),forms[6]['phrase'],True);ids.append(q8)
    answer(a,q8,forms[6]);ask(a,forms[6])
    for c in ('resource status','save','close','create B','resource status','resource grant 2','save','close','quit'):a.send(c)
(root/'demo.json').write_text(json.dumps({'ids':ids,'forms':forms},ensure_ascii=False)+'\n')
