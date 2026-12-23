#!/usr/bin/env python3
"""S01 custodian: explicit train and frozen test phases. Import opens no source."""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import stat
import struct
import subprocess
import time
import xml.etree.ElementTree as ET
import zipfile

os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'runs/public-research-sources/dgltps-v2'
SPLIT=ROOT/'docs/I1_DGLTPS_SOURCE_SPLIT.json'
SPLIT_SHA='ad03a002ba84258b02301a431db295cb42e7dced2a568d4e6a755498679d3ab6'
SEEDS=(17,43,97)
ARMS=('S','S0','Dg','Dw','Mg','Mw')
METHODS=tuple(f'{s}-{a}' for s in SEEDS for a in ARMS)+('PERSIST','SECANT','VARX','NARX','R1')
TRAIN=tuple(f'{p}/{w}.xlsx' for p in ('1_Low_Flowrate','2_Medium_Flowrate') for w in ('Sawtooth','Sine_wave'))
TEST=('1_Low_Flowrate/Multi_step.xlsx','2_Medium_Flowrate/Multi_step.xlsx','3_High_Flowrate/Sawtooth.xlsx','3_High_Flowrate/Sine_wave.xlsx','3_High_Flowrate/Multi_step.xlsx')
GROUPS={'M':(0,1),'H':(2,3),'HM':(4,)}
HEADERS=('Time (s)','Pos_Gas (%)','Pos_Water (%)','Gas_Pressure (bar)','Water_Pressure (bar)')
SCALE=np.array([100.,100.,3.5,3.5])
LAMBDAS=(1e-6,1e-4,.01,1.)
PAIRS=tuple((i,j) for i in range(8) for j in range(i,8))
EPOCHS=100; BATCH=64; MAX_ROWS=2048; MIB=1<<20; CAP=64*MIB
MAGIC=b'S01LP001'; PARENT_SIZE=8+(18*222+18+90+18)*8
ROW=struct.Struct('<c4d'); RESPONSE=struct.Struct('<46d')
# seed, arm, epoch, batch, actual B, update sequence, common nonzero, reserved;
# two raw norms, dot, actual inputs x2, merged, update, counterfactual x2,
# head gradients x2, actual head updates x2, two half-MSE losses.
SUMMARY=struct.Struct('<HBBHHIHH15d')
assert SUMMARY.size==136 and PARENT_SIZE==32984


def check(ok,what):
    if not ok: raise ValueError(what)

