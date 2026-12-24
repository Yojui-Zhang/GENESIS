"""Independent exact dual-ridge under no more than two lawful labeled origins."""
from fractions import Fraction as Q
import json
import math
from pathlib import Path
import sys

D = Q(995,1000)
L = Q(1,100)
Z = Q(0)
H = 2

def clip(v):
    return min(Q(1),max(Z,v))

def dot(x,y):
    return sum(a*b for a,b in zip(x,y))

def correction(x, samples):
    if not samples:
        return Z
    if len(samples)==1:
        xa,r = samples[0]
        return r*dot(x,xa)/(L+dot(xa,xa))
    assert len(samples)==2
    (xa,r0),(xb,r1)=samples
    a=dot(xa,xa)+L/D
    b=dot(xa,xb)
    c=dot(xb,xb)+L
    det=a*c-b*b
    return dot(x,xa)*(c*r0-b*r1)/det + dot(x,xb)*(a*r1-b*r0)/det

class Oracle:
    """No Gram recurrence or C++ state introspection; exact recompute from ≤2 rows."""
    def __init__(self):
        self.tape={}
        self.samples=[]
        self.fast=Z
        self.slow=Z
        self.acq=None

    def step(self,t,measurement,new_base):
        due=self.tape.pop(t-H,None)
        scored=None
        f='NoOrigin'
        if due is not None:
            x,base,issued=due
            if measurement is None:
                f='Missing'
            elif self.acq==measurement[0]:
                f='Uncertain'
            else:
                f='Applied'
                self.acq,y=measurement
                self.samples.append((x,y-base))
                e=y-clip(base)
                self.fast=(15*self.fast+e)/16
                self.slow=(127*self.slow+e)/128
                scored=issued
        p=None
        if new_base is not None:
            x=(Q(1),self.fast,self.slow)
            p=clip(new_base+correction(x,self.samples))
            self.tape[t]=(x,new_base,p)
        return p,scored,f

def expected_case(kind,arm):
    overlap=kind=='overlap'
    sw={'changed':2,'same':7,'equivalent':2,'overlap':1}[kind]
    off=Q(1,4) if kind=='changed' else Z
    offsets={t:Q(1,4)+(off if t>=sw else Z)
             for t in ((0,1) if overlap else (0,1,2,4))}
    measures={2:(15,Q(1,2)),3:(15,Q(1,2))} if overlap else {2:(19,Q(1,2)),4:(39,Q(5,8))}
    streams=[Oracle()] if arm=='mixed' else [Oracle(),Oracle()]
    rows=[]
    for t in range(4 if overlap else 7):
        issued=int(t>=sw) if t in offsets else -1
        due=int(t-H>=sw) if t-H in offsets else -1
        results=[]
        for v,stream in enumerate(streams):
            results.append(stream.step(t,measures.get(t) if arm=='mixed' or v==due else None,
                                       offsets.get(t) if arm=='mixed' or v==issued else None))
        p=results[0 if arm=='mixed' or issued!=1 else 1][0]
        s,f=results[0 if arm=='mixed' or due!=1 else 1][1:]
        raw=[r[2] for r in results]
        counts=[len(z.samples) for z in streams]
        if arm=='mixed':
            raw.append('-');counts.append(0)
        rows.append((issued,due,p,s,f,*raw,*counts))
    return rows

def close(actual,expected):
    if expected is None:
        assert actual=='-',actual
        return 0.
    v=float(actual)
    assert math.isfinite(v)
    e=abs(v-float(expected))
    assert e<=1e-10,(actual,str(expected))
    return e

def main(path):
    data=Path(path).read_text().splitlines()
    tag,m,pair,triple=data.pop(0).split('\t')
    assert tag=='sizeof_model' and 0<int(m)<=4096 and int(pair)==2*int(m) and int(triple)==3*int(m)
    expected={(kind,arm):expected_case(kind,arm) for kind in ('changed','same','equivalent','overlap')
              for arm in ('mixed','isolated')}
    count=0
    max_error=0.
    stats={}
    for line in data:
        kind,arm,t,issued,due,p,s,f,raw0,raw1,n0,n1=line.split('\t')
        key=(kind,arm)
        a,b,pr,sc,fb,fa,fn,c0,c1=expected[key].pop(0)
        st=stats.setdefault(kind,{}).setdefault(arm,{'rows':[],'issued':0,'applied':0,'missing':0,
                                                    'uncertain':0,'total_abs_error':0.})
        assert int(t)==len(st['rows'])
        assert (int(issued),int(due),f,raw0,raw1,int(n0),int(n1))==(a,b,fb,fa,fn,c0,c1)
        max_error=max(max_error,close(p,pr),close(s,sc))
        st['issued']+=int(p!='-')
        st['applied']+=int(f=='Applied')
        st['missing']+=int(f=='Missing')
        st['uncertain']+=int(f=='Uncertain')
        if f=='Applied':
            y=Q(1,2) if kind=='overlap' or int(t)==2 else Q(5,8)
            st['total_abs_error']+=float(abs(y-sc))
        st['rows'].append({'t':int(t),'version_issued':a,'version_due':b,'prediction':p,
                           'scored_prediction':s,'feedback':f,'native_updates':[int(n0),int(n1)],
                           'exact_prediction':str(pr) if pr is not None else None,
                           'exact_scored':str(sc) if sc is not None else None})
        count+=1
    assert all(not rows for rows in expected.values())
    assert count==50
    for kind in ('changed','same','equivalent'):
        for arm in ('mixed','isolated'):
            st=stats[kind][arm]
            assert (st['issued'],st['applied'],st['missing'])==(4,2,2)
            assert st['rows'][6]['prediction']=='-'
    assert stats['changed']['mixed']['rows'][2]['exact_prediction']=='151/202'
    assert stats['changed']['isolated']['rows'][2]['exact_prediction']=='1/2'
    assert stats['changed']['isolated']['rows'][4]['exact_prediction']=='63/101'
    assert stats['same']['mixed']['rows']==stats['same']['isolated']['rows']
    assert stats['equivalent']['mixed']['total_abs_error']<stats['equivalent']['isolated']['total_abs_error']
    assert stats['overlap']['mixed']['issued']==stats['overlap']['isolated']['issued']==2
    assert stats['overlap']['mixed']['applied']==1 and stats['overlap']['mixed']['uncertain']==1
    assert stats['overlap']['isolated']['applied']==2  # intentionally UNSAFE cross-instance dedup
    print(json.dumps({'rows':count,'max_native_abs_error':max_error,
                      'sizeof_single_pair_three_body':[int(m),int(pair),int(triple)],
                      'cases':stats},sort_keys=True,indent=2))

if __name__=='__main__':
    main(sys.argv[1])
