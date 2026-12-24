#!/usr/bin/env python3
"""K01 finite engineering custodian and isolated ideal observation worker.
No World/mesh/hardware/GP interface. The --policy entry reads only stdin.
"""
import argparse
import copy
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
BINDING=ROOT/'docs/I2_K01_FINGERONE_SOURCE.json'
BINDING_SHA='28766e73f7e32bd5ea250506188218b21ea754ebb02297be2aa3a725e18a1b89'
CASES=ROOT/'docs/I2_K01_FINGERONE_CASES.json'
CASES_SHA='0e61e20f5146f377597f1331555f2a5c3097f26643ec5eb48517a9e7e0f26d30'
KERNEL_PINS={'native/runtime/rigid.hpp':'2fdb64a5fff715961a5fd8d9d4caeff0d5c807c623512bcf86da6679a69b4af3','native/runtime/layer_io.hpp':'6ee651dd14bcffc87a83f9bfb9e3336c87042f59d64d4f44a3fa296033b58817','native/runtime/runtime.hpp':'dc408e285a742ed8acee5adc286f108fa77577ab5978d2f3859ad433d0a07319'}
MIB=1<<20;TOL=1e-10
# Coordinates are exact rational a+b*sqrt(3), stored as canonical integer ratios.
Z0=(0,1,0,1)
PSTAR=(Z0,Z0,(17,50,-4,25))
ELBOW_A=(Z0,(-2,25,0,1),(17,50,-2,25))
ELBOW_B=(Z0,(2,25,0,1),(17,50,-2,25))
POUT=(Z0,Z0,(1,100,0,1))
QA=(0.,math.pi/6,math.pi/3);QB=(0.,-math.pi/6,-math.pi/3)

class Failure(ValueError):pass

def need(ok,what):
    if not ok:raise Failure(what)
def enc(obj):return (json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def shafile(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def unique(p):
    d={}
    for k,v in p:
        need(k not in d,'duplicate JSON keys');d[k]=v
    return d
def no_constant(x):raise Failure('nonfinite JSON constant')
def dec(b):return json.loads(b,object_pairs_hook=unique,parse_constant=no_constant)
def put(path,b):
    need(len(b)<=MIB,'one-file output cap')
    with open(path,'xb') as f:need(f.write(b)==len(b),'short write')

def pin_json(path,h):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=MIB,'pinned JSON file')
    b=path.read_bytes();need(sha(b)==h,'pinned JSON changed');return dec(b)

def source_check(directory,binding):
    out=[]
    for f in binding['files']:
        p=directory/f['local_name'];need(p.is_file() and not p.is_symlink() and p.stat().st_size==f['bytes'],'source type/size')
        got=shafile(p);need(got==f['sha256'],'source pin mismatch');out.append({'name':f['local_name'],'bytes':f['bytes'],'sha256':got})
    need(len(out)==4 and sum(v['bytes'] for v in out)==13683,'source scope');return out


def authorise(req,binding_sha,chain):
    """The same source-guard boundary for synthetic and official requests.
    Only an exact binding/chain and explicitly rad-tagged numeric q are sent.
    Actual nominal limits are checked by native hinge, not pre-rejected here.
    """
    if not isinstance(req,dict) or set(req)!= {'source_sha256','unit','chain','q_rad'}:return False,'schema'
    if req['source_sha256']!=binding_sha:return False,'source_identity'
    if req['unit']!='rad':return False,'unit_tag'
    # JSON comparison by canonical bytes, not Python numeric coercion/equality.
    if enc(req['chain'])!=enc(chain):return False,'chain_binding'
    q=req['q_rad']
    if not isinstance(q,list) or len(q)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in q):return False,'angle_type'
    return True,None

def request(sha_value,chain,q):return {'source_sha256':sha_value,'unit':'rad','chain':copy.deepcopy(chain),'q_rad':list(q)}


