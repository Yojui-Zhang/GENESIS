"""Assemble native geometry, appearance and timeline experts without claiming joint learning."""
from __future__ import annotations

import argparse
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory

import torch

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import CODEC,FORM
from genesis_lite.gre.layers.global_forms import GLOBAL_CODEC, GLOBAL_FLOW, REGION_CODEC, PATCH_CODEC, PATCH_FLOW
from genesis_lite.gre.layers.grid import FORMAT
from genesis_lite.gre.layers.feedback import FEEDBACK


def validate(bundle: dict) -> dict:
    if bundle['version']!=2 or bundle['format']!='metric-production-v2':
        raise ValueError('unsupported production bundle')
    meta={}
    for key,forms in [('codec',(CODEC,GLOBAL_CODEC,REGION_CODEC,PATCH_CODEC)),('flow',(FORM,GLOBAL_FLOW,PATCH_FLOW)),
                      ('cell',(FORMAT,)),('feedback',(FEEDBACK,)),('material',())]:
        data=bundle['experts'][key]
        if not isinstance(data,bytes) or len(data)>256*1024**2:
            raise ValueError('expert size')
        if hashlib.sha256(data).hexdigest()!=bundle['digests'][key]:
            raise ValueError('expert digest mismatch')
        if forms:
            item=torch.load(io.BytesIO(data),map_location='cpu',weights_only=True)
            if item['format'] not in forms or item['config']['format']!=item['format']:
                raise ValueError('wrong expert format')
            meta[key]=item
    pairs=((CODEC,FORM),(GLOBAL_CODEC,GLOBAL_FLOW),(REGION_CODEC,GLOBAL_FLOW),(PATCH_CODEC,PATCH_FLOW))
    if ((meta['codec']['format'], meta['flow']['format']) not in pairs or
            meta['flow']['config']['codec']!=bundle['digests']['codec'] or
            meta['flow']['config'].get('fine')!=meta['codec']['config'].get('fine') or
            meta['feedback']['config']['prior']!=bundle['digests']['cell'] or
            meta['flow']['config']['data']!=meta['codec']['config']['data'] or
            meta['feedback']['config']['data']!=meta['cell']['config']['data']):
        raise ValueError('mismatched weights or training datasets')
    return meta


def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    for k in ('production','codec','flow','cell','feedback'):
        p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    old=torch.load(a.production,weights_only=True,map_location='cpu')
    if old['version']!=1:
        raise ValueError('expected original production checkpoint')
    data={k:getattr(a,k).read_bytes() for k in ('codec','flow','cell','feedback')}
    data['material']=old['material']
    payload=dict(version=2,format='metric-production-v2',parent=digest(a.production),experts=data,
                 digests={k:hashlib.sha256(v).hexdigest() for k,v in data.items()},
                 timeline=old['timeline'],shared_training=False)
    if 'semantic' in old:
        payload['semantic']=old['semantic']
    validate(payload)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=a.out.parent) as scratch:
        temp=Path(scratch)/'bundle.pt'
        torch.save(payload,temp)
        validate(torch.load(temp,map_location='cpu',weights_only=True))
        # Link only after verifying all dependencies; no overwrite on concurrent creation.
        a.out.hardlink_to(temp)
    print(a.out,digest(a.out))


if __name__=='__main__':
    main()
