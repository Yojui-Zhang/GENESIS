import numpy as np
import torch

from genesis_lite.gre.wear_text import Tagger, encode, synthesize, vocabulary


def test_supervision_replay_and_negatives():
    words, cfg = vocabulary()
    x, y = synthesize(words, cfg, 300, 17)
    xx, yy = synthesize(words, cfg, 300, 17)
    assert np.array_equal(x, xx) and np.array_equal(y, yy)
    assert np.all(y[x == 0] == 0)
    assert np.count_nonzero(y[:, :, 2]) and np.count_nonzero(y[:, :, 3:])
    assert np.count_nonzero(y[:, :, 1]) and np.count_nonzero(y[:, :, 0])
    assert np.array_equal(encode("BLUE Dress", cfg), encode("blue dress", cfg))
    assert len(set(y[:, :, 0].reshape(-1))) == len(cfg["items"])+1


def test_phrase_positions_map_to_words():
    words, cfg = vocabulary()
    tokens, y = synthesize(words, cfg, 8, 125)
    x = torch.from_numpy(tokens.astype(np.int64))
    model = Tagger(dict(cfg, width=16))
    z = model(x)
    assert z.shape[-1] == 3+len(cfg["attrs"])+len(cfg["items"])+len(cfg["colors"])
    z.mean().backward()
    assert torch.count_nonzero(model.emb.weight.grad[0]) == 0
    assert torch.count_nonzero(model.emb.weight.grad[1:]) > 0
