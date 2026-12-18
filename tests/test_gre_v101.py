from pathlib import Path
import numpy as np
import pytest
import torch
from genesis_lite.config import Settings
from genesis_lite.schema import MemoryConfig
from genesis_lite.gre.data import synthetic_shape, demo_data, digest
from genesis_lite.gre.field import mesh_from_field, topology, save_field
from genesis_lite.gre.model import GeometryConfig, text_features
from genesis_lite.gre.ranking import RankedRefiner, quality_targets, utility, ranked_refine, train_ranked, load_ranked
from genesis_lite.gre.continuous import ContinuousDetail, query_detail, detail_field, query_grid, resize_field, detail_data, train_detail, load_detail
from genesis_lite.gre.training import train
from genesis_lite.gre.integration import definition, export_definition
from genesis_lite.world.contracts import World,Object
from genesis_lite.gre.cli import main

@pytest.fixture
def cpu():return Settings(memory=MemoryConfig(device='cpu'))


def test_quality_targets_distinguish_surface():
    a=torch.from_numpy(synthetic_shape('torus',16,4))[None,None]
    b=torch.from_numpy(synthetic_shape('ellipsoid',16,5))[None,None]
    assert quality_targets(a,a,.3).shape==(1,4)
    assert float(utility(quality_targets(a,a,.3)))>float(utility(quality_targets(b,a,.3)))
    assert torch.isfinite(quality_targets(b,a,.3)).all()


def test_ranked_refiner_independent_gradients():
    torch.set_num_threads(2);m=RankedRefiner(GeometryConfig(resolution=16,channels=4,latent=2));x=torch.from_numpy(synthetic_shape('torus',16,4))[None,None];c=text_features(['ring'],128,torch.device('cpu'))
    p,r=m.propose(x,c);r.mean().backward();assert m.prior.project[0].weight.grad is not None and m.critic_prior.project[0].weight.grad is None
    m.zero_grad();m.score(x,c).sum().backward();assert m.critic_prior.project[0].weight.grad is not None and m.prior.project[0].weight.grad is None
    assert m.candidates(x,c).shape==(1,7,1,16,16,16)


def test_ranker_lock_and_rollback(cpu):
    m=RankedRefiner(GeometryConfig(resolution=16,channels=4,latent=2));a=synthetic_shape('torus',16,5);before=a.copy();b,h=ranked_refine(m,a,'ring',3,cpu,locked=np.ones_like(a,dtype=bool))
    assert np.array_equal(a,before) and np.array_equal(a,b) and not h[-1]['accepted']
    m.margin=1;b,h=ranked_refine(m,a,'ring',3,cpu);assert np.array_equal(a,b) and not h[-1]['accepted']


def test_query_grid_axis_and_coarse_nodes(cpu):
    n=16;q=np.linspace(-1,1,n,dtype=np.float32);x,y,z=np.meshgrid(q,q,q,indexing='ij');a=(x+2*y+3*z).astype(np.float32);p=torch.tensor([[[.2,-.1,.3]]]);assert float(query_grid(torch.from_numpy(a)[None,None],p)[0,0])==pytest.approx(.9,abs=1e-6)
    a=synthetic_shape('torus',n,3);m=ContinuousDetail(n,16);coords=np.stack((x,y,z),-1).reshape(-1,3);v=query_detail(m,a,'ring',coords,cpu,chunk=193)
    np.testing.assert_allclose(v.reshape(a.shape),a,atol=2e-6)


def test_continuous_query_cross_lod_and_chunks(cpu):
    n=16;a=synthetic_shape('torus',n,3);m=ContinuousDetail(n,16).eval();q=np.array([[0.1,.3,.2],[.8,.1,0],[-.3,.2,-.1]],np.float32)
    v=query_detail(m,a,'ring',q,cpu,chunk=1);w=query_detail(m,a,'ring',q,cpu,chunk=3);np.testing.assert_allclose(v,w,atol=1e-6)
    a1=detail_field(m,a,'ring',21,cpu,chunk=211);a2=detail_field(m,a,'ring',41,cpu,chunk=319);np.testing.assert_allclose(a1,a2[::2,::2,::2],atol=2e-6)
    with pytest.raises(ValueError):query_detail(m,a,'ring',np.array([[2.,0.,0.]]),cpu)
    with pytest.raises(ValueError):detail_field(m,a,'ring',8,cpu)


