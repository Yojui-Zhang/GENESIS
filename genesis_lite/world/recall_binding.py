"""Offline C3. A trusted caller owns the expected receipt, never the transport."""
from dataclasses import dataclass
from hashlib import sha256
from struct import Struct

import numpy as np
import torch

_HEADER = Struct("<7Q")
_SIZE = (4*17+16)*4


@dataclass(frozen=True)
class Context:
    entity: int
    branch: int
    generation: int
    revision: int
    acquired: int
    available: int
    query_tick: int

    def header(self):
        fields = (self.entity, self.branch, self.generation, self.revision,
                  self.acquired, self.available, self.query_tick)
        if (not all(type(x) is int and 0 < x < 2**64 for x in fields)
                or not self.acquired <= self.available <= self.query_tick):
            raise ValueError("invalid or unavailable recall context")
        return _HEADER.pack(*fields)


@dataclass(frozen=True)
class Packet:
    context: Context
    payload: bytes

    def receipt(self):
        if type(self.payload) is not bytes or len(self.payload) != _SIZE:
            raise ValueError("invalid private payload")
        return sha256(b"genesis.c3.fp32.v1\0"+self.context.header()+self.payload).digest()


def capture(context, history, cue):
    """Only an authorized snapshot producer should issue this pair."""
    if history.shape != (4, 17) or cue.shape != (16,) or any(
            x.dtype != torch.float32 for x in (history, cue)):
        raise ValueError("expected C1 FP32 history and cue")
    raw = torch.cat((history.flatten(), cue)).detach().cpu().numpy()
    if not np.isfinite(raw).all() or not np.isin(raw[16:68:17], [-1, 1]).all():
        raise ValueError("invalid private observation")
    packet = Packet(context, raw.astype("<f4", copy=False).tobytes())
    return packet, packet.receipt()


def context_matches(packet, expected):
    if type(packet) is not Packet or type(expected) is not Context or type(packet.context) is not Context:
        return False
    try:
        return packet.context.header() == expected.header()
    except ValueError:
        return False


def verified_batch(packets, contexts, receipts):
    """Return original row indices and only verified payloads, or None on total rejection."""
    indices, payloads = [], []
    for i, (packet, context, receipt) in enumerate(zip(packets, contexts, receipts, strict=True)):
        if not context_matches(packet, context) or type(receipt) is not bytes:
            continue
        try:
            if packet.receipt() != receipt:
                continue
        except ValueError:
            continue
        indices.append(i)
        payloads.append(packet.payload)
    if not indices:
        return None
    data = np.frombuffer(b"".join(payloads), dtype="<f4").reshape(len(indices), 84)
    rows = torch.from_numpy(data.astype(np.float32, copy=True))
    return indices, rows[:, :68].reshape(-1, 4, 17).contiguous(), rows[:, 68:].contiguous()
