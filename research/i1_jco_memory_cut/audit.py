"""Retrospective private-cut audit of original JCO01 W24, never a policy/world run."""
import sys
sys.path.insert(0, "/src/research/i1_cloud_integration_review")
from run_passive_check import boundary

import collections
import hashlib
import json
import os
from pathlib import Path
import resource
import struct
import time

FORMATS = {k: struct.Struct(f) for k, f in (
    ("b", ">cBB"), ("e", ">cBB24s"), ("d", ">cBBHBIBBBB"),
    ("c", ">cBB24s48s72s24s41s32s"), ("r", ">cBB24s48s72s24s41s32shhhBB"))}
W = struct.Struct(">BHHhhhhhhhhhB")
MODES = ("C", "AB", "AC", "BC", "N")
ZERO = (0, 0, 0)
GOAL = (698, -511, 548)
EXPECTED = {"b": 90, "e": 270, "d": 180, "c": 450, "r": 450}

def own(raw, kind, tick, goal):
    k, t, paid, *tail = W.unpack(raw)
    command, marker, g, fresh = tuple(tail[:3]), tuple(tail[3:6]), tuple(tail[6:9]), tail[9]
    assert (k, t, paid, g, fresh) == (kind, tick, tick, goal, 1)
    return command, marker

def mask(command, amplitude):
    assert all(a in (0, amplitude) for a in command)
    return sum(1 << i for i, a in enumerate(command) if a)

def is_plus_x(marker):
    x, y, z = marker
    assert z > 0 and ((x > 0 and y == 0) or (x == 0 and y < 0))
    return x > 0

def compact_final(query, marker, first_plus_x):
    x, y, z = marker
    assert query in (3, 5) and x > 0 and y < 0 and z > 0 and x + y != 0
    assert not (query == 5 and first_plus_x)
    if x+y > 0:
        return query, 1
    return (6 if query == 5 or not first_plus_x else 5), 0

def checked(name, size, digest):
    path = Path("/inputs") / name
    assert os.statvfs(path).f_flag & os.ST_RDONLY
    assert path.stat().st_size == size
    data = path.read_bytes()
    assert len(data) == size and hashlib.sha256(data).hexdigest() == digest
    return data

