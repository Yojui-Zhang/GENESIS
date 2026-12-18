"""Bound a logical training batch without silently dropping examples on retry."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
import gc
import json
from typing import Callable

import torch
from torch import nn
from torch.utils.checkpoint import checkpoint


def _stats(module: nn.Module):
    for layer in module.modules():
        if isinstance(layer, nn.BatchNorm2d) and layer.track_running_stats:
            for key in ("running_mean", "running_var", "num_batches_tracked"):
                yield layer, key, getattr(layer, key)


@contextmanager
def _replay(module: nn.Module):
    # Recompute against private buffers. A second momentum update would corrupt evaluation.
    original = list(_stats(module))
    try:
        for layer, key, value in original:
            setattr(layer, key, value.clone())
        yield
    finally:
        for layer, key, value in original:
            setattr(layer, key, value)


def recompute(module: nn.Module, fn, x: torch.Tensor):
    return checkpoint(fn, x, use_reentrant=False, context_fn=lambda: (nullcontext(), _replay(module)))


def random_state(device: torch.device) -> dict:
    return dict(cpu=torch.get_rng_state(),
                cuda=torch.cuda.get_rng_state(device) if device.type == "cuda" else None)


def restore_random(state: dict, device: torch.device):
    torch.set_rng_state(state["cpu"])
    if device.type == "cuda":
        torch.cuda.set_rng_state(state["cuda"], device)


class AdaptiveStep:
    """For WearField's RNG and BatchNorm state. Never retry a partially applied optimizer update."""

    def __init__(self, model: nn.Module, optimizer: torch.optim.Optimizer, micro: int, precision: str):
        self.model, self.optimizer = model, optimizer
        self.device = next(model.parameters()).device
        self.dtype = {"fp32": None, "fp16": torch.float16, "bf16": torch.bfloat16}[precision]
        if micro < 1 or (self.dtype and self.device.type != "cuda"):
            raise ValueError("invalid micro-batch or mixed precision requires CUDA")
        if self.dtype == torch.bfloat16 and not torch.cuda.is_bf16_supported(including_emulation=False):
            raise ValueError("native BF16 unavailable on this GPU")
        self.micro, self.retries, self.overflows = micro, 0, 0
        self.scaler = self._scaler()

    def _scaler(self):
        return torch.amp.GradScaler("cuda", enabled=self.dtype == torch.float16)

    def state_dict(self):
        return dict(micro=self.micro, retries=self.retries, overflows=self.overflows,
                    scaler=self.scaler.state_dict())

    def load_state_dict(self, state):
        if not 1 <= state["micro"] <= self.micro:
            raise ValueError("resume micro-batch mismatch")
        self.micro, self.retries, self.overflows = state["micro"], state["retries"], state["overflows"]
        self.scaler = self._scaler()
        self.scaler.load_state_dict(state["scaler"])

    def shrink(self, count: int, stage: str):
        micro = min(count, self.micro)
        if micro <= 1:
            raise torch.OutOfMemoryError(f"{stage} failed at one example, resume from last.pt")
        self.micro = micro//2
        self.retries += 1
        print(json.dumps(dict(event="memory_retry", stage=stage, before=micro, micro=self.micro)), flush=True)
        gc.collect()
        if self.device.type == "cuda":
            torch.cuda.empty_cache()

    def _backward(self, indices: torch.Tensor, objective: Callable):
        total = 0
        for group in indices.split(self.micro):
            with torch.autocast(self.device.type, enabled=self.dtype is not None, dtype=self.dtype):
                loss, geo, sem = objective(group)
            weight = len(group)/len(indices)
            self.scaler.scale(loss*weight).backward()
            total = total + len(group)*torch.stack((loss.detach(), geo, sem))
        self.scaler.unscale_(self.optimizer)
        norm = nn.utils.clip_grad_norm_(self.model.parameters(), 2.)
        return total, norm

    def __call__(self, indices: torch.Tensor, objective: Callable):
        rng = random_state(self.device)
        stats = [(buf, buf.clone()) for _, _, buf in _stats(self.model)]
        while True:
            self.optimizer.zero_grad(set_to_none=True)
            prior = self.state_dict()
            exhausted = False
            try:
                total, norm = self._backward(indices, objective)
            except torch.OutOfMemoryError:
                # Exit the exception frame before clearing allocations held by its traceback.
                exhausted = True
            if not exhausted and bool(torch.isfinite(norm) & torch.isfinite(total).all()):
                break
            self.optimizer.zero_grad(set_to_none=True)
            restore_random(rng, self.device)
            for buf, value in stats:
                buf.copy_(value)
            self.load_state_dict(prior)
            if exhausted:
                self.shrink(len(indices), "backward")
            elif self.scaler.is_enabled() and self.scaler.get_scale() > 1/256:
                state = self.scaler.state_dict()
                state.update(scale=state["scale"]*.5, _growth_tracker=0)
                self.scaler.load_state_dict(state)
                self.overflows += 1
            else:
                raise FloatingPointError("nonfinite loss or gradient")
        self.scaler.step(self.optimizer)
        self.scaler.update()
        return total
