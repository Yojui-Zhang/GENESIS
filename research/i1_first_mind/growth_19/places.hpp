#pragma once
#include "../growth_18/skill.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <vector>

namespace gnle17 {
using U=std::uint64_t;
using Symbol=std::uint32_t;
using Point=gnle16::Point;

// Only the owner-side adapter constructs this from the GNLE16 observed pool.
// The separate teacher may point at displayed label 0 or 1 but supplies no x/y.
struct Candidates { std::array<Point,2> at{}; U owner=0,world=0; };
std::optional<Candidates> select_places(const std::vector<Point>& lawful,U draw0,U draw1,U owner,U world);

// The whole external working request: no coordinate, choices, ordinal, task stage or motor hint.
struct SymbolWork { int object=0; Symbol name=0; bool authorized=false; };
enum class PlaceStatus:int { Added=0,Invalid=1,Foreign=2,Duplicate=3,Conflict=4,Full=5 };

class Places {
public:
    static constexpr unsigned Limit=2,WireCap=48;
    Places(U owner,U world);
    unsigned count() const noexcept{return used_;}
    PlaceStatus teach(U owner,U world,Symbol name,int candidate,const Candidates&,unsigned receipt);
    // Both pure read paths refuse unauthorized, unseen, or foreign requests.
    // latest is the recency-only comparator: for a taught name it nominates
    // the last actual taught site, not necessarily that name's true referent.
    std::optional<gnle16::FinalGoal> resolve(U owner,U world,SymbolWork) const;
    std::optional<gnle16::FinalGoal> latest(U owner,U world,SymbolWork) const;
    gnle7::Bytes save() const;
    static Places restore(const gnle7::Bytes&,U owner,U world);
private:
    struct Binding {
        Symbol name=0; Point point{}; std::uint8_t candidate=0,receipt=0; bool valid=false;
    };
    U owner_,world_;
    std::array<Binding,Limit> records_{};
    std::uint8_t used_=0;
    int find(U,U,SymbolWork) const;
};
static_assert(sizeof(Places)<=128,"bounded place memory, no new navigation or world instance");
} // namespace gnle17
