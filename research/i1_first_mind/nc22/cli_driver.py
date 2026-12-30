"""NC22 frozen native demo, no model-guided selection, real emitted question IDs."""
import csv,json,sys,subprocess
from pathlib import Path
root=Path(sys.argv[1]);exe=root/'genesis_mind';state=root/'demo_state';state.mkdir()
forms={r['id']:r for r in csv.DictReader(open('forms.tsv',encoding='utf-8'),delimiter='\t')}
events=list(csv.DictReader(open('events.tsv',encoding='utf-8'),delimiter='\t'))
def line(id):return json.dumps(forms[id]['phrase'],ensure_ascii=False)
def op(id):return forms[id]['op']
class Process:
    def __init__(self,name):
        self.log=(root/(name+'.stdout')).open('wb');self.err=(root/(name+'.stderr')).open('wb');self.cmd=(root/(name+'.commands')).open('w',encoding='utf-8');self.name=name
        self.p=subprocess.Popen([str(exe),'../../i1_evidence_belief/sources',str(state)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err)
    def __enter__(self):return self
    def send(self,s):
        self.cmd.write(s+'\n');self.cmd.flush();self.p.stdin.write((s+'\n').encode());self.p.stdin.flush();out=[]
        for _ in range(5):
            x=self.p.stdout.readline();self.log.write(x);self.log.flush()
            if not x:raise RuntimeError('native output absent')
            r=json.loads(x);out.append(r)
            if r['kind'] not in ('prediction','commit','model_candidate'):break
        else:raise RuntimeError('native final output absent')
        if r.get('activity_wake'):raise RuntimeError('unexpected active wake')
        return r
    def __exit__(self,t,v,tb):
        if t and self.p.poll() is None:self.p.terminate()
        try:self.p.stdin.close()
        except BrokenPipeError:pass
        for x in self.p.stdout:self.log.write(x)
        rc=self.p.wait();(root/(self.name+'.exit')).write_text(str(rc)+'\n');self.log.close();self.err.close();self.cmd.close()
        if t is None and rc:raise RuntimeError('native failure')
def question(a,id):
    r=a.send('ask '+line(id));d=r['learning_decision']
    if d['action']!='REQUEST_TEACHING' or not d['question_id']:raise RuntimeError('actual lawful request absent '+id)
    return d['question_id']
def ask(a,id):return a.send('ask '+line(id))
def teach(a,id):return a.send('teach '+line(id)+' '+op(id))
with Process('a1') as a:
    a.send('create A');a.send('memory status');a.send('model status')
    for i in range(1,13):teach(a,'F%02d'%i)
    a.send('memory status');a.send('model status')
    a.send('curiosity on');a.send('curiosity budget 4')
    ask(a,'F13')
    a.send('memory policy K1')
    for i in range(1,13):a.send('memory protect '+line('F%02d'%i))
    ask(a,'F13');a.send('memory status')
    a.send('memory unprotect '+line('F02'))
    q1=question(a,'F13');a.send('decline '+q1)
    q2=question(a,'F14');a.send('cancel '+q2)
    q3=question(a,'F15');a.send('answer '+q3+' '+op('F15'))
    a.send('memory status');a.send('model status');ask(a,'F15')
    a.send('curiosity off');ask(a,'F02')
    teach(a,'F02');a.send('memory status');ask(a,'F15');ask(a,'F02')
    correction=next(r for r in events if r['action']=='correct')
    # Actual correction interface determines success; no hidden restore.
    a.send('correct '+line(correction['id'])+' '+correction['op'])
    a.send('model status');a.send('memory status')
    a.send('save');a.send('close');a.send('quit')
with Process('a2b') as a:
    a.send('open A');a.send('memory status');a.send('model status')
    a.send('close');a.send('create B');a.send('memory status');a.send('model status')
    a.send('save');a.send('close');a.send('quit')
(root/'demo.json').write_text(json.dumps({'q1':q1,'q2':q2,'q3':q3,'correction':correction,'victim':'F02','admitted':'F15'},ensure_ascii=False)+'\n')
