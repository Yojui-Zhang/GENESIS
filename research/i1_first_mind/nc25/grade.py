"""Independent actual vector custody, FP32 sums and semantic metric reconciliation."""
import csv,json,hashlib,math,struct,sys
from pathlib import Path
root=Path(sys.argv[1]);checks=[]
def ck(n,v):checks.append((n,bool(v)))
def read(name):return [json.loads(x) for x in (root/name).read_text().splitlines()]
def tsv(f):return list(csv.DictReader(open(f,encoding='utf-8'),delimiter='\t'))
C=('STATUS','RECALL','EXPLAIN');M=('P0','P1','P2','P3','P4')
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(b):return sha(b''.join(x['phrase'].encode()+b'\0'+x['op'].encode()+b'\n' for x in b))
dev=tsv('dev.tsv');held=tsv('held.tsv');ctr=tsv('contrast.tsv');phrases=tsv('phrases.tsv')
rows=tsv(root/'representation/representations.tsv');payload=(root/'representation/vectors_f32le.bin').read_bytes();ext=read('shared_model/stdout.jsonl');ev=read('eval.stdout');bound=read('boundary.stdout')
ck('54 unique actual input representations',len(rows)==len(phrases)==54 and len(payload)==54*8192 and len({r['id'] for r in rows})==54)
vectors={};index={}
for i,r in enumerate(rows):
    index[r['id']]=r
    ck('source phrase/model/token custody',r['id']==phrases[i]['id'] and r['phrase']==phrases[i]['phrase'] and r['input_sha']==sha(r['phrase'].encode()) and r['model_sha']=='f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b' and int(r['dim'])==1024 and len(r['tokens'].split(','))==int(r['token_count'])<=64)
    for j,key in enumerate(('z0','z1')):
        off=int(r[key+'_offset']);raw=payload[off:off+4096];v=struct.unpack('<1024f',raw)
        ck('exact finite normalized vector raw payload',off==i*8192+j*4096 and len(raw)==4096 and sha(raw)==r[key+'_sha'] and all(math.isfinite(x) for x in v) and abs(sum(x*x for x in v)-1)<=1e-4)
        vectors[r['id'],key]=v
actual=[r for r in ext if r['kind']=='representation'];summary=next(r for r in ext if r['kind']=='summary')
ck('one actual extraction per phrase before native',len(actual)==54 and summary['actual_forwards']==summary['complete_rows']==54 and summary['repeat_extraction']==0 and summary['label_input'] is False and summary['vector_bytes']==len(payload))
for r,x in zip(actual,rows):ck('actual vector emitted equals immutable index',r['id']==x['id'] and r['phrase']==x['phrase'] and r['input_sha']==x['input_sha'] and r['z0_sha']==x['z0_sha'] and r['z1_sha']==x['z1_sha'])
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def make_proto(bindings,view):
    sums=[[0.]*1024 for _ in C];counts=[0]*3
    by_phrase={r['phrase']:r['id'] for r in rows}
    for b in bindings:
        k=C.index(b['op']);v=vectors[by_phrase[b['phrase']],view]
        sums[k]=[f32(x+y) for x,y in zip(sums[k],v)];counts[k]+=1
    fp=sha(b''.join(struct.pack('<1024f',*v) for v in sums)+struct.pack('<3I',*counts))
    return sums,counts,fp
def score(sums,counts,v):
    eligible=[k for k in range(3) if counts[k] and sum(x*x for x in sums[k])>0]
    scores=[0.]*3
    for k in eligible:
        s=sums[k];scores[k]=max(-1,min(1,sum(x*y for x,y in zip(s,v))/math.sqrt(sum(x*x for x in s)*sum(y*y for y in v))))
    if not eligible:return scores,'UNKNOWN','UNKNOWN',0.
    best=max(eligible,key=lambda k:scores[k]);second=max((scores[k] for k in eligible if k!=best),default=0.)
    margin=scores[best]-second;raw=C[best]
    return scores,raw,raw if scores[best]>=.15 and margin>=.05 else 'UNKNOWN',margin
for meth,vkey in [('P3','z0'),('P4','z1')]:
    increments=[r for r in ev if r['kind']=='prototype_increment' and r['method']==meth]
    ck('12 real FP32 prototype updates',len(increments)==12)
    for i,r in enumerate(increments,1):
        _,counts,fp=make_proto(dev[:i],vkey)
        ck('independent exact current native sums hash',r['after_sha']==fp and r['counts']==counts and r['combined_private_bytes']<=32768)
