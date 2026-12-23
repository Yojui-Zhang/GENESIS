"""Offline R18-D ruler. No command-line entry, repair, OBJ normalization or I/O on import."""
from fractions import Fraction as Q
import re

class Stop(Exception):
    pass

def need(ok, message):
    if not ok:
        raise Stop(message)

def readmesh(stream):
    # A common exact integer scale. Unrepresentable or excessively long numbers stop.
    scale = 10**48
    dec = re.compile(rb'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,2})?\Z')
    verts, parent, directed, used = [], [], {}, set()
    total, nf = 0, 0
    for line in stream:
        need(len(line) <= 256, "OBJ line bound")
        t = line.split()
        need(len(t) == 4, "non-native OBJ row")
        if t[0] == b'v':
            need(nf == 0 and len(verts) < 25000, "OBJ vertex order/count")
            xyz = []
            for k in t[1:]:
                need(len(k) <= 49 and dec.fullmatch(k), "coordinate grammar")
                x = Q(k.decode("ascii")) * scale
                need(x.denominator == 1, "coordinate not exactly representable")
                # A printed coordinate is not a certificate for its pre-rounding source.
                # Reject ambiguous edges on both fine and coarse, including printed +/-1.
                need(abs(x) < scale and abs(x)+Q(5,10**12)*scale <= scale,
                     "original coordinate domain not certified by full rounding cell")
                xyz.append(x.numerator)
            parent.append(len(verts)); verts.append(tuple(xyz))
            continue
        need(t[0] == b'f' and nf < 30000, "OBJ face grammar/count")
        need(all(1 <= len(v) <= 5 and v.isdigit() for v in t[1:]), "face index grammar")
        i, j, k = (int(v)-1 for v in t[1:])
        need(len({i,j,k}) == 3 and min(i,j,k)>=0 and max(i,j,k)<len(verts), "face indices")
        a,b,c = verts[i],verts[j],verts[k]
        u = tuple(y-x for x,y in zip(a,b)); v = tuple(y-x for x,y in zip(a,c))
        cross = (u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        need(sum(w*w for w in cross)*10**24 >= scale**4, "degenerate face")
        total += sum(x*y for x,y in zip(a,cross))  # a dot ((b-a) cross (c-a)) = det(a,b,c)
        for x,y in ((i,j),(j,k),(k,i)):
            key=(min(x,y),max(x,y)); d=1 if x<y else -1
            if key in directed:
                need(directed[key] == -d, "edge incidence or inconsistent winding")
                directed[key]=0
            else:
                directed[key]=d
            while parent[x]!=x:
                parent[x]=parent[parent[x]]; x=parent[x]
            while parent[y]!=y:
                parent[y]=parent[parent[y]]; y=parent[y]
            parent[y]=x
        used.update((i,j,k)); nf+=1
    need(nf>0 and all(v==0 for v in directed.values()), "open mesh")
    need(len(used)==len(verts) and sum(i==v for i,v in enumerate(parent))==1, "components/unused vertex")
    need(len(verts)-len(directed)+nf==0 and total>0, "Euler or orientation")
    s=Q(total,6*scale**3)
    delta=Q(5,10**12)
    err=3*nf*delta*(1+delta)**2
    need(s-err>0, "volume denominator bound")
    spans=[]
    for u in range(3):
        spans.append(Q(max(v[u] for v in verts)-min(v[u] for v in verts),scale)*Q(23,2))
    return {"V":s,"lo":s-err,"hi":s+err,"F":nf,"vertices":len(verts),"span":spans}

def ratio(a,c):
    need(a["lo"]>0 and c["lo"]>0,"nonpositive interval")
    return c["lo"]/a["hi"],c["hi"]/a["lo"]

def label(lo,hi):
    if Q(95,100)<=lo<=hi<=Q(105,100): return "COARSE_NOT_OVER"
    if lo<=hi<Q(95,100) or Q(105,100)<lo<=hi: return "COARSE_OVER"
    return "UNKNOWN"

def positive(fine):
    va=Q(".15170121244324158"); vc=Q(".14063679840983467"); d=Q(".07293556758847008")
    for result,ref in ((fine["A"],va),(fine["C"],vc)):
        need(result["lo"]<=ref<=result["hi"] and result["V"]/result["V"]-1==0, "sealed fine identity/volume")
    lo,hi=ratio(fine["A"],fine["C"])
    need(lo<=vc/va<=hi and lo<=1-d<=hi and hi<Q(95,100), "sealed fine over-threshold ratio/control")
    return lo,hi

def as_receipt(x):
    return {"faces":x["F"],"vertices":x["vertices"],"span_grid":[str(q) for q in x["span"]],
            "signed":str(x["V"]),"bounds":[str(x["lo"]),str(x["hi"])],
            "same_operand_identity_not_precision_test":str(x["V"]/x["V"]-1)}
