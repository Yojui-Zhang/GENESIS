"""One fixed GP artifact-only matrix; no real source access, no NPY opens.
Fixture-only construction checks complete before any admission checker call.
"""
import argparse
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
import zlib

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('gp',ROOT/'scripts/gp_source_admission.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
IDS=('P01','P02','F01','F02','F03','F04','F05','F06','F07','F08','F09','F10','F11','F12','F13','F14','F15','F16','F17','F18','F19','M01','M02','M03','M04','T01','T02','T03','T04','T05','T06','T07','T08','T09','T10','T11','T12')
EXPECTED={
    'P01':None,'P02':None,'F01':'directory','F02':'file_set','F03':'file_set','F04':'duplicate','F05':'alias','F06':'path','F07':'path','F08':'flat_type','F09':'flat_type','F10':'flat_type','F11':'flat_format','F12':'flat_format','F13':'file_metadata','F14':'file_metadata','F15':'file_metadata','F16':'flat_cap','F17':'root_sha','F18':'root_md5','F19':'root_size','M01':'manifest_duplicate_key','M02':'manifest_names','M03':'manifest_names','M04':'manifest_pin','T01':'file_set','T02':'file_set','T03':'duplicate','T04':'transport_format','T05':'file_metadata','T06':'transport_sha','T07':'root_sha','T08':'transport_read','T09':'transport_cap','T10':'directory','T11':'path','T12':'transport_type'}
# Exact official *names and artificial profile format* only, never real bytes.
RN=('GPs_training.npz','GPs_validation.npz','GPs_test_iid.npz','GPs_test_transfer_1.npz','GPs_test_transfer_2.npz','GPs_test_transfer_3.npz')
LN=('measured_velocities.npy','constrained_torques.npy','measured_torques.npy','measured_angles.npy','desired_torques.npy')
OUTORDER=(4,1,5,3,0,2)
MAX_ART=2<<20
patch_evidence=[]


def enc(v):return (json.dumps(v,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def md5(b):return hashlib.md5(b,usedforsecurity=False).hexdigest()
def hashes(b):return {'bytes':len(b),'sha256':sha(b),'official_md5':md5(b)}
def info(name,raw,attr=0x01800000,method=zipfile.ZIP_STORED):return (name,raw,attr,method)

class Unseekable(io.BytesIO):
    def seek(self,*a):raise OSError('artificial nonseekable output')
    def seekable(self):return False


def roots_cd(blob):
    """Locate *one actual root EOCD* by synthetic no-comment contract.
    Never search a signature through a possibly nested stored data payload.
    Verify every root central record and corresponding local filename/offset.
    """
    end=len(blob)-22
    sig,disk,cd_disk,on_disk,total,cd_size,cd_start,comment=struct.unpack_from('<IHHHHIIH',blob,end)
    assert (sig,disk,cd_disk,comment)==(0x06054b50,0,0,0) and on_disk==total
    assert cd_start+cd_size==end and 0<=cd_start<end
    r=[];at=cd_start
    for i in range(total):
        assert struct.unpack_from('<I',blob,at)[0]==0x02014b50
        nl,xl,cl=struct.unpack_from('<HHH',blob,at+28);name=blob[at+46:at+46+nl]
        local=struct.unpack_from('<I',blob,at+42)[0];assert 0<=local<cd_start and struct.unpack_from('<I',blob,local)[0]==0x04034b50
        lnl,lxl=struct.unpack_from('<HH',blob,local+26);assert blob[local+30:local+30+lnl]==name
        r.append((name.decode('ascii'),at,local));at+=46+nl+xl+cl
    assert at==end
    return r


def patch_field(blob,name,field_offset,fmt,new,label):
    matches=[x for x in roots_cd(blob) if x[0]==name];assert len(matches)==1;_,pos,local=matches[0]
    off=pos+field_offset;old=struct.unpack_from(fmt,blob,off)[0];assert old!=new
    out=bytearray(blob);struct.pack_into(fmt,out,off,new);out=bytes(out)
    assert roots_cd(out)==roots_cd(blob) and out[:off]==blob[:off] and out[off+struct.calcsize(fmt):]==blob[off+struct.calcsize(fmt):] and struct.unpack_from(fmt,out,off)[0]==new
    patch_evidence.append({'label':label,'target':name,'root_central':pos,'local':local,'offset':off,'old':old,'new':new,'before_sha256':sha(blob),'after_sha256':sha(out)})
    return out


def archive(items,outer=False):
    f=Unseekable() if outer else io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',UserWarning)
        with zipfile.ZipFile(f,'w') as z:
            for n,b,attr,method in items:
                a=zipfile.ZipInfo(n,date_time=(2020,1,1,0,0,0));a.create_system=0 if outer else 3;a.external_attr=attr;a.compress_type=method;z.writestr(a,b)
    result=f.getvalue()
    if outer:
        # zipfile nonseekable writes data-descriptor flag 8, valid descriptor.
        # Strict artificial official-like profile needs additional UTF8 bit and
        # external_attr=0. Patch only verified root records AND local flag.
        cd=roots_cd(result);assert [r[0] for r in cd]==[n for n,*_ in items]
        b=bytearray(result);changed=set()
        for (n,at,local),(_,_,attr,_) in zip(cd,items):
            old=struct.unpack_from('<H',b,at+8)[0];lo=struct.unpack_from('<H',b,local+6)[0]
            assert old==lo==8
            struct.pack_into('<H',b,at+8,2056);struct.pack_into('<H',b,local+6,2056);changed.update((at+8,at+9,local+6,local+7))
            if not n.endswith('/'):
                assert struct.unpack_from('<I',b,at+38)[0]==0x01800000
                struct.pack_into('<I',b,at+38,0);changed.update(range(at+38,at+42))
        result2=bytes(b);assert all(i in changed for i,(u,v) in enumerate(zip(result,result2)) if u!=v)
        assert roots_cd(result2)==cd;result=result2
    return result


def observed(blob):
    # Independent simple standard library central directory projection, not g.
    with zipfile.ZipFile(io.BytesIO(blob),'r') as z:
        return [{'name':a.filename,'rawname':a.orig_filename,'bytes':a.file_size,'compressed_bytes':a.compress_size,'crc32':format(a.CRC,'08x'),'compression_method':a.compress_type,'system':a.create_system,'external_attr_hex':format(a.external_attr,'08x'),'flags':a.flag_bits} for a in z.infolist()]


def flat_record(i,blob):
    return {'filename':RN[i],'official_file_id':(194545,194544,194551,194557,194542,194558)[i],**hashes(blob),'split':('train','validation','test_iid','test_transfer_1','test_transfer_2','test_transfer_3')[i],'nominal_trajectories':(38,3,9,9,9,9)[i],'leaves':observed(blob)}


def spec_for(rootrecords,outerblob):
    t=observed(outerblob)
    for row in t:row['read_scope']='metadata_only_never_open' if row['name']=='MANIFEST.TXT' else 'opaque_npz_transport_only'
    return {'schema':'GENESIS.gp-selected6.source-metadata.v1','doi':'10.17617/3.ZT6K7P','license':'CC0','metadata_provenance':'ARTIFICIAL ONLY no real data', 'roots':copy.deepcopy(rootrecords),'transport':{'filename':'Edmond_GP_selected6_official.zip','bytes':len(outerblob),'sha256':sha(outerblob),'entries':t}}


def different_fields(a,b):return {k for k in a if a[k]!=b[k]}| (set(b)-set(a))
def byname(records):return {r['name']:r for r in records}
def check_one_delta(actual,expected,leaf,fields):
    aa=byname(actual);bb=byname(expected);assert len(actual)==len(expected)==len(aa)==len(bb) and set(aa)==set(bb)
    assert all(aa[n]==bb[n] for n in aa if n!=leaf) and different_fields(aa[leaf],bb[leaf])==set(fields),(leaf,different_fields(aa[leaf],bb[leaf]),fields)


def prepare_all(out):
    cases={};base_items=[];root_blobs=[];rootrecs=[]
    for i in range(6):
        items=[info(n,f'ARTIFICIAL-OPAQUE-{i}-{j}'.encode()) for j,n in enumerate(LN)]
        base_items.append(items);b=archive(items);root_blobs.append(b);rootrecs.append(flat_record(i,b))
        assert len(rootrecs[-1]['leaves'])==5 and [r['name'] for r in rootrecs[-1]['leaves']]==list(LN)
        assert all((r['flags'],r['system'],r['external_attr_hex'],r['compression_method'],r['bytes']==r['compressed_bytes'])==(0,3,'01800000',0,True) for r in rootrecs[-1]['leaves'])
    outer_items=[info(RN[i],root_blobs[i],method=zipfile.ZIP_DEFLATED) for i in OUTORDER]+[info('MANIFEST.TXT',b'M'*388,method=zipfile.ZIP_DEFLATED)]
    outer=archive(outer_items,True);base=spec_for(rootrecs,outer)
    assert [r['name'] for r in base['transport']['entries']]==[RN[i] for i in OUTORDER]+['MANIFEST.TXT']
    for r in base['transport']['entries']:assert (r['flags'],r['system'],r['external_attr_hex'],r['compression_method'])==(2056,0,'00000000',8)
    def add(id,action,raw,expected,opened=(),manifest_pin=None):
        assert id in IDS and id not in cases
        d=out/id;d.mkdir(mode=0o700);m=d/'expected.json';mraw=expected if isinstance(expected,bytes) else enc(expected);m.write_bytes(mraw)
        if action=='metadata':
            src=d/'roots';src.mkdir();
            for name,b in zip(RN,raw):(src/name).write_bytes(b)
        elif action=='manifest':src=None
        else:src=d/'input.zip';src.write_bytes(raw)
        cases[id]={'id':id,'action':action,'raw':raw,'source':src,'manifest':m,'mpin':manifest_pin or sha(mraw),'expected':expected,'opened':list(opened),'dir':d}
    add('P01','metadata',root_blobs,base);add('P02','transport',outer,base,RN)
    x=base_items[0];br=rootrecs[0];leaf=LN[0]
    def fcase(id,b,r=None):
        if r is None:r=copy.deepcopy(br);r.update(hashes(b))
        add(id,'flat-artificial-unit',b,r)
    def first(item):return [item]+x[1:]
    fcase('F01',archive(x+[info('extra/',b'',(stat.S_IFDIR|0o700)<<16)]))
    fcase('F02',archive(x+[info('extra.npy',b'opaque')]))
    fcase('F03',archive(x[1:]));fcase('F04',archive(x+[x[0]]));fcase('F05',archive(x+[info(leaf.upper(),x[0][1])]))
    fcase('F06',archive(first(info('sub/'+leaf,x[0][1]))));fcase('F07',archive(first(info('../'+leaf,x[0][1]))))
    fcase('F08',archive(first(info(leaf,x[0][1],(stat.S_IFLNK|0o777)<<16))))
    fcase('F09',archive(first(info(leaf,x[0][1],(stat.S_IFIFO|0o600)<<16))))
    fcase('F10',archive(first(info(leaf,x[0][1],0x01800010))))
    fcase('F11',patch_field(root_blobs[0],leaf,8,'<H',1,'F11 encrypted bit'))
    fcase('F12',archive(first(info(leaf,x[0][1],method=zipfile.ZIP_DEFLATED))))
    fcase('F13',archive(first(info(leaf,x[0][1]+b'x'))));fcase('F14',archive(first(info(leaf,b'Z'+x[0][1][1:]))))
    fcase('F15',patch_field(root_blobs[0],leaf,20,'<I',len(x[0][1])+1,'F15 compressed size'))
    fcase('F16',patch_field(root_blobs[0],leaf,24,'<I',(13<<20)+1,'F16 declared cap'))
    for id,key,val in [('F17','sha256','0'*64),('F18','official_md5','0'*32),('F19','bytes',br['bytes']+1)]:
        r=copy.deepcopy(br);r[key]=val;fcase(id,root_blobs[0],r)
    raw=enc(base).replace(b'"schema":',b'"schema":"duplicate", "schema":',1);add('M01','manifest',None,raw)
    b=copy.deepcopy(base);b['roots'][1]=copy.deepcopy(b['roots'][0]);add('M02','manifest',None,b)
    b=copy.deepcopy(base);b['roots'][0]['leaves'][1]=copy.deepcopy(b['roots'][0]['leaves'][0]);add('M03','manifest',None,b)
    add('M04','manifest',None,base,manifest_pin='0'*64)
    # Keep expected outer fields baseline for preflight negatives, updating
    # only wrapper whole-file SHA/size to reach actual central metadata layer.
    def tcase(id,b,expect=None,opens=()):
        if expect is None:
            expect=copy.deepcopy(base);expect['transport']['sha256']=sha(b);expect['transport']['bytes']=len(b)
        add(id,'transport',b,expect,opens)
    tcase('T01',archive(outer_items+[info('extra.bin',b'extra',method=zipfile.ZIP_DEFLATED)],True))
    tcase('T02',archive(outer_items[1:],True));tcase('T03',archive(outer_items+[outer_items[0]],True))
    firstroot=RN[0];firstcrc=int(byname(base['transport']['entries'])[firstroot]['crc32'],16)
    tcase('T04',patch_field(outer,firstroot,8,'<H',8,'T04 exact flag'))
    tcase('T05',patch_field(outer,firstroot,16,'<I',firstcrc^1,'T05 exact central CRC mismatch'))
    b=copy.deepcopy(base);b['transport']['sha256']='0'*64;tcase('T06',outer,b)
    # Exact outer format/metadata for changed opaque NPZ bytes (never decoded),
    # expected independent root still original. Same length, different digest.
    modified=b'X'+root_blobs[0][1:];mo=[info(n,modified if n==firstroot else data,attr,method) for n,data,attr,method in outer_items]
    t7=archive(mo,True);tcase('T07',t7,spec_for(rootrecs,t7),[firstroot])
    t8=patch_field(outer,firstroot,16,'<I',firstcrc^1,'T08 central CRC with exact artificial manifest');tcase('T08',t8,spec_for(rootrecs,t8),[firstroot])
    tcase('T09',patch_field(outer,firstroot,24,'<I',(64<<20)+1,'T09 root declared cap'))
    tcase('T10',archive(outer_items+[info('extra/',b'',(stat.S_IFDIR|0o700)<<16,zipfile.ZIP_DEFLATED)],True))
    tcase('T11',archive([info('sub/'+n if n==firstroot else n,data,attr,method) for n,data,attr,method in outer_items],True))
    tcase('T12',patch_field(outer,firstroot,38,'<I',(stat.S_IFLNK|0o777)<<16,'T12 symlink type'))
    # Persist fixture construction logs before independent validation. No checker
    # invoked anywhere before all construction checks & count below complete.
    (out/'patch-evidence.json').write_bytes(enc(patch_evidence))
    assert tuple(cases)==IDS and tuple(EXPECTED)==IDS and len(IDS)==37
    # Confirm whole independent exact-source expected metadata and root pins.
    evidence=[]
    for id in IDS:
        c=cases[id];b=c['raw'];exp=c['expected'];details={}
        if id=='P01':
            for i,b0 in enumerate(b):assert hashes(b0)==hashes(root_blobs[i]) and observed(b0)==rootrecs[i]['leaves']
            details['roots']=6;details['leaves']=30
        elif id=='P02':assert observed(b)==[{k:v for k,v in e.items() if k!='read_scope'} for e in base['transport']['entries']] and sha(b)==base['transport']['sha256']
        elif id.startswith('F'):
            # All metadata cases use real matching whole root pin; only F17-19
            # alter expected whole pin. All retained leaf expectations from br.
            assert exp['leaves']==br['leaves']
            dif={k for k,v in hashes(b).items() if v!=exp[k]}
            if id in ('F17','F18','F19'):assert dif=={dict(F17='sha256',F18='official_md5',F19='bytes')[id]} and observed(b)==br['leaves']
            else:
                assert not dif;a=observed(b);e=br['leaves'];an=[v['name'] for v in a];en=list(LN)
                if id=='F01':assert a[:-1]==e and an[-1]=='extra/' and (a[-1]['bytes'],a[-1]['compressed_bytes'],a[-1]['crc32'])==(0,0,'00000000')
                elif id=='F02':assert a[:-1]==e and an[-1]=='extra.npy'
                elif id=='F03':assert a==e[1:]
                elif id=='F04':assert a[:-1]==e and a[-1]==e[0]
                elif id=='F05':assert a[:-1]==e and an[-1]==leaf.upper() and an[-1].casefold()==leaf.casefold()
                elif id in ('F06','F07'):
                    assert a[1:]==e[1:] and an[0]==('sub/' if id=='F06' else '../')+leaf and different_fields(a[0],e[0])=={'name','rawname'}
                elif id in ('F08','F09','F10'):
                    check_one_delta(a,e,leaf,{'external_attr_hex'});attr=int(a[0]['external_attr_hex'],16)
                    assert ((stat.S_IFMT(attr>>16)==stat.S_IFLNK) if id=='F08' else (stat.S_IFMT(attr>>16)==stat.S_IFIFO) if id=='F09' else bool(attr&0x10))
                elif id=='F11':check_one_delta(a,e,leaf,{'flags'});assert a[0]['flags']==1
                elif id=='F12':
                    assert a[1:]==e[1:] and a[0]['compression_method']==8 and a[0]['crc32']==e[0]['crc32'] and {'compression_method'}<=different_fields(a[0],e[0])<={'compression_method','compressed_bytes'}
                elif id=='F13':check_one_delta(a,e,leaf,{'bytes','compressed_bytes','crc32'});assert a[0]['bytes']==e[0]['bytes']+1
                elif id=='F14':check_one_delta(a,e,leaf,{'crc32'});assert a[0]['crc32']!=e[0]['crc32']
                elif id=='F15':check_one_delta(a,e,leaf,{'compressed_bytes'});assert a[0]['compressed_bytes']==e[0]['compressed_bytes']+1
                elif id=='F16':check_one_delta(a,e,leaf,{'bytes'});assert a[0]['bytes']>(13<<20)
            details['root_pin_fields_changed']=sorted(dif)
        elif id.startswith('M'):
            raw=c['manifest'].read_bytes();pairs_seen=[]
            def pairs(p):
                for i,(k,v) in enumerate(p):
                    if any(k==x for x,_ in p[:i]):pairs_seen.append(k)
                return dict(p)
            j=json.loads(raw,object_pairs_hook=pairs)
            if id=='M01':assert pairs_seen==['schema'] and j==base
            elif id=='M02':assert not pairs_seen and j['roots'][1]==j['roots'][0] and j['roots'][2:]==base['roots'][2:]
            elif id=='M03':assert not pairs_seen and j['roots'][0]['leaves'][1]==j['roots'][0]['leaves'][0] and j['roots'][1:]==base['roots'][1:]
            else:assert j==base and c['mpin']!=sha(raw)
        else:
            a=observed(b);e=[{k:v for k,v in r.items() if k!='read_scope'} for r in base['transport']['entries']];an=[r['name'] for r in a];en=[r['name'] for r in e]
            assert exp['roots']==base['roots'];assert (sha(b)!=exp['transport']['sha256'])==(id=='T06')
            if id=='T01':assert a[:-1]==e and an[-1]=='extra.bin'
            elif id=='T02':assert a==e[1:]
            elif id=='T03':assert a[:-1]==e and a[-1]==e[0]
            elif id=='T04':check_one_delta(a,e,firstroot,{'flags'});assert byname(a)[firstroot]['flags']==8
            elif id=='T05':check_one_delta(a,e,firstroot,{'crc32'});assert byname(a)[firstroot]['crc32']!=byname(e)[firstroot]['crc32']
            elif id=='T06':assert a==e and exp['transport']['sha256']=='0'*64
            elif id=='T07':
                assert a==[{k:v for k,v in r.items() if k!='read_scope'} for r in exp['transport']['entries']]
                assert len(modified)==len(root_blobs[0]) and sha(modified)!=sha(root_blobs[0]);assert byname(a)[firstroot]['crc32']==format(zlib.crc32(modified)&0xffffffff,'08x')
            elif id=='T08':
                check_one_delta(a,e,firstroot,{'crc32'});assert a==[{k:v for k,v in r.items() if k!='read_scope'} for r in exp['transport']['entries']]
                assert byname(a)[firstroot]['crc32']!=format(zlib.crc32(root_blobs[0])&0xffffffff,'08x')
            elif id=='T09':check_one_delta(a,e,firstroot,{'bytes'});assert byname(a)[firstroot]['bytes']>(64<<20)
            elif id=='T10':assert a[:-1]==e and an[-1]=='extra/'
            elif id=='T11':
                for u,v in zip(a,e):assert different_fields(u,v)==({'name','rawname'} if v['name']==firstroot else set())
                assert 'sub/'+firstroot in an
            elif id=='T12':check_one_delta(a,e,firstroot,{'external_attr_hex'});assert stat.S_IFMT(int(byname(a)[firstroot]['external_attr_hex'],16)>>16)==stat.S_IFLNK
        evidence.append({'id':id,'action':c['action'],'expected_reason':EXPECTED[id],'expected_real_opens':c['opened'],'fixture_verified_before_checker':True,**details})
    total=sum(p.stat().st_size for p in out.rglob('*') if p.is_file());assert total<=MAX_ART
    (out/'construction-receipt.json').write_bytes(enc({'case_ids':list(IDS),'count':37,'fixtures_total_bytes_before_receipt':total,'all_verified':True,'proofs':evidence}))
    return cases


def test_all(out):
    os.umask(0o077);out.mkdir(mode=0o700,exist_ok=False)
    # Preparation is outside the checker execution and can never open a leaf.
    # All metadata inspection occurs through ZipFile.infolist, not ZipFile.open.
    original=zipfile.ZipFile.open;pre=[]
    def no_pre_read(self,name,mode='r',pwd=None,*,force_zip64=False):
        if mode=='r':pre.append(str(name));raise AssertionError('unexpected member open during fixture construction')
        return original(self,name,mode,pwd,force_zip64=force_zip64)
    zipfile.ZipFile.open=no_pre_read
    try:cases=prepare_all(out)
    finally:zipfile.ZipFile.open=original;(out/'construction-open-audit.json').write_bytes(enc({'read_opens':pre}))
    assert pre==[];scores=[]
    for id in IDS:
        c=cases[id];d=c['dir'];obs=[];expected=c['opened'];before={p.relative_to(d).as_posix():sha(p.read_bytes()) for p in d.rglob('*') if p.is_file()}
        def tap(self,name,mode='r',pwd=None,*,force_zip64=False):
            n=name.filename if isinstance(name,zipfile.ZipInfo) else str(name)
            if mode=='r':
                obs.append(n);assert obs==expected[:len(obs)],(id,'unauthorized member open',obs)
            return original(self,name,mode,pwd,force_zip64=force_zip64)
        zipfile.ZipFile.open=tap;rec=None
        try:
            if c['action']=='flat-artificial-unit':rec=g.run(c['action'],c['expected'],c['source'])
            else:
                try:s=g.load_spec(c['manifest'].read_bytes(),c['mpin'])
                except g.Denied as err:rec={'status':'DENY','reason':err.reason,'phase':'manifest-only','detail':err.detail}
                else:
                    assert c['action']!='manifest','invalid manifest accepted'
                    dest=None
                    if c['action']=='transport':dest=d/'output';dest.mkdir(mode=0o700)
                    rec=g.run(c['action'],s,c['source'],dest)
        finally:
            zipfile.ZipFile.open=original;(d/'open-audit.json').write_bytes(enc({'id':id,'expected_opens':expected,'observed_opens':obs,'npy_opens':sum(n.lower().endswith('.npy') for n in obs),'manifest_txt_opens':obs.count('MANIFEST.TXT')}))
            if rec is not None:(d/'receipt.json').write_bytes(enc(rec))
        ok=(rec['status'],rec['reason'])==(('ACCEPT',None) if EXPECTED[id] is None else ('DENY',EXPECTED[id])) and obs==expected
        after={p:sha((d/p).read_bytes()) for p in before};ok=ok and before==after
        if id=='P02':ok=ok and all(sha((d/'output'/r['filename']).read_bytes())==r['sha256'] for r in c['expected']['roots']) and sorted(p.name for p in (d/'output').iterdir())==sorted(RN)
        if id=='P01':ok=ok and rec['npz_count']==6 and rec['leaf_metadata_count']==30
        item={'id':id,'expected_reason':EXPECTED[id],'actual_reason':rec['reason'],'status':rec['status'],'actual_opens':obs,'source_unchanged':before==after,'pass':ok};scores.append(item)
        (d/'score.json').write_bytes(enc(item));print(id,rec['status'],rec['reason'],obs,flush=True)
        assert ok,(id,item)
    assert len(scores)==37 and sum(len(s['actual_opens']) for s in scores)==8 and not any(n.endswith('.npy') or n=='MANIFEST.TXT' for s in scores for n in s['actual_opens'])
    files=[{'file':p.relative_to(out).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in sorted(out.rglob('*')) if p.is_file()]
    n=sum(f['bytes'] for f in files);assert n<8<<20 and max(f['bytes'] for f in files)<1<<20
    (out/'summary.json').write_bytes(enc({'case_count':37,'passed':37,'accepts':2,'denials':35,'transport_opaque_opens':8,'leaf_opens':0,'true_source_opens':0,'scores':scores,'files':files,'file_bytes_before_summary':n}))
    print('37/37 artificial exact source metadata cases passed; 8 opaque opens, 0 NPY, 0 MANIFEST')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True,type=Path);a=p.parse_args();test_all(a.out)
