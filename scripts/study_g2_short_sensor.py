"""O05: only six frozen G2 files plus two closed historical Studio databases, never opened for writing."""
from contextlib import closing
from hashlib import sha256
import json
from math import floor, sqrt, isfinite
import os
from pathlib import Path
import resource
import shutil
import sqlite3
import struct
import subprocess
import sys
from .study_genesis_gain import yes
from .study_world_observer import PINS, checkpins, hx, jdump
from .study_world_impulse import at, unpack, physical_close
from .study_genesis_bridge import readonly

G2PINS={'native/world/bore.hpp':'17a301fac0c9f5f1a84e7a71c8070611cb3ec2871930caa10003785a5665d6ad',
        'native/runtime/asset_mesh.hpp':'80c1925c7bf2d5de8a0f360d6c5c4c49bcd1db8879432de8a14294f395035035',
        'native/runtime/axial_channel.hpp':'26539dfa4abe6a64f9b4c196527ed4b30e63b856940656b5cd5829d32462f9a7',
        'native/runtime/layer_io.hpp':'6ee651dd14bcffc87a83f9bfb9e3336c87042f59d64d4f44a3fa296033b58817',
        'native/runtime/runtime.hpp':'dc408e285a742ed8acee5adc286f108fa77577ab5978d2f3859ad433d0a07319'}
REL='workspace/ed/e4b/29-flat-0/support/candidate/'
ASSETS={'workspace/ed/e4b/scores.json':'1073fd23a995e6a6d42f397ae9941343ae90463d22a04f44b0ca299abad4bd84',
        'workspace/ed/section-model/manifest.json':'95e447c35157f88ab1ca59f4ff46805253a35ccc14a35e9bc8d0add18ad7b800',
        REL+'report.json':'8066c9f9701a813ab495b3782307763d126fcba727a6f0c41414640d7db3ae2c',
        REL+'coarse.f32':'c8d1d90d5a04aef9f8d381201f5badeb8cb066269650600dec929777ec97fde8',
        REL+'mesh.obj':'c77c9d5a2cfeed49c8e7ea48184ec14f2122f58da4fbbcf740d1e48830a1c15a',
        REL+'gauge/mesh.obj':'343d51540eeb1f1d2866421b5c57c1bc44db98402c561cb698d6da09e20b3e44'}
DBS=(('wf2-x5HwJV2z','d5759b9b313fe02bc97eed935b38b65001e40e515a0900d3023398ec765cc24e'),
     ('wf2-8uRuEthW','2577e25570db95d188db7c9815ff10fa5f19b77960c57dc0544a4731d339782f'))
G2ROOT='acafcba2340307ecf5f0d2ab8e1c8d8bdc8d550ffeef17245303dffd20df6865';E4B=ASSETS[REL+'report.json']
TIMES=(0,84,95,110);CAP=.5;NEAR=1e-10;AREA=1e-14;BARY=1e-10;MERGE=1e-9
def verify_assets(base):
    for k,d in ASSETS.items():
        p=base/k;yes(p.is_file() and not p.is_symlink() and p.resolve()==p and hx(p.read_bytes())==d,'wrong/missing physical instrument source: '+k)
def table(path):
    with closing(readonly(path)) as d:return d.execute('SELECT * FROM history ORDER BY id').fetchall()
def preflight(path):
    yes(path.is_file() and not path.is_symlink() and path.resolve()==path and path.stat().st_uid==os.getuid(),'not a registered owned file')
    yes(not any(Path(str(path)+s).exists() for s in ('-journal','-shm','-wal')),'database is not closed')
    use=subprocess.run(['fuser','--',str(path)],capture_output=True,timeout=4)
    yes(use.returncode==1 and not use.stdout.strip() and not use.stderr.strip(),'visible current user / unavailable fuser: decline the source')
