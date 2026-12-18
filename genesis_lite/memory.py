from __future__ import annotations
from contextlib import contextmanager
from collections.abc import Iterator, Callable
from pathlib import Path
from typing import TypeVar
import gc
import psutil
import torch
from torch import nn
from .schema import MemoryConfig
MIB = 1024 ** 2
T = TypeVar('T')

class MemoryManager:
    """Soft budget; allocation is still subject to the allocator and other processes."""

    def __init__(self, config: MemoryConfig) -> None:
        self.config = config

    def report(self, device: torch.device) -> dict[str, int]:
        available = psutil.virtual_memory().available
        try:
            limit = Path('/sys/fs/cgroup/memory.max').read_text().strip()
            if limit != 'max':
                available = min(available, max(0, int(limit) - int(Path('/sys/fs/cgroup/memory.current').read_text())))
        except (OSError, ValueError):
            pass
        budget = int(available * self.config.ram_fraction)
        if self.config.max_ram_mib is not None:
            budget = min(budget, max(0, self.config.max_ram_mib * MIB - psutil.Process().memory_info().rss))
        result = {'ram_available': budget}
        if device.type == 'cuda':
            free, total = torch.cuda.mem_get_info(device)
            allocated=torch.cuda.memory_allocated(device);reclaimable=max(0,torch.cuda.memory_reserved(device)-allocated)
            budget = min(max(0,int(total * self.config.vram_fraction)-allocated), max(0, free+reclaimable-self.config.reserve_mib*MIB))
            if self.config.max_vram_mib is not None:
                budget = min(budget, max(0,self.config.max_vram_mib * MIB-allocated))
            result.update(vram_free=free, vram_total=total, vram_budget=budget)
        return result

    def choose(self, required_bytes: int=0) -> torch.device:
        c = self.config
        if c.device == 'auto':
            candidates = [torch.device(f'cuda:{i}') for i in range(torch.cuda.device_count())]
            candidates.sort(key=lambda d: self.report(d)['vram_budget'], reverse=True)
        else:
            d = torch.device(c.device)
            if d.type not in ('cpu', 'cuda'):
                raise ValueError('supported devices: auto/cpu/cuda[:index]')
            if d.type == 'cuda' and d.index is not None and torch.cuda.is_available() and (d.index >= torch.cuda.device_count()):
                raise ValueError('CUDA device index out of range')
            candidates = [d] if d.type == 'cuda' and torch.cuda.is_available() else []
            if d.type == 'cuda' and (not candidates) and (not c.cpu_fallback):
                raise RuntimeError('CUDA unavailable')
        for d in candidates:
            if self.report(d)['vram_budget'] >= required_bytes:
                return d
        if c.device != 'cpu' and (not c.cpu_fallback):
            raise RuntimeError('GPU memory budget insufficient')
        cpu = torch.device('cpu')
        if self.report(cpu)['ram_available'] < required_bytes:
            raise MemoryError('host memory budget insufficient')
        return cpu

    def dtype(self, d: torch.device) -> torch.dtype:
        if d.type == 'cpu' or self.config.precision == 'fp32':
            return torch.float32
        if self.config.precision == 'bf16':
            if not torch.cuda.is_bf16_supported():
                raise RuntimeError('BF16 unavailable')
            return torch.bfloat16
        return torch.float16 if self.config.precision == 'fp16' else torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16

    @staticmethod
    def release() -> None:
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    @contextmanager
    def stage(self, modules: list[nn.Module], estimate: int=0) -> Iterator[torch.device]:
        d = self.choose(estimate)
        try:
            for m in modules:
                m.to(d)
            yield d
        finally:
            if self.config.offload_after_stage:
                for m in modules:
                    m.to('cpu')
                self.release()

    def inference(self, modules: list[nn.Module], estimate: int, fn: Callable[[torch.device], T]) -> T:
        try:
            with self.stage(modules, estimate) as device:
                return fn(device)
        except torch.OutOfMemoryError:
            if not self.config.cpu_fallback or self.config.device == 'cpu':
                raise
        for module in modules:
            module.to('cpu')
        self.release()
        if self.report(torch.device('cpu'))['ram_available'] < estimate:
            raise MemoryError('insufficient host RAM for inference retry')
        return fn(torch.device('cpu'))


def training_telemetry(device: torch.device) -> dict:
    """Report the process peak on the selected device, including earlier stages."""
    result = dict(torch_version=str(torch.__version__), device=str(device),
                  deterministic=torch.are_deterministic_algorithms_enabled())
    if device.type == "cuda":
        result.update(gpu=torch.cuda.get_device_name(device),
                      process_peak_allocated_bytes=torch.cuda.max_memory_allocated(device),
                      process_peak_reserved_bytes=torch.cuda.max_memory_reserved(device))
    return result
