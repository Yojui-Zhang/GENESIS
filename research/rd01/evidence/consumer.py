"""One actor's scoped private resource-receipt intake; not a world writer."""
from codec import check_own, need

SCOPES={1:"SCARCE_POSITIVE",4:"SUFFICIENT_CONTROL",0:"KNOWN_EMPTY",None:"UNAVAILABLE"}


class ResourceExperience:
    def __init__(self,initial):
        check_own(initial)
        need(initial.tick==0,"init")
        self.current=initial
        self.pending=None
        self.latest=None
        # Each immutable pair is (actual granted, actual NO_STOCK), conditional
        # only on this owner's observed positive source stock and COLLECT.
        self.counts={1:(0,0),4:(0,0)}

    def private(self):
        return dict(current=self.current,pending=self.pending,
                    latest=None if self.latest is None else dict(self.latest),
                    counts=dict(self.counts))

    def bind(self,source,tick,command):
        """Bind the owner's already selected command; do not choose/propose anew."""
        check_own(source,allow_missing=True)
        need(self.pending is None and source==self.current and
             type(tick) is int and tick==source.tick and command=="COLLECT",
             "REJECT_SOURCE")
        self.pending=(source,tick,command)

    def receive(self,fresh):
        """One actual own receipt or explicit unknown; fail before state mutation."""
        check_own(fresh,allow_missing=True)
        need(self.pending is not None,"REJECT_PENDING")
        source,tick,command=self.pending
        need(fresh.id==source.id and fresh.tick==tick+1 and fresh.previous==command,
             "REJECT_ECHO")
        stock=source.local_stock
        delta=fresh.reserve-source.reserve
        gross=delta+1  # exactly this fixture's mandatory upkeep, not inferred authority
        need(gross in (0,1),"REJECT_BALANCE")
        allowed=("COLLECT_GRANTED","NO_STOCK") if stock in (1,4) else (
            ("NO_STOCK",) if stock==0 else ("NOT_ELIGIBLE",))
        if fresh.outcome is not None:
            need(fresh.outcome in allowed,"REJECT_STATUS")
            need(gross==int(fresh.outcome=="COLLECT_GRANTED"),"REJECT_STATUS_BALANCE")
        if fresh.amount is not None:
            need(fresh.amount==gross,"REJECT_AMOUNT_BALANCE")
        if fresh.outcome is not None and fresh.amount is not None:
            need(fresh.amount==int(fresh.outcome=="COLLECT_GRANTED"),"REJECT_AMOUNT_STATUS")
        qualified=fresh.outcome is not None and fresh.amount is not None
        evidence=dict(source_tick=tick,command=command,source_stock=stock,
                      scope=SCOPES[stock],outcome=fresh.outcome if qualified else "UNKNOWN",
                      actual_amount=fresh.amount if qualified else None,
                      net_reserve_delta=delta,fresh_tick=fresh.tick,
                      fresh_stock=fresh.local_stock)
        updated=dict(self.counts)
        if qualified and stock in updated:
            grant,deny=updated[stock]
            updated[stock]=(grant+int(fresh.outcome=="COLLECT_GRANTED"),
                            deny+int(fresh.outcome=="NO_STOCK"))
        # Commit only after all explicit receipt/echo/balance checks.
        self.current,self.pending,self.latest,self.counts=fresh,None,evidence,updated
        return dict(evidence)
