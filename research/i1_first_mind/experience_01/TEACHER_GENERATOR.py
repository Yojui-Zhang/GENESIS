#!/usr/bin/env python3
"""Deterministic independent EXPERIENCE-01 teacher fixture generator.

No arguments generates a new 256-bit seed. An optional hexadecimal seed
provides deterministic reproduction in a new directory, with exclusive output.
"""
import hashlib
import json
import pathlib
import random
import secrets
import string
import sys

seed = sys.argv[1] if len(sys.argv) > 1 else secrets.token_hex(32)
rng = random.Random(int(seed, 16))
alphabet = string.ascii_letters
initials = iter(rng.sample(list(alphabet), 21))
pair_basis = ("XY", "YZ", "XZ")
operations = ("STATUS", "RECALL", "EXPLAIN")
phrases = [
    "The pale lantern rests beside a bowl.",
    "A silver moth circles the porch.",
    "Copper rain marks the window.",
    "Three small stones border the path.",
    "A blue ribbon lies beneath a book.",
    "The orchard gate opens toward dusk.",
    "A folded cloth shelters an empty cup.",
    "Distant bells echo above the hillside.",
    "The wooden bridge spans a narrow brook.",
    "A warm ember glows inside the hearth.",
    "The quiet garden holds a clay jar.",
    "An amber leaf floats across the pond.",
    "The north shelf carries a glass vase.",
    "Two sparrows wait beside the fence.",
    "A clear bead reflects the morning.",
    "The cellar door has a round handle.",
    "A red kite drifts above the meadow.",
    "The old clock sits next to a candle.",
    "Soft wool covers the cedar bench.",
    "The moon lights a winding trail.",
    "A white pebble rests on the ledge.",
    "A brass key lies on the linen mat.",
    "The empty basket stands by the steps.",
    "A small shell catches the afternoon light.",
]
rng.shuffle(phrases)
cases = []
owners = ("A", "B", "test", "A", "B", "B", "test", "A")
scenarios = ("unique", "unique", "partial", "partial", "ordered_history",
             "ordered_history", "contradiction", "stale_correction")

def permutation():
    return rng.sample(pair_basis, len(pair_basis))

def make_tokens():
    return [next(initials) + "".join(rng.choices(
        string.ascii_letters + string.digits, k=15)) for _ in range(3)]

for i, (owner, scenario) in enumerate(zip(owners, scenarios), start=1):
    if i == 6:
        t = list(cases[4]["tokens"])
        mapping = list(cases[4]["mapping"])
        direction = cases[4]["direction"]
    else:
        t = make_tokens()
        mapping = rng.sample(operations, len(operations))
        direction = rng.choice(("forward", "reverse"))
    if scenario == "partial":
        order = [rng.choice(pair_basis)]
    elif scenario == "contradiction":
        order = ["XY", "XY"]
    elif i == 6:
        previous = cases[4]["demo_order"]
        alternatives = [p for p in (
            ("XY","YZ","XZ"), ("XY","XZ","YZ"), ("YZ","XY","XZ"),
            ("YZ","XZ","XY"), ("XZ","XY","YZ"), ("XZ","YZ","XY"),
        ) if p[0] != previous[0]]
        order = list(rng.choice(alternatives))
    else:
        order = permutation()
    epoch = "e" + format(rng.getrandbits(120), "030x") + "-" + str(i)
    cases.append({
        "id": "C%02d" % i,
        "owner": owner,
        "epoch": epoch,
        "tokens": t,
        "phrases": phrases[(i-1)*3:i*3],
        "mapping": mapping,
        "direction": direction,
        "scenario": scenario,
        "demo_order": order,
    })

payload = (json.dumps({"seed": seed, "cases": cases},
                      ensure_ascii=False, indent=2).encode("utf-8") +
           bytes([10]))
with pathlib.Path(__file__).with_name("cases.json").open("xb") as output:
    output.write(payload)
print("cases.json bytes=%d sha256=%s" %
      (len(payload), hashlib.sha256(payload).hexdigest()))
