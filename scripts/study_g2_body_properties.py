"""One frozen functional part; no database, ray, solver run or material grant from geometry alone."""
from collections import defaultdict
from hashlib import sha256
import json
from math import atan2, cos, fsum, hypot, isfinite, pi, sin, sqrt
import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
from .study_genesis_gain import yes
from .study_world_observer import hx, jdump
from .study_g2_short_sensor import ASSETS, G2PINS, REL, mesh, verify_assets

SCALE='WF2_Bore_explicit_1_m_per_unit_not_intrinsic'
SOURCES=('clearance_gauge','xy_only_long_control','short_moving_pin','stationary_sleeve')
TRANS=('identity','registered_xy_only','registered_xy__z_times_0.15','identity')
def close(x,y,atol=1e-12):yes(isfinite(x) and isfinite(y) and abs(x-y)<=max(atol,1e-8*abs(y)),'registered independent geometry tolerance')
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def dot(a,b):return fsum(x*y for x,y in zip(a,b))
def canonical(vs,fs):
    # The original OBJ loader orients a closed component to positive aggregate signed volume.
    signed=fsum(dot(vs[a],cross(vs[b],vs[c]))/6 for a,b,c in fs);yes(abs(signed)>0,'nonphysical zero measure')
    ff=fs if signed>0 else [(i,k,j) for i,j,k in fs]
    raw=b'GENESIS.g2.triangular-body.shape.v1'+struct.pack('>qq',len(vs),len(ff))
    raw+=b''.join(struct.pack('>ddd',*(0. if x==0 else x for x in v)) for v in vs)
    raw+=b''.join(struct.pack('>iii',*f) for f in ff)
    return hx(raw),ff,abs(signed)
def framed(parts):return b''.join(struct.pack('>I',len(x))+x for x in parts)
def check_topology(fs):
    edges=defaultdict(list);adj=[set() for _ in fs]
    for i,f in enumerate(fs):
        yes(len(set(f))==3,'repeated face vertex')
        for a,b in zip(f,(f[1],f[2],f[0])):edges[(min(a,b),max(a,b))].append((i,a<b))
    for pair in edges.values():
        yes(len(pair)==2 and pair[0][1]!=pair[1][1],'open/non-manifold or inconsistently oriented mesh')
        i,j=pair[0][0],pair[1][0];adj[i].add(j);adj[j].add(i)
    seen=set();cc=0
    for i in range(len(adj)):
        if i in seen:continue
        cc+=1;todo=[i];seen.add(i)
        while todo:
            for x in adj[todo.pop()]:
                if x not in seen:seen.add(x);todo.append(x)
    return len(edges),cc
def check_regular(vs,faces,c,R,L,N=48):
    yes(len(vs)==2*N+2 and len(faces)==4*N,'not a registered regular closed prism')
    labels=[];vertices=set();caps=defaultdict(list);side=defaultdict(list)
    for v in vs:
        z=0 if abs(v[2]+L/2)<=1e-10 else 1 if abs(v[2]-L/2)<=1e-10 else -1
        yes(z>=0,'not planar true end ring');x,y=v[0]-c[0],v[1]-c[1]
        if hypot(x,y)<1e-10:i=-1
        else:
            i=round(atan2(y,x)*N/(2*pi))%N;angle=i*2*pi/N
            yes(abs(x-R*cos(angle))<=1e-10 and abs(y-R*sin(angle))<=1e-10,'not the authored external circumradius/ring phase')
        label=(z,i);yes(label not in vertices,'duplicate prism vertex');vertices.add(label);labels.append(label)
    yes(vertices=={(z,i) for z in (0,1) for i in range(-1,N)},'missing cap/rim')
    for f in faces:
        q={labels[i] for i in f};zs={z for z,_ in q};ks={k for _,k in q if k>=0};start=[s for s in ks if (s+1)%N in ks]
        yes(len(q)==3 and len(ks)==2 and len(start)==1,'crosses a nonadjacent distinct ring edge')
        j=start[0]
        if len(zs)==1:yes(any(k<0 for _,k in q),'cap is not a fan');caps[next(iter(zs)),j].append(q)
        else:yes(all(k>=0 for _,k in q),'side touches cap center');side[j].append(q)
    yes(set(caps)=={(z,k) for z in (0,1) for k in range(N)} and all(len(ts)==1 for ts in caps.values()),'invalid complete top/bottom fans')
    for j in range(N):
        ts=side[j];yes(len(ts)==2 and len(ts[0]|ts[1])==4,'side rectangle not covered')
        common=ts[0]&ts[1];yes(len(common)==2 and len({z for z,k in common})==2 and len({k for z,k in common})==2,'side triangles do not meet at a proper common diagonal')
    return dict(rim_sides=N,actual_end_faces=2*N,actual_rectangle_faces=2*N,matched_sides=N)