pred={};truth=set()
for r in ev:
    if 'combined_private_bytes' in r:ck('candidate private cap and no formal effect',r['combined_private_bytes']<=32768 and r['binding_count']<=12 and r['source_refs']==0 and r['experience_count']==0 and r['candidate_not_execution'])
    if r['kind']=='prediction':
        ck('prospective held raw class has no truth yet',r['id'] not in truth and r['raw_op'] in (*C,'UNKNOWN') and r['candidate'] in (*C,'UNKNOWN') and r['abstain']==(r['candidate']=='UNKNOWN') and all(math.isfinite(s) and -1<=s<=1 for s in r['scores']))
        pred[r['id'],r['method']]=r
        if r['method'] in ('P3','P4'):
            view='z0' if r['method']=='P3' else 'z1';s,ct,_=make_proto(dev,view)
            scores,raw,candidate,margin=score(s,ct,vectors[r['id'],view])
            ck('actual native signed dense cosine independently recomputed',all(abs(a-b)<1e-9 for a,b in zip(scores,r['scores'])) and raw==r['raw_op'] and candidate==r['candidate'] and abs(margin-r['margin'])<1e-9)
    elif r['kind']=='item_truth':
        h=next(h for h in held if h['id']==r['id'])
        ck('all five predictions before truth',all((r['id'],m) in pred for m in M) and r['label_external']==h['label'] and r['category']==h['category']);truth.add(r['id'])
ck('actual fixed 150 predictions and30 truths',sum(r['kind']=='prediction' for r in ev)==len(pred)==150 and len(truth)==30)
from collections import Counter
def sparse_feature(tokens):
    count=Counter(int(t) for t in tokens.split(','))
    norm=math.sqrt(sum(x*x for x in count.values()))
    return {t:f32(count[t]/norm) for t in sorted(count)}
sparse=[{} for _ in C]
for i,d in enumerate(dev,1):
    k=C.index(d['op']);f=sparse_feature(index[f'D{i:02d}']['tokens'])
    for tok,val in f.items():sparse[k][tok]=f32(sparse[k].get(tok,0.)+val)
for h in held:
    f=sparse_feature(index[h['id']]['tokens'])
    q2=sum(v*v for v in f.values())
    scores=[sum(sm[t]*f[t] for t in sorted(set(sm)&set(f)))/math.sqrt(sum(sm[t]*sm[t] for t in sorted(sm))*q2) for sm in sparse]
    scores=[max(0,min(1,x)) for x in scores]
    best=max(range(3),key=lambda k:scores[k]);margin=scores[best]-max(scores[k] for k in range(3) if k!=best)
    r=pred[h['id'],'P2'];ck('independent sparse actual token cosine',all(abs(a-b)<1e-9 for a,b in zip(scores,r['scores'])) and C[best]==r['raw_op'] and abs(margin-r['margin'])<1e-9 and r['candidate']==(C[best] if scores[best]>=.15 and margin>=.05 else 'UNKNOWN'))
metric=[r for r in ev if r['kind']=='metrics'];whole={}
ck('15 actual metric groups',len(metric)==15)
for m in metric:
    entries=[]
    for h in held:
        p=pred[h['id'],m['method']]
        if m['group']!='all' and (p['lexical_jaccard']<.2)!=(m['group']=='low'):continue
        entries.append((h,p))
    n=lambda fn:sum(bool(fn(h,p)) for h,p in entries)
    counts={'items':len(entries),'positive':n(lambda h,p:h['label'] in C),'negative':n(lambda h,p:h['label']=='REJECT'),'raw_top1_correct':n(lambda h,p:h['label'] in C and p['raw_op']==h['label']),'accepted':n(lambda h,p:p['candidate'] in C),'accepted_correct':n(lambda h,p:h['label'] in C and p['candidate']==h['label']),'wrong_accepted_positive':n(lambda h,p:h['label'] in C and p['candidate'] in C and h['label']!=p['candidate']),'negative_accepted':n(lambda h,p:h['label']=='REJECT' and p['candidate'] in C),'abstain':n(lambda h,p:p['candidate']=='UNKNOWN')}
    ck('raw score metrics independently count',all(m[k]==v for k,v in counts.items()))
    fs=[]
    for c in C:
        tp=n(lambda h,p:h['label']==c and p['candidate']==c);fp=n(lambda h,p:h['label']!=c and p['candidate']==c);fn=n(lambda h,p:h['label']==c and p['candidate']!=c)
        x=m['per_class'][c];ck('actual class confusion',x['tp']==tp and x['fp_positive']+x['fp_negative']==fp and x['fn']==fn);fs.append(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)
    ck('macro includes reject false positives',abs(sum(fs)/3-m['macro_f1'])<1e-10)
    for cat in ('denial','ambiguous','out_of_scope'):ck('negative false certainty count',m['per_negative'][cat]['accepted']==n(lambda h,p:h['category']==cat and p['candidate'] in C))
    if m['group']=='all':whole[m['method']]=m
