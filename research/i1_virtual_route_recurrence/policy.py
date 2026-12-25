"""VRD02 actor: public wire and own completed probe receipts only."""
import struct
from functools import lru_cache
from math import prod

WIRE=struct.Struct(">BHHBbbbB")
RESET,PRE,PROBE,COMMAND,RECEIPT,POST,TERMINAL=range(1,8)
UNKNOWN,OPEN,BLOCKED=range(3)
A,B,X,Y=range(1,5)
LEFT,RIGHT,UP,DOWN=range(1,5)
VECTORS={LEFT:(-1,0,0),RIGHT:(1,0,0),UP:(0,1,0),DOWN:(0,-1,0)}


def packet(kind,tick,cue,pose,value=0):
    return WIRE.pack(kind,tick,tick,cue,*pose,value)


@lru_cache(maxsize=None)
def values(n,a,b):
    """Exact integer-scaled D/Q; no world access, terminal horizon known."""
    assert 0<=n<=12 and 1<=a<=13 and 1<=b<=13 and a+b+n-1<=13
    if n==0:
        return (1,0,0)
    t=a+b
    den=prod(range(t,t+n))
    tail=prod(range(t+1,t+n))
    direct=36*den+(t+n-1)*min(values(n-1,a,b)[1:])
    q=(28*a+38*b)*tail+a*min(values(n-1,a+1,b)[1:])+b*min(values(n-1,a,b+1)[1:])
    assert den>0 and 0<=direct<2**64 and 0<=q<2**64
    return (den,direct,q)


class Actor:
    def __init__(self,mode,horizon):
        assert mode in ("C","P","Q","D") and horizon in (3,12)
        self.mode,self.horizon=mode,horizon
        self.episode=-1
        self.tick=0
        self.pose=(0,0,0)
        self.cue=0
        self.pending=None
        self.steps=0
        self.ends=[]
        self.preferred=None
        self.counts={X:[1,1],Y:[1,1]} if mode=="C" else {0:[1,1]} if mode=="P" else {}
        self.pre_seen=self.probe_seen=self.post_seen=self.terminal=False
        self.chosen=None
        self.last_post=None

    def consume(self,raw):
        kind,tick,cost,cue,x,y,z,value=WIRE.unpack(raw)
        assert tick==cost and z==0
        pose=(x,y,z)
        if kind==RESET:
            assert tick==self.tick and pose==(0,0,0) and value==0 and self.pending is None
            if 0<=self.episode<4:
                assert self.steps==20
                self.ends.append(self.pose[1])
            elif self.episode>=4:
                assert self.terminal
            self.episode+=1
            assert self.episode<4+self.horizon
            assert cue==((A,A,B,B)[self.episode] if self.episode<4 else (X,Y)[(self.episode-4)%2])
            self.pose,self.cue,self.steps=pose,cue,0
            self.pre_seen=self.probe_seen=self.post_seen=self.terminal=False
            self.chosen=None
            self.last_post=None
            if self.episode==4:
                al,ar,bl,br=self.ends
                assert sorted((al,ar))==[6,14] and (bl,br)==(6,6)
                self.preferred=LEFT if al==14 else RIGHT
                self.ends=[]
            return
        assert cue==self.cue and not self.terminal
        if kind==COMMAND:
            assert self.pending is None and tick==self.tick+1 and pose==self.pose and value in VECTORS
            if self.episode>=4:
                assert self.probe_seen
            self.pending=value
        elif kind==RECEIPT:
            assert self.pending==value and tick==self.tick+1
            self.tick,self.pose,self.pending=tick,pose,None
            self.steps+=1
        else:
            assert self.episode>=4 and self.pending is None and tick==self.tick and pose==self.pose
            if kind==PRE:
                assert self.steps==0 and not self.pre_seen and value==UNKNOWN
                self.pre_seen=True
            elif kind==PROBE:
                assert self.pre_seen and not self.probe_seen and self.steps==0 and self.chosen is not None
                assert value==(self.preferred if self.chosen else 0)
                self.probe_seen=True
            elif kind==POST:
                assert self.probe_seen and not self.post_seen
                forecast,_=self.postplan()
                assert value==forecast
                if self.chosen and self.mode in ("C","P"):
                    key=self.cue if self.mode=="C" else 0
                    self.counts[key][0 if value==OPEN else 1]+=1
                self.last_post=value
                self.post_seen=True
            elif kind==TERMINAL:
                assert self.post_seen and value==1 and pose==(0,16,0)
                expected=36 if not self.chosen else 28 if self.last_post==OPEN else 38
                assert self.steps==expected
                self.terminal=True
            else:
                raise AssertionError("invalid public event")

    def teaching(self):
        assert 0<=self.episode<4 and self.pose==(0,0,0)
        side=LEFT if self.episode%2==0 else RIGHT
        return (side,)*6+(UP,)*14

    def decide(self):
        assert self.episode>=4 and self.pre_seen and self.chosen is None and self.steps==0
        if self.mode in ("C","P"):
            left=self.horizon-(self.episode-4)
            n=(left+1)//2 if self.mode=="C" else left
            a,b=self.counts[self.cue if self.mode=="C" else 0]
            den,d,q=values(n,a,b)
            action=int(q<d)
            out=(a,b,n,action,den,d,q)
        else:
            action=int(self.mode=="Q")
            out=(0,0,0,action,0,0,0)
        self.chosen=action
        return out

    def initial(self):
        assert self.probe_seen and self.steps==0
        return (self.preferred,)*6+(UP,)*8 if self.chosen else (LEFT,)*10+(UP,)*16+(RIGHT,)*10

    def postplan(self):
        assert self.probe_seen and not self.post_seen
        if not self.chosen:
            assert self.steps==0 and self.pose==(0,0,0)
            return UNKNOWN,()
        assert self.steps==14 and self.pose[0]==(-6 if self.preferred==LEFT else 6)
        y=self.pose[1]
        assert y in (6,8)
        back=RIGHT if self.preferred==LEFT else LEFT
        if y==8:
            return OPEN,(UP,)*8+(back,)*6
        return BLOCKED,(self.preferred,)*4+(UP,)*10+(back,)*10
