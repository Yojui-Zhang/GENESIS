"""Artificial-only contract and full nominal-size engineering load. No real XLSX."""
import argparse
import importlib.util
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('s01',ROOT/'scripts/s01_pressure_study.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def fixture(n,variant):
    # Deliberately artificial varied waveforms and both nontrivial label streams.
    rng=np.random.default_rng(202601+variant);t=np.arange(n,dtype=float)
    x=np.column_stack([45+20*np.sin(t*.031+variant)+rng.normal(0,2,n),50+24*np.cos(t*.047+variant*.37)+rng.normal(0,2,n),1.4+.3*np.sin(t*.012+variant)+rng.normal(0,.035,n),1.2+.26*np.cos(t*.019+variant*.51)+rng.normal(0,.03,n)])
    assert np.all(x>=0) and np.all(x<=m.SCALE);return x


def book(rows,*,tail=2,damage=None,shared=False):
    out=io.BytesIO();ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    h=[]
    for j,v in enumerate(m.HEADERS):
        c=chr(65+j)+'1';h.append(f'<c r="{c}" t="s"><v>{j}</v></c>' if shared else f'<c r="{c}" t="inlineStr"><is><t>{v}</t></is></c>')
    rr=['<row r="1">'+''.join(h)+'</row>']
    for i,u in enumerate(rows):
        r=i+2;v=[i,*u];cc=[]
        for j,x in enumerate(v):
            if damage=='missing' and i==1 and j==2:continue
            cell=chr(65+j)+str(r);s=str(float(x))
            if damage=='badtime' and i==1 and j==0:s='0'
            if damage=='badvalue' and i==1 and j==2:s='nan'
            if damage=='zero' and i==1 and j==2:s='0'
            if damage=='range' and i==1 and j==2:s='101'
            cc.append(f'<c r="{cell}" t="n">'+('<f>1+2</f>' if damage=='formula' and i==1 and j==1 else '')+f'<v>{s}</v></c>')
        if damage=='extra' and i==1:cc.append(f'<c r="F{r}"><v>0</v></c>')
        if damage=='empty-inner' and i==1:cc=[]
        rr.append(f'<row r="{r}">'+''.join(cc)+'</row>')
    for i in range(tail):
        r=len(rows)+2+i;rr.append(f'<row r="{r}"><c r="A{r}" s="1" t="n"/></row>')
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<Types/>')
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets><sheet name="arbitrary" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels',f'<Relationships><Relationship Id="rId1" Type="{rel}/worksheet" Target="/xl/worksheets/sheet1.xml"'+(' TargetMode="External"' if damage=='external' else '')+'/></Relationships>')
        z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{ns}"><sheetData>'+''.join(rr)+'</sheetData></worksheet>')
        if shared:z.writestr('xl/sharedStrings.xml',f'<sst xmlns="{ns}">'+''.join(f'<si><t>{h}</t></si>' for h in m.HEADERS)+'</sst>')
        if damage=='unsafe':z.writestr('../outside','never')
    return out.getvalue()


def test_source_xml():
    a=fixture(5,20)
    for shared in (False,True):
        r,n=m.xlsx_rows(book(a,shared=shared));assert np.array_equal(r,a) and n==2
    r,_=m.xlsx_rows(book(a,damage='zero'));assert r[1,1]==0
    for mode in ('missing','badtime','badvalue','range','formula','external','extra','empty-inner','unsafe'):
        try:m.xlsx_rows(book(a,damage=mode))
        except ValueError:pass
        else:raise AssertionError(f'accepted malformed {mode}')


def test_causal_projection():
    a=fixture(5,20);b=fixture(7,21);x,d,anch,sl=m.features([a,b]);assert len(x)==8 and sl==[slice(0,3),slice(3,8)]
    assert np.array_equal(x[3],(b[:2]/m.SCALE).ravel())
    b[2]=fixture(1,22)[0];xx,dd,*_=m.features([a,b]);assert np.array_equal(xx[3],x[3]) and not np.array_equal(dd[3],d[3])
    for seed in m.SEEDS:
        e,p=m.permutation(seed,sl,len(x));e2,p2=m.permutation(seed,sl,len(x));assert np.array_equal(p,p2) and all(np.array_equal(i,j) for i,j in zip(e,e2));assert len(e)==100
        for s in sl:assert all(np.array_equal(np.sort(j[s]),np.arange(s.start,s.stop)) for j in p)
        assert np.array_equal(np.sort(e[0]),np.arange(len(x)))


def test_grad_adam():
    x,d,_,_=m.features([fixture(9,32)]);t=m.init(17,True);mm=np.linspace(-.01,.01,222);vv=np.linspace(.001,.02,222)
    for arm in m.ARMS:
        shared=arm!='S0';theta=t.copy() if shared else m.init(17,False)
        grad,raw,used,heads,loss=m.gradient(theta,x,d,arm)
        # Independent scalar finite differences with permitted objective per parameter.
        def obj(th,j):
            pred=m.network(th,x,shared)[0];return np.mean((pred[:,j]-d[:,j])**2)/2
        for i in range(222):
            plus=theta.copy();minus=theta.copy();plus[i]+=1e-6;minus[i]-=1e-6
            if shared:
                tasks=(0,1) if i<180 else (int(i>=201),)
                if i<180 and arm in ('Dg','Dw'):tasks=(1,) if arm=='Dg' else (0,)
            else:tasks=(int(i>=111),)
            fd=sum((obj(plus,j)-obj(minus,j))/(2e-6) for j in tasks)
            assert abs(fd-grad[i])<2e-8,(arm,i,fd,grad[i])
        new,a,b,g,raw,used,p0,p1,overlap,vals=m.batch_step(theta,mm,vv,x,d,arm,5)
        aa=.9*mm+(1-.9)*grad;bb=.999*vv+(1-.999)*grad**2
        ref=theta-.003*(aa/(1-.9**5))/(np.sqrt(bb/(1-.999**5))+1e-8)
        assert np.max(abs(new-ref))<1e-14
        if arm=='Dg':assert vals[3]==vals[7]==0 and vals[4]>0
        if arm=='Dw':assert vals[4]==vals[8]==0 and vals[3]>0
        if arm=='S':assert min(vals[0],vals[1],vals[6],vals[7],vals[8])>1e-10 and overlap>0
        if arm=='S0':assert overlap==0 and vals[2]==0


def test_ridge():
    x,d,_,sl=m.features([fixture(21,i) for i in range(4)])
    for f in ('VARX','NARX','R1'):
        a=.01;t,G,C,z,y=m.ridge(x,d,a,f);B=t[:-2].reshape(-1,2)
        if f!='R1':assert np.max(abs(G@B-C))<1e-10
        else:
            assert np.linalg.matrix_rank(B,tol=1e-10)<=1
            # Different exact optimizer: whiten via Cholesky and solve rank-one
            # output direction as leading eigenvector of C^T G^-1 C.
            eig,V=np.linalg.eigh(C.T@np.linalg.solve(G,C));q=V[:,-1]
            ref=np.linalg.solve(G,C)@np.outer(q,q);assert np.max(abs(B-ref))<1e-10
        assert np.max(abs(t[-2:]-(y-z@B)))<1e-12


def test_science_guard():
    # Single huge benefit cannot hide one held-out run regression >.005bar.
    a=np.full((5,23,2),.03);a[:,18:,:]=.03
    for j in range(3):a[:,6*j,0]=.02
    def rec():return [{'scores':{'mae':v.tolist()}} for v in a]
    assert m.science(rec())['tasks']['gas']['shared_pass']
    a[4,0,0]=.036
    assert not m.science(rec())['tasks']['gas']['shared_pass']


def create_synthetic(path):
    path.mkdir(mode=0o700,exist_ok=False);records=[];files=[]
    for j,p in enumerate(('1_Low_Flowrate','2_Medium_Flowrate','3_High_Flowrate')):
        out=path/(p+'.zip')
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
            for k,w in enumerate(('Multi_step','Sawtooth','Sine_wave')):
                name=f'{p}/{w}.xlsx';z.writestr(name,book(fixture(1201,j*3+k),tail=400,shared=k%2==0));f=z.getinfo(name)
                records.append({'archive':p+'.zip','member':name,'bytes':f.file_size,'compressed_bytes':f.compress_size,'crc32':f'{f.CRC:08x}','split':'train' if name in m.TRAIN else 'test'})
        files.append({'filename':out.name,'bytes':out.stat().st_size,'official_sha256':m.sha(out)})
    p=path/'README.txt';p.write_text('Artificial benchmark. No true source.\n');files.append({'filename':p.name,'bytes':p.stat().st_size,'official_sha256':m.sha(p)})
    p=path/'Download-All-v2.zip'
    with zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED) as z:
        for f in files:z.write(path/f['filename'],'Experimental dataset for system identification of/'+f['filename'])
    doc={'outer_zip_bytes':p.stat().st_size,'outer_zip_sha256':m.sha(p),'files':files,'members':records}
    (path/'split.json').write_bytes(m.js(doc));return doc


