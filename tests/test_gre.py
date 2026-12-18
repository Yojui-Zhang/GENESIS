from pathlib import Path
import json
import numpy as np
import pytest
import torch
from genesis_lite.gre.field import signed_distance,mesh_from_field,topology,validate_field,save_field,load_field
from genesis_lite.gre.data import demo_data,ShapeDataset,synthetic_shape,digest,records_at
from genesis_lite.gre.model import GeometryConfig,GeometryExpert,text_features
from genesis_lite.gre.observe import observe,refine,score,DepthView,save_views,load_views
from genesis_lite.gre.integration import definition,export_definition,write_obj
from genesis_lite.gre.evaluation import metrics
from genesis_lite.gre.training import train,load_model,generate
from genesis_lite.gre.importer import Source,import_obj
from genesis_lite.config import Settings
from genesis_lite.schema import MemoryConfig
from genesis_lite.world.contracts import World,Object
from genesis_lite.gre.cli import main

@pytest.fixture
def fields():
    return synthetic_shape('torus',24,12),synthetic_shape('ellipsoid',24,13)

@pytest.fixture
def cpu(): return Settings(memory=MemoryConfig(device='cpu'))

def test_field_geometry(fields):
    a,b=fields; mesh=mesh_from_field(a); report=topology(mesh)
    assert report['faces']>100 and report['boundary_edges']==report['nonmanifold_edges']==0
    assert a[12,12,12]>0 and b[12,12,12]<0
    with pytest.raises(ValueError): mesh_from_field(np.ones_like(a))
    with pytest.raises(ValueError): mesh_from_field(a,max_faces=2)

def test_field_io(tmp_path,fields):
    p=tmp_path/'a.npy';save_field(p,fields[0]);assert np.array_equal(load_field(p),fields[0])
    with pytest.raises(ValueError):load_field(p,max_voxels=512)
    with pytest.raises(ValueError):validate_field(np.full((8,)*3,np.nan))

def test_latent_gradients():
    torch.manual_seed(2);m=GeometryExpert(GeometryConfig(resolution=16,channels=4,latent=2));x=torch.from_numpy(synthetic_shape('torus',16,42))[None,None]
    m.codec_loss(x).backward();assert m.encoder[0].weight.grad.abs().sum()>0
    m.zero_grad();m.flow_loss(x,text_features(['torus'],m.cfg.text_dim,torch.device('cpu'))).backward()
    assert m.flow_in.weight.grad.abs().sum()>0 and m.encoder[0].weight.grad is None

def test_sampling_budget_and_seed():
    m=GeometryExpert(GeometryConfig(resolution=16,channels=4,latent=2)).eval();a=m.sample('torus',4,42)
    assert np.array_equal(a,m.sample('torus',4,42)) and not np.array_equal(a,m.sample('torus',8,42))
    assert np.isfinite(a).all()
    with pytest.raises(ValueError):m.sample('torus',0,42)

def test_refinement_and_lock(fields):
    target,initial=fields;views=[observe(target,a,r) for a in (0,1) for r in (False,True)]
    lock=np.zeros_like(initial,dtype=bool);lock[0]=True; before=initial.copy()
    result,history=refine(initial,views,8,locked=lock)
    assert np.array_equal(initial,before) and np.array_equal(result[lock],initial[lock])
    assert history[-1]['loss']<history[0]['loss']
    assert all(a['loss']>=b['loss']-1e-9 for a,b in zip(history,history[1:]))
    assert len(history)>2
    assert metrics(result,target)['occupancy_iou']>metrics(initial,target)['occupancy_iou']

def test_reference_failures(fields):
    target,initial=fields;v=observe(target,0,False)
    with pytest.raises(ValueError):refine(initial,[v,v],2)
    with pytest.raises(ValueError):refine(initial,[v],2,locked=np.ones_like(initial,dtype=bool))
    with pytest.raises(ValueError):refine(initial,[DepthView(0,False,np.full((24,24),25))],2)

def test_observation_io(tmp_path,fields):
    p=tmp_path/'v.json';views=[observe(fields[0],a,r) for a in (0,1) for r in (False,True)];save_views(p,views,24)
    assert np.array_equal(load_views(p,24)[1].hit,views[1].hit)

def test_definition_is_static_and_versioned(tmp_path,fields):
    a,b=fields;kind,d=definition(a,'ring');kind2,_=definition(b,'ring');assert kind!=kind2
    assert not d.parts[0].collision and d.parts[0].mesh is not None
    w=World(definitions={kind:d},objects=[Object(id='a',kind=kind,dynamic=False)])
    assert len(w.objects)==1
    with pytest.raises(ValueError): World(definitions={kind:d},objects=[Object(id='a',kind=kind,dynamic=True)])
    p=tmp_path/'rules.json';export_definition(p,a,'ring');before=p.read_bytes()
    with pytest.raises(FileExistsError):export_definition(p,b,'other')
    assert p.read_bytes()==before

