"""Frozen-engineering matrix. No previous data or scientific holdout.
Run the actual native CLI on fresh, bounded DBs and verify against an independent Fraction oracle.
"""
from fractions import Fraction as F
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import struct

cli, root = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
assert cli.is_file() and root.is_dir() and not any(root.iterdir())
results, counter = [], 0

def call(op, db, *args, ok=True):
    global counter
    counter += 1
    proc = subprocess.run([str(cli), op, str(db), *(str(a) for a in args)], capture_output=True, timeout=3, check=False)
    r = {'op': op, 'db': db.name, 'args': list(args), 'returncode': proc.returncode,
         'stdout': proc.stdout.decode().strip(), 'stderr': proc.stderr.decode().strip()}
    results.append(r)
    (root/'commands.json').write_text(json.dumps(results, indent=2))
    assert (proc.returncode == 0) == ok, r
    return r['stdout'] if ok else r['stderr']

def fresh(name, m=1, e2=2, gap=105):
    db = root/(name+'.db');call('init',db,name,m,e2,gap);return db

def audit(db): return json.loads(call('audit',db))
def last(db): return audit(db)['rows'][-1]['state']
def digest(db): return hashlib.sha256(db.read_bytes()).hexdigest()
def packet(db,actor,head,source):
    b = bytes.fromhex(call('observe',db,actor,head,source));assert b and b[0] in (1,2,3)
    if b[0] == 1:
        assert len(b)==7; return (1,*struct.unpack('>hHH',b[1:]))
    assert len(b)==1;return (b[0],)

def near(x,y,tol=1e-8): assert abs(x-float(y))<=tol, (x,y)

def expected(m,e2,gap,j,tick):
    """Independent COM-velocity argument, not native impulse reducer."""
    m=F(m);e=F(e2,2);end=F(tick,60);xB=1+F(gap,1000);u=F(j);t=F(gap,1000)/u if u>0 else None
    if t is None or t>end:
        return {'x_A_m':u*end,'x_B_m':xB,'v_A_m_s':u,'v_B_m_s':0,'last_contact_s':-1,
                'contact_count':0,'loss_J':0,'last_contact_J_B_N_s':0}
    # COM translational speed fixed; in COM frame relative velocities reflect and scale by e.
    com=u/(1+m);a_vel=com-e*(u-com);b_vel=com-e*(0-com)
    return {'x_A_m':u*t+a_vel*(end-t),'x_B_m':xB+b_vel*(end-t),'v_A_m_s':a_vel,'v_B_m_s':b_vel,
            'last_contact_s':t,'contact_count':1,'loss_J':F(1,2)*m/(1+m)*(1-e*e)*u*u,
            'last_contact_J_B_N_s':m*b_vel}

def compare(db,m,e2,gap,j,tick):
    s=last(db); exp=expected(m,e2,gap,j,tick);assert s['tick']==tick
    for k,v in exp.items(): near(s[k],v)
    near(s['momentum_kg_m_s'],j);near(s['external_work_J'],F(j*j,2));near(s['kinetic_J']+s['loss_J'],F(j*j,2));assert s['x_B_m']-s['x_A_m']>=1-1e-8
    rows=audit(db)['rows']; contacts=[r['event']['contact'] for r in rows[1:] if r['event']['contact'] is not None]
    assert len(contacts)==exp['contact_count']
    if contacts:
        c=contacts[0];near(c['time_s'],exp['last_contact_s']);near(c['J_A_N_s']+c['J_B_N_s'],0)
        near(c['J_B_N_s'],exp['last_contact_J_B_N_s']);assert c['part_A']=='A/body' and c['part_B']=='B/body'
    return s

