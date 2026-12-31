#pragma once
#include "learner.hpp"
#include <cstdint>

namespace gnle7 {
// A decision receives only this owner's public local terrain observation.
// No layout, law, evaluator state, other owner's records or teacher handle.
class Individual {
public:
    explicit Individual(std::uint64_t owner);
    void begin_world(std::uint64_t world,const gnle3::TerrainObs& initial);
    gnle3::TerrainCommit decide(const gnle3::TerrainObs&,bool training=false);
    void confirm(const gnle3::TerrainReceipt&);
    Bytes export_state() const;
    static Individual restore_state(const Bytes&,std::uint64_t expected_owner,std::uint64_t expected_world);
    void match_world(const gnle3::TerrainObs&,int totalcost,bool success,bool terminal) const;
    Individual unknown_cost_control() const;
    std::uint64_t owner()const{return owner_;} std::uint64_t world_id()const{return world_;}
    int step()const{return step_;} int world_cost()const{return cost_total_;}
    std::uint64_t lifetime_steps()const{return steps_;}
    std::uint64_t lifetime_entries()const{return entries_;}
    bool pending()const{return pending_;} bool terminal()const{return terminal_;}
    bool success()const{return success_;} bool is_control()const{return control_;}
    double predict(int s,int h)const{return model_.predict(s,h);}
    bool known(int s,int h)const{return model_.known(s,h);}
    int samples(int s,int h)const{return model_.samples(s,h);}
    std::uint64_t cost_fingerprint()const{return model_.fingerprint();}
    std::uint64_t nav_fingerprint()const{return checksum(nav_.export_state());}
    std::size_t known_cells()const{return nav_.known_cells();}
    std::size_t private_bytes()const{return sizeof(*this);}
    gnle::Pos relative_pos()const{return nav_.relative_pos();}
    const gnle3::TerrainObs& observation()const{return ob_;}
private:
    struct Last {
        gnle3::TerrainCommit c{};
        int cost=0,pre_hand=0,front_surface=-1;
        bool moved=false;
        std::uint64_t post_base=0,post_terrain=0;
    };
    std::uint64_t owner_,world_=0,steps_=0,entries_=0;
    int step_=0,cost_total_=0;
    bool started_=false,pending_=false,control_=false,success_=false,terminal_=false,has_last_=false;
    gnle3::CostModel model_{4};gnle3::Navigator nav_;
    gnle3::TerrainObs ob_{};gnle3::TerrainCommit current_{};Last last_{};
    void validate_settled()const;
};
static_assert(sizeof(Individual)<=65536,"resident individual exceeds 64 KiB");
} // namespace gnle7
