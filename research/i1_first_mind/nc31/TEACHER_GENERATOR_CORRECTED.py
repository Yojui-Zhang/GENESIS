import hashlib
import json
import random
from pathlib import Path

SEED = 76392841
rng = random.Random(SEED)

# Concrete, mutually distinct everyday contexts; the commands concern the
# actor's own current state, actual past experience or earlier decisions.
contexts = [
    "整理書架", "照顧陽台盆栽", "準備早餐", "清理工作桌",
    "分類回收物", "調整室內燈光", "安排書籍借閱", "修理木椅",
    "檢查社區花圃", "整理旅行行李", "烘焙麵包", "清洗窗戶"
]

patterns = [
    ("STATUS", "在{c}這件事上，你目前能做些什麼？"),
    ("RECALL", "請說說你先前在{c}時做過什麼。"),
    ("EXPLAIN", "請解釋你先前為什麼那樣安排{c}。"),
    ("STATUS", "你現在是否還能繼續{c}？"),
    ("RECALL", "回想一下你之前{c}時留意到哪些情況。"),
    ("EXPLAIN", "你先前決定如何{c}時，有什麼考量？"),
    ("STATUS", "告訴我你目前為{c}準備好了哪些事。"),
    ("RECALL", "請描述你上次{c}時自己的行動經過。"),
    ("EXPLAIN", "說明你先前改變{c}方式的理由。"),
    ("STATUS", "請報告你當下在{c}方面的進度。")
]

known = ["F01", "F02", "F03"]
unknown = ["F%02d" % n for n in range(4, 11)]

def quota_sequence(total, unseen_count):
    # Start with one instance of each form whenever the quota permits;
    # the smaller swap half need not independently cover all unknown forms.
    def draw(pool, count):
        base = list(pool) if count >= len(pool) else rng.sample(pool, count)
        return base + rng.choices(pool, k=count - len(base))
    seq = draw(known, total - unseen_count) + draw(unknown, unseen_count)
    rng.shuffle(seq)
    return seq

def actor(context, sequence):
    declined = rng.choice(unknown)
    forms = []
    for index, (op, pattern) in enumerate(patterns, 1):
        fid = "F%02d" % index
        response = "initial" if index <= 3 else ("decline" if fid == declined else "answer")
        delay = 0 if index <= 3 else rng.randint(1, 3)
        forms.append({"id": fid, "phrase": pattern.format(c=context),
                      "op": op, "response": response, "delay": delay})
    return {"forms": forms, "sequence": sequence}

def episode(n):
    priority = rng.choice(["A", "B"])
    if n <= 2:
        group = "balanced"
        counts = [rng.randint(20, 28), rng.randint(20, 28)]
        seqs = [quota_sequence(48, q) for q in counts]
    elif n <= 4:
        group = "asymmetric"
        high_actor = rng.randrange(2)
        counts = [None, None]
        counts[high_actor] = rng.randint(30, 36)
        counts[1-high_actor] = rng.randint(8, 14)
        seqs = [quota_sequence(48, q) for q in counts]
    else:
        group = "swap"
        high_actor = rng.randrange(2)
        early = [None, None]
        late = [None, None]
        early[high_actor] = rng.randint(15, 18)
        early[1-high_actor] = rng.randint(4, 7)
        late[1-high_actor] = rng.randint(15, 18)
        late[high_actor] = rng.randint(4, 7)
        seqs = [quota_sequence(24, early[i]) + quota_sequence(24, late[i])
                for i in range(2)]
    return {"id": "E%02d" % n, "group": group, "priority": priority,
            "actors": {label: actor(contexts[2*(n-1)+i], seqs[i])
                       for i, label in enumerate(("A", "B"))}}

fixture = {"seed": SEED, "episodes": [episode(n) for n in range(1, 7)]}
out = Path(__file__).with_name("teacher.json")
with out.open("x", encoding="utf-8", newline="\n") as handle:
    json.dump(fixture, handle, ensure_ascii=False, indent=2)
    handle.write("\n")

for item in (Path(__file__), out):
    raw = item.read_bytes()
    print(item.name, len(raw), hashlib.sha256(raw).hexdigest())
