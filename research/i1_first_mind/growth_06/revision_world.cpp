#include "revision_world.hpp"
#include <algorithm>
#include <stdexcept>
#include <utility>

namespace gnle4 {
namespace {
// The runner selects the target, including the custody bit for the L3 tie.
// Reject invalid choices rather than silently choosing or drawing another.
gnle3::Law episode_law(gnle3::Law k, int target, Scenario scenario, bool active) {
    bool known=false;
    for(int i=0;i<4;++i) if(k==gnle3::law(i)) known=true;
    if(!known || target<0 || target>=3 ||
       k[0][target]!=*std::min_element(k[0].begin(),k[0].end()))
        throw std::invalid_argument("not a GNLE-03 law/minimum");
    switch(scenario) {
        case Scenario::Stable: case Scenario::Transient: break;
        case Scenario::Drift: if(active) k[0][target]=6; break;
        default: throw std::invalid_argument("unknown revision scenario");
    }
    return k;
}
} // namespace

RevisionWorld::RevisionWorld(gnle3::TerrainLayout l, gnle3::Law original, int target,
                             Scenario scenario, bool active, EventMemory& memory,
                             std::uint64_t id):
    original_(original), target_(target), scenario_(scenario), active_(active),
    memory_(memory), used_at_start_(memory.transient_used),
    native_(std::move(l),episode_law(original,target,scenario,active),id) {}

gnle3::TerrainObs RevisionWorld::observe() const {return native_.observe();}
gnle::State RevisionWorld::state() const {return native_.state();}
int RevisionWorld::total_cost() const {return total_;}
std::uint64_t RevisionWorld::owner() const {return native_.owner();}

RevisionReceipt RevisionWorld::apply(const gnle3::TerrainCommit& c) {
    // Holding must precede the action; destination must follow actual motion.
    const int prior_hand=native_.observe().base.holding;
    auto r=native_.apply(c);
    if(!r.base.accepted)
        return {std::move(r),0,c.base.owner==owner()?total_:0,false};

    int base_cost=1;
    if(r.base.moved) {
        if(c.base.action!=gnle::Action::Forward)
            throw std::logic_error("native successful entry is not Forward");
        base_cost=original_.at(prior_hand!=0).at(r.next.surface[12]);
    }
    const bool hit=active_ && r.base.moved && prior_hand==0 &&
                   r.next.surface[12]==target_;
    const bool drift=hit && scenario_==Scenario::Drift;
    const bool transient=hit && scenario_==Scenario::Transient && !memory_.transient_used;
    if(r.cost!=(drift?6:base_cost))
        throw std::logic_error("unexpected native movement charge");

    // A T event books actual expense to this world's ledger and consumes the
    // lineage event before any cost is delivered. The native receipt is intact.
    int settled=r.cost;
    if(transient) {
        const int extra=6-r.cost;
        transient_surcharge_+=extra;
        settled+=extra;
        memory_.transient_used=true;
    }
    total_+=settled;
    return {std::move(r),settled,total_,drift||transient};
}

bool RevisionWorld::invariant() const {
    const bool used_here=!used_at_start_ && memory_.transient_used;
    if(used_at_start_ && !memory_.transient_used) return false;
    if(used_here && !(active_ && scenario_==Scenario::Transient)) return false;
    return native_.invariant() &&
           transient_surcharge_==(used_here?6-original_[0][target_]:0) &&
           total_==native_.total_cost()+transient_surcharge_;
}
} // namespace gnle4
