"""NC05 pinned, read-only evidence projection; no world or old actor import."""
import hashlib
import json
import pathlib
import sys
from collections import Counter

ARCHIVE_SHA = "8e0c371e7b36cd6b13f9fe564d33157202c200491c82db15e416a18674b5c74b"
DIR = ["N", "E", "S", "W", None]
ACT = ["H", "N", "E", "S", "W", "COLLECT_ONE", "BIRTH_CONSENT", "INIT"]
WHY = ["ZERO_AT_NEXT_DUE", "LOCAL_PEER_CONTINUATION", "FULL", "LOCAL_AVAILABLE",
       "NO_WIDTH_CLEAR", "BRAKE_DIRECTION_CHANGE", "FINITE_CLEAR_CENTER",
       "BOUNDED_MISS_CLEAR", "ACTIVE_NEW_PERPENDICULAR_QUERY"]
STATUS = ["UNAVAILABLE", "AVAILABLE", "EMPTY"]
MAINT = ["NONE", "NOT_DUE", "PAID", "MISSED_TERMINAL"]
GRANT = ["NONE", "NO_OWN_COLLECT", "GRANTED", "TERMINAL_DUE_SUPPRESSED",
         "SOURCE_CHANGED_DURING_NATIVE", "RESERVE_FULL", "CONTENDED"]
CONT = ["NONE", "APPLIED", "NOT_APPLIED"]
VELOCITY = {(0, 2, 0): "N", (2, 0, 0): "E", (0, -2, 0): "S",
            (-2, 0, 0): "W", (0, 0, 0): None}
DT = 1 / 32


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()


def sha_shape(x):
    return isinstance(x, str) and len(x) == 64 and all(c in "0123456789abcdef" for c in x)


def vals(pv):
    assert len(pv) == 6
    return tuple(map(float.fromhex, pv))


def roster(row):
    return row["ledger"]["roster"] if row["kind"] == "mount" else row["locations"]["roster"]


def reserves(row):
    return row["ledger"]["reserve_tokens"] if row["kind"] == "mount" else row["locations"]["reserve"]


def world_sha(row):
    return row["world_sha256"] if row["kind"] == "mount" else row["committed_world_sha256"]


def native_pv(row):
    names = row["order"] if row["kind"] == "mount" else row["native_order"]
    pv = dict(zip(names, row["raw"], strict=True))
    assert len(pv) == len(names)
    return pv


def committed_pv(row):
    pv = native_pv(row)
    child = row.get("birth_object")
    if child is not None:
        assert child["id"] not in pv
        pv[child["id"]] = [float(v).hex() for v in child["position"] + child["velocity"]]
    assert list(pv) == (row["order"] if row["kind"] == "mount" else row["committed_order"])
    return pv


