"""Offline G5 C1 candidates. Each row is one private snapshot, oldest first."""
import torch
from torch import nn
from torch.nn import functional as F


class EpisodicReadout(nn.Module):
    """Shared feature reliability, inverse temperature and recency bias."""
    def __init__(self):
        super().__init__()
        self.log_scale = nn.Parameter(torch.zeros(16))
        self.temperature = nn.Parameter(torch.tensor(2.))
        self.recency = nn.Parameter(torch.tensor(0.))
        self.margin = nn.Parameter(torch.tensor(1.))
        self.register_buffer("position", torch.arange(-3., 1.))

    def forward(self, history, query):
        return self.with_attention(history, query)[0]

    def with_attention(self, history, query):
        """Expose the existing event weights for offline selection diagnostics."""
        scale = self.log_scale.exp()
        keys = F.normalize(history[:, :, :16] * scale, dim=-1)
        cue = F.normalize(query * scale, dim=-1)
        similarity = (keys * cue.unsqueeze(1)).sum(-1)
        score = self.temperature.exp() * similarity + self.recency * self.position
        attention = score.softmax(1)
        return self.margin.exp() * (attention * history[:, :, 16]).sum(1), attention


class RecurrentReadout(nn.Module):
    def __init__(self):
        super().__init__()
        self.rnn = nn.GRU(17, 32, batch_first=True)
        self.head = nn.Linear(32, 1)

    def forward(self, history, query):
        sequence = torch.cat([history, F.pad(query, (0, 1)).unsqueeze(1)], 1)
        _, last = self.rnn(sequence)
        return self.head(last[0]).squeeze(-1)
