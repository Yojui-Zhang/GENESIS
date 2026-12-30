#pragma once
#include "types.hpp"
#include <algorithm>

namespace fl {

// Trusted evaluator only. Learner never receives this object or its map.
class Source {
    enum class Phase : Byte { Teaching, Ready, Heldout, Committed, Done };
    Values current_;
    const bool swap_;
    Phase phase_{Phase::Teaching};
    Byte taught_{0}, paid_{0}, applied_{0};
    std::array<Handle,2> pair_{{255,255}};

    Receipt actual(Handle h) noexcept {
        const Values before=current_;
        if ((h==0)!=swap_) std::reverse(current_.begin(),current_.end());
        else std::rotate(current_.begin(),current_.begin()+1,current_.end());
        return Receipt{before,current_,h,++paid_,1};
    }

public:
    Source(bool swap,bool ambiguous) noexcept
        :current_(ambiguous ? Values{{7,7,7,7}} : Values{{10,20,30,40}}),
         swap_(swap) {}

    Values own() const noexcept { return current_; }
    Byte paid() const noexcept { return paid_; }
    Byte mask() const noexcept {
        if (phase_==Phase::Teaching) return Byte(3u & ~taught_);
        if (phase_==Phase::Heldout) return 3;
        if (phase_==Phase::Committed) return Byte(1u<<pair_[applied_]);
        return 0;
    }
    bool teach(Handle h,Receipt& result) noexcept {
        if (phase_!=Phase::Teaching || h>=2 || !(mask() & Byte(1u<<h))) return false;
        result=actual(h);
        taught_=Byte(taught_|Byte(1u<<h));
        if (taught_==3) phase_=Phase::Ready;
        return true;
    }

    // One explicitly supplied fresh problem boundary, not a tool invocation
    // or a free within-task state reset. The fixture is independent of its goal.
    bool begin_heldout() noexcept {
        if (phase_!=Phase::Ready || paid_!=2) return false;
        current_={{5,9,2,7}};
        phase_=Phase::Heldout;
        return true;
    }
    bool commit_pair(const std::array<Handle,2>& pair) noexcept {
        if (phase_!=Phase::Heldout || pair[0]>=2 || pair[1]>=2) return false;
        pair_=pair;
        phase_=Phase::Committed;
        return true;
    }
    bool apply_next(Receipt& result) noexcept {
        if (phase_!=Phase::Committed || applied_>=2) return false;
        result=actual(pair_[applied_++]);
        if (applied_==2) phase_=Phase::Done;
        return true;
    }
};

} // namespace fl
