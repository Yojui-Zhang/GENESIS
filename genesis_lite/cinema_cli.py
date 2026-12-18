from __future__ import annotations
import argparse,json
from pathlib import Path
from pydantic import TypeAdapter
from .cinema import Storyboard,capture,read_capture
from .cinema_render import make_renderer,render_capture,relight
from .cinema_demo import make_demo
from .shot_planning import ShotPlan,compile_shots,neural_shots
from .world.timeline import digest
from .io import atomic_bytes
from .config import Settings
from .runtime import physics_backend
from .world.contracts import World,Light


def load_snapshot(path:Path)->tuple[World,int]:
    if path.suffix.lower() in ('.db','.sqlite','.sqlite3'):
        from .world.journal import read_journal
        raw=read_journal(path)
    else:raw=json.loads(path.read_text(encoding='utf-8'))
    if raw.get('version')==8:
        frames=[r for r in raw['keyframes'] if r['head']==raw['head'] and r['tick']==raw['tick']]
        if len(frames)!=1:raise ValueError('saved timeline requires a unique current keyframe')
        row=frames[0];core={k:row[k] for k in ('head','tick','world')}
        if row['hash']!=digest(core):raise ValueError('current keyframe hash mismatch')
        return World.model_validate(row['world']),int(row['tick'])
    return World.model_validate(raw),0


def main(argv: list[str]|None=None)->int:
    p=argparse.ArgumentParser(description='GENESIS v0.9 independent cinematic quality tracks');p.add_argument('--config',type=Path);sp=p.add_subparsers(dest='cmd',required=True)
    a=sp.add_parser('demo');a.add_argument('--out',type=Path,required=True);a.add_argument('--segments',type=int,default=16)
    a=sp.add_parser('capture');a.add_argument('--world',type=Path,required=True);a.add_argument('--story',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--physics',choices=['reference','mujoco'],default='reference');a.add_argument('--curve',choices=['smooth','linear'],default='smooth');a.add_argument('--max-ticks',type=int,default=36000)
    a=sp.add_parser('plan-shots');a.add_argument('--world',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--intent',type=Path);a.add_argument('--student',type=Path);a.add_argument('--adapter',type=Path);a.add_argument('--prompt');a.add_argument('--quant4',action='store_true');a.add_argument('--offload',action='store_true');a.add_argument('--max-ticks',type=int,default=36000)
    a=sp.add_parser('semantic-data');a.add_argument('--out',type=Path,required=True);a.add_argument('--count',type=int,default=240);a.add_argument('--split',choices=['train','val','test'],default='train')
    for cmd in ('render','relight'):
        a=sp.add_parser(cmd);a.add_argument('--capture',type=Path,required=True);a.add_argument('--assets',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--renderer',choices=['reference','mitsuba'],default='reference');a.add_argument('--variant',choices=['scalar_rgb','llvm_ad_rgb','cuda_ad_rgb'],default='scalar_rgb');a.add_argument('--width',type=int,default=320);a.add_argument('--height',type=int,default=180);a.add_argument('--aa',type=int,default=1);a.add_argument('--exposure',type=float,default=0);a.add_argument('--max-pixels',type=int,default=16_000_000)
        if cmd=='render':a.add_argument('--every',type=int,default=1)
        else:a.add_argument('--lights',type=Path,required=True);a.add_argument('--frame',type=int,default=0)
    a=p.parse_args(argv)
    try:
        s=Settings.model_validate_json(a.config.read_text(encoding='utf-8')) if a.config else Settings()
        if a.cmd=='demo':make_demo(a.out,segments=a.segments);return 0
        if a.cmd=='semantic-data':
            from .semantic_v9 import corpus
            if a.out.exists():raise FileExistsError(a.out)
            corpus(a.out,a.count,split=a.split);return 0
        if a.cmd=='plan-shots':
            if a.out.exists():raise FileExistsError(a.out)
            if bool(a.intent)==bool(a.student):raise ValueError('select intent file or local neural planner, not both')
            world,_=load_snapshot(a.world)
            if a.intent:plan=ShotPlan.model_validate_json(a.intent.read_text(encoding='utf-8'))
            else:
                if not a.prompt:raise ValueError('neural shot planning requires prompt')
                from .language import LanguageModel
                model=LanguageModel(a.student,s,a.adapter,allow_offload=a.offload,quant4=a.quant4)
                try:plan=neural_shots(model,a.prompt,world,max_ticks=a.max_ticks)
                finally:model.close()
            story=compile_shots(plan,world,max_ticks=a.max_ticks);atomic_bytes(a.out,story.model_dump_json(indent=2).encode());print(story.model_dump_json(indent=2));return 0
        if a.cmd=='capture':
            world,tick=load_snapshot(a.world);r=capture(world,Storyboard.model_validate_json(a.story.read_text(encoding='utf-8')),physics_backend(a.physics,{'curve':a.curve}),s,a.out,max_total_ticks=a.max_ticks,origin_tick=tick)
        else:
            backend=make_renderer(a.renderer,a.assets,s,a.variant,a.exposure);kwargs=dict(width=a.width,height=a.height,aa=a.aa,max_pixels=a.max_pixels,backend=a.renderer,variant=a.variant,exposure=a.exposure)
            if a.cmd=='render':r=render_capture(a.capture,a.out,backend,a.assets,every=a.every,**kwargs)
            else:
                if a.frame<0:raise ValueError('negative frame')
                from .runtime import file_hash
                manifest=json.loads(a.capture.with_suffix('.report.json').read_text(encoding='utf-8'))
                if file_hash(a.capture)!=manifest['capture_sha256']:raise ValueError('capture manifest hash mismatch')
                w=next((w for row,w in read_capture(a.capture) if row['index']==a.frame),None)
                if w is None:raise ValueError('frame index not found')
                presets=TypeAdapter(dict[str,list[Light]]).validate_json(a.lights.read_text(encoding='utf-8'));r=relight(w,presets,a.out,backend,a.assets,**kwargs)
        print(json.dumps(r,ensure_ascii=False,indent=2));return 0
    except (ValueError,RuntimeError,OSError,ImportError,MemoryError,KeyError) as e:p.exit(1,f'GENESIS Cinema error: {e}\n')
    return 1

if __name__=='__main__':raise SystemExit(main())
