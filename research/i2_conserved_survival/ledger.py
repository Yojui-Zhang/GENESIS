"""Single research evaluator's exact disjoint-pool resource accounting."""
from copy import deepcopy

QUOTA=13

class Ledger:
    def __init__(self,initial,delay):
        assert initial in (6,8) and delay in (2,3)
        self.reserve={"A":initial,"B":1}
        self.body={"A":2,"B":2}
        self.alive={"A":True,"B":True}
        self.spent=8-initial
        self.available=0
        self.corpses={}
        self.delay=delay
        self.audit()
    def snapshot(self):
        return {"reserve":self.reserve.copy(),"body":self.body.copy(),"alive":self.alive.copy(),
                "spent":self.spent,"available":self.available,"corpses":self.corpses.copy(),
                "total":self.audit()}
    def audit(self):
        vals=[self.available,self.spent,*self.reserve.values(),*self.body.values(),
              *(remaining for remaining,death in self.corpses.values())]
        assert all(type(x) is int and x>=0 for x in vals)
        assert sum(vals)==QUOTA
        for name in ("A","B"):
            assert (name not in self.corpses and self.body[name]==2) if self.alive[name] else (
                name in self.corpses and self.body[name]==self.reserve[name]==0)
        return sum(vals)
    def event(self,events,kind,**fields):
        events.append({"kind":kind,**fields,"ledger_after":self.snapshot()})
    def debit(self,name,cost,t,events):
        assert self.alive[name] and self.reserve[name]>=cost>0
        self.reserve[name]-=cost
        self.spent+=cost
        self.event(events,"debit",entity=name,amount=cost)
        if self.reserve[name]==0:
            self.expire(name,t,events)
    def expire(self,name,t,events):
        assert self.alive[name] and self.reserve[name]==0 and name not in self.corpses
        amount=self.body[name]
        self.body[name]=0
        self.alive[name]=False
        self.corpses[name]=(amount,t)
        self.event(events,"expiry",entity=name,amount=amount,death_tick=t)
    def release(self,t,events):
        for name,(remaining,death) in list(self.corpses.items()):
            if remaining and t-death>=self.delay:
                self.corpses[name]=(remaining-1,death)
                self.available+=1
                self.event(events,"release",source=name,amount=1)
    def sensor(self,t):
        # Explicit public aggregate region receipt, not the evaluator ledger or personal reserves.
        return self.available,tuple(sorted((remaining,max(1,death+self.delay-t))
                              for remaining,death in self.corpses.values() if remaining))
    def candidate(self,t,action,old_pose,new_pose):
        after=deepcopy(self); events=[]
        x,v=old_pose; nx,nv=new_pose
        if self.alive["A"]:
            assert action in ("H","M","C") and nx-x in (0,4)
            after.debit("A",1+int(nx!=x),t,events)
        else:
            assert action is None
        if self.alive["B"]:
            after.debit("B",1,t,events)
        if action=="C":
            eligible=(x,v)==(4,0) and (nx,nv)==(4,0)
            if not after.alive["A"]:
                after.event(events,"collection_denied",reason="EXPIRED_BEFORE_COLLECTION",eligible=eligible)
            elif not eligible:
                after.event(events,"collection_denied",reason="NOT_AT_REST_STATION",eligible=eligible)
            elif after.available==0:
                after.event(events,"collection_denied",reason="NO_STOCK",eligible=eligible)
            else:
                after.available-=1
                after.reserve["A"]+=1
                after.event(events,"collection_granted",amount=1,eligible=True)
        after.release(t,events)
        after.audit()
        for name in ("A","B"):
            assert after.alive[name]==(after.reserve[name]>0)
        return after,events
