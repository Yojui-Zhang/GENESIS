from __future__ import annotations
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
import math
Scalar = Annotated[float, Field(allow_inf_nan=False)]
Vec3 = tuple[Scalar, Scalar, Scalar]
Color = tuple[Annotated[float, Field(ge=0, le=1)], Annotated[float, Field(ge=0, le=1)], Annotated[float, Field(ge=0, le=1)]]

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', validate_assignment=True, allow_inf_nan=False)

class Material(Strict):
    color: Color = (0.7, 0.5, 0.3)
    color_lock: bool = False
    prompt: str = Field(default='matte ceramic', max_length=512)
    roughness: float = Field(default=0.6, ge=0, le=1)
    metallic: float = Field(default=0.,ge=0,le=1)
    skin_scatter: float = Field(default=0.,ge=0,le=1)
    texture: str | None = Field(default=None, pattern='^[a-f0-9]{64}\\.png$')
    roughness_map: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}\.png$')
    metallic_map: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}\.png$')

    normal_map: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}\.png$')

class Camera(Strict):
    eye: Vec3 = (4, -6, 3)
    target: Vec3 = (0, 0, 1)
    fov: float = Field(default=45, ge=15, le=110)

    @model_validator(mode='after')
    def valid_camera(self) -> Camera:
        if math.dist(self.eye, self.target) < 0.01 or math.hypot(self.eye[0] - self.target[0], self.eye[1] - self.target[1]) < 0.0001:
            raise ValueError('camera needs nonvertical nonzero direction')
        if max(map(abs, (*self.eye, *self.target))) > 1000:
            raise ValueError('camera range exceeded')
        return self

class MemoryConfig(Strict):
    device: str = 'auto'
    vram_fraction: float = Field(default=0.85, gt=0, le=1)
    reserve_mib: int = Field(default=512, ge=0)
    ram_fraction: float = Field(default=0.85, gt=0, le=1)
    max_vram_mib: int | None = Field(default=None, gt=0)
    max_ram_mib: int | None = Field(default=None, gt=0)
    cpu_fallback: bool = True
    offload_after_stage: bool = True
    precision: Literal['auto', 'fp32', 'fp16', 'bf16'] = 'auto'

