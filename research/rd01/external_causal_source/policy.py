"""E24 bounded own-observation policies, with no evaluator or simulator access."""
from math import cos, isfinite, sin
from statistics import median
from typing import NamedTuple


SOURCE_SIN_MIN = .25
SOURCE_SPREAD_MAX = 1.e-4
SOURCE_RADIUS = 5.e-5
TARGET_MIDPOINT_TOL = 2.e-7
TARGET_RESIDUAL_TOL = 2.e-7
PRIOR = (2., 20.)
NOMINAL = 9.8


class SourceEstimate(NamedTuple):
    status: str
    estimates: tuple
    value: float | None
    lower: float | None
    upper: float | None


class Forecast(NamedTuple):
    point: float
    lower: float
    upper: float


class Proposal(NamedTuple):
    own: tuple
    action: int
    forecasts: tuple
    status: str
    support: tuple


def finite_own(own, size):
    return (type(own) is tuple and len(own) == size
            and all(type(v) is float and isfinite(v) for v in own))


def source_torque(own):
    """One public diagnostic policy on the current Pendulum float32 view."""
    assert finite_own(own, 3)
    return -1 if own[2] > 0 else 1


def estimate_one(before, u, after):
    """An actual owned source/action/return triple, not an environment label."""
    if not (finite_own(before, 3) and finite_own(after, 3)
            and type(u) is int and u in (-1, 1)
            and SOURCE_SIN_MIN <= abs(before[1]) <= 1.
            and abs(before[2]) < 8. and abs(after[2]) < 8.):
        return None
    estimate = ((after[2] - before[2]) / .05 - 3. * u) / (1.5 * before[1])
    return estimate if isfinite(estimate) else None


def estimate_source(samples):
    """Median of all four fixed-budget episodes with qualified receipts."""
    assert type(samples) is tuple and len(samples) == 4
    assert all(type(s) is tuple and len(s) == 3 for s in samples)
    estimates = tuple(estimate_one(*s) for s in samples)
    qualified = tuple(v for v in estimates if v is not None)
    if not qualified or max(qualified) - min(qualified) > SOURCE_SPREAD_MAX:
        return SourceEstimate("UNKNOWN", estimates, None, None, None)
    g = float(median(qualified))
    # No rounding or lookup of hidden contexts and no clipping at prior bounds.
    return SourceEstimate("QUALIFIED", estimates, g, g - SOURCE_RADIUS, g + SOURCE_RADIUS)


def midpoint_and_force(own, g):
    """Public scalar CartPole Euler relation; own values only."""
    assert finite_own(own, 4) and type(g) is float and isfinite(g)
    _, _, theta, omega = own
    ct, st = cos(theta), sin(theta)
    d = .5 * (4. / 3. - .1 * ct * ct / 1.1)
    m = omega + .02 * (g * st - ct * .05 * omega * omega * st / 1.1) / d
    f = .02 * ct * (10. / 1.1) / d
    assert f > 0.
    return m, f


def action_values(own, g):
    m, f = midpoint_and_force(own, g)
    return m + f, m - f


def forecast_values(own, point, support):
    assert type(support) is tuple and len(support) == 2
    lo, hi = support
    assert lo <= point <= hi
    p = action_values(own, point)
    a = action_values(own, lo)
    b = action_values(own, hi)
    return tuple(Forecast(x, min(y, z), max(y, z)) for x, y, z in zip(p, a, b, strict=True))


def worst_loss(f):
    return max(abs(f.lower), abs(f.upper))


def choose_losses(l0, l1):
    """Exact minimum loss for the current-only comparators; ties choose 0."""
    return int(l1 < l0)


def propose_robust(own):
    """Current-only bounded prior, not a measurement of the environment."""
    # The point prediction is the unobserved prior midpoint (MAE diagnostic);
    # decisions minimize the worst absolute prediction at either endpoint.
    forecasts = forecast_values(own, (PRIOR[0] + PRIOR[1]) / 2., PRIOR)
    a = choose_losses(worst_loss(forecasts[0]), worst_loss(forecasts[1]))
    return Proposal(own, a, forecasts, "ROBUST_PRIOR", PRIOR)


def propose_nominal(own):
    support = (NOMINAL, NOMINAL)
    forecasts = forecast_values(own, NOMINAL, support)
    a = choose_losses(abs(forecasts[0].point), abs(forecasts[1].point))
    return Proposal(own, a, forecasts, "NOMINAL_PRIOR", support)


def propose_transfer(own, evidence):
    """Use the same function with matched or mismatched one-source evidence."""
    assert type(evidence) is SourceEstimate
    if evidence.status == "UNKNOWN":
        assert evidence.value is evidence.lower is evidence.upper is None
        fallback = propose_robust(own)
        return Proposal(own, fallback.action, fallback.forecasts, "UNKNOWN", fallback.support)
    assert evidence.status == "QUALIFIED"
    assert evidence.value is not None and evidence.lower is not None and evidence.upper is not None
    support = (evidence.lower, evidence.upper)
    forecasts = forecast_values(own, evidence.value, support)
    m, _ = midpoint_and_force(own, evidence.value)
    mlo, _ = midpoint_and_force(own, support[0])
    mhi, _ = midpoint_and_force(own, support[1])
    # A point near the tie, or interval unable to establish its side of the
    # midpoint, has no preference. Use the fixed public action-0 fallback.
    indeterminate = abs(m) <= TARGET_MIDPOINT_TOL or min(mlo, mhi) <= 0. <= max(mlo, mhi)
    a = 0 if indeterminate else int(abs(forecasts[1].point) < abs(forecasts[0].point))
    return Proposal(own, a, forecasts, "CONDITIONAL", support)


def peek(proposal):
    """E23 read-only semantic tuple, no new proposal or calculation."""
    assert type(proposal) is Proposal
    forecast = proposal.forecasts[proposal.action].point if proposal.status == "CONDITIONAL" else None
    return proposal.own, proposal.action, forecast, proposal.status


def withdraw(proposal, fresh):
    """Withdraw a transferred conditional model on an incompatible own return."""
    assert type(proposal) is Proposal and finite_own(fresh, 4)
    return (proposal.status == "CONDITIONAL"
            and abs(fresh[3] - proposal.forecasts[proposal.action].point) > TARGET_RESIDUAL_TOL)
