"""Frozen NC21 native demo, first eligible positive only, no prediction-based selection."""
import csv,json,sys,subprocess
from pathlib import Path
root=Path(sys.argv[1]);exe=root/'genesis_mind'
dev=list(csv.DictReader(open('dev.tsv',encoding='utf-8'),delimiter='\t'))
held=list(csv.DictReader(open('held.tsv',encoding='utf-8'),delimiter='\t'))
raw=[json.loads(s) for s in (root/'eval.stdout').read_text().splitlines()]
eligible=next(r for r in raw if r['kind']=='item_truth' and r['split']=='held_blind' and r['size']==3 and r['label_external']!='REJECT')
h=held[eligible['item']-1]; phrase=h['phrase']; label=h['label']
assert label==eligible['label_external']
def quoted(s): return json.dumps(s,ensure_ascii=False)
class Process:
    def __init__(self,name):
        self.name=name; self.rows=[]
        self.log=(root/(name+'.stdout')).open('wb');self.err=(root/(name+'.stderr')).open('wb');self.cmd=(root/(name+'.commands')).open('w',encoding='utf-8')
        self.p=subprocess.Popen([str(exe),'../../i1_evidence_belief/sources',str(root/'state')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err)
    def __enter__(self):return self
    def send(self,s):
        self.cmd.write(s+'\n');self.cmd.flush();self.p.stdin.write((s+'\n').encode());self.p.stdin.flush();out=[]
        for _ in range(5):
            line=self.p.stdout.readline();self.log.write(line);self.log.flush()
            if not line:raise RuntimeError('missing native response')
            x=json.loads(line);out.append(x);self.rows.append(x)
            if x['kind'] not in ('prediction','commit','model_candidate'):break
        else:raise RuntimeError('no command final row')
        if x.get('activity_wake'):raise RuntimeError('unexpected activity wake')
        return out
    def __exit__(self,t,v,tb):
        if t is not None and self.p.poll() is None:self.p.terminate()
        try:self.p.stdin.close()
        except BrokenPipeError:pass
        for x in self.p.stdout:self.log.write(x)
        rc=self.p.wait();(root/(self.name+'.exit')).write_text(str(rc)+'\n');self.log.close();self.cmd.close();self.err.close()
        if t is None and rc:raise RuntimeError('native process failure')
(root/'state').mkdir()
with Process('a1') as a:
    a.send('create A');a.send('model status')
    for r in dev[:6]:a.send('teach '+quoted(r['phrase'])+' '+r['op'])
    a.send('model status');a.send('predict '+quoted(phrase))
    a.send('curiosity on');a.send('curiosity budget 1')
    rows=a.send('ask '+quoted(phrase))
    d=rows[-1]['learning_decision'];assert d['action']=='REQUEST_TEACHING'
    q=d['question_id'];a.send('answer '+q+' '+label)
    a.send('model status');a.send('ask '+quoted(phrase))
    a.send('correct '+quoted(dev[0]['phrase'])+' RECALL')
    a.send('model status');a.send('save');a.send('close');a.send('quit')
with Process('a2b') as a:
    a.send('open A');a.send('model status');a.send('close')
    a.send('create B');a.send('model status');a.send('predict '+quoted(phrase))
    a.send('save');a.send('close');a.send('quit')
(root/'demo.json').write_text(json.dumps({'held_id':eligible['item'],'phrase':phrase,'op':label,'question_id':q,'corrected':dev[0]['phrase']},ensure_ascii=False)+'\n')
