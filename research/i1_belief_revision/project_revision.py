"""External provenance projector. No inferred or hard-coded teacher label."""
import hashlib,json,sys
from pathlib import Path
source,events,out=map(Path,sys.argv[1:])
expected_cli="35b2430f4bc0d03ad5283cb4ce8e1a41cd448e89381f9905aa0fc8891d65eb83"
expected_events="10240a216a5c6be34f979fb4da05d337b91a3ab9a3d5b490823290cd15a7b9c0"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(source)==expected_cli and sha(events)==expected_events
rows=[json.loads(x) for x in source.read_text().splitlines()]
arrivals=[];marks=[];correct=[];seen=set()
for pos,r in enumerate(rows):
    if r.get("kind")=="observe" and r.get("status")=="accepted":
        key=(r["owner"],r["source_tick"])
        assert key not in seen
        seen.add(key);arrivals.append((key,r["receipt_tick"]))
    if r.get("kind")=="teach" and r.get("owner")==1 and r.get("status")=="accepted":
        assert (1,r["source_tick"]) in seen
        assert isinstance(r["label"],bool)
        marks.append((r["mark_id"],r["source_tick"],int(r["label"]),r["term"],pos))
    if r.get("kind")=="correct" and r.get("owner")==1 and r.get("status")=="accepted":
        assert isinstance(r["label"],bool)
        correct.append((r["mark_id"],int(r["label"]),pos))
wire=[list(map(int,x.split())) for x in events.read_text().splitlines()]
assert len(arrivals)==len(wire)==41 and arrivals==[((x[0],x[1]),x[2]) for x in wire]
assert len(marks)==4 and len(correct)==1
tokens={x[3] for x in marks};assert len(tokens)==1
token=tokens.pop();assert token and not any(c.isspace() for c in token)
assert [x[0] for x in marks]==list(range(1,5)) and [x[1] for x in marks]==[0,1,8,14]
cid,new,corpos=correct[0]
prior=next((x for x in marks if x[0]==cid),None)
assert prior and prior[1]==14 and prior[4]<corpos and prior[2]!=new
assert any(r.get("kind")=="observe" and r.get("status")=="accepted" and r.get("owner")==1 and r.get("source_tick")==15 and pos>corpos for pos,r in enumerate(rows))
out.mkdir(parents=True,exist_ok=True)
(out/"revision.tsv").write_text(token+"\n"+"".join(f"T {mid} {tick} {label}\n" for mid,tick,label,_,_ in marks)+f"C {cid} {new}\n")
(out/"provenance.json").write_text(json.dumps({"source_sha":sha(source),"events_sha":sha(events),"teacher_rows":[{"mark_id":m,"source_tick":t,"original_label":bool(l),"cli_line":p+1} for m,t,l,_,p in marks],"correction":{"mark_id":cid,"source_tick":prior[1],"original_label":bool(prior[2]),"current_label":bool(new),"cli_line":corpos+1}},ensure_ascii=False,indent=2)+"\n")
# New downstream review/resolve commands, not NC11 scored consumer or comparison.
script=["select A"];by_tick={x[1]:x for x in marks}
for x in wire:
    script.append("observe")
    owner,tick=x[:2]
    if owner==1 and tick in by_tick:
        mid,_,label,_,_=by_tick[tick]
        script.append(f"teach {token} {tick} {'yes' if label else 'no'}")
        if mid==cid:
            script += [f"watch {token}","why",f"correct {cid} {'yes' if new else 'no'}","why","review"]
    if owner==2 and not x[13]:script+=["select B","review","resolve current",f"watch {token}","select A"]
    if owner==1 and tick==15:script+=["review","why","resolve defer","review","resolve current","why","select C","review","resolve current","select A"]
script+=["observe","quit"]
(out/"commands.txt").write_text("\n".join(script)+"\n")
print(json.dumps({"teacher_count":len(marks),"correction_count":len(correct),"source_valid":True,"commands":len(script)}))
