"""E77. Actor inputs are only its returned cos/sin, accepted torque and private bytes."""
from base64 import b64encode
from hashlib import sha256
from typing import NamedTuple
import json
import math
import struct

LIMIT = 100
DT = 0.05
MENU = (-2, -1, 0, 1, 2)
SIZES = {"F": 36, "R": 26, "C": 16}
HALF = 8.1368022
TOL = 1e-12
PRE = RET = 256
FINAL = 8192
CAP = 448976
META = 32768
used = metadata_used = 0


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def digest(b):
    return sha256(b).hexdigest()


def b64(b):
    return b64encode(b).decode("ascii")


def size(obj):
    return len(canon(obj)) + 1


def emit(obj, limit=8192):
    global used
    raw = canon(obj)
    n = len(raw) + 1
    assert n <= limit and used + n <= CAP
    used += n
    print(raw.decode("ascii"), flush=True)


def reserve(n):
    if used + n + FINAL > CAP:
        emit(["RESOURCE_CENSOR", used, n], FINAL)
        raise RuntimeError("RESOURCE_CENSOR")


def meta(obj):
    global metadata_used
    n = size(obj)
    assert metadata_used + n <= META
    reserve(n)
    emit(obj)
    metadata_used += n


def wrap(theta):
    return (theta + math.pi) % (2. * math.pi) - math.pi


class Packet(NamedTuple):
    tick: int
    last_action: int | None
    obs: bytes


def own_sha(p):
    return digest(canon([p.tick, p.last_action, b64(p.obs)]))


def read_obs(raw):
    assert type(raw) is bytes and len(raw) == 8
    c, s = struct.unpack("<2f", raw)
    assert abs(c) <= 1. and abs(s) <= 1. and abs(c*c + s*s - 1.) < 2e-7
    return c, s


def initial(arm, p):
    assert p.tick == 0 and p.last_action is None
    read_obs(p.obs)
    # bytes 0..7 are the actual current observation; at t0 only the
    # angle is known, and the f64 velocity slot is the explicit zero prior.
    return p.obs + bytes(SIZES[arm] - 8)


def estimate(arm, p, data):
    assert 0 <= p.tick <= LIMIT and type(data) is bytes and len(data) == SIZES[arm]
    assert data[:8] == p.obs
    assert p.last_action is None if p.tick == 0 else type(p.last_action) is int and p.last_action in MENU
    omega, = struct.unpack_from("<d", data, 8)
    assert math.isfinite(omega) and (p.tick != 0 or omega == 0.)
    # last=0 means no qualified actual returned interval; it can first be 2.
    count = last = 0
    g = 10.
    if arm == "F":
        xx, xy, count, last = struct.unpack_from("<ddHH", data, 16)
        assert math.isfinite(xx) and math.isfinite(xy)
        if count:
            assert 2 <= last <= p.tick and count <= last - 1 and xx > 0.
            g = xy / xx
        else:
            assert xx == xy == last == 0
    elif arm == "R":
        sample, last = struct.unpack_from("<dH", data, 16)
        if last:
            assert 2 <= last <= p.tick
            count, g = 1, sample  # size of retained support, not a cumulative counter
        else:
            assert sample == 0.
    else:
        assert arm == "C"
    assert math.isfinite(g) and 0. < g < 30.
    return omega, g, count, last


def choose(arm, p, data):
    """No world/hidden gravity, seed, score or evaluator inputs."""
    c, s = read_obs(p.obs)
    theta = math.atan2(s, c)
    omega, g, count, last = estimate(arm, p, data)
    si = math.sin(theta)
    best = None
    for u in MENU:
        v = max(-8., min(8., omega + DT*(1.5*g*si + 3.*u)))
        a = theta + DT*v
        e = .5*v*v + 1.5*g*(math.cos(a) - 1.)
        key = (abs(e), abs(u), u)
        if best is None or key < best[0]:
            best = key, u, wrap(a), v
    _, action, next_angle, next_omega = best
    return action, count, last, struct.pack("<3d", g, next_angle, next_omega)


