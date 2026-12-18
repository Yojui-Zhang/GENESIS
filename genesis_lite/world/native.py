from __future__ import annotations
import ctypes as C
import os
from pathlib import Path
from functools import lru_cache
import numpy as np
from .mesh import triangle_hit

@lru_cache(maxsize=4)
def _kernel(path: str):
    lib=C.CDLL(path);fn=lib.genesis_mesh_hit
    fn.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.c_size_t,C.c_void_p,C.c_void_p,C.c_void_p,C.c_size_t,C.c_void_p,C.c_void_p,C.c_void_p];fn.restype=C.c_int
    return lib,fn


def mesh_hit(vertices: np.ndarray,faces: np.ndarray,uv: np.ndarray|None,origin: np.ndarray,d: np.ndarray) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
    if vertices.ndim!=2 or vertices.shape[1]!=3 or faces.ndim!=2 or faces.shape[1]!=3 or d.ndim<2 or d.shape[-1]!=3 or (uv is not None and uv.shape!=(len(vertices),2)):
        raise ValueError('invalid native geometry array shape')
    if not np.issubdtype(faces.dtype,np.integer) or (faces.size and (faces.min()<0 or faces.max()>=len(vertices))):raise ValueError('invalid face indices')
    path=os.getenv('GENESIS_MESH_LIBRARY')
    if not path:return triangle_hit(vertices,faces,uv,origin,d)
    shape=d.shape[:-1];v=np.ascontiguousarray(vertices,dtype=np.float64);f=np.ascontiguousarray(faces,dtype=np.int64);directions=np.ascontiguousarray(d,dtype=np.float64);o=np.ascontiguousarray(np.broadcast_to(origin,d.shape),dtype=np.float64);tex=np.ascontiguousarray(uv,dtype=np.float64) if uv is not None else None
    t=np.empty(shape);n=np.empty(d.shape);u=np.empty((*shape,2));_,fn=_kernel(str(Path(path).resolve()))
    def ptr(a: np.ndarray|None):return a.ctypes.data if a is not None else None
    status=fn(ptr(v),len(v),ptr(f),len(f),ptr(tex),ptr(o),ptr(directions),t.size,ptr(t),ptr(n),ptr(u))
    if status:raise ValueError(f'native mesh kernel failed: {status}')
    return t,n,u
