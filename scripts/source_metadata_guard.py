#!/usr/bin/env python3
"""SRC-G01: pinned metadata-only ZIP admission. No leaf/member extraction."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import zipfile

SCHEMA='GENESIS.source-metadata.v1'
HEX64=re.compile(r'[0-9a-f]{64}\Z')
CRC=re.compile(r'[0-9a-f]{8}\Z')
PART=re.compile(r'[A-Za-z0-9_. -]+\Z')
DEVICE={'CON','PRN','AUX','NUL'}|{f'{x}{i}' for x in ('COM','LPT') for i in range(1,10)}
LIMITS=('archive_bytes','container_declared_bytes','entry_bytes','entries','depth','child_count','child_bytes')
MANIFEST_CAP=1<<20

class Denied(ValueError):
    def __init__(self,code,detail=''):
        super().__init__(code+': '+detail);self.code=code;self.detail=detail

def need(ok,code,detail=''):
    if not ok:raise Denied(code,detail)
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canonical_json(obj):return (json.dumps(obj,ensure_ascii=True,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()

def unique_pairs(pairs):
    r={}
    for k,v in pairs:
        need(k not in r,'manifest_duplicate_key',k);r[k]=v
    return r

def parse_manifest(raw):
    need(len(raw)<=MANIFEST_CAP,'manifest_cap')
    def bad_constant(v):raise Denied('manifest_nonfinite',v)
    try:return json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=bad_constant)
    except (json.JSONDecodeError,UnicodeDecodeError) as e:raise Denied('manifest_json',str(e)) from e

def keys(obj,expected):need(isinstance(obj,dict) and set(obj)==set(expected),'manifest_shape',','.join(expected))
def uint(v):return type(v) is int and v>=0

def name_path(name,directory):
    need(isinstance(name,str) and bool(name),'path','empty/non-string')
    need(name.endswith('/')==directory,'path_tail',name)
    core=name[:-1] if directory else name
    parts=core.split('/')
    for part in parts:
        need(bool(PART.fullmatch(part)) and part not in ('.','..') and not(part.startswith(' ') or part.endswith((' ','.'))),'path',name)
        stem=part.split('.',1)[0].rstrip(' .').upper();need(stem not in DEVICE,'device_path',name)
    return core,parts

class Registry:
    """Canonical namespace including all implicit ancestors; no normalization."""
    def __init__(self):self.raw=set();self.prefixes={};self.actual=set()
    def add(self,name,directory):
        core,parts=name_path(name,directory)
        need(name not in self.raw,'duplicate_entry',name);self.raw.add(name)
        need(core not in self.actual,'file_dir_collision',core);self.actual.add(core)
        for i in range(1,len(parts)+1):
            p='/'.join(parts[:i]);fold=p.casefold()
            need(fold not in self.prefixes or self.prefixes[fold]==p,'case_alias',p);self.prefixes[fold]=p
        return core

def ancestors(names):
    out=set()
    for n in names:
        p=n.split('/')
        out.update('/'.join(p[:i]) for i in range(1,len(p)))
    return out

def check_tree(files,dirs):
    fs=set(files);ds={n[:-1] for n in dirs}
    need(not fs&ds,'file_dir_collision')
    need(not fs&ancestors(fs|ds),'file_as_ancestor')
    needed=ancestors(fs)
    need(ds<=needed,'orphan_directory',','.join(sorted(ds-needed)))


def manifest_node(node,limits,depth=0,state=None):
    if state is None:state={'children':0,'child_bytes':0}
    need(depth<=limits['depth'],'depth_cap')
    keys(node,('files','optional_dirs','children'))
    need(all(isinstance(node[k],list) for k in ('files','optional_dirs','children')),'manifest_list')
    reg=Registry();files={};dirs=set();total=0
    need(len(node['files'])+len(node['optional_dirs'])<=limits['entries'],'entry_cap')
    for f in node['files']:
        keys(f,('path','bytes','compressed_bytes','crc32'))
        reg.add(f['path'],False)
        need(uint(f['bytes']) and uint(f['compressed_bytes']) and isinstance(f['crc32'],str) and bool(CRC.fullmatch(f['crc32'])),'manifest_file_metadata',str(f['path']))
        need(f['bytes']<=limits['entry_bytes'] and f['compressed_bytes']<=limits['archive_bytes'],'entry_bytes_cap',f['path'])
        files[f['path']]=f;total+=f['bytes']
    for d in node['optional_dirs']:reg.add(d,True);dirs.add(d)
    check_tree(files,dirs);need(total<=limits['container_declared_bytes'],'container_cap')
    children={}
    for c in node['children']:
        keys(c,('path','sha256','container'))
        path=c['path'];need(isinstance(path,str) and path in files and path not in children,'manifest_child_path',str(path))
        need(isinstance(c['sha256'],str) and bool(HEX64.fullmatch(c['sha256'])),'manifest_child_sha',path)
        state['children']+=1;state['child_bytes']+=files[path]['bytes']
        need(state['children']<=limits['child_count'] and state['child_bytes']<=limits['child_bytes'],'child_cap')
        need(files[path]['bytes']<=limits['archive_bytes'],'child_archive_cap',path)
        children[path]=(c['sha256'],manifest_node(c['container'],limits,depth+1,state))
    return files,dirs,children

def validate_manifest(raw,source_sha):
    doc=parse_manifest(raw);keys(doc,('schema','root_sha256','limits','root'))
    need(doc['schema']==SCHEMA,'manifest_schema')
    need(isinstance(doc['root_sha256'],str) and HEX64.fullmatch(doc['root_sha256']) and doc['root_sha256']==source_sha,'manifest_source_sha')
    limits=doc['limits'];keys(limits,LIMITS)
    need(all(uint(limits[k]) for k in LIMITS),'manifest_limits')
    need(limits['depth']<=1 and limits['archive_bytes']>0 and limits['entries']>0,'manifest_limits')
    return limits,manifest_node(doc['root'],limits)


def raw_entry(a):
    return {'path':a.filename,'original_path':a.orig_filename,'is_dir':a.is_dir(),'bytes':a.file_size,'compressed_bytes':a.compress_size,'crc32':f'{a.CRC:08x}','create_system':a.create_system,'external_attr':a.external_attr,'flag_bits':a.flag_bits,'compression_type':a.compress_type}

def check_type(info):
    name=info.filename;directory=info.is_dir();mode=stat.S_IFMT(info.external_attr>>16);dos_dir=bool(info.external_attr&0x10)
    need(mode!=stat.S_IFLNK,'symlink',name)
    if directory:
        need(mode==stat.S_IFDIR or (mode==0 and dos_dir),'directory_type',name)
        need((info.file_size,info.compress_size,info.CRC)==(0,0,0),'directory_metadata',name)
    else:
        need(mode in (0,stat.S_IFREG) and not dos_dir,'file_type',name)


def inspect(z,node,limits,receipt,path,depth=0,state=None):
    if state is None:state={'count':0,'bytes':0}
    expect,dirs,children=node;infos=z.infolist();rec={'container':path,'depth':depth,'raw_entries':[raw_entry(a) for a in infos],'status':'PENDING'};receipt['containers'].append(rec)
    need(depth<=limits['depth'],'depth_cap',path)
    need(len(infos)<=limits['entries'],'entry_cap',path)
    # Phase 1: every raw entry, including directories, is path/alias/security
    # checked before classifying or allowing a child open.
    reg=Registry();total=0
    for a in infos:
        need(a.orig_filename==a.filename and '\x00' not in a.orig_filename,'raw_name_truncated',a.orig_filename)
        reg.add(a.filename,a.is_dir())
        need(not(a.flag_bits&1),'encrypted_entry',a.filename)
        need(a.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),'compression_type',a.filename)
        need(uint(a.file_size) and uint(a.compress_size) and a.file_size<=limits['entry_bytes'] and a.compress_size<=limits['archive_bytes'],'entry_bytes_cap',a.filename)
        total+=a.file_size
    need(total<=limits['container_declared_bytes'],'container_cap',path)
    # Phase 2: true type then exact file metadata and explicitly allowed dirs.
    gotfiles={};gotdirs=set()
    for a in infos:
        check_type(a)
        if a.is_dir():gotdirs.add(a.filename)
        else:gotfiles[a.filename]=a
    check_tree(gotfiles,gotdirs)
    need(gotdirs<=dirs,'unexpected_directory',','.join(sorted(gotdirs-dirs)))
    need(set(gotfiles)==set(expect),'file_set',f'extra={sorted(set(gotfiles)-set(expect))}; missing={sorted(set(expect)-set(gotfiles))}')
    for n,a in gotfiles.items():
        f=expect[n];need((a.file_size,a.compress_size,f'{a.CRC:08x}')==(f['bytes'],f['compressed_bytes'],f['crc32']),'file_metadata',n)
    rec.update({'file_count':len(gotfiles),'directory_count':len(gotdirs),'files':sorted(gotfiles),'directories':sorted(gotdirs),'declared_direct_bytes':total,'status':'PARENT_METADATA_ACCEPT'})
    # No child can be read until all of the parent's metadata/type/scope gates pass.
    for n,(expected_sha,child) in children.items():
        a=gotfiles[n];state['count']+=1;state['bytes']+=a.file_size
        need(state['count']<=limits['child_count'] and state['bytes']<=limits['child_bytes'] and a.file_size<=limits['archive_bytes'],'child_cap',n)
        op={'container':path,'member':n,'kind':'declared_child_container','declared_bytes':a.file_size,'status':'OPEN_ATTEMPT'};receipt['opens'].append(op)
        try:
            with z.open(a,'r') as f:
                data=f.read(a.file_size+1)
                need(len(data)==a.file_size and f.read(1)==b'','child_length_eof',n)
            # ZipExtFile complete read enforces CRC; explicit digest before parse.
            op.update({'actual_bytes':len(data),'sha256':digest(data),'status':'CHILD_BYTES_READ'})
            need(op['sha256']==expected_sha,'child_sha',n)
            with zipfile.ZipFile(io.BytesIO(data),'r') as nested:inspect(nested,child,limits,receipt,path+'!'+n,depth+1,state)
            op['status']='CHILD_METADATA_ACCEPT'
        except (zipfile.BadZipFile,EOFError,RuntimeError,NotImplementedError) as e:
            raise Denied('child_bad_zip',n+': '+str(e)) from e
    rec['status']='ACCEPT'


def regular(p):
    need(p.is_file() and not p.is_symlink(),'source_file_type',p.name)

def admit(source,manifest,source_sha,manifest_sha):
    """Always returns a typed receipt for controlled failures. No stdout/raw leaf."""
    source=Path(source);manifest=Path(manifest)
    rec={'schema':'GENESIS.source-metadata.receipt.v1','checker_sha256':sha(Path(__file__)),'requested_source_sha256':source_sha,'requested_manifest_sha256':manifest_sha,'source_sha256':None,'manifest_sha256':None,'source_bytes':None,'containers':[],'opens':[],'leaf_opens':0,'status':'DENY','reason':None,'detail':None}
    try:
        need(isinstance(source_sha,str) and HEX64.fullmatch(source_sha) and isinstance(manifest_sha,str) and HEX64.fullmatch(manifest_sha),'pin_format')
        regular(source);regular(manifest);need(manifest.stat().st_size<=MANIFEST_CAP,'manifest_cap')
        with open(manifest,'rb') as mf:raw=mf.read(MANIFEST_CAP+1)
        need(len(raw)<=MANIFEST_CAP,'manifest_cap');rec['manifest_sha256']=digest(raw);need(rec['manifest_sha256']==manifest_sha,'manifest_pin')
        limits,node=validate_manifest(raw,source_sha);rec['limits']=limits
        rec['source_bytes']=source.stat().st_size;need(rec['source_bytes']<=limits['archive_bytes'],'archive_cap')
        rec['source_sha256']=sha(source);need(rec['source_sha256']==source_sha,'source_pin')
        with zipfile.ZipFile(source,'r') as z:inspect(z,node,limits,rec,'root')
        rec['status']='ACCEPT'
    except Denied as e:rec['reason']=e.code;rec['detail']=e.detail
    except (OSError,zipfile.BadZipFile,EOFError,RuntimeError,NotImplementedError,UnicodeDecodeError,ValueError) as e:rec['reason']='read_or_archive_error';rec['detail']=str(e)
    finally:
        # A failed source can have no original hash (bad manifest/type/cap). In
        # that case do not expand/re-hash a source rejected at preflight.
        try:
            if rec['manifest_sha256'] is not None:
                rec['manifest_after_sha256']=sha(manifest)
                need(rec['manifest_after_sha256']==rec['manifest_sha256'],'source_changed','manifest')
            if rec['source_sha256'] is not None:
                rec['source_after_sha256']=sha(source)
                need(rec['source_after_sha256']==rec['source_sha256'],'source_changed','archive')
        except (Denied,OSError) as e:
            rec['status']='DENY';rec['reason']='source_changed';rec['detail']=str(e)
    rec['child_open_count']=len(rec['opens'])
    rec['file_count']=sum(c.get('file_count',0) for c in rec['containers'])
    rec['directory_count']=sum(c.get('directory_count',0) for c in rec['containers'])
    return rec


def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser();ap.add_argument('--source',required=True,type=Path);ap.add_argument('--manifest',required=True,type=Path);ap.add_argument('--source-sha256',required=True);ap.add_argument('--manifest-sha256',required=True);ap.add_argument('--receipt',required=True,type=Path);a=ap.parse_args()
    # Reserved receipt path cannot overwrite or mutate source/manifest.
    with open(a.receipt,'xb') as f:
        r=admit(a.source,a.manifest,a.source_sha256,a.manifest_sha256);f.write(canonical_json(r))
    print(r['status'],r['reason'] or 'exact metadata only');return 0 if r['status']=='ACCEPT' else 1

if __name__=='__main__':raise SystemExit(main())