def analytical(R,L,c,N=48):
    th=2*pi/N;A=N*R**2*sin(th)/2;Q=N*R**4*sin(th)*(2+cos(th))/12
    vol=A*L;jx=L*Q/2+A*L**3/12;jz=L*Q
    J=[[jx,0.,0.],[0.,jx,0.],[0.,0.,jz]]
    return dict(V_model_u3=vol,volume_centroid_model_u=[*c,0.],J_V_model_u5=J,J_V_over_V_model_u2=[[v/vol for v in row] for row in J])
def match(a,b):
    close(a['V_model_u3'],b['V_model_u3'])
    for x,y in zip(a['volume_centroid_model_u'],b['volume_centroid_model_u']):yes(abs(x-y)<=1e-10,'geometric centroid mismatch')
    for k in ('J_V_model_u5','J_V_over_V_model_u2'):
        for i in range(3):
            for j in range(3):close(a[k][i][j],b[k][i][j])
def covariance(J):return [[(sum(J[k][k] for k in range(3))/2 if i==j else 0)-J[i][j] for j in range(3)] for i in range(3)]
def inertia(C):return [[(sum(C[k][k] for k in range(3)) if i==j else 0)-C[i][j] for j in range(3)] for i in range(3)]
def affine_geom(p,scale,origin):
    v=p['V_model_u3'];det=scale[0]*scale[1]*scale[2];C=covariance(p['J_V_model_u5'])
    x=[[det*scale[i]*C[i][j]*scale[j] for j in range(3)] for i in range(3)];jp=inertia(x);vp=det*v
    cp=[b+s*(a-b) for a,b,s in zip(p['volume_centroid_model_u'],origin,scale)]
    return dict(V_model_u3=vp,volume_centroid_model_u=cp,J_V_model_u5=jp,J_V_over_V_model_u2=[[q/vp for q in row] for row in jp])
