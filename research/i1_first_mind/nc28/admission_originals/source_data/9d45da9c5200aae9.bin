#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <optional>
#include <stdexcept>

// Research control adapted from Dot 87a959d, tests/i1_l07_predictor.cpp
// (EW<18> and Test::row). A caller supplies the causal 16 features and
// frozen parent offset, never a future outcome. One instance per stream.
namespace genesis::research {
// Direct forecasts. Each horizon needs its own parent prediction and stream.
template<std::size_t Horizon>
class HorizonResidual {
    static_assert(Horizon > 0);
public:
    using Features = std::array<double, 16>;
    struct Origin {
        Features features;
        double anchor; // normalized observation
        double offset; // frozen parent's predicted change, before clipping
    };

    // Bounds must come from the caller in one monotonic clock domain.
    // The availability bound covers all upstream transformations as well.
    using Time = std::int64_t;
    // Physical acquisition window, inclusive, chosen before seeing the outcome.
    struct Window {
        Time first, last;
    };
    struct TimedOrigin {
        Origin value;
        Time available_by;
        Window target;
        TimedOrigin(Origin input, Time ready, Window window)
            : value(input), available_by(ready), target(window) {}
    };
    struct Bounds {
        Time earliest, latest, available_by;
    };
    struct Measurement {
        std::uint64_t target_tick;
        double value;
        std::optional<Bounds> bounds;
    };
    enum class Feedback { NoOrigin, Missing, Uncertain, Late, OutsideTarget, Applied };
    struct Gain { double lower, upper; };
    struct Result {
        std::optional<double> prediction;
        Feedback feedback;
        // Issued forecast, never recomputed with the new weights. Score only Applied.
        std::optional<double> scored_prediction;
        // Same-target MAE gain versus the clipped parent, per due forecast.
        // Absent only for NoOrigin. A bound does not imply a valid receipt.
        std::optional<Gain> gain;
    };

private:
    std::optional<Time> last_cut, last_applied_latest;
    static constexpr double ridge = .01, decay = .995;
    using Vector = std::array<double, 18>;
    struct Matrix {
        // Only the lower triangle is used by the factorization.
        std::array<double, 18*19/2> data{};
        double& operator()(std::size_t row, std::size_t col) {
            return data[row*(row+1)/2 + col];
        }
    };
    struct Pending {
        Vector x{};
        double anchor{}, offset{};
        Window target{};
        double issued{};
    };
    std::array<std::optional<Pending>, Horizon> pending{};
    Matrix gram{};
    Vector rhs{}, weights{};
    double fast{}, slow{};
    std::uint64_t tick{}, updates{};

    static double finite(double v) {
        if (!std::isfinite(v)) throw std::domain_error("nonfinite residual");
        return v;
    }

    static void normalized(double v) {
        if (finite(v) < 0 || v > 1) throw std::domain_error("normalized reading");
    }

    void learn(const Pending& p, double y) {
        const double error = y - std::clamp(p.anchor + p.offset, 0., 1.);
        fast = (15./16)*fast + error/16;
        slow = (127./128)*slow + error/128;
        const double residual = y - p.anchor - p.offset;
        // Discount observations, not the ridge prior. Only valid receipts
        // advance the decay clock. Store the lower triangle and solve LL' w=b.
        Matrix lower{};
        Vector z{};
        for (std::size_t i = 0; i < rhs.size(); ++i) {
            rhs[i] = finite(decay*rhs[i] + p.x[i]*residual);
            for (std::size_t j = 0; j <= i; ++j) {
                gram(i, j) = finite(decay*gram(i, j) + (i == j ? (1-decay)*ridge : 0.)
                                    + p.x[i]*p.x[j]);
                double v = gram(i, j);
                for (std::size_t k = 0; k < j; ++k) v -= lower(i, k)*lower(j, k);
                if (i == j && !(v > 0)) throw std::domain_error("invalid Gram matrix");
                lower(i, j) = finite(i == j ? std::sqrt(v) : v/lower(j, j));
            }
            double v = rhs[i];
            for (std::size_t j = 0; j < i; ++j) v -= lower(i, j)*z[j];
            z[i] = finite(v/lower(i, i));
        }
        for (std::size_t i = weights.size(); i-- > 0;) {
            double v = z[i];
            for (std::size_t j = i+1; j < weights.size(); ++j) v -= lower(j, i)*weights[j];
            weights[i] = finite(v/lower(i, i));
        }
        ++updates;
    }

public:
    HorizonResidual() {
        for (std::size_t i = 0; i < rhs.size(); ++i) gram(i, i) = ridge;
    }

