from __future__ import annotations
from typing import Sequence
import math
import numpy as np
from .world.mesh import Mesh
from .world.contracts import Definition, Part
from .schema import Material


def lathe(profile: Sequence[tuple[float,float]], segments: int=32, *, max_faces: int=100_000) -> Mesh:
    """Ordered (radius,z) contour, including inner walls if desired; UV is arc-length based."""
    p=np.asarray(profile,dtype=float)
    if p.ndim!=2 or p.shape[1]!=2 or len(p)<2 or not np.isfinite(p).all() or np.any(p[:,0]<0) or np.any(p[1:-1,0]<=0) or segments<8 or 2*segments*(len(p)-1)>max_faces:
        raise ValueError('invalid lathe profile or tessellation budget')
    delta=np.linalg.norm(np.diff(p,axis=0),axis=1)
    if np.any(delta<1e-8) or (p[0,0]==0 and p[1,0]==0) or (p[-1,0]==0 and p[-2,0]==0):raise ValueError('degenerate profile')
    v=[];uv=[];faces=[];arc=np.r_[0.,np.cumsum(delta)];arc/=arc[-1]
    for j,(r,z) in enumerate(p):
        for i in range(segments+1):
            a=2*math.pi*i/segments-math.pi
            v.append((float(r*math.cos(a)),float(r*math.sin(a)),float(z)))
            uv.append((i/segments,float(arc[j])))
    for j in range(len(p)-1):
        for i in range(segments):
            a=j*(segments+1)+i;b=a+segments+1
            # Bottom-to-top outer contours wind outward; omit degenerate pole triangles.
            if p[j,0]>0:faces.append((a,a+1,b))
            if p[j+1,0]>0:faces.append((a+1,b+1,b))
    return Mesh(vertices=v,faces=faces,uv=uv)


def studio_catalog(segments: int=24) -> dict[str,Definition]:
    wood=Material(color=(.23,.10,.04),roughness=.48,prompt='walnut wood')
    metal=Material(color=(.72,.65,.51),roughness=.23,metallic=1,prompt='brushed brass')
    ceramic=Material(color=(.04,.27,.38),roughness=.26,prompt='glazed ceramic')
    table=[Part(id='top',primitive='box',offset=(0,0,.78),half=(1.3,.7,.05),material=wood)]
    for x in (-1.12,1.12):
        for y in (-.55,.55):table.append(Part(id=f'leg{len(table)}',primitive='box',offset=(x,y,.36),half=(.055,.055,.36),material=wood))
    profile=[(0.,0.),(.14,0.),(.18,.025),(.21,.10),(.23,.22),(.21,.34),(.14,.43),(.12,.51),(.13,.54),(.11,.55),(.09,.51),(.10,.43),(.17,.34),(.18,.22),(.15,.09),(0.,.06)]
    vase=Part(id='shell',primitive='mesh',half=(1,1,1),mesh=lathe(profile,segments),visible=True,collision=False,material=ceramic)
    proxy=Part(id='proxy',primitive='box',offset=(0,0,.275),half=(.23,.23,.275),visible=False,collision=True)
    return {'studio_table':Definition(description='low walnut studio table with four legs',parts=table),
            'studio_vase':Definition(description='hollow lathed glazed ceramic vase, closed bottom and open lip',parts=[vase,proxy]),
            'studio_brass':Definition(description='polished brass decorative orb',parts=[Part(id='body',half=(.17,.17,.17),material=metal)])}
