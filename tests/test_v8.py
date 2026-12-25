from __future__ import annotations
from pathlib import Path
import json,copy,xml.etree.ElementTree as ET
import numpy as np
import pytest
import torch
from PIL import Image
from fastapi.testclient import TestClient
from genesis_lite.config import Settings
from genesis_lite.schema import Material
from genesis_lite.world.contracts import World,Definition,Part,Object,Draft,DraftObject,Emotion,Light,Motor
from genesis_lite.world.registry import builtin,instantiate
from genesis_lite.world.geometry import ReferenceGeometry,euler
from genesis_lite.world.articulated import ArticulatedPhysics,Kinematics
from genesis_lite.world.autonomy import AgentState,decide
from genesis_lite.world.timeline import Timeline,Event,digest,diff,apply,regions
from genesis_lite.planning import Plan,Group,ReferencePlanner,compile_plan,context,plan_schema,object_bounds,summary
from genesis_lite.materials import NativeConfig,NativeModel,MaterialRecord,normalize_maps,commit_maps,records,spatial_features
from genesis_lite.training import demo,train_native,load_native,write_jsonl
from genesis_lite.benchmark import fixtures,evaluate,gate,semantic_training,compare_plan
from genesis_lite.runtime import Runtime
from genesis_lite.world.pathtrace import export_scene,mesh_arrays,bsdf
from genesis_lite.world.mujoco_backend import compile_mjcf,quaternion,angles
from genesis_lite.world.appearance import import_hdr
from genesis_lite.world.mesh import Mesh
from genesis_lite.world.sdf import SDFNode
from genesis_lite.api import create_app
from genesis_lite.emotion import EmotionExpert,train_emotion,load_emotion
from genesis_lite.quality import evaluate_material
from genesis_lite.datasets import ambientcg_index,rankings_from_scenes
from genesis_lite.language import check_splits

@pytest.fixture
def settings()->Settings:
    torch.set_num_threads(2)
    return Settings(memory={'device':'cpu'},checkpoint_interval=5,tile_size=16,max_ticks=100,object_budget=300)

@pytest.fixture
def world()->World:
    return World(definitions={**builtin(),'tower':Definition(description='tall table',parts=[Part(id='body',primitive='box',half=(1.,1.,1.))]),'hex':Definition(description='six legged',joints=[{'id':f'leg{i}'} for i in range(6)],parts=[Part(id='body',half=(.6,.3,.2))])})

@pytest.fixture
def native_data(tmp_path,settings):
    root=tmp_path/'data';demo(root,8,16);p=tmp_path/'native.pt';train_native(root,p,settings,NativeConfig(width=16,channels=8,latent=4,size=16),1,2,threads=2);return root,p

@pytest.mark.parametrize('prompt,expected',[('create two red spheres and one blue box',{'sphere':2,'box':1}),('create 3 green boxes and 4 red spheres left of g0',{'box':3,'sphere':4}),('create 150 spheres',{'sphere':150}),('create 17 hex',{'hex':17})])
def test_reference_grammar_counts(world,prompt,expected):
    from collections import Counter
    p=ReferencePlanner().plan(prompt,world,300);w=compile_plan(p,world,300);assert Counter(o.kind for o in w.objects)==expected

@pytest.mark.parametrize('relation,axis,sign',[('left',0,-1),('right',0,1),('front',1,-1),('behind',1,1),('above',2,1)])
def test_spatial_constraints(world,relation,axis,sign):
    p=Plan(groups=[Group(kind='tower',count=1),Group(kind='sphere',count=2,relation=relation,anchor='g0')]);w=compile_plan(p,world,20);a=object_bounds(w.objects[0],w.definitions['tower'])
    for o in w.objects[1:]:
        b=object_bounds(o,w.definitions[o.kind]);assert b.low[axis]>a.high[axis] if sign>0 else b.high[axis]<a.low[axis]


