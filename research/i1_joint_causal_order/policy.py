"""JCO01 local actor: only own W24, named action menu and public goal."""
import struct

WIRE=struct.Struct(">BHHhhhhhhhhhB")
MOUNT,GOAL,COMMAND,RECEIPT,END=range(1,6)
NAMES=("A","B","C")
ZERO=(0,0,0)
INITIAL=(0,0,1024)
TARGET=(698,-511,548)
FIXED={"AB":3,"AC":5,"BC":6,"N":0}


def targets(mask,scale):
    assert 0<=mask<=7
    return tuple(scale if mask&(1<<i) else 0 for i in range(3))


def mask_of(values,scale):
    assert len(values)==3 and all(x in (0,scale) for x in values)
    return sum(1<<i for i,x in enumerate(values) if x)


def packet(kind,tick,command,marker,goal):
    assert len(command)==len(marker)==len(goal)==3
    return WIRE.pack(kind,tick,tick,*command,*marker,*goal,1)


class Actor:
    __slots__=("mode","tick","marker","goal","axes","pending","query_mask",
               "relation","ended","peak_bytes")
    def __init__(self,mode):
        assert mode in ("C","AB","AC","BC","N")
        self.mode=mode;self.tick=-1;self.marker=None;self.goal=ZERO
        self.axes=[];self.pending=None;self.query_mask=None;self.relation=0
        self.ended=False;self.peak_bytes=0
        self.bound()

    def bound(self):
        assert -1<=self.tick<=5 and len(self.axes)<=3 and self.relation in (-1,0,1)
        assert self.query_mask is None or self.query_mask in (0,3,5,6)
        # 64-byte fixed logical reserve: mode/tick/context, marker/goal triples,
        # axes (3), pending triple, selected mask/relation, flags and counters.
        # No history tape, hidden poses or other arm.
        self.peak_bytes=64

    def measured_y(self):
        assert self.axes.count("X")==2 and self.axes.count("Y")==1
        return self.axes.index("Y")

    def xs(self):
        y=self.measured_y()
        return tuple(i for i in range(3) if i!=y)

    def choose_query(self):
        assert self.tick==3 and self.goal==TARGET and self.pending is None
        if self.mode!="C":return FIXED[self.mode]
        return (1<<self.measured_y()) | (1<<self.xs()[0])

    def choose_final(self):
        assert self.tick==4 and self.goal==TARGET and self.pending is None
        y=self.measured_y()
        x1,x2=self.xs()
        if self.query_mask & (1<<y):
            tested=x1 if self.query_mask&(1<<x1) else x2
            assert self.relation in (-1,1)
            chosen=tested if self.relation>0 else (x2 if tested==x1 else x1)
            certainty=int(self.relation>0)
        else:
            assert self.relation==0
            chosen=x1;certainty=0
        return (1<<y)|(1<<chosen),certainty

    def consume(self,raw):
        kind,tick,paid,ua,ub,uc,x,y,z,gx,gy,gz,fresh=WIRE.unpack(raw)
        command=(ua,ub,uc);marker=(x,y,z);goal=(gx,gy,gz)
        assert paid==tick and fresh==1 and not self.ended
        if kind==MOUNT:
            assert self.tick==-1 and tick==0 and command==ZERO and marker==INITIAL and goal==ZERO
            self.tick=0;self.marker=marker
        elif kind==GOAL:
            assert self.tick==3 and tick==3 and self.pending is None
            assert command==ZERO and marker==self.marker and goal==TARGET and self.goal==ZERO
            self.goal=goal
        elif kind==COMMAND:
            assert tick==self.tick+1 and marker==self.marker and goal==self.goal and self.pending is None
            if tick<=3:
                assert command==targets(1<<(tick-1),1024) and goal==ZERO
            elif tick==4:
                assert goal==TARGET
                assert command==targets(self.choose_query(),2048)
                self.query_mask=mask_of(command,2048)
            else:
                assert tick==5 and goal==TARGET
                final,_=self.choose_final()
                assert command==targets(final,3072)
            self.pending=command
        elif kind==RECEIPT:
            assert tick==self.tick+1 and self.pending==command and goal==self.goal
            if tick<=3:
                assert len(self.axes)==tick-1 and z>0
                if x==0 and y<0:self.axes.append("X")
                elif x>0 and y==0:self.axes.append("Y")
                else:raise ValueError("ambiguous single motor marker")
                if tick==3:self.measured_y()
            elif tick==4:
                assert self.query_mask is not None
                if self.query_mask&(1<<self.measured_y()):
                    assert x>0 and y<0 and z>0
                    self.relation=(x+y>0)-(x+y<0)
                    assert self.relation!=0
                else:self.relation=0
            else:assert tick==5
            self.tick=tick;self.marker=marker;self.pending=None
        else:
            assert kind==END and self.tick==5 and tick==5 and self.pending is None
            assert command==ZERO and marker==self.marker and goal==self.goal==TARGET
            self.ended=True
        self.bound()
