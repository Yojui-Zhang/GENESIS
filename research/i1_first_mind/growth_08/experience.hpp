#pragma once
#include "opportunity.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace gnle6 {

// Labels must come from the owner's actual subsequent natural actions, never
// from a planner rollout, teacher, paired world or held-out outcome.
enum class Outcome { Fast=0, Slow=1, Censored=2 };

class Experience {
public:
    static constexpr unsigned Bins=4, MaxTrain=12;
    static unsigned bin(const Opportunity&);
    static constexpr double prior() noexcept {return 0.5;}
    // One eligible T1 natural event per training context at most. Censored
    // events are retained as such; they don't enter the Bernoulli denominator.
    void observe(const Opportunity&,Outcome);
    double predict(const Opportunity&) const;
    unsigned count(unsigned,Outcome) const;
    std::uint64_t fingerprint() const noexcept;
    constexpr std::size_t private_bytes() const noexcept {return sizeof(*this);}
private:
    std::array<std::array<std::uint8_t,3>,Bins> counts_{};
};
static_assert(sizeof(Experience)==12,"GNLE06 learner: four bins, three one-byte counts per bin");
} // namespace gnle6