def test_support_and_reject(world):
    p=Plan(groups=[Group(kind='tower',count=1,dynamic=False),Group(kind='sphere',count=1,relation='on',anchor='g0')]);w=compile_plan(p,world,20);a,b=[object_bounds(o,w.definitions[o.kind]) for o in w.objects];assert abs(a.high[2]-b.low[2])<1e-8
    with pytest.raises(ValueError):compile_plan(Plan(groups=[Group(kind='sphere',count=1),Group(kind='box',count=1,relation='on',anchor='g0')]),world,20)
    with pytest.raises(ValueError):compile_plan(Plan(groups=[Group(kind='tower',count=1),Group(kind='sphere',count=5,relation='on',anchor='g0')]),world,20)


def test_registry_geometry_no_fixed_topology(world):
    c=context(world);assert c['registry']['hex']['dof']==6 and c['registry']['tower']['aabb_m']==[[-1.,-1.,-1.],[1.,1.,1.]]
    assert 'hex' in plan_schema(world)['$defs']['Group']['properties']['kind']['enum']
    w=compile_plan(Plan(groups=[Group(kind='hex',count=17)]),world,20);assert all(len(o.motors)==6 for o in w.objects)


def test_invalid_grammar_budget_atomic(settings,world,tmp_path):
    r=Runtime(tmp_path,settings,world.definitions,planner=ReferencePlanner());r.generate('create 1 box');before=r.timeline.dump()
    for bad in ('create 1 unknown','create 301 sphere','ambiguous nonsense','create 1 sphere on g0'):
        with pytest.raises(ValueError):r.generate(bad)
        assert r.timeline.dump()==before


def test_append_existing(world):
    w=compile_plan(Plan(groups=[Group(kind='tower',count=1)]),world,20);ident=w.objects[0].id
    # An existing object may be a relation anchor while its ID and material remain unchanged.
    q=Plan(mode='append',groups=[Group(kind='sphere',count=2,relation='left',anchor=ident)]);v=compile_plan(q,w,20);assert v.objects[0]==w.objects[0] and len(v.objects)==3


def test_event_diff_and_region_index(world):
    a=compile_plan(Plan(groups=[Group(kind='box',count=1)]),world,20);b=a.model_copy(deep=True);b.objects[0].position=(21,0,.5);b.lights=[Light(id='fill',intensity=2)]
    p=diff(a,b,10);assert len(p['upsert'])==1 and p['regions']==['0,0,0','2,0,0'];assert apply(a,p)==b and regions(b,10)=={'2,0,0':['g0-0']}


def test_timeline_replay_branch_and_reload(world,settings):
    w=compile_plan(Plan(groups=[Group(kind='sphere',count=1)]),world,20);p=ArticulatedPhysics();t=Timeline(w,p,settings);t.step(5)
    edited=t.world.model_copy(deep=True);edited.objects[0].position=(3,0,2);t.edit(edited,'move');t.step(10);t.bookmark('future');old=t.world.model_dump();old_head=t.head
    t.seek(2);edited=t.world.model_copy(deep=True);edited.objects[0].position=(8,0,1);t.edit(edited,'branch');t.step(13);branch=t.world.model_dump();assert old_head in t.events and len(t.events)==2
    t.checkout('future',15);assert t.world.model_dump()==old;t.checkout('history-'+old_head[:12],15);assert t.world.model_dump()==old
    t.head=[x.id for x in t.events.values() if x.cause=='branch'][0];t.tick=0;t.world=t.initial.model_copy(deep=True);t.seek(15);assert t.world.model_dump()==branch
    dump=t.dump();loaded=Timeline.load(dump,ArticulatedPhysics(),settings);assert loaded.world==t.world and loaded.events.keys()==t.events.keys()


def test_event_tamper_rejected(world,settings):
    t=Timeline(world,ArticulatedPhysics(),settings);w=world.model_copy(deep=True);w.lights[0].intensity=2;t.edit(w);raw=t.dump();raw['events'][0]['patch']['globals']['lights'][0]['intensity']=99
    with pytest.raises(ValueError,match='event'):Timeline.load(raw,ArticulatedPhysics(),settings)


