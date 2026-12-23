#pragma once
#include <array>
#include <cstdint>
#include <stdexcept>

namespace genesis::research {
enum class WakeArm { timer8,timer6,event,alarm,hybrid,always,never };

template<WakeArm A>
class WakeClock {
    std::array<std::uint8_t,2> due;
    std::uint8_t t{}, spent{}, done{}, last{255};
    bool awaiting{};
public:
    static constexpr bool monitor=A==WakeArm::event || A==WakeArm::alarm || A==WakeArm::hybrid;
    WakeClock(unsigned d1,unsigned d2):due{static_cast<std::uint8_t>(d1),static_cast<std::uint8_t>(d2)} {
        if (d1+1>=d2 || d2>=95) throw std::invalid_argument("commitments");
    }
    bool choose(unsigned low=255) {
        if (awaiting || t>=96 || (low!=255 && (low<1 || low>31))) throw std::invalid_argument("clock");
        const bool trigger=monitor && low!=255 && low>=22; // signed ADC >=6, encoded +16
        bool due_now=false;
        unsigned reserve=0;
        for (unsigned i=0;i<2;++i) {
            due_now |= t==due[i] && !(done & (1u<<i));
            reserve += t<due[i] && !(done & (1u<<i));
        }
        bool wake=false;
        if constexpr (A==WakeArm::always) wake=true;
        if constexpr (A==WakeArm::event) wake=trigger && spent<16;
        if constexpr (A==WakeArm::alarm || A==WakeArm::timer8 || A==WakeArm::timer6 || A==WakeArm::hybrid) {
            bool normal=false;
            if constexpr (A==WakeArm::alarm) normal=trigger && (last==255 || t-last>=3);
            if constexpr (A==WakeArm::timer8) normal=t%8==0;
            if constexpr (A==WakeArm::timer6) normal=t%6==0;
            if constexpr (A==WakeArm::hybrid) normal=t%16==0 || trigger;
            wake=spent<16 && (due_now || (normal && spent+reserve<16));
        }
        if (wake) { awaiting=true; ++spent; last=t; }
        else ++t;
        return wake;
    }
    unsigned perceive(unsigned position) {
        if (!awaiting || (position>64 && position!=255)) throw std::invalid_argument("paid observation");
        unsigned out=position==255 ? 8 : position>=24 ? 1 : 0;
        for (unsigned i=0;i<2;++i) {
            unsigned bit=1u<<i;
            if (!(done&bit) && t>=due[i] && t<=due[i]+1) {done|=bit; out|=bit<<1;}
        }
        awaiting=false; ++t;
        return out;
    }
};
static_assert(sizeof(WakeClock<WakeArm::hybrid>)<=16);
} // namespace genesis::research
