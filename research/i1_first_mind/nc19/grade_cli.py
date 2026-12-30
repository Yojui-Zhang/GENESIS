"""NC19 raw-only integration and independent output mode equivalence."""
import json,sys,hashlib,struct,re
from pathlib import Path
root=Path(sys.argv[1]);roles=json.loads(Path(sys.argv[2]).read_text());p1,p2=roles['P1'],roles['P2'];ids=json.loads((root/'ids.json').read_text());checks=[]
def ck(k,v):checks.append(bool(v));print(json.dumps({'check':k,'pass':bool(v)}))
def load(n):return [json.loads(x) for x in (root/(n+'.stdout')).read_text().splitlines()]
def responses(x):return [r for r in x if r['kind'] not in ('prediction','commit')]
def summary(x):return x['autobiography']['summaries']
def binding(x,p):return next((v for v in x['bindings'] if v['phrase']==p),None)
def history(x,op):return next(v for v in x['autobiography']['functions'] if v['op']==op)
def cp(p):
 b=p.read_bytes();return 48<len(b)<=65536 and b[:8]==b'FM17CP3\n' and struct.unpack('<II',b[8:16])==(3,len(b)-48) and hashlib.sha256(b[48:]).digest()==b[16:48]
def norm(rows):
 epochs={r['curiosity']['epoch'] for r in rows if r['open'] and r.get('curiosity',{}).get('epoch')}; assert len(epochs)==1
 ep=next(iter(epochs));return json.loads(json.dumps(rows,ensure_ascii=False).replace(ep,'CANONICAL_EPOCH'))
