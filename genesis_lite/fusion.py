"""Offline two-task sensor experiment. Learned outputs never modify the world."""
import copy

import numpy as np
import torch
from torch import nn

from genesis_lite.mechanisms import design
from genesis_lite.velocity import BASE, EXTRA


def features(z, v=None):
    """Remove initial-state effects using only the measurements available."""
    matrix = design(np.asarray(BASE)/60)
    data = z
    scale = np.full(len(BASE), .01)
    if v is not None:
        times = np.asarray(EXTRA)/60
        matrix = np.vstack((matrix, np.column_stack((np.zeros(4), np.ones(4), times))))
        data = np.column_stack((z, v))
        scale = np.r_[scale, np.full(4, .005)]
    if data.shape != (len(z), len(matrix)) or not np.isfinite(data).all():
        raise ValueError('invalid observations')
    params = (data/scale) @ np.linalg.pinv(matrix/scale[:, None]).T
    x = np.zeros((len(z), 12))
    x[:, :len(scale)] = (data-params @ matrix.T)/scale
    x[:, -1] = v is not None
    return x, params[:, 1]+.5*params[:, 2]


class SensorPair(nn.Module):
    def __init__(self, mode):
        super().__init__()
        if mode not in ('independent', 'shared', 'stop', 'shift'):
            raise ValueError('unknown control')
        self.mode = mode
        self.encoder = nn.Sequential(nn.Linear(12, 32), nn.SiLU(), nn.Linear(32, 32), nn.SiLU())
        self.other = copy.deepcopy(self.encoder) if mode == 'independent' else None
        self.classes = nn.Linear(32, 5)
        self.speed = nn.Linear(32, 1)

    def forward(self, x):
        h = self.encoder(x)
        aux = self.other(x) if self.other is not None else h
        if self.mode == 'stop':
            aux = aux.detach()
        return self.classes(h), self.speed(aux).squeeze(-1)


def guard(predicted, coarse):
    return np.where((coarse >= 0) & (predicted == coarse), coarse, -1)
