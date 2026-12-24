"""Independent frozen hard-table audit; one real supervisor per phase, new worlds only.
No previous trial DB, historical projection, physics comparator, policy or learning.
"""
from pathlib import Path
import collections
import hashlib
import json
import math
import sqlite3
import struct
import subprocess
import sys

bin_dir, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
supervisor, probe = bin_dir/'supervisor', bin_dir/'probe'
assert supervisor.is_file() and probe.is_file() and out.is_dir() and not any(out.iterdir())
logs, commands = [], []


def phase(name):
    log = out/(name+'.json')
    p = subprocess.run([str(supervisor),name,str(out),str(probe),str(log)],capture_output=True,timeout=20,check=False)
    commands.append({'phase':name,'exit':p.returncode,'stdout':p.stdout.decode(),'stderr':p.stderr.decode()})
    (out/'commands.json').write_text(json.dumps(commands,indent=2))
    assert p.returncode==0, commands[-1]
    rows=json.loads(log.read_text());assert rows
    assert [r['seq'] for r in rows]==list(range(1,len(rows)+1))
    ts=[r['monotonic_ns'] for r in rows];assert ts==sorted(ts)
    assert len({r['supervisor_pid'] for r in rows})==1
    logs.extend(rows);return rows


def packet(mm,acquired,ready,dispatch):return b'D'+struct.pack('>BhHHH',1,mm,acquired,ready,dispatch)

def count(rows,key='status'):return collections.Counter(r[key] for r in rows)

def hexd(row,key):return bytes.fromhex(row[key])

