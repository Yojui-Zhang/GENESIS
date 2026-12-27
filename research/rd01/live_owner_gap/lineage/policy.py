"""RSC01 actor policies: typed own observations only; no evaluator imports."""
from typing import NamedTuple

HORIZON = 8
MODES = ("candidate", "immediate", "stay", "cue")
A, B = 0, 4
TOTAL_STOCK = 4
GOAL = "survive"


class Own(NamedTuple):
    tick: int
    reserve: int
    alive: bool
    x_q: int
    vx_q: int
    local_stock: int
    previous: str
    collection: str


def check(p):
    assert type(p) is Own and type(p.tick) is int and 0 <= p.tick <= HORIZON
    assert type(p.reserve) is int and 0 <= p.reserve <= 7
    assert type(p.alive) is bool and p.alive == (p.reserve > 0)
    assert (p.x_q,p.vx_q) in ((A,0),(B,0),(B,128),(A,-128))
    assert type(p.local_stock) is int and 0 <= p.local_stock <= TOTAL_STOCK
    assert (p.previous,p.collection) in (("INIT","NONE"),("H","NONE"),
        ("M+","NONE"),("M-","NONE"),("C","GRANTED"),("C","NO_STOCK"))
    assert (p.tick == 0) == (p.previous == "INIT")
    if p.tick == 0:
        assert p.x_q == A and p.vx_q == 0 and p.local_stock == TOTAL_STOCK
        assert p.reserve in (5,7)


def projection(e, rem, x, vx, destination, stock):
    """Known nominal law, conditioned on stock persisting at destination.

    Front-loaded collections keep reserve constant after a successful debit.
    Any needed grant requires positive reserve after debit. No remote read.
    """
    assert e >= 0 and rem >= 0 and stock >= 0
    assert x in (A,B) and destination in (A,B)
    travel = int(x != destination)
    setup = int(vx != 0) + 2*travel
    ready = e - setup - travel
    room = rem - setup
    need = max(0,rem+1+travel-e)
    feasible = (e > rem if need == 0 else
                room >= need and ready >= 2 and stock >= need)
    return dict(site=destination,stock_support=stock,setup=setup,
                displacement_cost=travel,ready_reserve=ready,grant_slots=max(0,room),
                needed=need,feasible=feasible)


def local_decision(p):
    local = projection(p.reserve,HORIZON-p.tick,p.x_q,p.vx_q,p.x_q,p.local_stock)
    if p.vx_q == 0 and local["feasible"] and local["needed"] > 0:
        return "C", local
    return "H", local


def normal(p, stock_total, allow_switch):
    """Current local observation, plus supplied remaining own-stock support."""
    assert 0 <= p.local_stock <= stock_total <= TOTAL_STOCK
    cmd,local = local_decision(p)
    if cmd == "C" or p.reserve > HORIZON-p.tick or not allow_switch or p.local_stock:
        return cmd,local
    other = A if p.x_q == B else B
    remote = projection(p.reserve,HORIZON-p.tick,p.x_q,p.vx_q,other,
                        stock_total-p.local_stock)
    if remote["feasible"] and p.vx_q == 0:
        return ("M+" if other == B else "M-"),remote
    return "H",remote


def recheck_value(p, stock_total):
    """Analytic same-information counterfactuals, NOT actual world branches."""
    assert p.x_q == A and p.vx_q == 0 and p.local_stock == 0 and p.reserve >= 2
    e,rem = p.reserve,HORIZON-p.tick-1
    assert stock_total > 0
    values = {}
    for cmd in ("C","H","M+"):
        possible = []
        for site in (A,B):
            grant = int(cmd == "C" and site == A)
            reserve = e-1-int(cmd == "M+")+grant
            x,vx = (B,128) if cmd == "M+" else (A,0)
            viable = projection(reserve,rem,x,vx,site,stock_total-grant)["feasible"]
            possible.append(int(viable))
        values[cmd] = possible
    # Same maximum feasible outcomes; avoid motion, then front-load necessary
    # grants on tie. Equal weights are decision weights, not calibrated beliefs.
    best = max(("C","H","M+"),key=lambda a:(sum(values[a]),a != "M+",a == "C"))
    return best,values


def forecast(p,cmd,reason,unknown=False):
    f = "UNKNOWN" if unknown else "NO_COLLECTION"
    if cmd == "C" and not unknown:
        assert p.vx_q == 0 and p.local_stock > 0 and p.reserve >= 2
        f = "GRANT_IF_STOCK_PERSISTS"
    return dict(collection=f,reason=reason)


def cue_only(p):
    """No historical packet/signature is accepted, including no failed C."""
    if p.tick < 2:
        return "H",forecast(p,"H",{"rule":"passive_prefix"},True)
    # All four units are initially at one site. This is maximum conditional
    # stock support, not a remote observation. By this arm's own fixed prefix,
    # the first empty A receipt has zero prior grants; if A is later depleted,
    # all needed local grants have already been acquired (E > remaining).
    cmd,proj=normal(p,TOTAL_STOCK,True)
    return cmd,forecast(p,cmd,{"rule":"current_only","projection":proj})


class Actor:
    def __init__(self,mode,mount):
        assert mode in MODES
        check(mount)
        assert mount.tick == 0
        self.goal = GOAL
        self.mode = mode
        self.current = mount
        self.pending = None
        self.support = None
        self.grants = 0
        self.finished = False

    def propose(self):
        p = self.current
        assert p.alive and not self.finished and self.pending is None
        if self.mode == "cue":
            cmd,f = cue_only(p)
        elif self.support is not None:
            assert p.previous == "C" and p.collection == "NO_STOCK"
            assert self.support == ("transient","persistent") and p.tick == 1
            if self.mode == "candidate":
                analytic,values = recheck_value(p,TOTAL_STOCK-self.grants)
                # Deliberate stationary recheck; compare with H and immediate
                # motion using the finite public law before distinguishing.
                cmd = "C"
                assert cmd == analytic
                reason = dict(rule="recheck",support=self.support,weights=["1/2","1/2"],
                              calibrated=False,conditional_survival=values,
                              analytic=analytic)
            elif self.mode == "immediate":
                cmd,reason = "M+",dict(rule="fixed_immediate_switch")
            else:
                cmd,reason = "H",dict(rule="stay_no_switch")
            f = forecast(p,cmd,reason,True)
        else:
            cmd,proj = normal(p,TOTAL_STOCK-self.grants,self.mode!="stay")
            f = forecast(p,cmd,dict(rule="nominal_viability",projection=proj))
        self.pending=(cmd,f)
        return cmd,f

    def consume(self,p):
        check(p)
        old=self.current
        assert old.alive and self.pending is not None and p.tick == old.tick+1
        cmd,f=self.pending
        assert p.previous == cmd
        actual_delta = abs(p.x_q-old.x_q)
        given = int(p.collection == "GRANTED")
        assert p.reserve == old.reserve-1-int(actual_delta != 0)+given
        if self.mode != "cue":
            self.grants += given
            assert self.grants <= TOTAL_STOCK
            if self.support is not None:
                # The next receipt is lawful current local evidence, not a
                # hidden event label. Expire the two-outcome support now.
                self.support = None
            elif (f["collection"] == "GRANT_IF_STOCK_PERSISTS" and
                    p.collection == "NO_STOCK"):
                self.support = ("transient","persistent")
        self.current=p
        self.pending=None
        self.finished = not p.alive or p.tick == HORIZON
