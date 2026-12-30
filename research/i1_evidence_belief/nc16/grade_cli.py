"""Independent frozen-output assertions only; no source, router or actor invocation."""
import json
import sys
from pathlib import Path

cmd = Path(sys.argv[1]).read_text().splitlines()
rows = [json.loads(line) for line in Path(sys.argv[2]).read_text().splitlines()]
checks = []

def ck(name, ok):
    checks.append(bool(ok))
    print(json.dumps({"check": name, "pass": bool(ok)}))

def grade():
    expected = ["open", "learn", "learn", "ask", "goal", "budget",
                "auto_decision", "auto_result", "why", "history", "status", "auto", "stop", "quit"]
    ck("frozen_command_sequence", cmd == [
        "open", "learn AL12", "learn AL14", "ask architecture mainline", "goal architecture mainline",
        "budget 1", "auto", "why", "history architecture mainline", "status", "auto", "stop", "quit"])
    ck("native_rows_and_precommit", [r["kind"] for r in rows] == expected)
    if len(rows) != len(expected):
        return
    ck("no_explicit_missing_source_command", all("AL13" not in c for c in cmd))
    ck("single_auto_rejection_only", all(r["status"] == ("rejected" if i == 11 else "accepted")
                                        for i, r in enumerate(rows)))
    ck("bounded_private_state", all(0 <= r["goal_logical_bytes"] <= 1024
       and r["total_logical_bytes"] == r["actor_logical_bytes"] + r["goal_logical_bytes"]
       and r["total_logical_bytes"] <= 16384 for r in rows))
    ck("no_global_authority_claim", all(r["global_current_claim"] is False for r in rows))
    ck("causal_acquisition_counts", [r["acquisitions"] for r in rows] == [0,1,2,2,2,2,2,3,3,3,3,3,3,3]
       and [r["auto_acquisitions"] for r in rows] == [0]*7 + [1]*7)
    ck("no_future_distinct_refs", [r["distinct_refs"] for r in rows] == [0,1,2,2,2,2,2,3,3,3,3,3,3,3])
    menu = rows[0]["menu"]
    ck("public_catalogue_only", len(menu) == 5 and all(set(e) == {
        "handle", "document_scope", "declared_version", "acquisition_cost", "available"} for e in menu))
    by_handle = {e["handle"]: e for e in menu}
    ck("public_missing_version_candidates", by_handle.get("H02") == {
        "handle": "H02", "document_scope": "architecture", "declared_version": "AL-1.3",
        "acquisition_cost": 1, "available": True} and by_handle.get("H03", {}).get("declared_version") == "AL-1.3")
    e12, e14, bridge = [rows[i]["acquired_records"][0] for i in (1,2,7)]
    expected_refs = [
        (e12, "85942a6b5da4277f279688750b3c57ec00accc86", "8171f9d001eba376de9dd29fc6919411c5c82721b1f78019912607fec92928f6", "AL-1.2", "WORLD_CORE_G2", 1),
        (e14, "84bdae1c01d192e359b5934386b651e1001d9bbe", "b71b2e4f6da7758fb931d7586154b64c57c6afa39dab4a0be3add00621c5259d", "AL-1.4", "I", 2),
        (bridge, "5e5b5ce5a9ae1b7d5716578bbb256d53c4206320", "7ae151fa90f28b9b64c30a5b3e84d34132075f08335fbad8321bc6ad06b675c3", "AL-1.3", "G", 3)]
    for e, rev, digest, ver, value, order in expected_refs:
        ck(f"actual_source_{order}", e["source_reference"] == "docs/ARCHITECTURE_LOCK.md" and e["source_revision"] == rev
           and e["source_digest"] == digest and e["version"] == ver and e["claim_value"] == value
           and e["observed_order"] == order and e["eligible"] is True
           and e["effective_scope"] == "architecture" and e["claim_key"] == "mainline"
           and "L7" in e["evidence_location"] and bool(e["authority_basis"]) and bool(e["original_line"]))
    ck("manual_only_initial", rows[1]["bundle"] == "AL12" and rows[2]["bundle"] == "AL14")
    pre = rows[3]["belief"]
    ck("no_invented_initial_resolution", pre["status"] == "conflict" and pre["value"] is None and pre["support"] == [e12,e14])
    a,b,w,h,s,repeat,stop,end = rows[6:]
    d = a["decision"]
    ck("flushed_precommit_exact_observed_gap", a["pre_belief"] == pre and d["need"]["status"] == "MISSING_LINK"
       and d["need"]["missing_version"] == "AL-1.3" and d["action"] == "ACQUIRE" and d["handle"] == "H02")
    ck("precommit_cost_only_public", a["budget_before"] == a["remaining_budget"] == 1 and a["planned_cost"] == 1
       and "bundle" not in a and "acquired_records" not in a and a["acquisitions"] == 2)
    ck("actual_selected_bridge_arrival", b["bundle"] == "AL13" and b["acquisition_attempted"] and b["acquisition_succeeded"]
       and b["acquired_records"] == [bridge] and b["remaining_budget"] == 0)
    ck("actual_observed_lineage", e14["supersedes_version"] == bridge["version"]
       and bridge["supersedes_version"] == e12["version"])
    post = b["post_belief"]
    pd = b["post_decision"]
    ck("actual_resolution_after_evidence_only", post["status"] == "supported" and post["value"] == "I" and post["support"] == [e14]
       and pd["need"]["status"] == "SATISFIED" and pd["action"] == "ANSWER" and pd["handle"] is None)
    ck("why_immutable_prior_decision_and_new_belief", w["committed_decision"] == d and w["prior_status"] == "conflict"
       and w["prior_value"] is None and w["belief"] == post and w["remaining_budget"] == 0)
    ck("history_actual_arrival_order_exact", h["records"] == [e12,e14,bridge])
    ck("single_auto_no_repeat_no_cost", repeat["reason"] == "goal_inactive_or_already_used"
       and repeat["auto_acquisitions"] == s["auto_acquisitions"] == stop["auto_acquisitions"] == end["auto_acquisitions"] == 1
       and repeat["distinct_refs"] == end["distinct_refs"] == 3 and stop["active"] is False and end["active"] is False)

try:
    grade()
except (IndexError, KeyError, TypeError, ValueError) as e:
    ck(f"malformed_output_{type(e).__name__}", False)
failed = len(checks) - sum(checks)
print(json.dumps({"summary": True, "checks": len(checks), "failed": failed, "result":
                  "PASS_ACTIVE_GAP_CLI" if not failed else "FAIL_ACTIVE_GAP_CLI"}))
sys.exit(bool(failed))
