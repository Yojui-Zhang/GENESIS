#pragma once
#include "../growth_17/learner.hpp" // OwnObs and the bounded byte codec, not its controller
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace gnle16 {
using Point=gnle8::Point;
enum class Arm:int {B0=0,B1=1,B2=2,B2a=3,B34=4,B5=5};
struct FinalGoal {int token=0;Point dest{};};
struct Own {
    gnle15::OwnObs local{}; // own hand/front, censored wall, and current front coordinate
    std::array<std::optional<Point>,2> item{}; // own known currently grounded tokens
    std::optional<Point> held_origin; // only fixed non-skipping B2 needs this when already holding
    std::optional<int> at_dest; // current own map lookup; absent is NOT empty
};
enum class Op:int {Unknown=0,Done=1,Face=2,Hand=3};
struct Request {Op op=Op::Unknown;Point point{};int code=-1,node=-1;};

class Skill {
public:
    static constexpr unsigned StepCap=128,EffectCap=4,NodeCap=2*EffectCap,WireCap=2048;
    Skill(std::uint64_t owner,std::uint64_t world);
    // Every consecutive, actually paid FIRST-task receipt from blank birth, including scout,
    // locomotion, unknown front, and no-effect attempts. step is the POST-receipt native clock.
    // No authoritative effects, teacher goal/phase, site selectors or encoded action answers.
    void observe(int step,const gnle15::OwnObs& pre,int code,const gnle15::OwnObs& post,int cost);
    // Called only when the first physical transfer really finished. Lock even if the
    // abstraction is unsupported. Returns supported path, NOT physical task completion.
    bool freeze(FinalGoal achieved);
    bool frozen() const noexcept{return sealed_;}
    unsigned nodes() const noexcept{return 2u*graph_;}
    std::size_t private_bytes() const noexcept{return sizeof(*this);}
    std::size_t permission_bytes(Arm) const;
    // cursor counts actual HAND receipts in this live branch only. B34 ignores it;
    // never give the candidate a phase, correct objective, next action, or source subtype.
    Request choose(Arm,const Own&,FinalGoal,unsigned cursor) const;
    gnle7::Bytes save() const; // also preserves incomplete first-prefix evidence
    static Skill restore(const gnle7::Bytes&,std::uint64_t owner,std::uint64_t world);
private:
    struct Seen {std::uint8_t facts=0,x=16,y=16;}; // bit fields (hand,front,wall+1,station); x/y+16
    struct Receipt {std::uint8_t code_cost=0;Seen after{};};
    struct Edge {std::uint8_t step=0,role=0,from=0,to=0,code=0,x=16,y=16,hand=0,front=0;};
    std::uint64_t owner_,world_;
    bool sealed_=false;
    std::uint8_t n_=0,used_=0,graph_=0;
    Seen first_{};
    std::array<Receipt,StepCap> raw_{};
    std::array<Edge,EffectCap> edges_{};
    FinalGoal demo_{}; // archival only; never read by a generalizing policy
    std::array<std::uint8_t,2> assoc_{}; // B2a ONLY. Distinct researcher-supplied scaffold below.
    static Seen pack(const gnle15::OwnObs&);
    static gnle15::OwnObs unpack(Seen);
    static bool eq(Seen,Seen);
    static void check_step(const gnle15::OwnObs&,int,const gnle15::OwnObs&,int);
    void derive_edges();
    void derive_scaffold_association();
    Request replay(const Own&,FinalGoal,unsigned,bool literal) const;
    Request compose(const Own&,FinalGoal) const;
};
static_assert(Skill::NodeCap<=8&&sizeof(Skill)<=2048,"new owner skill state overflow");
} // namespace gnle16
