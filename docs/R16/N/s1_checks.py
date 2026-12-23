"""Metamorphic, batch and bounded-parser regression checks, separate from the C++ inference."""
from collections import Counter
from pathlib import Path
DOC=Path(__file__).resolve().parent

def exercise(binary,tmp,direct):
    stats=Counter()
    def call(data,rc=0):
        return direct([binary],tmp,data,rc)[0]
    def reject_batch(data):
        assert call(data,2)==b""
        stats["atomic_batch_rejections"]+=1
    def check(data,out):
        assert call(data)==out
        stats["explicit_acceptance_checks"]+=1
    base=b"a 2 2 0 2 0 1 5 5"
    want=b"a PASS 4 5 LOWER\n"
    check(base+b" "*(1024-len(base))+b"\n",want)
    reject_batch(base+b" "*(1025-len(base))+b"\n")
    reject_batch(base+b"\n"+b"x"*200000+b"\n")
    many=[("u%d" % i).encode()+base[1:] for i in range(64)]
    mout=[("u%d" % i).encode()+want[1:] for i in range(64)]
    check(b"\n".join(many)+b"\n",b"".join(mout))
    reject_batch(b"\n".join(many)+b"\nf"+base[1:]+b"\n")
    reject_batch(base+b"\n"+base+b"\n")
    reject_batch(base+b"\n"+b"z"*33+base[1:]+b"\n")
    reject_batch(base+b"\nZ"+base[1:]+b"\n")
    reject_batch(base+b"\n\n")
    reject_batch(base+b"\n\x00"+base[1:]+b"\n")
    check(b"x"*32+base[1:],b"x"*32+want[1:])
    check(base,want)
    check(b"a 02 02 0 02 00 1 05 05\n",want)
    check(b"a 33 1000000000 0 1 0 1"+b" 1000000000"*33+b"\n",b"a PASS 500000000 1000000000 LOWER\n")
    rejects=[
        b"1 2 0 1 0 1 5",b"34 2 0 1 0 1"+b" 5"*34,
        b"2 0 0 1 0 1 5 5",b"2 3 0 1 0 1 5 5",b"2 2 -1 1 0 1 5 5",
        b"2 2 0 0 0 1 5 5",b"2 2 0 1 -1 1 5 5",b"2 2 0 1 0 2 5 5",
        b"2 2 0 1 0 1 5.0 5",b"2 2 0 1 0 1 5 5 truth=pass",
        b"2 2 0 1 0 1 1000000001 5",b"2 2 0 1 0 1 18446744073709551617 5",
        b"2 2 0 1 0 1 5\t5",b"2 2 0 1 0 1 5nm 5",b"2 2 0 1 0 1 5",b"",
    ]
    rows=[("m%d " % i).encode()+row for i,row in enumerate(rejects)]
    out=call(b"\n".join(rows)+b"\n")
    assert out==b"".join(("m%d REJECT - - INVALID\n" % i).encode() for i in range(len(rows)))
    stats["malformed_rows_rejected"]=len(rejects)
    inp=(DOC/"s1.txt").read_bytes().splitlines()
    exp=(DOC/"s1.expected").read_bytes().splitlines()
    perm=[]; target=[]
    for i,(a,b) in enumerate(zip(reversed(inp),reversed(exp))):
        new=("renamed_%d" % i).encode()
        perm.append(new+b" "+a.split(b" ",1)[1]); target.append(new+b" "+b.split(b" ",1)[1])
    check(b"\n".join(perm)+b"\n",b"\n".join(target)+b"\n")
    stats["id_and_order_invariant_rows"]=len(perm)
    errors=(0,1,10,40,90,1000,1000000000)
    for k,ys in enumerate(((1120,1100,1140),(990,975,1010),(1030,1030,1030))):
        batch=["t{} 3 100 {} 900 100 1 {} {} {}".format(i,e,*ys) for i,e in enumerate(errors)]
        result=call(("\n".join(batch)+"\n").encode()).decode().splitlines()
        prev=None
        for row in result:
            _id,ver,lo,up,_why=row.split()
            lo,up=int(lo),int(up)
            if prev is not None:
                assert lo<=prev[1] and up>=prev[2]
                assert ver==prev[0] or ver=="UNKNOWN"
                stats["error_widening_transitions"]+=1
            prev=ver,lo,up
    return dict(stats)