gate=next(r for r in ev if r['kind']=='research_gate');p4=whole['P4'];best=max(whole['P1']['macro_f1'],whole['P2']['macro_f1'])
ck('scientific filter independent of engineering',gate['numerical_pass']==(p4['accepted_correct']>=12 and p4['macro_f1']>=best+.10 and p4['macro_f1']>whole['P3']['macro_f1'] and p4['per_negative']['denial']['accepted']==0 and p4['negative_accepted']<=1))
contrast=[r for r in ev if r['kind']=='contrast_prediction'];updates=[r for r in ev if r['kind']=='contrast_update'];ct=[r for r in ev if r['kind']=='contrast_truth']
ck('actual private paired before and after',len(contrast)==48 and len(updates)==24 and len(ct)==12)
for r in contrast:
    h=next(h for h in ctr if h['id']==r['id']);view='z0' if r['method']=='P3' else 'z1';owner=r['owner'];op=h['op_a'] if owner=='A' else h['op_b']
    b=[] if r['stage']=='before' else [{'phrase':h['private_phrase'],'op':op}]
    sm,counts,fp=make_proto(b,view);scores,raw,cand,margin=score(sm,counts,vectors[h['id']+'-Q',view])
    ck('actual separate private prototype raw math',r['prototype_sha']==fp and r['counts']==counts and r['raw_op']==raw and r['candidate']==cand and all(abs(a-b)<1e-9 for a,b in zip(scores,r['scores'])))
for r in bound:
    if 'bindings' in r and r.get('private_context_valid'):
        _,ct0,fp0=make_proto(r['bindings'],'z1')
        ck('every valid native current prototype digest',r['prototype_fingerprint']==fp0 and r['prototype_counts']==ct0)
    if 'bindings' in r:
        ck('native current binding digest and owned bytes',digest(r['bindings'])==r['current_private_sha'] and r['bound_total_bytes']<=32768 and r['sequence']==0 and r['effect_count']==0)
    if r['kind']=='view_validation':
        ck('native actual representation no authority',r['origin']=='actual_frozen_representation' and not r['candidate_authority'] and not r['dispatched'] and not r['knowledge_write'] and r['receipt'] is None)
        if r['view_valid']:
            x=index[r['representation_id']];ck('native view actual immutable vectors',r['representation_phrase']==x['phrase'] and r['input_sha']==x['input_sha'] and r['z0_sha']==x['z0_sha'] and r['z1_sha']==x['z1_sha'])
        if not r['context_valid']:ck('invalid private context hides scores and fingerprint',r['prediction'] is None and r['prototype_fingerprint'] is None and r['prototype_counts'] is None and (r['prototype_owner']==r['owner'] or r['prototype_private_sha'] is None))
    if r['kind']=='prototype_rebuild':
        ck('actual rebuild only current retained vectors and op',r['rebuilt'] and r['current_only'] and [(x['phrase'],x['op']) for x in r['contributors']]==[(x['phrase'],x['op']) for x in r['bindings']])
        _,ct,fp=make_proto(r['bindings'],'z1');ck('actual rebuilt FP32 sums hash',r['prototype_fingerprint']==fp and r['prototype_counts']==ct)
nb=next(r for r in bound if r['kind']=='summary');nc=[r for r in bound if r['kind']=='check'];ck('native engineering checks actual pass',nb['failed']==0 and nb['passed']==sum(r['status']=='PASS' for r in nc) and nb['unverified']==sum(r['status']=='UNVERIFIED' for r in nc) and not nb['semantic_credit'])
first=next(h for h in held if h['label'] in C);rq=next(r for r in bound if r['kind']=='teacher_request');ans=next(r for r in bound if r['kind']=='teacher_answer')
ck('actual explicit teacher only, D01 removed',rq['question_id']==ans['question_id'] and rq['phrase']==ans['phrase']==first['phrase'] and ans['status']=='accepted' and ans['op']==first['label'] and ans['receipt'] is None and not ans['dispatched'] and all(b['phrase']!=dev[0]['phrase'] for b in ans['bindings']))
fix=next(r for r in bound if r['kind']=='explicit_correction');ck('actual D02 correction current op',fix['status']=='accepted' and fix['phrase']==dev[1]['phrase'] and fix['old_op']==dev[1]['op'] and fix['new_op']!=fix['old_op'] and not fix['private_context_valid'])
receipts=[r for r in bound if r['kind']=='exact_receipt'];ck('actual only explicit exact receipt count',len(receipts)==13 and all(r['dispatched'] and not r['candidate_authority'] and not r['receipt']['confirmed'] and r['receipt']['cost']==0 for r in receipts))
guard=json.loads((root/'shared_model/guard_report.json').read_text())
ck('actual model guard within formal resource cap',guard['exit']==0 and guard['actual_maxrss_kib']<=8*1024**2 and guard['user_cpu_s']+guard['system_cpu_s']<=720 and guard['elapsed_s']<=480 and len(guard['cpu_affinity'])<=4)
for m in M:
 r=whole[m];print(json.dumps({'method':m,'raw_correct':r['raw_top1_correct'],'accepted_correct':r['accepted_correct'],'negative_accepted':r['negative_accepted'],'denial_accepted':r['per_negative']['denial']['accepted'],'wrong_positive':r['wrong_accepted_positive'],'macro_f1':r['macro_f1'],'abstain':r['abstain']}))
for n,v in checks:
 if not v:print('FAIL',n)
print(json.dumps({'checks':len(checks),'passed':sum(v for n,v in checks),'failed':sum(not v for n,v in checks),'native_checks':nb['passed'],'native_unverified':nb['unverified']}))
if not all(v for n,v in checks):sys.exit(1)
