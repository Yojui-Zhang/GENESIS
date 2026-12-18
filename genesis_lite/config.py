from __future__ import annotations
from pydantic import Field
from typing import Literal
from .schema import Strict, MemoryConfig

class Settings(Strict):
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    object_budget: int = Field(default=2048,ge=1)
    token_budget: int = Field(default=8192,ge=256)
    output_tokens: int = Field(default=2048,ge=32)
    parameter_budget: int = Field(default=1_000_000_000,ge=1)
    checkpoint_interval: int = Field(default=120,ge=1)
    region_size: float = Field(default=10.,gt=0)
    max_ticks: int = Field(default=3600,ge=1)
    tile_size: int = Field(default=64,ge=8)
    render_spp: int = Field(default=64,ge=1)
    material_integrator: Literal['euler','heun'] = 'euler'