def test_new_object_after_training_without_checkpoint_change(tmp_path,cpu):
    torch.set_num_threads(2);data=tmp_path/'data';demo_data(data,25,16,21);base=tmp_path/'base.pt';rank=tmp_path/'rank.pt'
    train(data,base,GeometryConfig(resolution=16,channels=4,latent=2),cpu,codec_epochs=1,flow_epochs=1,batch=5)
    r=train_ranked(base,data,rank,cpu,epochs=1,critic_epochs=1,batch=5,pairs=1);assert len(r['history'])==2
    m=load_ranked(rank,base,cpu);assert m.cfg.resolution==16
    h=(digest(base),digest(rank));q=np.linspace(-1,1,16);x,y,z=np.meshgrid(q,q,q,indexing='ij');a=np.minimum.reduce([np.maximum(np.hypot(x,y)-.18,abs(z)-.68),np.maximum(np.hypot(y,z)-.18,abs(x)-.68),np.maximum(np.hypot(x,z)-.18,abs(y)-.68)]).astype(np.float32);k,d=definition(a,'novel three-axis cross artifact after training');w=World(definitions={k:d},objects=[Object(id='new',kind=k,dynamic=False)]);assert len(w.objects)==1 and not d.parts[0].collision
    assert (digest(base),digest(rank))==h
    other=tmp_path/'other.pt';other.write_bytes(b'wrong')
    with pytest.raises(ValueError):load_ranked(rank,other,cpu)


def test_detail_training_and_cli(tmp_path,cpu):
    torch.set_num_threads(2);root=tmp_path/'data';detail_data(root,25,32,801);ck=tmp_path/'detail.pt';r=train_detail(root,ck,cpu,coarse=16,fine=32,width=16,epochs=1,points=256);assert len(r['history'])==1
    m=load_detail(ck,cpu);a=synthetic_shape('torus',16,3);f=tmp_path/'coarse.npy';save_field(f,a)
    out=tmp_path/'detail';assert main(['detail','--field',str(f),'--checkpoint',str(ck),'--out',str(out),'--prompt','ring','--resolution','32'])==0
    assert (out/'rules.json').exists() and (out/'mesh.obj').exists()
    assert m.coarse==16


def test_expected_field_independent_and_cli(tmp_path,cpu):
    from genesis_lite.gre.expected import ExpectedFieldRefiner,train_expected,load_expected
    torch.set_num_threads(2);data=tmp_path/'data';demo_data(data,25,16,33);base=tmp_path/'base.pt';ck=tmp_path/'expected.pt'
    train(data,base,GeometryConfig(resolution=16,channels=4,latent=2),cpu,codec_epochs=1,flow_epochs=1,batch=5)
    r=train_expected(base,data,ck,cpu,epochs=1,batch=5);assert len(r['validation_calibration'])==4
    m=load_expected(ck,base,cpu);x=torch.from_numpy(synthetic_shape('torus',16,12))[None,None];c=text_features(['ring'],128,torch.device('cpu'))
    assert m.candidates(x,c).shape==(1,4,1,16,16,16) and m.score(x,c).shape==(1,4)
    a=x[0,0].numpy();b,h=ranked_refine(m,a,'ring',2,cpu,locked=np.ones_like(a,dtype=bool));assert np.array_equal(a,b) and not h[-1]['accepted']


def test_candidate_audit_is_observational(cpu):
    from genesis_lite.gre.expected import ExpectedFieldRefiner
    torch.manual_seed(17)
    m = ExpectedFieldRefiner(GeometryConfig(resolution=16, channels=4, latent=2)).eval()
    x = synthetic_shape('torus',16,3)
    m.margin = 1.
    ref, baseline = ranked_refine(m, x, "ring", 2, cpu)
    calls = []
    handle = m.critic_prior.register_forward_hook(lambda *_: calls.append(1))
    fields = {}
    out, history = ranked_refine(m, x, "ring", 2, cpu, audit=fields)
    handle.remove()
    assert calls == [1] and fields
    assert np.array_equal(ref,out) and np.array_equal(out,x)
    assert history[-1]["selected"] is None
    assert history[-1]["candidates"] == baseline[-1]["candidates"]
    assert all(not np.shares_memory(v,x) for v in fields.values())


def test_distill_rejects_test_data_before_teacher(tmp_path):
    from genesis_lite.language import distill
    from genesis_lite.training import write_jsonl
    path = tmp_path / "rows.jsonl"
    write_jsonl(path, [dict(family="hidden", split="test")])
    with pytest.raises(ValueError, match="test split"):
        distill(path, tmp_path/"out.jsonl", None, Settings())


@pytest.mark.parametrize("size", [4, 6, 24])
def test_deterministic_prior_value_and_gradient(size):
    from genesis_lite.gre.model import resize_prior
    x = torch.randn(2, 3, 4, 4, 4, requires_grad=True, dtype=torch.double)
    y = torch.nn.functional.interpolate(x, size=(size,)*3, mode="trilinear", align_corners=True)
    previous = torch.are_deterministic_algorithms_enabled()
    try:
        torch.use_deterministic_algorithms(True)
        out = resize_prior(x, size)
        torch.testing.assert_close(out, y)
        grad = torch.randn_like(y)
        torch.testing.assert_close(torch.autograd.grad(out,x,grad)[0], torch.autograd.grad(y,x,grad)[0])
    finally:
        torch.use_deterministic_algorithms(previous)


