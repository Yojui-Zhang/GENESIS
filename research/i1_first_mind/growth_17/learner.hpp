#pragma once
#include "../growth_10/adapter.hpp"
#include "../growth_10/meaning.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace gnle15 {
// An independently supplied desired *observation*, not a suggested operation.
enum class GoalKind:int { InHand=0, AtFront=1 };
struct Goal { GoalKind kind=GoalKind::InHand; int token=0; };
struct OwnObs {
    int hand=0,front=0,wall=-1,station=0,x=0,y=0;
    // x/y are own birth-relative coordinates of the front cell (exact B1 only).
    // wall=-1 censors front, i.e. front=0 alone does not mean known empty.
};
OwnObs capture(const gnle8::PublicObs&, gnle8::Point body);
bool meets(const OwnObs&,Goal);

struct Prediction {
    bool known=false,conflicting=false;
    int hand=-1,front=-1,cost=-1; unsigned support=0;
};
struct Guess { int code=-1,preferred=-1; }; // preferred=-1: not evidence-backed
struct Choices { Guess b0{},b1{},b2{},b2a{},b34{},b5{}; };
// Extra prior, for the B5 arm only. Never called or consulted by Learner.
Guess known_engine_upper(const OwnObs&,Goal,int cold_first);

class Learner {
public:
    Learner(std::uint64_t owner,std::uint64_t world);
    // At most four truly paid FIRST-item receipts. Goal annotation is for the
    // simple B2/B2a comparators; the conditional update has no Goal parameter.
    void observe(const OwnObs& pre,int code,const OwnObs& post,int cost,Goal desired);
    void freeze();
    bool frozen() const noexcept{return locked_;}
    std::size_t count() const noexcept{return used_;}
    Prediction predict(const OwnObs&,int code) const;
    Choices choose(const OwnObs&,Goal,int cold_first) const;
    std::size_t private_bytes() const noexcept{return sizeof(*this);}
    // Restricted read-set representation footprint, not common allocated bytes
    // or a compressed minimum. Arms in order: B0,B1,B2,B2a,B34,B5.
    std::size_t permission_bytes(int arm) const;
    gnle7::Bytes save() const;
    static Learner restore(const gnle7::Bytes&,std::uint64_t owner,std::uint64_t world);
    static constexpr std::size_t HistoryCap=4,WireCap=2048;
private:
    struct Record { OwnObs pre{},post{}; int code=-1,cost=0; Goal desired{}; };
    struct Cell {
        std::uint8_t n=0,hand_roles=0,front_roles=0;
        bool projected=false,incomplete=false,conflict=false;
        std::int8_t cost=-1;
    };
    // No IDs, positions, goal, phase, owner, order, or effect flag in the law.
    // 2 hand occupancies x 3 observable non-special front classes x 2 codes.
    std::array<Cell,12> law_{};
    std::array<Record,HistoryCap> history_{};
    std::uint64_t owner_,world_;
    std::uint8_t used_=0;
    std::int8_t last_=-1;
    std::array<std::int8_t,2> by_goal_{{-1,-1}};
    bool locked_=false;
    void learn_raw(const OwnObs&,int,const OwnObs&,int);
};
static_assert(sizeof(Learner)<=2048,"GENESIS GNLE15 added private state cap");
} // namespace gnle15
