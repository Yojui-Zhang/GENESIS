from __future__ import annotations
import json,math
from pathlib import Path
import numpy as np
import pytest
import torch
from PIL import Image
from genesis_lite.cinema import Storyboard,Shot,CameraKey,MotionTrack,capture,read_capture,attach_motion,identity_hash,state_hash
from genesis_lite.cinema_render import render_capture,relight,make_renderer
from genesis_lite.cinema_cli import load_snapshot
from genesis_lite.shot_planning import ShotIntent,ShotPlan,compile_shots,neural_shots
from genesis_lite.detail import lathe,studio_catalog
from genesis_lite.config import Settings
from genesis_lite.schema import Camera,Material
from genesis_lite.world.contracts import World,Object,Light,Definition,Part,Joint,Motor,Keyframe,Environment
from genesis_lite.world.registry import builtin
from genesis_lite.world.geometry import ReferenceGeometry
from genesis_lite.world.articulated import ArticulatedPhysics
from genesis_lite.world.motion import sample_curve
from genesis_lite.world.render import ReferenceRenderer
from genesis_lite.world.pathtrace import mesh_arrays,write_obj
from genesis_lite.world.appearance import sample_map
from genesis_lite.world.shading import candidate_rays,mapped_normal
from genesis_lite.world.tonemap import filmic
from genesis_lite.world.timeline import Timeline,digest
from genesis_lite.materials import NativeConfig,NativeModel,normalize_maps,commit_maps
from genesis_lite.benchmark import compare_plan
from genesis_lite.planning import Plan,Group,compile_plan
from genesis_lite.semantic_v9 import corpus
from genesis_lite.language import check_splits

@pytest.fixture
def world()->World:
    d=Definition(description='kinetic arm',joints=[Joint(id='pivot',axis=(0,0,1),limits=(-1,1),stiffness=12,damping=5)],parts=[Part(id='base',primitive='box',half=(.25,.25,.15),offset=(0,0,.15),mass=10),Part(id='arm',joint='pivot',offset=(.3,0,.4),half=(.25,.05,.05),mass=.3)])
    return World(definitions={**builtin(),'robot':d},objects=[Object(id='robot',kind='robot',position=(0,0,0),mass=10,motors={'pivot':Motor()}),Object(id='orb',kind='sphere',position=(1.2,0,.5),dynamic=False)],environment=Environment(checker=False),camera=Camera(eye=(3,-4,2),target=(0,0,.4)))

@pytest.fixture
def story()->Storyboard:
    return Storyboard(stride_ticks=4,shots=[Shot(id='wide',start=0,end=24,cameras=[CameraKey(tick=0,eye=(3,-4,2),target=(0,0,.4))],subjects=['robot','orb']),Shot(id='close',start=24,end=48,track='robot',subjects=['robot'],cameras=[CameraKey(tick=0,eye=(1,-2,.8),target=(0,0,0)),CameraKey(tick=24,eye=(-1,-2,.8),target=(0,0,0))])],motions=[MotionTrack(actor='robot',loop=True,keys=[Keyframe(time=0,targets={'pivot':0}),Keyframe(time=.3,targets={'pivot':.7}),Keyframe(time=.6,targets={'pivot':0})])])


def test_curves_smooth_bounded_and_loop():
    assert sample_curve([0,1],[0,1],.25,'smooth')==.15625
    assert sample_curve([0,1],[0,1],.25,'linear')==.25
    assert sample_curve([0,1],[0,1],1.1,'smooth')==1
    assert sample_curve([0,1],[0,1],1e-5,'smooth')/1e-5 < .001
    with pytest.raises(ValueError,match='loop'):
        MotionTrack(actor='robot',loop=True,keys=[Keyframe(time=0,targets={'pivot':0}),Keyframe(time=1,targets={'pivot':1})])


def test_storyboard_constraints(world,story):
    with pytest.raises(ValueError,match='boundaries'):Storyboard(shots=story.shots,stride_ticks=5)
    bad=story.model_copy(deep=True);bad.motions[0].keys[1].targets={'pivot':2.}
    with pytest.raises(ValueError,match='joint target'):attach_motion(world,bad)
    assert world.objects[0].motion==[]


