#pragma once
#include "types.hpp"
#include <array>
#include <cstdint>

namespace fl {

// Arity-four fixed index permutation prior, independent for each of two
// anonymous handles. Only the packed map and its validity bit are retained.
struct Memory {
    std::array<Byte,2> packed{};
    Byte known_mask{};
};
static_assert(sizeof(Memory)==3);

class Learner {
    Memory m_{};

    bool known(Handle h) const noexcept {
        return h<2 && (m_.known_mask & Byte(1u<<h))!=0;
    }
    static Values apply(Byte packed,const Values& in) noexcept {
        Values out{};
        for(unsigned i=0;i<4;++i) out[i]=in[(packed>>(2*i))&3u];
        return out;
    }

public:
    Memory snapshot() const noexcept {return m_;}

    // Only a genuine, externally bound teaching receipt is admitted by the
    // caller. These structural checks do not authenticate its provenance.
    // Invalid/contradictory receipts leave state unchanged; a valid repeated
    // input is ambiguous and cannot introduce a map.
    bool observe(const Receipt& r) noexcept {
        const Handle h=r.handle;
        if(h>=2 || r.cost!=1 || r.serial<1 || r.serial>2) return false;
        bool distinct=true;
        for(unsigned i=0;i<4;++i) {
            unsigned before_count=0,after_count=0;
            for(unsigned j=0;j<4;++j) {
                if(r.before[j]==r.before[i]) ++before_count;
                if(r.after[j]==r.before[i]) ++after_count;
            }
            if(before_count!=after_count) return false;
            if(before_count!=1) distinct=false;
        }
        // A genuine contradictory receipt disproves the fixed-map premise.
        // Fail closed; never discard earlier evidence and continue learning.
        if(known(h) && apply(m_.packed[h],r.before)!=r.after) return false;
        if(!distinct) return true;
        Byte packed=0;
        for(unsigned i=0;i<4;++i) {
            // Distinct before values and whole-multiset validation ensure a
            // single matching position for every after value.
            unsigned match=4;
            for(unsigned j=0;j<4;++j) {
                if(r.after[i]==r.before[j]) match=j;
            }
            if(match>=4) return false;
            packed=Byte(packed | Byte(match<<(2*i)));
        }
        m_.packed[h]=packed;
        m_.known_mask=Byte(m_.known_mask | Byte(1u<<h));
        return true;
    }

    Prediction predict(Handle h,const Values& input) const noexcept {
        if(!known(h)) return Prediction{false,Values{}};
        return Prediction{true,apply(m_.packed[h],input)};
    }

    // The external verifier first freezes both single-step predictions, then
    // discloses the target. All evaluations here are virtual, using only the
    // learned index maps; no actual source call and no goal-specific recipe.
    Plan plan(const Values& current,const Values& goal) const noexcept {
        constexpr Handle none=255;
        Plan out{false,0,0,{none,none}};
        if(!known(0) || !known(1)) return out;
        const auto consider=[&](Byte length,Handle first,Handle second,
                                const Values& value) noexcept {
            if(value!=goal) return;
            ++out.matches;
            if(out.matches==1) {
                out.length=length;
                out.handles={first,second};
            }
        };
        consider(0,none,none,current);
        for(Handle first=0;first<2;++first) {
            const Values intermediate=apply(m_.packed[first],current);
            consider(1,first,none,intermediate);
            for(Handle second=0;second<2;++second)
                consider(2,first,second,apply(m_.packed[second],intermediate));
        }
        // Multiple exact possibilities are explicitly unknown, not a guessed
        // first match. The prospective goals require one two-step sequence.
        out.known=out.matches==1;
        if(!out.known) {out.length=0;out.handles={none,none};}
        return out;
    }
};
static_assert(sizeof(Learner)==3);

} // namespace fl
