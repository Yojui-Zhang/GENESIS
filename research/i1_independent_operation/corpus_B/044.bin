from __future__ import annotations
from pathlib import Path
from typing import Mapping
import json
from pydantic import TypeAdapter
from .contracts import Definition, Part, Name, World, Draft, Object, Motor, Material

DEFINITIONS = TypeAdapter(dict[Name, Definition])

def builtin() -> dict[str, Definition]:
    return {name: Definition(description=name, parts=[Part(id='body', primitive=primitive, half=(.5,.5,.5))]) for name, primitive in [('sphere','ellipsoid'), ('box','box'), ('ellipsoid','ellipsoid')]}

def read_rules(paths: list[Path]) -> dict[str, Definition]:
    definitions = builtin()
    for path in paths:
        for name, definition in DEFINITIONS.validate_json(path.read_text(encoding='utf-8')).items():
            definitions[name] = definition
    return definitions

def instantiate(draft: Draft, base: World, bindings: Mapping[str, str] | None = None) -> World:
    bindings = bindings or {}
    objects = []
    for i, row in enumerate(draft.objects):
        kind = bindings.get(row.kind, row.kind)
        if kind not in base.definitions:
            raise ValueError(f'unknown kind {kind!r}; register a definition or supply an explicit binding')
        definition = base.definitions[kind]
        motors = {j.id: Motor(angle=max(j.limits[0], min(0., j.limits[1])), target=max(j.limits[0], min(0., j.limits[1]))) for j in definition.joints}
        objects.append(Object(id=f'object_{i}', kind=kind, position=row.position, scale=row.scale, dynamic=row.dynamic, material=Material(color=row.color, prompt=row.material), motors=motors))
    return World.model_validate({**base.model_dump(), 'objects': [o.model_dump() for o in objects]})