    std::uint64_t learned() const { return updates; }

    // Reading at t can resolve only t-Horizon. A missing reading expires that
    // prediction. No origin means warmup, no legal features, or draining.
    std::optional<double> advance(std::uint64_t t, std::optional<double> reading,
                                  const std::optional<Origin>& origin) {
        if (last_cut) throw std::invalid_argument("cannot drop clock bounds");
        return advance_impl(t, reading, origin, std::nullopt);
    }

    // A timed stream cannot switch to or from the unclocked control.
    Result advance_timed(std::uint64_t t, Time cut,
                         const std::optional<Measurement>& reading,
                         const std::optional<TimedOrigin>& origin) {
        if (tick && (!last_cut || cut <= *last_cut))
            throw std::invalid_argument("inconsistent clock");
        if (origin && origin->available_by > cut)
            throw std::invalid_argument("future features");
        if (origin && (origin->target.first <= cut || origin->target.last < origin->target.first))
            throw std::invalid_argument("invalid forecast window");
        const auto& due = pending[t % Horizon];
        Feedback feedback = due ? Feedback::Missing : Feedback::NoOrigin;
        std::optional<double> eligible;
        if (reading) {
            if (reading->target_tick != t) throw std::invalid_argument("wrong target");
            const auto& b = reading->bounds;
            if (b && (b->earliest > b->latest || b->latest > b->available_by))
                throw std::invalid_argument("invalid measurement interval");
            if (due) {
                // A new log tick need not imply a new sensor acquisition.
                if (!b ||
                    (last_applied_latest && b->earliest <= *last_applied_latest))
                    feedback = Feedback::Uncertain;
                else if (b->available_by > cut) feedback = Feedback::Late;
                else if (b->earliest < due->target.first || b->latest > due->target.last)
                    feedback = Feedback::OutsideTarget;
                else {
                    feedback = Feedback::Applied;
                    eligible = reading->value;
                }
            }
        }
        std::optional<Origin> features;
        if (origin) features = origin->value;
        std::optional<double> scored;
        std::optional<Gain> gain;
        if (due) {
            const double parent = std::clamp(due->anchor + due->offset, 0., 1.);
            if (eligible) {
                scored = due->issued;
                const double delta = std::abs(parent - *eligible) - std::abs(*scored - *eligible);
                gain = Gain{delta, delta};
            } else {
                // Reverse triangle inequality, attained at each forecast.
                const double gap = std::abs(parent - due->issued);
                gain = Gain{-gap, gap};
            }
        }
        auto prediction = advance_impl(t, eligible, features, cut, origin ? origin->target : Window{});
        if (eligible) last_applied_latest = reading->bounds->latest;
        return {prediction, feedback, scored, gain};
    }

private:
    std::optional<double> advance_impl(std::uint64_t t, std::optional<double> reading,
                                       const std::optional<Origin>& origin,
                                       std::optional<Time> cut, Window target = {}) {
        if (t != tick || t == std::numeric_limits<std::uint64_t>::max())
            throw std::invalid_argument("out of sequence");
        if (reading) normalized(*reading);
        auto next = *this; // fail atomically, including failures after learning
        auto& due = next.pending[t % Horizon];
        if (due && reading) next.learn(*due, *reading);
        due.reset();
        std::optional<double> prediction;
        if (origin) {
            normalized(origin->anchor);
            const double base = finite(origin->anchor + origin->offset);
            Pending p;
            p.target = target;
            p.anchor = origin->anchor;
            p.offset = origin->offset;
            std::copy(origin->features.begin(), origin->features.end(), p.x.begin());
            p.x[16] = next.fast;
            p.x[17] = next.slow;
            double correction = 0;
            for (std::size_t i = 0; i < p.x.size(); ++i) {
                // Reject bad features now, before they can poison a future update.
                if (std::abs(finite(p.x[i])) > 1.) throw std::domain_error("feature range");
                correction += next.weights[i] * p.x[i];
            }
            prediction = std::clamp(finite(base + correction), 0., 1.);
            p.issued = *prediction;
            due = p;
        }
        next.last_cut = cut;
        ++next.tick;
        *this = next;
        return prediction;
    }
};
using DelayedResidual = HorizonResidual<2>;
static_assert(sizeof(HorizonResidual<10>) <= 4096);
static_assert(sizeof(DelayedResidual) <= 4096);
} // namespace genesis::research