def digest(data): return hashlib.sha256(data).hexdigest()
def sha(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def fb(a):return np.asarray(a,dtype='<f8').tobytes(order='C')
def ib(a):return np.asarray(a,dtype='<i4').tobytes(order='C')
def js(obj):return (json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()

class Budget:
    def __init__(self,path):
        self.path=Path(path);self.path.mkdir(mode=0o700,parents=False,exist_ok=False);self.total=0
    def charge(self,n):
        check(self.total+n<=CAP,'phase custody 64MiB cap');self.total+=n
    def put(self,name,data):
        check(len(data)<=MIB,'file cap');self.charge(len(data))
        with open(self.path/name,'xb') as f:check(f.write(data)==len(data),'short write')
    def json(self,name,obj):self.put(name,js(obj))
    def vol(self,prefix):return Volume(self,prefix)
    def manifest(self):
        return [{'file':p.name,'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(self.path.iterdir()) if p.is_file()]

class Volume:
    def __init__(self,budget,prefix):
        self.budget=budget;self.prefix=prefix;self.n=0;self.used=0;self.f=None;self.h=hashlib.sha256();self.total=0
    def write(self,b,flush=False):
        check(len(b)<=MIB,'record too large');self.budget.charge(len(b))
        if self.f is None or self.used+len(b)>MIB:
            self.close();self.f=open(self.budget.path/f'{self.prefix}-{self.n:03d}.bin','xb');self.n+=1;self.used=0
        check(self.f.write(b)==len(b),'short volume write');self.used+=len(b);self.total+=len(b);self.h.update(b)
        if flush:self.f.flush()
    def close(self):
        if self.f is not None:self.f.close();self.f=None
    def info(self):return {'volumes':self.n,'bytes':self.total,'sha256':self.h.hexdigest()}

# Safe read-only source decoding. Every archive and exact outer file pinned before
# the allowed member is opened. Central-directory inspections are not member reads.
def safe_zip(z):
    seen=set();total=0
    for a in z.infolist():
        name=a.filename;p=PurePosixPath(name)
        check(name and not p.is_absolute() and '..' not in p.parts and '\\' not in name and ':' not in name and name not in seen,'unsafe zip member')
        check(not a.flag_bits&1 and not stat.S_ISLNK((a.external_attr>>16)&0xffff),'encrypted/symlink member')
        seen.add(name);total+=a.file_size
    check(total<=2*MIB,'container expand cap');return seen

def xml(z,name):
    data=z.read(name);check(b'<!DOCTYPE' not in data.upper() and b'<!ENTITY' not in data.upper(),'unsafe XML')
    return ET.fromstring(data)

def tag(e):return e.tag.rsplit('}',1)[-1]
def texts(e):return ''.join(n.text or '' for n in e.iter() if tag(n)=='t')
def children(e,n):return [c for c in e if tag(c)==n]

def xlsx_rows(data):
    with zipfile.ZipFile(io.BytesIO(data),'r') as z:
        names=safe_zip(z)
        check(not any('vbaproject' in n.lower() or 'externallink' in n.lower() for n in names),'macro/external link')
        check(b'macroenabled' not in z.read('[Content_Types].xml').lower(),'macro content type')
        for n in sorted(names):
            if n.endswith('.rels'):
                check(all(e.get('TargetMode','').lower()!='external' for e in xml(z,n).iter()),'external relationship')
        book=xml(z,'xl/workbook.xml')
        sheets=[e for e in book.iter() if tag(e)=='sheet'];check(len(sheets)==1,'one sheet required')
        rid=next((v for k,v in sheets[0].attrib.items() if k.endswith('}id')),None);check(rid is not None,'sheet relationship')
        rel=xml(z,'xl/_rels/workbook.xml.rels')
        matches=[e for e in rel if e.get('Id')==rid and e.get('Type','').endswith('/worksheet')]
        check(len(matches)==1,'worksheet relationship');target=matches[0].get('Target','')
        check('..' not in PurePosixPath(target).parts and '\\' not in target and ':' not in target,'bad worksheet target')
        name=target.lstrip('/') if target.startswith('/') else 'xl/'+target
        check(name in names and name.startswith('xl/worksheets/') and name.endswith('.xml'),'worksheet path')
        sheet=xml(z,name);check(not any(tag(e)=='f' for e in sheet.iter()),'formula not permitted')
        strings=[]
        if 'xl/sharedStrings.xml' in names:strings=[texts(e) for e in xml(z,'xl/sharedStrings.xml') if tag(e)=='si']
        sd=[e for e in sheet if tag(e)=='sheetData'];check(len(sd)==1,'one sheetData')
        result=[];last_r=0;empty_tail=False;header=False;ignored=0
        for rr in sd[0]:
            check(tag(rr)=='row','unexpected sheetData element');r=int(rr.get('r','0'))
            check(r>last_r,'row ordering');last_r=r
            cells={};cell_refs=set()
            for c in rr:
                check(tag(c)=='c','unknown row element');ref=c.get('r','')
                i=0
                while i<len(ref) and 'A'<=ref[i]<='Z':i+=1
                check(i>0 and ref[i:]==str(r) and ref not in cell_refs,'cell coordinate/duplicate');cell_refs.add(ref)
                typ=c.get('t','n');v=children(c,'v');ins=children(c,'is')
                check(len(v)<=1 and len(ins)<=1 and not(v and ins),'malformed cell')
                if not v and not ins:continue # genuinely no value, style only
                check(not empty_tail,'nonempty after blank row')
                if ins:
                    check(typ=='inlineStr','invalid inline string');val=texts(ins[0])
                else:
                    val=v[0].text
                    check(val is not None and val!='','empty value tag')
                    if typ=='s':
                        k=int(val);check(0<=k<len(strings),'bad string index');val=strings[k]
                    elif typ in ('n','str'):pass
                    else:raise ValueError('unallowed cell type')
                col=ref[:i];check(col in ('A','B','C','D','E'),'extra valued column')
                cells[col]=(typ,val)
            if not cells:
                empty_tail=True;ignored+=1;continue
            check(not empty_tail and set(cells)==set('ABCDE'),'partial/inner empty row')
            values=[cells[c] for c in 'ABCDE']
            if not header:
                check(r==1 and tuple(v for _,v in values)==HEADERS,'source header');header=True;continue
            check(r==len(result)+2 and len(result)<MAX_ROWS,'data row count/continuity')
            check(all(t=='n' for t,_ in values),'non-numeric source cell')
            v=np.array([float(v) for _,v in values]);check(np.all(np.isfinite(v)) and v[0]==len(result),'nonfinite/time')
            check(np.all(v[1:]>=0) and np.all(v[1:]<=SCALE),'source range');result.append(v[1:].tolist())
        check(header and 3<=len(result)<=MAX_ROWS,'source N');return np.array(result,dtype=np.float64),ignored


def source_gate():
    check(sha(SPLIT)==SPLIT_SHA,'split hash');d=json.loads(SPLIT.read_text())
    outer=SOURCE/'Download-All-v2.zip';check(outer.stat().st_size==d['outer_zip_bytes'] and sha(outer)==d['outer_zip_sha256'],'outer archive hash')
    prefix='Experimental dataset for system identification of/'
    files={f['filename']:f for f in d['files']}
    with zipfile.ZipFile(outer) as z:
        check(safe_zip(z)=={prefix+n for n in files},'outer exact members');
        for n,f in files.items():
            p=SOURCE/n;check(p.stat().st_size==f['bytes'] and sha(p)==f['official_sha256'],'official source file hash')
            # Hash the inner archive bytes in the outer package, never expand XLSX here.
            check(digest(z.read(prefix+n))==f['official_sha256'],'outer/inner source mismatch')
    mem={m['member']:m for m in d['members']};check(set(mem)==set(TRAIN+TEST),'split membership')
    check(all(mem[k]['split']=='train' for k in TRAIN) and all(mem[k]['split']=='test' for k in TEST),'split phase')
    for n in sorted({m['archive'] for m in mem.values()}):
        with zipfile.ZipFile(SOURCE/n) as z:
            check(safe_zip(z)=={m['member'] for m in mem.values() if m['archive']==n},'inner names')
            for a in z.infolist():
                m=mem[a.filename];check((a.file_size,a.compress_size,f'{a.CRC:08x}')==(m['bytes'],m['compressed_bytes'],m['crc32']),'exact member identity')
    return d,mem


def load_real(phase,budget):
    d,mem=source_gate();allowed=TRAIN if phase=='train' else TEST
    records=[];rows=[];opened=budget.vol('source-open')
    try:
        for member in allowed:
            m=mem[member];check(m['split']==('train' if phase=='train' else 'test'),'disallowed source open')
            opened.write(js({'opening':member,'phase':phase}),True)
            with zipfile.ZipFile(SOURCE/m['archive']) as z:
                data=z.read(member);check(len(data)==m['bytes'],'member size')
            r,ignored=xlsx_rows(data);rows.append(r)
            rec={'member':member,'sha256':digest(data),'bytes':len(data),'rows':len(r),'style_tail':ignored,'row_sha256':digest(fb(r))}
            records.append(rec);opened.write(js(rec),True)
    finally:opened.close()
    # Exact pre/post original integrity; no new member decode.
    source_gate();budget.json('source-receipt.json',{'split_sha256':SPLIT_SHA,'source_sha256':d['outer_zip_sha256'],'phase':phase,'opens':records,'count':len(records),'other_members_opened':0})
    return rows,records


def features(rows):
    allx=[];ally=[];all_anchor=[];slices=[];offset=0
    for row in rows:
        check(row.shape==(len(row),4) and 3<=len(row)<=MAX_ROWS and np.all(np.isfinite(row)) and np.all(row>=0) and np.all(row<=SCALE),'projection/source shape')
        s=row/SCALE;x=np.concatenate((s[:-2],s[1:-1]),axis=1);d=(row[2:,2:]-row[1:-1,2:])/3.5
        allx.append(x);ally.append(d);all_anchor.append(row[1:-1,2:]);slices.append(slice(offset,offset+len(x)));offset+=len(x)
    return np.concatenate(allx),np.concatenate(ally),np.concatenate(all_anchor),slices


def init(seed,shared):
    g=np.random.Generator(np.random.PCG64(seed));out=[]
    def layer(d,h):
        l=math.sqrt(6/(d+h));return g.uniform(-l,l,(d,h)).ravel()
    if shared:
        out.extend([layer(8,20),np.zeros(20)])
        for i in range(2):out.extend([layer(20,1),np.zeros(1)])
    else:
        for i in range(2):out.extend([layer(8,11),np.zeros(11),layer(11,1),np.zeros(1)])
    r=np.concatenate(out);check(r.shape==(222,),'param count');return r


def network(theta,x,shared):
    if shared:
        h=np.tanh(x@theta[:160].reshape(8,20)+theta[160:180]);heads=theta[180:].reshape(2,21)
        return h@heads[:,:20].T+heads[:,20],h
    h=[];p=[]
    for t in theta.reshape(2,111):
        v=np.tanh(x@t[:88].reshape(8,11)+t[88:99]);h.append(v);p.append(v@t[99:110]+t[110])
    return np.stack(p,1),h


def norm(x):return float(np.linalg.norm(x))

def gradient(theta,x,d,arm):
    shared=arm!='S0';p,h=network(theta,x,shared);e=(p-d)/len(x);loss=np.mean((p-d)**2,axis=0)*.5
    if shared:
        g=[];head=[]
        for j,t in enumerate(theta[180:].reshape(2,21)):
            dh=(e[:,j,None]*t[:20])*(1-h*h)
            g.append(np.concatenate(((x.T@dh).ravel(),np.sum(dh,axis=0))))
            head.append(np.concatenate((h.T@e[:,j],[np.sum(e[:,j])])))
        effective=[g[0] if arm!='Dg' else np.zeros(180),g[1] if arm!='Dw' else np.zeros(180)]
        total=np.concatenate((effective[0]+effective[1],*head))
        parts=np.stack(g);used=np.stack(effective)
        return total,parts,used,head,loss
    else:
        g=[];head=[];total=[]
        for j,t in enumerate(theta.reshape(2,111)):
            dh=(e[:,j,None]*t[99:110])*(1-h[j]*h[j])
            g.append(np.concatenate(((x.T@dh).ravel(),np.sum(dh,axis=0))))
            head.append(np.concatenate((h[j].T@e[:,j],[np.sum(e[:,j])])))
            total.extend([g[-1],head[-1]])
        parts=np.stack(g);return np.concatenate(total),parts,parts.copy(),head,loss


def adam(theta,m,v,grad,step):
    a=.9*m+.1*grad;b=.999*v+.001*(grad*grad)
    delta=.003*(a/(1-.9**step))/(np.sqrt(b/(1-.999**step))+1e-8)
    return theta-delta,a,b


def batch_step(theta,m,v,x,d,arm,step):
    grad,raw,used,heads,loss=gradient(theta,x,d,arm)
    new,mm,vv=adam(theta,m,v,grad,step)
    if arm!='S0':
        trunk=theta[:180];tm=m[:180];tv=v[:180];after=new[:180]
        p0=adam(trunk,tm,tv,used[1],step)[0];p1=adam(trunk,tm,tv,used[0],step)[0]
        overlap=int(np.count_nonzero((np.abs(raw[0])>1e-10)&(np.abs(raw[1])>1e-10)))
        vals=[norm(raw[0]),norm(raw[1]),float(raw[0]@raw[1]),norm(used[0]),norm(used[1]),norm(grad[:180]),norm(after-trunk),norm(after-p0),norm(after-p1),norm(heads[0]),norm(heads[1]),norm(new[180:201]-theta[180:201]),norm(new[201:]-theta[201:]),float(loss[0]),float(loss[1])]
    else:
        # Distinct trunks: no shared coordinate or sum/dot on common parameters.
        # The removed-same-expert calculation is an audit of separate updates.
        inds=np.r_[np.arange(99),np.arange(111,210)];trunk=theta[inds];tm=m[inds];tv=v[inds];after=new[inds];zero=np.zeros(99)
        p0=adam(trunk,tm,tv,np.r_[zero,used[1]],step)[0];p1=adam(trunk,tm,tv,np.r_[used[0],zero],step)[0];overlap=0
        vals=[norm(raw[0]),norm(raw[1]),0.,norm(used[0]),norm(used[1]),norm(grad[inds]),norm(after-trunk),norm(after-p0),norm(after-p1),norm(heads[0]),norm(heads[1]),norm(new[99:111]-theta[99:111]),norm(new[210:]-theta[210:]),float(loss[0]),float(loss[1])]
    check(np.all(np.isfinite(vals)) and np.all(np.isfinite(new)),'nonfinite gradient/parameter')
    return new,mm,vv,grad,raw,used,p0,p1,overlap,vals


def permutation(seed,slices,n):
    r=np.random.Generator(np.random.PCG64(seed+100000));epochs=[r.permutation(n) for _ in range(EPOCHS)]
    r=np.random.Generator(np.random.PCG64(seed+1000009));mm=np.zeros((2,n),dtype=np.int64)
    for s in slices:
        for j in range(2):mm[j,s]=s.start+r.permutation(s.stop-s.start)
    return epochs,mm


def save_sample(budget,name,idx,x,d,theta,m,v,grad,raw,used,p0,p1,new,mm,vv,step):
    # Fixed header: B, trunk size per head, alternative vector size, step.
    payload=struct.pack('<4I',len(idx),raw.shape[1],len(p0),step)+ib(idx)+b''.join(fb(a) for a in (x,d,theta,m,v,grad,raw,used,p0,p1,new,mm,vv))
    budget.put(name,payload)


def train_networks(x,d,slices,budget):
    parents=[];reports=[];perms=[]
    for seed in SEEDS:
        epochs,mp=permutation(seed,slices,len(x));mismatch={}
        for j in range(2):
            bad=int(np.count_nonzero(d[mp[j],j]!=d[:,j]));check(bad>0,'mismatch auxiliary not changed')
            mismatch[str(j)]={'sha256':digest(ib(mp[j])),'fixed_points':int(np.count_nonzero(mp[j]==np.arange(len(x)))),'changed_label':bad}
            budget.put(f'perm-{seed}-aux{j}.bin',ib(mp[j]))
        perms.append({'seed':seed,'epoch_sha256':[digest(ib(e)) for e in epochs],'mismatch':mismatch})
        common=init(seed,True)
        for ai,arm in enumerate(ARMS):
            theta=common.copy() if arm!='S0' else init(seed,False);ini=theta.copy();m=np.zeros(222);v=m.copy();step=0;pass_count=0;hc=[0,0]
            labels=d.copy()
            if arm=='Mg':labels[:,0]=d[mp[0],0]
            if arm=='Mw':labels[:,1]=d[mp[1],1]
            log=budget.vol(f'grad-{seed}-{arm}');samples=[];start=time.monotonic()
            try:
                for ei,order in enumerate(epochs):
                    nb=(len(order)+BATCH-1)//BATCH
                    for bi in range(nb):
                        idx=order[bi*BATCH:(bi+1)*BATCH];xx=x[idx];dd=labels[idx];step+=1
                        new,mm,vv,grad,raw,used,p0,p1,overlap,vals=batch_step(theta,m,v,xx,dd,arm,step)
                        log.write(SUMMARY.pack(seed,ai,ei,bi,len(idx),step,overlap,0,*vals))
                        if vals[11]>1e-10:hc[0]+=1
                        if vals[12]>1e-10:hc[1]+=1
                        if all(vals[i]>1e-10 for i in (0,1,6,7,8)) and overlap>0:pass_count+=1
                        if arm in ('Dg','Dw'):
                            j=0 if arm=='Dg' else 1
                            check(vals[3+j]==0 and vals[7+j]==0,'detached trunk changed by stopped gradient')
                        if ei in (0,49,99) and bi in (0,nb-1):
                            name=f'sample-{seed}-{arm}-{ei}-{bi}.bin'
                            save_sample(budget,name,idx,xx,dd,theta,m,v,grad,raw,used,p0,p1,new,mm,vv,step);samples.append(name)
                        theta,m,v=new,mm,vv
            finally:log.close()
            elapsed=time.monotonic()-start
            # Save completed arm even if its scientific gradient hard gate fails.
            budget.put(f'state-{seed}-{arm}.bin',fb(np.r_[ini,theta,m,v]))
            rec={'seed':seed,'arm':arm,'steps':step,'labels_per_head':len(x)*EPOCHS,'init_sha256':digest(fb(ini)),'parent_sha256':digest(fb(theta)),'summary':log.info(),'samples':samples,'joint_effective_batches':pass_count,'head_updated_batches':hc,'parameters':222,'trunk_parameters':180 if arm!='S0' else 198,'forward_macs':200 if arm!='S0' else 198}
            reports.append(rec);budget.json(f'receipt-{seed}-{arm}.json',rec);budget.json(f'elapsed-{seed}-{arm}.json',{'seconds':elapsed})
            if arm=='S':check(pass_count*10>=9*step and min(hc)*10>=9*step,'S effective joint/head gradient gate')
            if arm in ('Dg','Dw','Mg','Mw'):check(min(hc)*10>=9*step,'ablation head training gate')
            parents.append(theta)
        budget.json(f'permutation-{seed}.json',perms[-1])
    return parents,reports,perms


def design(x,family):
    if family=='NARX':return np.column_stack([x]+[x[:,i]*x[:,j] for i,j in PAIRS])
    return x


def ridge(x,d,a,family):
    z=design(x,family);mz=z.mean(0);my=d.mean(0);X=z-mz;Y=d-my;n=len(X);G=X.T@X+n*a*np.eye(X.shape[1]);C=X.T@Y
    if family=='R1':
        val,V=np.linalg.eigh(G);check(np.min(val)>0,'nonpositive ridge Gram')
        inv=(V/np.sqrt(val))@V.T;M=inv@C;_,sing,vt=np.linalg.svd(M,full_matrices=False)
        if sing[0]==0:B=np.zeros_like(C)
        else:
            if sing[0]==sing[1]:
                # Equal eigenvalues in the two-dimensional output space.
                q=np.array([1.,0.])
            else:q=vt[0]
            B=inv@((M@q)[:,None]*q[None,:])
    else:B=np.linalg.solve(G,C)
    bias=my-mz@B
    return np.r_[B.ravel(),bias],G,C,mz,my


def linear_pred(theta,x,family):
    z=design(x,family);return z@theta[:-2].reshape(z.shape[1],2)+theta[-2:]


def fit_baselines(x,d,anchors,slices,budget):
    fitted=[];records=[];all_idx=np.arange(len(x));
    for family in ('VARX','NARX','R1'):
        folds=[]
        for a in LAMBDAS:
            vals=[]
            for s in slices:
                inds=np.r_[all_idx[:s.start],all_idx[s.stop:]];th,G,C,mz,my=ridge(x[inds],d[inds],a,family)
                e=3.5*(linear_pred(th,x[s],family)-d[s]);vals.append(np.mean(np.abs(e),axis=0).tolist())
            folds.append({'lambda':a,'mae_by_fold_head':vals,'macro':float(np.mean(vals))})
        best=min(folds,key=lambda w:(w['macro'],-w['lambda']));th,G,C,mz,my=ridge(x,d,best['lambda'],family)
        budget.put(f'ridge-{family}.bin',b''.join(fb(a) for a in (th,G,C,mz,my)))
        rec={'family':family,'folds':folds,'selected':best['lambda'],'parameters':len(th),'parent_sha256':digest(fb(th)),'gram_shape':list(G.shape)}
        fitted.append(th);records.append(rec);budget.json(f'ridge-{family}.json',rec)
    return fitted,records


def train_phase(rows,records,budget):
    check(len(rows)==4,'four train runs');x,d,anchors,slices=features(rows)
    for i,r in enumerate(rows):budget.put(f'train-{i}.bin',fb(r))
    # Rows contain all investment windows from the original four runs. Projection
    # order/bytes are frozen independently of every per-epoch permutation.
    budget.put('train-x.bin',fb(x));budget.put('train-d.bin',fb(d))
    models,audits,perms=train_networks(x,d,slices,budget)
    fitted,baselines=fit_baselines(x,d,anchors,slices,budget)
    parent=MAGIC+b''.join(fb(a) for a in models+fitted);check(len(parent)==PARENT_SIZE,'parent size')
    budget.put('parents.bin',parent)
    return {'source_records':records,'rows':[len(r) for r in rows],'windows':len(x),'x_sha256':digest(fb(x)),'d_sha256':digest(fb(d)),'parent_bytes':len(parent),'parent_sha256':digest(parent),'networks':audits,'permutations':perms,'baselines':baselines,'model_count':len(models)+len(fitted),'hard_pass':True}


def unpack_parent(b):
    check(len(b)==PARENT_SIZE and b[:8]==MAGIC,'parent ABI');a=np.frombuffer(b[8:],dtype='<f8');check(np.all(np.isfinite(a)),'parent nonfinite');n=18*222
    return a[:n].reshape(18,222),a[n:n+18],a[n+18:n+108],a[n+108:]


def reference(parent,raw):
    x,d,anchor,_=features([raw]);ns,var,nar,r1=unpack_parent(parent);o=[]
    for i,v in enumerate(ns):o.append(anchor+3.5*network(v,x,ARMS[i%6]!='S0')[0])
    o.append(anchor);o.append(anchor+3.5*(x[:,6:8]-x[:,2:4]))
    for theta,family in ((var,'VARX'),(nar,'NARX'),(r1,'R1')):o.append(anchor+3.5*linear_pred(theta,x,family))
    return np.stack(o,axis=1)


def read_exact(f,n):
    out=bytearray()
    while len(out)<n:
        b=f.read(n-len(out));check(b,'actor short read');out.extend(b)
    return bytes(out)


def stream_run(binary,parent,raw,budget,i):
    vol=budget.vol(f'run-{i}-wire');errpath=budget.path/f'run-{i}.stderr';err=open(errpath,'xb',buffering=0)
    t=time.monotonic();p=subprocess.Popen([str(binary)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,bufsize=0)
    got=[];sent=0;recv=0
    def put(data):
        nonlocal sent
        check(p.stdin.write(data)==len(data),'short IPC input');sent+=len(data)
    try:
        put(b'B'+parent);ack=read_exact(p.stdout,1);recv+=1;check(ack==b'\1','native parent reject')
        for k,r in enumerate(raw):
            if k>=2:
                put(b'P');res=read_exact(p.stdout,RESPONSE.size);recv+=len(res)
                vals=RESPONSE.unpack(res);check(all(math.isfinite(v) for v in vals),'native nonfinite prediction')
                # All 46 values landed and file buffers flushed BEFORE the target
                # row can enter the native pipe. This is not fsync/power-loss proof.
                vol.write(b'P'+res,True);got.append(vals)
            frame=ROW.pack(b'R',*r);vol.write(frame,True);put(frame)
        p.stdin.close();check(p.wait(timeout=5)==0 and not p.stdout.read(1),'actor exit/extra output')
    finally:
        if p.poll() is None:p.kill();p.wait()
        p.stdin.close();p.stdout.close();err.close();vol.close()
        budget.charge(errpath.stat().st_size)
        budget.json(f'run-{i}-custody.json',{'pid':p.pid,'returncode':p.returncode,'elapsed':time.monotonic()-t,'sent':sent,'received':recv,'wire':vol.info()})
    preds=np.array(got).reshape(len(raw)-2,len(METHODS),2);ref=reference(parent,raw)
    worst=float(np.max(np.abs(ref-preds)));check(worst<=1e-11,'native/independent numerical comparator')
    check(vol.total==ROW.size*len(raw)+(1+RESPONSE.size)*(len(raw)-2),'true wire count')
    return preds,{'max_native_reference_bar':worst,'wire':vol.info(),'origins':len(raw)-2,'row_count':len(raw),'raw_sha256':digest(fb(raw))}


def metrics(pred,raw):
    e=pred-raw[2:,None,2:];n=len(e);a=np.abs(e);k=math.ceil(.95*n)-1
    return {'count':n,'mae':a.mean(0).tolist(),'rmse':np.sqrt(np.mean(e*e,0)).tolist(),'bias':np.mean(e,0).tolist(),'p95':np.sort(a,axis=0)[k].tolist(),'max_positive':np.max(e,0).tolist(),'min_signed':np.min(e,0).tolist(),'out_of_range_count':np.count_nonzero((pred<0)|(pred>3.5),axis=0).tolist(),'out_of_range_rate':np.mean((pred<0)|(pred>3.5),axis=0).tolist(),'finite_count':np.count_nonzero(np.isfinite(pred),axis=0).tolist()}


def science(recs):
    # 5 fixed run indices, then macro and mutually exclusive nominal groups.
    a=np.asarray([m['scores']['mae'] for m in recs]);macro=a.mean(0);groups={k:a[list(v)].mean(0) for k,v in GROUPS.items()}
    def gain(c,s):
        return {'candidate':float(s),'baseline':float(c),'improvement':float(c-s),'required':float(max(.05*c,.002)),'pass':bool(c-s>=max(.05*c,.002))}
    def noninfer(delta):return {'worst_increase':float(np.max(delta)),'pass':bool(np.all(delta<=.005)),'difference':np.asarray(delta).tolist()}
    out={}
    for p in (0,1):
        seeds=[];other=1-p
        for j,seed in enumerate(SEEDS):
            i=6*j;s0=i+1;de=i+(3 if p==0 else 2);mis=i+(5 if p==0 else 4)
            gains={METHODS[c]:gain(macro[c,p],macro[i,p]) for c in (s0,de,mis)}
            strong_macro=np.min(macro[18:],axis=0);strong_group={k:np.min(v[18:],axis=0) for k,v in groups.items()}
            s0gate={'runs':noninfer(a[:,i,:]-a[:,s0,:]),'groups':noninfer(np.stack([v[i]-v[s0] for v in groups.values()])), 'other_macro':noninfer(np.array([macro[i,other]-macro[s0,other]]))}
            strong={'macro':noninfer(macro[i]-strong_macro),'runs':noninfer(a[:,i,:]-np.min(a[:,18:,:],axis=1)),'groups':noninfer(np.stack([v[i]-strong_group[k] for k,v in groups.items()]))}
            mature=gain(strong_macro[p],macro[i,p]);passed=all(g['pass'] for g in gains.values()) and all(g['pass'] for g in s0gate.values()) and all(g['pass'] for g in strong.values())
            seeds.append({'seed':seed,'gains':gains,'s0_noninferiority':s0gate,'strong_noninferiority':strong,'mature_gain':mature,'shared_pass':passed,'method_pass':passed and mature['pass']})
        out[('gas','water')[p]]={'seeds':seeds,'shared_pass':all(s['shared_pass'] for s in seeds),'method_pass':all(s['method_pass'] for s in seeds)}
    return {'tasks':out,'shared_pattern':'reciprocal' if all(t['shared_pass'] for t in out.values()) else 'asymmetric' if any(t['shared_pass'] for t in out.values()) else 'none','method_gate':any(t['method_pass'] for t in out.values()),'macro_mae':macro.tolist(),'group_mae':{k:v.tolist() for k,v in groups.items()},'worst_group_mae':np.max(np.stack(list(groups.values())),axis=0).tolist()}


def test_phase(rows,records,binary,parent,budget):
    check(len(rows)==5,'five heldout runs');unpack_parent(parent);recs=[]
    for i,r in enumerate(rows):
        budget.put(f'test-{i}.bin',fb(r));pred,wire=stream_run(binary,parent,r,budget,i);recs.append({'run':i,'scores':metrics(pred,r),**wire})
    # All diagnostics grouped with the same run-equal weighting; counts summed.
    aggregate={}
    for name in ('mae','rmse','bias','p95','out_of_range_rate','max_positive','min_signed'):
        vals=np.asarray([r['scores'][name] for r in recs]);aggregate[name]={'macro':vals.mean(0).tolist(),'groups':{k:vals[list(v)].mean(0).tolist() for k,v in GROUPS.items()}}
    for name in ('out_of_range_count','finite_count'):
        vals=np.asarray([r['scores'][name] for r in recs]);aggregate[name]=vals.sum(0).tolist()
    return {'source_records':records,'parent_sha256':digest(parent),'methods':list(METHODS),'runs':recs,'origins':sum(r['origins'] for r in recs),'aggregate':aggregate,'gates':science(recs),'hard_pass':True}


def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser();ap.add_argument('phase',choices=('train','test'));ap.add_argument('--out',required=True,type=Path);ap.add_argument('--binary',required=True,type=Path);ap.add_argument('--binary-sha',required=True);ap.add_argument('--parent-dir',type=Path);ap.add_argument('--parent-sha');ap.add_argument('--receipt-sha');a=ap.parse_args()
    check(sha(a.binary)==a.binary_sha,'native binary pin');script_sha=sha(Path(__file__));b=Budget(a.out)
    if a.phase=='train':
        check(not any((a.parent_dir,a.parent_sha,a.receipt_sha)),'train cannot import parent');rows,rec=load_real('train',b);out=train_phase(rows,rec,b)
    else:
        check(a.parent_dir and a.parent_sha and a.receipt_sha,'test requires explicitly authorized sealed parents');p=a.parent_dir/'parents.bin';r=a.parent_dir/'train-receipt.json'
        check(sha(p)==a.parent_sha and sha(r)==a.receipt_sha,'parent/receipt independent pins');parent=p.read_bytes();receipt=json.loads(r.read_text());unpack_parent(parent)
        check(receipt['phase']=='train' and receipt['hard_pass'] and receipt['source_split_sha256']==SPLIT_SHA and receipt['native_sha256']==a.binary_sha and receipt['script_sha256']==script_sha and receipt['parent_sha256']==a.parent_sha,'parent scope/version/train receipt')
        check([q['member'] for q in receipt['source_records']]==list(TRAIN) and len(receipt['networks'])==18,'train source receipt scope')
        rows,rec=load_real('test',b);out=test_phase(rows,rec,a.binary.resolve(),parent,b)
    out.update({'phase':a.phase,'source_split_sha256':SPLIT_SHA,'native_sha256':a.binary_sha,'script_sha256':script_sha});b.json(a.phase+'-receipt.json',out)
    b.json('manifest.json',b.manifest());print(json.dumps({'phase':a.phase,'hard_pass':True,'output_sha256':sha(b.path/(a.phase+'-receipt.json')),'bytes':b.total},sort_keys=True))

if __name__=='__main__':main()
