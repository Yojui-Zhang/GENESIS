"""Short synthetic corruption/refusal fixtures; no primary 36,000-step trajectory is generated."""
import copy
from fractions import Fraction as F
import os
from pathlib import Path
import sqlite3
import struct
import sys

import pytest
from scripts import audit_world_history_durability as w

def db(tmp_path,rows):
    tmp_path.chmod(0o700);p=tmp_path/'fixture.db';c=sqlite3.connect(p)
    try:
        c.execute('CREATE TABLE history(id INTEGER PRIMARY KEY,parent INTEGER,branch INTEGER,state BLOB,request BLOB UNIQUE,payload BLOB,digest BLOB)')
        c.executemany('INSERT INTO history VALUES(?,?,?,?,?,?,?)',rows);c.commit()
    finally:c.close()
    return p

def event(row,name='commit',seq=1):
    return dict(event=name,seq=seq,id=row[0],tick=w.STATE.unpack(row[3])[0],parent=row[1],branch=row[2],digest=row[6].decode(),state_hex=row[3].hex(),submit_ns=18)

def test_known_root_payload_and_per_tick_distinct_state():
    import hashlib
    P=w.Plan(13);S=struct.pack('>iddd',0,1.15,0.,-1.)
    hx=lambda v:hashlib.sha256(v).hexdigest().encode('ascii')
    asset=hx(b'wf1-gravity60-v1/'+w.REPORT.encode()+b'/1/1000'+S)
    assert P.main[0]==(1,0,1,S,b'root',asset,hx(asset+b'1/0/1'+S+hx(b'root')+hx(asset)))
    assert P.main[1][4]==b'WF2L1KEY'+b'\x00'*7+b'\x01' and P.main[1][5]==b'1/1/1/advance'
    assert w.STATE.unpack(P.main[-1][3])[0]==13 and abs(w.STATE.unpack(P.main[-1][3])[2]+13/60)<1e-15

def test_short_reference_independent_analytical_oracle():
    p=w.Plan(115);v=p.numeric
    assert v['analytic_ticks']==115 and v['t90_pass'] and v['whole_bound_pass']
    assert v['max_z_tick'] in range(1,116) and v['max_v_tick'] in range(1,116)
    i=v['max_z_tick'];z=w.STATE.unpack(p.main[i][3])[1]
    assert F(v['max_z_error_m_exact'])==abs(F(z)-(F(1.15)-F(i,60)**2/2))

@pytest.mark.parametrize('k,val',[(0,9),(1,7),(2,2),(3,b'bad'),(4,b'wrong'),(5,b'bad payload'),(6,b'e'*64)])
def test_full_sql_read_rejects_any_changed_field(tmp_path,k,val):
    r=w.Plan(5).main;a=[list(v) for v in r];a[2][k]=val;p=db(tmp_path,a)
    with w.reader(p) as read:
        with pytest.raises(ValueError):w.full(read,r,True)

def test_independent_observer_rejects_future_commit_batch(tmp_path):
    r=w.Plan(5).main;p=db(tmp_path,r[:3])
    with w.reader(p) as c:
        with pytest.raises(ValueError,match='future|head'):w.visible(c,r[1],2)
        assert w.visible(c,r[2],3)==r[2][-1].decode()

def test_independent_observer_rejects_snapshot_deliberately_held(tmp_path):
    r=w.Plan(3).main;p=db(tmp_path,r)
    with w.reader(p) as c:
        c.execute('BEGIN')
        with pytest.raises(ValueError,match='reader snapshot'):w.visible(c,r[-1],4)
        c.rollback()

@pytest.mark.parametrize('k,val',[('event','ready'),('seq',2),('id',42),('id',True),('parent',0),('tick',2),('branch',2),('digest','0'*64),('state_hex','00'*28),('submit_ns',-1)])
def test_mismatched_native_event_not_acknowledged(k,val):
    r=w.Plan(3).main[1];good=event(r);w.validate_record(good,'commit',1,r,None)
    with pytest.raises(ValueError):w.validate_record(dict(good,**{k:val}),'commit',1,r,None)

@pytest.mark.parametrize('bad',[{'returned_id':3},{'returned_id':'2'}])
def test_request_specific_retry_does_not_alias_head(bad):
    r=w.Plan(4).main[-1];o=event(r,'retry',1);w.validate_record(dict(o,returned_id=2),'retry',1,r,None)
    with pytest.raises(ValueError):w.validate_record(dict(o,**bad),'retry',1,r,None)
def test_wrong_refusal_reason_is_not_any_refusal():
    r=w.Plan(4).main[-1];o=dict(event(r,'injected',4),reason='stale revision')
    with pytest.raises(ValueError):w.validate_record(o,'injected',4,r,'injected failure')