def test_event_patch_ownership():
    patch = {'globals': {'lights': [{'intensity': 2}]}}
    original = copy.deepcopy(patch)
    event = Event.make('parent', 7, patch, 'edit')
    assert Event(**event.data()) == event
    with pytest.raises(ValueError, match='invalid event ID'):
        Event(**{**event.data(), 'id': 'stale'})
    assert event.id == 'ec1103be4cccffb383fcc22a703f77b4610d2ac4b0bd3d4832b353d42f98facf'
    patch['globals']['lights'][0]['intensity'] = 9
    assert event.patch == original
    event.patch['globals']['lights'].clear()
    assert event.patch == original
    assert event.id == digest(dict(parent='parent', tick=7, patch=original, cause='edit'))


def test_event_export_and_reload_are_detached(world, settings):
    t = Timeline(world, ArticulatedPhysics(), settings)
    edited = world.model_copy(deep=True)
    edited.lights[0].intensity = 2
    t.edit(edited)
    raw = t.dump()
    expected = copy.deepcopy(raw)
    loaded = Timeline.load(raw, ArticulatedPhysics(), settings)
    raw['events'][0]['patch']['globals']['lights'].clear()
    assert t.dump() == expected
    assert loaded.dump() == expected
    loaded.path(loaded.head)[0].patch.clear()
    assert loaded.dump() == expected


def test_backend_options_export_is_detached(world, settings):
    backend = ArticulatedPhysics()
    t = Timeline(world, backend, settings)
    exported = t.dump()
    exported['backend_options']['substeps'] += 1
    with pytest.raises(ValueError, match='backend/options mismatch'):
        Timeline.load(exported, backend, settings)
    assert backend.options['substeps'] == backend.substeps


def test_event_memory_replay_without_cache(world, settings):
    w = compile_plan(Plan(groups=[Group(kind='sphere', count=1)]), world, 20)
    w.objects[0].agent = AgentState(memory=['prior'])
    t = Timeline(w, ArticulatedPhysics(), settings)
    w.objects[0].agent.remember('observed')
    t.edit(w)
    t.path(t.head)[0].patch['upsert']['g0-0']['agent']['memory'].append('invented')
    raw = t.dump()
    raw['keyframes'] = []
    loaded = Timeline.load(raw, ArticulatedPhysics(), settings)
    assert loaded.world.objects[0].agent.memory == ('prior', 'observed')


def test_tick_zero_keyframe_must_follow_its_own_events(world, settings):
    def history(value):
        t = Timeline(world, ArticulatedPhysics(), settings)
        edited = world.model_copy(deep=True)
        for intensity in (4, value):
            edited.lights[0].intensity = intensity
            t.edit(edited)
        raw = t.dump()
        assert Timeline.load(raw, ArticulatedPhysics(), settings).world == edited
        return raw, next(k for k in raw['keyframes'] if k['head'] == raw['head'])

    left, frame = history(2)
    _, other = history(3)
    frame['world'] = other['world']
    frame['hash'] = digest({k: frame[k] for k in ('head', 'tick', 'world')})
    with pytest.raises(ValueError, match='tick-zero keyframe'):
        Timeline.load(left, ArticulatedPhysics(), settings)


def test_no_full_edit_snapshot_each_tick(world,settings):
    t=Timeline(world,ArticulatedPhysics(),settings)
    for i in range(1,5):t.step(1);w=t.world.model_copy(deep=True);w.lights[0].intensity=float(i+1);t.edit(w)
    assert len(t.events)==4 and len(t.snapshots)==1;assert len(t.dump()['keyframes'])==2


def test_joint_ik(world):
    d=Definition(joints=[{'id':'hinge','axis':[0,0,1]}],parts=[Part(id='tip',joint='hinge',offset=(1,0,0))]);o=Object(id='arm',kind='arm',position=(0,0,1),motors={'hinge':Motor()});result,error=Kinematics().solve_ik(o,d,'tip',(np.cos(.5),np.sin(.5),1));assert error<.005 and abs(result.motors['hinge'].angle-.5)<.01


