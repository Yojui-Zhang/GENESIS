"""VRD01 cooperative actor; only public wire packets and its own compact state."""
import struct

WIRE = struct.Struct(">BHHBbbbB")
RESET, PRE, PROBE, COMMAND, RECEIPT, POST, TERMINAL = range(1, 8)
UNKNOWN, OPEN, BLOCKED = range(3)
A, B = 1, 2
LEFT, RIGHT, UP, DOWN = range(1, 5)
VECTORS = {LEFT: (-1, 0, 0), RIGHT: (1, 0, 0), UP: (0, 1, 0), DOWN: (0, -1, 0)}


def packet(kind, tick, cue, pose, value=0):
    # All time/cost is paid virtual tick index; RESET is an explicit episode boundary.
    return WIRE.pack(kind, tick, tick, cue, *pose, value)


class Actor:
    def __init__(self, mode):
        assert mode in ("C", "F_L", "F_R", "D")
        self.mode = mode
        self.episode = -1
        self.tick = 0
        self.cue = 0
        self.pose = (0, 0, 0)
        self.pending = None
        self.ends = []
        self.preferred = None
        self.b_depth = None
        self.selected = None
        self.pre_seen = False

    def consume(self, raw):
        kind, tick, cost, cue, x, y, z, value = WIRE.unpack(raw)
        assert tick == cost and z == 0
        pose = (x, y, z)
        if kind == RESET:
            assert tick == self.tick and pose == (0, 0, 0) and value == 0 and self.pending is None
            if self.episode >= 0:
                assert self.episode < 4
                self.ends.append(self.pose[1])
                assert tick == (self.episode + 1) * 20
            self.episode += 1
            assert self.episode <= 4
            assert cue == (A, A, B, B, A)[self.episode]
            self.cue, self.pose = cue, pose
            if self.episode == 4:
                aleft, aright, bleft, bright = self.ends
                assert sorted((aleft, aright)) == [6, 14]
                self.preferred = LEFT if aleft == 14 else RIGHT
                self.b_depth = bleft if self.preferred == LEFT else bright
                other = bright if self.preferred == LEFT else bleft
                assert self.b_depth in (6, 10) and other == 6
                self.ends = []  # two qualified integers retained; no RAM benefit claim
        else:
            assert cue == self.cue
            if kind == COMMAND:
                assert self.pending is None and tick == self.tick + 1 and pose == self.pose and value in VECTORS
                self.pending = value
            elif kind == RECEIPT:
                assert self.pending == value and tick == self.tick + 1
                self.tick, self.pose, self.pending = tick, pose, None
            else:
                assert self.episode == 4 and self.pending is None and tick == self.tick and pose == self.pose
                assert kind in (PRE, PROBE, POST, TERMINAL)
                if kind == PRE:
                    assert not self.pre_seen and value == UNKNOWN
                    self.pre_seen = True

    def teaching(self):
        assert 0 <= self.episode < 4 and self.pose == (0, 0, 0)
        side = LEFT if self.episode % 2 == 0 else RIGHT
        return (side,) * 6 + (UP,) * 14

    def predict_before(self):
        assert self.episode == 4 and self.tick == 80 and self.pose == (0, 0, 0) and not self.pre_seen
        return UNKNOWN

    def begin(self):
        assert self.episode == 4 and self.tick == 80 and self.pose == (0, 0, 0) and self.pre_seen
        chosen = {"C": self.preferred, "F_L": LEFT, "F_R": RIGHT, "D": 0}[self.mode]
        self.selected = chosen
        if chosen == 0:
            return chosen, (LEFT,) * 10 + (UP,) * 16 + (RIGHT,) * 10
        return chosen, (chosen,) * 6 + (UP,) * 8

    def after_probe(self):
        assert self.episode == 4 and self.tick == 94 and self.selected in (LEFT, RIGHT)
        side = self.selected
        back = RIGHT if side == LEFT else LEFT
        x, y, z = self.pose
        assert x == (-6 if side == LEFT else 6) and y in (6, 8) and z == 0
        if side != self.preferred:
            assert y == 6
            forecast = UNKNOWN
        elif self.b_depth == 6:
            forecast = OPEN if y == 8 else BLOCKED
        else:
            assert self.b_depth == 10 and y == 8
            forecast = UNKNOWN
        if forecast == OPEN:
            return forecast, (UP,) * (16-y) + (back,) * 6
        # Contact can already have consumed paid commands; use actual pose, no reset.
        return forecast, (side,) * 4 + (UP,) * (16-y) + (back,) * 10
