"""C3. Synthetic intake and delivery faults, frozen C1 models and C2 support."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import resource
from time import perf_counter

import torch

from genesis_lite.io import digest, publish, verify
from genesis_lite.world.recall import EpisodicReadout
from genesis_lite.world.recall_binding import Context, capture, context_matches, verified_batch
from scripts.study_recall import GROUPS, SEEDS, episodes
from scripts.study_recall_support import assess, distance

C1 = "7b2960d77944ac07e2cdb7647df8796e47a41748fb1cea069b83d3c94262ab02"
C2 = "062646330e039cee88fa235f05135890e2c53122daf988e482e130d405ef815e"


def models(root):
    c1, c2 = root/"c1-16355b1", root/"c2-0a17b57"
    for folder, pin in ((c1, C1), (c2, C2)):
        verify(folder/"result.json", root, pin, 1 << 20)
    parent = json.loads((c1/"result.json").read_bytes())
    support = json.loads((c2/"result.json").read_bytes())
    if support["parent"] != C1:
        raise ValueError("wrong calibration lineage")
    result = {}
    for seed in SEEDS:
        name = f"episodic{seed}.pt"
        verify(c1/name, root, parent["files"][name], 1 << 20)
        net = EpisodicReadout()
        net.load_state_dict(torch.load(c1/name, weights_only=True, map_location="cpu"))
        result[str(seed)] = net.eval(), support["thresholds"][str(seed)]["learned"]
    return result


def read(net, limit, h, q):
    logits = net(h, q)
    p = logits.sigmoid()
    mask = ((p >= .9) | (p <= .1)) & (distance(h, q, net.log_scale.exp()) <= limit)
    return logits, mask


def encode(contexts, h, q):
    return tuple(zip(*(capture(*row) for row in zip(contexts, h, q, strict=True))))


def faults(contexts, h, q, packets, receipts, flipped):
    yield "entity", packets[1:]+packets[:1], receipts
    for key, value in (("branch", 2), ("generation", 1), ("revision", 4), ("available", 7)):
        yield key, [replace(p, context=replace(p.context, **{key: value})) for p in packets], receipts
    for key, history, query in (("payload", h.roll(1, 0), q), ("order", h.flip(1), q),
                                ("cue", h, q.roll(1, 0))):
        yield key, encode(contexts, history, query)[0], receipts
    yield "outcomes", flipped, receipts
    yield "missing", packets, [None]*len(packets)
    yield "receipt", packets, receipts[1:]+receipts[:1]


def group_trial(index, group, weights):
    h, q, y = episodes(torch.Generator().manual_seed(74000+index), 1024, group)
    contexts = [Context(1+index*len(h)+i, 1, 2, 5, 4, 5, 6) for i in range(len(h))]
    packets, receipts = encode(contexts, h, q)
    wrong = h.clone()
    wrong[:, :, -1].neg_()
    flipped, before = encode(contexts, wrong, q)
    counts = {}
    for name, batch, pins in faults(contexts, h, q, packets, receipts, flipped):
        passed = sum(context_matches(p, c) for p, c in zip(batch, contexts, strict=True))
        if verified_batch(batch, contexts, pins) is not None:
            raise ValueError(f"invalid history entered batch: {group}/{name}")
        counts[name] = dict(direct=len(batch), context=passed, bound=0)
    metrics = {}
    for name, batch, pins in (("clean", packets, receipts), ("before_capture", flipped, before)):
        indices, history, cue = verified_batch(batch, contexts, pins)
        if indices != list(range(len(h))):
            raise ValueError("lost clean rows")
        scores = {}
        for seed, (net, limit) in weights.items():
            logits, mask = read(net, limit, history, cue)
            if name == "clean":
                ref, decisions = read(net, limit, h, q)
                if not torch.equal(logits, ref) or not torch.equal(mask, decisions):
                    raise ValueError("unexpected prediction change")
            scores[seed] = assess(logits.sigmoid(), y, mask)
            if group == "novel":
                for k in ("correct", "wrong"):
                    del scores[seed][k]
        metrics[name] = scores
    return dict(seed=74000+index, faults=counts, metrics=metrics)


@torch.no_grad()
def run(root, out):
    torch.set_num_threads(2)
    start = perf_counter()
    out.mkdir(parents=True)
    weights = models(root)
    rows = {g: group_trial(i, g, weights) for i, g in enumerate(GROUPS)}
    sources = {p: digest(Path(p)) for p in ("genesis_lite/world/recall.py",
               "genesis_lite/world/recall_binding.py", "genesis_lite/io.py",
               "scripts/study_recall.py", "scripts/study_recall_support.py",
               "scripts/study_recall_binding.py")}
    fingerprint = sha256(json.dumps([sources, rows], sort_keys=True).encode()).hexdigest()
    report = dict(protocol="98f6f47", c1=C1, c2=C2, sources=sources, rows=rows,
                  fingerprint=fingerprint, torch=str(torch.__version__), seconds=perf_counter()-start,
                  rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    publish(out/"result.json", report)
    print(fingerprint, report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root, args.out)
