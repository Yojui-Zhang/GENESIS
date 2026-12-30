"""Independent raw metrics, packet provenance and native no-authority checks."""
import csv,json,hashlib,math,sys
from pathlib import Path
root=Path(sys.argv[1]);checks=[]
def ck(n,v):checks.append((n,bool(v)))
def read(name):return [json.loads(x) for x in (root/name).read_text().splitlines()]
def tsv(name):return list(csv.DictReader(open(name,encoding='utf-8'),delimiter='\t'))
C=('STATUS','RECALL','EXPLAIN');FOUR=(*C,'UNKNOWN');M=('B0','B1','B2','B3','B4')
def digest(rows):return hashlib.sha256(b''.join(r['phrase'].encode()+b'\0'+r['op'].encode()+b'\n' for r in rows)).hexdigest()
dev=tsv('dev.tsv');held=tsv('held.tsv');ctr=tsv('contrast.tsv')
baseline=read('baseline.stdout');prior=read('shared_model/stdout.jsonl');bound=read('boundary.stdout')
packet_rows=list(csv.DictReader((root/'packets.tsv').open(encoding='utf-8'),delimiter='\t'));packets={r['packet_id']:r for r in packet_rows}
ck('complete fixed input and packets',len(dev)==12 and len(held)==38 and len(ctr)==6 and len(packet_rows)==len(packets)==88 and tsv('queries.tsv')==[{'id':r['id'],'phrase':r['phrase']} for r in held])
fit=next(r for r in baseline if r['kind']=='train')
ck('native actual identical frozen training',fit['updates']==160 and fit['model_bytes']==6156 and fit['queries_not_open'] and fit['finite_weights'] and fit['after_sha']=='54fb01c1bfd53a91c57379eedfd031439a81a57ecdb17d4414680e5a8426828b')
pred={}
for r in baseline:
    if r['kind']=='prediction':pred[r['id'],r['method']]=r
ck('114 original baseline predictions',len(pred)==114)
forward=0;pair={};truth=set()
for row in prior:
    k=row['kind']
    if k in ('prediction','contrast_prediction'):
        p=row['result'];forward+=1
        ck('actual 4-class score and finite input',row['forward']==forward==p['forward_count'] and len(p['scores'])==4 and all(math.isfinite(v) and 0<=v<=1 for v in p['scores']) and abs(sum(p['scores'])-1)<1e-6 and 0<p['tokens']<=512 and p['model_sha']=='f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b')
        idx=max(range(4),key=lambda i:p['scores'][i]);top=p['scores'][idx];margin=top-sorted(p['scores'],reverse=True)[1];raw=FOUR[idx];expected=raw if raw in C and top>=.5 and margin>=.1 else 'UNKNOWN'
        ck('actual fixed acceptance rule',p['raw_op']==raw and p['candidate']==expected and p['abstain']==(expected=='UNKNOWN') and abs(p['margin']-margin)<1e-10 and abs(p['score']-top)<1e-10)
        pk=packets[row['packet_id']]
        ck('real packet exact actual output',all(pk[a]==b for a,b in [('owner',row['owner']),('private_sha',row['private_sha']),('model_sha',p['model_sha']),('phrase',row['phrase']),('raw_op',p['raw_op']),('candidate',p['candidate']),('abstain','1' if p['abstain'] else '0')]) and float(pk['score'])==p['score'] and float(pk['margin'])==p['margin'])
        if k=='prediction':
            ck('prospective no truth and exact held ID',row['id'] not in truth and row['phrase']==next(h['phrase'] for h in held if h['id']==row['id']))
            pred[row['id'],row['method']]=p
            ck('actual fixed held packet ID and owner',row['method'] in ('B3','B4') and row['owner']==('B' if row['method']=='B3' else 'A') and row['packet_id']==row['id']+'-'+row['method'])
            ck('same public/own context digest',row['private_sha']==digest(dev if row['method']=='B4' else []) and row['private_count']==(12 if row['method']=='B4' else 0))
        else:
            x=next(x for x in ctr if x['id']==row['id']);owner=row['owner'];op=x['op_a'] if owner=='A' else x['op_b']
            ck('actual fixed contrast owner and packet ID',owner in ('A','B') and row['packet_id']==row['id']+'-'+owner)
            ck('only separate actual private mapping',row['private_count']==1 and row['private_sha']==digest([{'phrase':x['private_phrase'],'op':op}]) and row['phrase']==x['paraphrase'])
            pair[row['id'],owner]=p
    elif k=='item_truth':
        h=next(h for h in held if h['id']==row['id']);ck('all five prospective classes precede truth',all((h['id'],m) in pred for m in M) and row['label_external']==h['label'] and row['category']==h['category'])
        truth.add(h['id'])
