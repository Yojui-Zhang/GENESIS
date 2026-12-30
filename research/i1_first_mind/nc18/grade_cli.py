"""External raw-only grade of the preregistered actual native two-process demo."""
import json,sys,struct,hashlib
from pathlib import Path
root=Path(sys.argv[1]); r=json.loads(Path(sys.argv[2]).read_text()); p1,p2,p3,p4=(r[k] for k in ('P1','P2','P3','P4')); ids=json.loads((root/'ids.json').read_text()); q1,q2,q3,q4,qb=(ids[k] for k in ('q1','q2','q3','q4','qb')); checks=[]
def ck(k,v):checks.append(bool(v));print(json.dumps({'check':k,'pass':bool(v)}))
def load(n):return [json.loads(x) for x in (root/(n+'.stdout')).read_text().splitlines()]
def cur(x):return x['curiosity']
def need(x,p):return next((n for n in cur(x)['needs'] if n['phrase']==p),None)
def bind(x):return {v['phrase']:v['op'] for v in x['bindings']}
def ask(x,p,act):return x['kind']=='ask' and x['phrase']==p and x['learning_decision']['action']==act

def request(x,p,q,spent,rem):return ask(x,p,'REQUEST_TEACHING') and not x['dispatched'] and x['receipt'] is None and x['learning_decision']['question_id']==q and cur(x)['pending_id']==q and cur(x)['spent']==spent and cur(x)['remaining']==rem

def cp(path):
    b=path.read_bytes();return 48<len(b)<=65536 and b[:8]==b'FM17CP2\n' and struct.unpack('<II',b[8:16])==(2,len(b)-48) and hashlib.sha256(b[48:]).digest()==b[16:48]
