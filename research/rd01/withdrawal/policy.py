"""Narrow wrappers of the original Tiny Brain and private waypoint actor."""
from fractions import Fraction as F
from itertools import product

from brain import Brain, Peer, COST, MISS


class MountBrain(Brain):
    """Only extend the admissible initial range pair, not the family model."""
    def mount(self, pose, ranges):
        if ranges != (14, 18):
            return super().mount(pose, ranges)
        assert self.phase == 0 and pose == (0, 0, 0, 0, 0, "INIT")
        assert all(type(r) is int for r in ranges)
        self.gaps = tuple(r + 8 for r in ranges)
        self.phase = 1
        return "H"


class LocalBrain(MountBrain):
    def __init__(self):
        super().__init__("model")
        self.conditional = None
        self.conditional_cases = ()

    def y_estimate(self, move):
        # Separate four-term Y marginal, NOT restored joint hypotheses.
        # Only a conditional proposal under the old unqueried Y family.
        samples = []
        for first, second in product((-1, 1), repeat=2):
            free = self.gaps[1] + 2 * (first + second) - move
            overlap = max(0, 16 - free)
            assert overlap % 2 == 0
            gap, advance = max(16, free), move - overlap // 2
            samples.append((gap, advance, 18 <= gap <= 22 and overlap == 0))
        p = F(sum(row[2] for row in samples), len(samples))
        utility = p - (COST if move else 0)
        return {"assumption": "OLD_UNQUERIED_Y_FAMILY_ONLY",
                "scope": "CONDITIONAL_NOT_CERTIFIED", "sample_outcomes": tuple(samples),
                "nominal_p": str(p), "nominal_utility": str(utility),
                "possible_gaps": tuple(sorted({row[0] for row in samples})),
                "possible_advances": tuple(sorted({row[1] for row in samples}))}

    def decide(self, receipt):
        command, nominal = super().decide(receipt)
        if self.support or self.request != "X" or receipt[1] == MISS:
            return command, nominal
        # This specific branch handles a valid finite X reading that the joint
        # family cannot explain. It does not extend MISS handling or declare
        # either causal independence or validity of the unobserved Y model.
        assert self.support == () and nominal["forecast"] == "UNKNOWN"
        assert nominal["chosen"] == ("X", 0) and command == "H"
        y_options = {m: self.y_estimate(m) for m in (0, 4)}
        m = max(y_options, key=lambda candidate: F(y_options[candidate]["nominal_utility"]))
        self.conditional = y_options[m]
        self.conditional_cases = self.conditional["sample_outcomes"]
        self.axis, self.action = "Y", ("Y", m)
        decision = dict(nominal, chosen=self.action, estimate=self.estimate(self.support, self.action),
                        global_status="UNKNOWN", withdrawn_axis="X",
                        old_whole_action=nominal["chosen"],
                        unsupported_actual_receipt=receipt,
                        y_options=y_options, conditional_y=self.conditional)
        assert self.support == ()
        return "Y+2" if m else "H", decision

    def finish(self, pose, receipt):
        result = super().finish(pose, receipt)
        if self.conditional is None:
            return result
        gap, advance = result["gap"], result["advance"]
        # Also require actual own x=0 for this Y-only conditional geometry.
        consistent = pose[1] == 0 and any(
            (gap, advance) == sample[:2] for sample in self.conditional_cases)
        if not consistent:
            self.conditional_cases = ()
            self.conditional = None
        assert self.support == ()
        return dict(result, global_status="UNKNOWN", x_status="WITHDRAWN_OOD",
                    y_status="CONSISTENT_NOT_VERIFIED" if consistent else "WITHDRAWN_OOD",
                    conditional_y=self.conditional)


class DwellPeer(Peer):
    """First personal waypoint includes one dwell until its own actual receipt."""
    def choose(self, p):
        if self.last is None:
            self.receive(p)
            assert p == (0, 0, 0, "INIT") and self.goals[0] == p[1]
            self.previous = 0
            return self.previous
        # Previously consumed initial packet, followed by actual H receipt.
        assert p == (1, 0, 0, 0) and self.index == 0 and self.previous == 0
        return super().choose(p)