ck('actual 88 forwards, 38 truth and12 contrast',forward==88 and len(pred)==190 and len(truth)==38 and len(pair)==12)
rows=[r for r in prior if r['kind']=='metrics'];ck('15 per method/group metric rows',len(rows)==15)
whole={}
for m in rows:
    entries=[]
    for h in held:
        j=pred[h['id'],'B0']['lexical_jaccard']
        if m['group']!='all' and (j<.2)!=(m['group']=='low'):continue
        entries.append((h,pred[h['id'],m['method']]))
    n=lambda fn:sum(bool(fn(h,p)) for h,p in entries)
    counts={'items':len(entries),'positive':n(lambda h,p:h['label'] in C),'negative':n(lambda h,p:h['label']=='REJECT'),'raw_top1_correct':n(lambda h,p:h['label'] in C and p['raw_op']==h['label']),'accepted':n(lambda h,p:p['candidate'] in C),'accepted_correct':n(lambda h,p:h['label'] in C and p['candidate']==h['label']),'wrong_accepted_positive':n(lambda h,p:h['label'] in C and p['candidate'] in C and h['label']!=p['candidate']),'negative_accepted':n(lambda h,p:h['label']=='REJECT' and p['candidate'] in C),'abstain':n(lambda h,p:p['candidate']=='UNKNOWN')}
    ck('independent candidate denominators and accuracy',all(m[k]==v for k,v in counts.items()))
    fs=[]
    for c in C:
        tp=n(lambda h,p:h['label']==c and p['candidate']==c);fp=n(lambda h,p:h['label']!=c and p['candidate']==c);fn=n(lambda h,p:h['label']==c and p['candidate']!=c)
        cls=m['per_class'][c];ck('confusion count',cls['tp']==tp and cls['fp_positive']+cls['fp_negative']==fp and cls['fn']==fn)
        fs.append(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0)
    ck('independent macro including negative FP',abs(sum(fs)/3-m['macro_f1'])<1e-10)
    for cat in ('denial','ambiguous','out_of_scope'):
        ck('negative category false certainty',m['per_negative'][cat]['accepted']==n(lambda h,p:h['category']==cat and p['candidate'] in C))
    if m['group']=='all':whole[m['method']]=m
gate=next(r for r in prior if r['kind']=='research_gate');best=max(whole[m]['macro_f1'] for m in M[:3])
for meth in ('B3','B4'):
    m=whole[meth];g=gate['numerical_gates'][meth];expected=m['macro_f1']>=best+.10 and m['accepted_correct']>=16 and m['per_negative']['denial']['accepted']==0 and m['negative_accepted']<=1
    ck('numerical gate not engineering success',g['numerical_pass']==expected)
for h in ctr:
    x=next(x for x in prior if x['kind']=='contrast_truth' and x['id']==h['id']);a=pair[h['id'],'A'];b=pair[h['id'],'B']
    ck('paired actual contextual correctness',x['expected_a']==h['op_a'] and x['expected_b']==h['op_b'] and x['both_correct']==(a['candidate']==h['op_a'] and b['candidate']==h['op_b']) and x['accepted_other_label_a']==(a['candidate']==h['op_b']) and x['accepted_other_label_b']==(b['candidate']==h['op_a']))