def validate_archive(raw):
    blob = raw.read_bytes()
    assert len(blob) == 176292 and hashlib.sha256(blob).hexdigest() == ARCHIVE_SHA
    rows = [json.loads(line) for line in blob.splitlines() if line.startswith(b"{")]
    cuts, pre, receipts, receipt_rows, deltas, tags = {}, {}, {}, {}, {}, {}
    tick = -1
    summary = None
    for row in rows:
        kind = row["kind"]
        if kind in ("mount", "return"):
            tick += 1
            assert row["tick"] == tick and tick not in cuts
            assert kind == ("mount" if tick == 0 else "return")
            cuts[tick] = row
        elif kind == "owner_receipt":
            assert tick >= 0 and row["tick"] == tick
            owner = row["owner"]
            key = owner, tick
            assert key not in receipts
            p = dict(row["own"], pv=committed_pv(cuts[tick])[owner])
            assert p["owner"] == owner and p["tick"] == tick and digest(p) == row["own_sha256"]
            assert row["init"] is (owner not in tags)
            if row["init"]:
                assert p["alive"] and p["previous"] == "INIT"
                assert p["maintenance"] == p["grant"] == p["continuation"] == "NONE"
                if tick == 0:
                    assert owner in [x[0] for x in roster(cuts[0])]
                else:
                    b = cuts[tick]["birth"]
                    assert b and b[1] == tick and b[4] == owner == cuts[tick]["birth_object"]["id"]
                tags[owner] = len(tags) + 1
            else:
                assert (owner, tick-1) in receipts and receipts[owner, tick-1]["alive"]
                assert p["previous"] != "INIT"
            cut = cuts[tick]
            identities = [x[0] for x in roster(cut)]
            idx = identities.index(owner)
            life = roster(cut)[idx]
            assert (p["alive"] is (life[3] is None)
                    and p["reserve"] == len(reserves(cut)[idx])
                    and p["cap"] == 4 and p["due_in"] == 4 - (tick-life[2]) % 4)
            assert cut["own_sha256"][idx] == row["own_sha256"]
            receipts[key] = p
            receipt_rows[key] = row
        elif kind == "precommit":
            assert row["tick"] == tick + 1 and row["tick"] not in pre
            pre[row["tick"]] = row
        elif kind == "lifecycle_delta":
            assert row["tick"] == tick and tick not in deltas
            deltas[tick] = row
        elif kind == "summary":
            assert summary is None
            summary = row
        else:
            assert kind == "law"
    assert tick == 16 and len(receipts) == 44 and len(pre) == 16
    assert list(tags.values()) == [1, 2, 3]
    assert summary["actual_steps"] == 16 and summary["callbacks"] == 41
    assert summary["actual_own_packets"] == 44 and summary["newborn_init"] == 1
    assert summary["terminal_receipts"] == 1
    mount = cuts[0]
    assert digest(mount["world"]) == mount["world_sha256"]
    assert digest(mount["ledger"]) == mount["ledger_sha256"]
    assert mount["ledger"]["world_sha256"] == mount["world_sha256"]
    for n, cut in cuts.items():
        names = [x[0] for x in roster(cut)]
        assert len(names) == len(set(names)) == len(cut["own_sha256"])
        assert sha_shape(world_sha(cut)) and sha_shape(cut["ledger_sha256"])
        for owner, own_sha in zip(names, cut["own_sha256"], strict=True):
            key = owner, n
            assert (key in receipts) == (own_sha is not None)
            if key in receipts:
                assert digest(receipts[key]) == own_sha
        if n == 0:
            continue
        old, row = cuts[n-1], pre[n]
        assert row["source_sha256"] == cut["source_sha256"] == world_sha(old)
        assert row["request_sha256"] == cut["request_sha256"] and sha_shape(row["request_sha256"])
        assert sha_shape(cut["native_return_sha256"])
        assert row["old_ledger_sha256"] == cut["old_ledger_sha256"] == old["ledger_sha256"]
        assert float.fromhex(row["time_hex"]) == (n-1)*DT
        assert cut["native_order"] == list(committed_pv(old))
        assert digest(cut["role_patch"]) == cut["role_patch_sha256"]
        if n in deltas:
            assert digest(deltas[n]) == cut["lifecycle_delta_sha256"]
        else:
            assert "lifecycle_delta_sha256" not in cut
        assert all(v is True for v in cut["checks"].values()) and cut["checks"]["unimpeded"] is True
        owners = [x[0] for x in roster(old)]
        active = [x[3] is None for x in roster(old)]
        assert row["owner_order"] == owners and row["active"] == cut["active_at_start"] == active
        assert len(row["choices"]) == len(row["claims"]) == len(row["consents"]) == len(row["own_sha256"]) == len(owners)
        assert [t[0] for t in row["accepted_tracks"]] == [o for o, a in zip(owners, active) if a]
        for index, owner in enumerate(owners):
            key = owner, n-1
            if active[index]:
                assert receipts[key]["alive"] and row["own_sha256"][index] == digest(receipts[key])
                assert row["choices"][index] is not None and (owner, n) in receipts
            else:
                assert row["choices"][index] is row["claims"][index] is row["consents"][index] is row["own_sha256"][index] is None
        b = cut["birth"]
        if b is not None:
            sid, t, parents, consents, child, pos, donated, locks, reserve = b
            assert t == n and cut["birth_object"]["id"] == child and child in names and child not in owners
            assert digest(["BIRTH", t, parents, consents, child, pos, donated, locks, reserve,
                           row["source_sha256"], row["request_sha256"], cut["native_return_sha256"],
                           row["old_ledger_sha256"], digest(cut["due_events"]), digest(cut["grant_events"])]) == sid
        else:
            assert cut["birth_object"] is None and names == owners
    assert summary["final_ledger_sha256"] == cuts[16]["ledger_sha256"]
    return cuts, pre, receipts, receipt_rows, tags


class Insufficient(Exception):
    pass


def need(condition, explanation):
    if not condition:
        raise Insufficient(explanation)


def source_event(source, owner, tick, own_sha, row, action):
    need(source is not None, "missing source claim/consent")
    need(source["owner"] == owner and source["source_tick"] == tick and source["own_sha256"] == own_sha
         and source["world_sha256"] == row["source_sha256"] and source["ledger_sha256"] == row["old_ledger_sha256"]
         and source["action"] == action and source["direction"] in DIR[:4], "unbound source packet")
    need(digest({k: v for k, v in source.items() if k != "source_id"}) == source["source_id"],
         "source-id digest mismatch")


