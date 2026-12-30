"""NC17 single-batch external grade on archived native JSONL/checkpoints only."""
import hashlib,json,struct,sys
from pathlib import Path
root=Path(sys.argv[1]); p=json.loads(Path(sys.argv[2]).read_text()); checks=[]
def ck(name,test):
    checks.append(bool(test));print(json.dumps({'check':name,'pass':bool(test)}))
def rows(name):return [json.loads(x) for x in (root/(name+'.stdout')).read_text().splitlines()]
keys=('identity','sequence','evidence_order','logical_bytes','pending','bindings','experience_count','experiences','goal','last_reason','known_sources')
def state(r):return {k:r[k] for k in keys}
def binds(r):return {b['phrase']:b['op'] for b in r['bindings']}
def raw_call(r,phrase,op,success=True):
    return r['kind']=='ask' and r['phrase']==phrase and r['dispatched'] and r['receipt']['operation']==op and (not success or r['status']=='accepted')
def unknown(r,phrase):return r['kind']=='ask' and r['phrase']==phrase and r['status']=='unknown' and r['dispatched'] is False and r['receipt'] is None
def confirmed(r,op):return r['status']=='accepted' and r['receipt']['confirmed'] is True and r['receipt']['operation']==op
def valid_cp(path):
    d=path.read_bytes();return 48<len(d)<=65536 and d[:8]==b'FM17CP1\n' and struct.unpack('<II',d[8:16])==(1,len(d)-48) and hashlib.sha256(d[48:]).digest()==d[16:48]
