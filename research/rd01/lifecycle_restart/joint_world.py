"""Trusted offline phase evaluator. Separate process entry points; no old runs or logs."""
import base64
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

import envelope
from consumer import Owner

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
SRC=HERE/"world_source"
M=SRC/"W02-M"
M_SHA="6ca165153f021a0f945f19a79ecbcd9044aa5bcf645a60cb70783b24aadbeb0a"
D_SHA="ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
MANIFEST="01402e371bb68c594690fe17046ce84f331c4c42684f0c26c3fff83e1ae770bb"
FREEZE="43d6db5fa746dc81721be4d41b9df7870107b8e81c158ba36d4b38f0231652b3"


def provider():
    raw=(M/"SOURCE_SHA256.txt").read_bytes()
    assert sha256(raw).hexdigest()==MANIFEST and sha256((M/"FREEZE.md").read_bytes()).hexdigest()==FREEZE
    moved={f"research/rd02/{f}":SRC/f for f in ("W02-D/experiment.py","W02-M/PREREG.md","W02-M/experiment.py","W02-M/codec.py")}
    seen=set()
    for line in raw.decode("ascii").splitlines():
        h,n=line.split("  ")
        assert n not in seen and not Path(n).is_absolute() and ".." not in Path(n).parts
        assert n in moved or n=="research/i1_cloud_integration_review/run_passive_check.py" or n.startswith("genesis_lite/") and n.endswith(".py")
        assert sha256(moved.get(n,PROJECT/n).read_bytes()).hexdigest()==h
        seen.add(n)
    assert len(seen)==120 and set(moved)<=seen and sum(n.startswith("genesis_lite/") for n in seen)==115
    path=M/"experiment.py"
    assert sha256(path.read_bytes()).hexdigest()==M_SHA and sha256((M/"codec.py").read_bytes()).hexdigest()==envelope.CODEC_SHA
    spec=spec_from_file_location("_e11_frozen_world_m",path)
    assert spec and spec.loader and spec.name not in sys.modules
    m=module_from_spec(spec); sys.modules[spec.name]=m; spec.loader.exec_module(m)
    assert m.D_SHA==D_SHA and m.Own is not m.D.Own and m.Proposal is not m.D.Proposal
    assert m.D.CAP==128*1024 and m.D.LOG_BYTES==0
    return m


def interfaces(m):
    return m.Own,m.Proposal,m.check_own,m.allowed_commands


def child_factory(api, emit):
    box=[]
    def mount(f):
        assert not box
        c=Owner("C",*api)
        assert c.empty()
        c.mount(f)
        box.append(c)
        emit("child_session_opened",tick=f.tick,empty_before=True,receives=c.receives,exact_init=c.initial is f)
        return c.propose,c.bind,c.receive
    return box,mount


def source_baseline(s):
    assert s.id=="C"
    if s.velocity==(0,0,0) and s.reserve>1 and any(x is not None and x>0 for x in s.local_stock):
        return "COLLECT"
    if s.pose[0]==11 and s.velocity==(0,0,0) and s.reserve>=4 and 5-s.tick>=3:
        return "MOVE+"
    return "H"


def audit_phase(owner, r, start, offset):
    i=owner.principal
    rows=[(p,f) for ps,fs in r["history"] for p,f in zip(ps,fs,strict=True) if p.id==i]
    hist=owner.history[offset:]
    assert len(rows)==len(hist)
    prev=start
    for (p,f,menu),(ap,af) in zip(hist,rows,strict=True):
        assert p is ap and f is af and p.source is prev and p.command in menu
        assert p.id==f.id==i and p.tick==prev.tick and f.tick==prev.tick+1
        prev=f
    assert (r["current"]|r["retired"])[i] is prev is owner.current
    assert r["last_ack"][i]==prev.tick and owner.calls==owner.binds==owner.receives==len(owner.history)
    assert owner.selected is owner.pending is None and owner.closed==(not prev.alive or prev.tick==5)


