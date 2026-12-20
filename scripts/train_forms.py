"""Train a metric field codec or its text-conditioned flow. No inference data lookups."""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import random
import time

import torch
from torch import nn
from torch.nn import functional as F

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import (CODEC,FORM,PROMPTS,FormFlow,MetricCodec,
                                         augment,learning_batch,load_codec,reconstruction)
from genesis_lite.gre.layers.global_forms import (GLOBAL_CODEC, GLOBAL_FLOW, REGION_CODEC, PATCH_CODEC, PATCH_FLOW,
    ShapeCodec, PatchCodec,
    ShapeFlow, field_loss, fine_batch, load_shape_codec)
from genesis_lite.gre.layers.subsets import selection
from genesis_lite.gre.layers.structure_flow import CHANNELS, VERSION, StructureFlow
from genesis_lite.io import save_checkpoint


def encoded(codec: MetricCodec | ShapeCodec | PatchCodec,x: torch.Tensor) -> torch.Tensor:
    with torch.no_grad():
        return torch.cat([codec.encode(t) for t in x.split(24)])


def objective(net: nn.Module,z: torch.Tensor,c: torch.Tensor,start: torch.Tensor,
              t: torch.Tensor) -> torch.Tensor:
    state=torch.lerp(start,z,t.reshape(-1,*([1]*(z.ndim-1))))
    return F.mse_loss(net(state,t,c),z-start)


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--codec',type=Path,help='Train flow using this frozen codec')
    p.add_argument('--seam-loss',action='store_true',help='Emphasize target slopes across patch boundaries')
    p.add_argument('--structure-flow', action='store_true', help='R1d isolated patch backbone')
    p.add_argument('--region-variant', choices=['plain', 'modulated'])
    p.add_argument('--region-swiglu',action='store_true',help='Enable experimental R1a feed-forward after region attention')
    p.add_argument('--region-attention',action='store_true',help='Exchange features across the 4³ patch-flow region grid')
    p.add_argument('--fine',type=Path,help='Use 64³ supervision')
    layout=p.add_mutually_exclusive_group()
    layout.add_argument('--regions',action='store_true',help='Train a 4³ spatial codec with 3 values per region')
    layout.add_argument('--patches',action='store_true',help='Train an 8³ spatial codec with 12 values per region')
    p.add_argument('--subset',choices=['clean','matched'])
    p.add_argument('--audit',type=Path,default=Path('workspace/p2/reference/results.json'))
    p.add_argument('--device',default='cuda')
    p.add_argument('--seed',type=int,default=17)
    p.add_argument('--epochs',type=int)
    p.add_argument('--width',type=int)
    p.add_argument('--batch',type=int,default=20)
    p.add_argument('--resume',action='store_true')
    p.add_argument('--stop-after',type=int)
    a=p.parse_args()
    if a.region_variant and (not a.region_attention or a.region_swiglu):
        p.error('--region-variant requires attention alone')
    if a.region_swiglu and not a.region_attention:
        p.error('--region-swiglu requires --region-attention')
    flow=a.codec is not None
    epochs=a.epochs if a.epochs is not None else (320 if flow else 140)
    fine=a.fine is not None
    if (a.regions or a.patches) and (not fine or flow):
        p.error('Layout flags train a fine codec. Flow training reads its format from --codec.')
    source=torch.load(a.codec,map_location='cpu',weights_only=True)['config'] if flow else {}
    patches=a.patches or source.get('format')==PATCH_CODEC
    if a.seam_loss and not a.patches:
        p.error('--seam-loss requires --patches')
    if a.region_attention and not (flow and patches and fine):
        p.error('--region-attention requires a patch codec and --fine')
    vector=fine and not patches
    width=a.width if a.width is not None else ((256 if vector else 32) if flow else (32 if fine else 64))
    if a.structure_flow:
        if not (flow and patches and fine) or a.region_attention or a.width not in (None, CHANNELS):
            p.error('structure flow requires a patch codec, --fine and fixed architecture')
        width = CHANNELS
    if (epochs<1 or width<16 or width>(512 if vector and flow else 128) or not 1<=a.batch<=128 or
            a.stop_after is not None and not 0<a.stop_after<epochs):
        p.error('invalid training parameters')
    torch.manual_seed(a.seed)
    rng=random.Random(a.seed)
    torch.use_deterministic_algorithms(True)
    device=torch.device(a.device)
    if device.type=='cuda':
        torch.cuda.set_device(device.index or 0)
    train=learning_batch(a.root,'train',device)
    val=learning_batch(a.root,'val',device)
    if patches:
        format_name=PATCH_FLOW if flow else PATCH_CODEC
    elif fine:
        format_name=GLOBAL_FLOW if flow else (REGION_CODEC if a.regions else GLOBAL_CODEC)
    else:
        format_name=FORM if flow else CODEC
    cfg=dict(format=format_name,width=width,epochs=epochs,seed=a.seed,
             batch=a.batch,data=digest(a.root/'manifest.json'),device=a.device)
    if fine:
        cfg['fine']=digest(a.fine/'manifest.json')
        train.field=fine_batch(a.root,a.fine,'train',device)
        val.field=fine_batch(a.root,a.fine,'val',device)
    if a.subset:
        indices=selection(a.root,a.audit,a.subset)
        train.field=train.field[indices]
        train.words=train.words[indices]
        train.objects=[train.objects[i] for i in indices]
        cfg.update(subset=a.subset,indices=indices)
    if a.seam_loss:
        cfg['seam_loss']=True
    criterion=field_loss if fine else reconstruction
    net: nn.Module
    extra={}
    if flow:
        cfg.update(codec=digest(a.codec),prompts=digest(PROMPTS))
        if any(source.get(k)!=cfg.get(k) for k in ('data','fine','subset','indices')):
            raise ValueError('codec was trained on a different split')
        codec=(load_shape_codec if fine else load_codec)(a.codec).to(device)
        latents=torch.stack([encoded(codec,augment(train.field,i)) for i in range(8)])
        dims=(0,1) if vector else (0,1,3,4,5)
        mean=latents.mean(dim=dims,keepdim=True)[0]
        std=latents.std(dim=dims,keepdim=True)[0].clamp_min(.02)
        latents=(latents-mean)/std
        extra=dict(mean=mean.cpu(),std=std.cpu())
        targets=(encoded(codec,val.field)-mean)/std
        # Keep a fixed validation distribution across all training seeds.
        validation_rng=torch.Generator(device='cpu').manual_seed(20261216)
        noises=torch.randn((4,*targets.shape),generator=validation_rng).to(device)
        if a.region_attention:
            cfg['region_attention']=True
        if a.region_variant:
            cfg['region_variant']=a.region_variant
        if a.region_swiglu:
            cfg['region_swiglu']=True
        if a.structure_flow:
            cfg["backbone"] = VERSION
            # Initialize inside a fork. Advance the CPU training stream exactly as
            # R1b's reference initialization, independent of candidate capacity.
            with torch.random.fork_rng(devices=[]):
                net = StructureFlow()
            FormFlow(32, attention=True)
            net = net.to(device)
        else:
            net=(ShapeFlow(width) if vector else FormFlow(
                width, attention=a.region_attention, region_swiglu=a.region_swiglu, region_variant=a.region_variant)).to(device)
        average=copy.deepcopy(net).eval().requires_grad_(False)
        rate=.00045 if vector else .00065
        del codec
    else:
        if vector:
            net=ShapeCodec(width, regions=a.regions).to(device)
        else:
            net=(PatchCodec if patches else MetricCodec)(width).to(device)
        average=net
        rate=.00075 if fine else .002
    opt=torch.optim.AdamW(net.parameters(),lr=rate,weight_decay=.01)
    lr=torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=rate/20)
    first,best,steps=1,float('inf'),0
    if a.resume:
        state=torch.load(a.out/'last.pt',map_location='cpu',weights_only=True)
        if state['config']!=cfg:
            raise ValueError('changed restart parameters or data')
        net.load_state_dict(state['net'])
        if flow:
            average.load_state_dict(state['average'])
        opt.load_state_dict(state['opt'])
        lr.load_state_dict(state['lr'])
        first,best,steps=state['epoch']+1,state['best'],state['steps']
        rng.setstate(state['rng'])
        torch.set_rng_state(state['cpu_rng'])
        if device.type=='cuda':
            torch.cuda.set_rng_state(state['gpu_rng'],device=device)
        if a.stop_after and a.stop_after<first:
            p.error('invalid stopping epoch')
    else:
        a.out.mkdir(parents=True)
    print('train',len(train.field),'validation',len(val.field),'parameters',sum(p.numel() for p in net.parameters()),flush=True)
    start=time.monotonic()
    for epoch in range(first,1+(a.stop_after or epochs)):
        net.train()
        losses=[]
        for idx in torch.randperm(len(train.field),device=device).split(a.batch):
            opt.zero_grad(set_to_none=True)
            if flow:
                size=(len(idx),)
                z=latents[torch.randint(8,size,device=device),idx]
                c=train.words[idx,torch.randint(4,size,device=device)]
                c=c*(torch.rand(len(idx),1,device=device)>.12)
                loss=objective(net,z,c,torch.randn_like(z),torch.rand(size,device=device))
            else:
                x=augment(train.field[idx],rng.randrange(8))
                y=net(x)
                loss=field_loss(y,x,seam=True) if a.seam_loss else criterion(y,x)
                del y
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(),1.,error_if_nonfinite=True)
            opt.step()
            steps+=1
            if flow:
                with torch.no_grad():
                    blend=max(.008,2./(steps+1))
                    for p0,p1 in zip(average.parameters(),net.parameters()):
                        p0.lerp_(p1,blend)
            losses.append(loss.detach()*len(idx))
        lr.step()
        average.eval()
        with torch.inference_mode():
            if flow:
                metrics=[objective(average,targets,val.words[:,i],noises[i],
                                   torch.full((len(targets),),t,device=device))
                         for i,t in enumerate((.1,.4,.7,.9))]
                score=torch.stack(metrics).mean()
            else:
                y=torch.cat([net(x) for x in val.field.split(a.batch)])
                score=criterion(y,val.field)
                metrics=[((y<0)!=(val.field<0)).float().mean()]
            if not torch.isfinite(score):
                raise FloatingPointError('invalid validation')
        summary=dict(epoch=epoch,train=(torch.stack(losses).sum()/len(train.field)).item(),
                     val=score.item(),metrics=[v.item() for v in metrics],seconds=time.monotonic()-start,
                     peak=torch.cuda.max_memory_allocated(device) if device.type=='cuda' else 0)
        print(json.dumps(summary),flush=True)
        if summary['val']<best:
            best=summary['val']
            save_checkpoint(dict(format=cfg['format'],epoch=epoch,state=average.state_dict(),
                      width=width,config=cfg,score=best,**extra),a.out/'best.pt')
        if epoch%5==0 or epoch in (a.stop_after,epochs):
            save_checkpoint(dict(config=cfg,epoch=epoch,steps=steps,net=net.state_dict(),best=best,
                      average=average.state_dict() if flow else None,opt=opt.state_dict(),lr=lr.state_dict(),
                      rng=rng.getstate(),cpu_rng=torch.get_rng_state(),
                      gpu_rng=torch.cuda.get_rng_state(device) if device.type=='cuda' else None),
                 a.out/'last.pt')


if __name__=='__main__':
    main()
