"""Training-side export. The installed runtime never imports Python."""
import argparse
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import torch
from torch import nn
from genesis_lite.training import load_native
from genesis_lite.production import Timeline

from genesis_lite.config import Settings
from genesis_lite.gre.data import digest
from genesis_lite.gre.expected import load_expected
from genesis_lite.gre.training import load_model


class Conditions(nn.Module):
    def __init__(self, base, refiner):
        super().__init__()
        self.base, self.refiner = base, refiner

    def forward(self, c):
        coarse = self.refiner.prior(c)
        return self.base.anchor(c), coarse, coarse + self.refiner.detail(c), self.refiner.target(c)


class Velocity(nn.Module):
    def __init__(self, base):
        super().__init__()
        self.base = base

    def forward(self, z, t, c, anchor):
        return self.base.velocity(z, t, c, anchor)


class Decode(nn.Module):
    def __init__(self, base):
        super().__init__()
        self.base = base

    def forward(self, z):
        return self.base.decode(z)


class Appearance(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, tokens, geometry, rgb, noise):
        text = tokens.long()
        condition = self.model.world(text,geometry,rgb)
        latent = noise
        for i in range(8):
            time = noise.new_full((1,),i/8)
            latent = latent + self.model.material.velocity(latent,time,condition)/8
        return self.model.material.decode(latent)


def export_onnx(root: Path,name: str,model: nn.Module,inputs: dict,outputs: list[str]) -> None:
    torch.onnx.export(model.eval(), tuple(inputs.values()), root/(name+'.onnx'),
                      input_names=list(inputs), output_names=outputs, opset_version=17,
                      dynamo=False)


