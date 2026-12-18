from __future__ import annotations
from pathlib import Path
from typing import Iterable
import hashlib,json,os,shutil,tempfile,time
import numpy as np
from PIL import Image,ImageDraw
from .cinema import read_capture,state_hash,identity_hash
from .config import Settings
from .io import atomic_bytes
from .world.contracts import World,Light
from .world.render import ReferenceRenderer,Renderer
from .world.timeline import digest
from .runtime import file_hash


def make_renderer(backend: str, assets: Path, settings: Settings, variant: str, exposure: float) -> Renderer:
    if backend=='reference':return ReferenceRenderer(assets,tile=settings.tile_size,tone_map='filmic',exposure_ev=exposure)
    if backend=='mitsuba':
        from .world.pathtrace import MitsubaRenderer
        return MitsubaRenderer(assets,settings.render_spp,variant,tone_map='filmic',exposure_ev=exposure)
    raise ValueError('explicit renderer required')


def check_assets(world: World, assets: Path) -> None:
    from .world.geometry import ReferenceGeometry
    keys=set()
    for o in world.objects:
        for s in ReferenceGeometry().surfaces(o,world.definitions[o.kind]):
            keys.update(v for v in (s.material.texture,s.material.roughness_map,s.material.metallic_map,s.material.normal_map) if v)
    if world.environment.hdri:keys.add(world.environment.hdri)
    for key in keys:
        p=assets/key
        if not p.is_file() or file_hash(p)!=p.stem:raise ValueError('missing or corrupted committed asset '+key)


def render_image(renderer: Renderer, world: World, width: int, height: int, aa: int, max_pixels: int) -> Image.Image:
    if min(width,height,aa)<1 or width*height*aa*aa>max_pixels:raise ValueError('render pixel budget exceeded')
    im=renderer.render(world,width*aa,height*aa)
    return im.resize((width,height),Image.Resampling.LANCZOS) if aa>1 else im


def sheet(images: list[tuple[str,Path]],out: Path) -> None:
    if not images:return
    n=min(12,len(images));selected=[images[i] for i in np.linspace(0,len(images)-1,n,dtype=int)];tw,th=320,200;cols=min(3,n)
    canvas=Image.new('RGB',(cols*tw,((n+cols-1)//cols)*(th+24)),(24,28,34));draw=ImageDraw.Draw(canvas)
    for i,(title,path) in enumerate(selected):
        with Image.open(path) as im:
            im=im.convert('RGB');im.thumbnail((tw,th));x=(i%cols)*tw;y=(i//cols)*(th+24);canvas.paste(im,(x+(tw-im.width)//2,y+(th-im.height)//2));draw.text((x+6,y+th+3),title,fill=(235,235,235))
    canvas.save(out)


def _stats(im: Image.Image) -> dict:
    a=np.asarray(im,dtype=np.float32)/255
    return {'mean_display_rgb':float(a.mean()),'clipped_fraction':float((a>=.999).mean()),'black_fraction':float((a<=.001).mean())}


def _run(rows: Iterable[tuple[str,World,dict]],output: Path,renderer: Renderer,assets: Path,*,width:int,height:int,aa:int,max_pixels:int,backend:str,variant:str,exposure:float,extra:dict)->dict:
    if output.exists():raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(dir=output.parent,prefix='.render-'));results=[];images=[];start=time.perf_counter()
    try:
        for key,w,meta in rows:
            check_assets(w,assets);before=digest(w.model_dump(mode='json'));t=time.perf_counter();im=render_image(renderer,w,width,height,aa,max_pixels)
            if digest(w.model_dump(mode='json'))!=before:raise ValueError('renderer mutated authoritative world')
            p=tmp/(key+'.png');im.save(p);images.append((key,p));results.append({**meta,'image':p.name,'image_sha256':file_hash(p),'world_hash':before,'seconds':time.perf_counter()-t,**_stats(im)})
        if not results:raise ValueError('no frames selected')
        sheet(images,tmp/'contact_sheet.png');report={'track':'B','backend':backend,'variant':variant,'resolution':[width,height],'supersample':aa,'tone_map':'filmic','exposure_ev':exposure,'elapsed_seconds':time.perf_counter()-start,'frames':results,**extra,'note':'Display diagnostics and asset invariance only; reference rendering is not path tracing or proof of realism.'}
        atomic_bytes(tmp/'report.json',json.dumps(report,indent=2).encode());os.replace(tmp,output);return report
    finally:
        if tmp.exists():shutil.rmtree(tmp)


def render_capture(capture: Path,output: Path,renderer: Renderer,assets: Path,*,width:int=320,height:int=180,aa:int=1,max_pixels:int=16_000_000,backend:str='reference',variant:str='scalar_rgb',exposure:float=0.,every:int=1)->dict:
    if every<1:raise ValueError('positive frame sampling interval required')
    manifest=json.loads(capture.with_suffix('.report.json').read_text(encoding='utf-8'));source_hash=file_hash(capture)
    if source_hash!=manifest['capture_sha256']:raise ValueError('capture manifest hash mismatch')
    if width<1 or height<1 or abs(width/height-manifest['aspect'])>0.01:raise ValueError('render aspect differs from storyboard; recompile framing for new aspect')
    def rows():
        count=0
        for row,w in read_capture(capture):
            count+=1
            if row['index']%every==0:yield f"{row['index']:06d}",w,{k:row[k] for k in ('index','tick','shot','state_hash','identity_hash','frame_hash')}
        if count!=manifest['frames']:raise ValueError('capture frame count mismatch')
    return _run(rows(),output,renderer,assets,width=width,height=height,aa=aa,max_pixels=max_pixels,backend=backend,variant=variant,exposure=exposure,extra={'capture_sha256':source_hash,'every':every,'source_fps':manifest['fps'],'sampled_fps':manifest['fps']/every})


def relight(world: World,presets: dict[str,list[Light]],output: Path,renderer: Renderer,assets: Path,*,width:int=320,height:int=180,aa:int=1,max_pixels:int=16_000_000,backend:str='reference',variant:str='scalar_rgb',exposure:float=0.)->dict:
    base=digest(world.model_dump(mode='json',exclude={'lights'}))
    def rows():
        for i,(name,lights) in enumerate(presets.items()):
            w=World.model_validate({**world.model_dump(),'lights':[l.model_dump() for l in lights]})
            if digest(w.model_dump(mode='json',exclude={'lights'}))!=base:raise ValueError('relight changed geometry/material/camera')
            yield f'light-{i:03d}',w,{'preset':name,'identity_hash':identity_hash(w),'state_hash':state_hash(w),'nonlight_hash':base}
    return _run(rows(),output,renderer,assets,width=width,height=height,aa=aa,max_pixels=max_pixels,backend=backend,variant=variant,exposure=exposure,extra={'fixed_nonlight_hash':base})
