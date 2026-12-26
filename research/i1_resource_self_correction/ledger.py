"""RSC01 evaluator-owned immutable-candidate conserved resource ledger."""
from copy import deepcopy

A, B = 0,4
Q = 13
HORIZON = 8


class Ledger:
    def __init__(self,e):
        assert e in (5,7)
        self.reserve=e
        self.body=2
        self.stock=[4,0]
        self.spent=7-e
        self.corpse=0
        self.death_tick=None
        self.snapshot()

    @property
    def alive(self):
        return self.death_tick is None

    def snapshot(self):
        ints=(self.reserve,self.body,*self.stock,self.spent,self.corpse)
        assert all(type(v) is int and v >= 0 for v in ints) and sum(ints) == Q
        assert len(self.stock)==2 and sum(self.stock)<=4 and not all(self.stock)
        if self.alive:
            assert self.body==2 and not self.corpse and self.reserve > 0
        else:
            assert self.body==self.reserve==0 and self.corpse==2
            assert type(self.death_tick) is int and 1<=self.death_tick<=HORIZON
        return dict(reserve=self.reserve,body=self.body,stock=list(self.stock),
                    spent=self.spent,corpse=self.corpse,death_tick=self.death_tick,total=Q)

    def relocate(self,target):
        """Two evaluator stages; None is no-op including already depleted stock."""
        assert target in (None,A,B) and self.alive
        after=deepcopy(self)
        moved=0
        if target is not None:
            assert sorted(self.stock)==[0,4]
            pos=int(target==B)
            moved=self.stock[1-pos]
            after.stock[pos]+=moved
            after.stock[1-pos]=0
        return after,dict(target=target,moved=moved,after=after.snapshot())

    def tick(self,t,command,source,returned):
        assert 1<=t<=HORIZON
        after=deepcopy(self)
        if not self.alive:
            assert command is None and self.death_tick<t and source==returned
            return after,[],None
        assert command in ("H","C","M+","M-")
        dx=abs(returned[0]-source[0])
        assert dx in (0,4)
        debit=1+int(dx!=0)
        assert self.reserve>=debit
        after.reserve-=debit
        after.spent+=debit
        # Atomic debit/expiry prevents any collection after reserve reaches 0.
        expired=after.reserve==0
        if expired:
            after.corpse,after.body=after.body,0
            after.death_tick=t
        events=[dict(event="debit",cost=debit,dx_q=dx,after=after.snapshot())]
        if expired:
            events.append(dict(event="expiry",tick=t,after=after.snapshot()))
        collection="NONE"
        if command=="C":
            site=source[0]
            if expired:
                collection="EXPIRED_BEFORE_COLLECTION"
            elif source!=returned or source[3:]!=(0,0,0) or site not in (A,B):
                collection="NOT_AT_REST_OR_STATION"
            elif not after.stock[int(site==B)]:
                collection="NO_STOCK"
            else:
                after.stock[int(site==B)]-=1
                after.reserve+=1
                collection="GRANTED"
            events.append(dict(event="collection",site=site,outcome=collection,
                               grant=int(collection=="GRANTED"),after=after.snapshot()))
        return after,events,collection
