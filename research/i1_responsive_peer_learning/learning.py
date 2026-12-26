"""Small action-conditioned empirical transition models; no world imports."""
from fractions import Fraction as F

H,M=0,1
COST=F(1,10)

def action_name(a):
    return "H" if a==H else "M"

def packet_check(p,peer=False):
    assert type(p) is tuple and len(p)==5
    t,x,v,r,previous=p
    assert all(type(i) is int for i in p[:4]) and 0<=t<=6
    assert -16<=x<=24 and -128<=v<=128 and 8<=r<=32
    assert previous=="INIT" if t==0 else previous in ((-1,0,1) if peer else (H,M))

class PredictiveIndividual:
    def __init__(self,mode):
        assert mode in ("learned","reset","pooled")
        self.mode=mode
        self.counts=(1,1) if mode=="pooled" else (1,1,1,1)
        self.last=None
        self.previous="INIT"
        self.context=None
        self.pending_context=None
        self.pending_mean=None
    def offset(self,context):
        return 0 if self.mode=="pooled" else 2*context
    def probability(self,c,context):
        i=self.offset(context)
        return F(c[i],c[i]+c[i+1])
    def plus(self,c,context,sign):
        i=self.offset(context)+(sign==2)
        return tuple(v+int(j==i) for j,v in enumerate(c))
    def values(self,n,g,context,c):
        assert n in (1,2) and context in (H,M)
        p=self.probability(c,context)
        vals={}
        for a in (H,M):
            if g-2-4*a<16:
                continue
            score=-COST*a
            for d,prob in ((-2,p),(2,1-p)):
                nextgap=g+d-4*a
                hypothetical=self.plus(c,context,d)
                value=F(int(20<=nextgap<=22)) if n==1 else max(self.values(n-1,nextgap,a,hypothetical).values())
                score+=prob*value
            vals[a]=score
        assert vals
        return vals
    def receive(self,packet):
        packet_check(packet)
        t,x,v,r,previous=packet
        assert t==(0 if self.last is None else self.last[0]+1) and previous==self.previous
        update=None
        if self.last is not None:
            dx=x-self.last[1]; dg=r-self.last[3]
            assert dx==4*self.previous
            db=dx+dg
            before=self.counts
            assert self.pending_mean is not None
            residual=F(db)-self.pending_mean
            if t==1:
                assert db==0 and self.pending_context is None
            else:
                assert db in (-2,2) and self.pending_context in (H,M)
                self.counts=self.plus(self.counts,self.pending_context,db)
            update={"tick":t,"lag_context":self.pending_context,"actual_dx_A":dx,
                    "actual_dx_B_inferred":db,"residual":str(residual),
                    "counts_before":before,"counts_after":self.counts}
            self.context=dx//4
            if t==4 and self.mode=="reset":
                update["reset_before"]=self.counts
                self.counts=(1,1,1,1)
                update["reset_after"]=self.counts
        self.last=packet
        return update
    def propose(self,packet):
        update=self.receive(packet)
        t,_,_,r,_=packet
        assert t<6
        if t<4:
            action=(H,H,M,H)[t]
            values=None
        else:
            values=self.values(6-t,r+8,self.context,self.counts)
            action=max(values,key=values.get)
        if t==0:
            self.pending_context=None
            self.pending_mean=F(0)
            p=None
        else:
            self.pending_context=self.context
            p=self.probability(self.counts,self.context)
            self.pending_mean=2-4*p
        self.previous=action
        return action,update,{"counts":self.counts,"lag_context":self.pending_context,
                              "pminus":str(p) if p is not None else None,
                              "peer_displacement_mean":str(self.pending_mean),
                              "values":None if values is None else {action_name(a):str(v) for a,v in values.items()}}
    def finish(self,packet):
        update=self.receive(packet)
        assert packet[0]==6
        return 20<=packet[3]+8<=22,update

class ResponsivePeer:
    """Own local motion/previous receipt only; private possible goal change."""
    def __init__(self,policy,switchable):
        self.policy=tuple(policy)
        assert self.policy in ((-1,1),(1,-1))
        self.switchable=switchable
        self.closer=False
        self.last=None
        self.previous="INIT"
        self.response_context=None
    def receive(self,p):
        packet_check(p,peer=True)
        t,x,v,r,previous=p
        assert t==(0 if self.last is None else self.last[0]+1) and previous==self.previous
        event=None
        context=None
        if self.last is not None:
            dx=x-self.last[1]; dg=r-self.last[3]
            assert dx==2*self.previous
            infer=dx-dg
            assert infer in (0,4)
            context=infer//4
            switched=False
            if self.switchable and not self.closer and self.response_context==M and self.previous==-1 and dx==-2 and dg<0:
                self.closer=True
                switched=True
            event={"tick":t,"actual_dx_B":dx,"actual_dx_A_inferred":infer,
                   "new_context":context,"previous_response_context":self.response_context,
                   "switched_on_receipt":switched,"closer_goal":self.closer}
        self.last=p
        return context,event
    def propose(self,p):
        context,event=self.receive(p)
        assert p[0]<6
        if p[0]==0:
            self.previous=0
        elif self.closer:
            self.previous=-1 if p[3]+8>=18 else 0
        else:
            self.previous=self.policy[context]
        self.response_context=context
        return self.previous,event
    def finish(self,p):
        _,event=self.receive(p)
        assert p[0]==6
        return event
