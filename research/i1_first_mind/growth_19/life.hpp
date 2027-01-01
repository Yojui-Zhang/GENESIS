#pragma once
#include "places.hpp"
#include "../growth_18/activity.hpp"
#include <array>

namespace gnle17 {
using Bytes=gnle7::Bytes;
struct Individual {
    gnle11::Carry body;
    gnle15::Learner hand;
    gnle16::Skill skill;
    Places places;
};
// Returned by the learned controller solely from the owner's private mapping.
// No destination, candidate order, teacher record or movement crosses this API.
std::optional<gnle16::FinalGoal> personal_goal(const Places&,U owner,U world,SymbolWork);
struct WorkRecord {unsigned phase=1; SymbolWork request{0,0,false}; int resolution=0;};
// phase1 = end first job, phase2 = end naming, phase3 = end one work branch.
// No future request exists in either phase1 or phase2.
struct Image {
    U owner,world;WorkRecord work;
    std::array<Bytes,5> part; // world, body, hands, skill, grounded names
    Bytes encode() const;
    static Image decode(const Bytes&,U owner,U world,unsigned phase);
};
Image snapshot(const Individual&,WorkRecord);
Individual open(const Image&);
std::size_t reserve_private(const Individual&);
std::size_t integration_bytes();
} // namespace gnle17
