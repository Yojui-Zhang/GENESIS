from __future__ import annotations
from pathlib import Path
import hashlib,io
import numpy as np
from ..io import atomic_bytes


def validate_hdr(a: np.ndarray) -> np.ndarray:
    if a.ndim!=3 or a.shape[2]!=3 or not a.size or a.dtype.kind not in 'fu' or not np.isfinite(a).all() or np.any(a<0):raise ValueError('HDRI must be a finite nonnegative HxWx3 linear radiance array')
    return a.astype(np.float32)


def load_hdr(path: Path) -> np.ndarray:
    if path.suffix.lower()=='.npy':return validate_hdr(np.load(path,allow_pickle=False))
    try:import cv2
    except ImportError as exc:raise ImportError('install opencv-python-headless for Radiance HDR import or provide linear .npy') from exc
    a=cv2.imread(str(path),cv2.IMREAD_UNCHANGED)
    if a is None or a.dtype.kind!='f':raise ValueError('unable to read floating point HDR image')
    return validate_hdr(a[...,::-1])


def import_hdr(source: Path,assets: Path) -> str:
    a=load_hdr(source);buf=io.BytesIO();np.save(buf,a,allow_pickle=False);raw=buf.getvalue();key=hashlib.sha256(raw).hexdigest()+'.npy';atomic_bytes(assets/key,raw);return key


def sample_hdr(a: np.ndarray,d: np.ndarray) -> np.ndarray:
    u=(np.arctan2(d[...,1],d[...,0])/(2*np.pi)+.5)%1.;v=np.arccos(np.clip(d[...,2],-1,1))/np.pi
    return a[np.clip((v*(a.shape[0]-1)).astype(int),0,a.shape[0]-1),(u*a.shape[1]).astype(int)]


def direct_brdf(rgb: np.ndarray,rough: np.ndarray,metal: np.ndarray,scatter: np.ndarray,n: np.ndarray,l: np.ndarray,v: np.ndarray) -> np.ndarray:
    h=l+v;h/=np.maximum(np.linalg.norm(h,axis=-1,keepdims=True),1e-8)
    nl=np.maximum((n*l).sum(-1),0);nv=np.maximum((n*v).sum(-1),1e-5);nh=np.maximum((n*h).sum(-1),0);vh=np.clip((v*h).sum(-1),0,1)
    alpha=np.maximum(rough,.045)**2;aa=alpha**2;D=aa/(np.pi*(nh**2*(aa-1)+1)**2+1e-8);k=(np.maximum(rough,.045)+1)**2/8;G=nl/(nl*(1-k)+k)*nv/(nv*(1-k)+k)
    f0=.04*(1-metal[...,None])+rgb*metal[...,None];F=f0+(1-f0)*(1-vh[...,None])**5
    spec=(D*G/(4*nl*nv+1e-7))[...,None]*F;diff=(1-F)*(1-metal[...,None])*rgb/np.pi
    wrapped=np.clip(((n*l).sum(-1)+.3)/1.3,0,1);soft=rgb*(scatter*np.maximum(wrapped-nl,0)*.2)[...,None]
    return (diff+spec)*nl[...,None]+soft


def import_map(source: Path,assets: Path) -> str:
    from PIL import Image
    with Image.open(source) as image:
        image=image.convert('RGB');buf=io.BytesIO();image.save(buf,format='PNG')
    raw=buf.getvalue();key=hashlib.sha256(raw).hexdigest()+'.png';atomic_bytes(assets/key,raw);return key


def sample_map(a: np.ndarray,uv: np.ndarray) -> np.ndarray:
    h,w=a.shape[:2]
    u=uv[...,0]%1*w-.5;v=np.clip((1-uv[...,1])*h-.5,0,h-1)
    x=np.floor(u).astype(int);y=np.floor(v).astype(int)
    fu=(u-x)[...,None];fv=(v-y)[...,None]
    a0=a[y,x%w]*(1-fu)+a[y,(x+1)%w]*fu
    a1=a[np.minimum(y+1,h-1),x%w]*(1-fu)+a[np.minimum(y+1,h-1),(x+1)%w]*fu
    return a0*(1-fv)+a1*fv
