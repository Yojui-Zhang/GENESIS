"""Pure ingress data controls for actual AgentState and World schema only."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys

ERROR = "agent memory count exceeds declared budget"


def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)


def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()


def compare(p0,p1):
    old,new=(json.loads(Path(p).read_text()) for p in (p0,p1))
    assert old["arm"]=="baseline" and new["arm"]=="candidate"
    for name in ("P0","P1","P2"):
        a,b=({x["case"]:x for x in y["cases"]}[name] for y in (old,new))
        assert a==b,(name,a,b)
    print(canonical({"positive_identical":3,"family_arm_cases":len(old["cases"])+len(new["cases"]),
                     "declared_count_only":True,"direct_list_mutation_residual_both":True,
                     "candidate_rejects_raw_ingress":True,"all_expected":True}))


def run(arm, root):
    sys.path.insert(0,str(root))
    from genesis_lite.world.autonomy import AgentState
    from genesis_lite.world.contracts import World
    from pydantic import ValidationError
    import numpy,pydantic
    for mod in ("sqlite3","_sqlite3","mujoco","torch","genesis_lite.runtime","genesis_lite.world.articulated",
                "genesis_lite.world.mujoco_backend","genesis_lite.world.timeline","genesis_lite.world.physics"):
        assert mod not in sys.modules,("unexpected dependency",mod)
    for cls,path in ((AgentState,"genesis_lite/world/autonomy.py"),(World,"genesis_lite/world/contracts.py")):
        assert Path(sys.modules[cls.__module__].__file__).resolve()==(root/path).resolve(),cls
    candidate=arm=="candidate"
    assert arm in ("baseline","candidate")

    def raw(memory,budget):
        return {"mode":"idle","memory_budget":budget,"memory":list(memory)}

    def world_raw(agent):
        return {"definitions":{"body":{"parts":[{"id":"shell"}]}},"objects":[
                 {"id":"A","kind":"body","dynamic":False,"agent":agent},
                 {"id":"B","kind":"body","dynamic":False,"agent":None}]}

    def state(a):
        return {"budget":a.memory_budget,"count":len(a.memory),"memory":list(a.memory)}

    def parse(cls, payload):
        before=canonical(payload)
        try:
            obj=cls.model_validate(payload)
        except ValidationError as exc:
            errs=exc.errors()
            rec={"accepted":False,"loc":[list(x["loc"]) for x in errs],
                 "declared_count_error":any(ERROR in x["msg"] for x in errs)}
        else:
            a=obj if cls is AgentState else obj.objects[0].agent
            rec={"accepted":True,**state(a),"digest":digest(obj.model_dump(mode="json"))}
            if cls is World:
                rec["passive_is_none"]=obj.objects[1].agent is None
                rec["ids"]=[x.id for x in obj.objects]
                assert rec["passive_is_none"] and rec["ids"]==["A","B"]
        assert canonical(payload)==before,"caller data changed by validation"
        return rec

    def accepted(rec,memory,budget):
        if rec["accepted"]:
            assert rec["memory"]==memory and rec["budget"]==budget and rec["count"]==len(memory),rec
        return rec["accepted"]

    def reject(rec,loc):
        assert not rec["accepted"] and rec["declared_count_error"] and loc in rec["loc"],rec

    rows=[]
    for name,mem in (("P0",["a"]),("P1",["a","b"])):
        p=raw(mem,2);a=parse(AgentState,p);w=parse(World,world_raw(p))
        assert accepted(a,mem,2) and accepted(w,mem,2)
        rows.append({"case":name,"agent":a,"world":w})

    p=raw(["a","b","c"],2);a=parse(AgentState,p);w=parse(World,world_raw(p))
    if candidate:
        reject(a,[]);reject(w,["objects",0,"agent"])
    else:
        assert accepted(a,p["memory"],2) and accepted(w,p["memory"],2)
    rows.append({"case":"N1","agent":a,"world":w})

    a=AgentState.model_validate(raw(["a","b"],2))
    a.memory_budget=3   # authorized change in this pure data fixture only
    a.memory=["a","b","c"]
    p=a.model_dump(mode="json");w=parse(World,world_raw(p))
    assert accepted(w,["a","b","c"],3) and state(a)=={"budget":3,"count":3,"memory":["a","b","c"]}
    rows.append({"case":"P2","agent":{**state(a),"digest":digest(p)},"world":w})

    live=World.model_validate(world_raw(raw(["a","b"],2)))
    live.objects[0].agent.memory.append("c") # deliberately bypass assignment validation
    before=state(live.objects[0].agent); p=live.model_dump(mode="json"); w=parse(World,p)
    assert before==state(live.objects[0].agent)=={"budget":2,"count":3,"memory":["a","b","c"]}
    if candidate:reject(w,["objects",0,"agent"])
    else:assert accepted(w,["a","b","c"],2)
    rows.append({"case":"R1","live_after_append":before,"same_live_after_reingress":True,"raw_reingress":w})

    a=AgentState.model_validate(raw(["a","b","c"],3)); setter_error=False
    try:a.memory_budget=2
    except ValidationError as exc:
        assert ERROR in str(exc)
        setter_error=True
    assert setter_error==candidate,"unexpected setter outcome"
    post=state(a);assert post["count"]==3 and post["memory"]==["a","b","c"] and post["budget"] in (2,3)
    if not candidate:assert post["budget"]==2
    dirty=post["count"]>post["budget"]
    p=a.model_dump(mode="json"); ar=parse(AgentState,p); wr=parse(World,world_raw(p))
    if candidate and dirty:
        reject(ar,[]);reject(wr,["objects",0,"agent"])
    else:
        assert accepted(ar,post["memory"],post["budget"]) and accepted(wr,post["memory"],post["budget"])
    rows.append({"case":"R2","setter_validation_error":setter_error,"post":post,"dirty":dirty,
                 "agent_raw_reingress":ar,"world_raw_reingress":wr})
    print(canonical({"arm":arm,"python":sys.version.split()[0],"numpy":numpy.__version__,"pydantic":pydantic.__version__,
                     "source_sha256":hashlib.sha256((root/"genesis_lite/world/autonomy.py").read_bytes()).hexdigest(),
                     "contracts_sha256":hashlib.sha256((root/"genesis_lite/world/contracts.py").read_bytes()).hexdigest(),
                     "cases":rows,"all_expected":True}))


if sys.argv[1]=="compare":compare(sys.argv[2],sys.argv[3])
else:run(sys.argv[1],Path(sys.argv[2]).resolve())