def produce():
    m=provider(); api=interfaces(m)
    m.emit("schema",phase="producer",m_sha=M_SHA,d_sha=D_SHA,own=m.Own._fields,proposal=m.Proposal._fields,ledger=m.Ledger._fields)
    parents={i:Owner(i,*api) for i in m.PARENTS}
    box,mount=child_factory(api,m.emit)
    r=m.run_producer(parents["A"].propose,parents["B"].propose,label="E11",mount_c=mount,
        on_init={i:o.mount for i,o in parents.items()},on_accepted={i:o.bind for i,o in parents.items()},on_commit={i:o.receive for i,o in parents.items()})
    assert r["predicted_match"] and r["snapshot"] is not None,"prefix mismatch, no transfer"
    c,=box
    owners={**parents,"C":c}; assert len({id(o) for o in owners.values()})==3
    for i,o in owners.items():
        assert o.initial is r["init"][i]
        audit_phase(o,r,o.initial,0)
    assert set(r["current"])=={"A","C"} and set(r["retired"])=={"B"}
    # Trusted evaluator compares owner/provider object links above, exports only
    # from each owner's own consumed history. Snapshot comes solely from producer.
    private={i:o.export() for i,o in owners.items()}
    data=envelope.canonical(dict(schema=envelope.SCHEMA,snapshot=r["snapshot"],private=private))
    digest=sha256(data).hexdigest()
    obj=envelope.decode(data,digest)
    assert envelope.canonical(obj)==data
    chunk=3072; count=(len(data)+chunk-1)//chunk
    assert 1<=count<=6 and all(source_baseline(p.source)==p.command for p,f,menu in c.history)
    m.emit("producer_verified",counts=r["counts"],last_ack=r["last_ack"],child_menus=[menu for p,f,menu in c.history],
           current_only_matches=c.calls,prefix_only=True,owner_current_consumed=True,
           restored_instances=0,cut=3,private_rows={i:len(o.history) for i,o in owners.items()})
    for index in range(count):
        piece=data[index*chunk:(index+1)*chunk]
        m.emit("checkpoint_chunk",index=index+1,count=count,bytes=len(data),sha256=digest,data=base64.b64encode(piece).decode("ascii"))
    m.emit("producer_complete",result="E11_PREFIX_CUT3_ONLY",sha256=digest,bytes=len(data),count=count,next="UNEXECUTED_SUFFIX")


def restore_factory(principal, own_data, api, from_json, emit):
    # This closure holds a single owner's serialized part only. It is not a
    # closure over the full envelope, registry, inactive B, or other owner.
    box=[]
    def mount(current):
        assert not box and current.id==principal
        o=Owner(principal,*api)
        assert o.empty()
        o.restore(current,own_data,from_json)
        assert envelope.canonical(o.export())==envelope.canonical(own_data)
        box.append(o)
        emit("owner_restored",route=principal,global_tick=current.tick,birth_tick=o.initial.tick,
             counts=[o.calls,o.binds,o.receives],prior_rows=len(o.history),exact_current=o.current is current,
             pending=False,not_sense=True)
        return o.propose,o.bind,o.receive
    return box,mount


def consume(obj, digest):
    m=provider(); api=interfaces(m)
    snap,private=obj["snapshot"],obj["private"]
    assert envelope.canonical(obj) and sha256(envelope.canonical(obj)).hexdigest()==digest
    m.emit("schema",phase="consumer",m_sha=M_SHA,d_sha=D_SHA,own=m.Own._fields,proposal=m.Proposal._fields,ledger=m.Ledger._fields)
    mounts={i:restore_factory(i,private[i],api,m.own_from_json,m.emit) for i in ("A","C")}
    r=m.run_consumer(snap,label="E11",mount_restore={i:hook for i,(_,hook) in mounts.items()})
    assert r["predicted_match"],"actual new suffix mismatch, no retry"
    assert r["retired"]["B"].id=="B" and envelope.canonical(r["retired"]["B"]._asdict())==envelope.canonical(snap["retired"]["B"])
    owners={}
    for i,(box,_) in mounts.items():
        o,=box
        owners[i]=o
        n=len(private[i]["rows"])
        assert n>0 and o.history[n-1][1] is r["restore"][i]
        audit_phase(o,r,r["restore"][i],n)
        # Export once for audit and prove the archived portion was not rewritten.
        saved=o.export()
        assert envelope.canonical(saved["initial"])==envelope.canonical(private[i]["initial"])
        assert envelope.canonical(saved["rows"][:n])==envelope.canonical(private[i]["rows"])
    assert owners["A"] is not owners["C"] and set(r["current"])=={"C"} and set(r["retired"])=={"A","B"}
    c=owners["C"]
    cmds=[p.command for p,f,menu in c.history]
    menus=[menu for p,f,menu in c.history]
    hits=sum(source_baseline(p.source)==p.command for p,f,menu in c.history)
    assert hits==len(cmds)==4 and sha256(envelope.canonical(obj)).hexdigest()==digest
    m.emit("consumer_complete",result="E11_NEW_SUFFIX_PENDING_EXTERNAL_AUDIT",counts=r["counts"],
           sha256=digest,cut_consumed_without_redelivery=True,restored=["A","C"],never_restored=["B"],
           last_ack=r["last_ack"],final_ledger=r["ledger"],child_commands=cmds,child_menus=menus,
           child_multi_option=sum(len(menu)>1 for menu in menus),child_current_only_matches=hits,
           unselected="NOT_MEASURED",after_tick5="UNKNOWN")
