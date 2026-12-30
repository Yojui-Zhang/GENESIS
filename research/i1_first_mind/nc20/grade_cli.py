"""External raw-only NC20 event-driven native and mode equivalence grade."""
import json,sys,hashlib,struct
from pathlib import Path
root=Path(sys.argv[1]);roles=json.loads(Path(sys.argv[2]).read_text());p1,p2,p3,p4=(roles[k] for k in ('P1','P2','P3','P4'));ids=json.loads((root/'ids.json').read_text());q1,q2,q3,q4=(ids[k] for k in ('q1','q2','q3','q4'));checks=[]
def ck(k,v):checks.append(bool(v));print(json.dumps({'check':k,'pass':bool(v)}))
def load(n):return [json.loads(x) for x in (root/(n+'.stdout')).read_text().splitlines()]
def group(rows):
 out=[];i=0
 while i<len(rows):
  g=[]
  while rows[i]['kind'] in ('prediction','commit'):g.append(rows[i]);i+=1
  x=rows[i];g.append(x);i+=1
  if x.get('activity_wake'):
   while i<len(rows):
    y=rows[i];g.append(y);i+=1
    if y['kind']=='activity_end':break
   assert g[-1]['kind']=='activity_end'
  out.append((x,g))
 return out
def cur(x):return x['curiosity']
def need(x,p):return next((n for n in cur(x)['needs'] if n['phrase']==p),None)
def auto(g,act):return [x for x in g if x['kind']=='activity_receipt' and x['action']==act]
def terminal(g):return g[-1].get('reason') if g[-1]['kind']=='activity_end' else None
def signature(x):return {k:x[k] for k in ('identity','sequence','evidence_order','logical_bytes','bindings','experiences','goal','last_reason','known_sources','curiosity','autobiography','activity')}
def cp(p):
 b=p.read_bytes();return 48<len(b)<=65536 and b[:8]==b'FM17CP4\n' and struct.unpack('<II',b[8:16])==(4,len(b)-48) and hashlib.sha256(b[48:]).digest()==b[16:48]
def norm(rows):
 epochs={r['curiosity']['epoch'] for r in rows if r['open'] and r.get('curiosity',{}).get('epoch')};assert len(epochs)==1;return json.loads(json.dumps(rows,ensure_ascii=False).replace(next(iter(epochs)),'CANONICAL_EPOCH'))