def test_reference_physics_contact(world,settings):
    w=compile_plan(Plan(groups=[Group(kind='sphere',count=1)]),world,20);p=ArticulatedPhysics();t=Timeline(w,p,settings);t.step(15);assert t.world.objects[0].position[2]>=.499 and sum(c.normal_impulse for c in p.contacts)>0


def test_mjcf_geometry_and_free_root(world):
    w=compile_plan(Plan(groups=[Group(kind='hex',count=1),Group(kind='tower',count=1,dynamic=False)]),world,20);xml,mp=compile_mjcf(w);root=ET.fromstring(xml)
    assert len(root.findall('.//freejoint'))==1 and len(root.findall('.//joint'))==6 and len(mp['g0-0']['joints'])==6
    assert root.find('option/flag').attrib['warmstart']=='disable';assert any(x.attrib['type']=='box' for x in root.findall('.//geom'))
    r=(.2,-.4,.6);assert np.allclose(euler(r),euler(angles(quaternion(r))))


def test_mjcf_reject_unsupported_collision():
    d=Definition(parts=[Part(id='sdf',primitive='sdf',sdf=SDFNode(operation='sphere'))]);w=World(definitions={'sdf':d},objects=[Object(id='a',kind='sdf')]);
    with pytest.raises(ValueError,match='proxy|proxies'):compile_mjcf(w)


def test_emotion_agent_closed_loop(world,settings,tmp_path):
    class FixedEmotion:
        def predict(self,event,prior,settings):return Emotion(fear=.9)
    r=Runtime(tmp_path,settings,world.definitions,planner=ReferencePlanner(),emotion=FixedEmotion());r.generate('create 1 sphere');w=r.timeline.world.model_copy(deep=True);w.objects[0].agent=AgentState(mode='seek',waypoints=[(10,0,0)],interval=.1);r.edit(w);r.event('g0-0','danger');r.timeline.step(2)
    a=r.timeline.world.objects[0].agent;assert a.intent=='avoid' and a.desired[0]<0 and a.memory==('danger',);assert r.timeline.world.objects[0].emotion.fear==.9
    a.energy=.05;assert decide(a,(0,0,0),5,Emotion())==(0,0,0) and a.intent=='rest'


def test_material_channels_and_color_space(tmp_path):
    root=tmp_path/'data';demo(root,8,16);r=records(root/'materials.jsonl','train')[0];a=r.load(root,16);assert a.shape==(8,16,16) and torch.allclose(torch.linalg.vector_norm(a[5:]*2-1,dim=0),torch.ones((16,16)),atol=1e-5)
    m=commit_maps(a,tmp_path/'assets',Material());assert all((tmp_path/'assets'/getattr(m,k)).is_file() for k in ('texture','roughness_map','metallic_map','normal_map'));assert m==commit_maps(a,tmp_path/'assets',Material())
    spec=bsdf(m,tmp_path/'assets');assert spec['type']=='normalmap' and spec['normalmap']['raw'] and not spec['bsdf']['base_color']['raw'] and spec['bsdf']['metallic']['raw']


def test_material_split_leak(tmp_path):
    root=tmp_path/'data';demo(root,8,16);p=root/'materials.jsonl';r=json.loads(p.read_text().splitlines()[0]);r['split']='test';p.write_text(p.read_text()+json.dumps(r)+'\n');
    with pytest.raises(ValueError,match='leaks'):records(p,'train')


def test_native_shared_gradient():
    torch.manual_seed(3);m=NativeModel(NativeConfig(width=16,channels=8,latent=4,size=16));geo=torch.zeros(2,10);maps=normalize_maps(torch.rand(2,8,16,16));z=m.condition(['red metal','blue stone'],geo);rec,flow=m.material.loss(maps,z);params=list(m.world.parameters());a=torch.autograd.grad(flow,params,retain_graph=True,allow_unused=True)
    rank=torch.nn.functional.cross_entropy(m.rank('metal',['metal','stone'],geo),torch.tensor([0]));b=torch.autograd.grad(rank,params,allow_unused=True)
    assert any(x is not None and y is not None and float(x.abs().sum())>0 and float(y.abs().sum())>0 for x,y in zip(a,b))


