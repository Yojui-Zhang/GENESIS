#pragma once
// GNLE18 only; compile every native unit against the same patched snapshot.
#include <native20/growth_13/carry.hpp>
#include <cstdint>
namespace gnle18 {
using Bytes=gnle7::Bytes;
constexpr gnle::Action Draw=gnle::Action::Draw;
struct Commit {
    std::uint64_t owner=0,world=0; int step=0;std::uint64_t observation=0;
    gnle::Action action=gnle::Action::Stop;
};
enum class Code { Paid, Resource, Illegal, Stale, Blocked };
struct Result{
    bool accepted=false,moved=false,picked=false,dropped=false,halted=false;
    int picked_id=0,dropped_id=0,cost=0,total=0,q=0;
    Code code=Code::Stale;
};
struct Audit {
    int r,s,d,step,cost,x,y,dir,holding,draws;bool terminal;
};
class Body {
public:
    static constexpr std::size_t ActorBudget=25u*1024,SaveLimit=4096;
    static Body birth(std::uint64_t seed,int ref,bool swap,gnle3::Law law,std::uint64_t owner,std::uint64_t world);
    static Body restore(const Bytes&,std::uint64_t owner,std::uint64_t world);
    Bytes save()const;
    std::uint64_t owner()const{return carry_.owner();}
    std::uint64_t world()const{return carry_.world();}
    const gnle8::PublicObs& view()const{return carry_.view();}
    gnle8::OwnScene scene()const{return carry_.scene();}
    int step()const{return carry_.step();}
    int cost()const{return carry_.cost();}
    int reserve()const{return carry_.ledger18().r;}
    bool at_source()const;
    bool positive_draw_available()const;
    bool done()const{return carry_.done();}
    std::optional<gnle::Action> scout()const;
    std::optional<gnle::Action> toward_source()const{return carry_.toward_birth18();}
    std::optional<gnle::Action> pursue(int id)const{return carry_.pursue(id);}
    Commit commit(gnle::Action)const;  // pure decision, not yet a paid physical commit
    Result apply(const Commit&);       // synchronous, trusted affordability before Carry::begin
    Bytes physical_bytes_for_recorder()const; // exact native world+Carry actor, excludes anti-oracle latch
    int guard_for_recorder()const{return barred_;}
    Audit audit()const;                // recorder only; never pass to actor
private:
    explicit Body(gnle11::Carry c):carry_(std::move(c)){}
    gnle11::Carry carry_;
    // Refractory evidence: not energy, time, a hidden price, or an activity.
    // 1: genuine insufficient funds, no further blind queries at this cut.
    // 2: inadmissible DRAW, no second DRAW at same cut. A paid move clears it.
    int barred_=0;gnle::Action barred_action_=gnle::Action::Stop;
    std::uint64_t observation()const;
    friend struct AuthorityControls18;
};
} // namespace gnle18
