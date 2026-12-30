"""Frozen external checks on saved native CLI JSONL only; no acquisition or actor execution."""
import json
import sys
from pathlib import Path

commands = Path(sys.argv[1]).read_text().splitlines()
rows = [json.loads(line) for line in Path(sys.argv[2]).read_text().splitlines()]
checks = []

def ck(name, ok):
    checks.append(bool(ok))
    print(json.dumps({"check": name, "pass": bool(ok)}))

def row(n):
    return rows[n - 1]

def expected_record(e, ident, order):
    source = {
        "AL12": ("85942a6b5da4277f279688750b3c57ec00accc86", "architecture", "mainline", "WORLD_CORE_G2", "AL-1.2"),
        "AL13": ("5e5b5ce5a9ae1b7d5716578bbb256d53c4206320", "architecture", "mainline", "G", "AL-1.3"),
        "AL13C": ("a1583544cc963d719d1c5c9cf467efc3ef05c8b7", "architecture", "mainline", "G", "AL-1.3"),
        "AL14": ("84bdae1c01d192e359b5934386b651e1001d9bbe", "architecture", "mainline", "I", "AL-1.4"),
        "PLAN14": ("84bdae1c01d192e359b5934386b651e1001d9bbe", "research_plan", "first_mind_sequence", "M>C>R", "2026-12-23"),
    }[ident]
    path = "PROJECT_PLAN.md" if ident == "PLAN14" else "docs/ARCHITECTURE_LOCK.md"
    line = "L14" if ident == "PLAN14" else "L7"
    digest = {
        "AL12": "8171f9d001eba376de9dd29fc6919411c5c82721b1f78019912607fec92928f6",
        "AL13": "7ae151fa90f28b9b64c30a5b3e84d34132075f08335fbad8321bc6ad06b675c3",
        "AL13C": "5eca76393d887cd99313cf0193c4f0d3be80c0155b1e2cac8350d96c3cc73b2f",
        "AL14": "b71b2e4f6da7758fb931d7586154b64c57c6afa39dab4a0be3add00621c5259d",
        "PLAN14": "28331df7f7c6a3ab370068d51eb5a0afdf31f76077df4f99953ab2a6349c6ecb",
    }[ident]
    return (
        (e["source_revision"], e["effective_scope"], e["claim_key"], e["claim_value"], e["version"]) == source
        and e["source_reference"] == path
        and e["source_digest"] == digest
        and line in e["evidence_location"]
        and bool(e["authority_basis"]) and bool(e["original_line"])
        and e["observed_order"] == order and e["eligible"] is True
    )

def current(n, status, value, supports, baseline):
    r = row(n)
    b = r["belief"]
    ck(f"row{n}_belief", b["status"] == status and b["value"] == value and bool(b["reason"]))
    ck(f"row{n}_support", b["support"] == supports)
    ck(f"row{n}_baselines", r["baselines"] == {f"B{i}": v for i, v in enumerate(baseline)})

def historical(n, status, value, supports):
    b = row(n)["belief"]
    ck(f"row{n}_historical", b["status"] == status and b["value"] == value and bool(b["reason"]))
    ck(f"row{n}_historical_support", b["support"] == supports)