def audit(trace, result):
    assert [FORMATS[k].size for k in EXPECTED] == [3, 27, 14, 244, 252]
    assert W.size == 24
    offset = 0
    counts = collections.Counter()
    occurrences = []
    session = {}
    compact = {"query": [], "bit_final": [], "recent_final": []}
    def take(tag, case, arm):
        nonlocal offset
        fmt = FORMATS[tag]
        assert offset + fmt.size <= len(trace)
        row = fmt.unpack_from(trace, offset)
        offset += fmt.size
        counts[tag] += 1
        assert row[:3] == (tag.encode(), case, arm)
        return row

    for case in range(18):
        for arm in range(5):
            take("b", case, arm)
            mount = take("e", case, arm)[3]
            command, marker = own(mount, 1, 0, ZERO)
            assert command == ZERO and marker == (0, 0, 1024)
            prefix = [mount]
            teaching = []
            for tick in range(1, 4):
                c = take("c", case, arm)[3]
                cmd, pre = own(c, 3, tick, ZERO)
                assert pre == marker and mask(cmd, 1024) == 1 << (tick-1)
                rr = take("r", case, arm)
                assert rr[-2:] == (1, 1)
                r = rr[3]
                rc, marker = own(r, 4, tick, ZERO)
                assert rc == cmd and rr[-5:-2] == marker
                is_plus_x(marker)
                teaching.append((c, r, marker, pre))
                prefix += [c, r]
            assert sum(is_plus_x(x[2]) for x in teaching) == 1
            c3, r3, m3, c3_echo = teaching[-1]
            g3 = take("e", case, arm)[3]
            assert own(g3, 2, 3, GOAL) == (ZERO, m3)
            prefix += [g3]
            assert len(prefix) == 8
            # Compute candidate from already available data before reading d4.
            q_pred = 5 if is_plus_x(m3) else 3
            d4 = take("d", case, arm)
            assert d4[3] == 4 and d4[-1] == 0 and d4[4] in (0, 3, 5, 6)
            query = d4[4]
            occurrences.append((case, arm, "query", (c3, r3, g3), tuple(prefix), query, None, 0))
            if arm == 0:
                compact["query"].append(q_pred == query)
            c4 = take("c", case, arm)[3]
            cmd4, pre = own(c4, 3, 4, GOAL)
            actual_query = mask(cmd4, 2048)
            assert pre == m3 and actual_query == query
            rr = take("r", case, arm)
            assert rr[-2:] == (1, 1)
            r4 = rr[3]
            rc, m4 = own(r4, 4, 4, GOAL)
            assert rc == cmd4 and rr[-5:-2] == m4
            prefix += [c4, r4]
            assert len(prefix) == 10
            # Only already consumed R1 plus actual recent command/receipt is used.
            if arm == 0:
                bit_prediction = compact_final(actual_query, m4, is_plus_x(teaching[0][2]))
                recent_prediction = compact_final(actual_query, m4,
                    actual_query == 3 and not is_plus_x(c3_echo))
            d5 = take("d", case, arm)
            assert d5[3] == 5 and 0 <= d5[4] <= 7 and d5[-1] in (0, 1, 2)
            final, cert = d5[4], d5[-1]
            current = (r3, g3, c4, r4)
            occurrences.append((case, arm, "final", current, tuple(prefix), final, (c3, *current), cert))
            if arm == 0:
                compact["bit_final"].append(bit_prediction == (final, cert))
                compact["recent_final"].append(recent_prediction == (final, cert))
            c5 = take("c", case, arm)[3]
            cmd5, pre = own(c5, 3, 5, GOAL)
            assert pre == m4 and mask(cmd5, 3072) == final
            through_c5 = b"".join(prefix + [c5])
            rr = take("r", case, arm)
            assert rr[-2:] == (1, 1)
            r5 = rr[3]
            rc, m5 = own(r5, 4, 5, GOAL)
            assert rc == cmd5 and rr[-5:-2] == m5
            end = take("e", case, arm)[3]
            assert own(end, 5, 5, GOAL) == (ZERO, m5)
            session[case, arm] = (query, final, cert, m5, through_c5)
    assert offset == len(trace) and counts == EXPECTED and len(occurrences) == 180

    assert result["status"] == "COMPLETE_JCO01_ENGINEERING_RECORD"
    assert len(result["rows"]) == 90
    actual = {}
    for row in result["rows"]:
        key = row["c"], row["a"]
        assert key not in actual and key in session and row["t"] == 5 and row["m"] == 1
        q, f, cert, marker, _ = session[key]
        assert (q, f, cert, marker) == (row["query"], row["final"], row["cert"], tuple(row["marker_q"]))
        assert row["success"] in (0, 1)
        actual[key] = row["success"]
    assert actual.keys() == session.keys()
    negative = result["audit"]["same_history_controls"]
    assert len(negative) == 9
    for n in negative:
        arm = n["a"]
        a, b = [(x, arm) for x in n["cases"]]
        assert session[a][4] == session[b][4] and len(session[a][4]) == n["bytes"] == 264
        assert session[a][2] == session[b][2] == 0 and [actual[a], actual[b]] == n["success"] == [0, 1]

    def stats(which, subset):
        groups = collections.defaultdict(list)
        for case, arm, stage, cur, full, action, longer, cert in subset:
            key = {"current": cur, "full": full, "longer": longer}[which]
            assert key is not None
            groups[key].append((case, arm, action, cert))
        mixed = []
        floor = 0
        for _, members in groups.items():
            n = collections.Counter(m[2] for m in members)
            if len(n) > 1:
                floor += len(members)-max(n.values())
                mixed.append({"actions": sorted(n.items()), "members": [
                    {"case": c, "mask": v, "cert": q, "original_terminal_success": actual[c,a]}
                    for c,a,v,q in members]})
        return {"groups": len(groups), "n": len(subset), "mixed_groups": len(mixed),
                "mixed_occurrences": sum(len(g["members"]) for g in mixed),
                "minimum_disagreements": floor,
                "action_counts": sorted(collections.Counter(r[5] for r in subset).items()),
                "final_unknown_count": sum(r[7] == 0 for r in subset) if subset[0][2] == "final" else None,
                "mixed": mixed}
    summary = {}
    for arm, mode in enumerate(MODES):
        for stage in ("query", "final"):
            subset = [r for r in occurrences if r[1:3] == (arm, stage)]
            assert len(subset) == 18
            item = {"current": stats("current", subset), "full": stats("full", subset)}
            if stage == "final":
                item["longer"] = stats("longer", subset)
            summary[f"{mode}_{stage}"] = item
    full_conflicts = sum(x["full"]["minimum_disagreements"] for x in summary.values())
    comp = {k: {"correct": sum(v), "n": len(v)} for k,v in compact.items()}
    assert all(x["n"] == 18 for x in comp.values())
    print(json.dumps({"counts": counts, "exact_original_same_history_unknowns": 9,
          "recorded_terminal_success_by_mode": [sum(actual[c,a] for c in range(18)) for a in range(5)],
          "cut_stats": summary, "C_candidate": comp, "full_conflicts": full_conflicts},
          sort_keys=True))
    assert full_conflicts == 0 and all(x["correct"] == x["n"] for x in comp.values())

if __name__ == "__main__":
    start = time.monotonic()
    boundary()
    if sys.argv[1:] == ["--preflight"]:
        print("PREFLIGHT ONLY; no original data read", flush=True)
        sys.exit(0)
    assert not sys.argv[1:]
    trace=checked("trace.bin",233280,"1fdafc50920e0a52c6a023c86c96aa0f17aa03ed745aa4f12f3d97340d600cb5")
    result=json.loads(checked("result.json",29688,"c9f0e2887c548e42bc020be30ce7ec49d2e2ef86617c0974f265e8049539724a"))
    audit(trace,result)
    print("peak_rss_kib=",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=",time.monotonic()-start,flush=True)