def test_native_training_commit_and_export(native_data,world,settings,tmp_path):
    root,p=native_data;m=load_native(p);r=Runtime(tmp_path/'assets',settings,world.definitions,planner=ReferencePlanner(),native=m);r.generate('create 1 sphere');k=r.material('g0-0',steps=3);before=r.timeline.world.model_dump();assert r.material('g0-0',seed=123,steps=3)==k and r.timeline.world.model_dump()==before
    a=r.render(64,48);assert a.size==(64,48);w=r.timeline.world.model_copy(deep=True);w.camera.eye=(3,4,2);r.edit(w);b=r.render(64,48);assert np.any(np.array(a)!=np.array(b)) and r.timeline.world.objects[0].material.texture==k
    ex=export_scene(r.timeline.world,r.assets,tmp_path/'export');assert len(ex['shapes'])==1 and ex['shapes'][0]['bsdf']['type']=='normalmap'
    v=evaluate_material(root,p,settings,'val');assert v['n']==2 and v['generated_range_valid'] and np.isfinite(v['reconstruction']['normal_angle_deg'])


def test_mesh_sdf_and_hdr(world,tmp_path):
    d=Definition(parts=[Part(id='ring',primitive='sdf',sdf=SDFNode(operation='torus'),collision=False),Part(id='proxy',primitive='box',visible=False)]);o=Object(id='a',kind='ring',dynamic=False);s=ReferenceGeometry().surfaces(o,d)[0];v,f,uv=mesh_arrays(s,24);assert len(v)>0 and len(f)>0 and uv is None
    np.save(tmp_path/'sky.npy',np.ones((8,16,3),np.float32));key=import_hdr(tmp_path/'sky.npy',tmp_path/'assets');assert (tmp_path/'assets'/key).is_file()


def test_mesh_skin_and_morph():
    mesh=Mesh(vertices=[(0,0,0),(1,0,0),(0,1,0)],faces=[(0,1,2)],uv=[(0,0),(1,0),(0,1)],morphs={'joy':[(0,0,0),(0,0,1),(0,0,0)]},skin=[{'__root__':1.},{'j':1.},{'__root__':1.}]);d=Definition(joints=[{'id':'j','axis':[0,0,1]}],parts=[Part(id='mesh',primitive='mesh',half=(1,1,1),mesh=mesh,collision=False),Part(id='proxy',visible=False)]);o=Object(id='a',kind='mesh',emotion=Emotion(joy=1.),motors={'j':Motor(angle=.5)});s=ReferenceGeometry().surfaces(o,d)[0];assert s.vertices[1,2]>o.position[2] and s.uv.shape==(3,2)


def test_ambientcg_index(tmp_path):
    d=tmp_path/'Wood001_1K';d.mkdir();a=np.full((16,16,3),127,np.uint8)
    for suffix in ('Color','Roughness','NormalGL'):Image.fromarray(a).save(d/f'Wood001_1K_{suffix}.png')
    result=ambientcg_index(tmp_path,tmp_path/'materials.jsonl',{d.name:'wood grain'},{d.name});assert result['accepted']==1
    rec=MaterialRecord.model_validate_json((tmp_path/'materials.jsonl').read_text());assert rec.metallic_constant==0 and rec.asset_id=='Wood001'


def test_data_splits_and_rankings(tmp_path):
    p=tmp_path/'train.jsonl';semantic_training(p,24);from genesis_lite.training import jsonl
    rows=jsonl(p);check_splits(rows);assert {x['split'] for x in rows}=={'train','val'};assert rankings_from_scenes(p,tmp_path/'rank.jsonl',100)==48
    with pytest.raises(ValueError):check_splits([{'family':'same','split':'train'},{'family':'same','split':'val'}])


def test_benchmark_no_fallback(tmp_path,settings):
    p=tmp_path/'bench.jsonl';fixtures(p,14);r=evaluate(ReferencePlanner(),p,settings,model_id='reference');assert r['categories']['controlled']['exact']==1 and r['categories']['natural']['exact']==0 and r['parameters'] is None
    assert compare_plan(Plan(groups=[Group(kind='box',count=2)]),Plan(groups=[Group(kind='box',count=1)]))['exact'] is False


