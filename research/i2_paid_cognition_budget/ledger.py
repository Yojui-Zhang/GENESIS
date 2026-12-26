"""Conserved research evaluator resource stock; one active individual, no reproduction."""
from copy import deepcopy
class Ledger:
    def __init__(self,reserve,full):
        assert reserve in (5,6) and full in ("X","Y")
        self.reserve=reserve; self.body=2
        self.stock={a:4 if a==full else 0 for a in ("X","Y")}
        self.spent=7-reserve; self.corpse=0; self.death_tick=None; self.alive=True
        self.queries=0; self.audit()
    def audit(self):
        vals=(self.reserve,self.body,self.spent,self.corpse,*self.stock.values())
        assert all(type(v) is int and v>=0 for v in vals) and sum(vals)==13
        assert self.body==2 if self.alive else self.body==self.reserve==0
        return sum(vals)
    def snapshot(self):
        return {"reserve":self.reserve,"body":self.body,"stock":self.stock.copy(),
                "spent":self.spent,"corpse":self.corpse,"death_tick":self.death_tick,
                "alive":self.alive,"queries":self.queries,"total":self.audit()}
    def event(self,events,kind,**fields):
        events.append({"kind":kind,**fields,"ledger_after":self.snapshot()})
    def debit(self,cost,t,events,reason):
        assert self.alive and self.reserve>=cost>0
        self.reserve-=cost; self.spent+=cost
        self.event(events,"debit",amount=cost,reason=reason)
        if self.reserve==0:
            assert self.death_tick is None and self.corpse==0
            self.corpse=self.body; self.body=0; self.alive=False; self.death_tick=t
            self.event(events,"expiry",tick=t)
    def query(self,axis,at_origin):
        assert self.queries==0 and self.alive and at_origin and axis in ("X","Y")
        candidate=deepcopy(self); events=[]
        candidate.queries=1
        candidate.debit(1,0,events,"inquiry")
        if not candidate.alive:
            candidate.event(events,"query_denied",reason="EXPIRED_BEFORE_READ")
            response=None
        else:
            # The only remote stock read: selected address after paid debit.
            response=(axis,candidate.stock[axis],candidate.reserve,candidate.alive)
            candidate.event(events,"query_read",axis=axis)
        return candidate,events,response
    def tick(self,t,command,old,new):
        after=deepcopy(self); events=[]
        x,y,vx,vy=old; nx,ny,nvx,nvy=new
        if self.alive:
            assert command in ("H","MX","MY","C")
            distance=abs(nx-x)+abs(ny-y)
            assert distance in (0,4)
            after.debit(1+int(distance!=0),t,events,"maintenance_and_actual_travel")
        else:assert command is None
        if command=="C":
            site="X" if (nx,ny)==(4,0) else "Y" if (nx,ny)==(0,4) else None
            eligible=site is not None and (x,y,vx,vy)==(nx,ny,0,0) and (nvx,nvy)==(0,0)
            if not after.alive:
                after.event(events,"collection_denied",reason="EXPIRED_BEFORE_COLLECTION",site=site,eligible=eligible)
            elif not eligible:
                after.event(events,"collection_denied",reason="NOT_AT_REST_STATION",site=site,eligible=eligible)
            elif after.stock[site]==0:
                after.event(events,"collection_denied",reason="NO_STOCK",site=site,eligible=eligible)
            else:
                after.stock[site]-=1; after.reserve+=1
                after.event(events,"collection_granted",site=site,amount=1,eligible=True)
        if after.death_tick is not None:
            assert t-after.death_tick<4 # all actual expiry returns beyond this task horizon
        assert after.alive==(after.reserve>0)
        after.audit()
        return after,events