def test_mesh_teacher_ingest(tmp_path,fields):
    p=tmp_path/'teacher.obj';write_obj(p,mesh_from_field(fields[0]));root=tmp_path/'data'
    m=Source(id='example',prompt='ring',source='local test',license='project-generated',revision='1',family='ring',split='train')
    rec=import_obj(p,root,m,24);assert digest(root/rec.field)==rec.sha256
    assert len(ShapeDataset(root,'train',24))==1
    with pytest.raises(ValueError):import_obj(p,root,m,24)

def test_data_splits_and_provenance(tmp_path):
    demo_data(tmp_path,25,24,111);rows=records_at(tmp_path);assert {r.split for r in rows}=={'train','val','test'}
    assert len({r.sha256 for r in rows})==25
    r=rows[0];(tmp_path/r.field).write_bytes(b'corrupted')
    with pytest.raises(ValueError):ShapeDataset(tmp_path,'train',24)

def test_actual_training_checkpoint(tmp_path,cpu):
    root=tmp_path/'data';demo_data(root,25,16,101);p=tmp_path/'geometry.pt';torch.set_num_threads(2)
    report=train(root,p,GeometryConfig(resolution=16,channels=4,latent=2),cpu,codec_epochs=1,flow_epochs=1,batch=5)
    assert len(report['history'])==2 and p.exists()
    model=load_model(p,cpu);assert generate(model,'ring',4,42,cpu).shape==(16,)*3

def test_metrics_missing_shape(fields):
    result=metrics(np.ones_like(fields[0]),fields[0]);assert not result['valid'] and result['occupancy_iou']==0 and result['surface_fscore'] is None

def test_cli_refine_commit(tmp_path,fields):
    a,b=fields;initial=tmp_path/'initial.npy';save_field(initial,b);p=tmp_path/'views.json';save_views(p,[observe(a,0,False),observe(a,0,True)],24)
    out=tmp_path/'out';assert main(['refine','--field',str(initial),'--views',str(p),'--out',str(out),'--prompt','ring'])==0
    assert (out/'rules.json').exists() and (out/'mesh.obj').exists()
    assert main(['refine','--field',str(initial),'--views',str(p),'--out',str(out),'--prompt','ring'])==2

def test_learned_proposal_critic_gradients():
    from genesis_lite.gre.learned import ResidualExpert
    cfg=GeometryConfig(resolution=16,channels=4,latent=2);m=ResidualExpert(cfg);x=torch.from_numpy(synthetic_shape('ellipsoid',16,1))[None,None];y=torch.from_numpy(synthetic_shape('torus',16,2))[None,None]
    c=text_features(['ring'],cfg.text_dim,torch.device('cpu'));p,q=m.objective(x,y,c);p.backward();assert m.entry.weight.grad.abs().sum()>0 and m.critic_conv[0].weight.grad is None
    q.backward();assert m.critic_conv[0].weight.grad.abs().sum()>0

def test_learned_refinement_locks_and_rollback(fields,cpu):
    from genesis_lite.gre.learned import ResidualExpert,text_refine
    model=ResidualExpert(GeometryConfig(resolution=24,channels=4,latent=2));a=fields[0];lock=np.ones_like(a,dtype=bool)
    result,history=text_refine(model,a,'ring',4,cpu,locked=lock)
    assert np.array_equal(a,result) and not history[-1]['accepted']
    assert all(x['predicted_iou']<=y['predicted_iou']+1e-8 for x,y in zip(history,history[1:]))

def test_refiner_checkpoint_rejects_wrong_base(tmp_path,cpu):
    from genesis_lite.gre.learned import train_refiner,load_refiner
    root=tmp_path/'data';demo_data(root,25,16,222);base=tmp_path/'base.pt';ref=tmp_path/'ref.pt'
    train(root,base,GeometryConfig(resolution=16,channels=4,latent=2),cpu,codec_epochs=1,flow_epochs=1,batch=5)
    r=train_refiner(base,root,ref,cpu,epochs=1,batch=5,pairs=1);assert r['train_pairs']==30
    model=load_refiner(ref,base,cpu);assert model.cfg.resolution==16
    other=tmp_path/'other.pt';other.write_bytes(b'wrong')
    with pytest.raises(ValueError):load_refiner(ref,other,cpu)

def test_direct_hull_is_separate_control(fields):
    from genesis_lite.gre.observe import reconstruct_hull
    target=fields[0];views=[observe(target,a,r) for a in (0,1) for r in (False,True)]
    hull=reconstruct_hull(views,24);assert score(hull,views)['silhouette_iou']==1
    assert ((target<0)&~(hull<0)).sum()==0

def test_spatial_anchor_condition_and_gradient():
    cfg=GeometryConfig(resolution=16,channels=4,latent=2,conditioning='spatial_anchor');m=GeometryExpert(cfg)
    text=text_features(['ring','vase'],cfg.text_dim,torch.device('cpu'));a=m.anchor(text);assert a.shape==(2,2,4,4,4) and not torch.equal(a[0],a[1])
    y=torch.from_numpy(np.stack([synthetic_shape('torus',16,3),synthetic_shape('vase',16,4)]))[:,None]
    m.flow_loss(y,text).backward();assert m.anchor_net[0].weight.grad.abs().sum()>0
    assert not np.array_equal(m.sample('ring',4,42),m.sample('vase',4,42))