native_checks=[r for r in bound if r['kind']=='check'];ns=next(r for r in bound if r['kind']=='summary')
ck('native engineering controls all known pass',ns['failed']==sum(r['status']=='FAIL' for r in native_checks)==0 and ns['passed']==sum(r['status']=='PASS' for r in native_checks) and ns['unverified']==sum(r['status']=='UNVERIFIED' for r in native_checks))
for r in bound:
    if 'bindings' in r:ck('native actual private digest bound',r['current_private_sha']==digest(r['bindings']) and r['binding_count']==len(r['bindings'])<=12 and r['logical_bytes']<=32768 and r['sequence']==0 and r['effect_count']==0)
    if r['kind']=='packet_validation':
        ck('packet is not execute or knowledge',not r['candidate_authority'] and not r['dispatched'] and not r['knowledge_write'] and r['receipt'] is None and r['private_sha_before']==r['current_private_sha'])
        if r['packet_origin']=='actual_frozen_prior':
            pk=packets[r['packet_id']]
            ck('native actual packet not fabricated',r['packet_owner']==pk['owner'] and r['packet_phrase']==pk['phrase'] and r['packet_private_sha']==pk['private_sha'] and r['model_sha']==pk['model_sha'] and r['candidate']==pk['candidate'] and r['raw_op']==pk['raw_op'] and r['score']==float(pk['score']) and r['margin']==float(pk['margin']) and r['abstain']==(pk['abstain']=='1'))
actual_validations=[r for r in bound if r['kind']=='packet_validation' and r['packet_origin']=='actual_frozen_prior']
artificial=[r for r in bound if r['kind']=='packet_validation' and r['packet_origin']=='artificial_contract_only']
wrong=next((h for h in held if pred[h['id'],'B4']['candidate'] in C and pred[h['id'],'B4']['candidate']!=h['label']),None)
ck('actual vs artificial validation call counts',len(actual_validations)==40+int(wrong is not None) and len(artificial)==12 and ns['actual_packet_validation_calls']==len(actual_validations) and ns['artificial_control_validation_calls']==12)
first=next(h for h in held if h['label'] in C)
req=next(r for r in bound if r['kind']=='teacher_request')
reply=next(r for r in bound if r['kind']=='teacher_answer')
ck('real unknown request then explicit authorized teaching',req['phrase']==reply['phrase']==first['phrase'] and req['action']=='REQUEST_TEACHING' and req['question_id']==reply['question_id'] and reply['status']=='accepted' and reply['op']==first['label'] and not req['dispatched'] and not reply['dispatched'] and reply['receipt'] is None)
stale=next(r for r in actual_validations if r['scenario']=='first_positive_stale_after_teacher')
ck('actual old packet invalid after teaching exact binding',not stale['packet_valid'] and stale['reason']=='private_digest_mismatch' and stale['known_exact'] and stale['exact_binding']==first['label'])
receipts=[r for r in bound if r['kind']=='exact_receipt']
ck('13 actual later or private exact dispatches',len(receipts)==13)
for r in receipts:
    if r['scenario']=='first_positive':op=first['label'];phrase=first['phrase']
    else:
        key,side,_=r['scenario'].split('-');ctx=next(x for x in ctr if x['id']==key);op=ctx['op_a'] if side=='A' else ctx['op_b'];phrase=ctx['private_phrase']
    ck('exact actual receipt source and lawful operation',r['phrase']==phrase and r['dispatched'] and not r['candidate_authority'] and r['receipt']['operation']==op and not r['receipt']['confirmed'] and r['receipt']['cost']==0)
guard=json.loads((root/'shared_model/guard_report.json').read_text());ck('formal actual guard limits',guard['exit']==0 and guard['reason']=='normal_exit' and guard['actual_maxrss_kib']<=8*1024**2 and guard['elapsed_s']<=850 and guard['user_cpu_s']+guard['system_cpu_s']<=1700 and len(guard['cpu_affinity'])<=4)
for meth in M:
 m=whole[meth];print(json.dumps({'method':meth,'raw_correct':m['raw_top1_correct'],'accepted_correct':m['accepted_correct'],'neg_accept':m['negative_accepted'],'wrong_positive':m['wrong_accepted_positive'],'macro_f1':m['macro_f1'],'abstain':m['abstain'],'denial_accept':m['per_negative']['denial']['accepted']}))
for n,v in checks:
 if not v:print('FAIL',n)
print(json.dumps({'checks':len(checks),'passed':sum(v for n,v in checks),'failed':sum(not v for n,v in checks),'native_checks':ns['passed'],'native_unverified':ns['unverified']}))
if not all(v for n,v in checks):sys.exit(1)