def assess(key, p, following, receipt_row, row, cut, tag):
    owner, tick = key
    index = row["owner_order"].index(owner)
    claim, consent = row["claims"][index], row["consents"][index]
    own_sha = digest(p)
    track = next(t for t in row["accepted_tracks"] if t[0] == owner)
    native_after = native_pv(cut)[owner]
    evidence = dict(owner=tag, tick=tick, verified=False, actual=-1, confirmed_direction=-1,
                    confirmed_reason=-1, grounds=[], unknown_reason=None,
                    own_sha256=own_sha, next_own_sha256=digest(following),
                    source_sha256=row["source_sha256"], request_sha256=row["request_sha256"],
                    native_return_sha256=cut["native_return_sha256"],
                    committed_world_sha256=cut["committed_world_sha256"],
                    old_ledger_sha256=row["old_ledger_sha256"], ledger_sha256=cut["ledger_sha256"],
                    precommit_digest=digest(row), return_digest=digest(cut),
                    world_hash_check="mount complete snapshot rehashed; later world/ledger linked hashes, not full reconstructed state",
                    accepted_track=track, source_pv=p["pv"], actual_native_pv=native_after,
                    adjacent_outcome=dict(previous=following["previous"], maintenance=following["maintenance"],
                                          grant=following["grant"], continuation=following["continuation"],
                                          alive=following["alive"]),
                    disallowed_confirmation_fields=["original Choice reason", "unobserved motion efficacy",
                                                   "query direction/reason from zero movement"])
    grounds = evidence["grounds"]
    grounds.append("pinned raw; reconstructed Own digests; source/request/return/commit and owner/tick links")
    try:
        need(row["own_sha256"][index] == own_sha and following["tick"] == tick+1
             and following["owner"] == owner and following["pv"] == native_after,
             "missing adjacent actual receipt or native own PV")
        need(len(track) == 3 and track[1] == tick*DT and len(track[2]) == 1,
             "missing exact accepted track/time")
        frame = track[2][0]
        v = tuple(frame["velocity"])
        need(frame["time"] == 0 and frame["targets"] == {} and v in VELOCITY,
             "noncanonical accepted motor track")
        before, after = vals(p["pv"]), vals(native_after)
        need(after[3:] == v and after[:3] == tuple(before[i]+v[i]*DT for i in range(3)),
             "native actor-relative movement not equal to accepted motor command")
        grounds.append("accepted track and native positional delta/velocity agree")
        due = [x for x in cut["due_events"] if x[0] == owner]
        if p["due_in"] == 1:
            need(len(due) == 1 and due[0][1] == following["maintenance"]
                 and due[0][2] == p["reserve"], "missing actual due event")
        else:
            need(not due and following["maintenance"] == "NOT_DUE", "unexpected due event")
        ge = [x for x in cut["grant_events"] if x[1] == owner]
        ce = [x for x in cut["consent_events"] if x[1] == owner]
        direction = None
        if v != (0, 0, 0):
            need(claim is None and consent is None and not ge and not ce
                 and following["grant"] == "NO_OWN_COLLECT" and following["continuation"] == "NONE",
                 "cardinal track has competing material/consent operation")
            direction = actual = VELOCITY[v]
        elif claim is not None and consent is None:
            source_event(claim, owner, tick, own_sha, row, "COLLECT_ONE")
            direction = claim["direction"]
            j = DIR.index(direction)
            local = p["channels"][j]
            gate = receipt_row["committed_reach"][j]
            need(local["status"] == "AVAILABLE" and local["stock"] > 0
                 and local["material"] == claim["material"] == gate[0] and gate[-2] is True,
                 "claim does not bind locally qualified material")
            need(len(ge) == 1 and not ce and ge[0][:3] == [claim["source_id"], owner, claim["material"]],
                 "missing matching actual grant event")
            event = ge[0]
            need(event[3] in GRANT[2:] and event[3] == following["grant"]
                 and following["continuation"] == "NONE" and type(event[4]) is bool,
                 "unmatched actual grant outcome")
            if event[3] == "GRANTED":
                g = event[-1]
                need(g is not None and g[0] == claim["source_id"] and g[2:4] == [owner, claim["material"]]
                     and g[5] == tick+1 and event[4] is True and event[9:11] == [1, 1]
                     and event[5]-event[6] == 1 and event[8]-event[7] == 1
                     and g[1] == digest(["GRANT", claim["source_id"], tick+1, cut["native_return_sha256"], g[4]]),
                     "actual awarded-token evidence incomplete")
            else:
                need(event[-1] is None and event[9:11] == [0, 0],
                     "negative grant event cannot be associated")
            evidence["claim_source_id"] = claim["source_id"]
            evidence["grant_event"] = event
            grounds.append("hash-bound local material claim, actual matching grant event, adjacent receipt outcome")
            actual = "COLLECT_ONE"
        elif consent is not None and claim is None:
            source_event(consent, owner, tick, own_sha, row, "BIRTH_CONSENT")
            direction = consent["direction"]
            j = DIR.index(direction)
            gate = receipt_row["committed_reach"][j]
            need(p["channels"][j]["peer"] is True and consent["peer"] == gate[0]
                 and gate[-1] is True and consent["peer"] != owner,
                 "consent does not bind a locally qualified peer")
            need(len(ce) == 1 and not ge and ce[0][:2] == [consent["source_id"], owner]
                 and type(ce[0][3]) is bool, "missing actual consent event")
            applied = ce[0][2] == "APPLIED"
            need(following["continuation"] == ("APPLIED" if applied else "NOT_APPLIED")
                 and following["grant"] == "NO_OWN_COLLECT", "unmatched actual consent outcome")
            if applied:
                b = cut["birth"]
                need(b is not None and owner in b[2] and consent["source_id"] in b[3] and ce[0][3] is True,
                     "applied consent lacks actual birth evidence")
                evidence["birth_source_id"] = b[0]
            evidence["consent_source_id"] = consent["source_id"]
            evidence["consent_event"] = ce[0]
            grounds.append("hash-bound local peer consent, actual consent event, adjacent receipt outcome")
            actual = "BIRTH_CONSENT"
        else:
            need(claim is None and consent is None and not ge and not ce
                 and following["grant"] == "NO_OWN_COLLECT" and following["continuation"] == "NONE",
                 "zero motor track has ambiguous independent operation evidence")
            actual = "H"
            grounds.append("stationary accepted motor command and no independent material/consent operation; H only")
        need(following["previous"] == actual, "adjacent Own previous differs from independently supported Action")
        grounds.append("adjacent actual Own independently labels same action")
        evidence.update(verified=True, actual=ACT.index(actual),
                        confirmed_direction=DIR.index(direction) if direction is not None else -1)
    except Insufficient as error:
        evidence["unknown_reason"] = str(error)
    return evidence


