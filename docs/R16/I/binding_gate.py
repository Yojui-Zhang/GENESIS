#!/usr/bin/env python3
"""R16/I separately pins S2 binding commits; no mutation or rerun of sealed S1."""
import importlib.util, json, re, resource, shlex, sys, tempfile, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
def module(name,path):
    sp=importlib.util.spec_from_file_location(name,path);x=importlib.util.module_from_spec(sp);sp.loader.exec_module(x);return x
r=module("i_cross",HERE/"replay.py");v=module("i_review",r.VER)
N2="c4b570585974bbdb9f978cae1bbfe7e8f6c74fba";NR="88ea780c276fae36d14fd0189813eb1fa4a197b7"
Q2="5d46a57bc835a55c24f16c6b0c909c26dd5c5761";QR="c0d587312f78c793401a3885f010ae26b9b7c45c"
NAMES_N=("docs/R16/N/binding.tsv","docs/R16/N/binding_extra.tsv","docs/R16/N/s2.receipt.json")
NAMES_Q=("docs/R16/Q/binding_check.py","docs/R16/Q/binding.tsv","docs/R16/Q/s2_checks.txt")
def check_declared(role,seal,s2,ret,branch,old,members,tmp):
    r.ancestors(seal,s2,tmp);r.ancestors(s2,ret,tmp);r.ancestors(ret,branch,tmp)
    content=r.blob(ret,"docs/R16/"+role+"/RETURN.md",tmp).decode()
    r.ck(s2 in content,"return_missing_s2_ref")
    manifest=dict((k,d) for d,k in r.DIG.findall(content))
    for p in members:
        r.ck(p in manifest and r.sha(r.blob(s2,p,tmp))==manifest[p] and r.blob(s2,p,tmp)==r.blob(ret,p,tmp),"return_digest:"+p)
    for p in old:
        r.ck(r.blob(s2,p,tmp)==r.blob(seal,p,tmp),"s1_changed_in_s2:"+p)
    return {p:manifest[p] for p in members}
def compile_one(src,root,t):
    dest=t/"native_binding";_,plan=r.call(["/usr/bin/clang++","-###","-std=c++17","-O1","-Wall","-Wextra","-Werror","-fno-lto",src,"-o",dest],root,t)
    ops=[shlex.split(s) for s in plan.decode().splitlines() if s.startswith(' "')]
    r.ck(len(ops)==2 and ops[0][1]=="-cc1" and Path(ops[0][0]).resolve()==Path("/usr/bin/clang").resolve() and Path(ops[1][0]).resolve()==Path("/usr/bin/ld").resolve(),"compiler_args")
    for a in ops:
        r.ck(Path(a[a.index("-o")+1]).parent.resolve()==t.resolve(),"compiler_dest")
        r.call(a,root,t)
    return dest
def expect_rejection(f,*args):
    try: f(*args)
    except (ValueError,KeyError,OSError): return True
    raise AssertionError("negative admitted")
def admission(expected,present):
    r.ck(len(present)==2 and present==expected,"role/ref mismatch or missing peer")
def run():
    r.prepare()
    with tempfile.TemporaryDirectory(prefix="r16_i_bind_") as w:
        t=Path(w);work=t/"build";work.mkdir(); nroot=t/"n";qroot=t/"q"
        nh=check_declared("N",r.NS,N2,NR,"refs/remotes/origin/r16/native",r.NF,NAMES_N,work)
        qh=check_declared("Q",r.QS,Q2,QR,"refs/remotes/origin/r16/oracle",r.QF,NAMES_Q,work)
        nf="docs/R16/N/binding_fixture.cpp";qhsrc="docs/R16/Q/binding_check.py"
        r.persist({p:r.blob(N2,p,work) for p in (r.NF[0],nf)},nroot)
        r.persist({p:r.blob(Q2,p,work) for p in ("scripts/r16_oracle.py","docs/R16/Q/cases.txt",qhsrc)},qroot)
        exe=compile_one(nroot/nf,nroot,work)
        n,_=r.call([exe],nroot,work); extra,_=r.call([exe,"--extra"],nroot,work)
        py=[sys.executable,"-I","-S","-B",qroot/qhsrc]
        q,_=r.call([*py,"binding"],qroot,work); qx,_=r.call([*py,"checks"],qroot,work)
        r.ck(r.sha(n)==nh[NAMES_N[0]] and r.sha(extra)==nh[NAMES_N[1]] and r.sha(q)==qh[NAMES_Q[1]] and r.sha(qx)==qh[NAMES_Q[2]],"S2_DIGEST_REPLAY")
        nr,qr=v.binding(n),v.binding(q);r.ck(nr==qr,"policy disagreement")
        pins={"N":(r.NS,N2,NR),"Q":(r.QS,Q2,QR)}
        admission(pins,pins)
        cross=json.loads((HERE/"replay.json").read_bytes());m=cross["envelope"]
        x=r.blob(r.Q,"docs/R16/Q/cases.txt",work);expected=r.blob(r.Q,"docs/R16/Q/expected.txt",work)
        neg={"wrong_binding":expect_rejection(admission,pins,{"N":pins["Q"],"Q":pins["N"]}),
             "missing_peer":expect_rejection(admission,pins,{"N":pins["N"]}),
             "tamper_bytes":expect_rejection(v.metadata,m,x,expected+b" ",expected),
             "expired_reuse":expect_rejection(v.binding,n.replace(b"expired\tINVALIDATE\tINVALIDATE\t0",b"expired\tREUSE\tREUSE\t1")),
             "wrong_reader_reuse":expect_rejection(v.binding,q.replace(b"reader\tDENY\tDENY\t0",b"reader\tREUSE\tREUSE\t1"))}
        for k,lim in v.COSTS.items():
            bad={**m,"cost":{**m["cost"],k:lim+1}}
            neg["over_"+k]=expect_rejection(v.metadata,bad,x,expected,expected)
        return {"pins":pins,"digests":{"N":nh,"Q":qh},"replay_exact":True,"synthetic_only":True,"rows":nr,"negatives_rejected":neg,
                "n_extra_rows":len(extra.splitlines())-1,"q_additional_checks":qx.decode().splitlines(),"wall_s":time.monotonic()-r.START,
                "sampled_upper_tree_RSS_bytes":1024*(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss+resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss),
                "temp_alloc_upper_B":r.alloc(t),"limit":"no same-endpoint interoperability implied: N uses through inclusive, Q until exclusive"}
if __name__=="__main__":print(json.dumps(run(),indent=2,sort_keys=True))