def export_shared(root: Path,staging: Path,bundle: dict,production: Path) -> dict:
    timeline = Timeline()
    timeline.load_state_dict(bundle['timeline']['state'])
    export_onnx(root,'timeline',timeline,dict(text=torch.zeros(1,128),phase=torch.zeros(1,1)),['motion','camera'])
    material = load_native(staging/'material.pt')
    m = material.cfg
    inputs = dict(tokens=torch.ones(1,128),geometry=torch.zeros(1,10),
                  rgb=torch.zeros(1,3),noise=torch.zeros(1,m.latent,m.size//4,m.size//4))
    export_onnx(root,'appearance',Appearance(material),inputs,['maps'])
    return dict(production_sha256=digest(production),material=m.model_dump(),appearance_steps=8)


class FormDecoder(nn.Module):
    def __init__(self,codec: nn.Module,flow: dict,scale: float):
        super().__init__()
        self.codec=codec
        self.scale=scale
        self.register_buffer('mean',flow['mean'])
        self.register_buffer('std',flow['std'])

    def forward(self,z):
        return self.codec.decode(self.mean+self.std*z).clamp(-self.scale,self.scale)


def export_forms(out: Path,production: Path,bundle: dict,staging: Path) -> None:
    from genesis_lite.gre.layers.forms import LATENT,SCALE,SIDE,TEXT,FormFlow,load_codec
    from genesis_lite.gre.layers import global_forms as gf
    from pack_forms import validate
    from train_feedback import export as feedback_graph
    from train_layers import export as cell_graph
    state=validate(bundle)
    for key,data in bundle['experts'].items():
        if key in ('material','codec'):
            (staging/(key+'.pt')).write_bytes(data)
        elif key in ('cell','feedback'):
            (staging/key).mkdir()
            (staging/key/'best.pt').write_bytes(data)
    cell_graph(staging/'cell',state['cell']['config'])
    feedback_graph(staging/'feedback',staging/'cell',state['feedback']['config'])
    flow=state['flow']
    if flow['format']==gf.GLOBAL_FLOW:
        velocity=gf.ShapeFlow(flow['width'])
        codec=gf.load_shape_codec(staging/'codec.pt')
        scale,side,latent=gf.BAND,gf.SIDE,gf.DIM
        z=torch.zeros(1,latent)
    else:
        velocity=FormFlow.from_checkpoint(flow)
        if flow['format']==gf.PATCH_FLOW:
            codec=gf.load_shape_codec(staging/'codec.pt')
            scale,side,latent=gf.BAND,gf.SIDE,LATENT
        else:
            codec=load_codec(staging/'codec.pt')
            scale,side,latent=SCALE,SIDE,LATENT
        z=torch.zeros(1,latent,8,8,8)
    velocity.load_state_dict(flow['state'])
    decoder=FormDecoder(codec,flow,scale)
    out.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=out.parent) as scratch:
        root=Path(scratch)
        extra=export_shared(root,staging,bundle,production)
        export_onnx(root,'velocity',velocity,dict(z=z,t=torch.zeros(1),c=torch.zeros(1,TEXT)),['v'])
        export_onnx(root,'decode',decoder,dict(z=z),['field'])
        cells=copy_cells(staging/'feedback',root)
        cfg=dict(resolution=side,text_dim=TEXT,latent=latent,truncation=scale)
        manifest=dict(**extra,version=2,field_generator=flow['format'],cell_detail=cells,config=cfg,
                      source=bundle['digests'],flow_config=flow['config'],shared_training=False,
                      files={p.name:digest(p) for p in root.glob('*.onnx')})
        (root/'manifest.json').write_text(json.dumps(manifest,indent=2))
        root.rename(out)


def copy_cells(src: Path,root: Path) -> dict:
    cells = json.loads((src/'manifest.json').read_text())
    if cells['format'] != 'cell-distance-v1' or cells['factor'] != 6 or cells['side'] != 24:
        raise ValueError("unsupported cell model")
    names = ['cells.onnx']
    if cells.get('feedback') == 'cell-feedback-v1':
        names.append('feedback.onnx')
    for name in names:
        shutil.copyfile(src/name,root/name)
        if digest(root/name) != cells['files'][name]:
            raise ValueError("cell model hash mismatch")
    cells['files'] = {k:cells['files'][k] for k in names}
    return cells


def main():
    parser = argparse.ArgumentParser()
    for name in ('checkpoint','expected','production','surface-detail','cell-detail','restorer','out'):
        parser.add_argument('--'+name, type=Path, required=name=='out')
    a = parser.parse_args()
    if a.restorer and not a.cell_detail:
        parser.error('--restorer requires --cell-detail')
    if a.out.exists():
        raise FileExistsError(a.out)
    torch.set_num_threads(2)
    scratch = TemporaryDirectory()
    if a.production:
        if a.checkpoint or a.expected:
            parser.error('use either production or a geometry pair')
        bundle = torch.load(a.production,map_location='cpu',weights_only=True)
        if bundle['version']==2:
            if a.surface_detail or a.cell_detail or a.restorer:
                parser.error('version 2 already contains its geometry experts')
            export_forms(a.out,a.production,bundle,Path(scratch.name))
            return
        if bundle['version'] != 1:
            raise ValueError('unsupported production version')
        staging = Path(scratch.name)
        for key in ('base','expected','material'):
            (staging/(key+'.pt')).write_bytes(bundle[key])
        a.checkpoint, a.expected = staging/'base.pt', staging/'expected.pt'
    elif not (a.checkpoint and a.expected):
        parser.error('supply --production or both --checkpoint and --expected')
    base = load_model(a.checkpoint, Settings())
    ref = load_expected(a.expected, a.checkpoint, Settings())
    cfg = base.cfg
    if cfg != ref.cfg or base.anchor_net is None or ref.detail is None:
        raise ValueError('requires matching spatial_anchor and v4 expected checkpoints')
    c = torch.zeros(1,cfg.text_dim)
    z = torch.zeros(1,cfg.latent,*([cfg.resolution//4]*3))
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=a.out.parent) as tmp:
        root = Path(tmp)
        export_onnx(root,'conditions', Conditions(base,ref), dict(c=c), ['anchor','coarse','fine','critic'])
        export_onnx(root,'velocity', Velocity(base), dict(z=z,t=torch.zeros(1),c=c,anchor=z.clone()), ['v'])
        export_onnx(root,'decode', Decode(base), dict(z=z), ['field'])
        extra = {}
        if a.production:
            extra=export_shared(root,staging,bundle,a.production)
        if a.surface_detail:
            from genesis_lite.gre.surface_detail import load_detail
            if cfg.resolution != 24:
                raise ValueError("surface detail requires a 24³ base")
            export_onnx(root,'surface', load_detail(a.surface_detail),
                   dict(coarse=torch.zeros(1,1,24,24,24)), ['fine'])
            extra.update(surface_sha256=digest(a.surface_detail), surface_resolution=70)
        if a.cell_detail:
            if a.surface_detail or cfg.resolution != 24:
                raise ValueError("cell detail requires a 24³ base without another detail model")
            cells=copy_cells(a.cell_detail,root)
            extra.update(cell_detail=cells)
        if a.restorer:
            restore = json.loads((a.restorer/'manifest.json').read_text())
            if restore['format']!='occupancy-distance-v1' or restore['side']!=24:
                raise ValueError('unsupported restorer')
            path=root/'restore.onnx'
            shutil.copyfile(a.restorer/path.name,path)
            if digest(path)!=restore['files'][path.name]:
                raise ValueError('restorer hash mismatch')
            restore['files']={path.name:restore['files'][path.name]}
            extra.update(distance_restore=restore)
        manifest = dict(**extra,version=1, config=cfg.model_dump(), margin=ref.margin,
                        base_sha256=digest(a.checkpoint), expected_sha256=digest(a.expected),
                        files={p.name:digest(p) for p in root.glob('*.onnx')})
        (root/'manifest.json').write_text(json.dumps(manifest,indent=2))
        root.rename(a.out)


if __name__ == '__main__':
    main()
