"""PET01 evaluator ledger: two nutrients, atomic paired settlement and upkeep."""
from copy import deepcopy

TOTAL=(26,22)
ZERO=(0,0)
ONE=(1,1)


def add(a,b):
    return tuple(x+y for x,y in zip(a,b))


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


class Ledger:
    def __init__(self,y):
        assert y in (12,8,9)
        self.reserve=[(14,6),(10,y)]
        self.body=[ONE,ONE]
        self.corpse=[ZERO,ZERO]
        self.death=[None,None]
        self.depot=(0,2)
        self.spent=(0,12-y)
        self.loan=0
        self.snapshot()

    def alive(self,i):
        return self.death[i] is None

    def snapshot(self):
        accounts=(*self.reserve,*self.body,*self.corpse,self.depot,self.spent)
        assert all(len(a)==2 and all(type(v) is int and v>=0 for v in a) for a in accounts)
        assert tuple(map(sum,zip(*accounts)))==TOTAL
        assert self.loan in (0,1)
        for i in (0,1):
            if self.alive(i):
                assert self.body[i]==ONE and self.corpse[i]==ZERO and sum(self.reserve[i])>0
            else:
                assert self.reserve[i]==self.body[i]==ZERO and sum(self.corpse[i])>=2
                assert 1<=self.death[i]<=8
        return dict(reserve=self.reserve[:],body=self.body[:],corpse=self.corpse[:],
                    death=self.death[:],depot=self.depot,spent=self.spent,loan=self.loan,total=TOTAL)

    def tick(self,t,intents,gate,depot_gate,dx):
        assert 1<=t<=8 and dx in (0,4)
        new=deepcopy(self)
        events=[]
        report=[["NONE",ZERO,ZERO],["NONE",ZERO,ZERO]]
        def log(k,**row):
            events.append(dict(k=k,**row,after=new.snapshot()))
        aa,ba=intents
        a,ac=aa if aa is not None else (None,0)
        b,bc=ba if ba is not None else (None,0)
        assert ac==0 and bc in (0,1,2)
        assert (a is not None)==self.alive(0) and (b is not None)==self.alive(1)
        assert a in (None,"H","M","C2","UNIT","REPAY","BULK")
        assert b in (None,"H","SERVE","REPAY") and (b=="SERVE")==bool(bc)
        assert a not in ("UNIT","REPAY","BULK") or t=={"UNIT":1,"REPAY":2,"BULK":4}[a]
        assert b!="SERVE" or t in (1,4)
        assert b!="REPAY" or t==2
        if a=="BULK":
            assert new.reserve[0][0]>=1
            new.reserve[0]=sub(new.reserve[0],(1,0))
            new.spent=add(new.spent,(1,0))
            log("fee",actor="A",cost=(1,0))
        if dx:
            assert a=="M" and new.reserve[0][0]>=1
            new.reserve[0]=sub(new.reserve[0],(1,0))
            new.spent=add(new.spent,(1,0))
            log("move",actor="A",cost=(1,0),dx_q=dx)
        if a in ("UNIT","BULK","REPAY") or b in ("SERVE","REPAY"):
            q=1 if a in ("UNIT","REPAY") else 2 if a=="BULK" else 0
            forward=(a in ("UNIT","BULK") and b=="SERVE" and q<=bc)
            reverse=(a==b=="REPAY" and new.loan==1)
            result="NO_MATCH"
            if a in ("UNIT","BULK","REPAY"):
                report[0][0]="NO_MATCH"
            if b in ("SERVE","REPAY"):
                report[1][0]="NO_MATCH"
            if forward or reverse:
                if gate:
                    gives=((q,0),(0,q)) if forward else ((0,1),(1,0))
                    before=new.reserve[:]
                    if all(min(sub(before[i],gives[i]))>=0 for i in (0,1)):
                        proposed=[add(sub(before[i],gives[i]),gives[1-i]) for i in (0,1)]
                        if all(sum(v)>0 for v in proposed):
                            new.reserve=proposed
                            result="MATCH"
                            report=[["MATCH",gives[i],gives[1-i]] for i in (0,1)]
                            if a=="UNIT":
                                assert new.loan==0
                                new.loan=1
                            if reverse:
                                new.loan=0
            log("peer",request=a,capacity=bc,peer_intent=b,quantity=q,outcome=result,
                gave=[rr[1] for rr in report],got=[rr[2] for rr in report],eligible=gate)
        if a=="C2":
            report[0][0]="NO_DEPOT"
            if depot_gate and new.depot[1]>=2 and new.reserve[0][0]>=3:
                new.reserve[0]=add(sub(new.reserve[0],(3,0)),(0,2))
                new.depot=add(sub(new.depot,(0,2)),(3,0))
                report[0]=["DEPOT",(3,0),(0,2)]
            log("depot",actor="A",outcome=report[0][0],gave=report[0][1],got=report[0][2],eligible=depot_gate)
        for i in (0,1):
            if not self.alive(i):
                continue
            enough=min(new.reserve[i])>=1
            if enough:
                new.reserve[i]=sub(new.reserve[i],ONE)
                new.spent=add(new.spent,ONE)
            expired=not enough or sum(new.reserve[i])==0
            if expired:
                # Atomically account for terminal debit/expiry before snapshot.
                new.corpse[i]=add(new.body[i],new.reserve[i])
                new.reserve[i]=new.body[i]=ZERO
                new.death[i]=t
            log("upkeep" if enough else "upkeep_denied",actor=i,paid=ONE if enough else ZERO)
            if expired:
                log("expiry",actor=i,tick=t)
        if t==2:
            assert new.loan==0
        new.snapshot()
        return new,events,report
