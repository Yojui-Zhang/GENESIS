"""NC06: projection from one already archived NC05 output; no candidate/world import."""
import hashlib,json,pathlib,sys
from collections import Counter
NC05="d2591215837fafdfd3dd6db34ba60b56b8c262b2514961368ea7e0bb1a6eaed9"
OBS="565217d583c44f284236008795aa403abc7521a86111f1b4180d0b6b0bf8d66d"
def read(path,sha):
    b=path.read_bytes()
    assert hashlib.sha256(b).hexdigest()==sha
    return b.decode("ascii").splitlines()
def project(nc05,obs,out):
    rows=list(map(json.loads,read(nc05,NC05)))
    lines=[s.split() for s in read(obs,OBS)]
    assert len(rows)==45 and len(lines)==44
    summary=rows.pop()
    assert summary["kind"]=="summary" and summary["result"]=="NC05_ARCHIVED_INDIVIDUAL_EXPERIENCE_INTEGRATION"
    assert summary["total"]["own"]==44 and summary["total"]["verified_execution"]==41
    events=[]; finals={}; counts=Counter()
    for x,v in zip(rows,lines,strict=True):
        assert len(v)==36
        owner,tick,decision,alive,vel,reserve,cap,due,previous,maintenance,grant,continuation=map(int,v[:12])
        assert (x["kind"],x["owner"],x["tick"],int(x["is_decision"]),int(x["alive"]))==("own",owner,tick,decision,alive)
        assert x["observe"]=="accepted"
        assert x["after_observe"]["accepted"]=={"owner":owner,"tick":tick,"alive":bool(alive)}
        assert x["decision_status"]==("confirmed" if decision else "not_decision_cap" if alive else "not_decision_terminal")
        rec=x["after_observe"]["record"]; det=x["after_observe"]["detail"]
        if rec is not None:
            receipt=rec["receipt"]; con=det["confirmation"]; intent=det["intent"]
            assert receipt is not None and rec["status"] in ("confirmed","rejected")
            assert receipt==dict(tick=tick,previous=previous,maintenance=maintenance,grant=grant,
                                 continuation=continuation,due_in=due,reserve=reserve,alive=bool(alive))
            assert con["owner"]==owner and con["source_tick"]==rec["source_tick"]==tick-1
            assert con["actual"]==rec["action"]==previous==intent[0]
            d,r=con["confirmed_direction"],con["confirmed_reason"]
            assert d is None or d==intent[1];assert r is None or r==intent[2]
            events.append([owner,rec["source_tick"],tick,previous,-1 if d is None else d,-1 if r is None else r,
                           *intent,3 if rec["status"]=="confirmed" else 2,maintenance,grant,continuation,alive])
            counts[owner]+=1
        else:
            assert previous==7 and det is None
        if not decision: finals[owner]=[owner,tick,alive,previous,maintenance,grant,continuation]
    assert counts=={1:16,2:12,3:13} and len(events)==41 and len(finals)==3
    for name,data in [("events.tsv",events),("current.tsv",[finals[i] for i in (1,2,3)])]:
        with (out/name).open("x",encoding="ascii") as f:
            for row in data:f.write(" ".join(map(str,row))+"\n")
if __name__=="__main__":
    if len(sys.argv)!=4:raise SystemExit(2)
    project(*(pathlib.Path(x) for x in sys.argv[1:]))
