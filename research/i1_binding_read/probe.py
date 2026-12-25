"""Paired diagnostic on previously published, synthetic C1 ordinary inputs."""
import json
import sys
from pathlib import Path

import torch

from genesis_lite.io import verify
from genesis_lite.world.recall_binding import Context, verified_batch
from scripts.study_recall import episodes
from scripts.study_recall_binding import encode, models, read

N = 1024
PIN = "ad804b0504f5a902409850751f5fcee892a6c13caaea51975a899505af4abb89"


def inputs(root):
    path = root / "c1-16355b1/probe.f32"
    verify(path, root, PIN, N * 85 * 4)
    h, q, y = episodes(torch.Generator().manual_seed(61000), N, "ordinary")
    archived = torch.from_file(str(path), size=N * 85).view(N, 85)
    if not torch.equal(torch.cat((h.flatten(1), q), 1), archived[:, :84]):
        raise ValueError("C1 source drift")
    # Recover evaluator-only slot indices from the original generator.
    rng = torch.Generator().manual_seed(61000)
    torch.randn(N, 5, 16, generator=rng)
    torch.randint(2, (N, 4), generator=rng)
    slot = torch.randint(4, (N,), generator=rng)
    if not torch.equal(h[torch.arange(N), slot, 16], y * 2 - 1):
        raise ValueError("target provenance mismatch")
    swapped = h.clone()
    swapped[:, :2, 16] = h[:, [1, 0], 16]
    contexts = [Context(i + 1, 1, 2, 5, 4, 5, 6) for i in range(N)]
    rows = [encode(contexts, arm, q) for arm in (h, swapped)]
    different = h[:, 0, 16] != h[:, 1, 16]
    arms = []
    for (packets, pins), original in zip(rows, (h, swapped), strict=True):
        indices, history, cue = verified_batch(packets, contexts, pins)
        if indices != list(range(N)) or not torch.equal(cue, q):
            raise ValueError("intake failed")
        if not torch.equal(history, original):
            raise ValueError("input mismatch")
        arms.append((history, cue))
    same = (~different).nonzero().flatten().tolist()
    for i in (0, 1):
        cross = verified_batch(rows[i][0], contexts, rows[1-i][1])
        if cross is None or cross[0] != same:
            raise ValueError("changed content accepted under old receipt")
    groups = {"target": different & (slot < 2), "other": different & (slot >= 2),
              "identical": ~different}
    if not all(m.any() for m in groups.values()) or sum(int(m.sum()) for m in groups.values()) != N:
        raise ValueError("invalid partition")
    return arms, slot, groups


def summarize(proposals, labels, groups):
    a, b = proposals
    flip = a * b < 0
    both = (a == labels[0]) & (b == labels[1])
    metrics = dict(both_correct=both, flip=flip, wrong_flip=flip & ~both,
                   refused_either=(a == 0) | (b == 0), changed_acceptance=(a == 0) != (b == 0))
    return {key: dict(n=int(mask.sum()), **{k: int((val & mask).sum()) for k, val in metrics.items()})
            for key, mask in groups.items()}


def nearest(h, q, width):
    dist = (h[:, :, :width] - q[:, None, :width]).square().sum(-1)
    return h[torch.arange(N), dist.argmin(1), 16]


@torch.inference_mode()
def main(root):
    torch.set_num_threads(1)
    weights = models(root)
    arms, slot, groups = inputs(root)
    labels = [h[torch.arange(N), slot, 16] for h, _ in arms]
    result = {}
    for name, (net, threshold) in weights.items():
        proposals = []
        for h, q in arms:
            logits, accept = read(net, threshold, h, q)
            if not torch.isfinite(logits).all():
                raise ValueError("invalid logits")
            proposals.append(torch.where(accept, logits.sign(), 0.))
        result[name] = summarize(proposals, labels, groups)
    for width in (16, 8):
        result[f"nearest{width}"] = summarize([nearest(h, q, width) for h, q in arms], labels, groups)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
