import hashlib
import itertools
import json
import random
import secrets
import string
from pathlib import Path

seed = secrets.token_hex(32)
rng = random.Random(int(seed, 16))
ops = ("STATUS", "RECALL", "EXPLAIN")
perms = list(itertools.permutations(ops))
held = ("YX", "ZY", "ZX", "XX", "YY", "ZZ")
consonants = "bdfghjklmnprstvwxz"
vowels = "aeiou"
used_tokens = set()

def word():
    return "".join(rng.choice(consonants) + rng.choice(vowels) for _ in range(rng.randint(3, 5)))

def new_triplet():
    out = []
    while len(out) < 3:
        token = word()
        if token not in used_tokens:
            used_tokens.add(token)
            out.append(token)
    return out

status_templates = (
    "Tell me what is current in session {}.",
    "Give me the present state for context {}.",
    "Show the state that applies now for {}.",
    "Check the current conditions in context {}.",
)
recall_templates = (
    "Retrieve the earlier information for {}.",
    "Bring back the saved information concerning {}.",
    "What was previously remembered in context {}?",
    "Find the earlier record associated with {}.",
)
explain_templates = (
    "Explain why the outcome holds for {}.",
    "Give the reasoning behind the result for {}.",
    "Clarify why this condition follows for {}.",
    "Describe the reason for the result in context {}.",
)

positions = list(range(8))
rng.shuffle(positions)
planned = {}
for offset in (0, 2):
    left, right = positions[offset:offset+2]
    triplet = new_triplet()
    mapping_left = rng.choice(perms)
    mapping_right = rng.choice([p for p in perms if p != mapping_left])
    direction_left, direction_right = rng.sample(("forward", "reverse"), 2)
    planned[left] = (triplet, mapping_left, direction_left)
    planned[right] = (triplet, mapping_right, direction_right)
remaining_directions = ["forward", "forward", "reverse", "reverse"]
rng.shuffle(remaining_directions)
for position, direction in zip(positions[4:], remaining_directions):
    planned[position] = (new_triplet(), rng.choice(perms), direction)

cases = []
for index in range(8):
    tokens, mapping, direction = planned[index]
    case_id = f"C{index+1:02d}"
    owner = rng.choice(("A", "B", "test"))
    epoch = f"ep-{case_id}-{rng.getrandbits(112):028x}"
    # Each operation receives independently selected exact wording and an
    # independently generated context tag; case and operation suffixes
    # guarantee uniqueness even if random draws coincide.
    phrases = [
        rng.choice(templates).format(f"{word()}-{case_id}-{letter}")
        for templates, letter in zip(
            (status_templates, recall_templates, explain_templates), ("s", "r", "e"))
    ]
    cases.append({
        "id": case_id,
        "owner": owner,
        "epoch": epoch,
        "tokens": list(tokens),
        "phrases": phrases,
        "mapping": list(mapping),
        "direction": direction,
        "held_order": rng.sample(held, len(held)),
    })
payload = json.dumps({"seed": seed, "cases": cases}, ensure_ascii=False, indent=2).encode("utf-8") + bytes([10])
with Path(__file__).with_name("cases.json").open("xb") as handle:
    handle.write(payload)
print("cases.json", len(payload), hashlib.sha256(payload).hexdigest())