def test_teacher_contract_and_color_rejection():
    from genesis_lite.language import LanguageModel
    from genesis_lite.world.registry import builtin
    teacher = LanguageModel.__new__(LanguageModel)
    teacher.teacher = True
    def response(msgs, schema):
        assert "normalized RGB" in msgs[0]["content"]
        return '{"mode":"replace","groups":[{"kind":"sphere","count":1,"anchor":null,"relation":"independent","material":"metal","dynamic":false,"color":[0,0,255],"scale":[1,1,1]}]}'
    teacher.structured = response
    with pytest.raises(ValueError, match="color"):
        teacher.plan("blue sphere", World(definitions=builtin()), 10)


def test_detail_moves_only_current_surface_and_keeps_locks(cpu):
    from genesis_lite.gre.expected import ExpectedFieldRefiner
    cfg = GeometryConfig(resolution=16, channels=4, latent=2)
    model = ExpectedFieldRefiner(cfg)
    model.enable_detail()
    x = torch.from_numpy(synthetic_shape('torus',16,12))[None,None]
    c = text_features(['ring'],128,torch.device('cpu'))
    with torch.no_grad():
        edits = model.local_candidates(x,c)
        assert torch.equal(edits[:,0], x)
        assert torch.equal(edits[...,0,0,0], x[...,0,0,0][:,None].expand(-1,4,-1))
        assert (edits[:,2]-x).abs().max() <= 2/15 + 1e-6
        assert not torch.equal(edits[:,2], x)
        assert model.detail[2].weight.data_ptr() != model.detail_critic[2].weight.data_ptr()


def test_gguf_teacher_checks_identity_and_truncation(tmp_path,monkeypatch):
    from genesis_lite.gguf_teacher import GGUFTeacher
    path = tmp_path / 'teacher.gguf'
    path.touch()
    def request(self, route, payload=None):
        if route == '/props':
            return dict(model_path=str(path))
        assert payload['json_schema'] == {'type':'object'}
        assert not payload['chat_template_kwargs']['enable_thinking']
        return dict(choices=[dict(finish_reason='length')])
    monkeypatch.setattr(GGUFTeacher,'_request',request)
    other = tmp_path / 'other.gguf'
    other.touch()
    with pytest.raises(ValueError, match='differs'):
        GGUFTeacher(other,Settings(),8080)
    teacher = GGUFTeacher(path,Settings(),8080)
    with pytest.raises(ValueError, match='incomplete'):
        teacher.structured([],{'type':'object'})


def test_relation_schema_does_not_mutate_student_grammar():
    from genesis_lite.gguf_teacher import relation_schema
    from genesis_lite.planning import plan_schema
    from genesis_lite.world.registry import builtin
    original = plan_schema(World(definitions=builtin()))
    separate, related = relation_schema(original)['$defs']['Group']['anyOf']
    assert separate['properties']['anchor'] == {'type':'null'}
    assert 'independent' not in related['properties']['relation']['enum']
    assert 'independent' in original['$defs']['Group']['properties']['relation']['enum']
    assert related['properties']['anchor']['type'] == 'string'


def test_second_round_advances_interface_without_unlocking(cpu):
    from genesis_lite.gre.expected import ExpectedFieldRefiner

    class FixedField(torch.nn.Module):
        def __init__(self, value):
            super().__init__()
            self.register_buffer('value',value[None,None])

        def forward(self, c):
            return self.value

    axis = torch.linspace(-1,1,16)
    radius = torch.stack(torch.meshgrid(axis,axis,axis,indexing='ij')).norm(dim=0)
    initial = (radius-.28).clamp(-.3,.3).numpy()
    coarse = (radius-.39).clamp(-.3,.3)
    detail = (radius-.55).clamp(-.3,.3) - coarse
    model = ExpectedFieldRefiner(GeometryConfig(resolution=16,channels=4,latent=2))
    model.prior, model.critic_prior = FixedField(coarse), FixedField(coarse)
    model.detail, model.detail_critic = FixedField(detail), FixedField(detail)
    lock = np.zeros_like(initial,dtype=bool)
    lock[:6] = True
    first,_ = ranked_refine(model, initial, 'sphere', 1, cpu, locked=lock)
    second,trace = ranked_refine(model, initial, 'sphere', 2, cpu, locked=lock)
    assert len(trace) == 3 and trace[2]['accepted']
    assert trace[2]['utility'] > trace[1]['utility']
    assert (second<0).sum() > (first<0).sum()
    np.testing.assert_array_equal(second[lock],initial[lock])
