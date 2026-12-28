"""Build an offline view of the immutable E126 evidence, not a simulator."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

INDEX_SHA = "71b39f255acc0427ad82d8cc20bad47be8fda698ec5bc1484b2b6b0aed5ef4ec"
ACTUAL_SHA = "8e0c371e7b36cd6b13f9fe564d33157202c200491c82db15e416a18674b5c74b"
FREEZE = "df244439734742d4e95ffd896d72d55b350a6a8f"
RESULT = "5af75ca6cdeb3271c5195a0f8700cf675999f5c0"
FILES = {"FREEZE.md", "FREEZE_SHA.txt", "SOURCE_SHA256", "batch/actual.log",
         "batch/execution.txt", "batch/preflight.log", "outer.log", "outer_meta.json"}
DIR = Path(__file__).resolve().parent
ORIGINALS = DIR.parent / "common_life_body_return" / "originals"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def h(data):
    return sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def digest(value):
    return h(canonical(value))


def source_archive():
    index = ORIGINALS / "SHA256SUMS"
    require(not index.is_symlink(), "index is a symlink")
    index_data = index.read_bytes()
    require(h(index_data) == INDEX_SHA, "immutable index mismatch")
    seen = set()
    for line in index_data.decode("ascii").splitlines():
        expected, filename = line.split("  ./")
        path = ORIGINALS / filename
        require(filename in FILES and filename not in seen and path.is_file()
                and not path.is_symlink(), "unexpected original file")
        require(h(path.read_bytes()) == expected, "original digest mismatch: " + filename)
        seen.add(filename)
    require(seen == FILES, "missing original")
    require((ORIGINALS / "FREEZE_SHA.txt").read_text().strip() == FREEZE, "freeze mismatch")
    data = (ORIGINALS / "batch/actual.log").read_bytes()
    require(len(data) == 176292 and h(data) == ACTUAL_SHA, "actual digest/size mismatch")
    return data


def hex_pv(obj):
    return [float(v).hex() for v in obj["position"] + obj["velocity"]]


def raw_world(world):
    return [hex_pv(o) for o in world["objects"]]


def by_id(world, name):
    found = [o for o in world["objects"] if o["id"] == name]
    require(len(found) == 1, "missing or duplicated body: " + name)
    return found[0]


def partition(locations, all_tokens):
    tokens = [v for field in ("reserve", "locked", "available") for seq in locations[field]
              for v in seq]
    tokens += locations["waste"] + locations["offsite"]
    if locations["pending"] is not None:
        tokens += locations["pending"][2]
    require(sorted(tokens) == sorted(all_tokens) and len(tokens) == 18
            and len(set(tokens)) == 18, "token partition mismatch")
    require(locations["k_remaining"] + locations["k_used"] == 2, "K partition mismatch")


def initial_locations(ledger):
    return {"roster": ledger["roster"], "reserve": ledger["reserve_tokens"],
            "locked": ledger["locked_tokens"], "available": ledger["available"],
            "waste": [p[2] for p in ledger["waste"]], "offsite": [p[2] for p in ledger["offsite"]],
            "pending": None, "k_remaining": ledger["k_remaining"], "k_used": ledger["k_used"]}


def build_data(data):
    rows = [(i, json.loads(line)) for i, line in enumerate(data.decode("ascii").splitlines(), 1)
            if line.startswith("{")]
    require(len(rows) == 82, "unexpected JSON row count")
    cursor = 0

    def take(kind):
        nonlocal cursor
        require(cursor < len(rows) and rows[cursor][1]["kind"] == kind, "unexpected row: " + kind)
        line, item = rows[cursor]
        cursor += 1
        return line, item

    def peek():
        return rows[cursor][1]["kind"] if cursor < len(rows) else None

    _, law = take("law")
    require(law["experiment"] == "E126" and law["max_steps"] == 16 and law["K"] == 2,
            "wrong experiment")
    q = float.fromhex(law["q_hex"])
    line, mount = take("mount")
    world = deepcopy(mount["world"])
    ledger = mount["ledger"]
    require(digest(world) == mount["world_sha256"] and digest(ledger) == mount["ledger_sha256"],
            "mount source hashes")
    require(raw_world(world) == mount["raw"], "mount PV mismatch")
    loc = initial_locations(ledger)
    tokens = [v for key in ("reserve", "locked", "available") for seq in loc[key] for v in seq]
    require(len(tokens) == len(set(tokens)) == 18, "initial token uniqueness")
    frames = []
    own_count = action_count = lifecycle_count = 0

    def frame(tick, loc, source, source_line, pre=None, events=None, lifecycle=None):
        nonlocal own_count
        partition(loc, tokens)
        owners = [r[0] for r in loc["roster"]]
        packet_map = {}
        owner_hashes = source["own_sha256"]
        while peek() == "owner_receipt":
            receipt_line, row = take("owner_receipt")
            name = row["owner"]
            require(row["tick"] == tick and name in owners and name not in packet_map,
                    "unexpected own packet")
            i = owners.index(name)
            own = deepcopy(row["own"])
            own["pv"] = hex_pv(by_id(world, name))
            require(own["tick"] == tick and own["owner"] == name
                    and digest(own) == row["own_sha256"] == owner_hashes[i], "Own source mismatch")
            packet_map[name] = {"line": receipt_line, "sha": row["own_sha256"],
                                "init": row["init"], "own": own}
            own_count += 1
        require(set(packet_map) == {name for name, sha in zip(owners, owner_hashes, strict=True) if sha},
                "missing current Own or invalid receipt")
        bodies = []
        for obj in world["objects"]:
            name = obj["id"]
            pv = [float.fromhex(v) for v in hex_pv(obj)]
            role = "station" if name not in owners else (
                "retired" if loc["roster"][owners.index(name)][3] is not None else "alive")
            require(all((v/q).is_integer() for v in pv), "off-grid recorded PV")
            bodies.append({"id": name, "role": role, "xy": [int(v/q) for v in pv[:2]],
                           "z": int(pv[2]/q), "velocity_q_s": [int(v/q) for v in pv[3:]]})
        return {"tick": tick, "bodies": bodies, "loc": loc, "own": packet_map,
                "world_sha": source.get("committed_world_sha256", source.get("world_sha256")),
                "ledger_sha": source["ledger_sha256"], "return_line": source_line,
                "pre": pre, "events": events or {}, "lifecycle": lifecycle}

    frames.append(frame(0, loc, mount, line))
    for tick in range(1, 17):
        p_line, pre = take("precommit")
        r_line, ret = take("return")
        prior = frames[-1]
        require(pre["tick"] == ret["tick"] == tick and pre["source_sha256"] ==
                ret["source_sha256"] == prior["world_sha"], "world source chain mismatch")
        require(pre["old_ledger_sha256"] == ret["old_ledger_sha256"] == prior["ledger_sha"],
                "ledger source chain mismatch")
        require(digest(world) == prior["world_sha"], "prior committed world mismatch")
        require(all(ret["checks"].values()) and pre["request_sha256"] == ret["request_sha256"],
                "noncoherent return")
        request = deepcopy(world)
        for owner, start, motion in pre["accepted_tracks"]:
            body = by_id(request, owner)
            body["motion_start"], body["motion"] = start, motion
        require(digest(request) == pre["request_sha256"], "request source mismatch")
        world = deepcopy(request)
        require([o["id"] for o in world["objects"]] == ret["native_order"], "native order mismatch")
        for body, pv in zip(world["objects"], ret["raw"], strict=True):
            decoded = [float.fromhex(v) for v in pv]
            body["position"], body["velocity"] = decoded[:3], decoded[3:]
        require(digest(world) == ret["native_return_sha256"], "native PV source mismatch")
        require(digest(ret["role_patch"]) == ret["role_patch_sha256"], "role patch source mismatch")
        for change in ret["role_patch"]:
            body = by_id(world, change["owner"])
            for key, (old, new) in change["fields"].items():
                require(body[key] == old, "role patch preimage mismatch")
                body[key] = new
        if ret["birth"] is not None:
            require(ret["birth_object"]["id"] == ret["birth"][4], "birth identity mismatch")
            world["objects"].append(deepcopy(ret["birth_object"]))
        else:
            require(ret["birth_object"] is None, "unbound birth object")
        require([o["id"] for o in world["objects"]] == ret["committed_order"]
                and digest(world) == ret["committed_world_sha256"], "committed world mismatch")
        lifecycle = None
        if "lifecycle_delta_sha256" in ret:
            l_line, delta = take("lifecycle_delta")
            require(delta["tick"] == tick and digest(delta) == ret["lifecycle_delta_sha256"],
                    "lifecycle source mismatch")
            lifecycle = {"line": l_line, "sha": ret["lifecycle_delta_sha256"], "delta": delta}
            lifecycle_count += 1
        choices = []
        for owner, active, c, own_sha in zip(pre["owner_order"], pre["active"], pre["choices"],
                                              pre["own_sha256"], strict=True):
            if active:
                require(c is not None and own_sha == prior["own"][owner]["sha"],
                        "choice source mismatch")
                choices.append({"owner": owner, **c, "own_sha": own_sha})
                action_count += 1
            else:
                require(c is None and own_sha is None, "inactive choice")
        events = {key: ret[key] for key in ("due_events", "grant_events", "consent_events", "birth",
                                                      "environment_events")}
        info = {"line": p_line, "request_sha": pre["request_sha256"],
                "prior_world_sha": pre["source_sha256"], "native_sha": ret["native_return_sha256"],
                "choices": choices}
        frames.append(frame(tick, ret["locations"], ret, r_line, info, events, lifecycle))
    summary_line, summary = take("summary")
    require(cursor == len(rows) and len(frames) == 17 and own_count == 44 and action_count == 41
            and lifecycle_count == 3, "unexpected actual counts")
    require(summary["actual_steps"] == 16 and summary["actual_own_packets"] == own_count
            and summary["callbacks"] == action_count and summary["final_locations"] == frames[-1]["loc"]
            and summary["final_ledger_sha256"] == frames[-1]["ledger_sha"], "summary mismatch")
    return {"frames": frames, "freeze": FREEZE, "result_commit": RESULT, "actual_sha": ACTUAL_SHA,
            "index_sha": INDEX_SHA, "summary_line": summary_line, "q": q, "summary": summary}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--output", type=Path, default=DIR / "e126_evidence.html")
    opt = args.parse_args()
    require(opt.output.resolve().parent == DIR, "output must stay inside the inspection directory")
    require(opt.output.name == "e126_evidence.html", "only the standalone HTML artifact may be written")
    require(not opt.output.is_symlink(), "output cannot be a symlink")
    data = build_data(source_archive())
    payload = canonical(data).decode("ascii").replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = (DIR / "template.html").read_text(encoding="utf-8")
    require(template.count("/*__EVIDENCE__*/") == 1, "template placeholder mismatch")
    rendered = template.replace("/*__EVIDENCE__*/", payload).encode("utf-8")
    require(len(rendered) <= 512 * 1024, "artifact exceeds 512KiB")
    opt.output.write_bytes(rendered)
    print(f"17 committed states; 44 Own; 41 choices; 3 lifecycle rows; {len(rendered)} bytes; SHA256={h(rendered)}")


if __name__ == "__main__":
    main()
