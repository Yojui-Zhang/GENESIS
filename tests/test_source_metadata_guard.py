"""SRC-G01 fixed artificial metadata-only matrix. Never loads a true archive."""
import argparse
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import struct
import sys
import warnings
import zipfile

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('guard',ROOT/'scripts/source_metadata_guard.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
LIMITS={'archive_bytes':2<<20,'container_declared_bytes':2<<20,'entry_bytes':1<<20,'entries':64,'depth':1,'child_count':4,'child_bytes':2<<20}
LEAF=b'opaque artificial leaf; must never be read by metadata guard'


def file(name,data=LEAF,**kw):return (name,data,stat.S_IFREG|0o600,False,zipfile.ZIP_STORED,kw.get('duplicate',False))
def directory(name,*,data=b'',mode=stat.S_IFDIR|0o700,dos=False,compression=zipfile.ZIP_STORED):return (name,data,mode,dos,compression,False)
def entry(name,data,mode,dos=False,compression=zipfile.ZIP_STORED):return (name,data,mode,dos,compression,False)
def archive(entries):
    out=io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',UserWarning)
        with zipfile.ZipFile(out,'w') as z:
            for name,data,mode,dos,compression,_ in entries:
                v=zipfile.ZipInfo(name,date_time=(2020,1,1,0,0,0));v.create_system=3;v.external_attr=(mode<<16)|(0x10 if dos else 0);v.compress_type=compression
                z.writestr(v,data)
    return out.getvalue()

def node(blob,*,dirs=(),children=()):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        fs=[{'path':a.filename,'bytes':a.file_size,'compressed_bytes':a.compress_size,'crc32':f'{a.CRC:08x}'} for a in z.infolist() if not a.is_dir()]
    return {'files':fs,'optional_dirs':list(dirs),'children':list(children)}

def child(path,data,sub):return {'path':path,'sha256':g.digest(data),'container':sub}
def doc(blob,n):return {'schema':g.SCHEMA,'root_sha256':g.digest(blob),'limits':LIMITS.copy(),'root':n}

def patch(blob,which,offset,fmt,val):
    b=bytearray(blob);start=0
    for _ in range(which+1):
        z=b.index(b'PK\x01\x02',start);start=z+46
    struct.pack_into(fmt,b,z+offset,val);return bytes(b)


def fixture_cases():
    result=[]
    def case(id,blob,n,reason=None,opens=(),raw_manifest=None):result.append((id,blob,n,reason,list(opens),raw_manifest))
    flat=archive([file('plain.bin'),file('empty.bin',b'')]);case('P1',flat,node(flat))
    implicit=archive([file('payload/x.dat')]);explicit=archive([directory('payload/'),file('payload/x.dat')]);base=node(implicit,dirs=['payload/'])
    case('P2',implicit,base);case('P3',explicit,base)
    deep=archive([directory('alpha/beta/'),file('alpha/beta/x.dat')]);case('P4',deep,node(deep,dirs=['alpha/','alpha/beta/']))
    child_explicit=archive([directory('nested/'),file('nested/opaque.dat')]);sub=node(child_explicit,dirs=['nested/']);wrap='wrapper/child.zip'
    outer=archive([directory('wrapper/'),file(wrap,child_explicit)]);n=node(outer,dirs=['wrapper/'],children=[child(wrap,child_explicit,sub)])
    case('P5',outer,n,opens=[wrap])
    child_implicit=archive([file('inner/opaque.dat')]);sub2=node(child_implicit,dirs=['inner/']);outer2=archive([file('child.zip',child_implicit),file('not-a-container.zip',b'raw leaf, not actually ZIP')]);n2=node(outer2,children=[child('child.zip',child_implicit,sub2)]);case('P6',outer2,n2,opens=['child.zip'])
    # exact file/dir sets and metadata failures
    case('N1a',archive([directory('payload/'),file('payload/x.dat'),file('z.dat')]),base,'file_set')
    case('N1b',archive([directory('wrapper/'),file(wrap,child_explicit),file('unexpected.dat')]),n,'file_set')
    case('N2',archive([]),base,'file_set')
    for id,key in [('N3','bytes'),('N4','compressed_bytes'),('N5','crc32')]:
        bad=copy.deepcopy(base);bad['files'][0][key]=('00000000' if key=='crc32' else bad['files'][0][key]+1);case(id,implicit,bad,'file_metadata')
    case('N6',explicit,node(implicit),'unexpected_directory')
    # dir bytes, compressed-only, CRC, typing
    case('N7',archive([directory('payload/',data=b'x'),file('payload/x.dat')]),base,'directory_metadata')
    case('N8',archive([directory('payload/',compression=zipfile.ZIP_DEFLATED),file('payload/x.dat')]),base,'directory_metadata')
    case('N9',patch(explicit,0,16,'<I',123),base,'directory_metadata')
    case('N10a',archive([directory('payload/',mode=stat.S_IFREG|0o600),file('payload/x.dat')]),base,'directory_type')
    case('N10b',archive([directory('payload/',mode=stat.S_IFREG|0o600,dos=True),file('payload/x.dat')]),base,'directory_type')
    case('N11',archive([entry('payload/x.dat',b'target',stat.S_IFLNK|0o777)]),base,'symlink')
    case('N12a',archive([entry('payload/x.dat',LEAF,stat.S_IFDIR|0o700)]),base,'file_type')
    case('N12b',archive([entry('payload/x.dat',LEAF,stat.S_IFREG|0o600,dos=True)]),base,'file_type')
    # raw namespace attacks independent of data payload / manifest original pins
    case('N13',archive([file('payload/x.dat'),file('payload/x.dat')]),base,'duplicate_entry')
    case('N14',archive([directory('payload/'),directory('payload/'),file('payload/x.dat')]),base,'duplicate_entry')
    case('N15',archive([file('../escape')]),base,'path')
    for suffix,name,reason in [('a','/abs','path'),('b','C:/drive','path'),('c','foo:bar','path'),('d','CON.txt','device_path'),('e','some/NUL.ext','device_path'),('f','some/COM9.any','device_path'),('g','some/LPT1.bin','device_path'),('h','CON .txt','device_path')]:case('N16'+suffix,archive([file(name)]),base,reason)
    case('N17',archive([file('a\\b')]),base,'path')
    case('N18a',archive([file('payload//x.dat')]),base,'path')
    case('N18b',archive([file('payload/./x.dat')]),base,'path')
    case('N18c',patch(implicit,0,46,'<B',0),base,'raw_name_truncated')
    case('N19a',archive([file('payload/x.dat'),file('payload/X.DAT')]),base,'case_alias')
    case('N19b',archive([file('Payload/x.dat'),file('payload/y.dat')]),base,'case_alias')
    case('N20a',archive([directory('payload/'),file('payload')]),base,'file_dir_collision')
    case('N20b',archive([file('payload'),file('payload/x.dat')]),base,'file_as_ancestor')
    bad=copy.deepcopy(base);bad['optional_dirs'].append('no-files/');case('N21',implicit,bad,'orphan_directory')
    bad=copy.deepcopy(base);bad['files'].append(copy.deepcopy(bad['files'][0]));case('N22a',implicit,bad,'duplicate_entry')
    raw=g.canonical_json(doc(implicit,base)).replace(b'"schema":',b'"schema":"shadow", "schema":',1);case('N22b',implicit,base,'manifest_duplicate_key',raw_manifest=raw)
    case('N23',patch(implicit,0,8,'<H',1),base,'encrypted_entry')
    case('N24a',patch(implicit,0,24,'<I',3<<20),base,'entry_bytes_cap')
    case('N24b',archive([file(f'f{i}',b'') for i in range(65)]),base,'entry_cap')
    multi=archive([file('a.dat',b''),file('b.dat',b''),file('c.dat',b'')]);changed=multi
    for j in range(3):changed=patch(changed,j,24,'<I',800000)
    case('N24c',changed,node(multi),'container_cap')
    smallcap=doc(implicit,base);smallcap['limits']['archive_bytes']=len(implicit)-1
    case('N24d',implicit,base,'archive_cap',raw_manifest=g.canonical_json(smallcap))
    bad=copy.deepcopy(n);bad['children'][0]['sha256']='0'*64;case('N25a',outer,bad,'child_sha',opens=[wrap])
    # A central CRC mismatch is detected during bounded read, before child SHA.
    badblob=patch(outer,1,16,'<I',123);bad=copy.deepcopy(n);bad['files'][0]['crc32']='0000007b';case('N25b',badblob,bad,'child_bad_zip',opens=[wrap])
    bad=copy.deepcopy(n);bad['children'][0]['container']['files'][0]['crc32']='00000000';case('N26',outer,bad,'file_metadata',opens=[wrap])
    corrupt=archive([file('child.zip',b'not-a-zip')]);bad=node(corrupt,children=[child('child.zip',b'not-a-zip',sub)]);case('N27',corrupt,bad,'child_bad_zip',opens=['child.zip'])
    bad=copy.deepcopy(n);bad['children'][0]['path']='not-there.zip';case('N28a',outer,bad,'manifest_child_path')
    mid=archive([file('lower.zip',child_implicit)]);outer3=archive([file('mid.zip',mid)]);midnode=node(mid,children=[child('lower.zip',child_implicit,sub2)]);bad=node(outer3,children=[child('mid.zip',mid,midnode)]);case('N28b',outer3,bad,'depth_cap')
    assert len({q[0].rstrip('abcdefghijklmnopqrstuvwxyz') for q in result if q[0][0]=='N'})==28 and len([q for q in result if q[0][0]=='P'])==6
    return result


def suite(out):
    os.umask(0o077);out.mkdir(mode=0o700,exist_ok=False);summ=[];orig=zipfile.ZipFile.open;passed=0
    for id,blob,n,reason,expect_open,raw in fixture_cases():
        d=out/id;d.mkdir(mode=0o700);src=d/'archive.zip';manifest=d/'manifest.json';receipt=d/'receipt.json';src.write_bytes(blob);manifest.write_bytes(g.canonical_json(doc(blob,n)) if raw is None else raw)
        sh=g.sha(src);mh=g.sha(manifest);observed=[];printed=io.StringIO()
        def instrument(self,name,mode='r',pwd=None,*,force_zip64=False):
            actual=name.filename if isinstance(name,zipfile.ZipInfo) else str(name)
            if mode=='r':
                observed.append(actual)
                # The fixture's independently frozen allowed open sequence. Do not
                # allow even reading an unselected opaque leaf if code regresses.
                if observed!=expect_open[:len(observed)]:raise AssertionError(f'UNEXPECTED OPEN {id} {observed}')
            return orig(self,name,mode,pwd,force_zip64=force_zip64)
        old=sys.argv;zipfile.ZipFile.open=instrument
        try:
            sys.argv=[str(g.__file__),'--source',str(src),'--manifest',str(manifest),'--source-sha256',sh,'--manifest-sha256',mh,'--receipt',str(receipt)]
            with contextlib.redirect_stdout(printed):rc=g.main()
        finally:
            sys.argv=old;zipfile.ZipFile.open=orig
        r=json.loads(receipt.read_text());prepost=(g.sha(src)==sh and g.sha(manifest)==mh)
        passed_case=(prepost and observed==expect_open and r['leaf_opens']==0 and r['child_open_count']==len(observed) and (r['status'],r['reason'],rc)==(('ACCEPT',None,0) if reason is None else ('DENY',reason,1)))
        (d/'instrument.json').write_bytes(g.canonical_json({'case':id,'expected_reason':reason,'observed_open':observed,'expected_open':expect_open,'source_sha256':sh,'manifest_sha256':mh,'source_manifest_unchanged':prepost,'cli_exit':rc,'stdout':printed.getvalue(),'pass':passed_case}))
        summ.append({'case':id,'reason':r['reason'],'status':r['status'],'child_opens':len(observed),'file_count':r['file_count'],'directory_count':r['directory_count'],'pass':passed_case})
        print(id,r['status'],r['reason'] or r['file_count'],observed,flush=True)
        if passed_case:passed+=1
        else:raise AssertionError(f'{id} unexpected outcome: {r["reason"]} != {reason}; raw receipt retained')
    p2=json.loads((out/'P2'/'receipt.json').read_text());p3=json.loads((out/'P3'/'receipt.json').read_text());assert p2['file_count']==p3['file_count']==1 and (p2['directory_count'],p3['directory_count'])==(0,1)
    records=[]
    for p in sorted(out.rglob('*')):
        if p.is_file():records.append({'path':p.relative_to(out).as_posix(),'bytes':p.stat().st_size,'sha256':g.sha(p)})
    total=sum(r['bytes'] for r in records);assert total<=8<<20 and max(r['bytes'] for r in records)<=1<<20
    report={'artificial_only':True,'positive_families':6,'negative_families':28,'cases':len(summ),'passed':passed,'child_opens':sum(x['child_opens'] for x in summ),'leaf_opens':0,'P2_P3_equal_file_count':1,'details':summ,'files':records,'bytes':total}
    (out/'summary.json').write_bytes(g.canonical_json(report));assert total+(out/'summary.json').stat().st_size<=8<<20
    print(f'{passed}/{len(summ)} artificial metadata-only cases passed; true leaf open count 0')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True,type=Path);a=p.parse_args();suite(a.out)