try:
    # 1/2 identical lawful precontact observations, different physical consequences.
    twins=[]
    for m in (1,3):
        db=fresh('twin'+str(m),m);call('impulse',db,'private-A',1,'J',1)
        call('advance',db,'operator',2,'to5',5);call('advance',db,'operator',3,'to6',6)
        pi0=packet(db,'private-A',4,1);pi5=packet(db,'private-A',4,3)
        assert pi0==(1,0,0,1) and pi5==(1,83,5,6)
        call('advance',db,'operator',4,'to10',10);call('advance',db,'operator',5,'to11',11)
        early=packet(db,'private-A',6,6);assert early==(2,)
        call('advance',db,'operator',6,'to12',12)
        p10=packet(db,'private-A',7,5);p11=packet(db,'private-A',7,6)
        assert p10==(1,105 if m==1 else 74,10,11)
        assert p11==(1,105 if m==1 else 66,11,12)
        compare(db,m,2,105,1,12)
        wrong=packet(db,'private-B',7,6);assert wrong==(3,)
        h=digest(db);call('audit',db);assert digest(db)==h
        call('revoke',db,'operator',7,'revoke',0);revoked=packet(db,'private-A',8,6);assert revoked==(3,)
        assert packet(db,'private-A',7,6)==(3,);s=compare(db,m,2,105,1,12);assert not s['sensor_grant']
        twins.append((pi0,pi5,early,wrong,revoked,p11))
    assert twins[0][:5]==twins[1][:5] and twins[0][5]!=twins[1][5]
    # 3 nontrivial dissipation.
    db=fresh('loss',3,1);call('impulse',db,'private-A',1,'J',1);call('advance',db,'operator',2,'all',12);compare(db,3,1,105,1,12)
    # 4 no actuation/away never contacts.
    for j in (0,-1):
        db=fresh('no' if j==0 else 'away');head=1
        if j:call('impulse',db,'private-A',head,'J',j);head+=1
        call('advance',db,'operator',head,'all',12);compare(db,1,2,105,j,12)
    # 5 split vs complete advance: compare physical states, not distinct request-chain hashes.
    db=fresh('allheavy',3);call('impulse',db,'private-A',1,'J',1);call('advance',db,'operator',2,'to11',11);call('advance',db,'operator',3,'to12',12)
    x=compare(db,3,2,105,1,12);y=last(root/'twin3.db')
    for k in x:
        if k!='sensor_grant':near(x[k],F(str(y[k])))
    assert packet(db,'private-A',4,3)==twins[1][5]
    # 6 contact exactly at last boundary, no extra on further advance.
    db=fresh('end',1,2,100);call('impulse',db,'private-A',1,'J',1);call('advance',db,'operator',2,'endpoint',6);compare(db,1,2,100,1,6)
    call('advance',db,'operator',3,'after',12);compare(db,1,2,100,1,12)
    # 7 initially touching: resolve once if approaching; none if moving away.
    for j in (-1,1):
        db=fresh('touch-away' if j<0 else 'touch-in',3,2,0);call('impulse',db,'private-A',1,'J',j);call('advance',db,'operator',2,'first',1);compare(db,3,2,0,j,1)
        call('advance',db,'operator',3,'late',12);compare(db,3,2,0,j,12)
    # 8 early and withheld/grant/wrong-scope negative in twin procedure above.
    # 9 stale/duplicate/unauthorized, failure injection, legacy codec rejection, pure cold replay.
    db=fresh('authority');sha=digest(db)
    assert 'injected' in call('impulse',db,'private-A',1,'J',1,'inject',ok=False);assert digest(db)==sha
    assert 'scope' in call('impulse',db,'private-B',1,'bad',1,ok=False);assert digest(db)==sha
    receipt=call('impulse',db,'private-A',1,'J',1);h=digest(db)
    assert call('impulse',db,'private-A',1,'J',1)==receipt and digest(db)==h
    assert 'duplicate' in call('impulse',db,'private-A',1,'J',-1,ok=False);assert digest(db)==h
    assert 'stale' in call('advance',db,'operator',1,'stale',12,ok=False);assert digest(db)==h
    assert 'scope' in call('revoke',db,'private-A',2,'no-admin',0,ok=False);assert digest(db)==h
    assert 'impulse' in call('impulse',db,'private-A',2,'zero',0,ok=False);assert digest(db)==h
    assert 'database step failed' in call('legacy-probe',db,ok=False);assert digest(db)==h
    assert packet(db,'private-A',2,1)==(2,) and digest(db)==h
    call('advance',db,'operator',2,'actual',12);h=digest(db);a=audit(db);b=audit(db);assert a==b and digest(db)==h
    compare(db,1,2,105,1,12)
    db=root/'fresh-legacy.db';call('legacy-init',db);h=digest(db);call('audit',db,ok=False);assert digest(db)==h
    call('advance',db,'operator',1,'wrong-codec',1,ok=False);assert digest(db)==h
    print(json.dumps({'engineering':'PASS','commands':counter,'scope':'E0/E1 only; no learning or external-world measurement', 'twin_visible':twins},separators=(',',':')))
except BaseException:
    print(json.dumps({'engineering':'INCOMPLETE','commands':counter,'scope':'preserve every attempted command; remaining controls not executed'}),file=sys.stderr)
    raise
