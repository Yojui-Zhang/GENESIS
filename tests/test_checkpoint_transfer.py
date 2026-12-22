"""R5e engineering fixtures only. Never use the registered training seed here."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pytest
import torch

from scripts import study_checkpoint_transfer as tr


def put(root, rel, b):
    p = root/rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b)


def tiny_input(root):
    root.mkdir()
    for rel in tr.SOURCES:
        put(root, "source/"+rel, (tr.ROOT/rel).read_bytes())
    tr.fixture(root/"data", 107)
    (root/"direct").mkdir()
    for role in tr.ROLES:
        put(root, "direct/"+role, ("tiny "+role).encode())
    h, _ = tr.generation(root/"direct")
    tr.gen.pack(root/"direct", root/"packed", h, tr.UNIT, tr.ROLE_CAP)
    return tr.seal(root, "input"), h


def test_sources_and_protocol():
    m = tr.code_hashes(tr.ROOT)
    assert len(m) == 21 and m["docs/R5E_PROTOCOL.md"] == tr.PROTOCOL
    assert "genesis_lite/gre/field.py" in m and "genesis_lite/world/mesh.py" in m
    assert all("workspace" not in x and "results" not in x for x in m)


@pytest.mark.parametrize("fault", ("untrusted_input", "untrusted_generation", "missing_role", "swapped_role",
    "wrong_field", "changed_manifest", "unknown_file", "unknown_dir", "symlink", "hardlink", "receipt_changed",
    "noncanonical_receipt", "corrupt_shard", "extra_part", "wrong_code", "retained_answer"))
def test_refuses_before_model_or_output(tmp_path, monkeypatch, fault):
    source, out = tmp_path/"in", tmp_path/"out"
    cap, h = tiny_input(source)
    field = source/tr.FIELD_PATHS[2]
    if fault == "untrusted_input": cap = "0"*64
    elif fault == "untrusted_generation": h = "0"*64
    elif fault == "missing_role": (source/"direct/best.pt").unlink()
    elif fault == "swapped_role": (source/"direct/best.pt").write_bytes(b"legal foreign best")
    elif fault == "wrong_field": field.write_bytes((source/tr.FIELD_PATHS[0]).read_bytes())
    elif fault == "changed_manifest": (source/"data/manifest.json").write_text("{}")
    elif fault == "unknown_file": put(source, "extra.txt", b"not in this input")
    elif fault == "unknown_dir": (source/"unlisted").mkdir()
    elif fault == "symlink":
        field.unlink(); field.symlink_to(source/tr.FIELD_PATHS[1])
    elif fault == "hardlink":
        field.unlink(); field.hardlink_to(source/tr.FIELD_PATHS[1])
    elif fault == "receipt_changed": (source/"receipt.json").write_bytes(b"{}\n")
    elif fault == "noncanonical_receipt":
        r=source/"receipt.json"; r.write_bytes(b" "+r.read_bytes())
        cap=hashlib.sha256(r.read_bytes()).hexdigest()
    elif fault == "corrupt_shard": (source/"packed/last.pt/part-00000.bin").write_bytes(b"altered")
    elif fault == "extra_part": put(source,"packed/last.pt/part-11111.bin", b"x")
    elif fault == "wrong_code":
        put(source,"source/scripts/train_forms.py",b"not the trusted entry")
        (source/"receipt.json").unlink(); cap=tr.seal(source,"input")
    elif fault == "retained_answer": put(source,"source/epoch2-private.json",b"forbidden")
    def forbidden(*args, **kwargs): raise AssertionError("opened a model or started training")
    monkeypatch.setattr(torch,"load",forbidden)
    monkeypatch.setattr(subprocess,"run",forbidden)
    with pytest.raises((OSError,ValueError)):
        tr.destination(source,out,cap,h)
    assert not out.exists()


def test_external_receipt_cannot_self_authorize_mix(tmp_path):
    source = tmp_path/"in"; cap,h=tiny_input(source)
    (source/"direct/best.pt").write_bytes(b"other known file")
    (source/"receipt.json").unlink(); cap2 = tr.seal(source,"input")
    assert cap2 != cap
    with pytest.raises(ValueError): tr.check_input(source,cap2,h)


def test_existing_output_not_touched(tmp_path):
    source = tmp_path/"in"; cap,h=tiny_input(source)
    out=tmp_path/"out"; out.mkdir(); put(out,"old",b"keep")
    with pytest.raises(FileExistsError): tr.destination(source,out,cap,h)
    assert (out/"old").read_bytes()==b"keep" and len(list(out.iterdir()))==1


@pytest.mark.parametrize("left,right,n,m,comparable",[
    ({"a": [1,2.0]}, {"a":[1,2.25]},1,.25,True),
    (torch.tensor([1.,2.]),torch.tensor([2.,2.]),1,1.,True),
    (torch.tensor([1]),torch.tensor([1.]),1,None,False),
    (torch.tensor([1.]),torch.tensor([[1.]]),1,None,False),
    ({"x":1},{"y":1},1,None,False),
    ([True],[1],1,None,False),
    (0.,1e-15,1,1e-15,True),
    (torch.tensor([float("nan")]),torch.tensor([float("nan")]),1,None,False),
    (None,None,0,None,True)])
def test_exact_comparison(left,right,n,m,comparable):
    v=tr.diff(left,right)
    assert (v["different"],v["max_abs"],v["comparable"],v["exact"]) == (n,m,comparable,n==0 and comparable)


def test_nonconfirmation_complete_real_entry_and_refusal(tmp_path, monkeypatch):
    seed=331
    assert seed!=tr.SEED
    monkeypatch.setattr(tr,"SEED",seed)
    a,b,report=tmp_path/"a",tmp_path/"b",tmp_path/"audit"
    x=tr.source_prep(a)
    assert set(tr.read_json(a/"handoff-input.json"))=={"schema","input_sha256","generation","files","bytes","sources"}
    public_paths=tr.check_seal(a/"input","input",x["input_sha256"])
    assert set(public_paths)==set(tr.input_members(public_paths))
    assert not any("private" in p or "forward" in p or "metrics" in p or "epoch2" in p for p in public_paths)
    y=tr.destination(a/"input",b,x["input_sha256"],x["generation"])
    result=tr.verify(a/"sealed-a",b/"sealed-b",report,x["sealed_sha256"],y["sealed_sha256"])
    assert result["exact"] and all(v["exact"] for v in result["comparisons"].values())
    assert len(result["comparisons"]) == 4
    assert result["source_count"] == 21 and result["seed"] == seed
    for folder,side in [(a/"sealed-a","direct"),(b/"sealed-b","direct"),(b/"sealed-b","restored")]:
        v=tr.read_json(folder/side/"arm.json")
        assert v["epochs_observed"]==[2] and v["steps"]==4 and v["best_epoch"] in (1,2)
        assert np.load(folder/side/"forward.npy",allow_pickle=False).shape==(1,1,32,32,32)
    # Offline *synthetic fault*, not model performance: perturb BOTH returned fixture forwards
    # equally. The separate verifier must see a cross-environment discrepancy without
    # diagnosing a local pack failure or recomputing the remote forward on this host.
    altered=tmp_path/"synthetic-b-bias"; shutil.copytree(b/"sealed-b",altered)
    (altered/"receipt.json").unlink()
    max_delta=0.
    for name in ("direct","restored"):
        path=altered/name/"forward.npy"
        arr=np.load(path,allow_pickle=False); old_v=float(arr.flat[0]); arr.flat[0]+=.01
        max_delta=abs(float(arr.flat[0])-old_v)
        np.save(path,arr,allow_pickle=False)
    hb=tr.seal(altered,"b")
    synthetic=tr.verify(a/"sealed-a",altered,tmp_path/"synthetic-audit",x["sealed_sha256"],hb)
    assert not synthetic["exact"] and synthetic["verdict"]=="local_controls_exact_but_cross_environment_not_exact"
    for name in ("b_direct","b_restored"):
        field=synthetic["comparisons"]["a_uninterrupted_vs_"+name]["fields"]["native_forward_output"]
        assert field["different"]==1 and field["max_abs"]==max_delta
    assert synthetic["comparisons"]["b_direct_vs_b_restored"]["exact"]
    old=(report/"report.json").read_bytes()
    with pytest.raises(FileExistsError): tr.verify(a/"sealed-a",b/"sealed-b",report,x["sealed_sha256"],y["sealed_sha256"])
    assert (report/"report.json").read_bytes()==old
    bad=tmp_path/"badcfg"; shutil.copytree(a/"input/direct",bad)
    before=tr.generation(bad)
    proc=subprocess.run([sys.executable,"-B","-m","scripts.train_forms",str(a/"input/data"),str(bad),
        "--device","cpu","--width","16","--batch","2","--epochs","2","--seed",str(seed+1),"--resume"],
        cwd=tr.ROOT,env=tr.child_env(),capture_output=True,text=True,timeout=35)
    assert proc.returncode!=0 and "changed restart parameters or data" in proc.stderr
    assert not any(line.startswith("{") for line in proc.stdout.splitlines()) and tr.generation(bad)==before


def test_param_wrapper_is_not_the_stored_tensor_type():
    p=torch.nn.Parameter(torch.tensor([1.,2.]))
    assert not tr.diff(p,torch.tensor([1.,2.]))["comparable"]
    assert tr.diff(p.detach(),torch.tensor([1.,2.]))["exact"]

def test_relative_diagnostics_use_only_left_nonzero_references():
    a=torch.tensor([0.,2.,-4.,0.]); b=torch.tensor([1.,3.,-2.,0.])
    v=tr.diff({"arr":a, "nested":[0.,2.]},{"arr":b,"nested":[.02,1.]})
    assert (v["different"],v["max_abs"],v["max_rel_nonzero_ref"],v["zero_ref_nonzero_count"])==(5,2.,.5,2)
    assert tr.diff(0.,.02)["max_rel_nonzero_ref"] is None
    assert tr.diff(torch.tensor([]),torch.tensor([]))["max_rel_nonzero_ref"] is None
    assert tr.diff(1e-320,1.)["relative_overflow"] and tr.diff(1e-320,1.)["max_rel_nonzero_ref"] is None
