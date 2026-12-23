"""One fixed R12 fixture and its published toolchain. No executable entry point."""
import hashlib, json, os, struct, zlib
from pathlib import Path
from fractions import Fraction as Q
from measure import need, readmesh, positive, as_receipt, ratio, label

SRC=Path('/r18/inputs')
TOOLS=Path('/r18/build')
OUT=Path('/r18-out')
H={
 'A':('d02e528eb5a3aef8503acbea7560a75b11c98b13da6da7951bc8d6d1e2ecd102',
      '2190190c12a8c36a50a502a8b958b23b4b0271ca56c79bd5c4d9d57baf3ecf93',
      'd8ce197d2c475bb0f142f473f8642f3698a2d777bc28ab01d49168282cc142e7'),
 'B':('8f932eaf10bcaaa2168641a1fbee6e97c9f2b5dca7e81726216dc46d311fb115',
      'f15fd083f148e51f7b4f2452e722e0571255ff8c295841ccb44d745de874c33a',
      'c55a09eba6e26850bcf2b6ed16838070c8246e9510b045d86cc1457ff98d446d'),
 'C':('eae47ec63cabedf4cf70d850bec61ce3888db1e20c127d987869d4d66bd67bc2',
      'f15fd083f148e51f7b4f2452e722e0571255ff8c295841ccb44d745de874c33a',
      'c55a09eba6e26850bcf2b6ed16838070c8246e9510b045d86cc1457ff98d446d')}
GAUGE='ca78aab0d502be97f367d8843a6b0ba7f74a212c2dfe3a1c4b490e957a389368'
TOOL={
 'runtime/bin/genesis-inspect':'dea74f0c5ca889c3b18f9aedd6acc62b6d8aaa2732570c388fa137a12768294a',
 'runtime/bin/genesis-check':'c543a58dead2cb3ae907a40a50029fb2b6a95b8e7683ab15383ac388759d8c9f',
 'r12/runtime/genesis-sections':'c44f2dbba5ef6c940cf6e2eeeb7b712f9907a9e337647fc5b80943c7e524a0f0',
 'r12/runtime/libgenesis-contact.a':'1aad6d897dab996141d564598f0d087bb03ed06463732a980ed5f6195ac5978d',
 'native/runtime/libgenesis-contact.a':'1aad6d897dab996141d564598f0d087bb03ed06463732a980ed5f6195ac5978d',
 'native/runtime/CMakeFiles/genesis-inspect.dir/surface.cpp.o':'871bba02a13858c065af697a3f44fd738524558838e4eedb4810287127b258cc',
 'r12/runtime/CMakeFiles/genesis-sections.dir/surface.cpp.o':'871bba02a13858c065af697a3f44fd738524558838e4eedb4810287127b258cc'}
TESTS={'A':79556439,'C':79133410}
def digest(p, limit):
    need(not p.is_symlink() and p.is_file() and p.stat().st_size<=limit,"file identity/length")
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(65536),b''):h.update(b)
    return h.hexdigest()
def load(p,limit=65536):
    need(not p.is_symlink() and p.stat().st_size<=limit,'JSON size')
    return json.loads(p.read_bytes(),parse_float=Q)
def preview(path):
    need(path.stat().st_size<=3<<20,'preview size')
    data=path.read_bytes();need(data[:8]==bytes.fromhex('89504e470d0a1a0a'),'PNG signature')
    p=8; seen=[]; payload=bytearray()
    while p<len(data):
        need(p+12<=len(data),'PNG header')
        n=int.from_bytes(data[p:p+4],'big');k=data[p+4:p+8];end=p+12+n
        need(end<=len(data) and end>p and zlib.crc32(data[p+4:p+8+n]) ==
             int.from_bytes(data[p+8+n:end],'big'),'PNG bounds/CRC')
        v=data[p+8:p+8+n];seen.append(k)
        if len(seen)==1:need(k==b'IHDR' and n==13 and struct.unpack('>IIBBBBB',v)==(448,448,8,2,0,0,0),'preview dimensions')
        if k==b'IDAT':payload.extend(v)
        if k==b'IEND':need(n==0 and end==len(data),'PNG end')
        p=end
    need(seen and seen.count(b'IHDR')==1 and seen[-1]==b'IEND' and payload,'incomplete PNG')
    d=zlib.decompressobj();stride=1+448*3;expect=448*stride
    raw=d.decompress(bytes(payload),expect+1)
    need(len(raw)==expect and d.eof and not d.unused_data and not d.unconsumed_tail
         and all(raw[n]<=4 for n in range(0,expect,stride)),'invalid preview stream')
