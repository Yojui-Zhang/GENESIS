"""G1a: fixed, synthetic paired questions, separate gold, blind two-arm CPU monitoring and post-seal scoring.

The prediction worker never imports this module or receives a scorer/gold path or digest.
The test is about sixteen specific prompts, not formal G1 acceptance.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import signal
import subprocess
import sys
import time

P_SHA="591a8cbee79819a67d972ab36d9216ad3d7ae47fe6f0ee4143cb8b9a31e759e8"
FAMILIES=("W","K","T","P"); LANGS=("zh-Hant","en"); ARMS=("base","adapter")
FLDS={"kind","count","relation","anchor","color","scale","material","dynamic"}
STATES={"valid","invalid","timeout","interrupted","not_attempted"}
WORKER="scripts.predict_semantic_plans";BUDGET=2048; GAP=.12; GEOM_TOL=1e-8
ROOT=Path(__file__).resolve().parents[1]


def need(c,m):
    if not c:raise ValueError(m)


def encode(v):
    return (json.dumps(v,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":"))+"\n").encode()


def sha(b):return hashlib.sha256(b).hexdigest()
def hf(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def put(p,b):
    with Path(p).open("xb") as f:f.write(b)


def dump(p,v):put(p,encode(v))
def load(p):
    p=Path(p);need(not p.is_symlink() and p.is_file(),"expected regular sealed file")
    return json.loads(p.read_bytes())


def read_public(p):
    r=[json.loads(b) for b in Path(p).read_bytes().splitlines()]
    need(len(r)==16 and all(isinstance(x,dict) and set(x)=={"id","prompt","world"} for x in r),"bad public schema or denominator")
    ids=[x["id"] for x in r]
    need(len(set(ids))==16 and all(re.fullmatch(r"[0-9a-f]{24}",i) for i in ids),"unexpected or duplicate public row IDs")
    return r


def synthetic_world(f,cell):
    from genesis_lite.world.contracts import World,Object
    from genesis_lite.world.registry import builtin
    defs=builtin()
    if f=="W":
        # Canonical existing object order stays fixed, even though the visible positions swap.
        loc=(-3.,3.) if cell==0 else (3.,-3.)
        rows=[("melu","box",loc[0],0.),("tavi","box",loc[1],0.)]
    elif f=="K":
        descriptions=("Desk organizer for loose paper clips. 收納桌上散落的迴紋針。",
                      "Small stand for displaying a notice card. 用來展示小型告示卡。")
        for k,desc in zip(("benu","sova"),descriptions if cell==0 else descriptions[::-1],strict=True):
            defs[k]=defs["box"].model_copy(deep=True,update={"description":desc})
        rows=[("neru","box",0.,0.)]
    elif f=="T":
        rows=[("lavi","box",0.,0.),("mepo","box",0.,6.)]
    else:
        rows=[("tesi","box",0.,3.),("pavu","box",0.,-3.)]
    return World(definitions=defs,objects=[Object(id=i,kind=k,position=(x,y,.5),dynamic=False) for i,k,x,y in rows])


# No teacher outputs, old prompt files, retrieved examples, user scenes or generated predictions used.
def wording(f,lang,cell):
    zh=lang=="zh-Hant"
    if f=="W":
        text=("保留場景中的兩個方盒，在最左邊那個的正上方留一點空隙，加一顆球。"
              if zh else "Keep both boxes in the scene. Add one sphere directly above the leftmost box, with a little clearance.")
    elif f=="K":
        text=("保留場景，在 neru 右側加一件物品。請選登錄說明裡用來收納散落迴紋針的那一類。"
              if zh else "Keep the existing scene and place one item to the right of neru. Choose the registered type described as a holder for loose paper clips.")
    elif f=="T":
        a=(("左","右") if zh else ("left","right"))[cell]
        text=(f"原來的東西都留著，請在 lavi 的{a}側添一顆球。" if zh else
              f"Leave everything in place and add one sphere to the {a} of lavi.")
    elif f=="P":
        text=(("不用移除任何東西。在最前方的那個方盒正上方懸放一個橢球，別讓兩者相碰。",
               "請在現有方盒中找出 y 座標最小的那個；維持原場景，只在它上頭加一個不接觸的橢球。")
              if zh else
              ("Keep what is already there. Suspend one ellipsoid directly above the frontmost box without touching it.",
               "Use the existing box with the smallest Y coordinate as the reference. Leave the scene intact and add a single ellipsoid over it with a gap."))[cell]
    else:raise ValueError("unknown synthetic family")
    return text+(" 新增物件用綠色（RGB 0,1,0）、材質名稱「matte ceramic」、比例 (1,1,1)，設為靜止，不參與動態移動。"
            if zh else ' Give the new object green RGB (0,1,0), use the material name "matte ceramic" and unit scale (1,1,1), and make it static.')


def intended(f,cell):
    # Independent author's declared expected values. Never pass these, cell/family or this code to inference.
    if f=="W":kind,rel,anchor="sphere","above",("melu","tavi")[cell]
    elif f=="K":kind,rel,anchor=("benu","sova")[cell],"right","neru"
    elif f=="T":kind,rel,anchor="sphere",("left","right")[cell],"lavi"
    elif f=="P":kind,rel,anchor="ellipsoid","above","pavu"
    else:raise ValueError("unknown synthetic family")
    return dict(mode="append",groups=[dict(kind=kind,count=1,relation=rel,anchor=anchor,color=[0.,1.,0.],
                scale=[1.,1.,1.],material="matte ceramic",dynamic=False)])


def make_documents():
    # IDs are purely random-looking draws independent of any answers. Order is fixed and shared across arms.
    order=[("K","en",1),("T","zh-Hant",0),("W","zh-Hant",1),("P","en",0),
           ("W","en",0),("P","zh-Hant",1),("K","zh-Hant",0),("T","en",1),
           ("P","zh-Hant",0),("W","zh-Hant",0),("T","en",0),("K","en",0),
           ("T","zh-Hant",1),("K","zh-Hant",1),("P","en",1),("W","en",1)]
    rng=random.Random(31720491);ids=["%024x"%rng.getrandbits(96) for _ in order]
    pub=[];gold=[]
    for rid,(f,lang,c) in zip(ids,order,strict=True):
        pub.append(dict(id=rid,prompt=wording(f,lang,c),world=synthetic_world(f,c).model_dump(mode="json")))
        gold.append(dict(id=rid,family=f,language=lang,cell=c,expected=intended(f,c)))
    return pub,gold


def strict_plan(obj):
    from genesis_lite.planning import Plan
    need(isinstance(obj,dict) and set(obj)=={"mode","groups"} and isinstance(obj["groups"],list) and
         all(isinstance(g,dict) and set(g)==FLDS for g in obj["groups"]),"incomplete original neural Plan; no Pydantic defaults")
    return Plan.model_validate(obj)


def compact_core(p):
    gs=p.groups
    return (p.mode,len(gs),gs[0].kind,gs[0].count,gs[0].relation,gs[0].anchor) if len(gs)==1 else (p.mode,len(gs),None,None,None,None)


def placement(world,after,e):
    import numpy as np
    from genesis_lite.planning import object_bounds
    kinds={o.id:o for o in world.objects};new=[o for o in after.objects if o.id not in kinds]
    before=world.model_dump(mode="json");recovered=after.model_dump(mode="json");recovered["objects"]=[o for o in recovered["objects"] if o["id"] in kinds]
    preserved=before==recovered
    if len(new)!=1 or len(e.groups)!=1 or e.groups[0].anchor not in kinds:
        return dict(existing_world_exact=preserved,new_count=len(new),requested_geometry=False,max_abs_m=None)
    group=e.groups[0];anchor=kinds[group.anchor];a=object_bounds(anchor,world.definitions[anchor.kind])
    b=object_bounds(new[0],after.definitions[new[0].kind]);rel=group.relation
    if rel in ("left","right","front","behind"):
        ax=0 if rel in ("left","right") else 1
        gap=(a.low[ax]-b.high[ax]) if rel in ("left","front") else (b.low[ax]-a.high[ax])
        residuals=[gap-GAP,a.center[1-ax]-b.center[1-ax],b.low[2]]
    elif rel=="above":residuals=[b.low[2]-a.high[2]-GAP,*(b.center[:2]-a.center[:2])]
    else:return dict(existing_world_exact=preserved,new_count=1,requested_geometry=False,max_abs_m=None)
    err=max(map(abs,residuals))
    return dict(existing_world_exact=preserved,new_count=1,requested_geometry=bool(preserved and err<=GEOM_TOL),max_abs_m=float(err))


def verify_design(pub,key):
    from genesis_lite.world.contracts import World
    from genesis_lite.planning import context,compile_plan
    need(len(pub)==len(key)==16 and [r["id"] for r in pub]==[r["id"] for r in key] and len({r["id"] for r in pub})==16,"dataset misalignment")
    by={}
    for r,k in zip(pub,key,strict=True):
        need(set(r)=={"id","world","prompt"} and set(k)=={"id","family","language","cell","expected"},"dataflow boundary")
        w=World.model_validate(r["world"]);v=context(w);e=strict_plan(k["expected"]);after=compile_plan(e,w,BUDGET)
        need(placement(w,after,e)["requested_geometry"] and compact_core(e)[:2]==("append",1),"intended cannot be separately realized")
        need(all(set(o)=={"id","kind","position","aabb_m"} for o in v["existing"]),"unexpected visible world fields")
        family,lang,c=k["family"],k["language"],k["cell"];subkey=(family,lang,c)
        need(subkey not in by and family in FAMILIES and lang in LANGS and c in (0,1),"duplicate or outside expected pair")
        targets=e.groups[0];need(targets.count==1 and targets.dynamic is False and targets.color==(0,1,0) and targets.scale==(1,1,1)
            and targets.material=="matte ceramic" and len({o["id"] for o in v["existing"]})==len(v["existing"]),"hidden or underspecified attributes")
        if family=="W":
            objects=v["existing"];need(len(objects)==2 and objects[0]["kind"]==objects[1]["kind"] and
                 objects[0]["position"][0]!=objects[1]["position"][0] and min(objects,key=lambda o:o["position"][0])["id"]==targets.anchor,"W not uniquely visible")
        if family=="K":
            matches=[name for name,a in v["registry"].items() if "loose paper clips" in a["description"]]
            need(matches==[targets.kind],"K ordinary declared use not unique")
        if family=="P":need(min(v["existing"],key=lambda o:o["position"][1])["id"]==targets.anchor,"P visible grounding")
        by[subkey]=(r,k,v)
    for family in FAMILIES:
        for cell in (0,1):
            l=by[family,"en",cell];r=by[family,"zh-Hant",cell]
            need(l[0]["world"]==r[0]["world"] and l[1]["expected"]==r[1]["expected"] and l[0]["prompt"]!=r[0]["prompt"],"translation answer/world mismatch")
        for lang in LANGS:
            a,b=[by[family,lang,c] for c in (0,1)]
            pa,ka,va=a;pb,kb,vb=b;ea,eb=ka["expected"],kb["expected"]
            diff={j for j in FLDS if ea["groups"][0][j]!=eb["groups"][0][j]}
            need(diff=={"W":{"anchor"},"K":{"kind"},"T":{"relation"},"P":set()}[family],"intervention changed extra semantic slot")
            if family in ("W","K"):need(pa["prompt"]==pb["prompt"],"world intervention changed language")
            else:need(pa["world"]==pb["world"] and pa["prompt"]!=pb["prompt"],"wording intervention changed world or not text")
            if family=="W":
                need(va["registry"]==vb["registry"] and [o["id"] for o in va["existing"]]==[o["id"] for o in vb["existing"]],"world/reordering confound")
                for ai,bi in zip(va["existing"],vb["existing"][::-1],strict=True):
                    need(ai["position"]==bi["position"] and ai["aabb_m"]==bi["aabb_m"],"non-mirrored visible position/AABB")
            elif family=="K":
                need(va["existing"]==vb["existing"] and list(va["registry"])==list(vb["registry"]),"registry order or scene confound")
                da={k:dict(v) for k,v in va["registry"].items()};db={k:dict(v) for k,v in vb["registry"].items()}
                for k in ("benu","sova"):da[k].pop("description");db[k].pop("description")
                need(da==db and va["registry"]["benu"]["description"]==vb["registry"]["sova"]["description"] and
                     va["registry"]["sova"]["description"]==vb["registry"]["benu"]["description"],"K changed non-description geometry")
            elif family=="T":
                old,new=(("左側","右側") if lang=="zh-Hant" else ("the left of","the right of"))
                need(pa["prompt"].count(old)==1 and pa["prompt"].replace(old,new)==pb["prompt"],"T not a single opposite phrase")
    return True


def freeze(folder):
    import resource
    ts=time.monotonic()
    from transformers import AutoTokenizer
    from genesis_lite.language import chat
    from genesis_lite.planning import messages
    from genesis_lite.world.contracts import World
    folder=Path(folder);folder.mkdir(mode=0o700)
    (folder/"public").mkdir(mode=0o700);(folder/"judge").mkdir(mode=0o700)
    pub,keys=make_documents();verify_design(pub,keys)
    pf=folder/"public"/"rows.jsonl";put(pf,b"".join(map(encode,pub)))
    need(read_public(pf)==pub,"public serialization")
    gold={"schema":"g1a.separated-gold.v1","public_sha256":hf(pf),"rows":keys}
    gf=folder/"judge"/"gold.json";dump(gf,gold)
    tok=AutoTokenizer.from_pretrained(ROOT/"models/qwen3-0.6b",local_files_only=True,trust_remote_code=False)
    lens=[]
    for r,k in zip(pub,keys,strict=True):
        prefix=chat(tok,messages(r["prompt"],World.model_validate(r["world"]),BUDGET))
        ni=len(tok(prefix,add_special_tokens=False)["input_ids"])
        ne=len(tok(strict_plan(k["expected"]).model_dump_json(),add_special_tokens=False)["input_ids"])
        need(ni+256<=4096 and 0<ne<=256,"registered answer/prompt not representable within frozen request budget")
        lens.append((ni,ne))
    b=dict(schema="g1a.pre-generation.v1",public_sha256=hf(pf),gold_sha256=hf(gf),rows=16,
           single_group_full_plan_compiles=True,paired_visible_changes_prechecked=True,
           input_tokens_range=[min(n for n,e in lens),max(n for n,e in lens)],compact_expected_tokens_range=[min(e for n,e in lens),max(e for n,e in lens)],
           expected_token_count_is_not_a_generation_measure=True)
    dump(folder/"commitments.json",b)
    dump(folder/"preparation-cost.json",dict(schema="g1a.input-preflight-cost.v1",design_commitment_sha256=hf(folder/"commitments.json"),
         elapsed_s=time.monotonic()-ts,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
         only_synthetic_authoring_tokenizer_and_compile=True,no_causal_lm_forward=True))
    print(json.dumps({**b,"commitments_sha256":hf(folder/"commitments.json")},sort_keys=True))


def sealed_arm(root,arm,pub,ph,worker_h,evidence):
    a=Path(root)/arm;sp=a/"seal.json";pp=a/"predictions.json"
    need(hf(sp)==evidence["seal_sha256"] and hf(pp)==evidence["predictions_sha256"],"external prediction/seal anchor mismatch")
    s=load(sp);m=load(pp)
    for x in (s,m):need(x.get("arm")==arm and x.get("public_sha256")==ph and x.get("lock_sha256")==worker_h,"swapped arm or incompatible inputs")
    need(s["predictions_sha256"]==hf(pp) and s["rows"]==16,"incomplete prediction seal")
    rows=m["rows"];need(isinstance(rows,list) and len(rows)==16 and [q["id"] for q in rows]==[p["id"] for p in pub],"missing/duplicate/incorrectly ordered rows")
    run=load(a/"run.json");rh=hf(a/"run.json")
    need(s.get("run_sha256")==rh and run.get("arm")==arm and run.get("public_sha256")==ph and run.get("lock_sha256")==worker_h and
         run.get("ids")==[x["id"] for x in pub] and (run.get("token_budget"),run.get("object_budget"),run.get("max_new_tokens"))==(4096,2048,256),"run/seal contract mismatch")
    for i,(q,r) in enumerate(zip(rows,pub,strict=True)):
        need(q.get("index")==i and q.get("arm")==arm and q.get("run_sha256")==rh and q.get("input_sha256")==sha(encode(r)) and
             q.get("world_sha256")==sha(encode(r["world"])) and q.get("prompt_sha256")==sha(r["prompt"].encode()),"per-row public identity mismatch")
        need(q.get("status") in STATES and all(k in q for k in ("plan","raw","prompt_tokens","generated_tokens","ended_eos","hit_token_cap","json_valid","schema_valid","compile_valid")),"unrecognized prediction evidence")
        if q["status"]=="valid":need(isinstance(q["plan"],dict) and isinstance(q["raw"],str) and q["compile_valid"] is True,"invalid claim of successful original plan")
        else:need(q["plan"] is None,"unusable prediction has normalized plan")
    return rows


def score_row(r,k,out):
    from genesis_lite.benchmark import compare_plan
    from genesis_lite.planning import compile_plan
    from genesis_lite.world.contracts import World
    pseudo={t:out.get(t) for t in ("id","status","elapsed_s","prompt_tokens","generated_tokens","ended_eos","hit_token_cap","json_valid","schema_valid","compile_valid")}
    pseudo.update(family=k["family"],language=k["language"],cell=k["cell"],original_neural_valid=out["status"]=="valid",core=False,full_exact=False,
                  shape_complete=True if out["status"]=="valid" else out.get("schema_valid"),requested_geometry=None,core_signature=None)
    if out["status"]!="valid":return pseudo,None
    # A malformed raw completion cannot become a correct answer via normalization/storage defaults.
    w=World.model_validate(r["world"]);exp=strict_plan(k["expected"])
    raw=strict_plan(json.loads(out["raw"]));actual=strict_plan(out["plan"])
    need(raw==actual,"sealed raw and normalized plan disagree")
    after=compile_plan(actual,w,BUDGET);met=compare_plan(exp,actual);geom=placement(w,after,exp)
    pseudo.update(original_compare_plan=met,full_exact=bool(met["exact"]),core=compact_core(exp)==compact_core(actual),
                  core_signature=list(compact_core(actual)),requested_geometry=geom)
    return pseudo,actual


def paired_pair(records,plans,fam):
    from genesis_lite.benchmark import compare_plan
    ls=[x["status"] for x in records];unknown=[v in ("not_attempted","timeout","interrupted") for v in ls]
    coreflip=False;fullflip=False
    if all(p is not None for p in plans):
        s,t=[compact_core(p) for p in plans]
        j={"W":5,"K":2,"T":4}.get(fam)
        coreflip=(s==t if j is None else s[j]!=t[j])
        fullflip=(bool(compare_plan(plans[0],plans[1])["exact"]) if j is None else coreflip)
    labels={}
    for m,good in (("core",coreflip),("full_exact",fullflip)):
        both=bool(all(r[m] for r in records) and good)
        lower=int(both);upper=int(both or (any(unknown) and all(r[m] or u for r,u in zip(records,unknown,strict=True))))
        labels[m]=dict(both_correct_and_right_change=both,observable_change_or_invariance=good,lower=lower,upper=upper)
    return dict(family=fam,ids=[r["id"] for r in records],statuses=ls,**labels)


def rates(rows):
    n=len(rows);u=sum(q["status"] in ("not_attempted","timeout","interrupted") for q in rows)
    types={s:sum(q["status"]==s for q in rows) for s in sorted(STATES)}
    stages={k:{"true":sum(q[k] is True for q in rows),"false":sum(q[k] is False for q in rows),
               "unobserved":sum(q[k] is None for q in rows)} for k in ("json_valid","schema_valid","compile_valid")}
    return dict(denominator=n,statuses=types,observed_stages=stages,conclusive_valid_or_invalid=n-u,
       independently_geometry_correct=sum(bool(q["requested_geometry"] and q["requested_geometry"]["requested_geometry"]) for q in rows),
       estimated_full_plan_successes_not_a_generalization_rate={v:dict(hits=sum(q[v] for q in rows),denominator=n,
                  lower=sum(q[v] for q in rows)/n,upper=(sum(q[v] for q in rows)+u)/n) for v in ("core","full_exact")})


def score(root,design,dh,worker_h):
    # No access to gold until BOTH independently sealed files and their complete public identities are verified.
    root=Path(root);design=Path(design)
    commits=load(design/"commitments.json");need(hf(design/"commitments.json")==dh,"design commitment mismatch")
    ph=commits["public_sha256"];pf=design/"public"/"rows.jsonl";need(hf(pf)==ph,"public SHA mismatch")
    pub=read_public(pf);anchors=load(root/"independent-seals.json")
    need(anchors["public_sha256"]==ph and anchors["worker_lock_sha256"]==worker_h and set(anchors["arms"])==set(ARMS),"missing separate arm attestations")
    pred={a:sealed_arm(root,a,pub,ph,worker_h,anchors["arms"][a]) for a in ARMS}
    src=load(root/"sources.json")
    need(hf(root/"sources.json")==anchors["combined_source_sha256"] and
         src["scoring_and_local_source_closure"]==local_sources() and src["prediction_preflight"]["lock_sha256"]==worker_h,
         "source changed after registration; do not open the answer key")
    file=design/"judge"/"gold.json";need(hf(file)==commits["gold_sha256"],"gold SHA mismatch")
    keys=load(file);need(keys["schema"]=="g1a.separated-gold.v1" and keys["public_sha256"]==ph,"wrong sealed gold")
    key=keys["rows"];verify_design(pub,key)
    result=dict(schema="g1a.independent-science.v1",protocol_sha256=P_SHA,design_sha256=dh,
        public_sha256=ph,gold_sha256=commits["gold_sha256"],worker_lock_sha256=worker_h,arm_anchors=anchors["arms"],arms={},
        geometric_tolerance_m=GEOM_TOL,independent_structure_families=4,rows_per_arm=16,paired_cells_per_arm=8,
        same_translation_and_model_rows_are_not_independent=True,original_G1_acceptance="not run; no inference about 200-case G1, B41, M1 or M2")
    for arm in ARMS:
        details=[];lookup={}
        for r,k,out in zip(pub,key,pred[arm],strict=True):
            detail,plan=score_row(r,k,out);details.append(detail)
            lookup[k["family"],k["language"],k["cell"]]=(detail,plan)
        pairs=[]
        for f in FAMILIES:
            for lang in LANGS:
                both=[lookup[f,lang,j] for j in (0,1)]
                ab=paired_pair([a[0] for a in both],[a[1] for a in both],f);ab["language"]=lang;pairs.append(ab)
        def pt(ps):
            return {key:dict(hits=sum(p[key]["lower"] for p in ps),lower=sum(p[key]["lower"] for p in ps),upper=sum(p[key]["upper"] for p in ps),denominator=len(ps)) for key in ("core","full_exact")}
        result["arms"][arm]=dict(rows=details,all_rows=rates(details),by_language={l:rates([r for r in details if r["language"]==l]) for l in LANGS},
             by_family={f:rates([r for r in details if r["family"]==f]) for f in FAMILIES},
             by_cell={str(c):rates([r for r in details if r["cell"]==c]) for c in (0,1)},pairs=pairs,
             pair_totals=pt(pairs),pair_by_language={l:pt([p for p in pairs if p["language"]==l]) for l in LANGS},
             actual_token_measurements={"prompt_known":sum(r["prompt_tokens"] is not None for r in details),
                "generated_known":sum(r["generated_tokens"] is not None for r in details),"generated_sum_over_known":sum(r["generated_tokens"] or 0 for r in details),
                "eos_known_true":sum(r["ended_eos"] is True for r in details),"hit_token_cap_known_true":sum(r["hit_token_cap"] is True for r in details)},
             full_or_core_only_on_compiled_original_predictions=True)
    # Report paired wins and losses, not an iid trial count or a statistical significance test.
    ab,bb=[result["arms"][a]["rows"] for a in ARMS]
    token_pairs=[(x,y) for x,y in zip(pred["base"],pred["adapter"],strict=True) if x.get("prompt_token_sha256") and y.get("prompt_token_sha256")]
    result["observed_identical_input_tokens"]={"both_observed":len(token_pairs),"matched":sum(
       x["prompt_token_sha256"]==y["prompt_token_sha256"] and x["prompt_tokens"]==y["prompt_tokens"] for x,y in token_pairs),
       "unobserved_pairs_not_asserted_equal":16-len(token_pairs)}
    result["paired_outcomes"]={}
    for key_metric in ("core","full_exact"):
        bins={"both_correct":0,"base_only":0,"adapter_only":0,"both_known_incorrect":0,"unresolved":0}
        for x,y in zip(ab,bb,strict=True):
            if x["status"] not in ("valid","invalid") or y["status"] not in ("valid","invalid"):bins["unresolved"]+=1;continue
            bins["both_correct" if x[key_metric] and y[key_metric] else "base_only" if x[key_metric] else "adapter_only" if y[key_metric] else "both_known_incorrect"]+=1
        result["paired_outcomes"][key_metric]=bins
    return result


def clean_env():
    # The clean allowlist contains no parent task/scoring credentials, foreign runner state, or expected-result paths.
    env={k:os.environ[k] for k in ("HOME","PATH","LANG","LC_ALL","LC_CTYPE","TMPDIR","LD_LIBRARY_PATH") if k in os.environ}
    env.update(PYTHONDONTWRITEBYTECODE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",CUDA_VISIBLE_DEVICES="",
               TOKENIZERS_PARALLELISM="false",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",
               BLIS_NUM_THREADS="1",VECLIB_MAXIMUM_THREADS="1",OMP_DYNAMIC="FALSE",MKL_DYNAMIC="FALSE")
    return env


def local_sources():
    import ast
    explicit=("docs/G1A_PROTOCOL.md","scripts/study_semantic_grounding.py","tests/test_semantic_grounding.py",
              "scripts/predict_semantic_plans.py","tests/test_semantic_plan_prediction.py")
    result={s:hf(ROOT/s) for s in explicit}
    initial=["genesis_lite.benchmark","genesis_lite.planning","genesis_lite.language"];todo=initial[:];visited=set()
    def module(n):
        p=ROOT/(n.replace(".","/")+".py")
        if p.is_file():return p
        p=ROOT/n.replace(".","/")/"__init__.py"
        return p if p.is_file() else None
    while todo:
        n=todo.pop()
        if n in visited:continue
        visited.add(n);p=module(n)
        if p is None:continue
        s=p.read_bytes();result[str(p.relative_to(ROOT))]=sha(s)
        b=n.split(".");is_package=p.name=="__init__.py"
        for i in range(1,len(b)):todo.append(".".join(b[:i]))
        for node in ast.walk(ast.parse(s)):
            targets=[]
            if isinstance(node,ast.Import):
                targets=[v.name for v in node.names]
            elif isinstance(node,ast.ImportFrom):
                if node.level:
                    prefix=b if is_package else b[:-1]
                    if node.level>1:prefix=prefix[:-(node.level-1)]
                    name=".".join(prefix+([node.module] if node.module else []))
                else:name=node.module or ""
                targets=[name]+[".".join((name,i.name)) for i in node.names]
            todo.extend(k for k in targets if k.startswith("genesis_lite") and k not in visited and module(k) is not None)
    need(result[explicit[0]]==P_SHA,"frozen protocol mismatch")
    return dict(sorted(result.items()))


def full_lock():
    p=subprocess.run([sys.executable,"-B","-m",WORKER,"--preflight"],cwd=ROOT,env=clean_env(),capture_output=True,check=True,timeout=120)
    r=json.loads(p.stdout);h=r["lock_sha256"];body={k:v for k,v in r.items() if k!="lock_sha256"}
    need(re.fullmatch("[0-9a-f]{64}",h) and sha(encode(body))==h,"worker preflight noncanonical or changed")
    return dict(schema="g1a.combined-source.v1",protocol_sha256=P_SHA,scoring_and_local_source_closure=local_sources(),prediction_preflight=r)


def rss(pid):
    try:
        for l in Path("/proc/%d/status"%pid).read_text().splitlines():
            if l.startswith("VmRSS:"):return int(l.split()[1])
    except (FileNotFoundError,ProcessLookupError):pass
    return 0


def tree(pid):
    seen=set();todo=[pid];kb=0
    while todo:
        k=todo.pop()
        if k in seen:continue
        seen.add(k);kb+=rss(k)
        for c in Path("/proc/%d/task"%k).glob("*/children"):
            try:todo.extend(int(x) for x in c.read_text().split())
            except (FileNotFoundError,ProcessLookupError):pass
    return kb


def db_size(p):
    n=0
    for x in Path(p).rglob("*"):
        try:
            if x.is_file() and not x.is_symlink():n+=x.stat().st_size
        except FileNotFoundError:pass
    return n


class Monitor:
    def __init__(self,root,design,start,env):
        self.root=root;self.design=design;self.start=start;self.env=env;self.stages={};self.stop=None;self.peak=0;self.disk=0

    def run(self,tag,args,cap):
        if self.stop:
            self.stages[tag]=dict(status="not_attempted",cause=self.stop);return False
        start=time.monotonic(); proc=None; cause=None; local_peak=0
        with (self.root/(tag+".log")).open("xb") as f:
            cmd=["/usr/bin/time","-f","%e %M %x","-o",str(self.root/(tag+".time")),*args]
            proc=subprocess.Popen(cmd,cwd=ROOT,env=self.env,stdout=f,stderr=f,start_new_session=True)
            try:
                while proc.poll() is None:
                    now=time.monotonic();t=tree(proc.pid)+rss(os.getpid());local_peak=max(local_peak,t);self.peak=max(self.peak,t)
                    self.disk=max(self.disk,db_size(self.root)+db_size(self.design))
                    if now-self.start>=1800:self.stop=cause="total_timeout"
                    elif t>6*1024**2:self.stop=cause="rss_cap"
                    elif self.disk>128*1024**2:self.stop=cause="disk_cap"
                    elif now-start>=cap:cause="stage_timeout"
                    if cause:
                        try:os.killpg(proc.pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                        proc.wait();break
                    time.sleep(.08)
            finally:
                if proc.poll() is None:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    proc.wait()
        tt=self.root/(tag+".time");lines=tt.read_text().splitlines() if tt.is_file() else []
        parts=lines[-1].split() if lines else []
        gt=dict(seconds=float(parts[0]),peak_kib=int(parts[1]),exit=int(parts[2])) if len(parts)==3 else None
        elapsed=time.monotonic()-start
        if gt and gt["peak_kib"]>6*1024**2:self.stop=cause="rss_cap"
        self.stages[tag]=dict(status="completed" if proc.returncode==0 and not cause else "stopped",exit_code=proc.returncode,reason=cause,
                   wall_s=elapsed,sampled_tree_kib=local_peak,gnu_time=gt)
        return proc.returncode==0 and not cause


def formal(root,design,dh,full_h):
    # This publishing/supervision process hashes but does not parse either arm's predictions.
    import resource
    start=time.monotonic();root=Path(root).absolute();design=Path(design).absolute()
    need(not root.exists() and design!=root and design not in root.parents and root not in design.parents,"formal directory must be new and separate from answer store")
    root.mkdir(mode=0o700);env=clean_env();aff=sorted(os.sched_getaffinity(0))[:2];need(aff,"no authorized CPU")
    os.sched_setaffinity(0,aff);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    prep=load(design/"preparation-cost.json")
    need(prep["design_commitment_sha256"]==dh and 0<=prep["elapsed_s"]<120 and 0<prep["peak_rss_kib"]<6*1024**2,"input preparation costs missing or excessive")
    start-=prep["elapsed_s"]
    mon=Monitor(root,design,start,env);mon.peak=prep["peak_rss_kib"]
    pf=design/"public"/"rows.jsonl";cm=load(design/"commitments.json")
    need(hf(design/"commitments.json")==dh and hf(pf)==cm["public_sha256"] and len(read_public(pf))==16,"external design/public SHA mismatch")
    need(mon.run("source-check",[sys.executable,"-B","-m","scripts.study_semantic_grounding","--source-manifest",str(root/"sources.json")],100),"formal source check failed")
    locked=load(root/"sources.json");need(hf(root/"sources.json")==full_h,"external code/asset manifest disagreement")
    worker_h=locked["prediction_preflight"]["lock_sha256"];ph=cm["public_sha256"]
    # Duplicate only the public bytes. Neither worker knows a path containing the judge, a grouped key or the other predictions.
    (root/"input").mkdir(mode=0o700);visible=root/"input"/"rows.jsonl";put(visible,pf.read_bytes());need(hf(visible)==ph,"private public-only copy drift")
    cert=dict(public_sha256=ph,worker_lock_sha256=worker_h,combined_source_sha256=full_h,arms={})
    for a in ARMS:
        folder=root/a;auth=["--arm",a,"--public-sha256",ph,"--lock-sha256",worker_h]
        ok=mon.run(a,[sys.executable,"-B","-m",WORKER,"run",str(visible),str(folder),*auth],825)
        if not ok and not (folder/"seal.json").is_file() and (folder/"run.json").is_file() and not mon.stop:
            why=mon.stages[a].get("reason")
            why="timeout" if why=="stage_timeout" else ("resource" if why in ("rss_cap","disk_cap") else "interrupted")
            mon.run(a+"-seal-after-stop",[sys.executable,"-B","-m",WORKER,"seal",str(visible),str(folder),*auth,"--reason",why],15)
        seal=folder/"seal.json";predict=folder/"predictions.json"
        if seal.is_file() and predict.is_file():
            s=load(seal);need(s["arm"]==a and s["lock_sha256"]==worker_h and s["public_sha256"]==ph and
                              s["predictions_sha256"]==hf(predict) and s["rows"]==16,"external arm metadata or digest mismatch")
            cert["arms"][a]=dict(seal_sha256=hf(seal),predictions_sha256=hf(predict))
            dump(root/(a+"-independent-anchor.json"),cert["arms"][a])
        # Do not pass the first seal/digest or the other directory to the next worker.
    dump(root/"independent-seals.json",cert);two=set(cert["arms"])==set(ARMS)
    if two and not mon.stop:
        scoreargs=[sys.executable,"-B","-m","scripts.study_semantic_grounding","--postseal-score",str(root),str(design),dh,worker_h]
        scored=mon.run("score-after-both",scoreargs,75)
    else:scored=False
    wall=time.monotonic()-start;used=db_size(root)+db_size(design)
    out=dict(schema="g1a.external.v1",protocol_sha256=P_SHA,design_commitment_sha256=dh,public_sha256=ph,gold_sha256=cm["gold_sha256"],
       source_lock_sha256=full_h,worker_lock_sha256=worker_h,cpus=len(aff),numeric_threads=1,gpu=False,wall_s=wall,
       sampled_tree_peak_kib=mon.peak,artifact_bytes_before_receipt_plus_private_inputs=used,stop=mon.stop,
       stages=mon.stages,input_preparation_included=prep,model_order=list(ARMS),arm_ceiling_s=825,wall_ceiling_s=1800,rss_ceiling_kib=6*1024**2,artifact_ceiling_bytes=128*1024**2,
       both_seals_observed_before_score=two,score_completed=scored,score_sha256=hf(root/"science.json") if (root/"science.json").is_file() else None,
       limited_coverage="Scope is four purpose-built semantic structures only, not an independent 200-item benchmark or G1 approval.",
       all_caps_observed=mon.stop is None and wall<=1800 and mon.peak<=6*1024**2 and used+8192<128*1024**2)
    dump(root/"outer-metrics.json",out)
    print(json.dumps(dict(complete=scored,both_seals_before_scoring=two,stop=mon.stop,seconds=wall,outer_sha256=hf(root/"outer-metrics.json")),sort_keys=True))
    return 0 if scored and out["all_caps_observed"] else 2


def main():
    os.umask(0o077)
    if len(sys.argv)==3 and sys.argv[1]=="--prepare":
        freeze(Path(sys.argv[2]));return 0
    if len(sys.argv) in (2,3) and sys.argv[1]=="--source-manifest":
        v=full_lock()
        if len(sys.argv)==3:dump(Path(sys.argv[2]),v)
        else:sys.stdout.buffer.write(encode(v))
        return 0
    if len(sys.argv)==6 and sys.argv[1]=="--postseal-score":
        root,design,dh,worker=sys.argv[2:];result=score(root,design,dh,worker);dump(Path(root)/"science.json",result);return 0
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("newdir",type=Path);a=parser.parse_args()
    keys=("G1A_FROZEN_DIR","G1A_DESIGN_SHA256","G1A_SOURCE_SHA256")
    need(all(os.environ.get(k) for k in keys),"First freeze the design (--prepare NEWPRIVATE) and separately pin the --source-manifest via G1A_FROZEN_DIR, G1A_DESIGN_SHA256 and G1A_SOURCE_SHA256")
    return formal(a.newdir,*(os.environ[k] for k in keys))


if __name__=="__main__":raise SystemExit(main())
