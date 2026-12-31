#!/usr/bin/env python3
"""Generate the independent CONTINUITY-01 teacher inputs once."""
import hashlib
import json
import os
from pathlib import Path
import random

DEST = Path("/tmp/genesis-continuity-01-20261231/research/i1_first_mind/continuity_01/cases.json")
seed = os.urandom(32).hex()
rng = random.Random(int(seed, 16))
tokens = rng.sample(range(1 << 40), 24)
epochs = rng.sample(range(1 << 40), 8)
adjectives = (
    "amber", "brisk", "calm", "distant", "even", "faint", "gentle",
    "hollow", "ivory", "jade", "kind", "lunar", "mellow", "narrow",
    "opal", "plain",
)
nouns = (
    "arch", "beacon", "cairn", "dune", "elm", "fern", "grove",
    "harbor", "island", "jetty", "kite", "lantern", "meadow",
    "notch", "orchard", "pebble",
)
phrase_indices = rng.sample(range(len(adjectives) * len(nouns)), 24)
phrases = [
    f"{adjectives[n // len(nouns)].capitalize()} {nouns[n % len(nouns)]}."
    for n in phrase_indices
]
cases = []
for i, scenario in enumerate(("complete", "complete", "partial", "partial",
                               "correction", "correction", "contradiction",
                               "contradiction")):
    cases.append({
        "id": f"C{i + 1:02d}",
        "owner": rng.choice(("A", "B", "test")),
        "epoch": f"e{epochs[i]:010x}",
        "tokens": [f"t{n:010x}" for n in tokens[3 * i:3 * i + 3]],
        "phrases": phrases[3 * i:3 * i + 3],
        "mapping": rng.sample(("STATUS", "RECALL", "EXPLAIN"), 3),
        "direction": rng.choice(("forward", "reverse")),
        "scenario": scenario,
        "demo_order": (
            ["XY", "XY"] if scenario == "contradiction"
            else rng.sample(("XY", "YZ", "XZ"), 3)
        ),
    })
payload = (json.dumps({"seed": seed, "cases": cases}, ensure_ascii=True,
                      indent=2) + "\n").encode("utf-8")
print(f"cases.json SHA256={hashlib.sha256(payload).hexdigest()} bytes={len(payload)}",
      flush=True)
with DEST.open("xb") as fp:
    fp.write(payload)
