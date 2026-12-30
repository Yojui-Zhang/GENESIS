#pragma once
#include "experience.hpp"
#include "../individual.hpp"
#include <array>
#include <cstdint>
#include <string>
#include <vector>

namespace nc27 {
enum class Kind { B0,B1,B2,B3,B4,B4S };
struct Decision {
    Action action=Action::STOP;
    std::array<double,16> prior{},posterior{};
    unsigned remaining=0;
    bool changed=false;
};

// One distinct native private session and its own by-value chronological
// FeatureMap memory. No observer, Image, source/family IDs, or evaluator.
class Policy {
    Kind kind_;
    fm17::IndividualSession self_;
    std::string context_;
    Experience memory_;
    Patch target_{};
    Feature target_feature_{};
    std::vector<std::array<double,16>> target_weights_;
    std::vector<unsigned> residual_sums_;
    std::uint16_t seen_=0;
    unsigned observations_=0,unique_=0;
    Position expected_{};
    bool closed_=false;
public:
    Policy(Kind,std::string owner,std::string context,Experience memory,
           const Patch& target,Position start);
    Decision choose(const Observation& current);
    std::size_t retained_environments() const noexcept{return memory_.size();}
    std::size_t own_bytes() const{return self_.logical_bytes();}
    std::size_t logical_bytes() const;
    std::string identity() const{return self_.identity;}
    bool context_matches(std::string owner,std::string context) const;
};
}