def privatecopy(path,copy,expected):
    preflight(path);s=path.stat()
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1.)) as d:
        d.execute('PRAGMA query_only=ON');d.execute('BEGIN');yes(d.execute('SELECT count(*) FROM history').fetchone()[0]>0,'empty source')
        yes(d.execute('PRAGMA journal_mode').fetchone()==('delete',),'unsupported concurrent journal')
        raw=path.read_bytes();yes(hx(raw)==expected and not copy.exists(),'not the frozen ordinary research database')
        with copy.open('xb') as f:f.write(raw)
        yes(raw==copy.read_bytes() and raw==path.read_bytes(),'not an exact closed copy');d.rollback()
    t=path.stat();yes((s.st_dev,s.st_ino,s.st_mtime_ns,s.st_size)==(t.st_dev,t.st_ino,t.st_mtime_ns,t.st_size),'historical file changed')
    return raw
def oldworld(allrows):
    yes(len(allrows)==183,'wrong accumulated Studio history');starter=struct.pack('>iddd',0,1.15,0.,-1.)
    binding=(E4B+'/1/1000').encode();asset=hx(b'wf1-gravity60-v1/'+binding+starter).encode()
    yes(allrows[0][3]==starter and allrows[0][5]==asset and allrows[0][6].decode()==G2ROOT,'true registered 29-flat-0 root not found')
    for i,row in enumerate(allrows,1):
        ident,parent,branch,state,key,pay,digest=row;prior=allrows[parent-1][6] if parent else b''
        yes(i==ident and 0<=parent<i and digest==hx(prior+asset+f'{ident}/{parent}/{branch}'.encode()+state+hx(key).encode()+hx(pay).encode()).encode(),'source chain damaged')
        t,z,v,g=unpack(state)
        if ident<=181:
            yes(parent==i-1 and branch==1 and t==i-1,'historic default branch drift')
            physical_close((z,v,g),(1.15-.5*(t/60)**2,-t/60,-1.))
        else:
            yes((parent,branch,t)==((61,182,60) if ident==182 else (182,182,180)),'historical alternative branch')
            dt=(t-60)/60;physical_close((z,v,g),(.65-dt-.125*dt**2,-1.-.25*dt,-.25))
    return asset
def history(rows,head,t):
    a=rows[head-1];b=a
    while unpack(a[3])[0]>t:b=a;a=rows[a[1]-1]
    if unpack(a[3])[0]==t:b=a
    return (a,b,at(unpack(a[3]),t))
def mesh(path):
    vs=[];fs=[]
    for line in path.read_text().splitlines():
        a=line.split()
        if a[0]=='v':vs.append(tuple(map(float,a[1:4])))
        elif a[0]=='f':fs.append(tuple(int(x)-1 for x in a[1:4]))
        else:raise ValueError('unsupported frozen mesh row')
    return vs,fs
def calc(tris,o):
    # Specialised 2D line-of-sight cross section independent of the general native 3D ray kernel.
    ox,oy,oz=o;allx=[];maybe=False
    for a,b,c in tris:
        ax,ay,az=a;bx,by,bz=b;cx,cy,cz=c
        py,pz=oy-ay,oz-az;by-=ay;bz-=az;cy-=ay;cz-=az
        det=by*cz-cy*bz
        if abs(det)<=AREA:
            nx=det;ny=bz*(cx-ax)-(bx-ax)*cz;nz=(bx-ax)*cy-by*(cx-ax)
            plane=nx*(ox-ax)+ny*py+nz*pz;norm=sqrt(nx*nx+ny*ny+nz*nz)
            overlaps=all(not (o[k]>max(a[k],b[k],c[k])+NEAR or o[k]+(CAP if k==0 else 0)<min(a[k],b[k],c[k])-NEAR) for k in range(3))
            if overlaps and abs(plane)<=NEAR*norm:maybe=True
            continue
        beta=(py*cz-cy*pz)/det;gamma=(by*pz-py*bz)/det
        if beta< -BARY or gamma< -BARY or beta+gamma>1+BARY:continue
        x=ax+beta*(bx-ax)+gamma*(cx-ax)-ox
        if abs(x)<=NEAR:maybe=True
        elif NEAR<x<=CAP:allx.append(x)
    if maybe:return (2,None,0)
    if not allx:return (3,None,0)
    distinct=[]
    for x in sorted(allx):
        if not distinct or x-distinct[-1]>MERGE:distinct.append(x)
    return (1,distinct[0],len(distinct))