def test_capture_stride_and_camera_independent(world,story,tmp_path):
    s=Settings();a=capture(world,story,ArticulatedPhysics(curve='smooth'),s,tmp_path/'a.jsonl');other=story.model_copy(deep=True);other.stride_ticks=8;other.shots[0].cameras[0].eye=(-3,-4,2)
    b=capture(world,other,ArticulatedPhysics(curve='smooth'),s,tmp_path/'b.jsonl')
    rows={r['tick']:r['state_hash'] for r,_ in read_capture(tmp_path/'a.jsonl')}
    assert all(rows[r['tick']]==r['state_hash'] for r,_ in read_capture(tmp_path/'b.jsonl'))
    assert a['metrics']['final_state_hash']==b['metrics']['final_state_hash'] and a['metrics']['joint_limit_violations']==0
    assert a['metrics']['max_joint_step_rad']>0 and a['frames']==12 and b['frames']==6
    assert world.objects[0].motion==[]


def test_capture_tamper_rejected(world,story,tmp_path):
    p=tmp_path/'a.jsonl';capture(world,story,ArticulatedPhysics(),Settings(),p)
    rows=p.read_text().splitlines();r=json.loads(rows[0]);r['world']['objects'][0]['position']=[1,2,3];rows[0]=json.dumps(r);p.write_text('\n'.join(rows)+'\n')
    with pytest.raises(ValueError,match='integrity'):list(read_capture(p))


def test_snapshot_origin(world,tmp_path):
    t=Timeline(world,ArticulatedPhysics(),Settings());t.step(3);p=tmp_path/'world.json';p.write_text(json.dumps(t.dump()));w,tick=load_snapshot(p);assert tick==3 and w==t.world


def test_geometry_conditioned_shots(world):
    plan=ShotPlan(shots=[ShotIntent(id='wide',subjects=['robot','orb'],duration_ticks=12,size='wide',move='push'),ShotIntent(id='close',subjects=['robot'],duration_ticks=12,size='close',move='orbit',track='robot')]);story=compile_shots(plan,world)
    assert story.shots[1].start==12 and story.shots[0].cameras[1].tick==12
    class Fake:
        def structured(self,msgs,schema):
            assert 'aabb_m' in msgs[0]['content'] and 'robot' in schema['$defs']['ShotIntent']['properties']['subjects']['items']['enum']
            return plan.model_dump_json()
    assert neural_shots(Fake(),'show both then close',world)==plan
    with pytest.raises(ValueError,match='unknown shot'):compile_shots(ShotPlan(shots=[ShotIntent(id='s',subjects=['missing'],duration_ticks=12)]),world)


def test_lathe_detail_and_collision_proxy():
    m=lathe([(0,0),(.2,0),(.25,.2),(.2,.4),(.1,.4),(0,.1)],16);assert len(m.faces)==128 and len(m.uv)==len(m.vertices)
    v=np.asarray(m.vertices);f=np.asarray(m.faces);assert np.all(np.linalg.norm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]),axis=1)>1e-12)
    d=studio_catalog(16)['studio_vase'];assert len(d.parts[0].mesh.faces)>400 and not d.parts[0].collision and not d.parts[1].visible
    with pytest.raises(ValueError):lathe([(0,0),(.2,1)],100,max_faces=4)


def test_uv_match_ellipsoid_reference_export(tmp_path):
    w=World(definitions=builtin(),objects=[Object(id='a',kind='sphere',position=(0,0,0),dynamic=False)]);s=ReferenceGeometry().surfaces(w.objects[0],w.definitions['sphere'])[0]
    v,f,uv=mesh_arrays(s,16);i=int(np.argmin(np.linalg.norm(v-np.array([.5,0,0]),axis=1)));d=np.asarray([[-1.,0.,0.]])
    t,n,c=ReferenceRenderer.hit(s,np.array([2.,0.,0.]),d);assert t[0]==1.5 and np.allclose(c[0],uv[i],atol=1e-8)
    p=tmp_path/'sphere.obj';write_obj(p,s);assert '\nvn ' in p.read_text()


def test_normal_map_changes_render(tmp_path):
    w=World(definitions=builtin(),objects=[Object(id='a',kind='sphere',position=(0,0,.5),dynamic=False,material=Material(color=(.3,.4,.5),roughness=.3))],camera=Camera(eye=(1,-3,1.4),target=(0,0,.5)),lights=[Light(id='key',vector=(1,-2,3),intensity=3)])
    renderer=ReferenceRenderer(tmp_path,tone_map='filmic');a=np.asarray(renderer.render(w,48,32));maps=torch.ones(8,16,16)*.5;maps[:3]=torch.tensor([.3,.4,.5])[:,None,None];maps[3]=.3;maps[4]=0;maps[5]=.85;maps[6]=.5;maps[7]=.85
    mat=commit_maps(maps,tmp_path,w.objects[0].material);w.objects[0].material.normal_map=mat.normal_map
    b=np.asarray(renderer.render(w,48,32));assert np.abs(a.astype(float)-b.astype(float)).mean()>.2
    n=np.array([[0.,0.,1.]]);t=np.array([[1.,0.,0.]]);bt=np.array([[0.,1.,0.]])
    assert np.allclose(mapped_normal(n,t,bt,np.array([[.5,.5,1.]])),n)


