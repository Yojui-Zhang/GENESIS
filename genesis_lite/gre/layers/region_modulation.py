"""GENESIS adaptation of TRELLIS.2 ModulatedTransformerBlock (MIT).
Copyright (c) Microsoft Corporation. See third_party/trellis2/LICENSE.
Full four-head attention, FP32. Reuse FormFlow's conditions and attention
projections instead of importing an external attention backend.
"""
from torch import nn


class ModulatedRegion(nn.Module):
    def __init__(self, channels, attention):
        super().__init__()
        self.attention = attention
        self.norm = nn.LayerNorm(channels, eps=1e-6, elementwise_affine=False)
        self.mlp = nn.Sequential(nn.Linear(channels, 4 * channels), nn.GELU(approximate="tanh"),
                                 nn.Linear(4 * channels, channels))
        self.mod = nn.Sequential(nn.SiLU(), nn.Linear(128, 6 * channels))
        nn.init.zeros_(self.mod[-1].weight)
        nn.init.zeros_(self.mod[-1].bias)
        # The gate starts at zero. A second zero projection would block both gradients.
        nn.init.xavier_uniform_(self.attention.out.weight)
        self.attention.norm = nn.Identity()

    def forward(self, x, condition):
        tokens = x.flatten(2).transpose(1, 2)
        a, b, g, c, d, h = self.mod(condition).unsqueeze(1).chunk(6, dim=-1)
        y = self.norm(tokens) * (1 + b) + a
        tokens = tokens + g * self.attention.update(y)
        y = self.norm(tokens) * (1 + d) + c
        return (tokens + h * self.mlp(y)).transpose(1, 2).reshape_as(x)
