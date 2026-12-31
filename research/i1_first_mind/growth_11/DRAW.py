#!/usr/bin/env python3
"""Single independent prospective draw. Originals persist even on collision."""
import hashlib
import os
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
os.chdir(HERE)
old_sources = (
    ("../growth_03/SEEDS.txt", 24, -1),
    ("../growth_04/NEW_SEEDS.txt", 64, -1),
    ("../growth_05/NEW_SEEDS.txt", 80, -1),
    ("../growth_06/NEW_SEEDS.txt", 80, -1),
    ("../growth_07/NEW_SEEDS.txt", 160, -1),
    ("../growth_08/NEW_SEEDS.txt", 1152, -1),
    ("../growth_09/SEEDS.tsv", 48, -1),
    ("../embodied_preview_01/SMOKE_SEED.txt", 1, -1),
    ("../growth_10/MAPS.tsv", 60, 3),
)
old = []
for name, count, col in old_sources:
    rows = Path(name).read_text().splitlines()
    assert len(rows) == count
    old.extend(int(line.split()[col]) for line in rows)
assert len(old) == len(set(old)) == 1669
outputs = ["SEED_ORIGINAL.hex", "MAPS.tsv", "SYMBOLS.tsv", "SEEDS.sha256"]
assert not any(Path(p).exists() for p in outputs)
# Consume a single native entropy draw only; no retries on any outcome.
b = os.urandom(1036)
with open(outputs[0], "x") as out:
    out.write(b.hex() + "\n")
    out.flush()
    os.fsync(out.fileno())
seeds = [int.from_bytes(b[i:i+8], "big") for i in range(0, 800, 8)]
tokens = [int.from_bytes(b[i:i+8], "big") for i in range(1000, 1024, 8)]
assert len(seeds) == len(set(seeds)) == 100 and not set(seeds) & set(old), "seed collision; preserve draw"
assert all(tokens) and len(set(tokens)) == 3, "token collision; preserve draw"
ranks = sorted(range(4), key=lambda owner: (b[1024+owner], owner))
idx = 0
with open(outputs[1], "x") as f:
    for stage, count in enumerate((2, 12, 8, 2, 1), 1):
        for owner in range(4):
            for ordinal in range(count):
                print(stage, owner, ordinal, seeds[idx], 1+b[800+idx]%2, b[900+idx]&1, sep="\t", file=f)
                idx += 1
assert idx == 100
with open(outputs[2], "x") as f:
    for owner in range(4):
        print(owner, *tokens, int(owner in ranks[:2]), b[1028+owner*2]%6, b[1029+owner*2]%6, sep="\t", file=f)
with open(outputs[3], "x") as f:
    for name in outputs[:3]:
        print(hashlib.sha256(Path(name).read_bytes()).hexdigest(), " "+name, file=f)
print("single_draw_bytes", len(b), "original_sha256", hashlib.sha256(b).hexdigest(), "distinct_prior", len(old), "new", len(seeds), "tokens", len(tokens))