def test_scaling_gate_requires_real_matched_protocol():
    def report(n,score,loss):return {'benchmark_sha256':'abc','object_budget':300,'token_budget':8192,'output_tokens':2048,'parameters':n,'metrics':{'n':240,'exact':score},'answer_nll':loss,'nll_tokens':2400,'tokenizer_sha256':'tok'}
    refs=[report(n,s,.2+3*(n/1e8)**-.4) for n,s in [(100_000_000,.8),(600_000_000,.9),(1_700_000_000,.92),(4_000_000_000,.95)]];c=report(700_000_000,.91,.2+3*7**-.4);t=report(8_000_000_000,.95,.6);g=gate(c,refs,t);assert g['status']=='pass' and g['loss_curve']['pass']
    c['benchmark_sha256']='bad'
    with pytest.raises(ValueError,match='protocol'):gate(c,refs,t)


def test_api_edit_branch_and_plan(world,settings,tmp_path):
    rt=Runtime(tmp_path,settings,world.definitions,planner=ReferencePlanner());c=TestClient(create_app(rt));assert c.get('/').status_code==200
    assert c.post('/generate',json={'prompt':'create 2 sphere'}).status_code==200
    assert c.post('/branch',json={'prompt':'save'}).status_code==200
    assert c.post('/generate',json={'prompt':'create 1 box'}).status_code==200
    res=c.post('/restore',json={'prompt':'save'});assert res.status_code==200 and len(res.json()['scene']['objects'])==2
    assert c.get('/render').status_code==200
    assert c.post('/generate',json={'prompt':'create 9999 box'}).status_code==400


def test_independent_emotion_training(tmp_path,settings):
    p=tmp_path/'emotion.pt';source=Path(__file__).resolve().parents[1]/'configs'/'emotion_train.example.jsonl';r=train_emotion(source,p,settings,1,16);m=load_emotion(p);assert np.isfinite(r['history'][0]['val']);e=m.predict('new event',Emotion(),settings);assert 0<=e.fear<=1


def test_real_mujoco_optional(world,settings):
    pytest.importorskip('mujoco');from genesis_lite.world.mujoco_backend import MujocoPhysics
    w=compile_plan(Plan(groups=[Group(kind='sphere',count=1)]),world,20);p=MujocoPhysics();t=Timeline(w,p,settings);t.step(10);assert np.isfinite(t.world.objects[0].position).all() and t.world.objects[0].position[2]>.45


def test_real_mitsuba_optional(world,tmp_path):
    pytest.importorskip('mitsuba');from genesis_lite.world.pathtrace import MitsubaRenderer
    w=compile_plan(Plan(groups=[Group(kind='sphere',count=1)]),world,20);r=MitsubaRenderer(tmp_path,spp=2);im=r.render(w,32,24);assert im.size==(32,24) and np.asarray(im).std()>0


def test_cuda_native_optional():
    if not torch.cuda.is_available():pytest.skip('CUDA unavailable')
    m=NativeModel(NativeConfig(width=16,channels=8,size=16)).cuda();z=m.condition(['test'],torch.zeros(1,10,device='cuda'));a=m.material.sample(z,16,2,42,m.cfg.latent);assert a.is_cuda and torch.isfinite(a).all()


def test_sqlite_append_only_journal(world,settings,tmp_path):
    import sqlite3
    from genesis_lite.world.journal import save_journal,read_journal
    t=Timeline(world,ArticulatedPhysics(),settings);p=tmp_path/'world.sqlite'
    w=world.model_copy(deep=True);w.lights[0].intensity=2;t.edit(w);save_journal(p,t)
    t.step(3);w=t.world.model_copy(deep=True);w.lights[0].intensity=3;t.edit(w);t.bookmark('b');save_journal(p,t)
    data=read_journal(p);assert len(data['events'])==2 and Timeline.load(data,ArticulatedPhysics(),settings).world==t.world
    t.seek(0);w=t.world.model_copy(deep=True);w.lights[0].intensity=4;t.edit(w);save_journal(p,t)
    data=read_journal(p);assert len(data['events'])==3;loaded=Timeline.load(data,ArticulatedPhysics(),settings);loaded.checkout('b',3);assert loaded.world.lights[0].intensity==3
    with sqlite3.connect(p) as db:assert db.execute('select count(*) from events').fetchone()[0]==3


