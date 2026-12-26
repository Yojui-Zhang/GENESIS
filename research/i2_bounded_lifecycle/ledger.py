"""Evaluator-only fixed virtual token budget and non-reusable bounded identity data."""
from copy import deepcopy
from typing import NamedTuple

PROFILE = (8, 1, 0, 64)  # half-q, root object mass, restitution, drive acceleration


class Identity(NamedTuple):
    id: str
    birth_tick: int
    parents: tuple
    profile: tuple


class Ledger:
    def __init__(self, initial, spent):
        self.reserve = {"A":initial[0],"B":initial[1]}
        self.body = {"A":2,"B":2}
        self.spent = spent
        self.registry = tuple(Identity(i,0,(),PROFILE) for i in ("A","B"))
        self.snapshot()

    def snapshot(self):
        ids = tuple(r.id for r in self.registry)
        assert ids in (("A","B"),("A","B","C")) and len(set(ids))==len(ids)
        assert tuple(self.reserve)==tuple(self.body)==ids and all(r.profile==PROFILE for r in self.registry)
        assert self.registry[:2] == tuple(Identity(i,0,(),PROFILE) for i in ("A","B"))
        if "C" in ids:
            assert self.registry[2] == Identity("C",1,("A","B"),PROFILE)
        accounts = (*self.reserve.values(),*self.body.values(),self.spent)
        assert all(type(x) is int and x>=0 for x in accounts)
        assert set(self.body.values())=={2} and all(x>0 for x in self.reserve.values())
        assert sum(accounts)==20
        return {"reserve":self.reserve.copy(),"body":self.body.copy(),"spent":self.spent,
                "id_registry":[r._asdict() for r in self.registry],"total":sum(accounts)}

    def tick(self,t,proposals,eligible):
        assert t in (1,2,3) and tuple(proposals)==tuple(self.reserve)
        old = self.snapshot()
        new = deepcopy(self)
        events=[]
        def event(kind,**details):
            events.append({"kind":kind,**details,"ledger_after":new.snapshot()})
        for i in self.reserve:
            assert self.reserve[i]>1, "unexpected expiry outside admitted panel; fail closed"
            new.reserve[i]-=1
            new.spent+=1
            event("upkeep",actor=i,amount=1)
        offers = tuple(i for i in ("A","B") if proposals[i]=="BIRTH")
        assert all(p in ("BIRTH","H") for p in proposals.values())
        assert "C" not in proposals or proposals["C"]=="H"
        outcomes = {i:("NO_OWN_REQUEST",0) for i in proposals}
        born=False
        if offers:
            if t!=1:
                result="WINDOW_CLOSED"
            elif len(offers)!=2:
                result="UNMATCHED"
            elif not eligible:
                result="RANGE_OR_REST"
            elif len(new.registry)!=2 or "C" in new.reserve:
                result="CAP_OR_ID"
            elif not all(new.reserve[i]>3 for i in ("A","B")):
                result="INSUFFICIENT"
            else:
                # Exact paired debits and creation of both disjoint child accounts;
                # no individually mutable intermediate birth state is visible.
                new.reserve={**{i:new.reserve[i]-3 for i in ("A","B")},"C":4}
                new.body={**new.body,"C":2}
                new.registry=(*new.registry,Identity("C",1,("A","B"),PROFILE))
                born=True
                result="BIRTH_COMMITTED"
            amount=3 if born else 0
            for i in offers:
                outcomes[i]=(result,amount)
            event("birth" if born else "birth_denied",outcome=result,
                  contributors=tuple((i,amount) for i in offers),new_id="C" if born else None)
        assert self.snapshot()==old
        new.snapshot()
        return new,events,outcomes,born
