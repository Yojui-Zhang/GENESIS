"""Nonconfirmation checks only: no registered packet scales, deadlines or 40-tick histories."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct

import pytest

from scripts import study_context_ownership as s


@pytest.mark.parametrize("n",[2,7,19])
def test_distinct_capture_verified_rows(n):
    z=s.c3_worker(n)
    assert z["different_payload_values"]==z["actual_captured_distinct_payload_objects"]==z["verified"]==n
    assert z["logical_input_bytes"]==424*n and z["output_tensor_logical_bytes"]==336*n
    assert len(z["verified_sequence_sha256"])==64
    assert all(p["current_kib"]>0 and p["high_water_kib"]>0 for p in z["rss_stages"].values())

def test_receipt_refusals():
    assert s.c3_controls()=={"mixed_indices":[0,9],"all_rejected_none":True,
        "unequal_lengths_refused":True,"same_payload_separate_trusted_context":True}

@pytest.mark.parametrize("mode",["external","truncated","inner","length","keyframed","not_canonical"])
def test_frame_both_commitments_and_repr(mode):
    from genesis_lite.world.journal import dumps
    body=dumps({"version":8,"keyframes":([] if mode!="keyframed" else [{}])}).encode()
    if mode=="not_canonical": body=b" "+body
    b=s.frame_encode(body);h=s.HEX(b)
    if mode=="external": h="3"*64
    if mode=="truncated":b=b[:-30];h=s.HEX(b)
    if mode=="inner":b=b[:-1]+bytes([b[-1]^1]);h=s.HEX(b)
    if mode=="length":b=struct.pack("<Q",len(body)+1)+b[8:];h=s.HEX(b)
    with pytest.raises(ValueError):s.frame_decode(b,h)

@pytest.fixture(scope="module")
def histories(tmp_path_factory):
    root=tmp_path_factory.mktemp("bounded-world")
    return root,{k:s.study_world(root/k,k,s.ENG) for k in ("ascii","utf8")}

def test_event_dag_replay_and_logical_bytes(histories):
    root,all_=histories
    for k,rr in all_.items():
        assert rr["journal"]["events"]["rows"]==11 and rr["witness"]["per_branch_events"]==[7,7]
        assert rr["original_keyframes"]>0 and rr["missing_required_ancestor_rejected_unchanged"]
        assert rr["blank_and_wrong_entity_rejected_unchanged"] and rr["active_receivers"]==1 and rr["unchanged_world_limit"]==2048
        for n in ("main7","alt7"):
            end=rr["witness"]["private_windows"][n]["7"]
            assert end["count"]==4 and end["other_marker_unchanged"] and end["passive_without_agent"]==2
        trusted=rr["frame"];raw=(root/k/"C.frame").read_bytes()
        assert trusted["c_bytes"]==len(raw) and len(raw)==int.from_bytes(raw[:8],"little")+40
        assert s.HEX(raw)==trusted["c_sha256"]
    aw=all_["ascii"]["witness"]["private_windows"]["main7"]["7"]
    uw=all_["utf8"]["witness"]["private_windows"]["main7"]["7"]
    assert aw["codepoints"]==uw["codepoints"] and uw["utf8_bytes"]-aw["utf8_bytes"]==40

def test_reopen_rejects_false_witness_or_context(histories):
    root,all_=histories;k="ascii";d=root/k
    wl=s.load_json(d/"live-witness.json");raw=s.frame_decode((d/"C.frame").read_bytes(),all_[k]["frame"]["c_sha256"])
    wl["m"]["7"]=wl["v"]["7"]
    with pytest.raises(ValueError,match="full world"):s.fresh_replay(d,k,s.ENG,raw,wl,raw)

def test_real_native_frame_reads_then_original_replay(histories,tmp_path):
    if not s.helper_config()[0]:pytest.skip("existing private ORT 1.20.1 development dependency unavailable")
    root,_=histories; helper=s.helper_build(tmp_path)
    case=tmp_path/"copy";shutil.copytree(root/"utf8",case)
    (case/"live-witness.json").unlink()  # no alternate content path to the optional final world for the target
    r=s.study_gates(case,"utf8",s.ENG,helper)["gates"]
    assert list(r)==["C-1","C","C+O-1","C+O"]
    assert not r["C-1"]["target"]["target_commit"] and r["C-1"]["native"]["c_read_bytes"]==0
    assert all(r[k]["native"]["o_read_bytes"]==0 and not r[k]["target"]["optional_published"] for k in ("C","C+O-1"))
    assert r["C+O"]["target"]["history_retained_after_commit"]==11 and (case/"gate-C+O"/"optional.cache").is_file()

def test_formal_source_scope_is_local():
    assert s.source_lock("c3")["docs/R5F_PROTOCOL.md"]==s.PROTO
    assert all(not n.startswith(("/","workspace/")) for n in s.source_lock("world"))


def test_personal_window_survives_rejected_shrink(tmp_path):
    """Use the actual event path and witness without opening a journal."""
    rt = s.new_rt(tmp_path, s.ENG, initialize=True)
    for tick in range(1, s.ENG.end + 1):
        rt.event("target", s.text_at("utf8", "m", tick, s.ENG))
    before = rt.timeline.dump()
    assert s.contents(rt, "utf8", "m", s.ENG.end, s.ENG)["count"] == s.ENG.width
    target = rt.timeline.world.objects[0].agent
    with pytest.raises(ValueError, match="memory count"):
        target.memory_budget = s.ENG.width - 1
    assert rt.timeline.dump() == before
    rt.load_data(before)
    assert s.contents(rt, "utf8", "m", s.ENG.end, s.ENG)["count"] == s.ENG.width
