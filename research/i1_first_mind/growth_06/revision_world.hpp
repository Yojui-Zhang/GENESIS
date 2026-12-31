#pragma once
#include "../growth_05/terrain.hpp"
#include <cstdint>

namespace gnle4 {
enum class Scenario { Stable=0, Drift=1, Transient=2 };
// One per evaluator lineage, retained between successive episode worlds.
struct EventMemory { bool transient_used=false; };
// EVALUATOR ONLY: native.cost/native.total can reveal the source of a charge.
// The learner receives its public transition and the settled incremental cost.
struct RevisionReceipt { gnle3::TerrainReceipt native; int cost,total; bool anomaly; };

class RevisionWorld {
public:
    RevisionWorld(gnle3::TerrainLayout, gnle3::Law original, int target,
                  Scenario, bool active, EventMemory&, std::uint64_t owner);
    gnle3::TerrainObs observe() const;
    RevisionReceipt apply(const gnle3::TerrainCommit&);
    gnle::State state() const; // evaluator-only
    int total_cost() const;    // authoritative, episode-local expense
    bool invariant() const;
    std::uint64_t owner() const;
private:
    gnle3::Law original_;
    int target_;
    Scenario scenario_;
    bool active_;
    EventMemory& memory_;
    bool used_at_start_;
    gnle3::TerrainWorld native_;
    int total_=0, transient_surcharge_=0;
};
} // namespace gnle4