def mat_identity():return [[float(i==j) for j in range(4)] for i in range(4)]
def matmul(a,b):return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
def trans(p):
    m=mat_identity()
    for i in range(3):m[i][3]=p[i]
    return m

def rx(a):
    c=math.cos(a);s=math.sin(a);return [[1.,0.,0.,0.],[0.,c,-s,0.],[0.,s,c,0.],[0.,0.,0.,1.]]
def ry(a):
    c=math.cos(a);s=math.sin(a);return [[c,0.,s,0.],[0.,1.,0.,0.],[-s,0.,c,0.],[0.,0.,0.,1.]]

def independent_forward(q,chain):
    # Explicit 4x4 equations for the one registered nominal 3R source. Not a
    # general axis routine and not copied from native Rodrigues/hinge.
    a,b,c=q;f0=mat_identity();f1=trans(chain['base_origin']);f2=matmul(f1,ry(a));f3=matmul(f2,rx(-b));d=trans([0.,0.,-.16]);f4=matmul(matmul(f3,d),rx(c));f5=matmul(f4,d)
    return [{'id':name,'position_m':[m[i][3] for i in range(3)],'rotation':[row[:3] for row in m[:3]]} for name,m in zip(chain['frames'],(f0,f1,f2,f3,f4,f5))]

def distance(a,b):return math.sqrt(sum((u-v)**2 for u,v in zip(a,b)))
def det(r):return r[0][0]*(r[1][1]*r[2][2]-r[1][2]*r[2][1])-r[0][1]*(r[1][0]*r[2][2]-r[1][2]*r[2][0])+r[0][2]*(r[1][0]*r[2][1]-r[1][1]*r[2][0])
def compare_frames(actual,expect,check_nominal_lengths=True):
    need(isinstance(actual,dict) and set(actual)=={'frames'} and isinstance(actual['frames'],list) and len(actual['frames'])==len(expect)==6,'frame count')
    maxpos=0.;maxrot=0.;orth=0.;de=0.
    for a,e in zip(actual['frames'],expect):
        need(set(a)=={'id','position_m','rotation'} and a['id']==e['id'],'frame id');p=a['position_m'];r=a['rotation'];need(len(p)==3 and len(r)==3 and all(len(v)==3 for v in r),'frame shape')
        need(all(type(v) in (int,float) and math.isfinite(v) for v in p+sum(r,[])),'finite frame')
        maxpos=max(maxpos,max(abs(p[i]-e['position_m'][i]) for i in range(3)));maxrot=max(maxrot,max(abs(r[i][j]-e['rotation'][i][j]) for i in range(3) for j in range(3)))
        orth=max(orth,max(abs(sum(r[k][i]*r[k][j] for k in range(3))-float(i==j)) for i in range(3) for j in range(3)));de=max(de,abs(det(r)-1.))
    lengths=[distance(actual['frames'][i]['position_m'],actual['frames'][i+1]['position_m']) for i in (3,4)]
    need(max(maxpos,maxrot,orth,de)<=TOL,'frame numeric mismatch')
    if check_nominal_lengths:need(max(abs(v-.16) for v in lengths)<=TOL,'nominal segment length')
    return {'frame_count':6,'max_position_abs_error_m':maxpos,'max_rotation_abs_error':maxrot,'max_orthogonality_error':orth,'max_determinant_error':de,'last_two_segments_m':lengths}


def algebraic_vector(x):
    need(isinstance(x,list) and len(x)==3,'coordinate shape');a=[]
    for v in x:
        need(isinstance(v,list) and len(v)==4 and all(type(i) is int and abs(i)<=100000 for i in v),'coordinate integer form')
        n,d,m,e=v;need(d>0 and e>0 and math.gcd(n,d)==1 and math.gcd(m,e)==1,'canonical coordinate ratios');a.append(tuple(v))
    return tuple(a)
def approximate(x):return [float(Fraction(a,b))+float(Fraction(c,d))*math.sqrt(3.) for a,b,c,d in x]