def run(bin,base,out):
    yes(resource.getrlimit(resource.RLIMIT_FSIZE)==(1048576,1048576),'hard per-file bound')
    base=base.resolve();out.mkdir(mode=0o700,exist_ok=False);verify_assets(base)
    yes(all(hx((Path(__file__).resolve().parents[1]/k).read_bytes())==v for k,v in G2PINS.items()),'changed native G2 geometry loader')
    r=subprocess.run([str(bin/'world'),'parts',str(base)],capture_output=True,input=b'',timeout=12)
    with (out/'native-custody.jsonl').open('x') as f:f.write(jdump(dict(exit=r.returncode,stdout=r.stdout.decode(),stderr=r.stderr.decode()))+'\n')
    yes(r.returncode==0,f'G2 role registrar failed: {r.stderr.decode()}');d=json.loads(r.stdout);pid=d.pop('writer_study_pid')
    yes(pid>0 and d['sqlite_connections']==d['world_commits']==0 and d['impulse_authorized'] is False and
        all(d[k] is None for k in ('moving_material_source','moving_mass_kg','moving_mass_centroid_m','moving_inertia_kg_m2')),'appearance became an authorized physical parameter')
    report=json.loads((base/(REL+'report.json')).read_text());model=json.loads((base/'workspace/ed/e4b/scores.json').read_text());row=next(i for i in model['rows'] if i['id']=='29-flat-0')
    yes(model['manifest']==report['manifest_sha256']==ASSETS['workspace/ed/section-model/manifest.json'] and
        row['support']['report']==report_digest()==d['report_sha'] and report['mesh_sha256']==ASSETS[REL+'mesh.obj'] and report['gauge_sha256']==ASSETS[REL+'gauge/mesh.obj'] and
        report['field_sha256']==ASSETS[REL+'coarse.f32'] and report['world_commit'] is False and report['meters_per_unit'] is None and report['gauge_sides']==48 and not any(q in report for q in ('mass','density','material')),'mismatched frozen identity or unexpected material condition')
    vs,fs=mesh(base/(REL+'gauge/mesh.obj'));body,bf=mesh(base/(REL+'mesh.obj'));rq=report['request'];pitch=report['grid_pitch'];center=tuple(i*pitch for i in rq['center'])
    R=report['gauge_radius']*pitch;S=rq['pin']['radius']*pitch;k=S/R;cx,cy=center
    xy=[(cx+k*(x-cx),cy+k*(y-cy),z) for x,y,z in vs];short=[(x,y,z*.15) for x,y,z in xy]
    yes(d['assumed_units']==SCALE and abs(d['affine']['k']-k)<=1e-12 and max(abs(x-y) for x,y in zip(d['affine']['center_xy'],center))<=1e-10
        and d['affine']['z_factor']==.15 and d['affine']['max_mesh_error']<=1e-10,'native rendering transform not applied to actual pin')
    labels=[];checks=[]
    for j,(v,f,R0,L0,part) in enumerate(zip((vs,xy,short,body),(fs,fs,fs,bf),(R,S,S,None),(2.2,2.2,.33,None),d['parts'])):
        sh,oriented,volume=canonical(v,f);edges,cc=check_topology(oriented);sha=ASSETS[REL+('mesh.obj' if j==3 else 'gauge/mesh.obj')]
        yes((part['role'],part['source_OBJ_sha'],part['transform'],part['shape_sha'],part['topology_V_F_E_components'])==
            (SOURCES[j],sha,TRANS[j],sh,[len(v),len(f),edges,cc]),'source role, transform, shape or certified topology mismatch')
        material=[q.encode() for q in (SOURCES[j],sha,TRANS[j],sh,report_digest(),SCALE,'1')]
        yes(part['registration']==hx(framed(material)),'registration does not bind instance semantics/units')
        close(part['unit_density_geometry']['V_model_u3'],volume);labels.append(part['registration'])
        if j<3:
            yes(cc==1,'disconnected body cannot be its regular prism');domain=check_regular(v,oriented,center,R0,L0)
            ref=analytical(R0,L0,center);match(part['unit_density_geometry'],ref);checks.append(dict(role=SOURCES[j],radius_m_conditional=R0,length_m_conditional=L0,domain=domain,closed_form=ref))
    yes(len(d['parts'])==len(set(labels))==4,'parts collapsed under a shared OBJ handle')
    raw=d['parts'][0]['unit_density_geometry'];self_=d['parts'][2]['unit_density_geometry'];af=affine_geom(raw,(k,k,.15),(cx,cy,0.));match(self_,af)
    yes(len(d['scale_controls'])==3,'units control missing')
    for s,p in zip((.5,1.,2.),d['scale_controls']):
        yes(p['coordinate_factor']==s,'unauthorized size');match(p['numeric_only'],affine_geom(self_,(s,s,s),(0.,0.,0.)))
    expected=[('honest_geometry_missing_material','GEOMETRY_ONLY','UNKNOWN_MASS_DENY_IMPULSE'),('sleeve_as_pin','DENY_SOURCE','DENY_SOURCE'),
              ('long_gauge_as_pin','DENY_SHAPE_TRANSFORM','DENY_SHAPE_TRANSFORM'),('xy_long_as_pin','DENY_SHAPE_TRANSFORM','DENY_SHAPE_TRANSFORM'),
              ('wrong_role','DENY_ROLE','DENY_ROLE'),('wrong_report','DENY_SOURCE','DENY_SOURCE'),('unregistered_scale','DENY_SCALE','DENY_SCALE'),
              ('unproven_scale','DENY_SCALE','DENY_SCALE'),('borrowed_sleeve_density','GEOMETRY_ONLY','DENY_UNTRUSTED_MATERIAL')]
    yes([(a['case'],a['geometry'],a['mass_and_impulse']) for a in d['access']]==expected,'body/mass eligibility not separated')
    verify_assets(base)
    return dict(schema='I2O06.v1',status='ACCEPT_CONDITIONAL_GEOMETRY__MASS_AND_IMPULSE_UNVERIFIED_DENIED',frozen_files=ASSETS,implementation_geometry_sources=G2PINS,native=d,
        polygon_validations=checks,independent_affine_JV_short=af['J_V_model_u5'],volume_ratio_actual=self_['V_model_u3']/raw['V_model_u3'],volume_ratio_determinant=k*k*.15,
        two_density_fields_theoretical_only=dict(equal_total_mass=True,upper_lower_relative_densities=[1.5,.5],uniform_relative_densities=[1.,1.],axial_mass_centroid_shift_at_assumed_scale_m=.33/8),
        restrictions='Accurate shape moments at an explicitly assumed scale; only uniform density would convert them into mass moments. No moving-pin material, mass grant, world database, impulse, ray, contact law, or learning result.')
def report_digest():return ASSETS[REL+'report.json']
if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('BIN READONLY_GENESIS_MODEL_ROOT NEW_CUSTODY')
    print(jdump(run(*(Path(q) for q in sys.argv[1:]))))
