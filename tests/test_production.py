import pytest
import torch

from genesis_lite.config import Settings
from genesis_lite.gguf_teacher import StrataTeacher
from genesis_lite.production import Timeline, mix_scenes
from genesis_lite.training import write_jsonl


def test_mixed_data_keeps_one_copy_and_rejects_leaks(tmp_path):
    row = dict(prompt='a', family='a', expected={}, world={}, split='train')
    val = dict(row,prompt='b', family='b', split='val')
    label = dict(row,teacher='t',verified='curated')
    source,labels = tmp_path/'source', tmp_path/'labels'
    write_jsonl(source,[row,val])
    write_jsonl(labels,[label])
    assert mix_scenes(source,labels)==[label,val]
    for bad in [dict(label,split='test'),dict(label,expected={'x':1}),
                dict(label,family='b'),dict(label,verified='structure_and_spatial_only')]:
        write_jsonl(labels,[bad])
        with pytest.raises(ValueError):
            mix_scenes(source,labels)


def test_timeline_gradients_reach_shared_layers():
    model=Timeline()
    for output in model(torch.ones(2,128),torch.tensor([[0.],[1.]])):
        grad,=torch.autograd.grad(output.sum(),model.trunk[0].weight,retain_graph=True)
        assert grad.abs().sum()>0


def test_strata_identity_and_format(monkeypatch):
    def request(self,route,payload=None):
        if route=='/v1/models':
            return {'data':[{'id':'q4'}]}
        assert payload['model']=='q4'
        assert payload['response_format']['json_schema']['schema']=={'type':'object'}
        return {'choices':[{'message':{'content':'{}'},'finish_reason':'stop'}]}
    monkeypatch.setattr(StrataTeacher,'_request',request)
    with pytest.raises(ValueError,match='advertise'):
        StrataTeacher('another',Settings(),8095)
    assert StrataTeacher('q4',Settings(),8095).structured([],{'type':'object'})=='{}'
