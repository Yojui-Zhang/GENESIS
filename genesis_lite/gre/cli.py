from __future__ import annotations
import argparse,json,sys
from pathlib import Path
import numpy as np
import torch
from ..config import Settings
from ..io import atomic_bytes
from .data import demo_data, digest
from .field import load_field, save_field, mesh_from_field, topology
from .model import GeometryConfig
from .training import train, load_model, generate
from .observe import observe, save_views, load_views, refine, reconstruct_hull
from .integration import export_definition, write_obj, preview
from .evaluation import benchmark, benchmark_text, benchmark_controls
from .importer import Source, import_obj
from .learned import train_refiner, load_refiner, text_refine
from .ranking import train_ranked, load_ranked, ranked_refine
from .continuous import detail_data, train_detail, load_detail, detail_field, query_detail
from .expected import train_expected, load_expected


def emit(path: Path, data: dict) -> None:
    atomic_bytes(path,json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False).encode())


def parser() -> argparse.ArgumentParser:
    p=argparse.ArgumentParser(description='GENESIS G2 Geometry Refinement Expert');p.add_argument('--config',type=Path);p.add_argument('--threads',type=int,default=2);sub=p.add_subparsers(dest='cmd',required=True)
    p.add_argument('--deterministic',action='store_true',help='Require deterministic PyTorch kernels for this process')
    def cmd(name: str): return sub.add_parser(name)
    def path(a: argparse.ArgumentParser, name: str, required: bool=True): a.add_argument('--'+name,type=Path,required=required)
    a=cmd('demo-data');path(a,'data');a.add_argument('--count',type=int,default=100);a.add_argument('--resolution',type=int,default=24);a.add_argument('--seed',type=int,default=300)
    a=cmd('import-obj');path(a,'mesh');path(a,'data');path(a,'metadata');a.add_argument('--resolution',type=int,default=24)
    a=cmd('train');path(a,'data');path(a,'out');a.add_argument('--resolution',type=int,default=24);a.add_argument('--channels',type=int,default=16);a.add_argument('--latent',type=int,default=8);a.add_argument('--conditioning',choices=['global','spatial_anchor'],default='spatial_anchor');a.add_argument('--codec-epochs',type=int,default=35);a.add_argument('--flow-epochs',type=int,default=60);a.add_argument('--batch',type=int,default=8);a.add_argument('--lr',type=float,default=.001);a.add_argument('--seed',type=int,default=42)
    a=cmd('train-refiner');path(a,'checkpoint');path(a,'data');path(a,'out');a.add_argument('--epochs',type=int,default=20);a.add_argument('--batch',type=int,default=8);a.add_argument('--pairs',type=int,default=2);a.add_argument('--seed',type=int,default=90210)
    a=cmd('observe');path(a,'field');path(a,'out');a.add_argument('--axes',type=int,nargs='+',default=[0,1])
    a=cmd('generate');path(a,'ranker',False);path(a,'expected',False);path(a,'checkpoint');path(a,'out');path(a,'views',False);path(a,'refiner',False);path(a,'lock',False);a.add_argument('--prompt',required=True);a.add_argument('--geometry-steps',type=int,default=32);a.add_argument('--refinement-iterations',type=int,default=0);a.add_argument('--integrator',choices=['euler','heun'],default='euler');a.add_argument('--seed',type=int,default=42);a.add_argument('--max-faces',type=int,default=500000)
    a=cmd('refine');path(a,'field');path(a,'views');path(a,'out');path(a,'lock',False);a.add_argument('--iterations',type=int,default=8);a.add_argument('--prompt',required=True);a.add_argument('--max-faces',type=int,default=500000)
    a=cmd('benchmark');path(a,'data');path(a,'checkpoint');path(a,'out');a.add_argument('--steps',type=int,nargs='+',default=[4,8,16,32,64]);a.add_argument('--iterations',type=int,nargs='+',default=[0,1,4,8]);a.add_argument('--seeds',type=int,nargs='+',default=[42,43]);a.add_argument('--limit',type=int)
    a=cmd('reconstruct');path(a,'views');path(a,'out');a.add_argument('--resolution',type=int,required=True);a.add_argument('--prompt',required=True);a.add_argument('--max-faces',type=int,default=500000)
    a=cmd('benchmark-controls');path(a,'data');path(a,'checkpoint');path(a,'out');a.add_argument('--limit',type=int)
    a=cmd('benchmark-text');path(a,'data');path(a,'checkpoint');path(a,'refiner');path(a,'out');a.add_argument('--steps',type=int,default=32);a.add_argument('--iterations',type=int,nargs='+',default=[0,1,4,8]);a.add_argument('--seeds',type=int,nargs='+',default=[42,43]);a.add_argument('--limit',type=int)
    a=cmd('preview');path(a,'field');path(a,'out');a.add_argument('--prompt',default='generated geometry');a.add_argument('--width',type=int,default=192);a.add_argument('--height',type=int,default=192);a.add_argument('--max-voxels',type=int,default=128**3)
    a=cmd('train-ranked');path(a,'checkpoint');path(a,'data');path(a,'out');a.add_argument('--epochs',type=int,default=20);a.add_argument('--critic-epochs',type=int,default=15);a.add_argument('--batch',type=int,default=4);a.add_argument('--pairs',type=int,default=1);a.add_argument('--seed',type=int,default=90210)
    a=cmd('train-expected');path(a,'checkpoint');path(a,'data');path(a,'out');a.add_argument('--epochs',type=int,default=20);a.add_argument('--batch',type=int,default=8);a.add_argument('--seed',type=int,default=90210)
    a=cmd('detail-data');path(a,'data');a.add_argument('--count',type=int,default=50);a.add_argument('--resolution',type=int,default=64);a.add_argument('--seed',type=int,default=701)
    a=cmd('train-detail');path(a,'data');path(a,'out');a.add_argument('--coarse',type=int,default=24);a.add_argument('--fine',type=int,default=64);a.add_argument('--width',type=int,default=64);a.add_argument('--epochs',type=int,default=15);a.add_argument('--points',type=int,default=2048);a.add_argument('--seed',type=int,default=77)
    a=cmd('detail');path(a,'field');path(a,'checkpoint');path(a,'out');a.add_argument('--prompt',required=True);a.add_argument('--resolution',type=int,default=64);a.add_argument('--chunk',type=int,default=8192);a.add_argument('--max-faces',type=int,default=500000)
    a=cmd('query-detail');path(a,'field');path(a,'checkpoint');path(a,'points');path(a,'out');a.add_argument('--prompt',required=True);a.add_argument('--chunk',type=int,default=8192)
    a=cmd('benchmark-ranked');a.add_argument('--audit',action='store_true');path(a,'checkpoint');path(a,'ranker',False);path(a,'expected',False);path(a,'data');path(a,'out');a.add_argument('--legacy',type=Path);a.add_argument('--steps',type=int,default=32);a.add_argument('--iterations',type=int,nargs='+',default=[1,4,8]);a.add_argument('--seeds',type=int,nargs='+',default=[42,43]);a.add_argument('--limit',type=int)
    a=cmd('benchmark-detail');path(a,'checkpoint');path(a,'data');path(a,'out')
    return p


