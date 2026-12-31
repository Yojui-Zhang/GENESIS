#pragma once
#include "../growth_14/activity.hpp"
#include "learner.hpp"
#include <array>
#include <cstdint>
#include <functional>

namespace gnle15 {
using Carry=gnle11::Carry;
using Point=gnle11::Point;
enum class Arm:int {B0=0,B1=1,B2=2,B2a=3,B34=4,B5=5};
struct Task {
    int first=0;
    std::array<std::uint64_t,2> site{}; // whole lawful pool, one frozen selector per item
    std::array<int,4> cold{}; // item1 hand/front, item2 hand/front: independent 3 or 4
};
struct Demand {int ordinal=0; Goal goal{}; Point front{}; int cold=0;};
// Trusted write-only recording. Learner never receives Carry, native effects, these
// callbacks, Task selectors, ordinal, arm, or a navigation primitive.
struct Signals {
    gnle12::Hooks native;
    std::function<void(const Carry&,const Demand&,const Choices&)> on_demand;
    std::function<void(const Carry&,const Demand&,int attempt,int code)> on_hand_before;
    std::function<void(const Carry&,const Demand&,int attempt,int code,int cost,bool met,bool no_effect)> on_hand_after;
};
struct Result {
    const char* status="INCOMPLETE";
    bool issued=false,entry=false,first_pick=false,first_place=false,picked=false,placed=false;
    int attempts=0,no_effects=0;
};
// prefix scouts, issues its single task, then freezes only upon actual first relocation.
// verify consumes an externally reopened, same-owner/same-world first-relocation cut.
Result prefix(Carry&,Learner&,const Task&,const Signals&);
// Gate A only: paid locomotion to an actual second-item entry. No chooser, hand attempt,
// learner access, task reissue or second-item outcome. Save this cut before any arm.
bool reach_verification_entry(Carry&,const Task&,const Signals&);
Result verify(Carry&,const Learner&,const Task&,Arm,const Signals&);
} // namespace gnle15
