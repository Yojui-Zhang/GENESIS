"""Independent exact Fraction model and compatible-support verifier."""
from fractions import Fraction as F

# Independently spelled physical units, no policy imports.
PUBLIC=((F(4),F(2),F(0)),(F(8),F(2),F(0)),(F(2),F(3,2),F(0)),
        (F(2),F(2),F(0)),(F(6),F(3),F(0)),(F(6),F(3),F(1,2)))
DT=F(1,32)
INERTIA=F(1,64)


def step(index,grid,target):
    k,cap,d=PUBLIC[index]
    theta=F(grid[0],512)
    omega=F(grid[1],16)
    command=F(target,512)
    drive=k*(command-theta)-d*omega
    drive=min(cap,max(-cap,drive))
    new_omega=omega+DT*drive/INERTIA
    new_theta=theta+DT*new_omega
    assert -F(3,2)<=new_theta<=F(3,2)
    pos=new_theta*512
    speed=new_omega*16
    assert pos.denominator==1 and speed.denominator==1
    return int(pos),int(speed)


def path(index,sign):
    pos1=step(index,(0,0),sign*192)
    pos2=step(index,pos1,sign*448)
    return pos1,pos2


def compatible(indices,pre,command,post):
    allowed=tuple(i for i in indices if step(i,pre,command)==post)
    assert allowed
    return allowed


def choices(indices,sign):
    out=[]
    for q in (sign*128,sign*512):
        values={i:step(i,(0,0),q) for i in indices}
        good=0
        for i in indices:
            peers=[j for j in indices if values[j]==values[i]]
            if all(path(j,sign)==path(i,sign) for j in peers):
                good+=1
        out.append(good)
    return tuple(out)


def predict(indices,sign):
    all_paths=[path(i,sign) for i in indices]
    result=[]
    for endpoint in (0,1):
        first=all_paths[0][endpoint]
        result.append((1,first) if all(p[endpoint]==first for p in all_paths) else (0,(0,0)))
    return tuple(result)


def mask(indices):
    out=0
    for i in indices:
        out|=1<<i
    return out
