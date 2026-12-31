#pragma once

#include "../growth_05/learner.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace gnle4 {

struct CellBelief {
    double current_value;
    int candidate_value, candidate_support, confirmed_observations, revision_count;
};

// Only a verified own entry (surface, pre-entry hand, actually paid cost)
// is passed to update. Observation, decision and projection reads are const.
class Belief {
public:
    explicit Belief(int arm);
    double predict(int surface,int hand) const;
    bool known(int surface,int hand) const;
    void update(int surface,int hand,int actual_cost);
    std::uint64_t fingerprint() const;
    std::size_t private_bytes() const;
    gnle3::CostModel planner_view() const;
    CellBelief cell(int surface,int hand) const;

private:
    struct State {
        std::uint32_t observations=0,revisions=0;
        std::int8_t incumbent=-1,candidate=-1;
    };
    int arm_;
    std::array<State,6> cells_{};
    // Used only by the cumulative arm; other arms retain a blank model.
    gnle3::CostModel mean_{3};
};

static_assert(sizeof(Belief)+sizeof(gnle3::CostModel)<=2048,
              "belief and ordinary planner projection exceed 2 KiB");
static_assert(sizeof(gnle3::Navigator)+sizeof(Belief)+sizeof(gnle3::CostModel)+2048<=65536,
              "actor incl belief, planner projection and scalar reserve exceeds 64 KiB");

} // namespace gnle4
