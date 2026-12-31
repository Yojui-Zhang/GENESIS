#pragma once
#include "lineage.hpp"
#include "../growth_10/adapter.hpp"
#include "../growth_10/meaning.hpp"
#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>

namespace gnle10 {
using Bytes=gnle7::Bytes;
constexpr std::size_t GroundFileLimit=16384;
struct Intent {
    gnle8::PublicObs before{};
    gnle8::PublicCommit pub{};
    gnle3::TerrainCommit native{}; // trusted raw recorder only
    int target=0;                 // 0 during scouting; otherwise own interpretation
};
struct Outcome {
    gnle8::PublicReceipt pub{};
    bool native_success=false,native_terminal=false,native_accepted=false; // recorder only
};
Bytes read_grounded(const std::string& path);
// Optional nonnegative test fd: signals after first real partial staging write, then SIGSTOP.
// Only a disposable child in the explicitly approved interruption control may use it.
void atomic_grounded(const std::string& path,const Bytes& bytes,int stop_after_first_write_fd=-1);
Bytes inconsistent_candidate_for_control(const Bytes& bytes);

class Grounded {
public:
    using Ptr=std::unique_ptr<Grounded>;
    Grounded(const Grounded&)=delete;
    Grounded& operator=(const Grounded&)=delete;
    static Ptr birth(const gnle8::MapSpec&,int native_goal,const gnle3::Law&,
                     const Lineage&,std::uint64_t world_id);
    static Ptr open(const Bytes&,std::uint64_t expected_owner,std::uint64_t expected_world);
    static Ptr open_blank_cut(const Bytes&,std::uint64_t expected_owner,std::uint64_t expected_world);
    Bytes pack() const;
    Bytes trace_body() const {return actor_.checkpoint();} // audit, includes retained map not planner scratch
    Bytes trace_world() const {return world_.export_state(world_id());} // evaluator-only
    void save(const std::string& path) const;
    void request(gnle8::Symbol);
    void pause();
    void resume();
    bool paused() const {return paused_;}
    bool ready() const {return actor_.sight().ready();}
    bool finished() const {return halted_||choice_==0;}
    bool decided() const {return choice_>=0;}
    int choice() const {return choice_;}
    bool has_pending() const {return pending_;}
    int decide(); // explicit, no physics; never evaluated at birth, pack, or predecision open
    Intent begin(); // commit the current scout/own selected target; no native step
    Outcome finish(); // apply that one pending commit once and confirm actual public receipt
    gnle8::PublicObs observe() const;
    gnle8::Sight sight() const {return actor_.sight();}
    gnle8::OwnScene scene() const;
    const gnle8::Meaning& knowledge() const {return meaning_;}
    const Lineage& lineage() const {return lineage_;}
    gnle8::Symbol symbol() const {return symbol_;}
    std::uint64_t owner() const {return world_.owner();}
    std::uint64_t world_id() const {return world_.world_id();}
    int steps() const {return 128-observe().remaining;}
    int expense() const {return world_.total_cost();}
    std::size_t own_bytes() const;
    gnle::State evaluator_state() const {return world_.state();} // trusted recorder, never cognition
private:
    explicit Grounded(gnle3::TerrainWorld&& w,int reference,const Lineage& l);
    void validate_pair(const Bytes& explorer) const;
    gnle3::TerrainWorld world_;  // authoritative, typed evaluator region
    int reference_=0;
    gnle8::Explorer actor_;      // goal-blind actor region
    Lineage lineage_{};
    gnle8::Meaning meaning_{};
    gnle8::Symbol symbol_=0;
    int choice_=-1;
    gnle8::OwnScene decision_scene_{};
    bool decision_live_=false;
    bool paused_=true,pending_=false,halted_=false,blank_=false;
    Intent intent_{};
};
} // namespace gnle10