def test_missing_or_extra_row_not_complete(tmp_path):
    rs=w.Plan(8).main;p=db(tmp_path,rs[:-1])
    with w.reader(p) as c:
        with pytest.raises(ValueError):w.full(c,rs)
        with pytest.raises(ValueError):w.full(c,rs[:-2])
        assert w.full(c,rs[:-1],True)['integrity_check']=='ok'

def test_sqlite_affinity_not_substitute_for_storage_types(tmp_path):
    rs=w.Plan(1).main;pp=db(tmp_path,rs);c=sqlite3.connect(pp)
    c.execute('UPDATE history SET request=CAST(request AS TEXT) WHERE id=1');c.commit();c.close()
    with w.reader(pp) as c:
        with pytest.raises(ValueError):w.visible(c,rs[0],2)

def test_clean_copy_independent_reject_symlinks_or_pending_journal(tmp_path):
    rs=w.Plan(2).main;p=db(tmp_path,rs);q=tmp_path/'copy.db';w.copy_closed(p,q)
    assert w.dbfile(p)==w.dbfile(q) and p.stat().st_ino!=q.stat().st_ino
    with pytest.raises(ValueError):w.copy_closed(p,q)
    z=tmp_path/'link.db';z.symlink_to(p)
    with pytest.raises(ValueError):w.owned_db(z)
    Path(str(p)+'-wal').write_bytes(b'bad')
    with pytest.raises(ValueError):w.copy_closed(p,tmp_path/'never.db')

@pytest.mark.parametrize('f',['tmpfs','ramfs','nfs4','overlay','fuse.sshfs',''])
def test_reject_unproven_or_memory_mount(tmp_path,monkeypatch,f):
    monkeypatch.setattr(w,'cmd',lambda *_:f)
    with pytest.raises(ValueError):w.filesystem(tmp_path)

def test_file_backed_reopen_full_and_no_source_mutation(tmp_path):
    rs=w.Plan(109).main;p=db(tmp_path,rs);base=w.dbfile(p)
    with w.reader(p) as a:x=w.full(a,rs,True)
    with w.reader(p) as b:y=w.full(b,rs,True)
    assert x==y and x['logical_sha256']==w.seal_rows(rs) and w.dbfile(p)==base

def test_counterfactual_changed_only_on_fork():
    p=w.Plan(111);before=w.seal_rows(p.main);f=p.extended(True);c=p.extended(False)[0]
    assert f[0][1]==61 and f[0][2]==113 and f[0][4]==b'WF2L1FRK'+struct.pack('>Q',60)
    assert f[0][5]==b'112/61/60/-0.25' and f[-1][4]==b'WF2L1FRK'+struct.pack('>Q',90)
    assert c[4]==b'WF2L1CTL'+struct.pack('>Q',2) and c[5]==b'112/112/112/advance'
    assert abs(w.STATE.unpack(f[-1][3])[1]-.11875)<1e-10 and w.seal_rows(p.main)==before

def test_explicit_partial_unacknowledged_commit_is_not_counted(tmp_path):
    d=tmp_path;D=d/'data';D.mkdir(mode=0o700);q=db(D,w.Plan(2).main);q.rename(D/'history.db')
    p=d/'steps'/'01-first';p.mkdir(parents=True)
    with (p/'witness.jsonl').open('xb') as o:
        for v in ({'phase':'returned','reported_id':2},{'phase':'read','event':'commit','id':2},{'phase':'ack_written','event':'commit','id':2},{'phase':'returned','reported_id':3}):o.write(w.wire(v))
        o.write(b'{"incomplete":')
    r=w.partial(d)
    assert r['actual_committed_nonroot_if_readable']==2 and r['acks_written_logged']==1 and r['external_reads_logged']==1 and r['native_returns_logged']==2 and r['apparent_extra_committed_after_logged_ack']==1 and r['incomplete_or_out_of_order_log_lines']==1

def test_source_closure_contains_no_world_or_outputs():
    h=w.source_files(True);assert h['docs/WF2_DISK_HISTORY_PROTOCOL.md']==w.PROTOCOL
    assert not any(x.startswith('workspace/') or x.endswith(('.obj','.db','.json','.f32')) for x in h)
    assert w.DRIVER in h and 'tests/test_world_history_durability.py' not in h

def test_no_silent_reuse_or_other_owner_permissions(tmp_path,monkeypatch):
    tmp_path.chmod(0o700);monkeypatch.setattr(w,'filesystem',lambda _:dict(fstype='synthetic'))
    p=tmp_path/'fresh';w.newdir(p)
    with pytest.raises(ValueError):w.newdir(p)
    other=tmp_path/'shared';other.mkdir(mode=0o755);other.chmod(0o755)
    with pytest.raises(ValueError):w.newdir(other/'dont_create')