def independent_geometry(base):
    report=json.loads((base/(REL+'report.json')).read_text());r=report['request']
    score=json.loads((base/'workspace/ed/e4b/scores.json').read_text());row=next(x for x in score['rows'] if x['id']=='29-flat-0')
    yes(score['manifest']==report['manifest_sha256']==ASSETS['workspace/ed/section-model/manifest.json'] and row['support']['report']==E4B and
        report['status']=='PASS' and report['world_commit'] is False and report['meters_per_unit'] is None and
        report['mesh_sha256']==ASSETS[REL+'mesh.obj'] and report['gauge_sha256']==ASSETS[REL+'gauge/mesh.obj'],'mixed original part, scale or semantics')
    vs,fs=mesh(base/(REL+'mesh.obj'));gv,gf=mesh(base/(REL+'gauge/mesh.obj'));yes((len(vs),len(fs),len(gv),len(gf))==(3244,6488,98,192),'unexpected frozen mesh')
    cx,cy=[x*report['grid_pitch'] for x in r['center']];factor=r['pin']['radius']/report['gauge_radius'];a=gv[0]
    mount=(cx+factor*(a[0]-cx),cy+factor*(a[1]-cy),.15*a[2]);yes(all(v[0]<=a[0]+1e-12 and v[2]>=a[2]-1e-12 for v in gv),'mount not outward at bottom ring')
    return [[vs[i] for i in f] for f in fs],mount,a[2],(min(v[2] for v in vs),max(v[2] for v in vs))
def audit_measure(native,truth):
    status,d,count=truth;mm=floor(d*1000+.5) if d is not None else 65535
    yes((native['status'],native['mm'],native['distinct_ranges'])==(status,mm,count),'3D and independent section disagree on status/count/mm')
    if d is not None:yes(abs(native['metres']-d)<=1e-8,'surface distance drift')
    else:yes('metres' not in native,'invented distance')
    return dict(status=status,metres=d,mm=mm,distinct=count)
def execute(b,m,base,db,log):
    p=subprocess.run([str(b/'world'),m,str(base),str(db),str(b/'actor')],input=b'',capture_output=True,timeout=15)
    with log.open('a') as f:f.write(jdump(dict(mode=m,exit_code=p.returncode,native_output=p.stdout.decode(),native_stderr=p.stderr.decode()))+'\n')
    yes(p.returncode==0,f'{m} {p.returncode} {p.stderr.decode()}');return json.loads(p.stdout)
