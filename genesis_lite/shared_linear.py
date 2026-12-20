"""Offline reduced-rank regression for coupled inverse and forward diagnostics."""
import numpy as np


def fit_pair(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if (x.ndim != 2 or y.shape != (len(x), 2) or len(x) <= x.shape[1]
            or not np.isfinite(x).all() or not np.isfinite(y).all()):
        raise ValueError('invalid paired training observations')
    center, mean, scale = x.mean(0), y.mean(0), y.std(0)
    if np.any(scale == 0) or np.linalg.matrix_rank(x-center) != x.shape[1]:
        raise ValueError('unidentifiable training design')
    q, r = np.linalg.qr(x-center)
    target = (y-mean)/scale
    correlations = q.T @ target
    weights = np.linalg.solve(r, correlations)
    models = {'independent': (weights*scale, mean-center @ (weights*scale))}
    # Q has orthonormal columns. The best rank-one direction in its coordinates
    # is the leading left singular vector of Q.T @ target.
    for name in ('shared', 'stop', 'mismatch'):
        labels = target.copy()
        if name == 'mismatch':
            labels[:, 1] = np.roll(labels[:, 1], 1)
        c = q.T @ labels
        direction = np.linalg.svd(c[:, :1] if name == 'stop' else c, full_matrices=False)[0][:, 0]
        encoder = np.linalg.solve(r, direction)
        heads = (direction @ c)*scale
        models[name] = encoder, heads, mean-(center @ encoder)*heads
    # Unit heads and a fixed nonzero encoder in whitened coordinates.
    start = np.ones(x.shape[1])/np.sqrt(x.shape[1])
    gradients = 2*np.linalg.norm(start[:, None]-correlations, axis=0)/len(x)
    return models, gradients


def predict_pair(x, params):
    if len(params) == 2:
        return x @ params[0]+params[1]
    encoder, heads, bias = params
    return (x @ encoder)[:, None]*heads+bias
