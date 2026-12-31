#!/usr/bin/env python3
"""One-shot blind RELEARN-01 teacher input generator; public grammar only."""
import hashlib
import itertools
import json
import random
import secrets
import time
from pathlib import Path

ROOT = Path("/tmp/genesis-relearn-01-20261231/research/i1_first_mind/relearn_01")
OPS = ("STATUS", "RECALL", "EXPLAIN")
DIRS = ("forward", "reverse")
PAIRS = ("XY", "YZ", "XZ")
HELD = ("YX", "ZY", "ZX")
MAPS = tuple(itertools.permutations(OPS))
FAMILIES = tuple(itertools.product(MAPS, DIRS))


def actual(mapping, direction, pair):
    ordered = tuple(mapping["XYZ".index(token)] for token in pair)
    return ordered if direction == "forward" else ordered[::-1]


def make_cases(seed):
    rng = random.Random(int(seed, 16))
    token_ids = iter(rng.sample(range(1 << 32), 24))
    phrase_ids = iter(rng.sample(range(1 << 32), 24))
    epoch_ids = iter(rng.sample(range(1 << 32), 8))
    cases = []
    for index, scenario in enumerate(
        ("mapping_change", "mapping_change", "direction_change", "direction_change",
         "partial_new", "partial_new", "contradictory_new", "contradictory_new"), 1
    ):
        old_map, old_dir = rng.choice(FAMILIES)
        if scenario == "mapping_change":
            candidates = tuple((m, d) for m, d in FAMILIES if d == old_dir and m != old_map)
        elif scenario == "direction_change":
            candidates = tuple((m, d) for m, d in FAMILIES if m == old_map and d != old_dir)
        else:
            candidates = tuple(item for item in FAMILIES if item != (old_map, old_dir))
        new_map, new_dir = rng.choice(candidates)
        swap_ops = rng.sample(OPS, 2)
        old_demo_order = rng.sample(PAIRS, 2)
        if scenario in ("mapping_change", "direction_change"):
            new_demo_order = rng.sample(PAIRS, 2)
            held = rng.choice(tuple(pair for pair in HELD if
                actual(old_map, old_dir, pair) != actual(new_map, new_dir, pair)))
        elif scenario == "partial_new":
            new_demo_order = [rng.choice(PAIRS)]
            held_candidates = tuple(pair for pair in HELD if set(pair) != set(new_demo_order[0]))
            held = rng.choice(held_candidates)
            first = new_demo_order[0]
            received = actual(new_map, new_dir, first)
            compatible = tuple((m, d) for m, d in FAMILIES if actual(m, d, first) == received)
            assert len({actual(m, d, held) for m, d in compatible}) > 1
        else:
            pair = rng.choice(PAIRS)
            new_demo_order = [pair, pair]
            held = rng.choice(HELD)
        cases.append({
            "id": f"C{index:02d}",
            "owner": rng.choice(("A", "B", "test")),
            "epoch": f"blind_E{index:02d}_{next(epoch_ids):08x}",
            "tokens": [f"t{next(token_ids):08x}" for _ in range(3)],
            "phrases": [f"lex {next(phrase_ids):08x}" for _ in range(3)],
            "scenario": scenario,
            "old_mapping": list(old_map),
            "old_direction": old_dir,
            "new_mapping": list(new_map),
            "new_direction": new_dir,
            "swap_ops": swap_ops,
            "old_demo_order": old_demo_order,
            "new_demo_order": new_demo_order,
            "held_pair": held,
        })
    return cases


def generate():
    start = time.monotonic()
    seed = secrets.token_hex(32)
    output = (json.dumps({"seed": seed, "cases": make_cases(seed)}, ensure_ascii=False,
                         indent=2) + "\n").encode("utf-8")
    with (ROOT / "cases.json").open("xb") as file:
        if file.write(output) != len(output):
            raise OSError("short cases.json write")
    print(f"cases.json bytes={len(output)} sha256={hashlib.sha256(output).hexdigest()}")
    print(f"generation_elapsed_monotonic_seconds={time.monotonic() - start:.6f}")


if __name__ == "__main__":
    generate()
