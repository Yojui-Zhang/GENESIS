"""Independent NC06 exact output grader from projected legal events only.
Not imported by native recall code. Same queries across all four baselines.
"""
import json,pathlib,sys
from collections import Counter
Q=["last_action","last_successful_collection","collection_directions","collection_count",
   "last_maintenance","last_consent","query_intent","confirmed_query_success"]
CAP={"B0":0,"B1":1,"B2":4,"B3":16}
def grade(event_path,current_path,actual_path,result_path):
    E={}
    for line in event_path.read_text().splitlines():
        v=list(map(int,line.split()))
        assert len(v)==14
        E.setdefault(v[0],[]).append(v)
    C={}
    for line in current_path.read_text().splitlines():
        v=list(map(int,line.split()))
        assert len(v)==7 and v[0] not in C
        C[v[0]]=v
    assert {k:len(v) for k,v in E.items()}=={1:16,2:12,3:13} and sorted(C)==[1,2,3]
    truth={}
    for owner in (1,2,3):
        cur=C[owner]
        for cfg,n in CAP.items():
            m=E[owner][-n:] if n else []
            complete=bool(n and len(E[owner])<=n)
            scope=len(m) if n else 1
            for q in Q:
                status,value,evidence="UNKNOWN",None,"none"
                if not n:
                    _,tick,alive,previous,maintenance,grant,continuation=cur
                    if q=="last_action" and previous!=7:status,value,evidence="KNOWN",previous,"current_own"
                    elif q=="last_successful_collection" and grant==2:status,value,evidence="KNOWN",tick,"current_own"
                    elif q=="collection_count" and grant==2:status,value,evidence="PARTIAL",1,"current_own"
                    elif q=="last_maintenance" and maintenance in (2,3):status,value,evidence="KNOWN",maintenance,"current_own"
                    elif q=="last_consent" and continuation in (1,2):status,value,evidence="KNOWN",continuation,"current_own"
                elif q=="last_action":
                    if m:status,value,evidence="KNOWN",m[-1][3],"actual_action"
                    elif complete:status,value,evidence="KNOWN",None,"retained_aggregate"
                elif q in ("last_successful_collection","last_maintenance","last_consent"):
                    field,valid,return_field={"last_successful_collection":(11,(2,),2),
                         "last_maintenance":(10,(2,3),10),"last_consent":(12,(1,2),12)}[q]
                    hits=[v for v in m if v[field] in valid]
                    if hits:status,value,evidence="KNOWN",hits[-1][return_field],"own_receipt"
                    elif complete:status,value,evidence="KNOWN",None,"retained_aggregate"
                elif q=="collection_count":
                    status,value,evidence=("KNOWN" if complete else "PARTIAL"),sum(v[11]==2 for v in m),"retained_aggregate"
                elif q=="collection_directions":
                    hits=[v for v in m if v[11]==2]
                    unknown=any(v[4] not in range(4) for v in hits)
                    mask=sum(1<<d for d in {v[4] for v in hits if v[4] in range(4)})
                    status,value,evidence=("KNOWN" if complete and not unknown else "PARTIAL"),mask,"retained_aggregate"
                elif q=="query_intent":
                    if any(v[8]==8 for v in m):status,value,evidence="KNOWN",1,"intent"
                    elif complete:status,value,evidence="KNOWN",0,"retained_aggregate"
                # confirmed_query_success stays UNKNOWN: no archived independent success field.
                truth[owner,cfg,q]=dict(status=status,value=value,evidence_kind=evidence,
                       retained_scope=scope,complete=complete,terminal=not bool(cur[2]))
    lines=[json.loads(s) for s in actual_path.read_text().splitlines()]
    summary=lines.pop()
    assert summary["kind"]=="summary"
    assert summary["answers"]==96 and summary["repeat_checks"]==96 and summary["read_only"] is True
    assert summary["events"]==41 and summary["current_rows"]==3
    mismatches=[]; actual_keys=set(); coverage={k:Counter() for k in CAP}
    for x in lines:
        assert x["kind"]=="answer"
        key=x["owner"],x["cfg"],x["query"]
        assert key in truth and key not in actual_keys
        actual_keys.add(key)
        got={k:x[k] for k in truth[key]}
        if got!=truth[key]:mismatches.append({"key":key,"actual":got,"expected":truth[key]})
        coverage[x["cfg"]][x["status"]]+=1
    missing=list(truth.keys()-actual_keys)
    ok=not mismatches and not missing and len(lines)==96
    with result_path.open("x",encoding="ascii") as f:
        json.dump(dict(result="NC06_BOUNDED_AUTOBIOGRAPHICAL_RECALL" if ok else "NC06_RECALL_FAIL",
                       expected=96,actual=len(lines),matches=len(lines)-len(mismatches),
                       missing=missing,mismatches=mismatches,coverage=coverage),f,indent=2)
        f.write("\n")
    return 0 if ok else 1
if __name__=="__main__":
    if len(sys.argv)!=5:raise SystemExit(2)
    raise SystemExit(grade(*(pathlib.Path(x) for x in sys.argv[1:])))