def test_color_lock_and_color_condition():
    from genesis_lite.materials import lock_albedo_mean
    a=normalize_maps(torch.rand(1,8,16,16))[0];out=lock_albedo_mean(a,(.2,0.,.9));assert torch.allclose(out[:3].mean((1,2)),torch.tensor([.2,0.,.9]),atol=2e-4) and torch.equal(out[3:],a[3:])
    m=NativeModel(NativeConfig(width=16,channels=8,size=16));g=torch.zeros(1,10);assert not torch.equal(m.condition(['ceramic'],g,torch.tensor([[1.,0,0]])),m.condition(['ceramic'],g,torch.tensor([[0.,0,1.]])))


@pytest.mark.parametrize('field,value', [('memory', ['x', 'y', 'z']), ('memory_budget', 1)])
def test_agent_memory_rejected_update_preserves_state(field, value):
    agent = AgentState(memory=['a', 'b'], memory_budget=2)
    before = agent.model_dump_json()
    with pytest.raises(ValueError, match='memory count'):
        setattr(agent, field, value)
    assert agent.model_dump_json() == before


def test_agent_memory_load_failure_preserves_world(tmp_path, settings, world):
    with pytest.raises(ValueError, match='memory count'):
        AgentState(memory=['x'] * 33)
    runtime = Runtime(tmp_path, settings, world.definitions, planner=ReferencePlanner())
    runtime.generate('create 1 sphere')
    raw = runtime.timeline.world.model_dump(mode='json')
    raw['objects'][0]['agent'] = {'memory_budget': 1, 'memory': ['a', 'b']}
    before = runtime.timeline.dump()
    with pytest.raises(ValueError, match='memory count'):
        runtime.load_data(raw)
    assert runtime.timeline.dump() == before


def test_agent_memory_no_bypass_and_recent_window():
    agent = AgentState(mode='seek', waypoints=[(1, 0, 0)], memory=['a', 'b'], memory_budget=2)
    with pytest.raises(AttributeError):
        agent.memory.append('injected')
    decide(agent, (0., 0., 0.), 1., neighbors=[(.1, 0., 0.)])
    assert agent.model_dump(mode='json')['memory'] == ['b', 'nearby obstacle']
    agent.memory_budget = 3
    agent.memory = ['a', 'b', 'c']
    assert AgentState.model_validate_json(agent.model_dump_json()) == agent


@pytest.mark.parametrize('backend', ['articulated', 'mujoco'])
def test_positive_frame_cannot_restore_forgotten_memory(tmp_path, settings, world, backend):
    if backend == 'mujoco':
        pytest.importorskip('mujoco')
        from genesis_lite.world.mujoco_backend import MujocoPhysics
        physics = MujocoPhysics()
    else:
        physics = ArticulatedPhysics()
    runtime = Runtime(tmp_path, settings, world.definitions, planner=ReferencePlanner(), physics=physics)
    runtime.generate('create 1 sphere')
    t = runtime.timeline
    w = t.world.model_copy(deep=True)
    w.objects[0].agent = AgentState(memory_budget=1, memory=['forgotten'])
    t.edit(w)
    t.step(1)
    w = t.world.model_copy(deep=True)
    w.objects[0].agent.remember('current')
    t.edit(w)
    t.step(5)
    original = t.dump()
    raw = copy.deepcopy(original)
    raw['keyframes'].reverse()
    runtime.load_data(raw)
    assert runtime.timeline.dump() == original

    # A dormant periodic cache must not poison a later seek, even if the
    # current cursor still points to the correct, untouched final frame.
    frame = next(f for f in raw['keyframes'] if f['tick'] == 5)
    frame['world']['objects'][0]['agent']['memory'] = ['forgotten']
    frame['hash'] = digest({k: frame[k] for k in ('head', 'tick', 'world')})
    contacts = runtime.physics.contacts
    with pytest.raises(ValueError, match='keyframe diverges'):
        runtime.load_data(raw)
    assert runtime.timeline.dump() == original
    assert runtime.physics.contacts is contacts
    assert runtime.timeline.physics is runtime.physics
    assert runtime.timeline.seek(5).objects[0].agent.memory == ('current',)


