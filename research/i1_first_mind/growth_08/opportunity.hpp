#pragma once
#include "../growth_05/terrain.hpp"
#include <cstddef>

namespace gnle6 {
// Decision-time features only; reachable counts same-surface visible open cells.
struct Opportunity {
    bool forward=false, same_next=false;
    int reachable=0;
    bool holding=false, operation=false;
};
Opportunity opportunity(const gnle3::TerrainObs&,gnle::Action ordinary,int surface,int hand);
// B3 predicts a fast NATURAL observation; true => continue. Does not act.
bool local_fast(const gnle3::TerrainObs&,gnle::Action ordinary,int surface,int hand);
// Fixed logical workspace including queue, visited set, scalar allowance, output.
inline constexpr std::size_t OpportunityWorkspaceBound=256;
}
