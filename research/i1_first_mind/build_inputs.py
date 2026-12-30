"""Materialize preregistered case sequence only after independently supplied phrases."""
import json, sys
from pathlib import Path
p=json.loads(Path(sys.argv[1]).read_text())
assert set(p)=={'P1','P2','P3','P4','P5','U1'}
assert len(set(p.values()))==6
assert all(isinstance(x,str) and x.strip() and len(x.encode())<=256 and not any(c in x for c in '\r\n"\t') for x in p.values())
assert all(any('\u4e00'<=c<='\u9fff' for c in x) for x in p.values())
a,b,c,d,e,u=(p[k] for k in ('P1','P2','P3','P4','P5','U1'))
def t(x,op):return f'teach "{x}" {op}'
def write(name,lines):
    path=Path(name); assert not path.exists(); path.write_text('\n'.join(lines)+'\n')
write('a1.commands',['create A','status',t(a,'RECALL'),a,t(b,'STATUS'),b,t(c,'VERIFY'),t(d,'RECALL'),t(e,'STOP'),u,t(a,'STATUS'),a,f'correct "{b}" EXPLAIN',b,'learn AL12','learn AL14','ask architecture mainline','goal architecture mainline','budget 1',c,'recall','why','status',c,d,'save','close','quit'])
write('a2_b.commands',['open A','status',a,b,c,u,'ask architecture mainline',e,'save','close','create B','status',a,t(a,'STATUS'),a,'save','close','quit'])
write('bad_a.commands',['open A','status','quit'])
write('bad_b.commands',['open B','status','quit'])
write('valid_a.commands',['open A','status','recall','close','quit'])
