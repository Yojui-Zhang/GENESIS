"""RD01. Read the pinned RLC01 transcript once. No policy or world imports."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import os
import resource
import stat
import sys
import time

sys.path.insert(0, "/guard")
from run_passive_check import boundary

SHA = "4e6b5aa92ea6e64b57b87e6fe1e1637abbf0df200c7a9b24d592b07967a62cb4"
PLAN = dict(rows=102, mounts=7, steps=16, pairs=37, parents=32, child=3,
            terminal=2, absent=8, newborn=1, empty=22, offered=10, offers=4,
            main=1, next_pair=2, rejected=4, unknown=1)
EXPECTED = ["REJECT_SOURCE", "REJECT_LOST", "REJECT_BORN",
            "REJECT_TOMBSTONE", "UNKNOWN_SOURCE"]
done = Counter()
controls = {}
location = "input"


class Missing(Exception):
    pass


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def same(a, b):
    # Exact JSON types, including bool versus integer and float versus integer.
    def encode(x):
        return json.dumps(x, sort_keys=True, allow_nan=False)
    return encode(a) == encode(b)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate_key")
    return obj


def read_input():
    with open("/input/actual.log", "rb") as f:
        st = os.fstat(f.fileno())
        if not (stat.S_ISREG(st.st_mode) and not st.st_mode & 0o222
                and os.fstatvfs(f.fileno()).f_flag & os.ST_RDONLY):
            raise Missing("input_mode")
        raw = f.read(128092)
    if len(raw) != 128091 or hashlib.sha256(raw).hexdigest() != SHA:
        raise Missing("length_or_digest")
    lines = raw.splitlines(keepends=True)
    if not (len(lines) == 104 and lines[0].startswith(b"BOUNDARY:")
            and lines[-1].startswith(b"peak_rss_kib=")
            and all(x.endswith(b"\n") and len(x) <= 4494 for x in lines)):
        raise Missing("framing")
    print("verified", SHA, len(raw), len(lines), flush=True)
    return iter(lines[1:-1])


def take(rows, kind, root=None, tick=None, actor=None):
    global location
    location = [done["rows"] + 2, kind, root, tick, actor]
    row = json.loads(next(rows).decode("utf-8"), object_pairs_hook=unique)
    json.dumps(row, allow_nan=False)  # also rejects overflow to infinity
    require(same([row.get(k) for k in ("k", "r", "t", "id")],
                 [kind, root, tick, actor]), "event_order")
    done["rows"] += 1
    return row


def own(p, actor, tick):
    require(set(p) == set("id tick alive reserve pose velocity local_stock ray previous outcome amount".split()),
            "own_fields")
    require(same([p["id"], p["tick"]], [actor, tick]) and type(p["alive"]) is bool
            and all(type(p[k]) is int for k in ("reserve", "amount"))
            and all(type(p[k]) is str for k in ("previous", "outcome"))
            and all(type(p[k]) is list and len(p[k]) == 3 and all(type(v) is int for v in p[k])
                    for k in ("pose", "velocity")), "own_types")
    if actor in "AB":
        require(type(p["local_stock"]) is int and 0 <= p["local_stock"] <= 2
                and type(p["ray"]) is int, "local")
    else:
        require(p["local_stock"] is p["ray"] is None, "nonparent")


def mount(rows, root, tick, actor):
    row = take(rows, "mount", root, tick, actor)
    p = row["p"]
    own(p, actor, tick)
    require(row["empty_before"] is True and p["previous"] == "INIT"
            and same(row["private"]["history"], [p]), "mount")
    done["mounts"] += 1
    return row


def admit(person, sources):
    # No ledger, forecast, adjacent actor or external history in this scope.
    h = person["history"]
    if any(x is None for x in h) or any(x is None for x in sources):
        return "UNKNOWN_SOURCE"
    require(person["pending"] is None and same(h[:-1], sources), "prefix")
    j = next((i for i in range(len(h)-1, 0, -1) if h[i]["previous"] == "BIRTH"), None)
    stock = None if j is None else h[j-1]["local_stock"]
    require(person["created"] is any(x["outcome"] == "CREATED" for x in h), "created")
    cache = person["last_offer_stock"]
    if cache is None and j is not None:
        return "REJECT_LOST"
    return "OK" if same(cache, stock) else "REJECT_SOURCE"


def birth(reg, mounted, person):
    c = [x for x in reg if x["id"] == "C"]
    require(len(c) == 1 and c[0]["parents"] == ["A", "B"]
            and same(person["history"], [mounted["p"]]), "child")
    return "OK" if same([c[0]["born"], mounted["t"], mounted["p"]["tick"],
                         person["history"][0]["tick"]], [5]*4) else "REJECT_BORN"


def death(reg, tomb):
    return "OK" if same([x for x in reg if x["id"] == "D"], [tomb]) else "REJECT_TOMBSTONE"


def paper(person, cache):
    p = person["history"][-1]
    enough = p["reserve"] >= 8 - p["tick"] + 4
    near = p["velocity"] == [0]*3 and 0 <= p["ray"]-8 <= 8
    changed = cache is None or cache != p["local_stock"]
    if not person["created"] and enough and near and changed:
        return "BIRTH"
    return "COLLECT" if not person["created"] and not enough and p["local_stock"] else "H"


def main_cut(person):
    p = person["history"][-1]
    require([p["outcome"], p["local_stock"], p["reserve"], p["ray"],
             person["last_offer_stock"], person["created"]] == ["UNMATCHED", 0, 8, 14, 1, False],
            "main_cut")
    actions = [paper(person, v) for v in (person["last_offer_stock"], 0, None)]
    require(actions == ["BIRTH", "H", "BIRTH"], "paper")
    print("early_t4 source=1 result=0 paper_original_wrong_clear", actions, flush=True)
    done["main"] += 1
    return actions[0]


def audit(rows):
    take(rows, "law")
    offers = []
    for root, removal in (("early", 3), ("late", 7)):
        history = {a: [mount(rows, root, 0, a)["p"]] for a in "ABD"}
        sources = {"A": [], "B": []}
        take(rows, "initial", root)
        for t in range(1, 9):
            newborn = root == "early" and t == 5
            pre = {}
            for a, h in history.items():
                row = take(rows, "precommit", root, t, a)
                require(same(row["p"], h[-1]), "source")
                pre[a] = row["action"]
                if a in sources:
                    sources[a].append(row["p"])
                if newborn:
                    require(pre[a] == (predicted if a == "A" else "BIRTH"), "next")
                    if a == "A":
                        f = row["forecast"]
                        require(same(f["last_offer_stock"], 1) and f["changed_since_offer"] is True,
                                "next_forecast")
                    done["next_pair"] += 1
            take(rows, "solver", root, t)
            if newborn:
                take(rows, "deceased_id_rejection", root, t)
            c = take(rows, "commit", root, t)
            require(set(c["p"]) == set(pre), "receivers")
            for a, p in c["p"].items():
                own(p, a, t)
                require(p["previous"] == pre[a], "action")
                history[a].append(p)
                done["pairs"] += 1
                if a == "C":
                    done["child"] += 1
            if t == 1:
                retired = take(rows, "retired", root, t, "D")
                tomb = retired["tombstone"]
                require(same(tomb, dict(id="D", born=0, parents=[], death=1))
                        and same(retired["private"]["history"], history["D"])
                        and c["p"]["D"]["outcome"] == "EXPIRED"
                        and c["p"]["D"]["alive"] is False, "terminal")
                del history["D"]
                done["terminal"] += 1
            ledger = c["l"]
            reg = ledger["registry"]
            require(death(reg, tomb) == "OK" and same([ledger[k]["D"] for k in ("reserve", "body")], [0, 0])
                    and c["marker_removed"] is (t == removal)
                    and ("D" in c["s"]) == (t < removal), "tombstone")
            if t >= removal:
                done["absent"] += 1
            if root == "late" and t == 7:
                tomb_case = deepcopy((reg, tomb))
            require(c["new_child"] is newborn, "birth_flag")
            if newborn:
                m = mount(rows, root, t, "C")
                history["C"] = [m["p"]]
            require([x["id"] for x in reg] == list("ABDC" if "C" in history else "ABD")
                    and ("C" in c["s"]) == ("C" in history), "registry")
            people = take(rows, "private_after", root, t)["private"]
            require(set(people) == set(history), "live")
            for a, person in people.items():
                require(person["id"] == a and person["pending"] is None
                        and same(person["history"], history[a]), "private")
                if a in sources:
                    require(admit(person, sources[a]) == "OK", "cache_" + a)
                    done["parents"] += 1
                    done["empty" if person["last_offer_stock"] is None else "offered"] += 1
                    if pre[a] == "BIRTH":
                        offers.append((root, t, a))
                        done["offers"] += 1
            if root == "early" and t == 4:
                main_case = deepcopy((people["A"], sources["A"]))
                predicted = main_cut(main_case[0])
            if newborn:
                require(birth(reg, m, people["C"]) == "OK", "born")
                birth_case = deepcopy((reg, m, people["C"]))
                done["newborn"] += 1
            if root == "late" and t == 7:
                take(rows, "deceased_id_rejection", root, t)
            done["steps"] += 1
        close = take(rows, "close", root)
        require(same(close["private"], people), "close")
    take(rows, "summary")
    require(next(rows, None) is None and offers == [("early", 4, "A"), ("early", 5, "A"),
            ("early", 5, "B"), ("late", 8, "A")], "panel")
    return main_case, birth_case, tomb_case


def probe(n, main_case, birth_case, tomb_case):
    if n == 3:
        reg, m, child = deepcopy(birth_case)
        next(x for x in reg if x["id"] == "C")["born"] = 4
        return birth(reg, m, child)
    if n == 4:
        reg, tomb = deepcopy(tomb_case)
        return death([x for x in reg if x["id"] != "D"], tomb)
    person, sources = deepcopy(main_case)
    if n == 5:
        person["history"][3] = sources[3] = None
    else:
        person["last_offer_stock"] = 0 if n == 1 else None
    return admit(person, sources)


def run():
    global location
    start = time.monotonic()
    require(__debug__ and sys.argv[1:] == ["--audit"], "invocation")
    boundary()
    verdict, reason = "FAIL", "incomplete"
    try:
        cases = audit(read_input())
        for n, expected in enumerate(EXPECTED, 1):
            location = ["control", n]
            controls[n] = probe(n, *cases)
            require(controls[n] == expected, "wrong_reason")
            done["unknown" if n == 5 else "rejected"] += 1
        location = "counts"
        require(dict(done) == PLAN, "denominator")
        verdict, reason = "PASS", "receipt_scope_only"
    except (Missing, OSError, StopIteration, KeyError, IndexError) as exc:
        verdict, reason = "UNKNOWN", str(exc)[:80] or type(exc).__name__
    except (TypeError, ValueError) as exc:
        reason = str(exc)[:80]
    print(json.dumps(dict(verdict=verdict, reason=reason, location=location, plan=PLAN,
                          completed=done, controls=controls, late_after_t8="UNKNOWN",
                          unverified={k: v-done[k] for k, v in PLAN.items() if v != done[k]},
                          skipped_controls=[n for n in range(1, 6) if n not in controls],
                          rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          seconds=time.monotonic()-start)), flush=True)
    return {"PASS": 0, "FAIL": 1, "UNKNOWN": 2}[verdict]


if __name__ == "__main__":
    sys.exit(run())
