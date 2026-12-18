from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import json
import numpy as np
from scipy.ndimage import gaussian_filter
from .field import validate_field, signed_distance, mesh_from_field, topology
from ..io import atomic_bytes

@dataclass(frozen=True)
class DepthView:
    axis: int
    reverse: bool
    hit: np.ndarray

    def checked(self, n: int) -> DepthView:
        h=np.asarray(self.hit)
        if self.axis not in (0,1,2) or type(self.reverse) is not bool or h.shape!=(n,n) or not np.issubdtype(h.dtype,np.integer) or np.any((h<-1)|(h>=n)):
            raise ValueError('invalid orthographic depth observation')
        return self


def observe(field: np.ndarray, axis: int, reverse: bool) -> DepthView:
    a=validate_field(field)
    if axis not in (0,1,2): raise ValueError('invalid axis')
    occ=np.moveaxis(a<0,axis,0)
    if reverse: occ=occ[::-1]
    hit=np.where(occ.any(axis=0),occ.argmax(axis=0),-1)
    return DepthView(axis,reverse,hit)


def save_views(path: Path, views: list[DepthView], n: int) -> None:
    atomic_bytes(path,json.dumps({'resolution':n,'views':[{'axis':v.axis,'reverse':v.reverse,'hit':v.checked(n).hit.tolist()} for v in views]}).encode())


def load_views(path: Path,n: int) -> list[DepthView]:
    if path.stat().st_size > 6*n*n*12+2048: raise ValueError('view data exceeds budget')
    data=json.loads(path.read_text())
    if data['resolution']!=n or not 1<=len(data['views'])<=6: raise ValueError('view resolution or count mismatch')
    return [DepthView(v['axis'],v['reverse'],np.asarray(v['hit'])).checked(n) for v in data['views']]


def evidence(views: list[DepthView], n: int) -> tuple[np.ndarray,np.ndarray]:
    free=np.zeros((n,)*3,bool); hit=np.zeros_like(free)
    if not 1<=len(views)<=6 or len({(v.axis,v.reverse) for v in views})!=len(views): raise ValueError('expected 1–6 unique observations')
    for v in views:
        v.checked(n); d=v.hit[None]; z=np.arange(n)[:,None,None]
        f=(d==-1)|(z<d); s=(z==d)
        if v.reverse: f,s=f[::-1],s[::-1]
        free|=np.moveaxis(f,0,v.axis); hit|=np.moveaxis(s,0,v.axis)
    if (free&hit).any() or not hit.any(): raise ValueError('contradictory or empty observations')
    return free,hit


def score(field: np.ndarray, views: list[DepthView]) -> dict[str,float]:
    n=len(field); errors=[]; ious=[]
    for v in views:
        v.checked(n); pred=observe(field,v.axis,v.reverse).hit; target=v.hit
        p,t=pred>=0,target>=0; union=(p|t).sum(); both=p&t
        ious.append(float(both.sum()/max(union,1)))
        errors.append(float((np.abs(pred[both]-target[both]).sum()/n+(p^t).sum())/max(union,1)))
    iou=float(np.mean(ious)); depth=float(np.mean(errors))
    return {'silhouette_iou':iou,'depth_error':depth,'loss':1-iou+depth}


def refine(initial: np.ndarray, views: list[DepthView], iterations: int, *, locked: np.ndarray|None=None, max_iterations: int=128) -> tuple[np.ndarray,list[dict]]:
    a=validate_field(initial).copy(); n=len(a)
    if not 0<=iterations<=max_iterations: raise ValueError('refinement iteration budget exceeded')
    free,hit=evidence(views,n); lock=np.zeros_like(free) if locked is None else np.asarray(locked)
    if lock.shape!=a.shape or lock.dtype!=bool: raise ValueError('lock mask must match field')
    if ((free&(a<=0)|hit&(a>=0))&lock).any(): raise ValueError('locked region conflicts with observations')
    if any(np.any(np.take(hit,[0,-1],axis=i)) for i in range(3)): raise ValueError('observed surface touches domain boundary')
    dx=2/(n-1); best=a.copy(); best_score=score(best,views); history=[{'iteration':0,'accepted':True,**best_score}]
    for i in range(iterations):
        occ=best<0; occ[free]=False; occ[hit]=True
        # Evidence repairs visible signs; the prior keeps unseen volume unless a proposal improves measured views.
        goal=signed_distance(occ); delta=goal-best
        localized=gaussian_filter(np.where(free|hit,delta,0.),sigma=1.)
        proposals=[best+np.clip(localized,-dx,dx),best+np.clip(.5*delta,-dx,dx),best+np.clip(delta,-dx,dx)]
        chosen=None; candidate_score=best_score
        def evidence_penalty(x: np.ndarray) -> float:
            return float((np.maximum(0.,dx/2-x[free]).sum()+np.maximum(0.,dx/2+x[hit]).sum())/(free.sum()+hit.sum()))
        penalty=evidence_penalty(best)
        for candidate in proposals:
            candidate=candidate.astype(np.float32); candidate[lock]=a[lock]
            try: validate_field(candidate,solid=True)
            except ValueError: continue
            s=score(candidate,views)
            p=evidence_penalty(candidate)
            if s['loss'] < candidate_score['loss']-1e-9 or (s['loss'] <= candidate_score['loss']+1e-9 and p < penalty-1e-9):
                try: t=topology(mesh_from_field(candidate))
                except ValueError: continue
                if any(t[k] for k in ('boundary_edges','nonmanifold_edges','degenerate_faces')): continue
                chosen=candidate;candidate_score=s;penalty=p
        accepted=chosen is not None
        if accepted: best=chosen;best_score=candidate_score
        history.append({'iteration':i+1,'accepted':accepted,**best_score})
        if not accepted or best_score['loss']<1e-9: break
    return best,history


def reconstruct_hull(views: list[DepthView], n: int) -> np.ndarray:
    """Maximum-volume depth-consistent hull; unseen volume is not established truth."""
    free,hit=evidence(views,n);inside=~free
    for axis in range(3):np.moveaxis(inside,axis,0)[[0,-1]]=False
    if (hit&~inside).any():raise ValueError('observed surface intersects domain boundary')
    a=validate_field(signed_distance(inside),solid=True);stats=topology(mesh_from_field(a))
    if any(stats[k] for k in ('boundary_edges','nonmanifold_edges','degenerate_faces')):raise ValueError('hull failed mesh topology gate')
    return a