def test_replay_limit_covers_all_branches(world, settings):
    class Counter:
        steps = 0
        def step(self, w, time):
            self.steps += 1
            return w

    t = Timeline(world, Counter(), settings)
    for intensity in (2, 3):
        t.seek(0)
        w = world.model_copy(deep=True)
        w.lights[0].intensity = intensity
        t.edit(w)
        t.step(5)
    raw = t.dump()
    backend = Counter()
    with pytest.raises(ValueError, match='replay budget'):
        Timeline.load(raw, backend, settings.model_copy(update={'max_ticks': 9}))
    assert backend.steps <= 9
    backend = Counter()
    loaded = Timeline.load(raw, backend, settings.model_copy(update={'max_ticks': 10}))
    assert backend.steps == 10
    assert loaded.world == t.world


def test_replay_limit_includes_cursor_after_last_frame(world, settings):
    t = Timeline(world, ArticulatedPhysics(), settings)
    t.step(7)
    raw = t.dump()
    raw['keyframes'] = [k for k in raw['keyframes'] if k['tick'] < 7]
    with pytest.raises(ValueError, match='replay budget'):
        Timeline.load(raw, ArticulatedPhysics(), settings.model_copy(update={'max_ticks': 6}))
    recovered = Timeline.load(raw, ArticulatedPhysics(), settings.model_copy(update={'max_ticks': 7}))
    assert recovered.tick == 7 and recovered.world == t.world


def test_distill_emotion_partition(tmp_path):
    from genesis_lite.emotion import distill_events
    from genesis_lite.training import jsonl

    class Teacher:
        path = 'fixture'
        def emotion(self, event, previous):
            calls.append(event)
            return previous

    calls = []
    source, out = tmp_path/'in.jsonl', tmp_path/'out.jsonl'
    rows = [dict(family=s, split=s, event=s, previous={}) for s in ('train','val','test')]
    write_jsonl(source, rows)
    with pytest.raises(ValueError, match='test split'):
        distill_events(source, out, Teacher())
    assert not calls and list(tmp_path.iterdir()) == [source]
    write_jsonl(source, rows[:2])
    assert distill_events(source, out, Teacher()) == {'accepted':2, 'rejected':0}
    assert calls == ['train','val'] == [r['event'] for r in jsonl(out)]


@pytest.mark.parametrize('existing', ['out.jsonl', 'out.rejected.jsonl'])
@pytest.mark.parametrize('kind', ['scene', 'emotion'])
def test_distill_protects_outputs(tmp_path, existing, kind):
    from genesis_lite.language import distill
    from genesis_lite.emotion import distill_events
    source, out = tmp_path/'in.jsonl', tmp_path/'out.jsonl'
    write_jsonl(source, [dict(family='practice',split='train')])
    (tmp_path/existing).write_bytes(b'original')
    with pytest.raises(FileExistsError):
        if kind == 'scene':
            distill(source, out, None, Settings())
        else:
            distill_events(source, out, None)
    assert (tmp_path/existing).read_bytes() == b'original'
    assert len(list(tmp_path.iterdir())) == 2


def test_distill_concurrent_publication(tmp_path):
    from genesis_lite.language import publish_distillation
    out = tmp_path/'out.jsonl'
    out.write_bytes(b'other run')
    with pytest.raises(FileExistsError):
        publish_distillation(out, [], [])
    assert out.read_bytes() == b'other run'
    assert list(tmp_path.iterdir()) == [out]