def update(arm, old, p):
    """One committed actual private receipt. No chosen-but-unexecuted samples."""
    assert 1 <= p.tick <= LIMIT and type(p.last_action) is int and p.last_action in MENU
    assert type(old) is bytes and len(old) == SIZES[arm]
    c0, s0 = read_obs(old[:8])
    c1, s1 = read_obs(p.obs)
    w0, = struct.unpack_from("<d", old, 8)
    w1 = math.atan2(s1*c0 - c1*s0, c1*c0 + s1*s0)/DT
    assert math.isfinite(w0) and math.isfinite(w1)
    common = p.obs + struct.pack("<d", w1)
    tail = old[16:]
    if p.tick == 1:
        why = "W0_UNKNOWN"
    elif abs(s0) < .25:
        why = "LOW_SIN"
    elif abs(w0) >= 7.99 or abs(w1) >= 7.99:
        why = "CLIP_MARGIN"
    else:
        x = 1.5*s0
        y = (w1 - w0)/DT - 3.*p.last_action
        sample = y / x
        if math.isfinite(sample) and 0. < sample < 30.:
            why = "ELIGIBLE"
            if arm == "F":
                xx, xy, count, _ = struct.unpack("<ddHH", tail)
                tail = struct.pack("<ddHH", xx + x*x, xy + x*y, count + 1, p.tick)
            elif arm == "R":
                tail = struct.pack("<dH", sample, p.tick)
            # C only receives the same velocity update; eligibility is an
            # accounting diagnostic, not a value in its state or controller.
        else:
            why = "OUT_OF_RANGE"
    new = common + tail
    assert len(new) == SIZES[arm]
    return new, why


def native_obs(a):
    assert a.dtype.str == "<f4" and a.shape == (2,) and a.flags.c_contiguous
    raw = a.tobytes(order="C")
    read_obs(raw)
    return raw


def true_state(env):
    # Evaluator-only: physical unwrapped theta/omega, not cos/sin/omega _state.
    a = env.state
    assert a.dtype.str == "<f8" and a.shape == (2,) and a.flags.c_contiguous
    raw = a.tobytes(order="C")
    assert all(math.isfinite(v) for v in struct.unpack("<2d", raw))
    return raw


def eval_own(np, truth, raw):
    theta, _ = struct.unpack("<2d", truth)
    assert raw == struct.pack("<2f", np.cos(theta), np.sin(theta))


def eval_native(previous, result, g, u, reward):
    # Eval-only independent f64 reconstruction of hidden native transition and
    # normalized old-state reward. Wheel's np.float32 torque cost can differ
    # from the analytic f64 torque cost by <2.4e-13 in normalized reward.
    theta, omega = struct.unpack("<2d", previous)
    a, v = struct.unpack("<2d", result)
    v1 = max(-8., min(8., omega + (1.5*g*math.sin(theta) + 3.*u)*DT))
    a1 = theta + v1*DT
    cost = wrap(theta)**2 + .1*omega**2 + .001*u**2
    expected = ((HALF - cost) / HALF) / LIMIT
    de = max(abs(a - a1), abs(v - v1))
    dr = abs(reward - expected)
    assert de <= TOL and dr <= TOL
    return de, dr


