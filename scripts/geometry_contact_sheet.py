"""Predetermined first held-out example per family, not a best-of-seeds selection."""
from __future__ import annotations
import argparse
from pathlib import Path
import numpy as np
import torch
from PIL import Image,ImageDraw
from genesis_lite.config import Settings
from genesis_lite.schema import Camera, Material
from genesis_lite.gre.data import ShapeDataset
from genesis_lite.gre.training import load_model,generate
from genesis_lite.gre.learned import load_refiner,text_refine
from genesis_lite.gre.observe import observe,refine
from genesis_lite.gre.integration import definition
from genesis_lite.gre.evaluation import metrics
from genesis_lite.world.contracts import World,Object
from genesis_lite.world.render import ReferenceRenderer


def main()->None:
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,required=True);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--refiner',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();torch.set_num_threads(2)
    settings=Settings();m=load_model(a.checkpoint,settings);expert=load_refiner(a.refiner,a.checkpoint,settings);ds=ShapeDataset(a.data,'test',m.cfg.resolution);seen=set();rows=[];renderer=ReferenceRenderer(a.out.parent,tone_map='filmic')
    for i,r in enumerate(ds.rows):
        if r.family in seen:continue
        seen.add(r.family);prompt,truth=ds[i];initial=generate(m,prompt,32,42,settings);text=text_refine(expert,initial,prompt,1,settings)[0];reference=refine(initial,[observe(truth,ax,rev) for ax in (0,1) for rev in (False,True)],4)[0];rows.append((r.family,[initial,text,reference,truth]))
    tile=128;left=125;header=60;label_height=20;col=2*tile+12;row=tile+label_height+8;canvas=Image.new('RGB',(left+col*4+10,header+row*len(rows)+34),(238,241,244));draw=ImageDraw.Draw(canvas);draw.text((10,10),'GENESIS v0.10 | Gray geometry | first test asset per family, seed 42',fill=(20,28,36));draw.text((10,27),'Two fixed views per asset; reference refinement uses four axial depth observations.',fill=(40,50,60))
    for j,h in enumerate(['32-step prior','Text refine x1','Depth refine x4','Test target']):draw.text((left+j*col+8,45),h,fill=(20,28,36))
    for i,(family,fields) in enumerate(rows):
        y=header+i*row;draw.text((8,y+55),family,fill=(20,28,36))
        for j,field in enumerate(fields):
            x=left+j*col
            try:
                kind,d=definition(field,family);w=World(definitions={kind:d},objects=[Object(id='a',kind=kind,position=(0,0,0),dynamic=False,material=Material(color=(.52,.52,.52),roughness=.78))]);w.environment.ground_enabled=False
                for k,eye in enumerate([(3,-4,2.2),(-3,4,1.6)]):
                    w.camera=Camera(eye=eye,target=(0,0,0),fov=35);canvas.paste(renderer.render(w,tile,tile),(x+k*tile,y))
                v=metrics(field,fields[-1]);draw.text((x+6,y+tile+3),f"IoU {v['occupancy_iou']:.3f}",fill=(20,28,36))
            except ValueError as exc:draw.text((x+8,y+50),'INVALID GEOMETRY',fill=(170,30,30))
    draw.text((10,canvas.height-23),'CPU reference renderer; not photorealism, not external teacher quality. Test target is synthetic.',fill=(40,50,60));a.out.parent.mkdir(parents=True,exist_ok=True);canvas.save(a.out)

if __name__=='__main__':main()