def decide(packet):
    # Ideal exact symbolic domain ONLY; no general IK or tolerance-based inverse.
    need(isinstance(packet,dict) and set(packet)=={'tip','elbow'},'observation fields');tip=algebraic_vector(packet['tip']);v=packet['elbow'];need(isinstance(v,dict) and 'status' in v,'elbow status')
    if v['status']=='UNKNOWN':need(set(v)=={'status'},'unknown elbow carries data');elbow=None
    elif v['status']=='VALUE':need(set(v)=={'status','xyz'},'elbow fields');elbow=algebraic_vector(v['xyz'])
    else:raise Failure('elbow status')
    if tip==PSTAR:
        # Complete two-branch certificate for this exact point, established
        # analytically in prereg. Extra exact elbow can filter that support.
        if elbow is None:return {'status':'AMBIGUOUS_SET','candidates_rad':[list(QA),list(QB)]}
        if elbow==ELBOW_A:return {'status':'UNIQUE_REGISTERED_EXACT_SUPPORT','candidates_rad':[list(QA)]}
        if elbow==ELBOW_B:return {'status':'UNIQUE_REGISTERED_EXACT_SUPPORT','candidates_rad':[list(QB)]}
    if tip==POUT and elbow is None:
        need(Fraction(33,100)>Fraction(8,25),'reach certificate');return {'status':'NO_SOLUTION_ANALYTIC_DOMAIN','candidates_rad':[],'distance_m':[33,100],'reach_m':[8,25]}
    return {'status':'UNKNOWN_OUT_OF_DOMAIN','candidates_rad':[]}

def policy_main():
    # No source, case, native frame, branch ID, path or hidden q read.
    raw=sys.stdin.buffer.read(4097);need(len(raw)<=4096,'packet cap');pkt=dec(raw);need(enc(pkt)==raw,'noncanonical packet');sys.stdout.buffer.write(enc(decide(pkt)));return 0


