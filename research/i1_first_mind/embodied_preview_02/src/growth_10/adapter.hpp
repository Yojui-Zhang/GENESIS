#pragma once
#include "../growth_09/learner.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

// Offline GNLE-08 adapter. Only the types down through Explorer cross the
// policy boundary. MapSpec, BoundWorld, Effects.native and all true native
// observations/checksums belong to the evaluator, not an agent or teacher.
namespace gnle8 {
struct PublicObs {
    std::array<gnle::Cell,25> cells{};
    std::array<int,25> surface{};
    int dir=0, initial_dir=0, holding=0, remaining=0, reference=0;
};
struct PublicCommit {
    std::uint64_t owner=0, world=0;
    int step=0;
    std::uint64_t observation=0;
    gnle::Action action=gnle::Action::Stop;
};
struct PublicReceipt {
    PublicCommit commit{};
    PublicObs next{};
    bool accepted=false, moved=false, picked=false, halted=false;
    int cost=0, total=0, picked_id=0;
};
std::uint64_t public_hash(const PublicObs&);
PublicCommit commit(std::uint64_t owner,std::uint64_t world,
                    const PublicObs&,gnle::Action);

struct Sight {
    std::array<gnle::Pos,2> objects{}; // indexes token1,token2
    gnle::Pos station{}, body{};      // world-aligned coordinates RELATIVE to birth
    std::array<bool,2> object_seen{};
    bool station_seen=false;
    int heading=0, reference=0;
    bool ready()const{return object_seen[0]&&object_seen[1]&&station_seen;}
};
class Explorer {
public:
    void observe(const PublicObs&);   // current real occluded view, no synthetic sight
    Sight sight()const{return sight_;}
    gnle::Action choose(const PublicObs&,int own_target=0);
    void confirm(const PublicObs&,const PublicReceipt&,int own_target=0);
    static constexpr std::size_t CheckpointLimit=3072;
    gnle7::Bytes checkpoint()const;
    void resume(const gnle7::Bytes&); // fresh actor only, never restores the world
    std::size_t private_bytes()const{return sizeof(*this);}
private:
    gnle3::Navigator nav_;
    gnle3::CostModel unit_{0};
    Sight sight_{};
    int seen_step_=-1; std::uint64_t seen_public_hash_=0;
    bool pending_=false,halted_=false; int pending_target_=0,total_=0;
    gnle::Action pending_action_=gnle::Action::Stop;
    std::uint64_t transport_owner_=0,transport_world_=0;
};

// Evaluator only: original Pick geometry generated once, then any designated
// ambiguity control is applied before optional token permutation. No redraw.
struct MapSpec {
    gnle3::TerrainLayout layout{};
    int reference=0;
    std::array<gnle::Pos,2> objects{};
    gnle::Pos station{};
    std::array<int,2> distance{},minimum_steps{{-1,-1}};
    bool valid=false,tie=false;
    int near_id=0,far_id=0;
};
MapSpec prepare_map(std::uint64_t seed,int ref,int perm,bool force_tie=false);
struct Effects {PublicReceipt actor;gnle3::TerrainReceipt native;};
class BoundWorld {
public:
    BoundWorld(const MapSpec&,int evaluator_goal,const gnle3::Law&,
               std::uint64_t owner,std::uint64_t world_id);
    PublicObs view()const;
    // Recorder must emit the PUBLIC commit row before requesting translation,
    // then emit the trusted native commit before calling the actual apply.
    gnle3::TerrainCommit translate(const PublicCommit&)const;
    Effects apply(const PublicCommit&,const gnle3::TerrainCommit&);
    const gnle3::TerrainWorld& evaluator()const{return world_;}
private:
    gnle3::TerrainWorld world_;
    int ref_=0;
    bool halted_=false;
};
} // namespace gnle8
