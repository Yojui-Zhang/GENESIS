#pragma once
#include "observer.hpp"
#include "../individual.hpp"
#include <cstdint>
#include <string>
#include <vector>

namespace nc26 {
enum class PolicyKind { B0,B1,B2,B3,B4 };

// Private bounded episode memory; only caller-provided local observations
// and explicit target sample. No evaluator/observer/world access.
class Policy {
    PolicyKind kind_;
    fm17::IndividualSession self_;
    std::string context_;
    std::vector<Observation> retained_;
    Patch target_{};
    unsigned acquired_{},searched_{};
    std::uint16_t search_seen_{};
    bool revealed_=false,closed_=false;
    Position expected_pos_{0,3}; // prospective next observation, never an actual receipt
public:
    Policy(PolicyKind,std::string owner,std::string context);
    void acquire(const Observation&); // exactly first16 common, before reveal
    void reveal(const Patch& target); // one explicit target; no acquisition afterward
    Action choose(const Observation& current); // prospective only
    bool context_matches(std::string owner,std::string context) const;
    std::size_t retained() const noexcept{return retained_.size();}
    bool retains(Position p) const noexcept; // own membership only; no sample data
    std::size_t logical_bytes() const;
    std::string identity() const{return self_.identity;}
};
}