def grade():
    a=load('a1');b=load('a2b');ck('L12_exact_native_rows',len(a)==23 and len(b)==18)
    if len(a)!=23 or len(b)!=18:return
    ck('L01_blank_A',a[0]['identity']=='A' and a[0]['bindings']==a[0]['experiences']==a[0]['known_sources']==[] and cur(a[0])['needs']==[] and cur(a[0])['spent']==0)
    ck('L02_first_actual_request',request(a[3],p1,q1,1,3) and a[3]['learning_decision']['budget_before']==4)
    ck('L02_pending_duplicate_no_charge',ask(a[4],p1,'DEFER') and cur(a[4])['pending_id']==q1 and cur(a[4])['spent']==1 and cur(a[4])['remaining']==3 and need(a[4],p1)['seen']==2 and not a[4]['dispatched'])
    ck('L07_wrong_id_preserves',a[5]['kind']=='answer' and a[5]['status']=='rejected' and cur(a[5])==cur(a[4]) and bind(a[5])=={})
    ck('L04_answer_only_no_retroexecution',a[6]['status']=='accepted' and a[6]['kind']=='answer' and a[6]['question_id']==q1 and not a[6]['dispatched'] and a[6]['receipt'] is None and bind(a[6])=={p1:'STATUS'} and cur(a[6])['spent']==1 and not cur(a[6])['pending_id'] and a[6]['experience_count']==0)
    ck('L07_duplicate_answer_rejected',a[7]['status']=='rejected' and cur(a[7])==cur(a[6]) and bind(a[7])==bind(a[6]))
    ck('L05_later_actual_function',ask(a[8],p1,'EXECUTE_KNOWN') and a[8]['dispatched'] and a[8]['receipt']['operation']=='STATUS' and a[8]['receipt']['status']=='accepted' and not a[8]['receipt']['confirmed'])
    ck('L06_teacher_refusal',request(a[9],p2,q2,2,2) and a[10]['kind']=='decline' and a[10]['status']=='accepted' and need(a[10],p2)['state']=='declined' and p2 not in bind(a[10]) and cur(a[10])['spent']==2 and not cur(a[10])['pending_id'] and not a[11]['dispatched'] and cur(a[11])['spent']==2)
    ck('L03_reserve_then_actual_request',ask(a[12],p3,'RETAIN_UNKNOWN') and cur(a[12])['remaining']==2 and request(a[13],p3,q3,3,1) and a[13]['learning_decision']['seen']==2)
    ck('L07_cancel_no_refund_or_requery',a[14]['kind']=='cancel' and a[14]['status']=='accepted' and need(a[14],p3)['state']=='cancelled' and cur(a[14])['remaining']==1 and cur(a[15])['spent']==3 and not a[15]['dispatched'])
    ck('L03_final_pending_budget_exhausted',ask(a[16],p4,'RETAIN_UNKNOWN') and request(a[17],p4,q4,4,0) and a[18]['kind']=='pending' and cur(a[18])['pending_id']==q4 and a[20]['kind']=='save' and a[20]['status']=='accepted')
    ck('L09_saved_A_real_checkpoint',cp(root/'A_after_a1.fm18') and a[20]['bindings']==a[6]['bindings'] and a[20]['experience_count']==0 and a[20]['evidence_order']==0)
    ck('L10_restart_invalidates_no_cost',b[0]['kind']=='open' and b[0]['status']=='accepted' and b[0]['identity']=='A' and bind(b[0])=={p1:'STATUS'} and cur(b[0])['epoch']!=cur(a[20])['epoch'] and cur(b[0])['spent']==4 and cur(b[0])['remaining']==0 and not cur(b[0])['pending_id'] and need(b[0],p4)['state']=='expired')
    ck('L10_stale_answer_reject',b[2]['kind']=='answer' and b[2]['question_id']==q4 and b[2]['status']=='rejected' and cur(b[2])==cur(b[1]) and bind(b[2])=={p1:'STATUS'})
    ck('L09_restored_known_word_used',ask(b[3],p1,'EXECUTE_KNOWN') and b[3]['dispatched'] and b[3]['receipt']['operation']=='STATUS' and b[3]['receipt']['status']=='accepted' and cur(b[3])['spent']==4)
    ck('L03_no_automatic_requery_after_restart',not b[4]['dispatched'] and cur(b[4])['spent']==4 and cur(b[4])['remaining']==0 and not cur(b[4])['pending_id'] and need(b[4],p4)['state']=='expired')
    ck('L08_B_independent',b[7]['kind']=='create' and b[7]['identity']=='B' and b[7]['status']=='accepted' and bind(b[7])=={} and cur(b[7])['needs']==[] and cur(b[7])['spent']==0 and b[7]['experiences']==b[7]['known_sources']==[])
    ck('L08_cross_identity_answer_rejected',b[10]['kind']=='answer' and b[10]['status']=='rejected' and b[10]['question_id']==q4 and bind(b[10])=={} and cur(b[10])['spent']==0)
    ck('L08_same_word_B_still_unknown',request(b[13],p1,qb,1,3) and qb!=q1 and qb.startswith('B:') and bind(b[13])=={} and b[14]['kind']=='cancel' and b[14]['status']=='accepted' and b[15]['kind']=='save' and b[15]['status']=='accepted')
    ck('L11_exact_all_request_and_reply_counts',len({q1,q2,q3,q4,qb})==5 and all(q.startswith('A:') for q in (q1,q2,q3,q4)) and sum((x.get('learning_decision') or {}).get('action')=='REQUEST_TEACHING' for x in a+b)==5 and sum(x['kind']=='answer' and x['status']=='accepted' for x in a+b)==1 and sum(x['kind']=='decline' and x['status']=='accepted' for x in a+b)==1 and sum(x['kind']=='cancel' and x['status']=='accepted' for x in a+b)==2)
    ck('L11_no_unauthorized_effect',all(not (x.get('receipt') or {}).get('confirmed',False) for x in a+b) and all(x['experience_count']==0 and x['evidence_order']==0 for x in a+b if x['open']))
    ck('L03_private_resources',all(x['logical_bytes']<=32768 and cur(x)['logical_bytes']<=4096 and len(cur(x)['needs'])<=8 and cur(x)['remaining']+cur(x)['spent']<=4 for x in a+b if x['open']))
    ck('L09_A_B_distinct_valid_checkpoints',cp(root/'state/A.fm17') and cp(root/'state/B.fm17') and (root/'state/A.fm17').read_bytes()!=(root/'state/B.fm17').read_bytes())
    ck('L12_native_processes_exit0',all((root/(n+'.exit')).read_text().strip()=='0' for n in ('a1','a2b')))
try:grade()
except (IndexError,KeyError,TypeError,ValueError) as e:ck('malformed_'+type(e).__name__,False)
f=len(checks)-sum(checks);print(json.dumps({'summary':True,'checks':len(checks),'failed':f,'result':'PASS_NC18_NATIVE_INTERACTION' if not f else 'FAIL'}));sys.exit(bool(f))
