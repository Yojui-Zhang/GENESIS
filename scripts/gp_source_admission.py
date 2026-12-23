#!/usr/bin/env python3
"""Fixed six-GP transport and flat NPZ CENTRAL metadata-only admission.
No NPY open or model/data loading path exists in this program. Production CLI
only accepts the independently frozen source manifest, via its hard SHA pin."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import zipfile
import zlib

BASE=Path(__file__).resolve().parents[1]
MANIFEST=BASE/'docs/I1_GP_SOURCE_MANIFEST.json'
PIN='394f5f965c6076baa6ed273f8c37618968420ea121ce96e0b820e05c20696e06'
ROOTS=('GPs_training.npz','GPs_validation.npz','GPs_test_iid.npz','GPs_test_transfer_1.npz','GPs_test_transfer_2.npz','GPs_test_transfer_3.npz')
LEAVES=('measured_velocities.npy','constrained_torques.npy','measured_torques.npy','measured_angles.npy','desired_torques.npy')
OUTER=ROOTS+('MANIFEST.TXT',)
IDS=(194545,194544,194551,194557,194542,194558)
SPLITS=('train','validation','test_iid','test_transfer_1','test_transfer_2','test_transfer_3')
COUNTS=(38,3,9,9,9,9)
MIB=1<<20; ROOT_CAP=64*MIB; LEAF_CAP=13*MIB; WRAPPER_CAP=100*MIB; DISK_CAP=384*MIB
SIMPLE=re.compile(r'[A-Za-z0-9_.-]+\Z')
DEVICE={'CON','PRN','AUX','NUL'}|{f'{x}{i}' for x in ('COM','LPT') for i in range(1,10)}

class Denied(ValueError):
    def __init__(self,reason,detail=''):
        super().__init__(reason+': '+detail);self.reason=reason;self.detail=detail

def need(ok,reason,detail=''):
    if not ok:raise Denied(reason,detail)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def jsonbytes(obj):return (json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def pinhex(s,n):return isinstance(s,str) and len(s)==n and all(c in '0123456789abcdef' for c in s)
def positive(v):return type(v) is int and v>0

def hashes(path):
    s=hashlib.sha256();m=hashlib.md5(usedforsecurity=False);n=0
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(MIB),b''):s.update(b);m.update(b);n+=len(b)
    return {'bytes':n,'sha256':s.hexdigest(),'md5':m.hexdigest()}

def safe_file(path):need(path.is_file() and not path.is_symlink(),'source_type',path.name)
def keys(obj,required):need(isinstance(obj,dict) and set(obj)==set(required),'manifest_shape')
def names(records,key,expected):
    need(isinstance(records,list) and all(isinstance(x,dict) and key in x and isinstance(x[key],str) for x in records),'manifest_shape')
    vals=[x[key] for x in records];need(len(vals)==len(expected) and set(vals)==set(expected),'manifest_names')

def load_spec(raw,expected_sha):
    need(len(raw)<=MIB and pinhex(expected_sha,64) and digest(raw)==expected_sha,'manifest_pin')
    def pairs(items):
        d={}
        for k,v in items:
            need(k not in d,'manifest_duplicate_key',k);d[k]=v
        return d
    def bad(v):raise Denied('manifest_nonfinite',v)
    try:j=json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)
    except (json.JSONDecodeError,UnicodeDecodeError) as e:raise Denied('manifest_json',str(e)) from e
    keys(j,('schema','doi','license','metadata_provenance','transport','roots'))
    need(j['schema']=='GENESIS.gp-selected6.source-metadata.v1' and j['doi']=='10.17617/3.ZT6K7P' and j['license']=='CC0','manifest_identity')
    names(j['roots'],'filename',ROOTS);need(tuple(x['filename'] for x in j['roots'])==ROOTS,'manifest_names')
    for i,r in enumerate(j['roots']):
        keys(r,('filename','official_file_id','bytes','official_md5','sha256','split','nominal_trajectories','leaves'))
        need(r['official_file_id']==IDS[i] and r['split']==SPLITS[i] and r['nominal_trajectories']==COUNTS[i],'manifest_identity')
        need(positive(r['bytes']) and r['bytes']<=ROOT_CAP and pinhex(r['sha256'],64) and pinhex(r['official_md5'],32),'manifest_root_pin')
        names(r['leaves'],'name',LEAVES)
        for e in r['leaves']:
            keys(e,('name','rawname','bytes','compressed_bytes','crc32','compression_method','system','external_attr_hex','flags'))
            need(e['name']==e['rawname'] and positive(e['bytes']) and e['bytes']<=LEAF_CAP and e['compressed_bytes']==e['bytes'] and pinhex(e['crc32'],8),'manifest_leaf_fields')
            need((e['compression_method'],e['system'],e['external_attr_hex'],e['flags'])==(0,3,'01800000',0),'manifest_leaf_format')
        need(sum(e['bytes'] for e in r['leaves'])<=ROOT_CAP,'manifest_leaf_cap')
    t=j['transport'];keys(t,('filename','bytes','sha256','entries'));need(t['filename']=='Edmond_GP_selected6_official.zip' and positive(t['bytes']) and t['bytes']<=WRAPPER_CAP and pinhex(t['sha256'],64),'manifest_transport_pin');names(t['entries'],'name',OUTER)
    byname={r['filename']:r for r in j['roots']}
    for e in t['entries']:
        keys(e,('name','rawname','bytes','compressed_bytes','crc32','compression_method','system','external_attr_hex','flags','read_scope'))
        need(e['rawname']==e['name'] and positive(e['bytes']) and positive(e['compressed_bytes']) and e['compressed_bytes']<=WRAPPER_CAP and pinhex(e['crc32'],8),'manifest_transport_fields')
        need((e['compression_method'],e['system'],e['external_attr_hex'],e['flags'])==(8,0,'00000000',2056),'manifest_transport_format')
        if e['name']=='MANIFEST.TXT':need(e['bytes']==388 and e['read_scope']=='metadata_only_never_open','manifest_transport_scope')
        else:need(e['bytes']==byname[e['name']]['bytes'] and e['read_scope']=='opaque_npz_transport_only','manifest_transport_scope')
    need(2*t['bytes']+sum(r['bytes'] for r in j['roots'])<=DISK_CAP,'manifest_disk_cap');return j


def entry(a):
    return {'name':a.filename,'rawname':a.orig_filename,'bytes':a.file_size,'compressed_bytes':a.compress_size,'crc32':f'{a.CRC:08x}','compression_method':a.compress_type,'system':a.create_system,'external_attr_hex':f'{a.external_attr:08x}','flags':a.flag_bits}


def raw_name(a):
    n=a.filename
    need(not a.is_dir(),'directory',n)
    need(a.orig_filename==n and '\0' not in a.orig_filename and bool(SIMPLE.fullmatch(n)) and n not in ('.','..') and not n.endswith('.') and n.split('.',1)[0].upper() not in DEVICE,'path',n)
    return n


def central(z,expected,phase,rec):
    # First list and check every raw entry. No member is ever read here.
    got=z.infolist();rec['entries']=[entry(a) for a in got];exact={};fold=set()
    for a in got:
        n=raw_name(a);need(n not in exact,'duplicate',n);need(n.casefold() not in fold,'alias',n);fold.add(n.casefold());exact[n]=a
        cap=LEAF_CAP if phase=='flat' else ROOT_CAP if n!='MANIFEST.TXT' else MIB
        need(0<a.file_size<=cap and 0<a.compress_size<=(cap if phase=='flat' else WRAPPER_CAP),phase+'_cap',n)
        mode=stat.S_IFMT(a.external_attr>>16);need(mode==0 and not a.external_attr&0x10,phase+'_type',n)
        fmt=(a.compress_type,a.create_system,a.external_attr,a.flag_bits)
        need(fmt==((0,3,0x01800000,0) if phase=='flat' else (8,0,0,2056)),phase+'_format',n)
    exp={e['name']:e for e in expected};need(len(exact)==len(exp) and set(exact)==set(exp),'file_set')
    for n,a in exact.items():
        actual=entry(a);e=exp[n]
        need(all(actual[k]==e[k] for k in actual),'file_metadata',n)
    need(sum(a.file_size for a in got)<=(ROOT_CAP if phase=='flat' else DISK_CAP),'flat_cap' if phase=='flat' else 'transport_cap')
    rec['entry_count']=len(exact);return exact


def root_identity(actual,r):
    need(actual['bytes']==r['bytes'],'root_size',r['filename']);need(actual['sha256']==r['sha256'],'root_sha',r['filename']);need(actual['md5']==r['official_md5'],'root_md5',r['filename'])


def verify_flat(path,r,rec):
    path=Path(path);safe_file(path);need(path.stat().st_size<=ROOT_CAP,'root_cap');before=hashes(path);rec['before']=before
    try:
        root_identity(before,r)
        with zipfile.ZipFile(path,'r') as z:central(z,r['leaves'],'flat',rec)
    finally:
        rec['after']=hashes(path);need(before==rec['after'],'source_changed',path.name)


def metadata_phase(directory,spec,receipt):
    directory=Path(directory)
    for r in spec['roots']:
        rr={'root':r['filename'],'scope':'central_only','status':'PENDING'};receipt['roots'].append(rr)
        verify_flat(directory/r['filename'],r,rr);rr['status']='ACCEPT'
    receipt['npz_count']=len(receipt['roots']);receipt['leaf_metadata_count']=sum(r['entry_count'] for r in receipt['roots'])


def transport_phase(path,spec,out,receipt):
    path=Path(path);out=Path(out);safe_file(path);t=spec['transport'];need(path.stat().st_size<=WRAPPER_CAP,'transport_cap');before=hashes(path);receipt['transport_before']=before
    try:
        need(before['bytes']==t['bytes'],'transport_size');need(before['sha256']==t['sha256'],'transport_sha')
        tr={};receipt['transport_metadata']=tr
        with zipfile.ZipFile(path,'r') as z:
            exact=central(z,t['entries'],'transport',tr) # every entry before any open
            for r in spec['roots']:
                n=r['filename'];a=exact[n];op={'name':n,'read_scope':'opaque_npz_transport_only','status':'OPEN_ATTEMPT'};receipt['opened_transport_members'].append(op)
                ss=hashlib.sha256();mm=hashlib.md5(usedforsecurity=False);crc=0;count=0
                try:
                    with z.open(a,'r') as stream,open(out/n,'xb') as output:
                        while count<a.file_size:
                            b=stream.read(min(MIB,a.file_size-count+1))
                            need(b and count+len(b)<=a.file_size,'transport_length',n);need(output.write(b)==len(b),'transport_write',n)
                            count+=len(b);ss.update(b);mm.update(b);crc=zlib.crc32(b,crc)
                        need(not stream.read(1),'transport_length',n)
                    need(count==a.file_size and crc==a.CRC,'transport_read',n)
                except (zipfile.BadZipFile,EOFError,zlib.error,RuntimeError,NotImplementedError,OSError) as e:raise Denied('transport_read',n+': '+str(e)) from e
                actual={'bytes':count,'sha256':ss.hexdigest(),'md5':mm.hexdigest()};op.update({'actual':actual,'crc32':f'{crc:08x}','status':'STREAM_COMPLETE'})
                root_identity(actual,r);need(hashes(out/n)==actual,'transport_write',n);op['status']='ACCEPT'
        receipt['npz_count']=len(receipt['opened_transport_members'])
    finally:
        receipt['transport_after']=hashes(path);need(before==receipt['transport_after'],'source_changed',path.name)


def run(action,spec,source,out=None):
    rec={'schema':'GENESIS.gp-selected6.admission-receipt.v1','checker_sha256':hashes(Path(__file__))['sha256'],'phase':action,'roots':[],'opened_transport_members':[],'status':'DENY','reason':None,'detail':None,'npy_open_calls_by_design':0,'manifest_leaf_opens_by_design':0}
    try:
        if action=='transport':transport_phase(source,spec,out,rec)
        elif action=='metadata':metadata_phase(source,spec,rec)
        elif action=='flat-artificial-unit':
            # Only tests call this function, no production CLI option for it.
            rr={'root':spec['filename'],'scope':'central_only','status':'PENDING'};rec['roots'].append(rr);verify_flat(source,spec,rr);rr['status']='ACCEPT'
        else:raise Denied('action')
        rec['status']='ACCEPT'
    except Denied as e:rec.update(reason=e.reason,detail=e.detail)
    except (OSError,zipfile.BadZipFile,ValueError,EOFError) as e:rec.update(reason='archive_error',detail=str(e))
    return rec


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser();p.add_argument('phase',choices=('transport','metadata'));p.add_argument('--source',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    # P1/P2 permissions are duties of the orchestrating reviewer. CLI can never
    # decode NPY, cannot accept a substitute production manifest or external URL.
    safe_file(MANIFEST);raw=MANIFEST.read_bytes();spec=load_spec(raw,PIN);a.out.mkdir(mode=0o700,exist_ok=False)
    r=run(a.phase,spec,a.source,a.out if a.phase=='transport' else None);r['manifest_sha256']=PIN;need(digest(MANIFEST.read_bytes())==PIN,'manifest_changed')
    with open(a.out/'receipt.json','xb') as f:f.write(jsonbytes(r))
    print(r['status'],r['reason'] or 'exact metadata/transport only');return 0 if r['status']=='ACCEPT' else 1

if __name__=='__main__':raise SystemExit(main())
