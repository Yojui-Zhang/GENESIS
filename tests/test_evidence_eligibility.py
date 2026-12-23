import os,json,struct,subprocess
from pathlib import Path
from hashlib import sha256
import pytest

def h(t):return sha256(t.encode() if isinstance(t,str) else t).hexdigest()
def endpoint():
    p=os.environ.get('I1_EVIDENCE_BIN')
    if not p:pytest.skip('set I1_EVIDENCE_BIN')
    return Path(p)
def frame(hi=1.,lo=.7):return b'\0'+struct.pack('>ddddBBhh',0.,0.,lo,hi,2,1,80,10)
def catalog():
    s=dict(source='unit-source',file=h('unit-parent-file'),receipt=h('unit-src-receipt'),evidence=h('unit-revoked-measurement'),withdrawable=True)
    c=dict(subject=h('unit-child'),owner='unit-owner',source=s['source'],source_receipt=s['receipt'],file=h('unit-child-file'),root=h('unit-root'),parent=h('unit-parent'),origin=h('unit-origin'),private_receipt=h('unit-private'),old_frame_hash=h(frame()),retained=False,renew_frame_hash='')
    return dict(schema='L06.permission.1',purpose='L06-eligibility-v1',sources=[s],subjects=[c])
def request(c):
    return dict(id='unit-call',kind='evaluate',owner=c['owner'],subject=c['subject'],source=c['source'],source_receipt=c['source_receipt'],child_receipt=c['private_receipt'],purpose='L06-eligibility-v1',gen=1,epoch=1,frame=frame().hex())
def revoke(s):
    return dict(id='unit-withdraw',kind='withdraw',owner='L06-steward',subject=s['evidence'],source=s['source'],source_receipt=s['receipt'],child_receipt='',purpose='L06-eligibility-v1',gen=1,epoch=1,frame='')
def call(path,cat,ops,mode='init',unit=False):
    b=endpoint();exe=b/('ledger-unit' if unit else 'ledger')
    return subprocess.run([str(exe),mode,str(path),str(b/'actor')],input=json.dumps(dict(catalog=cat,ops=ops)).encode(),capture_output=True,timeout=10)
def test_exact_threshold_and_strict_beyond():
    b=endpoint()
    for scale,v in [(1.,1),(1.0000000000000002,0),(.9999999999999999,1)]:
        p=subprocess.run([str(b/'actor')],input=frame(scale),capture_output=True,timeout=3)
        assert p.returncode==0 and len(p.stdout)==51 and p.stdout[34]==v
        from scripts.study_evidence_eligibility import direct_answer
        assert direct_answer(frame(scale),p.stdout)['verdict']==v
        if scale==1:assert struct.unpack('>d',p.stdout[-8:])[0]==10.
def test_disjoint_reconstruction_legal_only():
    b=endpoint();# Different own distances/forces from any formal source; no main capsule.
    x=b'\1'+struct.pack('>13h',1100,1099,8,-400,1100,1099,1093,1080,8,36,-44,80,10)
    p=subprocess.run([str(b/'actor')],input=x,capture_output=True,timeout=3)
    assert p.returncode==0 and len(p.stdout)==85
    assert p.stdout[32:34]==b'\2\1' and p.stdout[66:68]==b'\2\1'
    from scripts.study_evidence_eligibility import direct_answer
    assert direct_answer(x,p.stdout)['rebuilt_upstream']==[None,(.125,2.)]
    z=b'\1'+struct.pack('>13h',1100,1099,8,-400,1200,1200,1200,1200,0,0,0,80,10)
    a=subprocess.run([str(b/'actor')],input=z,capture_output=True,timeout=3)
    assert a.returncode==0 and direct_answer(z,a.stdout)['verdict']==0
def test_disjoint_race_and_no_new_authorization(tmp_path):
    cat=catalog();q=request(cat['subjects'][0]);v=revoke(cat['sources'][0]);path=tmp_path/'unit.sqlite'
    op=dict(req=q,fault=False,interleave=v)
    result=call(path,cat,[op],unit=True);assert result.returncode==0,result.stderr.decode()
    reply=json.loads(result.stdout);r=reply['ops'][0];assert r['actor_called'] and r['status']=='DENY_STALE_GEN'
    assert r['client']=={'status':'DENY_STALE_GEN','current_grant':False} and not r['after']['request_present']
    assert reply['final']['gen']==2 and reply['final']['receipts']==1
    result=call(path,cat,[dict(req={**q,'id':'unit-new','gen':2,'epoch':2},fault=False)],mode='open')
    assert result.returncode==0,result.stderr.decode()
    r=json.loads(result.stdout)['ops'][0];assert r['status']=='DENY_STALE_SOURCE' and not r['actor_called']
def test_empty_and_foreign_open_never_init(tmp_path):
    import sqlite3
    cat=catalog()
    for path in (tmp_path/'absent.sqlite',tmp_path/'empty.sqlite',tmp_path/'foreign.sqlite'):
        if 'empty' in path.name:path.touch()
        if 'foreign' in path.name:
            with sqlite3.connect(path) as db:db.execute('CREATE TABLE arbitrary(x)')
        before=path.read_bytes() if path.exists() else None
        p=call(path,cat,[],mode='open');assert p.returncode==2
        assert (path.read_bytes() if path.exists() else None)==before
def test_history_acl_and_fault_custody(tmp_path):
    cat=catalog();q=request(cat['subjects'][0]);v=revoke(cat['sources'][0]);p=tmp_path/'other.sqlite'
    results=call(p,cat,[dict(req=x,fault=f) for x,f in [(q,False),(v,True),(v,False),(q,False),({**q,'owner':'wrong-owner'},False)]])
    assert results.returncode==0,results.stderr.decode()
    z=json.loads(results.stdout)['ops'];assert [x['status'] for x in z]==['ALLOW','FAULT_ROLLED_BACK','REVOKED','HISTORICAL_RECEIPT','DENY_SCOPE']
    assert z[1]['before']==z[1]['after']==z[1]['concurrent_ro'] and z[1]['tentative']['gen']==2
    assert z[3]['client']==dict(status='HISTORICAL_RECEIPT',receipt=z[0]['receipt'],current_grant=False)
    assert z[4]['client']==dict(status='DENY_SCOPE',current_grant=False)
