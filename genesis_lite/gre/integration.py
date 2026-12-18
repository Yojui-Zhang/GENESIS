from __future__ import annotations
from pathlib import Path
import hashlib,json
import numpy as np
from ..world.contracts import Definition, Part, World, Object
from ..world.mesh import Mesh
from ..schema import Material, Camera
from ..world.render import ReferenceRenderer
from ..io import atomic_bytes
from .field import mesh_from_field, topology


def definition(field: np.ndarray, prompt: str, max_faces: int=500_000) -> tuple[str, Definition]:
    mesh=mesh_from_field(field,max_faces); report=topology(mesh)
    if any(report[k] for k in ('boundary_edges','nonmanifold_edges','degenerate_faces')): raise ValueError('mesh failed topology gate')
    # Collision is deliberately not inferred from visual detail until a G4-compatible proxy is validated.
    kind='gre_'+hashlib.sha256(np.asarray(field,dtype=np.float32).tobytes()+prompt.encode()).hexdigest()[:24]
    asset=Definition(description=prompt,parts=[Part(id='generated_surface',primitive='mesh',half=(1,1,1),mesh=mesh,collision=False)])
    return kind,asset


def export_definition(path: Path, field: np.ndarray, prompt: str, max_faces: int=500_000) -> str:
    kind,asset=definition(field,prompt,max_faces)
    if path.exists(): raise FileExistsError('refusing to overwrite geometry revision')
    atomic_bytes(path,json.dumps({kind:asset.model_dump(mode='json')},ensure_ascii=False).encode()); return kind


def write_obj(path: Path, mesh: Mesh) -> None:
    text='\n'.join(['# GENESIS GRE normalized domain; no UV or rig']+['v %.8g %.8g %.8g'%tuple(v) for v in mesh.vertices]+['f %d %d %d'%tuple(i+1 for i in f) for f in mesh.faces])+'\n'
    atomic_bytes(path,text.encode())


def preview(field: np.ndarray, prompt: str, out: Path, *, width: int=192, height: int=192) -> None:
    if not 16<=width<=1024 or not 16<=height<=1024: raise ValueError('preview resolution outside budget')
    kind,asset=definition(field,prompt);world=World(definitions={kind:asset},objects=[Object(id='gre_preview',kind=kind,position=(0,0,0),dynamic=False,material=Material(color=(.52,.52,.52),roughness=.78))])
    world.environment.ground_enabled=False;world.environment.checker=False
    renderer=ReferenceRenderer(out.parent,tone_map='filmic')
    out.mkdir(parents=True,exist_ok=True)
    for i,eye in enumerate([(3,-4,2.2),(-3,4,1.6),(4,3,.5),(-4,-3,2.8)]):
        world.camera=Camera(eye=eye,target=(0,0,0),fov=35)
        renderer.render(world,width,height).save(out/f'view_{i:02d}.png')
