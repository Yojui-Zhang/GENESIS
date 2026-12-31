#pragma once

#include "../growth_05/terrain.hpp"
#include "../growth_06/belief.hpp"
#include "teacher_port.hpp"
#include <array>
#include <cstddef>

namespace gnle5 {
struct InquiryPlan {
    std::array<gnle::Action,4> actions{};
    int length=0; // only these entries may be committed
};
// Includes transient BFS workspace, output, and a scalar allowance; no learned storage.
inline constexpr std::size_t InquiryWorkspaceBound=1024;

// now is the receipt's new own observation after a witnessed entry; hand is 0/1.
// The caller must discard rejected, stale, and terminal transitions before calling.
InquiryPlan propose(const gnle3::TerrainObs& now,int surface,int hand,bool mismatch,
                    const gnle4::CellBelief& affected,Hint hint);
bool feasible(const gnle3::TerrainObs& now,int surface,int hand,bool mismatch,
              const gnle4::CellBelief& affected);
} // namespace gnle5