def call_proc(args,raw,folder):
    folder.mkdir(mode=0o700,exist_ok=False);put(folder/'input.bin',raw)
    p=subprocess.Popen([str(x) for x in args],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:out,err=p.communicate(raw,timeout=3)
    except subprocess.TimeoutExpired:
        p.kill();out,err=p.communicate();put(folder/'stdout.bin',out);put(folder/'stderr.bin',err);put(folder/'custody.json',enc({'pid':p.pid,'exit':p.returncode,'timed_out':True}));raise Failure('child timeout')
    put(folder/'stdout.bin',out);put(folder/'stderr.bin',err);put(folder/'custody.json',enc({'pid':p.pid,'exit':p.returncode,'timed_out':False}));return p.returncode,out,err,p.pid

def check_source_fault(req,base,mutation):
    # Independent, simple exact delta proof to validate the negative fixture,
    # before any native invocation; no comparison to exception free text.
    if mutation=='wrong_source_sha':need(set(k for k in base if enc(req[k])!=enc(base[k]))=={'source_sha256'} and req['source_sha256']=='0'*64,'source delta')
    elif mutation=='unit_deg':need(set(k for k in base if enc(req[k])!=enc(base[k]))=={'unit'} and req['unit']=='deg','unit delta')
    elif mutation=='axis_second_sign':
        altered=copy.deepcopy(req);need(altered['chain']['joints'][1]['axis']==[1.,0.,0.],'axis negative');altered['chain']['joints'][1]['axis']=base['chain']['joints'][1]['axis'];need(enc(altered)==enc(base),'axis delta')
    else:raise Failure('unknown mutation')

def build_denial(base,mutation):
    r=copy.deepcopy(base)
    if mutation=='wrong_source_sha':r['source_sha256']='0'*64
    elif mutation=='unit_deg':r['unit']='deg'
    elif mutation=='axis_second_sign':r['chain']['joints'][1]['axis']=[1.,0.,0.]
    elif mutation!='none':raise Failure('unknown mutation')
    return r


def formal_inputs(cases,chain):
    # Freeze expected IDs and actual fault layers before any invocation.
    need([x['id'] for x in cases['forward']]==[f'F{i:02d}' for i in range(1,9)] and [x['id'] for x in cases['denials']]==[f'D{i:02d}' for i in range(1,7)] and [x['id'] for x in cases['observations']]==[f'O{i:02d}' for i in range(1,7)],'case IDs')
    need(all(cases['forward'][i]['q_rad'][0]==chain['joints'][0]['limit'][1] for i in (1,4)),'boundary bit pattern')
    fwd=[(c,request(BINDING_SHA,chain,c['q_rad'])) for c in cases['forward']];den=[]
    for c,r in fwd:
        need(all(j['limit'][0]<=a<=j['limit'][1] for j,a in zip(chain['joints'],r['q_rad'])),'forward fixture within bound')
    for c in cases['denials']:
        base=request(BINDING_SHA,chain,c['q_rad']);r=build_denial(base,c['mutation'])
        if c['layer']=='source_guard':check_source_fault(r,base,c['mutation'])
        else:
            need(enc(r)==enc(base) and sum(not(j['limit'][0]<=a<=j['limit'][1]) for j,a in zip(chain['joints'],r['q_rad']))==1,'one native-limit negative')
        den.append((c,r))
    o=cases['observations'];need(enc(o[0]['packet'])==enc(o[1]['packet']) and o[0]['research_truth_pose']!=o[1]['research_truth_pose'],'same point packets')
    for c in o:need(set(c['packet'])=={'tip','elbow'},'observation scoped')
    return fwd,den


def run_formal(binary,source_dir,out,binary_sha):
    binding=pin_json(BINDING,BINDING_SHA);cases=pin_json(CASES,CASES_SHA);need(cases['source_binding_sha256']==BINDING_SHA,'binding split')
    for p,h in KERNEL_PINS.items():need(shafile(ROOT/p)==h,'kernel pin '+p)
    need(shafile(binary)==binary_sha,'native binary pin');before=source_check(source_dir,binding);chain=binding['chain'];out.mkdir(mode=0o700,exist_ok=False)
    rep={'status':'INCOMPLETE','binding_sha256':BINDING_SHA,'cases_sha256':CASES_SHA,'binary_sha256':binary_sha,'source_before':before,'forward':[],'denials':[],'observations':[]};pids=[]
    try:
        fwd,den=formal_inputs(cases,chain);put(out/'construction.json',enc({'forward_ids':[x[0]['id'] for x in fwd],'denial_ids':[x[0]['id'] for x in den],'observation_ids':[x['id'] for x in cases['observations']],'checked_before_any_invocation':True}))
        native_frames={}
        for c,r in fwd:
            need(authorise(r,BINDING_SHA,chain)[0],'forward source rejected');code,raw,err,pid=call_proc([binary],enc(r),out/c['id']);pids.append(pid);need(code==0,'forward native failed');actual=dec(raw);expect=independent_forward(c['q_rad'],chain);proof=compare_frames(actual,expect);native_frames[c['id']]=actual['frames'];rep['forward'].append({'id':c['id'],'native_status':code,'stdout_sha256':sha(raw),'reference':expect,'comparison':proof})
        # Independent deliberately swapped order math, not an extra native run.
        p=native_frames['F05'][-1]['position_m'];relative=[p[0],p[1],p[2]-.34];correct=[0.,-.32,0.];wrong=[-.32,0.,0.]
        need(distance(relative,correct)<=TOL and abs(distance(relative,wrong)-.32*math.sqrt(2))<=TOL,'noncommutation negative');rep['noncommutation']={'correct_relative_m':relative,'swapped_relative_m':wrong,'difference_m':distance(relative,wrong)}
        for c,r in den:
            d=c['id'];allowed,reason=authorise(r,BINDING_SHA,chain)
            if c['layer']=='source_guard':
                need(not allowed,'source negative allowed');folder=out/d;folder.mkdir();put(folder/'input.bin',enc(r));put(folder/'guard.json',enc({'allowed':False,'detail':reason,'native_invocations':0}));rep['denials'].append({'id':d,'layer':'source_guard','native_invocations':0,'post_pose':False,'detail':reason})
            else:
                need(allowed,'native-limit negative rejected too early');code,raw,err,pid=call_proc([binary],enc(r),out/d);pids.append(pid);need(code!=0 and raw==b'','native invalid emitted legal pose');rep['denials'].append({'id':d,'layer':'native','native_invocations':1,'post_pose':False,'exit':code,'raw_reason_sha256':sha(err)})
        labels={'A':list(QA),'B':list(QB)}
        # Separate policy process receives only the legal canonical symbolic
        # packet. Custodian checks measured-like nominal forward points first.
        for c in cases['observations']:
            packet=enc(c['packet']);tip=algebraic_vector(c['packet']['tip']);origin=c['research_truth_pose'];el=c['packet']['elbow'];
            if origin is not None:
                frames=native_frames[origin];need(distance(frames[-1]['position_m'],approximate(tip))<=TOL,'actual nominal tip vs exact symbolic source')
                if el['status']=='VALUE':need(distance(frames[-2]['position_m'],approximate(algebraic_vector(el['xyz'])))<=TOL,'actual elbow vs exact symbolic source')
            code,raw,err,pid=call_proc([sys.executable,'-B',Path(__file__).resolve(),'--policy'],packet,out/c['id']);pids.append(pid);need(code==0,'policy failed');ans=dec(raw)
            need(ans['status']==c['expected_status'] and ans['candidates_rad']==[labels[k] for k in c['expected_labels']],'observation support gate')
            rep['observations'].append({'id':c['id'],'packet_sha256':sha(packet),'result':ans,'response_sha256':sha(raw)})
        need(rep['observations'][0]['packet_sha256']==rep['observations'][1]['packet_sha256'] and rep['observations'][0]['result']==rep['observations'][1]['result'],'equal history split')
        need(len(rep['forward'])==8 and len(rep['denials'])==6 and len(rep['observations'])==6 and len(pids)==17 and len(set(pids))==17,'total invocations');rep.update(status='ACCEPT_NOMINAL_KINEMATIC_EXACT_DOMAIN_ONLY',native_invocations=11,policy_invocations=6,source_guard_denials=3,valid_frames=48)
    except (Failure,OSError,ValueError,KeyError,TypeError) as e:rep['failure']=str(e)
    finally:
        try:
            rep['source_after']=source_check(source_dir,binding);need(rep['source_after']==before,'source drift')
        except (Failure,OSError,ValueError) as e:rep.update(status='INCOMPLETE',source_after_error=str(e))
        put(out/'receipt.json',enc(rep));put(out/'processes.json',enc({'pids':pids,'different':len(set(pids)),'called':len(pids)}));
        total=sum(p.stat().st_size for p in out.rglob('*') if p.is_file());need(total<=8*MIB,'custody cap')
    return rep


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser();p.add_argument('--policy',action='store_true');p.add_argument('--binary',type=Path);p.add_argument('--binary-sha');p.add_argument('--source-dir',type=Path);p.add_argument('--out',type=Path);a=p.parse_args()
    if a.policy:need(not any((a.binary,a.binary_sha,a.source_dir,a.out)),'policy takes only stdin');return policy_main()
    need(all((a.binary,a.binary_sha,a.source_dir,a.out)),'formal inputs');rep=run_formal(a.binary.resolve(),a.source_dir,a.out,a.binary_sha);print(rep['status']);return 0 if rep['status']=='ACCEPT_NOMINAL_KINEMATIC_EXACT_DOMAIN_ONLY' else 1

if __name__=='__main__':
    try:raise SystemExit(main())
    except (Failure,ValueError,OSError) as e:print(str(e),file=sys.stderr);raise SystemExit(1)
