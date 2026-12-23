"""P3 artificial-only fixed scope. No real GP path or archive opened."""
import argparse
import ast
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import zipfile
import zlib

# Runtime configuration before numpy import, even for fixture construction.
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sp=importlib.util.spec_from_file_location('p3',ROOT/'scripts/gp_training_source.py');p3=importlib.util.module_from_spec(sp);sp.loader.exec_module(p3)
SH=(2,32,3);NAMES=('measured_velocities.npy','constrained_torques.npy','measured_torques.npy','measured_angles.npy','desired_torques.npy'); FIRST=NAMES[0]
IDS=('P01','P02','P03','N01','N02','N03','N04','N05','N06','N07','N08','N09','N10','N11','N12','N13','N14','N15','N16','N17','N18')
REASONS={'P01':None,'P02':None,'P03':None,'N01':'npy_magic','N02':'npy_version','N03':'header_cap','N04':'header_literal','N05':'header_duplicate','N06':'header_dtype','N07':'header_dtype','N08':'header_dtype','N09':'header_shape','N10':'header_order','N11':'npy_length','N12':'npy_length','N13':'member_crc','N14':'nonfinite_value','N15':'duplicate_episode','N16':'root_sha','N17':'source_scope','N18':'input_support'}


def enc(o):return (json.dumps(o,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def hashes(b):return {'bytes':len(b),'sha256':sha(b),'official_md5':hashlib.md5(b,usedforsecurity=False).hexdigest()}


def fake_arrays():
    t=np.arange(SH[1],dtype=float);seconds=t*.001
    velocities=np.broadcast_to(np.array([[1.,2.,3.],[1.5,-2.,.5]])[:,None,:],SH).copy()
    q=np.array([[.2,.4,.6],[1.,2.,3.]])[:,None,:]+seconds[None,:,None]*velocities
    u=np.stack((t/31.,(t%3)-1.,((t*t)%7)/3.-1.),axis=1)[None,:,:]+np.array([0.,.25])[:,None,None]
    c=u.copy();c[:,1::2,:]-=.01;mt=c+.002
    return [velocities,c,mt,q,u]


def make_npy(a,desc='<f8',shape=None,order=False,custom=None,ver=(1,0),raw_payload=None):
    actualshape=a.shape if shape is None else shape
    header=repr({'descr':desc,'fortran_order':order,'shape':actualshape}) if custom is None else custom
    hb=header.encode('ascii');prefix=10 if ver==(1,0) else 12;pad=(-(prefix+len(hb)+1))%64
    hb+=b' '*pad+b'\n';payload=(np.asarray(a,dtype=np.dtype(desc)).tobytes(order='F' if order else 'C') if raw_payload is None else raw_payload)
    return b'\x93NUMPY'+bytes(ver)+struct.pack('<H' if ver==(1,0) else '<I',len(hb))+hb+payload


def archive(payloads,names=NAMES):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name,data in zip(names,payloads):
            i=zipfile.ZipInfo(name,date_time=(2020,1,1,0,0,0));i.create_system=3;i.external_attr=0x01800000;i.compress_type=zipfile.ZIP_STORED;z.writestr(i,data)
    return out.getvalue()


def observed(blob):
    with zipfile.ZipFile(io.BytesIO(blob),'r') as z:
        return [{'name':a.filename,'rawname':a.orig_filename,'bytes':a.file_size,'compressed_bytes':a.compress_size,'crc32':format(a.CRC,'08x'),'compression_method':a.compress_type,'system':a.create_system,'external_attr_hex':format(a.external_attr,'08x'),'flags':a.flag_bits} for a in z.infolist()]

def expect_root(blob):return {'filename':'GPs_training.npz',**hashes(blob),'leaves':observed(blob)}


def parse_header_artificial(raw):
    # Independent construction proof only. Never invoke the P3 validator here.
    assert raw[:6]==b'\x93NUMPY';ver=tuple(raw[6:8]);prefix=10 if ver==(1,0) else 12
    n=struct.unpack_from('<H' if prefix==10 else '<I',raw,8)[0];h=raw[prefix:prefix+n];return ver,n,h,raw[prefix+n:]


def corrupt_crc_exact_root(blob,name,payload):
    # Fixed no-comment artificial EOCD only; no magic search through bytes.
    end=len(blob)-22;sig,disk,cdisk,ne,n,sz,at,cl=struct.unpack_from('<IHHHHIIH',blob,end);assert (sig,disk,cdisk,cl)==(0x06054b50,0,0,0) and ne==n and at+sz==end
    hit=[];p=at
    for _ in range(n):
        assert blob[p:p+4]==b'PK\x01\x02';nl,xl,cl=struct.unpack_from('<HHH',blob,p+28);rawname=blob[p+46:p+46+nl];loc=struct.unpack_from('<I',blob,p+42)[0];assert loc<at and blob[loc:loc+4]==b'PK\x03\x04';ln,lx=struct.unpack_from('<HH',blob,loc+26);assert rawname==blob[loc+30:loc+30+ln]
        if rawname.decode('ascii')==name:hit.append((p,loc))
        p+=46+nl+xl+cl
    assert p==end and len(hit)==1;pos,loc=hit[0];old=struct.unpack_from('<I',blob,pos+16)[0];local=struct.unpack_from('<I',blob,loc+14)[0];assert old==local==zlib.crc32(payload)&0xffffffff
    changed=bytearray(blob);struct.pack_into('<I',changed,pos+16,old^1);new=bytes(changed);assert blob[:pos+16]==new[:pos+16] and blob[pos+20:]==new[pos+20:] and struct.unpack_from('<I',new,pos+16)[0]==old^1
    return new,{'root_cd_offset':at,'central_entry_offset':pos,'local_entry_offset':loc,'root_eocd_offset':end,'original_crc':f'{old:08x}','new_central_crc':f'{old^1:08x}','exact_offset':pos+16,'target':name,'old_root_sha256':sha(blob),'new_root_sha256':sha(new)}


def fixtures(out):
    cases={};base=fake_arrays();valid=[make_npy(a) for a in base];baseline=archive(valid)
    def add(id,action,blob,rootrec,opens,path_name='GPs_training.npz',first=None):
        assert id in IDS and id not in cases
        d=out/id;d.mkdir(mode=0o700);path=d/path_name;path.write_bytes(blob);(d/'expected.json').write_bytes(enc(rootrec));cases[id]={'id':id,'action':action,'dir':d,'path':path,'blob':blob,'expected':rootrec,'opens':list(opens),'first':first}
    # Actual small independent valid leaf decode, full CRC; no whole NPZ np.load.
    for id,desc in [('P01','<f8'),('P02','>f8')]:
        raw=make_npy(base[0],desc=desc);b=archive([raw],(FIRST,));add(id,'leaf-unit',b,expect_root(b),[FIRST],first=raw)
    add('P03','full',baseline,expect_root(baseline),NAMES,first=valid[0])
    def firstcase(id,raw):
        b=archive([raw]+valid[1:]);add(id,'full',b,expect_root(b),[FIRST],first=raw)
    firstcase('N01',b'NOTNPY'+valid[0][6:]);firstcase('N02',valid[0][:6]+b'\x09\x00'+valid[0][8:]);firstcase('N03',valid[0][:8]+struct.pack('<H',4097)+b'x'*4097)
    firstcase('N04',make_npy(base[0],custom="{'descr': not_a_literal(), 'fortran_order': False, 'shape': (2, 32, 3)}"))
    firstcase('N05',make_npy(base[0],custom="{'descr': '<f8', 'descr': '<f8', 'fortran_order': False, 'shape': (2, 32, 3)}"))
    firstcase('N06',make_npy(base[0],desc='|O',raw_payload=b'not_pickle'))
    firstcase('N07',make_npy(base[0],desc='<f4'));firstcase('N08',make_npy(base[0],desc='=f8'))
    firstcase('N09',make_npy(base[0],shape=(2,31,3)));firstcase('N10',make_npy(base[0],order=True))
    firstcase('N11',valid[0][:-1]);firstcase('N12',valid[0]+b'x')
    bad,patch=corrupt_crc_exact_root(baseline,FIRST,valid[0]);add('N13','full',bad,expect_root(bad),[FIRST],first=valid[0]);(out/'N13'/'root-eocd-patch.json').write_bytes(enc(patch))
    bad=base[0].copy();bad[0,0,0]=float('nan');firstcase('N14',make_npy(bad))
    dup=[np.stack([a[0],a[0]]) for a in base];b=archive([make_npy(a) for a in dup]);add('N15','full',b,expect_root(b),NAMES,first=make_npy(dup[0]))
    r=expect_root(baseline);r['sha256']='0'*64;add('N16','full',baseline,r,[],first=valid[0]);add('N17','full',baseline,expect_root(baseline),[],path_name='GPs_validation.npz',first=valid[0])
    # All desired columns have real variation but exact rank-one centered input.
    u=np.arange(64,dtype=float).reshape(2,32,1);u=np.concatenate((u,2*u,3*u),axis=2);rank_bad=base[:-1]+[u];b=archive([make_npy(a) for a in rank_bad]);add('N18','full',b,expect_root(b),NAMES,first=valid[0])
    # ALL fixture validation must precede ANY P3/gate call. Metadata-only verify
    # artificial source authority and actual header/payload fault layer exactly.
    assert tuple(cases)==IDS and tuple(REASONS)==IDS and len(IDS)==21
    proof=[]
    for id in IDS:
        c=cases[id];b=c['blob'];e=c['expected'];meta=observed(b);assert meta==e['leaves'];h=hashes(b)
        assert set(k for k in h if h[k]!=e[k])==({'sha256'} if id=='N16' else set())
        assert [x['name'] for x in meta]==([FIRST] if id in ('P01','P02') else list(NAMES))
        assert all((x['compression_method'],x['system'],x['external_attr_hex'],x['flags'])==(0,3,'01800000',0) for x in meta)
        raw=c['first'];details={}
        if id=='N01':assert raw[:6]!=b'\x93NUMPY' and raw[6:]==valid[0][6:]
        elif id=='N02':assert raw[:6]==valid[0][:6] and tuple(raw[6:8])==(9,0) and raw[8:]==valid[0][8:]
        elif id=='N03':assert raw[:8]==valid[0][:8] and struct.unpack_from('<H',raw,8)[0]==4097
        else:
            ver,hlen,header,payload=parse_header_artificial(raw);assert ver==(1,0) and hlen<=4096 and header.endswith(b'\n')
            tree=ast.parse(header.decode('ascii').strip(),mode='eval').body
            if id=='N04':assert isinstance(tree,ast.Dict) and any(isinstance(v,ast.Call) for v in tree.values)
            elif id=='N05':assert isinstance(tree,ast.Dict) and [k.value for k in tree.keys].count('descr')==2
            else:
                # Known artificial literal only. No checker invoked in preparation.
                hv=ast.literal_eval(tree);assert set(hv)=={'descr','fortran_order','shape'}
                if id in ('N06','N07','N08'):assert hv['descr']==dict(N06='|O',N07='<f4',N08='=f8')[id]
                elif id=='N09':assert hv['shape']==(2,31,3)
                elif id=='N10':assert hv['fortran_order'] is True
                elif id in ('N11','N12'):
                    assert hv=={'descr':'<f8','fortran_order':False,'shape':SH} and len(payload)==np.prod(SH)*8+(-1 if id=='N11' else 1) and meta[0]['bytes']==len(raw);details['actual_payload']=len(payload);details['expected_payload']=int(np.prod(SH)*8)
                elif id=='P02':assert hv=={'descr':'>f8','fortran_order':False,'shape':SH} and len(payload)==np.prod(SH)*8
                else:assert hv=={'descr':'<f8','fortran_order':False,'shape':SH} and len(payload)==np.prod(SH)*8
                if id=='N14':assert np.count_nonzero(~np.isfinite(np.frombuffer(payload,dtype='<f8')))==1
        if id=='N13':assert meta[0]['crc32']==patch['new_central_crc'] and patch['original_crc']==format(zlib.crc32(valid[0])&0xffffffff,'08x') and meta[1:]==observed(baseline)[1:];details['patch']=patch
        else:assert meta[0]['crc32']==format(zlib.crc32(raw)&0xffffffff,'08x')
        if id=='N15':assert all(np.array_equal(a[0],a[1]) for a in dup)
        if id=='N16':assert e['sha256']!=h['sha256']
        if id=='N17':assert c['path'].name=='GPs_validation.npz' and e['filename']=='GPs_training.npz'
        if id=='N18':assert np.array_equal(u[:,:,1],2*u[:,:,0]) and np.array_equal(u[:,:,2],3*u[:,:,0]) and np.ptp(u[:,:,0])>0
        proof.append({'id':id,'expected_reason':REASONS[id],'expected_true_member_opens':c['opens'],'construction_verified':True,'actual_source_sha256':h['sha256'],**details})
    size=sum(p.stat().st_size for p in out.rglob('*') if p.is_file());assert size<=2<<20
    (out/'construction-receipt.json').write_bytes(enc({'case_ids':list(IDS),'count':21,'all_verified':True,'fixture_bytes':size,'cases':proof}))
    return cases


def single_unit(c):
    rec={'phase':'artificial_leaf_unit','status':'DENY','reason':None};row={};rec['opened']=[row]
    try:
        with zipfile.ZipFile(c['path'],'r') as z:x=p3.decode_leaf(z,z.getinfo(FIRST),SH,row)
        assert np.array_equal(x,fake_arrays()[0]);rec['status']='ACCEPT_SOURCE_DIAGNOSTICS_ONLY'
    except p3.Denied as e:rec.update(reason=e.reason,detail=e.detail)
    return rec


def memory_controls():
    base=fake_arrays();a=[v.copy() for v in base];a[-1][1]=a[-1][0]
    i=p3.identity(a);assert i['complete']['distinct']==2 and i['desired_plan']['distinct']==1
    q=base[3].copy();v=base[0].copy();q[0,:,0]=.5;v[0,:,0]=0;good=p3.motion(q,v);assert good['coupling_candidate_supported'] and good['run_joint'][0][0]['ratio_status']=='ZERO_MOTION' and good['total_components']==18
    bad=p3.motion(base[3],np.zeros_like(base[0]));assert not bad['coupling_candidate_supported'] and bad['above_point5_count']==6 and bad['total_components']==18
    sig=p3.motion_record(np.zeros(3),np.ones(3));assert sig['ratio_status']=='INF' and sig['ratio'] is None
    return {'P03_memory_subcontrols':3,'M1_complete_distinct':i['complete']['distinct'],'M1_plan_distinct':i['desired_plan']['distinct'],'M2':{'total_components':18,'coupling_supported':True,'zero_motion_ratio_status':'ZERO_MOTION','explicit_INF_ratio_status':sig['ratio_status'],'INF_ratio':sig['ratio'],'INF_blocks':sig['blocks']},'M3':{'total_components':18,'coupling_supported':False,'above_point5':6}}


def overflow_control():
    # N14 supplementary pure memory finite values, derived RMS overflow.
    a=fake_arrays();a[0][0,0,0]=np.finfo(np.float64).max;assert np.all(np.isfinite(a[0]))
    try:p3.diagnostics(a,{})
    except FloatingPointError:return {'count':1,'fail_closed':True,'all_input_values_finite':True}
    raise AssertionError('derived overflow accepted')


def test_all(out):
    os.umask(0o077);out.mkdir(mode=0o700,exist_ok=False);original=zipfile.ZipFile.open;pre=[]
    def no_read(self,name,mode='r',pwd=None,*,force_zip64=False):
        if mode=='r':pre.append(str(name));raise AssertionError('read in fixture-only phase')
        return original(self,name,mode,pwd,force_zip64=force_zip64)
    zipfile.ZipFile.open=no_read
    try:cases=fixtures(out)
    finally:zipfile.ZipFile.open=original;(out/'construction-open-audit.json').write_bytes(enc({'read_attempts':pre}))
    assert pre==[];scores=[]
    for id in IDS:
        c=cases[id];d=c['dir'];obs=[];expected=c['opens'];pins={f.name:sha(f.read_bytes()) for f in d.iterdir() if f.is_file()}
        def tap(self,name,mode='r',pwd=None,*,force_zip64=False):
            n=name.filename if isinstance(name,zipfile.ZipInfo) else str(name)
            if mode=='r':obs.append(n);assert obs==expected[:len(obs)] and Path(self.filename)==c['path'],(id,'unexpected open',obs)
            return original(self,name,mode,pwd,force_zip64=force_zip64)
        zipfile.ZipFile.open=tap;rec=None
        try:rec=single_unit(c) if c['action']=='leaf-unit' else p3.run(c['path'],c['expected'],SH)
        finally:
            zipfile.ZipFile.open=original;(d/'open-audit.json').write_bytes(enc({'expected':expected,'observed':obs}))
            if rec is not None:(d/'receipt.json').write_bytes(enc(rec))
        ok=(rec['status'],rec['reason'])==(('ACCEPT_SOURCE_DIAGNOSTICS_ONLY',None) if REASONS[id] is None else ('DENY',REASONS[id])) and obs==expected and pins=={n:sha((d/n).read_bytes()) for n in pins}
        if id=='P03':
            ok=ok and rec['shape']==list(SH) and rec['numeric_values']==5*2*32*3 and rec['motion']['total_components']==18 and rec['motion']['coupling_candidate_supported'] and rec['identity']['complete']['distinct']==2 and rec['identity']['desired_plan']['distinct']==2 and all(j['abs_gt_1e-3_count']==32 for j in rec['torque_discrepancy']['desired_minus_constrained']['pooled_joint']) and all(j['abs_gt_1e-3_count']==64 for j in rec['torque_discrepancy']['measured_minus_constrained']['pooled_joint'])
            (d/'memory-subcontrols.json').write_bytes(enc(memory_controls()))
        if id=='N14':(d/'overflow-control.json').write_bytes(enc(overflow_control()))
        if id=='N13':ok=ok and rec['metadata_accepted'] and len(rec['opened'])==1 and rec['opened'][0]['open_returned']
        result={'id':id,'status':rec['status'],'reason':rec['reason'],'actual_opens':obs,'pass':ok};scores.append(result);(d/'score.json').write_bytes(enc(result));print(id,rec['status'],rec['reason'],obs,flush=True);assert ok,(id,result)
    assert len(scores)==21 and sum(len(q['actual_opens']) for q in scores)==31
    files=[{'file':p.relative_to(out).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in sorted(out.rglob('*')) if p.is_file()];n=sum(f['bytes'] for f in files);assert n<=8<<20 and max(f['bytes'] for f in files)<=1<<20
    (out/'summary.json').write_bytes(enc({'case_count':21,'passed':21,'accepts':3,'denials':18,'artificial_member_opens':31,'pure_memory_subcontrols':{'P03':3,'N14':1},'true_source_opens':0,'scores':scores,'files':files,'file_bytes_before_summary':n}));print('21/21 artificial, 31 synthetic member opens; no true source')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True,type=Path);a=ap.parse_args();test_all(a.out)
