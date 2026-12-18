"""Fixed first held-out asset per family and fixed seed; CPU reference clay rendering."""
from __future__ import annotations
import argparse
from pathlib import Path
import torch
from PIL import Image,ImageDraw
from genesis_lite.config import Settings
from genesis_lite.schema import Camera,Material
from genesis_lite.gre.data import ShapeDataset
from genesis_lite.gre.training import load_model,generate
from genesis_lite.gre.expected import load_expected
from genesis_lite.gre.ranking import ranked_refine
from genesis_lite.gre.integration import definition
from genesis_lite.gre.evaluation import metrics
from genesis_lite.world.contracts import World,Object
from genesis_lite.world.render import ReferenceRenderer


def main()->None:
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,required=True);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--expected',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();torch.set_num_threads(2);s=Settings();base=load_model(a.checkpoint,s);critic=load_expected(a.expected,a.checkpoint,s);ds=ShapeDataset(a.data,'test',base.cfg.resolution)
    seen=set();rows=[];renderer=ReferenceRenderer(a.out.parent,tone_map='filmic')
    for i,r in enumerate(ds.rows):
        if r.family in seen:continue
        seen.add(r.family);prompt,y=ds[i];initial=generate(base,prompt,32,42,s);refined = [ranked_refine(critic, initial, prompt, k, s)[0] for k in (1, 4, 8)]
        rows.append((r.family,[initial,*refined,y]))
    tile=112;left=116;col=2*tile+12;top=56;row=tile+25;canvas=Image.new('RGB',(left+col*5+12,top+row*len(rows)+32),(239,242,245));draw=ImageDraw.Draw(canvas)
    draw.text((10,9),'GENESIS v0.10.1 | Refinement budgets | fixed seed 42',fill=(20,28,36));draw.text((10,25),'No depth or target passed to generation or refinement. Test target shown for comparison.',fill=(40,50,60))
    for j,header in enumerate(['Initial','1 iteration','4 iterations','8 iterations','Test target']):draw.text((left+j*col+5,42),header,fill=(20,28,36))
    for i,(family,fields) in enumerate(rows):
        y=top+i*row;draw.text((8,y+44),family,fill=(20,28,36))
        for j,field in enumerate(fields):
            x=left+j*col
            try:
                k,d=definition(field,family);w=World(definitions={k:d},objects=[Object(id='a',kind=k,position=(0,0,0),dynamic=False,material=Material(color=(.52,.52,.52),roughness=.78))]);w.environment.ground_enabled=False
                for view,eye in enumerate(((3,-4,2.2),(-3,4,1.6))):
                    w.camera=Camera(eye=eye,target=(0,0,0),fov=35);canvas.paste(renderer.render(w,tile,tile),(x+view*tile,y))
                r=metrics(field,fields[-1]);draw.text((x+5,y+tile+4),f"IoU {r['occupancy_iou']:.3f}  F {r['surface_fscore']:.3f}",fill=(20,28,36))
            except ValueError:draw.text((x+8,y+50),'INVALID GEOMETRY',fill=(170,30,30))
    draw.text((10,canvas.height-21),'Reference gray rendering, fixed camera pair. Scores compare each field with the held-out target.',fill=(40,50,60));a.out.parent.mkdir(parents=True,exist_ok=True);canvas.save(a.out)

if __name__=='__main__':main()
