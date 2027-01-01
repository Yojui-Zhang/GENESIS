"""Read-only, evaluator-only reconstruction for GNLE17. No simulator/policy imports or calls."""
import copy
from collections import deque
from functools import lru_cache
from struct import pack
D=((0,-1),(1,0),(0,1),(-1,0))
LAWS=(((1,3,6),(6,2,4)),((5,1,3),(2,6,3)),((3,6,1),(3,1,6)),((2,2,5),(5,1,1)))
def ck(ok,msg):
    if not ok: raise ValueError(msg)
def fnv(b):
    h=14695981039346656037
    for x in b:h=((h^x)*1099511628211)&0xffffffffffffffff
    return h
def pubhash(v):
    z=[-1 if c=='-' else int(c) for c in v['cells']]
    a=[0x384c4250,1]+[x for i,x in enumerate(z) if i%4!=3]+z[3::4]+[v[k] for k in ('dir','initial','hand','remaining','ref')]
    return fnv(pack('<'+'i'*len(a),*a))
def ix(b,p):
    x,y=p[0]+b['start'][0],p[1]+b['start'][1];n=b['size']
    ck(0<=x<n and 0<=y<n,'relative target outside world');return y*n+x
def body(b,s):return [s['pos'][i]-b['start'][i] for i in (0,1)]
def clean(s):return {k:v for k,v in s.items() if not k.startswith('_')}
def operate(b,s,code,strict=False):
    n=b['size'];x,y=s['pos'];dx,dy=D[s['dir']];X,Y=x+dx,y+dy
    f=Y*n+X if 0<=X<n and 0<=Y<n and b['walls_stations'][Y*n+X]!='#' else -1
    ck(not s['terminal'] and s['steps']<128 and 0<=code<=4,'late or illegal physical primitive')
    obj=s['objects'];mv=pi=dr=0;front=[X-b['start'][0],Y-b['start'][1]];initial=s['hand']
    if code==0 and f>=0: s['pos']=[X,Y];mv=1
    elif code in (1,2):s['dir']=(s['dir']+(1 if code==2 else -1))%4
    elif code==3 and initial==0 and f>=0 and f in obj:
        pi=1+obj.index(f);s['hand']=pi;obj[pi-1]=-1;s['_origin']=f
    elif code==4 and initial and f>=0 and f not in obj:
        ck(b['walls_stations'][f]=='0' and s['_origin']!=f,'illegal drop at station/origin')
        dr=initial;s['hand']=0;obj[dr-1]=f;del s['_origin']
    if strict:ck(code in (1,2) or mv or pi or dr,'nonprimitively valid evaluator witness')
    s['steps']+=1;s['terminal']=(s['steps']==128)
    return mv,pi,dr,front,initial
@lru_cache(maxsize=32000)
def sight(n,g,x,y,X,Y):
    if not (0<=X<n and 0<=Y<n):return False
    dx=abs(X-x);dy=abs(Y-y);sx=(X>x)-(X<x);sy=(Y>y)-(Y<y);i=j=0
    def ok(u,v):return 0<=u<n and 0<=v<n and g[n*v+u]!='#'
    while (x,y)!=(X,Y):
        k=(2*i+1)*dy-(2*j+1)*dx
        if k==0:
            if not ok(x+sx,y) or not ok(x,y+sy):return False
            x+=sx;y+=sy;i+=1;j+=1
        elif k<0:x+=sx;i+=1
        else:y+=sy;j+=1
        if (x,y)!=(X,Y) and not ok(x,y):return False
    return True
def ingest(b,s,v,known,terrain):
    ck((v['dir'],v['hand'],v['remaining'],v['ref'],v['initial'])==(s['dir'],s['hand'],128-s['steps'],b['ref'],b['state']['dir']) and len(v['cells'])==100,'invalid local body/clock')
    n=b['size'];g=b['walls_stations'];x,y=s['pos'];dx,dy=D[s['dir']];rx,ry=D[(s['dir']+1)%4]
    for i in range(25):
        f,r=i//5-2,i%5-2;X,Y=x+dx*f+rx*r,y+dy*f+ry*r;tile=v['cells'][4*i:4*i+4]
        if not sight(n,g,x,y,X,Y):ck(tile=='-00-','visible data outside lawful sensor');continue
        z=Y*n+X;grid=g[z];obj=s['objects'].index(z)+1 if z in s['objects'] else 0
        ck(tile[:3]==str(int(grid=='#'))+str(0 if grid=='#' else int(grid))+str(obj) and (tile[3]=='-' if grid=='#' else tile[3] in '012'),'local observation differs from physical world')
        if grid!='#':ck(terrain.setdefault(z,tile[3])==tile[3],'terrain changed')
        known[X-b['start'][0],Y-b['start'][1]]=tile
def lawful(known,p):
    seen={tuple(p)};q=deque(seen)
    while q:
        x,y=q.popleft()
        for dx,dy in D:
            u=x+dx,y+dy
            if u not in seen and known.get(u,'-')[0]=='0':seen.add(u);q.append(u)
    return sorted(([x,y] for (x,y),v in known.items() if v[:3]=='000' and any((x+dx,y+dy) in seen for dx,dy in D)),key=lambda u:(u[1],u[0]))
def witness(b,s,token,dest,code,path):
    ck(code in (-1,0,1) and set(path)<=set('01234'),'bad reachability label')
    if code!=1:ck(path=='','nonwitness carried path');return False
    w=copy.deepcopy(s);pre=w['objects'][:];dst=ix(b,dest);ck(dst not in pre and b['walls_stations'][dst]=='0' and not w['hand'],'not a new transfer')
    for ch in path:operate(b,w,int(ch),True)
    ck(path and not w['hand'] and w['objects'][token-1]==dst and w['objects'][2-token]==pre[2-token],'pre-outcome witness failed physical replay')
    return True
def replay(b,start,initial,known,triples):
    s=copy.deepcopy(start);v=initial;k=dict(known);terrain={};paid=[];work=0
    ingest(b,s,v,k,terrain)
    for a,cm,h in triples:
        code=a['action']; step=s['steps']
        ck((a['world'],a['step'],a['charge'],a['body'],a['view'])==(b['world'],step,s['charge'],body(b,s),v),'submitted from different world/body/time')
        ck(cm['action']==h['action']==code and cm['step']==h['step']==step and cm['public']==pubhash(v),'precommit differs')
        m,pi,dr,front,initial_hand=operate(b,s,code)
        unit=LAWS[(b['owner']-1)%4][bool(initial_hand)][int(v['cells'][71])] if m else 1
        s['charge']+=unit;work+=unit
        ck((h['move'],h['pick'],h['drop'],h['front'],h['charge'],h['total'],h['halt'])==(bool(m),pi,dr,front,unit,s['charge'],s['terminal']),'native transaction/fee diverged')
        v=h['view'];ingest(b,s,v,k,terrain);paid.append((code,pi,dr,tuple(front),unit))
    return clean(s),v,k,paid,work