def test_texture_bilinear_and_tonemap():
    a=np.array([[[0.,0.,0.],[1.,1.,1.]],[[0.,0.,0.],[1.,1.,1.]]]);assert np.allclose(sample_map(a,np.array([[.5,.5]])),.5)
    assert np.allclose(sample_map(a,np.array([[0.,.5]])),sample_map(a,np.array([[1.,.5]])))
    x=np.array([.1,1.,3.]);assert np.all(np.diff(filmic(x))>=0) and np.all(filmic(x,1.)>=filmic(x,0.))


def test_frozen_render_and_relight(world,story,tmp_path):
    p=tmp_path/'a.jsonl';s=Settings();capture(world,story,ArticulatedPhysics(),s,p);renderer=make_renderer('reference',tmp_path,s,'scalar_rgb',0)
    r=render_capture(p,tmp_path/'render',renderer,tmp_path,width=48,height=27,every=6)
    assert len(r['frames'])==2 and (tmp_path/'render/contact_sheet.png').is_file()
    _,w=next(read_capture(p));before=digest(w.model_dump(mode='json'));q=relight(w,{'neutral':w.lights,'dark':[Light(id='dark',intensity=.1)]},tmp_path/'relight',renderer,tmp_path,width=48,height=27)
    assert len({f['nonlight_hash'] for f in q['frames']})==1 and len({f['image_sha256'] for f in q['frames']})==2 and digest(w.model_dump(mode='json'))==before


def test_semantic_v9_independent_families(tmp_path):
    rows=[]
    for split in ('train','val','test'):
        p=tmp_path/(split+'.jsonl');corpus(p,24,split=split);r=[json.loads(s) for s in p.read_text().splitlines()];rows+=r
        assert len({x['category'] for x in r})==12
        for x in r:compile_plan(Plan.model_validate(x['expected']),World.model_validate(x['world']),2048)
    check_splits(rows);assert len({x['prompt'] for x in rows})==len(rows)


def test_relation_graph_not_only_counts():
    a=Group(kind='box',count=1);b=Group(kind='box',count=1,relation='right',anchor='g0');c=Group(kind='sphere',count=1,relation='above',anchor='g1');expected=Plan(groups=[a,b,c]);actual=Plan(groups=[a,b,c.model_copy(update={'anchor':'g0'})]);r=compare_plan(expected,actual);assert r['count_correct'] and not r['relations_correct'] and not r['exact']


def test_material_balanced_loss_and_heun():
    torch.set_num_threads(2);torch.manual_seed(4);m=NativeModel(NativeConfig(width=16,channels=8,latent=4,size=16));x=normalize_maps(torch.rand(2,8,16,16));x[:,4]=torch.tensor([0.,1.])[:,None,None];z=m.condition(['ceramic','metal'],torch.zeros(2,10));r,f=m.material.loss(x,z);(r+f).backward();assert torch.isfinite(r+f) and any(p.grad is not None for p in m.material.parameters())
    a=m.material.sample(z,16,4,42,4,'heun');b=m.material.sample(z,16,4,42,4,'heun');c=m.material.sample(z,16,4,42,4,'euler');assert torch.equal(a,b) and not torch.equal(a,c) and torch.isfinite(a).all()


def test_category_gate_catches_weak_group():
    from genesis_lite.benchmark import gate
    def report(n,score,sub):
        return {'benchmark_sha256':'abc','object_budget':300,'token_budget':8192,'output_tokens':2048,'parameters':n,'metrics':{'n':240,'exact':score},'answer_nll':.2+3*(n/1e8)**-.4,'nll_tokens':2400,'tokenizer_sha256':'tok','categories':{'zh':{'n':20,'exact':sub}}}
    refs=[report(n,.9,.9) for n in (100_000_000,600_000_000,1_700_000_000,4_000_000_000)]
    r=gate(report(700_000_000,.9,.55),refs,report(8_000_000_000,.9,.9));assert r['status']=='not_passed' and not r['category_checks']['zh']['pass']
