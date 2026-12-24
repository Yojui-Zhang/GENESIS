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
class DelayedResidual {
public:
    using Features = std::array<double, 16>;
    struct Origin {
        Features features;
        double anchor; // normalized observation
        double offset; // frozen parent's predicted change, before clipping
    };

private:
    static constexpr double ridge = .01, decay = .995;
    using Vector = std::array<double, 18>;
    using Matrix = std::array<Vector, 18>;
    struct Pending {
        Vector x{};
        double anchor{}, offset{};
    };
    std::array<std::optional<Pending>, 2> pending{};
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
                gram[i][j] = finite(decay*gram[i][j] + (i == j ? (1-decay)*ridge : 0.)
                                    + p.x[i]*p.x[j]);
                double v = gram[i][j];
                for (std::size_t k = 0; k < j; ++k) v -= lower[i][k]*lower[j][k];
                if (i == j && !(v > 0)) throw std::domain_error("invalid Gram matrix");
                lower[i][j] = finite(i == j ? std::sqrt(v) : v/lower[j][j]);
            }
            double v = rhs[i];
            for (std::size_t j = 0; j < i; ++j) v -= lower[i][j]*z[j];
            z[i] = finite(v/lower[i][i]);
        }
        for (std::size_t i = weights.size(); i-- > 0;) {
            double v = z[i];
            for (std::size_t j = i+1; j < weights.size(); ++j) v -= lower[j][i]*weights[j];
            weights[i] = finite(v/lower[i][i]);
        }
        ++updates;
    }

public:
    DelayedResidual() {
        for (std::size_t i = 0; i < gram.size(); ++i) gram[i][i] = ridge;
    }

    std::uint64_t learned() const { return updates; }

    // Reading at t can resolve only t-2. A missing reading expires that
    // prediction. No origin means warmup, no legal features, or draining.
    std::optional<double> advance(std::uint64_t t, std::optional<double> reading,
                                  const std::optional<Origin>& origin) {
        if (t != tick || t == std::numeric_limits<std::uint64_t>::max())
            throw std::invalid_argument("out of sequence");
        if (reading) normalized(*reading);
        auto next = *this; // fail atomically, including failures after learning
        auto& due = next.pending[t % 2];
        if (due && reading) next.learn(*due, *reading);
        due.reset();
        std::optional<double> prediction;
        if (origin) {
            normalized(origin->anchor);
            const double base = finite(origin->anchor + origin->offset);
            Pending p;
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
            due = p;
        }
        ++next.tick;
        *this = next;
        return prediction;
    }
};
static_assert(sizeof(DelayedResidual) <= 4096);
} // namespace genesis::research
