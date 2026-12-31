"""A-only independent finite mathematics, no GENESIS import, real fixture or native calls."""
from collections import Counter, defaultdict, deque
from fractions import Fraction
from itertools import permutations, product

symbols = "XYZ"
pairs = tuple(product(symbols, repeat=2))
family = tuple(product(permutations("SRE"), (False, True)))


def outcome(h, pair):
    mapping, reverse = family[h]
    seq = tuple(mapping[symbols.index(x)] for x in pair)
    return seq[::-1] if reverse else seq


def partition(mask, pair):
    groups = defaultdict(set)
    for h in mask:
        groups[outcome(h, pair)].add(h)
    return tuple(frozenset(v) for v in groups.values())


prior = frozenset(range(12))
paths = {prior: ()}
queue = deque([prior])
while queue:
    mask = queue.popleft()
    for pair in pairs:
        for child in partition(mask, pair):
            if child not in paths:
                paths[child] = paths[mask] + (pair,)
                queue.append(child)


def kind(mask):
    if len(mask) == 4:
        return "one_self4"
    if len(mask) == 2:
        return "map_fixed2" if all(len(partition(mask, (x, x))) == 1 for x in symbols) else "pair_ambiguous2"
    return str(len(mask))


ratios = defaultdict(Counter)
known_partial = defaultdict(Counter)
counts = Counter()
for mask, path in paths.items():
    k = kind(mask)
    if len(mask) not in (2, 4):
        continue
    for target in pairs:
        allowed = [q for q in pairs if q not in (target, target[::-1])]
        scored = []
        for q in allowed:
            blocks = partition(mask, q)
            worst_target = max(len({outcome(h, target) for h in b}) for b in blocks)
            worst_mask = max(map(len, blocks))
            success = sum(len(b) for b in blocks if len(b) == 1)
            assert success in (0, len(mask))
            scored.append((q, worst_target, worst_mask, success))
        ratio = Fraction(sum(row[3] for row in scored), len(allowed) * len(mask))
        key = (k, "self" if target[0] == target[1] else "distinct")
        if len(partition(mask, target)) == 1:
            known_partial[key][ratio] += 1
            continue
        ratios[key][ratio] += 1
        best_target = min(row[1] for row in scored)
        best = min((row[1], row[2]) for row in scored)
        if k == "one_self4":
            known = next(q[0] for q in path if q[0] == q[1])
            simple = next(q for q in allowed if q[0] != q[1] and known in q)
        elif k == "map_fixed2":
            simple = next(q for q in allowed if q[0] != q[1])
        else:
            old = next(q for q in path if q[0] != q[1])
            simple = next(q for q in allowed if q[0] != q[1] and set(q) != set(old))
        counts["unknown_targets"] += 1
        counts["minimax_singleton"] += int(best[1] == 1)
        counts["simple_singleton"] += int(max(map(len, partition(mask, simple))) == 1)
        counts["target_only_tied_nonsingleton"] += int(any(row[1] == best_target and row[2] > 1 for row in scored))
        counts["uniform_sum"] += ratio

print("reachable", Counter(kind(m) for m in paths))
print("unknown target ratios", dict(ratios))
print("known output but partial authority", dict(known_partial))
print("counts", counts)
print("unweighted uniform expectation over unknown targets", counts["uniform_sum"] / counts["unknown_targets"])
