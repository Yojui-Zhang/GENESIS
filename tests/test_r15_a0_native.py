"""Post-run custody checks only: no candidate process, experimental score, reconstruction or SQLite write."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import struct

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(work,cases):
    d=work/'shared';run=json.loads((d/'run.json').read_bytes())
    f=json.loads(cases.read_bytes());rows=[json.loads(x) for x in (d/'trace.jsonl').read_bytes().splitlines()]
    assert run['schema']=='R15_A0_RUN_V1' and run['status']=='COMPLETE'
    assert run['cases_sha256']==sha(cases)=='8376a7f2498e824c837c22f23c419a43e5a1b04db8befc2756ad86ba5cf270a9'
    assert run['n_cases']==len(f['cases'])==20 and run['n_ops']==sum(len(k['ops']) for k in f['cases'])==223 and len(rows)==243
    assert run['trace_sha256']==sha(d/'trace.jsonl')
    assert run['world_binary_sha256']==sha(work/'bin/r15-a0-world') and run['policy_binary_sha256']==sha(work/'bin/r15-a0-policy')
    wi=[];offset=0;total_stored=0
    for case in f['cases']:
        cid=case['case_id'];k=len(case['ops'])+1;segment=rows[offset:offset+k];offset+=k
        assert [r['case_id'] for r in segment]==[cid]*k and [r['step_index'] for r in segment]==list(range(-1,k-1))
        assert [r['op'] for r in segment]==['init']+[op['op'] for op in case['ops']]
        path=d/'db'/(cid+'.sqlite');before_hash=sha(path)
        assert before_hash==run['db_sha256'][cid] and not any(Path(str(path)+s).exists() for s in ('-wal','-shm','-journal'))
        con=sqlite3.connect(path.absolute().as_uri()+'?mode=ro&immutable=1',uri=True)
        try:
            assert con.execute('PRAGMA quick_check').fetchall()==[('ok',)]
            assert json.loads(con.execute("SELECT v FROM meta WHERE k='initial'").fetchone()[0])==case['initial']
            state=con.execute('SELECT revision,tick,state,policy_in_hex,policy_out_hex,world_sha256,event_sha256,private_sha256 FROM events ORDER BY revision').fetchall()
        finally:con.close()
        assert sha(path)==before_hash
        accepted=[r for r in segment if r['op']=='init' or (r['op']=='step' and r['status']=='OK')]
        assert len(accepted)==len(state)
        for r,(rev,tick,bits,ih,oh,wh,eh,ph) in zip(accepted,state):
            a=r['after'];assert (rev,tick)==(a['revision'],a['tick'])
            assert struct.unpack('>ddd',bits)==(a['x_m'],a['v_m_s'],a['mass_kg']) and all(isinstance(z,bytes) for z in (ih,oh,wh,eh,ph))
            assert (wh.decode(),eh.decode(),ph.decode())==(a['world_sha256'],a['event_sha256'],a['private_sha256'])
            if r['policy'] is None:assert ih==oh==b''
            else:
                pp=r['policy'];assert (ih.decode(),oh.decode(),pp['exit_code'])==(pp['input_hex'],pp['output_hex'],0)
                assert pp['input_hex']==r['receipt']['wire_hex'] and len(ih)==32 and len(oh)==8
                wi.append(bytes.fromhex(ih.decode()+oh.decode()))
        total_stored+=len(state)
    tape=(d/'policy-transport.bin').read_bytes();processes=[json.loads(x) for x in (d/'policy-process.jsonl').read_bytes().splitlines()]
    assert tape==b''.join(wi) and run['policy_calls']==len(wi)==len(processes)
    assert all((p['ordinal'],p['exit_code'],p['input_bytes'],p['output_bytes'])==(i,0,16,4) and type(p['pid']) is int and p['pid']>0 for i,p in enumerate(processes))
    assert run['transport_sha256']==sha(d/'policy-transport.bin') and run['policy_process_sha256']==sha(d/'policy-process.jsonl')
    assert run['rejected_ops']==sum(r['status']=='REJECT' for r in rows)
    fault=json.loads((work/'fault/fault.json').read_bytes());assert fault['status']=='PASS' and fault['db_sha256']==sha(work/'fault/txn.sqlite')
    return {'status':'CUSTODY_ONLY_OK','cases':20,'ops':223,'trace_rows':243,'stored_snapshots':total_stored,'raw_policy_transports':len(wi),'txn_fault':'separate'}
def test_existing_custody():
    if not os.environ.get('R15_A0_NATIVE_WORK'):
        import pytest
        pytest.skip('needs an authorized existing run; does not generate or rerun one')
    assert verify(Path(os.environ['R15_A0_NATIVE_WORK']),Path(os.environ['R15_A0_PUBLIC_CASES']))['status']=='CUSTODY_ONLY_OK'
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--work',required=True,type=Path);p.add_argument('--cases',required=True,type=Path);a=p.parse_args()
    print(json.dumps(verify(a.work,a.cases),sort_keys=True))
