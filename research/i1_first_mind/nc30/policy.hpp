#pragma once
#include "controller.hpp"
#include <array>
#include <cstddef>
#include <string>

namespace nc30 {
enum class Kind { B0,B1,B2,B3 };
struct AllocationView {
    unsigned slot=0;
    std::array<bool,2> can_receive{},available{};
    std::array<NeedSignal,2> signals{};
    std::array<unsigned,2> allocated{};
};
struct AllocationDecision {int recipient=-1;std::string reason;};

// Same-process minimal shared allocation policy. Index 0/1 is the only
// actor addressing; no native session, phrase, external label or future
// data. Actual transfer authority remains entirely in Pool/Controller.
class Policy {
    Kind kind_;
    int priority_;
    bool eligible(const AllocationView&,int) const noexcept;
    bool tied(const AllocationView&) const noexcept;
public:
    Policy(Kind,int initial_priority);
    AllocationDecision choose(const AllocationView&) const;
    // Caller invokes only AFTER a successful actual grant, with the
    // PRE-transfer view (before allocation count/availability changed).
    // A legal forced unequal-strength intervention does not rotate.
    void commit(int recipient,const AllocationView&);
    std::size_t logical_bytes() const noexcept{return sizeof(*this);}
    int tie_priority() const noexcept{return priority_;}
};
}
