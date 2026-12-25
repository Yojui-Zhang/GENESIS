"""VSI01 actor. Six PUBLIC hypotheses, no world/fixture/geometry import."""
import struct

WIRE=struct.Struct(">BHHbBhhhB")
RESET,CHOICE,FORECAST1,FORECAST2,COMMAND,RECEIPT,END=range(1,8)
HYPOTHESES=((4,1024,0),(8,1024,0),(2,768,0),(2,1024,0),(6,1536,0),(6,1536,1))
TEACH,QUERY,HELDOUT=range(3)
LOW,HIGH=128,512
GOALS=(192,448)


def packet(kind,tick,sign,phase,u,state,known=1):
    return WIRE.pack(kind,tick,tick,sign,phase,u,*state,known)


def motor_step(h,state,u):
    """Candidate exact dyadic integer model; h=(k,T512,d_num)."""
    k,limit,d_num=HYPOTHESES[h]
    theta,omega=state
    drive=max(-limit,min(limit,k*(u-theta)-16*d_num*omega))
    assert drive%16==0,"dyadic model outside declared domain"
    omega+=drive//16
    theta+=omega
    assert -768<=theta<=768
    return theta,omega


def trajectory(h,sign):
    first=motor_step(h,(0,0),GOALS[0]*sign)
    return first,motor_step(h,first,GOALS[1]*sign)


def mask(support):
    return sum(1<<h for h in support)


def filter_support(support,state,u,outcome):
    result=tuple(h for h in support if motor_step(h,state,u)==outcome)
    assert result,"no public hypothesis compatible with actual receipt"
    return result


def scores(support,sign):
    out=[]
    for q in (LOW*sign,HIGH*sign):
        cells={}
        for h in support:
            cells.setdefault(motor_step(h,(0,0),q),[]).append(h)
        out.append(sum(len(cell) for cell in cells.values()
                       if len({trajectory(h,sign) for h in cell})==1))
    return tuple(out)


def forecasts(support,sign):
    paths=[trajectory(h,sign) for h in support]
    return tuple((1,next(iter(values))) if len(values)==1 else (0,(0,0))
                 for values in (set(path[i] for path in paths) for i in range(2)))


class Actor:
    def __init__(self,mode,sign):
        assert mode in ("C","L","H","N") and sign in (-1,1)
        self.mode,self.sign=mode,sign
        self.phase=-1
        self.tick=0
        self.state=(0,0)
        self.steps=0
        self.pending=None
        self.support=tuple(range(len(HYPOTHESES)))
        self.chosen=None
        self.choice_seen=False
        self.predictions=None
        self.forecast_count=0
        self.ended=False

    def choose(self):
        assert self.phase==QUERY and self.steps==0 and self.chosen is None and not self.choice_seen
        low,high=scores(self.support,self.sign)
        if self.mode=="C":
            action=LOW if low>=high else HIGH
        else:
            action={"L":LOW,"H":HIGH,"N":0}[self.mode]
        self.chosen=self.sign*action
        return mask(self.support),len(self.support),low,high,self.chosen

    def predict(self):
        assert self.phase==HELDOUT and self.steps==0 and self.predictions is None
        self.predictions=forecasts(self.support,self.sign)
        full=int(all(known for known,_ in self.predictions))
        return mask(self.support),full,self.predictions

    def consume(self,data):
        kind,tick,cost,sign,phase,u,theta,omega,known=WIRE.unpack(data)
        state=(theta,omega)
        assert tick==cost and sign==self.sign and not self.ended
        if kind==RESET:
            assert tick==self.tick and phase==self.phase+1 and phase in (TEACH,QUERY,HELDOUT)
            assert self.pending is None and u==0 and state==(0,0) and known==1
            if self.phase==TEACH:
                assert self.steps==1
            elif self.phase==QUERY:
                assert self.choice_seen and self.steps==int(self.chosen!=0)
            self.phase=phase
            self.state=(0,0)
            self.steps=0
            return
        assert phase==self.phase
        if kind==CHOICE:
            assert self.phase==QUERY and self.chosen is not None and not self.choice_seen and self.steps==0
            assert self.pending is None and tick==self.tick and u==self.chosen and state==self.state and known==1
            self.choice_seen=True
        elif kind in (FORECAST1,FORECAST2):
            assert self.phase==HELDOUT and self.steps==0 and self.predictions is not None
            assert self.pending is None and tick==self.tick and self.forecast_count==(kind-FORECAST1)
            index=self.forecast_count
            assert u==self.sign*GOALS[index] and (known,state)==self.predictions[index]
            self.forecast_count+=1
        elif kind==COMMAND:
            assert self.pending is None and tick==self.tick+1 and state==self.state and known==1
            if self.phase==TEACH:
                assert self.steps==0 and u==self.sign*256
            elif self.phase==QUERY:
                assert self.steps==0 and self.choice_seen and self.chosen!=0 and u==self.chosen
            else:
                assert self.forecast_count==2 and self.steps<2 and u==self.sign*GOALS[self.steps]
            self.pending=(u,self.state)
        elif kind==RECEIPT:
            assert self.pending is not None and tick==self.tick+1 and known==1
            command,pre=self.pending
            assert command==u and pre==self.state
            if self.phase in (TEACH,QUERY):
                self.support=filter_support(self.support,pre,u,state)
            # Heldout receipt is delivered, but never updates either prediction
            # or the support used for this assessment.
            self.state=state
            self.tick=tick
            self.steps+=1
            self.pending=None
        elif kind==END:
            assert self.phase==HELDOUT and self.steps==2 and self.forecast_count==2
            assert tick==self.tick and u==0 and known==1 and state==self.state and self.pending is None
            self.ended=True
        else:
            raise AssertionError("invalid public packet")
