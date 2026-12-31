#pragma once
#include "../growth_03/world.hpp"
#include "model.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace gnle2 {
Context context(const gnle::Obs&);
Effect classify(const gnle::Obs& before,const gnle::Obs& after);

// Only the runner may decode a handle, after logging its prospective choice.
// Neither the Navigator nor the learning/comparator interfaces take a mapping.
gnle::Action decode(int mapping,int handle);
gnle::Layout probe_layout(gnle::Task task,std::uint64_t seed);

enum class Intent { Forward, Left, Right, Interact, Stop };
class Navigator {
public:
    Navigator();
    Intent decide(const gnle::Obs&);
    // The runner first validates its own accepted receipt; moved is the
    // actual displacement bit, not a predicted effect of the chosen handle.
    void confirm(const gnle::Obs& before,const gnle::Obs& after,bool moved);
    std::size_t private_bytes() const {return sizeof(*this);}
private:
    static constexpr int Side=25, Mid=Side/2, N=Side*Side, Poses=N*4;
    static constexpr int key(int x,int y){
        return x<0||y<0||x>=Side||y>=Side ? -1 : y*Side+x;
    }
    int x_=Mid,y_=Mid;
    std::array<gnle::Cell,N> map_{};
    std::array<std::uint16_t,Poses> queue_{};
    std::array<std::uint8_t,Poses> first_{};
    void ingest(const gnle::Obs&);
    Intent plan(const gnle::Obs&);
};
static_assert(sizeof(Navigator)<64*1024,"private navigation data over budget");
} // namespace gnle2