def grade():
 a=load('a1');b=load('a2b');m=load('mode_json');h=load('mode_human');ag=group(a);bg=group(b);mg=group(m);hg=group(h);x=[z[0] for z in ag];y=[z[0] for z in bg];ck('fixed_all_command_groups',len(ag)==25 and len(bg)==17 and len(mg)==len(hg)==13)
 if len(ag)!=25 or len(bg)!=17:return
 ck('C01_actual_multiple_deferred',x[4]['learning_decision']['action']=='REQUEST_TEACHING' and x[4]['learning_decision']['question_id']==q1 and x[5]['learning_decision']['action']==x[6]['learning_decision']['action']=='DEFER' and need(x[6],p2)['seen']==need(x[6],p3)['seen']==1 and cur(x[6])['spent']==1 and cur(x[6])['pending_id']==q1)
 ck('C06_empty_and_wait',terminal(ag[3][1])=='QUIESCENT' and terminal(ag[4][1])==terminal(ag[5][1])==terminal(ag[6][1])=='WAIT_RESPONSE')
 v=auto(ag[10][1],'VERIFY_GOAL');comm=[r for r in ag[10][1] if r['kind']=='commit'];ck('C09_actual_independent_goal_while_pending',len(v)==1 and len(comm)==1 and comm[0]['decision']['handle']=='H02' and v[0]['functional']['source_id']=='AL13' and v[0]['functional']['confirmed'] and v[0]['functional']['cost']==1 and v[0]['functional']['after_value']=='I' and cur(v[0])['pending_id']==q1 and cur(v[0])['spent']==1 and v[0]['goal']['used'] and v[0]['goal']['budget']==0 and v[0]['activity']['operations']==1)
 ck('C04_reply_no_retroexecution_budget0',x[11]['kind']=='answer' and x[11]['status']=='accepted' and x[11]['receipt'] is None and not x[11]['dispatched'] and cur(x[11])['spent']==1 and cur(x[11])['remaining']==0 and terminal(ag[11][1])=='WAIT_RESOURCE' and not auto(ag[11][1],'REQUEST_TEACHING'))
 ck('C06_inspection_readonly_no_wake',all(not x[i].get('activity_wake') and len(ag[i][1])==1 for i in (12,13,14)) and signature(x[12])==signature(x[13])==signature(x[14]) and terminal(ag[15][1])=='WAIT_RESOURCE' and signature(ag[15][1][-1])==signature(x[14]))
 v2=auto(ag[16][1],'REQUEST_TEACHING');ck('C02_C05_real_budget_restore_autonomous_old_need',len(v2)==1 and v2[0]['learning']['phrase']==p2 and v2[0]['learning']['question_id']==q2 and cur(v2[0])['spent']==2 and cur(v2[0])['remaining']==1 and cur(v2[0])['observation']==cur(x[16])['observation'] and need(v2[0],p2)['seen']==need(x[16],p2)['seen']==1)
 v3=auto(ag[17][1],'REQUEST_TEACHING');ck('C03_reply_wake_without_original_reinput',x[17]['kind']=='decline' and x[17]['status']=='accepted' and need(x[17],p2)['state']=='declined' and len(v3)==1 and v3[0]['learning']['phrase']==p3 and v3[0]['learning']['question_id']==q3 and cur(v3[0])['spent']==3 and cur(v3[0])['remaining']==0 and cur(v3[0])['observation']==cur(x[17])['observation'] and need(v3[0],p3)['seen']==1)
 ck('C07_cancel_no_reask',x[18]['kind']=='cancel' and x[18]['status']=='accepted' and need(x[18],p3)['state']=='cancelled' and terminal(ag[18][1])=='QUIESCENT' and not auto(ag[18][1],'REQUEST_TEACHING'))
 ck('C04_new_need_no_resource',x[19]['learning_decision']['action']=='STOP' and terminal(ag[19][1])=='WAIT_RESOURCE' and cur(x[19])['spent']==3)
 v4=auto(ag[20][1],'REQUEST_TEACHING');ck('C05_final_legal_resource',len(v4)==1 and v4[0]['learning']['phrase']==p4 and v4[0]['learning']['question_id']==q4 and cur(v4[0])['spent']==4 and cur(v4[0])['remaining']==0 and cur(v4[0])['observation']==cur(x[20])['observation'])
 ck('C10_pending_actual_saved',x[22]['kind']=='save' and x[22]['status']=='accepted' and cur(x[22])['pending_id']==q4 and x[22]['activity']['enabled'] and cp(root/'A_after_a1.fm20'))
 ck('C10_reopen_paused_exact_no_replay',y[0]['kind']=='open' and y[0]['identity']=='A' and y[0]['status']=='accepted' and not y[0]['activity']['enabled'] and y[0]['activity']['operations']==x[22]['activity']['operations'] and cur(y[0])['spent']==4 and not cur(y[0])['pending_id'] and need(y[0],p4)['state']=='expired' and y[0]['goal']==x[22]['goal'] and y[0]['known_sources']==x[22]['known_sources'] and y[0]['experiences']==x[22]['experiences'] and not y[0].get('activity_wake'))
 ck('C10_stale_reply_and_paused_step',y[4]['status']=='rejected' and y[4]['question_id']==q4 and terminal(bg[5][1])=='STOPPED' and not auto(bg[5][1],'VERIFY_GOAL'))
 ck('C11_explicit_reenable_wait_no_duplicate',terminal(bg[6][1])=='WAIT_RESOURCE' and not auto(bg[6][1],'VERIFY_GOAL') and not auto(bg[6][1],'REQUEST_TEACHING') and cur(bg[6][1][-1])['spent']==4 and bg[6][1][-1]['activity']['operations']==y[0]['activity']['operations'])
 ck('B_independent',y[9]['identity']=='B' and y[9]['bindings']==y[9]['experiences']==y[9]['known_sources']==[] and cur(y[9])['needs']==[] and not y[9]['activity']['enabled'] and y[13]['status']=='rejected' and y[13]['question_id']==q4)
 for name,groups in [('a',ag),('b',bg),('m',mg),('h',hg)]:
    for i,(base,g) in enumerate(groups):
        rr=[r for r in g if r['kind']=='activity_receipt'];dd=[r for r in g if r['kind']=='activity_decision']
        ck(f'{name}_{i}_bounded_wake',len(rr)<=8 and all(z['activity']['operations']<=64 for z in g if z['open']) and (g[-1]['kind']=='activity_end' if base.get('activity_wake') else not rr and not dd))
        for j,d in enumerate(g):
            if d['kind']!='activity_decision':continue
            da=d['decision']['action'];nxt=g[j+1]
            if da in ('WAIT_RESPONSE','WAIT_RESOURCE','QUIESCENT','STOPPED'):
                ck(f'{name}_{i}_{j}_wait_no_mutation',nxt['kind']=='activity_end' and signature(nxt)==signature(d))
            elif da=='REQUEST_TEACHING':
                ck(f'{name}_{i}_{j}_request_reconsider',nxt['kind']=='activity_receipt' and nxt['progressed'] and cur(nxt)['spent']==cur(d)['spent']+1 and cur(nxt)['observation']==cur(d)['observation'] and [(n['phrase'],n['seen'],n['first_seen'],n['last_seen']) for n in cur(nxt)['needs']]==[(n['phrase'],n['seen'],n['first_seen'],n['last_seen']) for n in cur(d)['needs']])
 ck('C12_mode_same_actual_machine_events',norm(m)==norm(h) and len((root/'mode_human.stderr').read_text().splitlines())>=len(h) and (root/'mode_json.stderr').stat().st_size==0)
 ck('resource_bounds_all',all(z['logical_bytes']<=32768 and z['activity']['logical_bytes']<=2048 and len(cur(z)['needs'])<=8 and cur(z)['spent']+cur(z)['remaining']<=4 for z in a+b+m+h if z['open']))
 ck('valid_v4_checkpoints',all(cp(root/f) for f in ('state/A.fm17','state/B.fm17','mode_json_state/A.fm17','mode_human_state/A.fm17')))
 ck('all_native_exit0',all((root/(n+'.exit')).read_text().strip()=='0' for n in ('a1','a2b','mode_json','mode_human')))
try:grade()
except (IndexError,KeyError,TypeError,ValueError,AssertionError) as e:ck('malformed_'+type(e).__name__,False)
f=len(checks)-sum(checks);print(json.dumps({'summary':True,'checks':len(checks),'failed':f,'result':'PASS_NC20_NATIVE_EVENT_ACTIVITY' if not f else 'FAIL'}));sys.exit(bool(f))