def verify(checktime):
    for rel,h in TOOL.items():
        checktime();p=TOOLS/rel;need(digest(p,64<<20)==h,'tool identity: '+rel)
        if p.name.startswith('genesis-'):
            need((p.stat().st_mode & 0o6000)==0 and 'security.capability' not in os.listxattr(p),
                 'privileged executable')
    original={}
    for arm in 'ABC':  # B: compare bytes only, never pass it to the meter or extractor.
        checktime(); d=SRC/('29-1.26-south-'+arm)
        for rel,h,cap in zip(('report.json','coarse.f32','mesh.obj','gauge/mesh.obj'),(*H[arm],GAUGE),
                             (65536,55296,2<<20,2<<20)):
            need(digest(d/rel,cap)==h,'sealed '+arm+' '+rel)
        need((d/'coarse.f32').stat().st_size==55296,'24 cube')
        original[arm]=load(d/'report.json')
    need(H['B'][1:]==H['C'][1:],'B/C identity')
    for arm in 'AC':
        r=original[arm]; c=r['coarse_check']; s=c['static']
        need(r['samples_per_axis']==70 and c['components']==[0] and s['status']=='PASS'
             and s['self_intersecting_links']==s['unverified']==0 and s['max_tests']==TESTS[arm],'frozen coarse check')
    return original
def run_case(run, checktime, ledger, flush, stage, original):
    from sys import byteorder
    import struct
    need(byteorder=='little' and struct.calcsize('f')==4, 'sealed native float ABI')
    f={}
    for arm in 'AC':
        stage('fine-meter-'+arm);checktime()
        with (SRC/('29-1.26-south-'+arm)/'mesh.obj').open('rb') as inp: f[arm]=readmesh(inp)
    stage('fine-positive-control');flo,fhi=positive(f)
    ledger['fine']={a:as_receipt(f[a]) for a in 'AC'}
    ledger['fine_ratio']=[str(flo),str(fhi)];ledger['fine_control']='sealed numbers covered; upper < .95'
    flush()  # retain fine ratio before reserving either arm
    g={}
    for arm in 'AC':
        stage('reserve-'+arm);checktime();target=OUT/arm
        slot=ledger['arms'][arm]
        need(not target.exists() and not slot['reservation_consumed'],'one nonrenewable reservation only')
        slot.update(reservation_consumed=True,exec_witness='UNCONFIRMED',completion='UNKNOWN')
        flush()
        output=run('extract-'+arm,[str(TOOLS/'runtime/bin/genesis-inspect'),'field',
              str(SRC/('29-1.26-south-'+arm)/'coarse.f32'),str(target),'24'])
        stage('coarse-artifacts-'+arm);need(output.stat().st_size==0,'unexpected extract stdout')
        output.unlink()  # counted in the command ledger even after removal
        names={'mesh.obj','report.json',*('view_%04d.png'%i for i in range(4))}
        need({p.name for p in target.iterdir()}==names,'unexpected or missing artifact')
        meta=load(target/'report.json')
        need(meta['source']=='field' and meta['side']==24 and meta['euler']==[0], 'coarse topology')
        for i in range(4):
            preview(target/('view_%04d.png'%i))
        native=run('audit-'+arm,[str(TOOLS/'runtime/bin/genesis-check'),str(target),
            '--max-depth','12','--max-probes','4096','--max-tests',str(TESTS[arm]),
            '--max-contact-samples','128','--clearance','0'])
        stage('coarse-static-receipt-'+arm);s=load(native)
        need(s['motion']=='static' and s['status']=='PASS' and s['self_intersecting_links']==s['unverified']==0
             and s['self']==[{'id':'object','status':'PASS'}] and s['clearance']==0 and
             s['max_tests']==TESTS[arm] and s['max_contact_samples']==128 and s['max_depth']==12
             and s['max_probes']==4096,'static audit failed')
        stage('coarse-meter-'+arm)
        with (target/'mesh.obj').open('rb') as inp: g[arm]=readmesh(inp)
        m=g[arm]; need((meta['faces'],meta['vertices'])==(m['F'],m['vertices']),'serialized counts')
        stage('coarse-span-'+arm);tol=2*Q(5,10**12)*Q(23,2)+Q(1,10**13)
        need(all(abs(a-b)<=tol for a,b in zip(m['span'],original[arm]['coarse_check']['span']))
             and len(original[arm]['coarse_check']['span'])==3,'sealed coarse span')
        ledger['coarse'][arm]={'volume':as_receipt(m),'files':{n:digest(target/n,4<<20) for n in sorted(names)},
                               'static_sha256':digest(native,65536),'static':'PASS','unverified':0,'self_intersections':0}
        # Under an independently established exclusive writer, a complete, newly-created
        # sealed-native result + successful command report can witness a short-lived exec.
        rec=next(r for r in ledger['commands'] if r['tag']=='extract-'+arm)
        if rec['exec_witness']=='UNCONFIRMED':
            rec['exec_witness']='validated native outputs from sole allowed writer'
        slot.update(exec_witness=rec['exec_witness'],completion='VALIDATED')
        flush()
    stage('paired-coarse-ratio');lo,hi=ratio(g['A'],g['C'])
    ledger['coarse_ratio']=[str(lo),str(hi)];ledger['fine_ratio']=[str(x) for x in ratio(f['A'],f['C'])]
    return label(lo,hi)