def run(b,base,out):
    yes(resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'bounded files');checkpins();base=base.resolve();out.mkdir(exist_ok=False,mode=0o700)
    yes(all(hx((Path(__file__).resolve().parents[1]/f).read_bytes())==v for f,v in G2PINS.items()),'registered G2 adapter changed')
    verify_assets(base);tr,mount,longz,(bottom,top)=independent_geometry(base)
    files=[];saved=[];answers=[]
    for (name,sha),mode in zip(DBS,('view','wrong')):
        src=base/'workspace/studio'/name/'history.db';leaf=out/(mode+'.sqlite')
        raw=privatecopy(src,leaf,sha);source_rows=table(leaf)
        if mode=='view':oldworld(source_rows)
        else:yes(len(source_rows)==182 and source_rows[0][5].decode().startswith('b7f4fcfa'),'not the registered wrong-binding case')
        host=execute(b,mode,base,leaf,out/'native-custody.jsonl');answers.append(host);saved.append(source_rows);files.append((src,leaf,raw,sha))
        yes(raw==leaf.read_bytes() and table(leaf)==source_rows,'ray observation or denied open dirtied archive copy')
    main,bad=answers;yes(bad['wrong_world_binding_rejected'] is True and bad['actor_calls']==0,'incorrect old fixture not rejected')
    ids=[bad['writer_pid'],main['writer_pid']]+[x['actor_pid'] for x in main['branches']]
    yes(len(set(ids))==4 and all(i>0 for i in ids),'need separate host/actors')
    old=saved[0]
    physical_close(mount,main['vertex0_m']);yes(main['raw_long_z_m']==longz and main['solver_root']==G2ROOT and main['asset_binding']==E4B+'/1/1000' and main['source_rows']==main['global_generation']==183,'wrong source registration')
    full=[];effect=[]
    for branch,br,head in zip(main['branches'],(1,182),(181,183)):
        yes((branch['branch'],branch['branch_head'],branch['branch_head_digest'],branch['local_projections'])==(br,head,old[head-1][6].decode(),4) and
            len(branch['science'])==4 and len(branch['wire'])==10,'wrong per-branch authorization or denominator')
        expwire=[];points=[]
        for r,t in zip(branch['science'],TIMES):
            lo,hi,s=history(old,head,t);physical_close(r['z_v_g'],s[1:])
            yes((r['tick'],r['source_lo'],r['source_hi'],r['source_lo_digest'],r['source_hi_digest'])==(t,lo[0],hi[0],lo[6].decode(),hi[6].decode()),'measurement outside the appropriate actual historical segment')
            o=(mount[0],mount[1],mount[2]+s[1]);physical_close(o,r['origin_m'])
            near=audit_measure(r['short'],calc(tr,o));cc=audit_measure(r['center_height'],calc(tr,(o[0],o[1],s[1])))
            ll=audit_measure(r['long_same_xy'],calc(tr,(o[0],o[1],longz+s[1])))
            yes(r['unrelated_center_to_origin_mm']==floor(abs(s[1])*1000+.5),'other physical baseline wrong')
            expwire.append(struct.pack('>BH',near['status'],near['mm']).hex());points.append(dict(**r,reference_yz=[near,cc,ll]))
        expwire+=['02ffff']+['04ffff']*5
        yes(expwire==branch['wire'],'actor received hidden, predigested or nonphysical data')
        full.append(dict(branch=br,closed_head=head,head_digest=old[head-1][6].decode(),private_3B=expwire,points=points))
    nom=full[0]['points']
    gate_support=(nom[0]['short']['status']==nom[3]['short']['status']==3 and nom[1]['short']['status']==1 and
                  nom[1]['center_height']['status']==nom[1]['long_same_xy']['status']==3)
    verify_assets(base)
    for src,leaf,raw,sha in files:yes(src.read_bytes()==leaf.read_bytes()==raw and hx(raw)==sha,'source or sealed copy changed')
    return dict(schema='I2O05.v1',source_file_sha=DBS[0][1],incompatible_historical_file_sha=DBS[1][1],incompatible_rejected=True,source_rows=183,
        original_assets=ASSETS,solver_pins={**PINS,**G2PINS},registered_binding=E4B+'/1/1000',registered_mount_m=mount,observed_sleeve_z_extent_m=[bottom,top],
        actual_branch_sensitive_projections=8,masked=2,denied=10,actor_rx_bytes=60,actor_echo_bytes=60,old_source_unchanged=True,
        observed_physical_endpoint_contrast=gate_support,disposition='ACCEPT_ONE_REGISTERED_GEOMETRIC_OBSERVATION' if gate_support else 'HOLD_ENDPOINT_CONTRAST',
        science=full,scope='One frozen G2 asset, archived WF2 Studio states, ideal geometry at declared scale; no optical/material response, contact law, moving-pin mass, actuator, or learned inference.')
if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('BIN READONLY_GENESIS_MODEL_ROOT NEW_CUSTODY')
    print(jdump(run(*(Path(q) for q in sys.argv[1:]))))
