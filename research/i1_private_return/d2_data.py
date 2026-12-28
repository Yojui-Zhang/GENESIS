"""Frozen, synthetic development stimuli. Evaluator-only: never pass a row to an actor."""
from dataclasses import dataclass
from itertools import product
import random

DEV = (29017, 29023, 29033)
CASES = ("stable", "reverse", "drift", "no_reply")
DISPOSITIONS = ("value", "refused", "timeout")


def _report_mass(h, source, claim, actual):
    return (3 if claim == actual else 1) if h == source else 2


def exact_atoms():
    """Yield (H, warm private triples, Z, potential A/B, Y, disposition, integer mass).
    Fair H, two calibration C and current Z. Each binary sensor uses /4.
    Masks have masses 6/8,1/8,1/8; no branch/dropout indicator in the offer.
    """
    for h, ca, cb, a0, b0, a1, b1, z, a, b, y in product(range(2), repeat=11):
        warm = ((a0, b0, ca), (a1, b1, cb))
        w = 3 if y == z else 1
        for aa, bb, c in (*warm, (a, b, z)):
            w *= _report_mass(h, 0, aa, c) * _report_mass(h, 1, bb, c)
        for disposition, scale in zip(DISPOSITIONS, (6, 1, 1)):
            yield h, warm, z, (a, b), y, disposition, w * scale


@dataclass(frozen=True)
class Opportunity:
    # Private projection below; absolute clocks, truth and unchosen values stay with supervisor.
    warm: bool
    opened: int
    deadline: int
    due: int
    slot: int
    generation: int
    claims: tuple
    local_z: int
    local_y: int
    disposition: str
    missing_receipt: bool

    def opening(self, arm):
        """At opening (or allowed wake), not before. No case, hidden H, rank or absolute time."""
        if arm not in ("active", "passive"):
            raise ValueError("arm")
        tag = self.slot, self.generation
        if self.warm or arm == "passive":
            claims = self.claims if self.disposition == "value" else (None, None)
            return ("observe", *tag, *claims, self.deadline - self.opened)
        return ("offer", *tag, 0, 1, self.deadline - self.opened)

    def paid(self, source):
        """Evaluator projection after the caller has recorded its single query and debited cost."""
        if self.warm or type(source) is not int or source not in (0, 1):
            raise ValueError("no eligible source")
        v = self.claims[source] if self.disposition == "value" else None
        return self.disposition, self.slot, self.generation, source, v

    def receipt(self, arm):
        """Only after due; failures never return a substitute negative label."""
        if arm not in ("active", "passive"):
            raise ValueError("arm")
        if self.missing_receipt:
            return "expire", self.slot, self.generation, None
        actual = self.local_z if self.warm or arm == "passive" else self.local_y
        return "receipt", self.slot, self.generation, actual


@dataclass(frozen=True)
class Stream:
    opportunities: tuple
    neutral_ticks: tuple  # two no-value distractors common to every root and arm
    alarms: tuple         # observable pulses; no true/false bit
    end: int


def series(seed, root, case, mirror=False):
    """Common external randomness for ALL cases/arms; mirror is same root, not a new sample.
    Return an evaluator record. The actor receives only revealed local projections.
    Keeping cases in paired arms never makes this a blind or formal test.
    """
    if seed not in DEV or type(root) is not int or not 0 <= root < 16 or case not in CASES:
        raise ValueError("development registry only")
    if type(mirror) is not bool:
        raise ValueError("mirror")
    rng = random.Random(256 * seed + root)
    h, reversal = rng.randrange(2), 5 + rng.randrange(4)
    slots = list(range(4))
    rng.shuffle(slots)
    phase = rng.randrange(2)
    out, opening_alert = [], {}
    current = 0
    for j in range(18):
        warm, t = j < 2, j - 2
        if warm:
            opened = (-12, -8)[j]
        else:
            opened = current
            current += 3 + rng.randrange(3)
        z, ug, uw, uy = rng.randrange(2), rng.randrange(16), rng.randrange(16), rng.randrange(16)
        umask, ureceipt = rng.randrange(8), rng.randrange(10)
        due_lag, lease, alert = (1, 3, 5)[rng.randrange(3)], 1 + rng.randrange(2), rng.randrange(4)
        n = 0
        if not warm and t >= reversal:
            if case == "reverse":
                n = 4
            elif case == "drift":
                n = min(4, t - reversal + 1)
        # g/w refer to initial identities only. Hidden identities never enter the projection.
        cg = z if ug < 12 - n else 1 - z
        cw = z if uw < 8 + n else 1 - z
        claims = (cg, cw) if (h ^ int(mirror)) == 0 else (cw, cg)
        y = z if uy < 12 else 1 - z
        if warm:
            mask = "value"
        elif case == "no_reply":
            mask = ("refused", "timeout")[umask % 2]
        else:
            mask = "value" if umask < 6 else DISPOSITIONS[umask - 5]
        out.append(Opportunity(warm, opened, opened + lease, opened + due_lag,
                               slots[j % 4], (phase + j // 4) % 2, claims, z, y,
                               mask, (not warm and ureceipt == 0)))
        if not warm:
            opening_alert[opened] = alert < 3
    # Draw at every slot, not just before a known opportunity. Deadline is evaluator-only until wake.
    end = out[-1].opened + 8
    alarms = []
    for tick in range(end + 1):
        quiet = rng.randrange(8) == 0
        if opening_alert.get(tick, quiet):
            alarms.append(tick)
    return Stream(tuple(out), (-2, -1), tuple(alarms), end)
