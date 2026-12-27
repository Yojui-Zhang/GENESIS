"""Trusted evaluator-only wake staging for the fixed E25 session contract."""
from joint_world import Session, GapOwn

class BoundSession(Session):
    __slots__ = ("_wake_stage",)

    def __init__(self, policy, mount):
        super().__init__(policy, mount)
        self._wake_stage = None

    def state(self):
        return super().state() + (self._wake_stage,)

    def stage_wake(self, p, current_cut):
        """Evaluator calls only after committing and projecting the actual current cut."""
        a = self.actor
        assert self._wake_stage is None and current_cut is not None
        assert self.phase == "PAUSED" and type(p) is GapOwn and self.history is not None
        prev, support = self.history
        assert prev is a.current and support is a.support and a.pending is self.selection is self.bound is None
        assert prev.alive and prev.tick == 1 and prev.vx_q == 0 and type(p.tick) is int and p.tick == 3
        assert type(p.reserve) is int and p.reserve == prev.reserve-(p.tick-prev.tick) and p.reserve > 0
        assert p.alive is True and type(p.x_q) is type(p.vx_q) is int and (p.x_q,p.vx_q) == (prev.x_q,prev.vx_q)
        assert type(p.local_stock) is int and 0 <= p.local_stock <= 4-a.grants
        assert a.grants == 0 and not a.finished and self.wakes == 0 and self.index == self.acks == 1
        self._wake_stage = (p, current_cut, prev, support, a, self.history, self.index, self)

    def resume(self, p, current_cut):
        """Only the staged exact local object at the trusted current cut may become Own."""
        stage = self._wake_stage
        assert stage is not None
        expected, cut, prior, support, a, hist, index, owner = stage
        assert owner is self and p is expected and current_cut is cut and self.actor is a
        assert a.current is prior and a.support is support and self.history is hist and self.index == index
        # Original E25 semantic predicates run before the only current mutation.
        super().resume(p)
        self._wake_stage = None