def artificial_scope(path):
    # The production split/source are never read by this helper.
    m.SOURCE=path;m.SPLIT=path/'split.json';m.SPLIT_SHA=m.sha(m.SPLIT)


def full_cli():
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=('create','train','test','contract','scope'));ap.add_argument('--fixture',type=Path,required=True);ap.add_argument('--binary',type=Path);ap.add_argument('--out',type=Path);ap.add_argument('--parent-dir',type=Path);a=ap.parse_args()
    if a.mode=='create':create_synthetic(a.fixture);return
    if a.mode=='contract':
        test_source_xml();test_causal_projection();test_grad_adam();test_ridge();test_science_guard()
        # True early/duplicate protocol denial and legal complete prefix divergence.
        b=a.binary.resolve();parent=m.MAGIC+b''.join(m.fb(m.init(i+1,i%6!=1)) for i in range(18))+m.fb(np.zeros(126))
        def invoke(payload):return subprocess.run([str(b)],input=payload,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=3)
        r=fixture(3,4);base=b'B'+parent+m.ROW.pack(b'R',*r[0])+m.ROW.pack(b'R',*r[1])
        q=invoke(base+b'P'+m.ROW.pack(b'R',*r[2]));assert q.returncode==0 and len(q.stdout)==369
        r2=fixture(1,9)[0];q2=invoke(base+b'P'+m.ROW.pack(b'R',*r2));assert q.stdout==q2.stdout
        for message in (base+m.ROW.pack(b'R',*r[2]),base+b'PP',b'B'+parent+b'P',b'B'+b'X'+parent[1:]):assert invoke(message).returncode!=0
        print('ARTIFICIAL CONTRACT PASS: parser, projection, every gradient, Adam, ridge, gating, causal IPC');return
    artificial_scope(a.fixture)
    if a.mode=='scope':
        # No true source. A wrong source split must fail even if its file hash is
        # deliberately made the artificial authority's selected hash.
        m.source_gate();data=json.loads(m.SPLIT.read_text());old=m.SPLIT
        data['members'][0]['split']='train' if data['members'][0]['split']=='test' else 'test'
        bad=a.out/'bad-split.json';a.out.mkdir(mode=0o700,exist_ok=False);bad.write_bytes(m.js(data));m.SPLIT=bad;m.SPLIT_SHA=m.sha(bad)
        try:m.source_gate()
        except ValueError as err:assert 'split phase' in str(err)
        else:raise AssertionError('wrong split accepted')
        m.SPLIT=old;m.SPLIT_SHA=m.sha(old)
        # Parent authorization failures occur before load_real or actor boot.
        for j,(ps,rs) in enumerate((('0'*64,m.sha(a.parent_dir/'train-receipt.json')),(m.sha(a.parent_dir/'parents.bin'),'0'*64))):
            dest=a.out/f'deny-{j}';sys.argv=[str(m.__file__),'test','--out',str(dest),'--binary',str(a.binary),'--binary-sha',m.sha(a.binary),'--parent-dir',str(a.parent_dir),'--parent-sha',ps,'--receipt-sha',rs]
            try:m.main()
            except ValueError as err:assert 'parent/receipt independent pins' in str(err)
            else:raise AssertionError('wrong parent/receipt accepted')
            assert dest.is_dir() and not list(dest.iterdir())
        print('ARTIFICIAL SCOPE PASS: wrong split, two wrong parent pins before any source open');return
    args=[str(m.__file__),a.mode,'--out',str(a.out),'--binary',str(a.binary),'--binary-sha',m.sha(a.binary)]
    if a.mode=='test':args+=['--parent-dir',str(a.parent_dir),'--parent-sha',m.sha(a.parent_dir/'parents.bin'),'--receipt-sha',m.sha(a.parent_dir/'train-receipt.json')]
    sys.argv=args;m.main()

if __name__=='__main__':full_cli()
