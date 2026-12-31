#pragma once
#include "world.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace gnle {

// One episode owner. The C++ type sees only copies of the public observation
// and its own adjacent receipt. No World/Layout/State/seed/oracle argument.
struct ConfirmedExperience {
    Commit before{};
    std::uint64_t after = 0;
    bool moved = false, success = false, terminal = false;
};
class Actor {
public:
    Actor(int baseline, std::uint64_t owner);
    Commit decide(const Obs&);
    bool confirm(const Receipt&);
    std::size_t private_bytes() const { return sizeof(*this); }
    int confirmed() const { return count_; }
    const ConfirmedExperience* last() const { return count_ ? &last_ : nullptr; }
private:
    // Relative to own origin, not world coordinates. Finite legal maps have
    // width <=11, so all reachable offsets lie in [-10,10].
    static constexpr int Side=25, Mid=Side/2, N=Side*Side, Poses=N*4;
    static constexpr int key(int x,int y) {
        return x<0 || y<0 || x>=Side || y>=Side ? -1 : y*Side+x;
    }
    int baseline_;
    std::uint64_t owner_;
    int count_=0, previous_dir_=0, previous_remaining_=0;
    int x_=Mid, y_=Mid;
    bool waiting_=false, ended_=false;
    Commit pending_{};
    ConfirmedExperience last_{};
    // B0/B1 never populate/read the map. Fixed resident capacity is charged to
    // all policies, including B2's BFS scratch, no hidden dynamic allocation.
    std::array<Cell,N> map_{};
    std::array<std::uint16_t,Poses> queue_{};
    std::array<std::uint8_t,Poses> first_{};
    void ingest(const Obs&);
    Action plan(const Obs&);
};
static_assert(sizeof(Actor) < 64*1024, "private actor over budget");
} // namespace gnle