class Trial:
    """Evaluator and one independent original native env; neither is an actor input."""
    def __init__(self, case, g, arm, Env, np):
        self.case, self.g, self.arm = case, g, arm
        self.np = np
        self.env = Env(g=g, max_episode_length=LIMIT, render_mode=None)
        e = self.env
        assert (e.g, e.m, e.l, e.dt, e.max_speed, e.max_torque) == (g, 1., 1., DT, 8, 2.)
        assert e.render_mode is None and e.max_episode_length == LIMIT
        assert (e.action_space.shape, e.action_space.dtype.str) == ((1,), "<f4")
        assert e.action_space.low.tobytes() == struct.pack("<f", -2.)
        assert e.action_space.high.tobytes() == struct.pack("<f", 2.)
        assert (e.observation_space.shape, e.observation_space.dtype.str) == ((2,), "<f4")
        assert e.observation_space.low.tobytes() == struct.pack("<2f", -1., -1.)
        assert e.observation_space.high.tobytes() == struct.pack("<2f", 1., 1.)
        reserve(1024)
        obs, info = e.reset(seed=0)
        raw, self.truth = native_obs(obs), true_state(e)
        eval_own(np, self.truth, raw)
        th, w = struct.unpack("<2d", self.truth)
        assert abs(th) <= math.pi and abs(w) <= 1. and info == {} and e.num_steps == 0 and e.last_u is None
        self.initial = (raw, self.truth)
        self.p = Packet(0, None, raw)
        self.data = initial(arm, self.p)
        self.reward_sum = self.native_cost_sum = self.angle_sse = self.omega_sse = 0.
        self.ge_all = self.ge_known = self.transition_max = self.reward_max = 0.
        self.known = 0
        self.eligible = dict.fromkeys(("ELIGIBLE", "W0_UNKNOWN", "LOW_SIN", "CLIP_MARGIN", "OUT_OF_RANGE"), 0)
        meta(["M", case, 0, g, arm, b64(raw), b64(self.truth), own_sha(self.p), len(self.data),
              b64(self.data), digest(self.data)])

    def step(self):
        p, data = self.p, self.data
        assert p.tick == self.env.num_steps < LIMIT
        action, count, last, pred = choose(self.arm, p, data)
        torque = self.np.array([action], dtype=self.np.float32)
        assert torque.shape == (1,) and torque.dtype.str == "<f4" and torque.tobytes() == struct.pack("<f", action)
        pre = ["P", self.case, p.tick, own_sha(p), len(data), digest(data), action, count, last, b64(pred)]
        assert size(pre) <= PRE
        reserve(PRE + RET)  # reserve both whole rows plus FINAL *before* native call
        emit(pre, PRE)
        obs, reward, term, trunc, info = self.env.step(torque)
        raw = truth = accepted = None
        t = p.tick + 1
        try:
            raw, truth = native_obs(obs), true_state(self.env)
            eval_own(self.np, truth, raw)
            u = self.env.last_u
            accepted = u.tobytes()
            assert u.dtype.str == "<f4" and u.shape == () and accepted == torque.tobytes()
            assert type(term) is bool and not term and type(trunc) is bool and trunc == (t == LIMIT)
            assert info == {} and self.env.num_steps == t
            reward = float(reward)
            de, dr = eval_native(self.truth, truth, self.g, action, reward)
            receipt = Packet(t, int(u), raw)
            new, why = update(self.arm, data, receipt)
            row = ["R", self.case, t, b64(raw), b64(truth), b64(accepted), reward.hex(), term, trunc,
                   len(new), b64(new), why]
            assert size(row) <= RET
        except (AssertionError, TypeError, ValueError, IndexError, AttributeError, OverflowError) as exc:
            if raw is None and hasattr(obs, "nbytes") and obs.nbytes <= 8:
                raw = obs.tobytes()
            emit(["INVALID_ACTUAL", self.case, t, None if raw is None else b64(raw),
                  None if truth is None else b64(truth), None if accepted is None else b64(accepted),
                  str(reward)[:64], str(term)[:12], str(trunc)[:12], type(exc).__name__, str(exc)[:160]], FINAL)
            raise
        emit(row, RET)
        gp, ap, vp = struct.unpack("<3d", pred)
        a, v = struct.unpack("<2d", truth)
        self.angle_sse += wrap(ap - a)**2
        self.omega_sse += (vp - v)**2
        self.ge_all += abs(gp - self.g)
        if count:
            self.known += 1
            self.ge_known += abs(gp - self.g)
        self.reward_sum += reward
        self.native_cost_sum += HALF*(1. - LIMIT*reward)
        self.eligible[why] += 1
        self.transition_max, self.reward_max = max(self.transition_max, de), max(self.reward_max, dr)
        self.p, self.data, self.truth = receipt, new, truth
        return action, last

    def summary(self):
        assert self.p.tick == LIMIT and sum(self.eligible.values()) == LIMIT
        return dict(case=self.case, arm=self.arm, actual_g=self.g, seed=0, actual_actions=LIMIT,
                    actual_reward_sum_hex=self.reward_sum.hex(), cost_recovered_from_native_reward_hex=self.native_cost_sum.hex(),
                    wrapped_angle_rmse_hex=math.sqrt(self.angle_sse/LIMIT).hex(),
                    omega_rmse_hex=math.sqrt(self.omega_sse/LIMIT).hex(),
                    parameter_mae_including_nominal_hex=(self.ge_all/LIMIT).hex(),
                    parameter_mae_supported_only_hex=(self.ge_known/self.known).hex() if self.known else None,
                    pre_known=self.known, pre_unknown_or_fixed=LIMIT-self.known, actual_return_gates=self.eligible,
                    native_max_transition_abs_hex=self.transition_max.hex(), native_max_reward_abs_hex=self.reward_max.hex(),
                    final_state_sha256=digest(self.data))


