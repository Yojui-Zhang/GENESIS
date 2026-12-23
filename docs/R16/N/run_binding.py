#!/usr/bin/env python3
"""Replay the synthetic fixture; no world or real sensor is accessed."""
import json
from pathlib import Path
import resource
import sys
import tempfile
import time
import run_native as r

def main():
    if sys.argv[1:] not in ([],["--save-actual"]):
        raise SystemExit("usage: run_binding.py [--save-actual]")
    cpu=r.limits()
    with tempfile.TemporaryDirectory(prefix="genesis_r16n_binding_") as scratch:
        tmp=Path(scratch)
        exe=r.build(tmp,r.DOC/"binding_fixture.cpp")
        receipt={}
        for args,name,expected in [
            ([],"binding.tsv",[("same","REUSE",1),("view","REUSE",1),("goal","RECOMPUTE",1),
                               ("mesh","INVALIDATE",0),("axis","INVALIDATE",0),("scale","INVALIDATE",0),
                               ("coverage","INVALIDATE",0),("calibration","INVALIDATE",0),
                               ("expired","INVALIDATE",0),("reader","DENY",0)]),
            (["--extra"],"binding_extra.tsv",[("object","INVALIDATE",0),("before","INVALIDATE",0),
                  ("no_grant","DENY",0),("invalid_target","INVALIDATE",0),("uncertified","INVALIDATE",0)])]:
            data,_=r.direct([exe]+args,tmp)
            lines=data.decode("ascii").splitlines()
            assert lines[0]=="case_id\texpected\tactual\treused\treason"
            parsed=[line.split("\t") for line in lines[1:]]
            assert [(i,a,int(u)) for i,e,a,u,why in parsed]==expected
            assert all(e==a and why for i,e,a,u,why in parsed)
            if "--save-actual" in sys.argv:
                with (r.DOC/name).open("xb") as f:
                    f.write(data)
            else:
                assert data==(r.DOC/name).read_bytes()
            receipt[name]={"checks":len(parsed),"reused_interval":sum(x[2] for x in expected)}
    print(json.dumps({"phase":"s2","synthetic":True,"tables":receipt,"tree_as_hard_mib":896,
      "fork_probe":"EAGAIN","cpu":cpu,"max_build_allocated_bytes":r.MAXDISK,
      "tree_peak_rss_upper_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss+
          resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
      "wall_seconds":round(time.monotonic()-r.START,4)},indent=2,sort_keys=True))
if __name__=="__main__":
    main()