def grade():
    a=rows('a1'); b=rows('a2b'); v=rows('valid')
    ck('I14_exact_raw_counts',len(a)==29 and len(b)==18 and len(v)==5)
    if len(a)!=29 or len(b)!=18 or len(v)!=5:return
    ck('one_commit_only',sum(r['kind']=='commit' for r in a+b+v)==1 and a[19]['kind']=='commit')
    a1=a[:19]+a[20:];c=a[19]; P1,P2,P3,P4,P5,U=(p[k] for k in ('P1','P2','P3','P4','P5','U1'))
    expected_a=['create','status','teach','ask','teach','ask','teach','teach','teach','ask','teach','ask','correct','ask','learn','learn','ask','goal','budget','ask','recall','why','status','ask','ask','save','close','quit']
    expected_b=['open','status','ask','ask','ask','ask','ask','ask','save','close','create','status','ask','teach','ask','save','close','quit']
    ck('I14_all_unscreened_commands', [r['kind'] for r in a1]==expected_a and [r['kind'] for r in b]==expected_b)
    blank=a1[0]; ck('I01_A_blank',blank['status']=='accepted' and blank['identity']=='A' and blank['sequence']==blank['evidence_order']==blank['experience_count']==0 and blank['bindings']==blank['experiences']==blank['known_sources']==[])
    ck('I02_grounded_new_bindings',all(a1[i]['status']=='accepted' for i in (2,4,6,7,8)) and binds(a1[8])=={P1:'RECALL',P2:'STATUS',P3:'VERIFY',P4:'RECALL',P5:'STOP'})
    ck('I03_taught_recall_empty_actual',raw_call(a1[3],P1,'RECALL',False) and a1[3]['status']=='unknown' and a1[3]['experience_count']==0 and a1[3]['receipt']['confirmed'] is False)
    ck('I03_taught_status_actual',raw_call(a1[5],P2,'STATUS') and a1[5]['receipt']['confirmed'] is False)
    ck('I04_unknown_no_dispatch',unknown(a1[9],U) and state(a1[9])==state(a1[8]))
    ck('I05_conflict_no_overwrite',a1[10]['status']=='conflict' and state(a1[10])==state(a1[9]) and raw_call(a1[11],P1,'RECALL',False))
    ck('I05_explicit_correction',a1[12]['status']=='accepted' and binds(a1[12])[P2]=='EXPLAIN' and raw_call(a1[13],P2,'EXPLAIN',False))
    ck('I06_initial_actual_sources',confirmed(a1[14],'LEARN_SOURCE') and confirmed(a1[15],'LEARN_SOURCE') and [a1[i]['receipt']['source_id'] for i in (14,15)]==['AL12','AL14'] and a1[15]['evidence_order']==2)
    before=a1[16]['belief'];ck('I08_before_gap',before['status']=='conflict' and before['value'] is None and a1[17]['goal']=={'scope':'architecture','key':'mainline','budget':0,'active':True,'used':False} and a1[18]['goal']['budget']==1)
    ck('I08_actual_precommit',c['trigger']=='ask' and c['phrase']==P3 and c['budget_before']==1 and c['decision']['need']['status']=='MISSING_LINK' and c['decision']['need']['missing_version']=='AL-1.3' and c['decision']['action']=='ACQUIRE' and c['decision']['handle']=='H02' and c['before_belief']==before and state(c)==state(a1[18]))
    post=a1[19];r=post['receipt'];ck('I06_actual_verify',raw_call(post,P3,'VERIFY') and confirmed(post,'VERIFY') and r['source_id']=='AL13' and r['handle']=='H02' and r['cost']==1 and r['before_status']=='conflict' and r['before_value'] is None and r['after_status']=='supported' and r['after_value']=='I' and post['evidence_order']==3 and post['sequence']==3)
    sr=post['known_sources']; srcdir=Path('../i1_evidence_belief/sources'); ids=['AL12','AL14','AL13']; ck('I06_no_future_and_exact_source_receipts',len(sr)==3 and sr[:2]==c['known_sources'] and all(x['observed_order']==i and x['source_digest']==hashlib.sha256((srcdir/(sid+'.md')).read_bytes()).hexdigest() and x['original_line']==(srcdir/(sid+'.md')).read_text().splitlines()[6] for i,(x,sid) in enumerate(zip(sr,ids),1)))
    ck('I07_recall_actual_own_receipt',post['experiences'][-1]['operation']=='VERIFY' and post['experiences'][-1]['outcome']=='confirmed' and a1[20]['receipt']['operation']=='RECALL' and post['experiences'][-1]['detail'] in a1[20]['receipt']['detail'] and state(a1[20])==state(post))
    ck('I07_explain_actual_reason',a1[21]['receipt']['operation']=='EXPLAIN' and a1[21]['receipt']['detail']==post['last_reason'] and 'MISSING_LINK' in post['last_reason'] and state(a1[21])==state(post))
    ck('I09_budget_no_repeat',post['goal']['budget']==0 and post['goal']['used'] and post['goal']['active'] and raw_call(a1[23],P3,'VERIFY',False) and a1[23]['status']=='rejected' and not a1[23]['receipt']['confirmed'] and state(a1[23])==state(post))
    ck('I03_taught_alias_actual',raw_call(a1[24],P4,'RECALL') and state(a1[24])==state(post) and post['experiences'][-1]['detail'] in a1[24]['receipt']['detail'])
    ck('I10_saved_closed_exact',a1[25]['status']=='accepted' and state(a1[25])==state(post) and a1[26]['status']=='accepted' and a1[26]['open'] is False and state(a1[26]['closed_state'])==state(post))
    ck('I10_fresh_process_restore_exact',b[0]['status']=='accepted' and state(b[0])==state(a1[25]) and state(b[1])==state(b[0]))
    ck('I10_prior_word_recall_and_correction',raw_call(b[2],P1,'RECALL') and post['experiences'][-1]['detail'] in b[2]['receipt']['detail'] and raw_call(b[3],P2,'EXPLAIN') and b[3]['receipt']['detail']==post['last_reason'] and state(b[3])==state(post))
    ck('I10_no_replay_and_unknown',raw_call(b[4],P3,'VERIFY',False) and b[4]['status']=='rejected' and state(b[4])==state(post) and unknown(b[5],U) and state(b[5])==state(post) and b[6]['belief']['status']=='supported' and b[6]['belief']['value']=='I')
    ck('I08_stop_actual_after_restore',raw_call(b[7],P5,'STOP') and confirmed(b[7],'STOP') and b[7]['goal']['active'] is False and b[7]['sequence']==4 and b[7]['evidence_order']==3 and b[7]['experiences'][:3]==post['experiences'])
    ck('I10_saved_stop',b[8]['status']=='accepted' and state(b[8])==state(b[7]) and state(b[9]['closed_state'])==state(b[8]))
    B=b[10];ck('I11_B_blank_privacy',B['status']=='accepted' and B['identity']=='B' and B['sequence']==B['evidence_order']==B['experience_count']==0 and B['bindings']==B['experiences']==B['known_sources']==[] and unknown(b[12],P1) and state(b[12])==state(B))
    ck('I11_same_word_different_individual',b[13]['status']=='accepted' and binds(b[13])=={P1:'STATUS'} and raw_call(b[14],P1,'STATUS') and b[14]['experience_count']==0 and b[14]['evidence_order']==0 and state(b[15])==state(b[14]) and b[15]['status']=='accepted')
    for name in ('trunc','corrupt','mismatch'):
        n=rows(name);ck('I12_I13_'+name+'_rejected',len(n)==3 and [x['kind'] for x in n]==['open','status','quit'] and n[0]['status']=='rejected' and {'trunc':'length','corrupt':'SHA256','mismatch':'identity'}[name] in n[0]['checkpoint_error'] and all(x['open'] is False and x['identity'] is None for x in n))
    ck('I12_I13_original_files_preserved',(root/'negative_before.sha').read_bytes()==(root/'negative_after.sha').read_bytes())
    A=(root/'state/A.fm17').read_bytes(); Bfile=(root/'state/B.fm17').read_bytes()
    ck('I12_actual_negative_bytes',(root/'truncated/A.fm17').read_bytes()==A[:-1] and (root/'wrongid/B.fm17').read_bytes()==A and len((root/'corrupted/A.fm17').read_bytes())==len(A) and sum(x!=y for x,y in zip(A,(root/'corrupted/A.fm17').read_bytes()))==1)
    ck('I12_valid_checkpoint_integrity_and_distinct',A!=Bfile and all(valid_cp(root/name) for name in ('state/A.fm17','state/B.fm17','snapshots/A_after_a1.fm17','snapshots/A_after_a2.fm17','snapshots/B_after_b.fm17')) and A==(root/'snapshots/A_after_a2.fm17').read_bytes() and Bfile==(root/'snapshots/B_after_b.fm17').read_bytes())
    ck('I12_reopen_legal_A_after_negatives',v[0]['status']=='accepted' and state(v[0])==state(b[8]) and v[2]['receipt']['operation']=='RECALL' and b[8]['experiences'][-1]['detail'] in v[2]['receipt']['detail'])
    allrows=a+b+v+sum((rows(n) for n in ('trunc','corrupt','mismatch')),[])
    states=[r for r in allrows if r['open']]
    ck('I09_private_and_sequence_limits',all(r['logical_bytes']<=32768 and r['pending'] is False and r['sequence']==len(r['experiences'])==r['experience_count']<=32 and len(r['bindings'])<=12 and r['goal']['budget']<=1 for r in states))
    ck('no_global_current_claim',all(r['global_current_claim'] is False for r in allrows))
    ck('I15_usage_present',Path('USAGE_ZH_TW.md').is_file())
try:grade()
except (IndexError,KeyError,TypeError,ValueError) as e:ck('malformed_'+type(e).__name__,False)
failed=len(checks)-sum(checks);print(json.dumps({'summary':True,'checks':len(checks),'failed':failed,'result':'PASS_PERSISTENT_INDIVIDUAL_INTEGRATION' if not failed else 'FAIL'}));sys.exit(bool(failed))
