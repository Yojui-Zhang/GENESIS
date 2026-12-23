#!/usr/bin/env python3
"""GP P3: only one fixed official TRAIN source, numerical qualification, no fit."""
import argparse
import ast
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import struct
import sys
import zipfile
import zlib

for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
GATE_PATH=ROOT/'scripts/gp_source_admission.py'
GATE_SHA='88fd71f7f32e79651c4861ddc25c9527c5bb5949f27c09f6cb17efb735e2b405'
P2_SHA='fe0646ea7e0ef245778e8b0a80ee4bc1dadd9a658e832ae1060da398bf694717'
TRAIN='GPs_training.npz';SHAPE=(38,14000,3);MAGIC=b'\x93NUMPY';MIB=1<<20;LEAF_CAP=13*MIB;HEADER_CAP=4096
LEAVES=('measured_velocities.npy','constrained_torques.npy','measured_torques.npy','measured_angles.npy','desired_torques.npy')
sp=importlib.util.spec_from_file_location('frozen_gp_admission',GATE_PATH);gate=importlib.util.module_from_spec(sp);sp.loader.exec_module(gate)
Denied=gate.Denied;need=gate.need


def sha_file(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def runtime():return {'python':sys.version,'numpy':np.__version__,'numpy_sha256':sha_file(Path(np.__file__)),'affinity':sorted(os.sched_getaffinity(0)),'thread_env':{k:os.environ[k] for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS')}}

def read_exact(f,n):
    b=f.read(n);need(len(b)==n,'stream_short',str(n));return b


def header_value(raw,shape):
    need(raw.endswith(b'\n'),'header_literal','missing newline')
    try:
        # The three permitted keys/values use only ASCII in every NPY version.
        node=ast.parse(raw.decode('ascii').strip(),mode='eval').body
    except (SyntaxError,UnicodeDecodeError,ValueError) as e:raise Denied('header_literal',str(e)) from e
    need(isinstance(node,ast.Dict),'header_literal','not dict')
    d={}
    for k,v in zip(node.keys,node.values):
        need(isinstance(k,ast.Constant) and type(k.value) is str,'header_literal','key')
        need(k.value not in d,'header_duplicate',k.value);d[k.value]=v
    need(set(d)=={'descr','fortran_order','shape'},'header_literal','keys')
    a,b,c=d['descr'],d['fortran_order'],d['shape']
    need(isinstance(a,ast.Constant) and type(a.value) is str and a.value in ('<f8','>f8'),'header_dtype')
    need(isinstance(b,ast.Constant) and type(b.value) is bool and b.value is False,'header_order')
    need(isinstance(c,ast.Tuple) and len(c.elts)==3 and all(isinstance(v,ast.Constant) and type(v.value) is int for v in c.elts),'header_shape')
    got=tuple(v.value for v in c.elts);need(got==shape,'header_shape',str(got));return a.value,got


def decode_leaf(z,info,shape,rec):
    need(0<info.file_size<=LEAF_CAP,'leaf_cap');crc=0;read_bytes=0;rec['accepted_bytes']=0
    try:
        with z.open(info,'r') as f:
            rec['open_returned']=True
            def take(n):
                nonlocal crc,read_bytes
                b=read_exact(f,n);crc=zlib.crc32(b,crc);read_bytes+=len(b);rec['accepted_bytes']=read_bytes;return b
            magic=take(6);need(magic==MAGIC,'npy_magic')
            ver=tuple(take(2));rec['version']=list(ver);need(ver in ((1,0),(2,0),(3,0)),'npy_version')
            n=struct.unpack('<H' if ver==(1,0) else '<I',take(2 if ver==(1,0) else 4))[0]
            rec['header_bytes']=n;need(0<n<=HEADER_CAP,'header_cap')
            h=take(n);rec['header_hex']=h.hex();rec['header_sha256']=hashlib.sha256(h).hexdigest()
            dtype,sh=header_value(h,shape);rec['dtype']=dtype;rec['shape']=list(sh);rec['order']='C'
            payload=math.prod(sh)*8
            need(payload>0 and read_bytes+payload<=LEAF_CAP and read_bytes+payload==info.file_size,'npy_length',f'header_total={read_bytes}, payload={payload}, central={info.file_size}')
            buff=bytearray(payload);off=0
            while off<payload:
                count=min(MIB,payload-off);block=take(count);buff[off:off+count]=block;off+=count
            need(f.read(1)==b'','stream_extra');need(read_bytes==info.file_size and crc==info.CRC,'member_crc')
            rec.update({'eof':True,'crc32':f'{crc:08x}','read_bytes':read_bytes,'payload_bytes':payload})
    except (zipfile.BadZipFile,zlib.error,EOFError) as e:raise Denied('member_crc',str(e)) from e
    # Only after valid header, exact byte accounting, complete CRC & EOF.
    x=np.frombuffer(buff,dtype=np.dtype(dtype)).reshape(sh,order='C');mask=np.isfinite(x);rec['finite_count']=int(np.count_nonzero(mask));rec['value_count']=int(x.size)
    if not np.all(mask):
        rec['nonfinite_count']=int(x.size-rec['finite_count']);del mask;raise Denied('nonfinite_value',info.filename)
    return x


def scalar(v):
    f=float(v);need(math.isfinite(f),'numeric_nonfinite');return f

def rms(x):return scalar(np.sqrt(np.mean(np.square(x))))
def p95(x):
    a=np.abs(x).ravel();i=math.ceil(.95*len(a))-1;return scalar(np.partition(a,i)[i])
def stats(x):
    need(x.size>0 and np.all(np.isfinite(x)),'numeric_nonfinite')
    return {'n':int(x.size),'min':scalar(np.min(x)),'max':scalar(np.max(x)),'mean':scalar(np.mean(x)),'rms':rms(x),'abs_p95':p95(x),'abs_max':scalar(np.max(np.abs(x)))}
def differences(x):
    need(x.size>0 and np.all(np.isfinite(x)),'numeric_nonfinite');a=np.abs(x)
    return {'n':int(x.size),'bias':scalar(np.mean(x)),'mae':scalar(np.mean(a)),'rms':rms(x),'abs_p95':p95(x),'abs_max':scalar(np.max(a)),'unequal_count':int(np.count_nonzero(x)),'abs_gt_1e-3_count':int(np.count_nonzero(a>1e-3)),'abs_gt_1e-3_rate':scalar(np.mean(a>1e-3))}


def identity(arrays):
    n=arrays[0].shape[0];joint=[];per=[[] for _ in arrays]
    for i in range(n):
        h=hashlib.sha256()
        for j,a in enumerate(arrays):
            v=np.array(a[i],dtype='<f8',order='C',copy=True);v[v==0]=0.;b=v.tobytes();h.update(b);per[j].append(hashlib.sha256(b).hexdigest())
        joint.append(h.hexdigest())
    def classes(h,items):
        groups={}
        for i,s in enumerate(h):
            if s in groups:
                j=groups[s][0];need(all(np.array_equal(a[j],a[i]) for a in items),'identity_hash_collision')
                groups[s].append(i)
            else:groups[s]=[i]
        return {'distinct':len(groups),'duplicate_groups':[v for v in groups.values() if len(v)>1]}
    return {'complete_episode_hashes':joint,'complete':classes(joint,arrays),'per_leaf':{n:{'hashes':h,**classes(h,[a])} for n,h,a in zip(LEAVES,per,arrays)},'desired_plan':classes(per[-1],[arrays[-1]])}


def support(u):
    x=u.reshape(-1,3);mu=np.mean(x,axis=0);c=x-mu;sing=np.linalg.svd(c,compute_uv=False)
    need(np.all(np.isfinite(sing)) and np.all(np.isfinite(mu)),'numeric_nonfinite')
    tol=scalar(np.finfo(np.float64).eps*max(x.shape)*sing[0]);rank=int(np.count_nonzero(sing>tol));ratio=scalar(sing[-1]/sing[0]) if sing[0]>0 else 0.
    ranges=np.max(x,axis=0)-np.min(x,axis=0);need(np.all(np.isfinite(ranges)),'numeric_nonfinite')
    return {'rows':len(x),'pooled_center_mean_nm':[scalar(v) for v in mu],'singular_values_nm':[scalar(v) for v in sing],'rank_tolerance':tol,'rank':rank,'small_large_ratio':ratio,'joint_ranges_nm':[scalar(v) for v in ranges],'zero_range_runs_per_joint':np.count_nonzero(np.max(u,axis=1)==np.min(u,axis=1),axis=0).tolist(),'pass':bool(rank==3 and ratio>=1e-3 and np.all(ranges>0))}


def motion_record(delta,iv):
    res=delta-iv;need(np.all(np.isfinite(res)),'numeric_nonfinite');rdelta=rms(delta);riv=rms(iv);rr=rms(res)
    if rdelta==0:
        ratio=None if rr>0 else 0.;status='INF' if rr>0 else 'ZERO_MOTION'
    else:ratio=scalar(rr/rdelta);status='FINITE'
    return_dict={'blocks':int(delta.size),'rms_dq':rdelta,'rms_integrated_v':riv,'rms_residual':rr,'abs_mae_residual':scalar(np.mean(np.abs(res))),'abs_p95_residual':p95(res),'abs_max_residual':scalar(np.max(np.abs(res))),'bias_residual':scalar(np.mean(res)),'nonzero_dq':int(np.count_nonzero(delta)),'ratio':ratio,'ratio_status':status}
    return return_dict


def motion(q,v):
    n,t,j=q.shape;start=np.arange(0,t-10,10)
    need(len(start)>0,'motion_blocks');delta=q[:,start+10,:]-q[:,start,:];iv=.5*(v[:,start,:]+v[:,start+10,:])
    for k in range(1,10):iv=iv+v[:,start+k,:]
    iv=.001*iv
    run=[[motion_record(delta[i,:,a],iv[i,:,a]) for a in range(3)] for i in range(n)]
    pooled=[motion_record(delta[:,:,a].ravel(),iv[:,:,a].ravel()) for a in range(3)]
    def exceeds(r,v):return r['ratio_status']=='INF' or (r['ratio'] is not None and r['ratio']>v)
    high=sum(exceeds(r,.5) for rr in run for r in rr);pooled_bad=any(exceeds(r,.25) or r['ratio_status']=='ZERO_MOTION' for r in pooled)
    return {'blocks_per_episode':len(start),'complete_last_index':int(start[-1]+10),'total_components':int(n*len(start)*3),'run_joint':run,'pooled_joint':pooled,'run_joint_count':n*3,'above_point5_count':int(high),'above_point5_fraction':scalar(high/(n*3)),'pooled_nonpass':bool(pooled_bad),'coupling_candidate_supported':bool(not pooled_bad and 10*high<=n*3)}


def diagnostics(arrays,rec):
    need(len(arrays)==5 and all(a.shape==arrays[0].shape for a in arrays),'diagnostic_shape')
    n,t,j=arrays[0].shape;need(j==3,'diagnostic_shape')
    with np.errstate(over='raise',invalid='raise',divide='raise',under='ignore'):
        idr=identity(arrays);rec['identity']=idr;need(idr['complete']['distinct']==n,'duplicate_episode')
        rec['input_support']=support(arrays[-1])
        data={}
        for k,a in zip(LEAVES,arrays):
            diff=np.diff(a,axis=1);need(np.all(np.isfinite(diff)),'numeric_nonfinite')
            data[k]={'run_joint':[[{'value':stats(a[i,:,j]),'increment':stats(diff[i,:,j])} for j in range(3)] for i in range(n)], 'pooled_joint':[{'value':stats(a[:,:,j].ravel()),'increment':stats(diff[:,:,j].ravel())} for j in range(3)]}
        rec['scale']=data;torque={}
        for name,d in (('desired_minus_constrained',arrays[4]-arrays[1]),('measured_minus_constrained',arrays[2]-arrays[1])):
            torque[name]={'run_joint':[[differences(d[i,:,j]) for j in range(3)] for i in range(n)],'pooled_joint':[differences(d[:,:,j].ravel()) for j in range(3)]}
        rec['torque_discrepancy']=torque;rec['motion']=motion(arrays[3],arrays[0]);rec['shape']=list(arrays[0].shape);rec['time_points']=int(n*t);rec['numeric_values']=int(5*n*t*3)
        need(rec['input_support']['pass'],'input_support')


def qualify(path,rootrec,shape,rec):
    path=Path(path);need(path.name==TRAIN and rootrec['filename']==TRAIN,'source_scope');need(tuple(shape)==tuple(int(x) for x in shape),'shape')
    # Immutable previous same GP checker; first phase has no member opens.
    pre={};rec['metadata_preflight']=pre;gate.verify_flat(path,rootrec,pre);rec['metadata_accepted']=True
    before=pre['after'];arr=[];rec['opened']=[]
    try:
        with zipfile.ZipFile(path,'r') as z:
            rec['same_handle_metadata']={};a=gate.central(z,rootrec['leaves'],'flat',rec['same_handle_metadata'])
            for name in LEAVES:
                row={'name':name,'open_returned':False,'status':'ATTEMPT'};rec['opened'].append(row)
                arr.append(decode_leaf(z,a[name],shape,row));row['status']='ACCEPT'
        diagnostics(arr,rec)
    finally:
        rec['source_after']=gate.hashes(path);need(rec['source_after']==before,'source_changed')


def run(path,r,shape):
    rec={'phase':'GP P3 source qualification only','status':'DENY','reason':None,'detail':None,'reader_sha256':sha_file(Path(__file__)),'checker_sha256':sha_file(GATE_PATH),'runtime':runtime(),'metadata_accepted':False,'opened':[]}
    try:
        need(rec['checker_sha256']==GATE_SHA,'checker_pin');qualify(path,r,shape,rec);rec['status']='ACCEPT_SOURCE_DIAGNOSTICS_ONLY'
    except Denied as e:rec.update(reason=e.reason,detail=e.detail)
    except (FloatingPointError,OverflowError,np.linalg.LinAlgError) as e:rec.update(reason='numeric_nonfinite',detail=str(e))
    except (zipfile.BadZipFile,EOFError,ValueError,OSError,RuntimeError) as e:rec.update(reason='source_read_error',detail=str(e))
    return rec


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--p2-receipt',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    # Fixed production manifest & previous proof only; no generic NPZ loader.
    need(sha_file(GATE_PATH)==GATE_SHA and sha_file(a.p2_receipt)==P2_SHA,'prior_pin');s=gate.load_spec(gate.MANIFEST.read_bytes(),gate.PIN);r=s['roots'][0]
    prior=json.loads(a.p2_receipt.read_text());need(prior['status']=='ACCEPT' and prior['npz_count']==6 and prior['leaf_metadata_count']==30 and prior['roots'][0]['root']==TRAIN,'prior_receipt_scope')
    need(len(os.sched_getaffinity(0))==1,'one_cpu');a.out.mkdir(mode=0o700,exist_ok=False)
    report=run(a.source,r,SHAPE);report['p2_receipt_sha256']=P2_SHA;report['source_manifest_sha256']=gate.PIN
    raw=(json.dumps(report,allow_nan=False,sort_keys=True,separators=(',',':'))+'\n').encode();need(len(raw)<=MIB,'receipt_cap')
    with open(a.out/'receipt.json','xb') as f:f.write(raw)
    print(report['status'],report['reason'] or 'source qualification only');return 0 if report['status']=='ACCEPT_SOURCE_DIAGNOSTICS_ONLY' else 1

if __name__=='__main__':raise SystemExit(main())