def lock_mask(path: Path|None, shape: tuple[int,...]) -> np.ndarray|None:
    if path is None: return None
    if path.stat().st_size > np.prod(shape)+4096: raise ValueError('lock file exceeds budget')
    arr=np.load(path,allow_pickle=False)
    if arr.shape!=shape or arr.dtype!=bool: raise ValueError('expected Boolean lock mask')
    return arr


def export(out: Path, a: np.ndarray, prompt: str, meta: dict, max_faces: int) -> None:
    if out.exists(): raise FileExistsError('output revision already exists')
    m=mesh_from_field(a,max_faces); stats=topology(m)
    if any(stats[k] for k in ('boundary_edges','nonmanifold_edges','degenerate_faces')): raise ValueError('invalid mesh topology')
    import tempfile,shutil
    out.parent.mkdir(parents=True,exist_ok=True); staging=Path(tempfile.mkdtemp(prefix='.gre-',dir=out.parent))
    try:
        save_field(staging/'field.npy',a);write_obj(staging/'mesh.obj',m);kind=export_definition(staging/'rules.json',a,prompt,max_faces)
        emit(staging/'report.json',{**meta,'kind':kind,'prompt':prompt,'field_sha256':digest(staging/'field.npy'),'mesh':stats,'rig':'not generated','collision':'none; static visual asset only','uv':'not generated'})
        staging.rename(out)
    finally:
        if staging.exists(): shutil.rmtree(staging)