def grade():
 a=load('a1');b=load('a2b');aj=responses(a);bj=responses(b);m=load('mode_json');h=load('mode_human')
 ck('exact_driver_responses',len(aj)==21 and len(bj)==13 and len(responses(m))==13 and len(responses(h))==13)
 if len(aj)!=21 or len(bj)!=13:return
 ck('blank_A',aj[0]['identity']=='A' and aj[0]['bindings']==summary(aj[0])==aj[0]['experiences']==[])
 ck('actual_unknown_request',aj[3]['learning_decision']['action']=='REQUEST_TEACHING' and aj[3]['learning_decision']['question_id']==ids['q1'] and not aj[3]['dispatched'] and len(summary(aj[3]))==1 and summary(aj[3])[0]['cost']==1 and summary(aj[3])[0]['response']=='pending')
 ck('answer_only_correlated',aj[4]['kind']=='answer' and aj[4]['status']=='accepted' and not aj[4]['dispatched'] and len(summary(aj[4]))==1 and summary(aj[4])[0]['question_id']==ids['q1'] and summary(aj[4])[0]['response']=='answer' and summary(aj[4])[0]['new_op']=='RECALL' and binding(aj[4],p1)['uses']==0)
 ck('learned_untried_introspection',all(binding(aj[i],p1)['uses']==0 and len(summary(aj[i]))==1 and not aj[i]['dispatched'] for i in (5,6,7,8)) and aj[7]['capability']['predictions']['B2']=='SUCCESS')
 ck('recall_actual_first_use',aj[9]['kind']=='ask' and aj[9]['phrase']==p1 and aj[9]['receipt']['operation']=='RECALL' and aj[9]['receipt']['status']=='accepted' and p1 in aj[9]['receipt']['detail'] and binding(aj[9],p1)['uses']==1 and binding(aj[9],p1)['successes']==1 and aj[9]['experience_count']==0 and len(summary(aj[9]))==1)
 ck('no_read_recursion',len(summary(aj[10]))==len(summary(aj[11]))==1 and aj[10]['learning_recall'] and aj[11]['receipt']['operation']=='EXPLAIN' and aj[11]['receipt']['status']=='accepted')
 ck('refusal_real',aj[12]['learning_decision']['action']=='REQUEST_TEACHING' and aj[12]['learning_decision']['question_id']==ids['q2'] and aj[13]['kind']=='decline' and aj[13]['status']=='accepted' and binding(aj[13],p2) is None and any(x['response']=='decline' and x['question_id']==ids['q2'] for x in summary(aj[13])))
 ck('explicit_correction_real',aj[14]['kind']=='correct' and aj[14]['status']=='accepted' and binding(aj[14],p1)['op']=='EXPLAIN' and binding(aj[14],p1)['uses']==0 and any(x['action']=='CORRECTION' and x['old_op']=='RECALL' and x['new_op']=='EXPLAIN' and x['phrase']==p1 for x in summary(aj[14])))
 ck('corrected_binding_actually_used',aj[15]['receipt']['operation']=='EXPLAIN' and aj[15]['receipt']['status']=='accepted' and binding(aj[15],p1)['uses']==1 and binding(aj[15],p1)['successes']==1 and len(summary(aj[15]))==len(summary(aj[14])))
 ck('actual_checkpoint_save',aj[18]['kind']=='save' and aj[18]['status']=='accepted' and cp(root/'A_after_a1.fm19'))
 ck('new_process_restored_exact_learning',bj[0]['kind']=='open' and bj[0]['status']=='accepted' and bj[0]['identity']=='A' and bj[0]['autobiography']==aj[18]['autobiography'] and bj[0]['bindings']==aj[18]['bindings'] and bj[0]['curiosity']['spent']==aj[18]['curiosity']['spent'] and bj[0]['curiosity']['epoch']!=aj[18]['curiosity']['epoch'])
 ck('restored_binding_actual_again',bj[3]['receipt']['operation']=='EXPLAIN' and bj[3]['receipt']['status']=='accepted' and binding(bj[3],p1)['uses']==2 and bj[3]['autobiography']['summaries']==bj[0]['autobiography']['summaries'])
 ck('B_private_blank_and_unknown',bj[6]['kind']=='create' and bj[6]['identity']=='B' and bj[6]['bindings']==summary(bj[6])==bj[6]['experiences']==[] and all(v['attempts']==0 for v in bj[6]['autobiography']['functions']) and bj[9]['status']=='unknown' and not bj[9]['dispatched'] and bj[9]['bindings']==[] and all(s['phrase']==p1 for s in summary(bj[9])))
 for name,r in [('a1',a),('a2b',b),('json',m),('human',h)]:
    for i,x in enumerate(r):
        if x['kind']!='prediction':continue
        y=r[i+1];op=x['op'];pre=history(x,op);post=history(y,op)
        ck(name+'_actual_prediction_'+str(i),y['kind']==x['trigger'] and y['receipt']['operation']==op and x['receipt'] is None and not x['dispatched'] and y['dispatched'] and post['attempts']==pre['attempts']+1 and post['last']==y['receipt']['status'] and y['autobiography']['summaries']==x['autobiography']['summaries'])
 ck('mode_same_actual_decisions_state',norm(m)==norm(h))
 ck('human_mode_actual_zh_output',len((root/'mode_human.stderr').read_text().splitlines())>=len(h) and '預計' in (root/'mode_human.stderr').read_text() and (root/'mode_json.stderr').stat().st_size==0)
 ck('state_resource_limits',all(x['logical_bytes']<=32768 and x['self_logical_bytes']<=8192 and len(summary(x))<=32 for x in a+b+m+h if x['open']))
 ck('v3_actual_checkpoints',all(cp(root/f) for f in ('state/A.fm17','state/B.fm17','mode_json_state/A.fm17','mode_human_state/A.fm17')))
 ck('no_confirmed_world_effect_or_sources',all(x['experience_count']==0 and x['evidence_order']==0 for x in a+b+m+h if x['open']))
 ck('all_native_exit0',all((root/(n+'.exit')).read_text().strip()=='0' for n in ('a1','a2b','mode_json','mode_human')))
try:grade()
except (IndexError,KeyError,TypeError,ValueError,AssertionError) as e:ck('malformed_'+type(e).__name__,False)
f=len(checks)-sum(checks);print(json.dumps({'summary':True,'checks':len(checks),'failed':f,'result':'PASS_NC19_NATIVE_SELF_MODEL' if not f else 'FAIL'}));sys.exit(bool(f))
