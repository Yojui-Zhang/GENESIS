"""RLC01 exact finite conserved token ledger and immutable ever-used identities."""
from copy import deepcopy
from typing import NamedTuple

Q=29


class Identity(NamedTuple):
    id: str
    born: int
    parents: tuple
    death: int | None


def guard_new_identity(registry,name):
    """First admission check, before resource/body/brain construction or cap."""
    if any(r.id==name for r in registry):
        raise ValueError("ever_used_id")


class Ledger:
    def __init__(self,delay):
        assert delay in (1,5)
        self.delay=delay
        self.registry=tuple(Identity(i,0,(),None) for i in ("A","B","D"))
        self.reserve={"A":11,"B":11,"D":1}
        self.body={"A":2,"B":2,"D":2}
        self.corpse=0
        self.pool=0
        self.spent=0
        self.snapshot()

    def active(self):
        return tuple(r.id for r in self.registry if r.death is None)

    def snapshot(self):
        ids=tuple(r.id for r in self.registry)
        assert len(ids)==len(set(ids)) and tuple(self.reserve)==tuple(self.body)==ids
        assert ids in (("A","B","D"),("A","B","D","C"))
        cells=(*self.reserve.values(),*self.body.values(),self.corpse,self.pool,self.spent)
        assert all(type(x) is int and x>=0 for x in cells) and sum(cells)==Q
        for r in self.registry:
            if r.death is None:
                assert self.reserve[r.id]>0 and self.body[r.id]==2
            else:
                assert r.id=="D" and r.death==1 and r.born==0 and not r.parents
                assert self.reserve[r.id]==self.body[r.id]==0
            if r.id=="C":
                assert r.born>0 and r.parents==("A","B")
        d=self.registry[2]
        assert d.death is not None or self.corpse==0
        assert 0<=self.corpse<=2 and 0<=self.pool<=2
        return dict(registry=[r._asdict() for r in self.registry],
                    reserve=self.reserve.copy(),body=self.body.copy(),corpse=self.corpse,
                    pool=self.pool,spent=self.spent,total=Q)

    def tick(self,t,proposals,collect_gate,birth_gate,attempt_deceased=False):
        assert 1<=t<=8 and tuple(proposals)==self.active()
        next_l=deepcopy(self)
        events=[]
        diagnostic=None
        reports={i:("NONE",0) for i in proposals}
        def event(k,**r):
            events.append(dict(k=k,**r,after=next_l.snapshot()))
        for i,cmd in proposals.items():
            assert cmd in ("H","COLLECT","BIRTH")
            assert i in ("A","B") or cmd=="H"
            assert next_l.reserve[i]>=1
            next_l.reserve[i]-=1
            next_l.spent+=1
            expiry=next_l.reserve[i]==0
            if expiry:
                # Debit and expiry are one staged state, never obsolete alive E0.
                assert i=="D" and t==1 and next_l.corpse==0
                next_l.corpse=next_l.body[i]
                next_l.body[i]=0
                next_l.registry=tuple(Identity(r.id,r.born,r.parents,t) if r.id==i else r
                                      for r in next_l.registry)
                reports[i]=("EXPIRED",0)
            event("upkeep",id=i,amount=1)
            if expiry:
                event("expiry",id=i,tick=t,locked=next_l.corpse)
        # Same-cut proposals already fixed. Stable public A-first allocation.
        for i in ("A","B"):
            if proposals[i]=="COLLECT":
                if not collect_gate[i]:
                    reports[i]=("NOT_ELIGIBLE",0)
                elif next_l.pool==0:
                    reports[i]=("NO_STOCK",0)
                else:
                    assert next_l.reserve[i]>0
                    next_l.pool-=1
                    next_l.reserve[i]+=1
                    reports[i]=("COLLECT_GRANTED",1)
                event("collection",id=i,eligible=collect_gate[i],outcome=reports[i][0],amount=reports[i][1])
        offers=tuple(i for i in ("A","B") if proposals[i]=="BIRTH")
        if offers:
            if len(offers)==2:
                assert birth_gate and all(next_l.reserve[i]>3 for i in offers)
                if attempt_deceased:
                    # Actual paired precommits and geometry, post-upkeep, prior
                    # to any birth contribution, body construction or C cap.
                    assert t==5 and next_l.corpse==0
                    assert next_l.reserve["A"]==next_l.reserve["B"]==7
                    staged=next_l.snapshot()
                    event_count=len(events)
                    try:
                        guard_new_identity(next_l.registry,"D")
                    except ValueError as exc:
                        assert str(exc)=="ever_used_id"
                    else:
                        raise AssertionError("deceased identity unexpectedly accepted")
                    assert next_l.snapshot()==staged and len(events)==event_count
                    diagnostic=dict(requested="D",eligible_pair=True,offers=offers,
                                    birth_gate=birth_gate,staged_post_upkeep=staged,
                                    reason="ever_used_id",before_contribution_body_cap=True,
                                    staged_unchanged=True)
                guard_new_identity(next_l.registry,"C")
                assert len(next_l.registry)==3
                for i in offers:
                    next_l.reserve[i]-=3
                    reports[i]=("CREATED",3)
                next_l.registry+= (Identity("C",t,("A","B"),None),)
                next_l.reserve["C"]=4
                next_l.body["C"]=2
                event("birth",offers=offers,outcome="CREATED",id="C",contribution=(3,3))
            else:
                assert len(offers)==1
                i=offers[0]
                reports[i]=("UNMATCHED",0)
                event("birth",offers=offers,outcome="UNMATCHED",id=None,contribution=(0,0))
        d=next_l.registry[2]
        if d.death is not None and next_l.corpse and t-d.death>=next_l.delay:
            next_l.corpse-=1
            next_l.pool+=1
            event("release",source="D",amount=1,remaining=next_l.corpse)
        next_l.snapshot()
        assert (diagnostic is not None)==attempt_deceased
        return next_l,events,reports,diagnostic