def main(argv: list[str]|None=None) -> int:
    a=parser().parse_args(argv)
    try:
        if a.threads<1: raise ValueError('threads must be positive')
        if a.deterministic:
            import os
            os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
            torch.use_deterministic_algorithms(True)
        torch.set_num_threads(a.threads)
        settings=Settings.model_validate_json(a.config.read_text()) if a.config else Settings()
        if a.cmd=='demo-data': demo_data(a.data,a.count,a.resolution,a.seed)
        elif a.cmd=='import-obj': print(import_obj(a.mesh,a.data,Source.model_validate_json(a.metadata.read_text()),a.resolution).model_dump_json())
        elif a.cmd=='train':
            r=train(a.data,a.out,GeometryConfig(resolution=a.resolution,channels=a.channels,latent=a.latent,conditioning=a.conditioning),settings,codec_epochs=a.codec_epochs,flow_epochs=a.flow_epochs,batch=a.batch,lr=a.lr,seed=a.seed);emit(a.out.with_suffix('.report.json'),r)
        elif a.cmd=='train-refiner':
            r=train_refiner(a.checkpoint,a.data,a.out,settings,epochs=a.epochs,batch=a.batch,pairs=a.pairs,seed=a.seed);emit(a.out.with_suffix('.report.json'),r)
        elif a.cmd=='observe':
            field=load_field(a.field);save_views(a.out,[observe(field,axis,reverse) for axis in a.axes for reverse in (False,True)],len(field))
        elif a.cmd=='generate':
            if sum(v is not None for v in (a.views,a.refiner,a.ranker,a.expected))>1: raise ValueError('select one refinement method for a controlled experiment')
            if a.refinement_iterations and not (a.views or a.refiner or a.ranker or a.expected): raise ValueError('refinement requires observations or a trained residual expert')
            model=load_model(a.checkpoint,settings); initial=generate(model,a.prompt,a.geometry_steps,a.seed,settings,a.integrator); history=[]; result=initial
            if a.views: result,history=refine(initial,load_views(a.views,len(initial)),a.refinement_iterations,locked=lock_mask(a.lock,initial.shape))
            elif a.ranker or a.expected:
                expert=load_expected(a.expected,a.checkpoint,settings) if a.expected else load_ranked(a.ranker,a.checkpoint,settings)
                if sum(p.numel() for m in (model,expert) for p in m.parameters())>settings.parameter_budget: raise ValueError('combined geometry parameter budget exceeded')
                result,history=ranked_refine(expert,initial,a.prompt,a.refinement_iterations,settings,locked=lock_mask(a.lock,initial.shape))
            elif a.refiner:
                expert=load_refiner(a.refiner,a.checkpoint,settings)
                if sum(p.numel() for m in (model,expert) for p in m.parameters())>settings.parameter_budget: raise ValueError('combined geometry parameter budget exceeded')
                result,history=text_refine(expert,initial,a.prompt,a.refinement_iterations,settings,locked=lock_mask(a.lock,initial.shape))
            elif a.lock: raise ValueError('lock requires a refinement method')
            export(a.out,result,a.prompt,{'checkpoint_sha256':digest(a.checkpoint),'geometry_steps':a.geometry_steps,'seed':a.seed,'integrator':a.integrator,'history':history,'mode':'reference-conditioned' if a.views else 'expected-field-refinement' if a.expected else 'ranked-text-refinement' if a.ranker else 'learned-text-refinement' if a.refiner else 'text-only','refiner_sha256':digest(a.refiner) if a.refiner else None,'ranker_sha256':digest(a.ranker) if a.ranker else None,'expected_sha256':digest(a.expected) if a.expected else None},a.max_faces)
        elif a.cmd=='refine':
            initial=load_field(a.field);result,history=refine(initial,load_views(a.views,len(initial)),a.iterations,locked=lock_mask(a.lock,initial.shape));export(a.out,result,a.prompt,{'initial_sha256':digest(a.field),'history':history,'mode':'reference-conditioned'},a.max_faces)
        elif a.cmd=='benchmark': emit(a.out,benchmark(load_model(a.checkpoint,settings),a.data,settings,steps=a.steps,iterations=a.iterations,seeds=a.seeds,limit=a.limit))
        elif a.cmd=='reconstruct':
            if not 8<=a.resolution<=128:raise ValueError('resolution outside resource budget')
            result=reconstruct_hull(load_views(a.views,a.resolution),a.resolution);export(a.out,result,a.prompt,{'mode':'maximum-volume depth hull','view_sha256':digest(a.views)},a.max_faces)
        elif a.cmd=='benchmark-controls':emit(a.out,benchmark_controls(load_model(a.checkpoint,settings),a.data,settings,a.limit))
        elif a.cmd=='benchmark-text':
            base=load_model(a.checkpoint,settings);expert=load_refiner(a.refiner,a.checkpoint,settings)
            if sum(p.numel() for m in (base,expert) for p in m.parameters())>settings.parameter_budget: raise ValueError('combined geometry parameter budget exceeded')
            emit(a.out,benchmark_text(base,expert,a.data,settings,steps=a.steps,iterations=a.iterations,seeds=a.seeds,limit=a.limit))
        elif a.cmd=='train-ranked':
            emit(a.out.with_suffix('.report.json'),train_ranked(a.checkpoint,a.data,a.out,settings,epochs=a.epochs,critic_epochs=a.critic_epochs,batch=a.batch,pairs=a.pairs,seed=a.seed))
        elif a.cmd=='train-expected':
            emit(a.out.with_suffix('.report.json'),train_expected(a.checkpoint,a.data,a.out,settings,epochs=a.epochs,batch=a.batch,seed=a.seed))
        elif a.cmd=='detail-data':detail_data(a.data,a.count,a.resolution,a.seed)
        elif a.cmd=='train-detail':
            emit(a.out.with_suffix('.report.json'),train_detail(a.data,a.out,settings,coarse=a.coarse,fine=a.fine,width=a.width,epochs=a.epochs,points=a.points,seed=a.seed))
        elif a.cmd=='detail':
            field=load_field(a.field);m=load_detail(a.checkpoint,settings);result=detail_field(m,field,a.prompt,a.resolution,settings,chunk=a.chunk)
            export(a.out,result,a.prompt,{'mode':'continuous-coordinate-detail','source_field_sha256':digest(a.field),'detail_checkpoint_sha256':digest(a.checkpoint),'resolution':a.resolution},a.max_faces)
        elif a.cmd=='query-detail':
            if a.out.exists():raise FileExistsError(a.out)
            if a.points.stat().st_size>512*1024**2:raise ValueError('points file exceeds I/O budget')
            coords=np.load(a.points,allow_pickle=False,mmap_mode='r');v=query_detail(load_detail(a.checkpoint,settings),load_field(a.field),a.prompt,coords,settings,chunk=a.chunk)
            import io
            b=io.BytesIO();np.save(b,v,allow_pickle=False);atomic_bytes(a.out,b.getvalue())
        elif a.cmd=='benchmark-ranked':
            from .evaluation_v11 import benchmark_ranked
            if (a.ranker is None)==(a.expected is None):raise ValueError('select one ranker or expected field checkpoint')
            base=load_model(a.checkpoint,settings);ranker=load_expected(a.expected,a.checkpoint,settings) if a.expected else load_ranked(a.ranker,a.checkpoint,settings);legacy=load_refiner(a.legacy,a.checkpoint,settings) if a.legacy else None
            if sum(p.numel() for m in (base,ranker) for p in m.parameters())>settings.parameter_budget:raise ValueError('combined geometry parameter budget exceeded')
            if a.out.exists(): raise FileExistsError(a.out)
            report=benchmark_ranked(base,ranker,a.data,settings,legacy=legacy,steps=a.steps,iterations=a.iterations,seeds=a.seeds,limit=a.limit,audit=a.audit)
            report.update(deterministic=torch.are_deterministic_algorithms_enabled(),base_sha256=digest(a.checkpoint),ranker_sha256=digest(a.expected or a.ranker),
                          legacy_sha256=digest(a.legacy) if a.legacy else None)
            emit(a.out,report)
        elif a.cmd=='benchmark-detail':
            from .evaluation_v11 import benchmark_detail
            emit(a.out,benchmark_detail(load_detail(a.checkpoint,settings),a.data,settings,checkpoint=a.checkpoint))
        elif a.cmd=='preview':
            from ..memory import MemoryManager
            if a.max_voxels*32>MemoryManager(settings.memory).report(torch.device('cpu'))['ram_available']:raise MemoryError('preview voxel budget exceeds available RAM')
            preview(load_field(a.field,a.max_voxels),a.prompt,a.out,width=a.width,height=a.height)
        return 0
    except (ValueError,RuntimeError,MemoryError,OSError,ImportError) as exc:
        print(f'GRE: {exc}',file=sys.stderr);return 2

if __name__=='__main__': raise SystemExit(main())