def observation_line(p, tag, decision):
    row = [tag, p["tick"], int(decision), int(p["alive"]),
           DIR.index(VELOCITY[vals(p["pv"])[3:]]), p["reserve"], p["cap"], p["due_in"],
           ACT.index(p["previous"]), MAINT.index(p["maintenance"]), GRANT.index(p["grant"]),
           CONT.index(p["continuation"])]
    assert [c["direction"] for c in p["channels"]] == list("NESW")
    for c in p["channels"]:
        assert len(c["rays"]) == 3 and type(c["peer"]) is bool
        for x in c["rays"]:
            dist = 0.0 if x == "NO_RETURN" else float.fromhex(x)
            assert x == "NO_RETURN" or 1e-5 < dist <= 1
            row.append(repr(dist))
        stock = -1 if c["stock"] is None else c["stock"]
        assert type(stock) is int
        row.extend([STATUS.index(c["status"]), stock, int(c["peer"])])
    return " ".join(map(str, row))


def project(raw, output):
    cuts, pre, receipts, receipt_rows, tags = validate_archive(raw)
    observations, executions, expected, evidence = [], [], [], []
    counts = Counter()
    for key, p in receipts.items():
        owner, tick = key
        row = pre.get(tick+1)
        decision = bool(row and owner in row["owner_order"] and row["active"][row["owner_order"].index(owner)])
        tag = tags[owner]
        observations.append(observation_line(p, tag, decision))
        if not decision:
            continue
        counts[owner] += 1
        # Execution assessment does not inspect the original Choice.
        ev = assess(key, p, receipts[owner, tick+1], receipt_rows[key], row, cuts[tick+1], tag)
        evidence.append(json.dumps(ev, sort_keys=True, separators=(",", ":"), allow_nan=False))
        executions.append(" ".join(map(str,[tag, tick, int(ev["verified"]), ev["actual"],
                                              ev["confirmed_direction"], ev["confirmed_reason"]])))
        choice = row["choices"][row["owner_order"].index(owner)]
        expected.append(" ".join(map(str, [tag, tick, ACT.index(choice["action"]),
                                              DIR.index(choice["direction"]), WHY.index(choice["reason"])])))
    assert counts == {"A":16, "B":12, "C":13}
    assert len(observations) == 44 and len(executions) == len(expected) == len(evidence) == 41
    assert output.is_dir()
    for name, lines in (("observations.tsv", observations), ("execution.tsv", executions),
                        ("expected.tsv", expected), ("evidence.jsonl", evidence)):
        with (output / name).open("x", encoding="ascii") as f:
            f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit("validation enabled; python3 reader.py RAW_LOG OUTPUT_DIR")
    project(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