def run():
    from popgym.envs.position_only_pendulum import PositionOnlyPendulum
    import numpy as np
    meta(["LAW", "E77", "M: case,seed,true_g,arm,own_f32x2_b64,true_f64x2_b64,own_sha,state_len,state_b64,state_sha",
          "own_sha=SHA256(canonical JSON [tick,actual_last_torque_int_or_null,actual_obs_f32x2_base64]); empty support source tick=0",
          "state little endian: current own f32x2 and derived omega f64 (t0 zero prior); F + f64 sum_xx,sum_xy,u16 count,last; R + f64 last_fit,u16 last; C no tail",
          "P: case,source_tick,own_sha,state_len,state_sha,selected_torque,retained_count,latest_evidence_tick,b64(little f64 g_used,next_wrapped_theta,next_omega)",
          "R: case,return_tick,own_f32x2_b64,true_f64x2_b64,actual_accepted_f32_torque_b64,native_reward_hex,terminated,truncated,state_len,state_b64,own_interval_status",
          "invalid/underexcited/saturated source does not erase earlier support. All forecasts sealed before selected native action. Hidden state, actual reward and true g are evaluator-only.",
          "admission requires supported divergence from identical physical prestate to distinct actual next state vs C, and paired cumulative native reward >=C on both g, strict in at least one; no claim of general dynamics learning",
          "native transition and transformed reward tolerance", TOL.hex()])
    trials = [Trial(i, g, arm, PositionOnlyPendulum, np) for i, (g, arm) in enumerate(
        (g, arm) for g in (5., 15.) for arm in ("F", "R", "C"))]
    assert len({id(t.env) for t in trials}) == 6
    equal = all(t.initial == trials[0].initial for t in trials)
    meta(["ACTUAL_INITIAL_GATE", equal, [t.case for t in trials]])
    if not equal:
        emit(["INVALID", "ACTUAL_INITIAL_STATE_OR_OBSERVATION_MISMATCH"], FINAL)
        raise RuntimeError("ACTUAL_INITIAL_STATE_OR_OBSERVATION_MISMATCH")
    comparisons = []
    for base in (0, 3):
        group = trials[base:base+3]
        # Actual paired causal contrast is evaluator-only, never a new probe.
        pairs = [(0, 2), (1, 2), (0, 1)]
        stats = [dict(arms=group[i].arm + "-" + group[j].arm, action_diff=0,
                      first_differing_action=None, first_supported_effect=None) for i,j in pairs]
        for tick in range(LIMIT):
            before = [t.truth for t in group]
            selected = [t.step() for t in group]
            for k, (i, j) in enumerate(pairs):
                a, support = selected[i]
                b, _ = selected[j]
                d = stats[k]
                if a != b:
                    d["action_diff"] += 1
                    if d["first_differing_action"] is None:
                        d["first_differing_action"] = tick
                    if (support and before[i] == before[j] and group[i].truth != group[j].truth
                            and d["first_supported_effect"] is None):
                        d["first_supported_effect"] = [tick, support]
        for d, (i, j) in zip(stats, pairs, strict=True):
            d["actual_reward_delta_hex"] = (group[i].reward_sum - group[j].reward_sum).hex()
        comparisons.append(dict(g=group[0].g, contrasts=stats))
    for t in trials:
        meta(dict(kind="arm_summary", **t.summary()))
    candidates = []
    for i, arm in enumerate(("F", "R")):
        rows = [c["contrasts"][i] for c in comparisons]
        deltas = [float.fromhex(r["actual_reward_delta_hex"]) for r in rows]
        if all(d >= 0. for d in deltas) and any(d > 0. and r["first_supported_effect"] is not None
                                                 for d,r in zip(deltas, rows, strict=True)):
            candidates.append(arm)
    if len(candidates) == 2:
        fr = [float.fromhex(c["contrasts"][2]["actual_reward_delta_hex"]) for c in comparisons]
        decision = ("R_SIMPLER_OR_DOMINANT" if all(d <= 0. for d in fr) else
                    "F_DOMINANT" if all(d >= 0. for d in fr) else "BOTH_VS_C_RELATIVE_MIXED")
    else:
        decision = candidates[0] if candidates else "NO_ADOPTION"
    meta(dict(kind="summary", result="E77_PRIVATE_GRAVITY_COMPLETE_PENDING_EXTERNAL_AUDIT", actual_steps=6*LIMIT,
              candidate_arms=candidates, provisional_decision=decision, actual_paired_comparisons=comparisons))
