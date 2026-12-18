from __future__ import annotations
from pathlib import Path
import argparse,json,sys,importlib.util,sqlite3
import torch
from pydantic import TypeAdapter
from .config import Settings
from .memory import MemoryManager
from .world.contracts import World,Draft,Environment,Light,Keyframe,Definition,Part
from .world.registry import read_rules,DEFINITIONS
from .world.appearance import import_hdr
from .runtime import Runtime,physics_backend,render_backend
from .planning import Plan,ReferencePlanner
from .materials import NativeConfig,MaterialRecord
from .training import demo,train_native,load_native
from .io import atomic_bytes


def jread(path:Path)->dict:return json.loads(path.read_text(encoding='utf-8'))
def emit(data:dict,path:Path|None=None)->None:
    s=json.dumps(data,ensure_ascii=False,indent=2)
    if path:atomic_bytes(path,s.encode())
    else:print(s)


def parser()->argparse.ArgumentParser:
    p=argparse.ArgumentParser(prog='genesis-lite',description='GENESIS Lite v0.10.1 — geometry refinement and cinematic world')
    p.add_argument('--config',type=Path);sp=p.add_subparsers(dest='cmd',required=True)
    sp.add_parser('info');sp.add_parser('geometry',help='G2 geometry generation and refinement; run geometry --help')
    def add(name:str)->argparse.ArgumentParser:return sp.add_parser(name)
    a=add('demo-data');a.add_argument('--data',type=Path,required=True);a.add_argument('--count',type=int,default=32);a.add_argument('--size',type=int,default=64)
    a=add('train-native');a.add_argument('--data',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--epochs',type=int,default=5);a.add_argument('--batch',type=int,default=4);a.add_argument('--size',type=int,default=64);a.add_argument('--width',type=int,default=96);a.add_argument('--channels',type=int,default=32);a.add_argument('--latent',type=int,default=8);a.add_argument('--lr',type=float,default=.001);a.add_argument('--threads',type=int,default=2);a.add_argument('--objective',choices=['legacy','balanced'],default='balanced')
    a=add('make-semantic-data');a.add_argument('--out',type=Path,required=True);a.add_argument('--count',type=int,default=128)
    a=add('make-benchmark');a.add_argument('--out',type=Path,required=True);a.add_argument('--count',type=int,default=240)
    a=add('ambientcg-index');a.add_argument('--root',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--labels',type=Path,required=True);a.add_argument('--dielectric',action='append',default=[])
    a=add('make-rankings');a.add_argument('--data',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
    a=add('distill-scenes');a.add_argument('--gguf-port',type=int);a.add_argument('--strata-port',type=int);a.add_argument('--teacher',type=Path,required=True);a.add_argument('--data',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--offload',action='store_true');a.add_argument('--quant4',action='store_true')
    a=add('distill-emotion');a.add_argument('--gguf-port',type=int);a.add_argument('--strata-port',type=int);a.add_argument('--teacher',type=Path,required=True);a.add_argument('--data',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--offload',action='store_true');a.add_argument('--quant4',action='store_true')
    a=add('train-semantic');a.add_argument('--base',type=Path,required=True);a.add_argument('--data',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--epochs',type=int,default=2);a.add_argument('--lr',type=float,default=1e-4);a.add_argument('--accum',type=int,default=8);a.add_argument('--quant4',action='store_true')
    a=add('train-emotion');a.add_argument('--data',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--epochs',type=int,default=5);a.add_argument('--width',type=int,default=64)
    a=add('evaluate');a.add_argument('--data',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--student',type=Path);a.add_argument('--adapter',type=Path);a.add_argument('--reference-planner',action='store_true');a.add_argument('--teacher-baseline',action='store_true');a.add_argument('--nll',action='store_true');a.add_argument('--offload',action='store_true');a.add_argument('--quant4',action='store_true')
    a=add('quality-gate');a.add_argument('--candidate',type=Path,required=True);a.add_argument('--references',type=Path,nargs='+',required=True);a.add_argument('--teacher',type=Path,required=True);a.add_argument('--out',type=Path)
    a=add('eval-material');a.add_argument('--data',type=Path,required=True);a.add_argument('--checkpoint',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--split',choices=['val','test'],default='test');a.add_argument('--seeds',type=int,nargs='+',default=[42,43,44]);a.add_argument('--steps',type=int,default=20);a.add_argument('--integrator',choices=['euler','heun'],default='euler')
    a=add('import-hdri');a.add_argument('--source',type=Path,required=True);a.add_argument('--assets',type=Path,default=Path('workspace/assets'))
    a=add('import-mesh');a.add_argument('--source',type=Path,required=True);a.add_argument('--kind',required=True);a.add_argument('--out',type=Path,required=True)
    def world_args(a:argparse.ArgumentParser)->None:
        a.add_argument('--rules',type=Path,action='append',default=[]);a.add_argument('--world',type=Path);a.add_argument('--assets',type=Path,default=Path('workspace/assets'));a.add_argument('--student',type=Path);a.add_argument('--adapter',type=Path);a.add_argument('--native-checkpoint',type=Path);a.add_argument('--emotion-checkpoint',type=Path);a.add_argument('--bundle',type=Path);a.add_argument('--reference-planner',action='store_true');a.add_argument('--offload',action='store_true');a.add_argument('--quant4',action='store_true');a.add_argument('--physics',choices=['auto','mujoco','reference'],default='auto');a.add_argument('--renderer',choices=['auto','mitsuba','reference'],default='auto');a.add_argument('--variant',choices=['scalar_rgb','llvm_ad_rgb','cuda_ad_rgb'],default='scalar_rgb');a.add_argument('--environment',type=Path);a.add_argument('--lights',type=Path);a.add_argument('--motion',type=Path);a.add_argument('--width',type=int,default=640);a.add_argument('--height',type=int,default=360);a.add_argument('--save-world',type=Path);a.add_argument('--out',type=Path)
    for name in ('generate','instantiate','plan','render','frames','serve','material','event','ik','export-scene','populate'):
        a=add(name);world_args(a)
        if name=='generate':a.add_argument('--prompt',required=True);a.add_argument('--texture',action='store_true');a.add_argument('--seed',type=int,default=42)
        if name in ('plan','instantiate'):a.add_argument('--draft',type=Path,required=True)
        if name=='render':a.add_argument('--tick',type=int)
        if name=='frames':a.add_argument('--count',type=int,default=60);a.add_argument('--stride',type=int,default=1)
        if name=='serve':a.add_argument('--port',type=int,default=7860)
        if name=='material':a.add_argument('--object-id',required=True);a.add_argument('--part');a.add_argument('--seed',type=int,default=42);a.add_argument('--steps',type=int,default=20);a.add_argument('--force',action='store_true');a.add_argument('--manifest',type=Path);a.add_argument('--asset-id')
        if name=='event':a.add_argument('--object-id',required=True);a.add_argument('--event',required=True)
        if name=='ik':a.add_argument('--object-id',required=True);a.add_argument('--part',required=True);a.add_argument('--target',type=float,nargs=3,required=True);a.add_argument('--tolerance',type=float,default=.005)
        if name=='populate':a.add_argument('--style',choices=['forest','desert','studio'],required=True);a.add_argument('--count',type=int,default=12);a.add_argument('--seed',type=int,default=42)
    return p


def main(argv:list[str]|None=None)->int:
    args=list(sys.argv[1:] if argv is None else argv)
    if args and args[0]=='geometry':
        from .gre.cli import main as geometry_main
        return geometry_main(args[1:])
    p=parser();a=p.parse_args(args)
    try:
        s=Settings.model_validate(jread(a.config)) if a.config else Settings();cmd=a.cmd
        if cmd=='info':
            m=MemoryManager(s.memory);emit({'version':'0.10.1','torch':torch.__version__,'cuda':torch.cuda.is_available(),'cpu':m.report(torch.device('cpu')),'gpus':[m.report(torch.device(f'cuda:{i}')) for i in range(torch.cuda.device_count())],'optional':{x:importlib.util.find_spec(x) is not None for x in ('mujoco','mitsuba','transformers','accelerate','peft','lmformatenforcer','scipy','skimage','trimesh')},'settings':s.model_dump(mode='json')});return 0
        if cmd=='demo-data':demo(a.data,a.count,a.size);return 0
        if cmd=='train-native':train_native(a.data,a.out,s,NativeConfig(width=a.width,channels=a.channels,latent=a.latent,size=a.size,objective=a.objective),a.epochs,a.batch,a.lr,a.threads);return 0
        if cmd in ('make-semantic-data','make-benchmark','evaluate','quality-gate'):
            from .benchmark import fixtures,semantic_training,evaluate,gate
            if cmd=='make-semantic-data':semantic_training(a.out,a.count);return 0
            if cmd=='make-benchmark':fixtures(a.out,a.count);return 0
            if cmd=='quality-gate':
                result=gate(jread(a.candidate),[jread(x) for x in a.references],jread(a.teacher));emit(result,a.out);return 0 if result['status']=='pass' else 2
            if a.reference_planner==bool(a.student):raise ValueError('select exactly one planner mode')
            if a.reference_planner:
                if a.nll or a.teacher_baseline or a.adapter:raise ValueError('reference parser has no neural NLL/teacher weights')
                lm=ReferencePlanner();name='reference-command-grammar';count=None
            else:
                from .language import LanguageModel
                lm=LanguageModel(a.student,s,a.adapter,teacher=a.teacher_baseline,allow_offload=a.offload,quant4=a.quant4);name=str(a.student)+('+'+str(a.adapter) if a.adapter else '');count=lm.parameters
            result=evaluate(lm,a.data,s,model_id=name,parameters=count,score_nll=a.nll);emit(result,a.out);print(json.dumps(result['metrics']));return 0
        if cmd=='ambientcg-index':
            from .datasets import ambientcg_index
            emit(ambientcg_index(a.root,a.out,jread(a.labels),set(a.dielectric)));return 0
        if cmd=='make-rankings':
            from .datasets import rankings_from_scenes
            print(rankings_from_scenes(a.data,a.out,s.object_budget));return 0
        if cmd in ('distill-scenes','distill-emotion','train-semantic'):
            from .language import LanguageModel,distill,train_lora
            if cmd=='train-semantic':train_lora(a.data,a.base,a.out,s,a.epochs,a.lr,a.accum,a.quant4);return 0
            if a.strata_port is not None:
                if a.gguf_port is not None or a.quant4 or a.offload:
                    raise ValueError('choose a single local inference backend')
                from .gguf_teacher import StrataTeacher
                teacher = StrataTeacher(str(a.teacher),s,a.strata_port)
            elif a.gguf_port is not None:
                if a.offload or a.quant4:
                    raise ValueError('configure GGUF memory and quantization on llama-server')
                from .gguf_teacher import GGUFTeacher
                teacher = GGUFTeacher(a.teacher,s,a.gguf_port)
            else:
                teacher=LanguageModel(a.teacher,s,teacher=True,allow_offload=a.offload,quant4=a.quant4)
            try:
                if cmd=='distill-scenes':emit(distill(a.data,a.out,teacher,s))
                else:
                    from .emotion import distill_events
                    emit(distill_events(a.data,a.out,teacher))
            finally:teacher.close()
            return 0
        if cmd=='train-emotion':
            from .emotion import train_emotion
            emit(train_emotion(a.data,a.out,s,a.epochs,a.width));return 0
        if cmd=='eval-material':
            from .quality import evaluate_material
            emit(evaluate_material(a.data,a.checkpoint,s,a.split,seeds=tuple(a.seeds),steps=a.steps,integrator=a.integrator),a.out);return 0
        if cmd=='import-hdri':print(import_hdr(a.source,a.assets));return 0
        if cmd=='import-mesh':
            from .world.mesh import load_obj
            mesh=load_obj(a.source);import numpy as np
            v=np.asarray(mesh.vertices);lo,hi=v.min(0),v.max(0);half=np.maximum((hi-lo)/2,.001);center=(hi+lo)/2
            # Keep geometry in meters, use separate conservative collision proxy; production prefers authored proxies.
            rule=Definition(description=a.kind,parts=[Part(id='visual',primitive='mesh',half=(1,1,1),mesh=mesh,collision=False),Part(id='proxy',primitive='box',offset=tuple(center),half=tuple(half),visible=False)])
            atomic_bytes(a.out,DEFINITIONS.dump_json({a.kind:rule},indent=2));return 0
        if a.bundle:
            bundle=jread(a.bundle);allowed={'student','adapter','native_checkpoint','emotion_checkpoint'}
            if set(bundle)-allowed:raise ValueError('unknown bundle fields')
            for key,value in bundle.items():
                if getattr(a,key) is not None:raise ValueError('bundle and individual weight option conflict')
                setattr(a,key,(a.bundle.parent/value).resolve())
        if a.student and a.reference_planner:raise ValueError('choose only one planner')
        if a.adapter and not a.student:raise ValueError('adapter requires student base')
        planner=None
        if a.student:
            from .language import LanguageModel
            planner=LanguageModel(a.student,s,a.adapter,allow_offload=a.offload,quant4=a.quant4)
        elif a.reference_planner:planner=ReferencePlanner()
        from .emotion import load_emotion
        if a.world and a.world.suffix.lower() in ('.db','.sqlite','.sqlite3'):
            from .world.journal import read_journal
            raw=read_journal(a.world)
        else:raw=jread(a.world) if a.world else None
        ph=a.physics
        if ph=='auto' and raw and raw.get('version')==8:ph=raw['backend']
        rt=Runtime(a.assets,s,read_rules(a.rules),planner=planner,native=load_native(a.native_checkpoint) if a.native_checkpoint else None,emotion=load_emotion(a.emotion_checkpoint) if a.emotion_checkpoint else None,physics=physics_backend(ph,(raw or {}).get('backend_options')),renderer=render_backend(a.renderer,a.assets,s,a.variant))
        if raw:rt.load_data(raw)
        if raw and a.rules:
            w=rt.timeline.world.model_copy(deep=True);w.definitions={**w.definitions,**read_rules(a.rules)};rt.edit(w,'register')
        if cmd=='instantiate':rt.apply_draft(Draft.model_validate_json(a.draft.read_text(encoding='utf-8')))
        if cmd=='plan':rt.apply_plan(Plan.model_validate_json(a.draft.read_text(encoding='utf-8')))
        if cmd=='generate':
            rt.generate(a.prompt)
            if a.texture:
                for i,o in enumerate(rt.timeline.world.objects):rt.material(o.id,a.seed+i)
        if a.environment or a.lights or a.motion:
            w=rt.timeline.world.model_copy(deep=True)
            if a.environment:w.environment=Environment.model_validate_json(a.environment.read_text(encoding='utf-8'))
            if a.lights:w.lights=TypeAdapter(list[Light]).validate_json(a.lights.read_text(encoding='utf-8'))
            if a.motion:
                tracks=TypeAdapter(dict[str,list[Keyframe]]).validate_json(a.motion.read_text(encoding='utf-8'))
                for ident,track in tracks.items():o=rt.find(w,ident);o.motion=track;o.motion_start=rt.timeline.tick*w.dt
            rt.edit(w,'environment-motion')
        if cmd=='serve':
            import uvicorn
            from .api import create_app
            uvicorn.run(create_app(rt),host='127.0.0.1',port=a.port,workers=1);return 0
        if cmd=='material':
            record=None
            if a.manifest:
                from .training import jsonl
                matches=[MaterialRecord.model_validate(r) for r in jsonl(a.manifest) if r['asset_id']==a.asset_id]
                if len(matches)!=1:raise ValueError('unique material asset ID required')
                record=matches[0]
            print(rt.material(a.object_id,a.seed,a.steps,a.force,a.part,record,a.manifest.parent if a.manifest else None))
        if cmd=='event':print(rt.event(a.object_id,a.event).model_dump_json())
        if cmd=='ik':print(rt.ik(a.object_id,a.part,tuple(a.target),a.tolerance))
        if cmd=='populate':
            from .world.environment import populate
            if len(rt.timeline.world.objects)+a.count>s.object_budget:raise ValueError('object budget exceeded')
            rt.edit(populate(rt.timeline.world,a.style,a.seed,a.count),'populate')
        if cmd=='render' and a.tick is not None:rt.timeline.seek(a.tick)
        if cmd=='export-scene':
            from .world.pathtrace import export_scene
            if not a.out:raise ValueError('export-scene requires output directory')
            emit(export_scene(rt.timeline.world,a.assets,a.out),a.out/'scene.json')
        elif cmd=='frames':
            if not a.out or min(a.count,a.stride)<1:raise ValueError('positive frame count, stride and output directory required')
            a.out.mkdir(parents=True,exist_ok=True)
            for i in range(a.count):
                rt.render(a.width,a.height).save(a.out/f'{i:06}.png')
                if i+1<a.count:rt.timeline.step(a.stride)
        elif a.out:
            a.out.parent.mkdir(parents=True,exist_ok=True);rt.render(a.width,a.height).save(a.out)
        if a.save_world:rt.save(a.save_world)
        return 0
    except (ValueError,RuntimeError,OSError,ImportError,MemoryError,KeyError,FloatingPointError,sqlite3.Error) as exc:
        p.exit(1,f'GENESIS Lite error: {exc}\n')
    return 1

if __name__=='__main__':raise SystemExit(main())