try:
    groups={k:phase(k) for k in ('AB','C','D1','D2')}
    assert groups['D1'][0]['supervisor_pid']!=groups['D2'][0]['supervisor_pid']
    polls=[r for r in logs if r['kind']=='poll']
    expected={'DELIVER':5,'EARLY':2,'EMPTY':6,'SKIP_NO_WAKE':2,'DENY_SCOPE':12,'DENY_SOURCE':3,'DENY_REVOKED':1}
    assert len(polls)==31 and count(polls)==expected,count(polls)
    commits=[r for r in logs if r['kind']=='commit'];assert count(commits)=={'SUCCESS':20,'HISTORICAL':1,'ROLLBACK_NO_CAPTURE':1}
    cap=[r for r in logs if r['kind']=='capture'];assert count(cap)=={'CAPTURE':7,'DROP_FULL':1,'MISS_TICK':1,'REVOKE_LOST':1,'RESTART_LOST':1,'NONE':10},count(cap)
    rb=next(r for r in commits if r['status']=='ROLLBACK_NO_CAPTURE');assert rb['tick']==8 and rb['head']==4 and rb['before_sha']==rb['after_sha']==rb['world_sha']
    assert all(r['input_bytes']==(10 if r['status']=='DELIVER' else 0) for r in polls)
    # A/B are fresh disjoint roots yet same local head/sample revision, actual actor channel first differs at real delayed dispatch.
    wire_expected={'A1':[packet(83,5,6,6),packet(117,10,11,12)],'B1':[packet(83,5,6,6),packet(92,10,11,12)],'C1':[packet(0,5,6,6)],'D1':[],'D2':[]}
    captures={}
    for r in cap:
        if r['status']=='CAPTURE':
            t=r['source'];key=(r['session'],t['source'],t['source_digest']);assert key not in captures
            assert r['head']==t['source'] and r['tick']==r['acquired'] and r['ready']==r['acquired']+1
            commits_before=[x for x in commits if x['session']==r['session'] and x['seq']+1==r['seq']]
            assert len(commits_before)==1 and commits_before[0]['status']=='SUCCESS' and commits_before[0]['source_digest']==t['source_digest']
            assert commits_before[0]['monotonic_ns']<=r['monotonic_ns'] and commits_before[0]['head']==r['head']
            captures[key]=r
    deliver=[r for r in polls if r['status']=='DELIVER'];sends=[r for r in logs if r['kind']=='dispatch'];assert len(sends)==5 and count(sends)=={'SENDING':5}
    received=[r for r in logs if r['kind']=='probe_delivery'];assert len(received)==5
    for d in deliver:
        t=d['presented'];c=captures[(d['session'],t['source'],t['source_digest'])];frame=hexd(d,'frame_hex');assert frame[1:8]==hexd(c,'packet_hex')
        assert c['seq']<d['seq'] and c['monotonic_ns']<=d['monotonic_ns'] and d['tick']==d['dispatch']>=c['ready']==d['ready'] and d['acquired']==c['acquired']
        ack=[r for r in received if r['session']==d['session'] and r['seq']+1==d['seq']];assert len(ack)==1 and hexd(ack[0],'input_hex')==hexd(ack[0],'output_hex')==frame
        sent=[r for r in sends if r['session']==d['session'] and r['seq']+2==d['seq']];assert len(sent)==1 and sent[0]['source']==t and sent[0]['dispatch']==d['dispatch']
    boots=[r for r in logs if r['kind']=='probe_boot'];closes=[r for r in logs if r['kind']=='probe_close'];intents=[r for r in logs if r['kind']=='probe_intent']
    assert len(boots)==len(closes)==5 and len({r['probe_pid'] for r in boots})==5 and len(intents)==2
    assert all(r['argv_extra']==0 and r['cwd']=='/' and hexd(r,'output_hex')==b'R' for r in boots)
    traces={}
    for close in closes:
        sid=close['session'];assert close['exit']==0 and close['probe_pid']==next(r['probe_pid'] for r in boots if r['session']==sid)
        frames=[hexd(r,'input_hex') for r in received if r['session']==sid];assert frames==wire_expected[sid],(sid,frames)
        expect_in=(b'I' if sid in ('A1','B1') else b'')+b''.join(frames);expect_out=b'R'+(b'J\0\1' if sid in ('A1','B1') else b'')+b''.join(frames)
        assert hexd(close,'input_hex')==expect_in and hexd(close,'output_hex')==expect_out;traces[sid]=expect_in
    assert traces['A1'][:11]==traces['B1'][:11] and traces['A1'][11:]!=traces['B1'][11:]
    assert sum(r['input_bytes'] for r in closes)==52 and sum(r['output_bytes'] for r in closes)==61
    # All broker-only operations have same W witness as the last actual commit, not a second mutation.
    for name,rows in groups.items():
        w={}
        for x in rows:
            if x['kind']=='broker_boot':w[x['session']]=x['world_sha']
            elif x['kind']=='commit' and x['status']=='SUCCESS':w[x['session']]=x['world_sha']
            elif 'world_sha' in x:assert x['world_sha']==w[x['session']],x
            if 'inflight' in x:assert not(x['inflight'] and x['pending'])
    # Distinct worlds: compare actual foreign ticket with other session capture; exact single-field mutations from frozen appendix.
    at=next(r['source'] for r in captures.values() if r['session']=='A1' and r['tick']==10);bt=next(r['source'] for r in captures.values() if r['session']=='B1' and r['tick']==10)
    assert at['world']!=bt['world'] and at['root']!=bt['root'] and at['source']==bt['source'] and at['actor']==bt['actor']
    foreign=[x for x in polls if x['session']=='A1' and x['presented']==bt];assert len(foreign)==1 and foreign[0]['status']=='DENY_SCOPE'
    foreign=[x for x in polls if x['session']=='B1' and x['presented']==at];assert len(foreign)==1 and foreign[0]['status']=='DENY_SCOPE'
    changes=[('world','foreign-display'),('root','foreign-root'),('branch',2),('actor','private-B'),('body','B/body'),('session','foreign-session'),('grant',0),('source',at['source']+1),('source_digest','foreign-source')]
    for i,(key,value) in enumerate(changes):
        t=at.copy();t[key]=value;match=[x for x in polls if x['session']=='A1' and x['presented']==t]
        assert len(match)==1 and match[0]['status']==('DENY_SCOPE' if i<7 else 'DENY_SOURCE')
    # True D1->D2 supervisor/PID restart with same W and no restored packet.
    d1end=next(x for x in logs if x['kind']=='broker_close' and x['session']=='D1');d2start=next(x for x in logs if x['kind']=='broker_boot' and x['session']=='D2');assert d1end['world_sha']==d2start['world_sha'] and d1end['head']==d2start['head']==2
    old=json.loads((out/'D-previous-scope.json').read_text());assert set(old)=={'world','root','session','actor','body','source_digest','branch','grant','source'}
    assert old==next(x['source'] for x in cap if x['status']=='RESTART_LOST');assert any(x['session']=='D2' and x['presented']==old and x['status']=='DENY_SCOPE' for x in polls)
    # Independent observer oracle from actual committed native QDataStream bytes, not provider logs.
    # State::bytes at frozen axial_contact.hpp: qint32 tick,externalJ,contacts; one bool;
    # 8 doubles (A x,B x,A v,B v,work,loss,contact time,impulse), default big endian.
    layout=struct.Struct('>iiiB8d');assert layout.size==77
    capture_opportunities=[r for r in cap if r['status'] in ('CAPTURE','DROP_FULL')]
    assert len(capture_opportunities)==8
    observed_sources={}
    for c in capture_opportunities:
        t=c['source'];world=t['world'];assert world in ('transport-A','transport-B','transport-C','transport-D')
        f=out/(world[-1]+'.db');h=hashlib.sha256(f.read_bytes()).hexdigest()
        db=sqlite3.connect(f.as_uri()+'?mode=ro',uri=True)
        root=db.execute('select digest from contact_events where id=1').fetchone();assert root==(t['root'].encode(),)
        src=db.execute('select id,digest,state from contact_events where id=?',(t['source'],)).fetchone();db.close()
        assert src is not None and src[0]==t['source']==c['head'] and src[1]==t['source_digest'].encode() and len(src[2])==layout.size
        aq,j,contacts,grant,ax,bx,av,bv,work,loss,ct,cj=layout.unpack(src[2]);assert aq==c['acquired']==c['tick'] and grant==1 and c['ready']==aq+1
        assert all(math.isfinite(x) for x in (ax,bx,av,bv,work,loss,ct,cj)) and abs(ax)<=2
        # All frozen cases avoid half-mm ambiguity; independent nearest-integer rounding.
        v=abs(ax)*1000;assert abs((v-math.floor(v))-.5)>1e-9
        mm=math.floor(v+.5)*(1 if ax>=0 else -1);raw=struct.pack('>BhHH',1,mm,aq,aq+1)
        if c['status']=='CAPTURE':
            assert raw==hexd(c,'packet_hex');observed_sources[(c['session'],t['source'],t['source_digest'])]=raw
        else:assert c['packet_sha']==hashlib.sha256(raw).hexdigest() and 'packet_hex' not in c
        assert hashlib.sha256(f.read_bytes()).hexdigest()==h
    assert len(observed_sources)==7
    for d in deliver:
        t=d['presented'];raw=observed_sources[(d['session'],t['source'],t['source_digest'])]
        assert hexd(d,'frame_hex')==b'D'+raw+struct.pack('>H',d['dispatch'])
    # W database only read here at audit end. Verify same closed bytes, exact row counts, no legacy second writable store.
    for name,n,sid in [('A',7,'A1'),('B',7,'B1'),('C',7,'C1'),('D',3,'D2')]:
        f=out/(name+'.db');h=hashlib.sha256(f.read_bytes()).hexdigest();fin=next(x for x in logs if x['kind']=='broker_close' and x['session']==sid);assert fin['world_sha']==h and fin['head']==n
        db=sqlite3.connect(f.as_uri()+'?mode=ro',uri=True);assert db.execute('select count(*) from contact_events').fetchone()==(n,) and db.execute('select count(*) from history').fetchone()==(0,);db.close();assert hashlib.sha256(f.read_bytes()).hexdigest()==h
    print(json.dumps({'engineering':'PASS','roots':4,'revisions':24,'commits':dict(count(commits)), 'capture_dispositions':dict(count(cap)), 'polls':dict(count(polls)), 'actor_pids':5,'input_bytes':52,'output_bytes':61,'actual_deliveries':5,'scope':'trusted typed delivery E0/E1 only; not hostile isolation or learning'},separators=(',',':')))
except BaseException:
    print(json.dumps({'engineering':'INCOMPLETE','phases_attempted':len(commands),'scope':'retain first failure and remaining unexecuted controls'},separators=(',',':')),file=sys.stderr)
    raise
