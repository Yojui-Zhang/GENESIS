#pragma once
#include "activity.hpp"
#include <cstddef>
#include <cstdint>
#include <optional>

namespace gnle14 {
// A proposal, not a physical effect. Original endpoints are supplied by the caller's
// authorized two-first-Pick-origin projection; never supply history or prefix labels.
struct Decision {
    const char* status="UNKNOWN";
    int id=0,blocked_id=0,plan_len=0,step=-1,arm=-1;
    std::uint64_t owner=0,world=0;
    std::optional<Point> from,to,blocked_target;
    bool actionable() const;
};
Decision next_transfer(const Carry&,const Targets& original,int arm,int remaining_events,
                       bool active=true);
Move apply_transfer(Carry&,const Targets& original,const Decision&,int remaining_events,
                    const Hooks&,bool active=true);
// Conservative bound on added logical decision workspace incl proposal; not Carry/navigation.
std::size_t policy_workspace(int arm);
}
