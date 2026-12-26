"""SAA01 conserved Q57; one actual shared world, two own movement accounts."""
from copy import deepcopy

Q=57
MOTION=("XP2","XN2","XP1","YP1")


class Ledger:
    def __init__(self):
        self.reserve=[20,20]
        self.body=[2,2]
        self.source=6
        self.cargo=0
        self.depots=[3,4]
        self.spent=0
        self.delivered=False
        self.acquired=None
        self.snapshot()

    def snapshot(self):
        cells=(*self.reserve,*self.body,self.source,self.cargo,*self.depots,self.spent)
        assert all(type(n) is int and n>=0 for n in cells) and sum(cells)==Q
        assert all(n>0 for n in self.reserve) and self.body==[2,2]
        assert type(self.delivered) is bool and self.acquired in (None,"LOCAL","FAR")
        return dict(reserve=self.reserve[:],body=self.body[:],source=self.source,
                    cargo=self.cargo,depots=self.depots[:],spent=self.spent,
                    delivered=self.delivered,acquired=self.acquired,total=Q)

    def tick(self,t,actions,dx,source_gate,home_gate,depot_gate):
        assert 1<=t<=13 and len(actions)==len(dx)==2 and len(depot_gate)==2
        new=deepcopy(self)
        events=[]
        receipts=[("NONE",0),("NONE",0)]
        def log(k,**r):
            events.append(dict(k=k,**r,after=new.snapshot()))
        for i,cmd in enumerate(actions):
            if cmd in MOTION and dx[i]>0:
                assert new.reserve[i]>2
                new.reserve[i]-=2
                new.spent+=2
                log("motion",actor=i,cost=2,actual_dx_q=dx[i],command=cmd)
            elif cmd=="H" and dx[i]>0:
                log("passive_displacement",actor=i,cost=0,actual_dx_q=dx[i],command=cmd)
        cmd=actions[0]
        if cmd=="PICK":
            assert t<=8
            if source_gate and new.source==6 and new.cargo==0:
                new.source,new.cargo=0,6
                receipts[0]=("PICK",6)
            else:
                receipts[0]=("DENIED",0)
            log("pickup",outcome=receipts[0][0],amount=receipts[0][1],eligible=source_gate)
        elif cmd=="DELIVER":
            assert t<=8
            if home_gate and new.cargo==6 and not new.delivered:
                new.reserve[0]+=new.cargo
                new.cargo=0
                new.delivered=True
                receipts[0]=("DELIVER",6)
            else:
                receipts[0]=("DENIED",0)
            log("delivery",outcome=receipts[0][0],amount=receipts[0][1],eligible=home_gate)
        elif cmd in ("LOCAL","FAR"):
            i=int(cmd=="FAR")
            assert t>=9
            if new.delivered and new.acquired is None and depot_gate[i] and new.depots[i]==3+i:
                n=new.depots[i]
                new.depots[i]=0
                new.reserve[0]+=n
                new.acquired=cmd
                receipts[0]=(cmd,n)
            else:
                receipts[0]=("DENIED",0)
            log("grant",station=cmd,outcome=receipts[0][0],amount=receipts[0][1],eligible=depot_gate[i])
        for i in (0,1):
            assert new.reserve[i]>1,"unexpected insolvency, no candidate commit"
            new.reserve[i]-=1
            new.spent+=1
            log("upkeep",actor=i,cost=1)
        new.snapshot()
        return new,events,receipts
