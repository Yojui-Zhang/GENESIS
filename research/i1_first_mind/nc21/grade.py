"""Independent raw-output checks: preserve all performance outcomes, no score acceptance floor."""
import collections,csv,hashlib,json,math,sys
from pathlib import Path
root=Path(sys.argv[1]); C=('STATUS','RECALL','EXPLAIN');checks=[]
def check(name,ok):
    checks.append((name,bool(ok)))
def read(name):return [json.loads(x) for x in (root/name).read_text().splitlines()]
def tsv(name):return list(csv.DictReader(open(name,encoding='utf-8'),delimiter='\t'))
dev=tsv('dev.tsv');hist=tsv('historical.tsv');held=tsv('held.tsv')
rows=read('eval.stdout'); fits=[r for r in rows if r['kind']=='train']
check('exact 3 actual fits',[r['size'] for r in fits]==[3,6,12])
zero=hashlib.sha256(bytes(6156)).hexdigest()
for f in fits:
    n=f['size'];check(f'fit {n} actual finite updated weight loss',f['parameters']==1539 and f['model_bytes']==6156 and f['before_sha']==zero and f['after_sha']!=zero and f['updates']==160 and f['finite_weights'] and f['nonzero_weights']>0 and f['final_loss']<f['initial_loss'] and f['held_not_open'])
    selected=[r for r in rows if r['kind']=='train_sample' and r['size']==n]
    expected=[]; seen=collections.Counter()
    for i,r in enumerate(dev,1):
        if seen[r['op']]<n//3:expected.append((i,r['phrase'],r['op']));seen[r['op']]+=1
    check(f'nested {n}',[(r['development_row'],r['phrase'],r['op']) for r in selected]==expected)
check('36 frozen raw rows',len(held)==36 and collections.Counter(r['label'] for r in held)=={'STATUS':8,'RECALL':8,'EXPLAIN':8,'REJECT':12})
excluded={r['item'] for r in rows if r['kind']=='held_exclusion'}
den=next(r for r in rows if r['kind']=='held_denominator')
check('all held accounted',den['raw']==36 and den['eligible']==36-len(excluded) and den['excluded']==len(excluded))
pred={};truth={}
for i,r in enumerate(rows):
    k=tuple(r.get(s) for s in ('size','split','item'))
    if r['kind']=='prediction':
        check('prospective allowed labels',k not in truth and r['candidate'] in (*C,None) and r['raw_op'] in (*C,None) and r['abstain']==(r['candidate'] is None) and all(math.isfinite(v) for v in r['scores']))
        pred.setdefault(k,[]).append(r)
    elif r['kind']=='item_truth':
        x=held[k[2]-1] if k[1]=='held_blind' else hist[k[2]-1]
        check('external truth matches frozen data',r['label_external']==x.get('label',x.get('op')) and len(pred[k])==5 and all(p['phrase']==x['phrase'] for p in pred[k]))
        truth[k]=r['label_external']
check('exact expected truth cohort',len(truth)==3*(5+36-len(excluded)) and all((s,'held_blind',i) in truth for s in (3,6,12) for i in range(1,37) if i not in excluded))
check('all predictions committed and complete',set(pred)==set(truth) and all(len(v)==5 and len({r['method'] for r in v})==5 for v in pred.values()))
metrics=[r for r in rows if r['kind']=='metrics']
check('90 metric rows',len(metrics)==90)
for m in metrics:
    entries=[]
    for k,ps in pred.items():
        if k[:2]!=(m['size'],m['split']):continue
        p=next(p for p in ps if p['method']==m['method'])
        if m['group']!='all' and (p['lexical_jaccard']>=.2)!=m['group'].startswith('high'):continue
        entries.append((truth[k],p))
    num=lambda f:sum(bool(f(y,p)) for y,p in entries)
    counts={'items':len(entries),'positive':num(lambda y,p:y in C),'negative':num(lambda y,p:y=='REJECT'),'raw_top1_correct':num(lambda y,p:y in C and p['raw_op']==y),'accepted':num(lambda y,p:p['candidate'] is not None),'accepted_correct':num(lambda y,p:y in C and p['candidate']==y),'accepted_wrong_positive':num(lambda y,p:y in C and p['candidate'] not in (None,y)),'abstain':num(lambda y,p:p['candidate'] is None),'negative_false_certainty':num(lambda y,p:y=='REJECT' and p['candidate'] is not None)}
    check('metric counts',all(m[k]==v for k,v in counts.items()))
    fs=[]
    for c in C:
        tp=num(lambda y,p:y==c and p['candidate']==c);fp=num(lambda y,p:y!=c and p['candidate']==c);fn=num(lambda y,p:y==c and p['candidate']!=c)
        fs.append(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)
        pc=next(q for q in m['per_class'] if q['label']==c)
        check('class confusion',pc['tp']==tp and pc['fp_positive']+pc['fp_negative']==fp and pc['fn']==fn)
    check('macro-f1',abs(m['macro_f1']-sum(fs)/3)<1e-10)
a=read('a1.stdout');b=read('a2b.stdout');demo=json.loads((root/'demo.json').read_text())
models=[r['model'] for r in a if r['kind']=='model']; reopened=[r['model'] for r in b if r['kind']=='model']
check('actual six private labels',len(models)==4 and [m['sample_count'] for m in models]==[0,6,7,7] and all(m['available'] and not m['persisted'] and m['state_plus_model_bytes']<=32768 for m in models+reopened))
check('actual private weights changed after teaching and correction',models[0]['after_sha']==zero and models[1]['after_sha']!=zero and models[2]['after_sha']!=models[1]['after_sha'] and models[3]['after_sha']!=models[2]['after_sha'])
check('same current private bindings after restart',reopened[0]['after_sha']==models[3]['after_sha'] and reopened[0]['training_features']==models[3]['training_features'])
check('blank B isolated',reopened[1]['after_sha']==zero and reopened[1]['sample_count']==0)
corrected=[x for x in models[3]['training_features'] if x['phrase']==demo['corrected']]
check('old corrected mapping removed',len(corrected)==1 and corrected[0]['op']=='RECALL')
cand=[r for r in a if r['kind']=='model_candidate'];answers=[r for r in a if r['kind']=='answer'];asks=[r for r in a if r['kind']=='ask']
check('candidate read-only before actual question',len(cand)==1 and len(asks)==2 and a.index(cand[0])<a.index(asks[0]) and cand[0]['candidate_authority'] is False and cand[0]['dispatched'] is False and cand[0]['receipt'] is None and asks[0]['learning_decision']['question_id']==demo['question_id'] and not asks[0]['dispatched'])
check('answer cannot retroexecute',len(answers)==1 and answers[0]['status']=='accepted' and answers[0]['op']==demo['op'] and not answers[0]['dispatched'] and answers[0]['receipt'] is None and a.index(answers[0])<a.index(asks[1]))
check('later exact native dispatch',asks[1]['dispatched'] and asks[1]['receipt'] is not None and asks[1]['learning_decision']['action']=='EXECUTE_KNOWN')
check('B predict abstention',next(r for r in b if r['kind']=='predict')['prediction']['abstain'])
check('checkpoint bounds',all(p.stat().st_size<=65536 for p in (root/'state').glob('*.fm17')))
for n,v in checks:
    if not v:print('FAIL',n)
print(json.dumps({'checks':len(checks),'passed':sum(v for n,v in checks),'failed':sum(not v for n,v in checks)},ensure_ascii=False))
if not all(v for n,v in checks):sys.exit(1)