def grade():
    ck("exact_32_commands_rows", len(commands) == len(rows) == 32)
    if len(commands) != 32 or len(rows) != 32:
        return
    ck("command_row_kinds", [x.split()[0] for x in commands] == [r["kind"] for r in rows])
    ck("only_invalid_allowlist_rejected", all(r["status"] == ("rejected" if i == 26 else "accepted") for i, r in enumerate(rows, 1)))
    ck("only_acquired_formal_source_scope", all(r["inference_scope"] == "acquired_formal_source_only" and r["global_current_claim"] is False for r in rows))
    ck("private_state_bound", all(0 <= r["private_logical_bytes"] <= 16384 for r in rows))
    ck("source_limit", all(r["acquisitions"] <= 8 for r in rows))
    count = 0
    for i, cmd in enumerate(commands, 1):
        if cmd.startswith("learn ") and cmd != "learn AL99":
            count += 1
        ck(f"row{i}_causal_acquisition_count", row(i)["acquisitions"] == count)
        args = cmd.split()
        if args[0] in ("ask", "believe", "why", "review", "history"):
            ck(f"row{i}_requested_claim", (row(i)["scope"], row(i)["key"]) == tuple(args[1:3]))
            if args[0] == "review":
                ck(f"row{i}_requested_version", row(i)["version"] == args[3])
    ck("no_implicit_initial_source", row(1)["distinct_refs"] == 0 and row(2)["records"] == [])
    acquired = []
    for i, ident, order, before, after in [
        (4, "AL12", 1, 0, 1), (8, "AL13", 2, 1, 2), (11, "AL13C", 3, 2, 3),
        (14, "AL14", 4, 3, 4), (18, "PLAN14", 5, 4, 5), (22, "AL12", 6, 5, 5)
    ]:
        r = row(i)
        ck(f"row{i}_learn_boundary", r["bundle"] == ident and r["observed_order"] == order
           and r["distinct_before"] == before and r["distinct_after"] == after and r["added"] == after - before
           and len(r["acquired_records"]) == 1)
        if len(r["acquired_records"]) != 1:
            return
        e = r["acquired_records"][0]
        ck(f"row{i}_source_version_provenance", expected_record(e, ident, order))
        acquired.append(e)
    e12, e13, e13c, e14, eplan, e12_repeat = acquired
    ck("formal_supersession_chain", e13["supersedes_version"] == e13c["supersedes_version"] == "AL-1.2"
       and e14["supersedes_version"] == "AL-1.3" and eplan["supersedes_version"] is None)
    ck("exact_old_duplicate_new_arrival", {k: v for k, v in e12_repeat.items() if k != "observed_order"}
       == {k: v for k, v in e12.items() if k != "observed_order"})
    none = [None] * 4
    old = "WORLD_CORE_G2"
    current(3, "unknown", None, [], none)
    current(5, "supported", old, [e12], [old] * 4)
    current(6, "out_of_scope", None, [e12], none)
    current(7, "unknown", None, [], none)
    current(9, "supported", "G", [e13], [old, "G", None, "G"])
    historical(10, "superseded", old, [e12])
    current(12, "supported", "G", [e13, e13c], [old, "G", None, "G"])
    ck("same_version_distinct_source_refs_not_votes", row(13)["records"] == [e12, e13, e13c])
    current(15, "supported", "I", [e14], [old, "I", None, "I"])
    historical(16, "superseded", "G", [e13, e13c])
    historical(17, "superseded", old, [e12])
    current(19, "supported", "M>C>R", [eplan], ["M>C>R"] * 4)
    current(20, "supported", "I", [e14], [old, "I", None, "I"])
    current(21, "unknown", None, [], none)
    current(23, "supported", "I", [e14], [old, old, None, "I"])
    ck("immutable_architecture_history_after_duplicate", row(24)["records"] == [e12, e13, e13c, e14])
    ck("acquired_only_inspection_all_distinct", row(25)["records"] == [e12, e13, e13c, e14, eplan])
    ck("invalid_bundle_no_acquisition", row(26)["reason"] == "source_not_allowlisted" and row(26)["acquisitions"] == 6)
    current(27, "supported", "I", [e14], [old, old, None, "I"])
    current(28, "out_of_scope", None, [e12, e13, e13c, e14], none)
    current(29, "unknown", None, [], none)
    historical(30, "unknown", None, [])
    ck("final_distinct_and_acquisition_counts", row(31)["distinct_refs"] == row(32)["distinct_refs"] == 5
       and row(31)["acquisitions"] == row(32)["acquisitions"] == 6)

try:
    grade()
except (IndexError, KeyError, TypeError, ValueError) as e:
    ck(f"malformed_output_{type(e).__name__}", False)
failed = len(checks) - sum(checks)
print(json.dumps({"summary": True, "checks": len(checks), "failed": failed,
                  "result": "PASS_BOUNDED_VERSIONED_EVIDENCE" if not failed else "FAIL_CLI_EVIDENCE"}))
sys.exit(bool(failed))
