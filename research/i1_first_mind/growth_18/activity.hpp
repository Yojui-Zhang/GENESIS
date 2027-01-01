#pragma once
#include "../growth_17/activity.hpp"
#include "skill.hpp"
#include <functional>

namespace gnle16 {
using Carry=gnle11::Carry;
// All sinks are write-only observations for the trusted recorder. The first
// field retains the earlier receipt schema. Only prefix invokes its guided
// intermediate demand hooks; no such hooks run inside a candidate arm.
struct Signals {
    gnle15::Signals guided;
    std::function<void(const Carry&,int,const FinalGoal&,const Own&,const Request&,unsigned)> on_request;
};
struct Prep {
    bool eligible=false;const char* status="INCOMPLETE";FinalGoal goal{};Point source{};
};
struct Outcome {
    bool claim=false,physical=false;const char* status="INCOMPLETE";
    int hands=0,faces=0,no_effects=0;
};
gnle15::Result prefix(Carry&,gnle15::Learner&,Skill&,const gnle15::Task&,const Signals&);
// Sole pre-arm preparation, on a restored settled first-item world. No learner
// mutation or source/goal/mid-stage prompts to the candidate. All qualifying
// arms must fork exactly the resulting physical cut incl its paid prefix.
Prep prepare(Carry&,int first,int probe_kind,std::uint64_t dest_selector,
             const gnle15::Learner&,const Signals&);
Outcome run_arm(Carry&,const FinalGoal&,const Skill&,const gnle15::Learner&,
                int arm,const Signals&);
} // namespace gnle16
