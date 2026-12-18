from __future__ import annotations
from pathlib import Path
import hashlib,json
from .materials import MaterialRecord
from .training import write_jsonl,jsonl
from .planning import Plan,summary,compile_plan
from .world.contracts import World


def ambientcg_index(root:Path,out:Path,labels:dict[str,str],dielectric:set[str])->dict:
    """One extracted ambientCG asset per subdirectory; do not mix resolutions or texture conventions."""
    if out.parent.resolve()!=root.resolve():raise ValueError('manifest must be written in dataset root')
    rows=[];rejected=[];extensions={'.jpg','.jpeg','.png'}
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        key=folder.name
        try:
            files=[p for p in folder.iterdir() if p.suffix.lower() in extensions]
            def find(suffixes:tuple[str,...],required:bool=True)->Path|None:
                matches=[p for p in files if any(p.stem.lower().endswith('_'+s.lower()) for s in suffixes)]
                if len(matches)>1 or (required and not matches):raise ValueError('missing or ambiguous '+str(suffixes))
                return matches[0] if matches else None
            color=find(('Color','Albedo'));rough=find(('Roughness',));normal=find(('NormalGL',),False);convention='opengl'
            if normal is None:normal=find(('NormalDX',));convention='directx'
            metal=find(('Metalness','Metallic'),False)
            if metal is None and key not in dielectric:raise ValueError('missing metal map: explicitly declare measured dielectric constant 0')
            if key not in labels:raise ValueError('provide material text label')
            def rel(p:Path|None)->str|None:return None if p is None else p.relative_to(root).as_posix()
            # The parent asset ID, not image path or resolution, controls the split.
            asset_id=key.split('_')[0];h=int(hashlib.sha256(asset_id.encode()).hexdigest()[:8],16)%10
            row=MaterialRecord(asset_id=asset_id,prompt=labels[key],albedo=rel(color),roughness=rel(rough),metallic=rel(metal),metallic_constant=0. if metal is None else None,normal=rel(normal),normal_convention=convention,license='CC0-1.0 (user supplied ambientCG)',split='test' if h==0 else 'val' if h==1 else 'train')
            # Verify dimensions and channels before writing manifest.
            row.load(root,32);rows.append(row.model_dump(mode='json'))
        except (ValueError,OSError) as exc:rejected.append({'asset':key,'reason':str(exc)})
    if out.exists():raise FileExistsError(out)
    write_jsonl(out,rows);write_jsonl(out.with_suffix('.rejected.jsonl'),rejected);return {'accepted':len(rows),'rejected':len(rejected)}


def rankings_from_scenes(source:Path,out:Path,budget:int)->int:
    from .language import check_splits
    rows=jsonl(source);check_splits(rows);out_rows=[]
    for row in rows:
        if row['split']=='test':continue
        w=World.model_validate(row['world']);plan=Plan.model_validate(row['expected']);compile_plan(plan,w,budget)
        cat={k:summary(d) for k,d in w.definitions.items()}
        for g in plan.groups:
            # The target's own prompt is a supervised descriptor; whole mixed-scene prompt is not a one-class label.
            out_rows.append({'prompt':f'{g.kind}: {cat[g.kind]["description"]}; material {g.material}','catalog':cat,'target':g.kind,'split':row['split']})
    write_jsonl(out,out_rows);return len(out_rows)
