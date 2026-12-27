"""E43 source-clock alignment using only delivered own observation and accepted own actions."""
from math import cos,isfinite,sin
import struct
from typing import NamedTuple

H=80
WARM=(0,1,0,1)
K=(164/147,410/147,1502653/44100,7667/882)
ZERO=(0.,0.,0.,0.)


class Packet(NamedTuple):
    tick: int
    source: int | None
    own: tuple | None


def expected_source(t,delay):
    return t-delay if t>=delay else None


def packet_ok(p,delay):
    if type(p) is not Packet or type(p.tick) is not int or not 0<=p.tick<=H:
        return False
    if p.source!=expected_source(p.tick,delay):
        return False
    if p.source is None:
        return p.own is None
    return (type(p.source) is int and type(p.own) is tuple and len(p.own)==4 and
            all(type(v) is float and isfinite(v) and struct.unpack("<f",struct.pack("<f",v))[0]==v for v in p.own))


def linear(own,u):
    x,v,theta,w=own
    force=10. if u==1 else -10.
    xacc=(-147/205)*theta+(40/41)*force
    thetaacc=(3234/205)*theta-(60/41)*force
    return (x+.02*v,v+.02*xacc,theta+.02*w,w+.02*thetaacc)


def nonlinear(own,u):
    x,v,theta,w=own
    force=10. if u==1 else -10.
    ct,st=cos(theta),sin(theta)
    temp=(force+.05*(w*w)*st)/1.1
    thetaacc=(9.8*st-ct*temp)/(.5*(4./3.-.1*(ct*ct)/1.1))
    xacc=temp-.05*thetaacc*ct/1.1
    return (x+.02*v,v+.02*xacc,theta+.02*w,w+.02*thetaacc)


def propagate(own,history,formula):
    out=own
    for _,u in history:
        out=formula(out,u)
    assert all(isfinite(v) for v in out)
    return out


def choose(own):
    score=K[0]*own[0]+K[1]*own[1]
    score+=K[2]*own[2]
    score+=K[3]*own[3]
    return int(score>0)


class Proposal(NamedTuple):
    packet: Packet
    history: tuple
    action: int
    forecast: tuple
    stale_action: int | None
    linear_action: int | None


def packed(p):
    # Oldest accepted action in bit0; absent high history bits are zero.
    n=sum(u<<i for i,(_,u) in enumerate(p.history))
    if p.stale_action is not None:
        n|=64|(p.stale_action<<4)
    if p.linear_action is not None:
        n|=128|(p.linear_action<<5)
    return n


class Actor:
    __slots__=("arm","delay","current","history","pending","proposals","receipts")
    def __init__(self,arm,initial):
        assert arm in ("F","S","L","P")
        self.arm=arm
        self.delay=0 if arm=="F" else 4
        assert packet_ok(initial,self.delay) and initial.tick==0
        self.current=initial
        self.history=()
        self.pending=None
        self.proposals=self.receipts=0

    def select(self,p):
        assert p is self.current and self.pending is None and self.proposals==self.receipts==p.tick<H
        assert tuple(t for t,_ in self.history)==tuple(range(max(0,p.tick-4),p.tick))
        assert all(type(u) is int and u in (0,1) for _,u in self.history)
        stale=linear_cmp=None
        if p.tick<4:
            # Common startup. Even F's valid current packet is not used.
            u,forecast=WARM[p.tick],ZERO
        else:
            assert p.source is not None and p.own is not None
            if self.arm in ("F","S"):
                forecast=p.own  # current measurement F, explicitly historical S
            else:
                assert p.tick-p.source==4 and tuple(t for t,_ in self.history)==tuple(range(p.source,p.tick))
                stale=choose(p.own)
                lin=propagate(p.own,self.history,linear)
                if self.arm=="L":
                    forecast=lin
                else:
                    linear_cmp=choose(lin)
                    forecast=propagate(p.own,self.history,nonlinear)
            u=choose(forecast)
        self.pending=Proposal(p,self.history,u,forecast,stale,linear_cmp)
        self.proposals+=1
        return self.pending

    def accept(self,proposal,new_packet):
        assert proposal is self.pending and proposal.packet is self.current and proposal.history is self.history
        assert packet_ok(new_packet,self.delay) and new_packet.tick==self.current.tick+1
        # The caller invokes this only after the actual selected wrapper.step return.
        self.history=(self.history+((self.current.tick,proposal.action),))[-4:]
        self.current=new_packet
        self.pending=None
        self.receipts+=1
