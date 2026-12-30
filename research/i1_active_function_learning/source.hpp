#pragma once
#include "types.hpp"
#include <algorithm>

namespace fl02 {
struct FinalReceipt { Triplet before,after; Byte cost,serial; };

// Evaluator-owned finite source. Actual observed output only; no iterator,
// predicate bits, labels, fixture index or unselected result enters Learner.
class Source final {
    enum class Phase : Byte { Teach, Offer, Choice, Probe, Predict, Final, Done };
    static constexpr Token A=3,B=0,C=4,D=1,E=2;
    const Byte positives_;
    const Triplet task_;
    const Menu menu_{{Triplet{{A,E,B}},Triplet{{B,E,A}}}};
    Phase phase_{Phase::Teach};
    Byte selected_{255}, calls_{0}, cost_{0};
    Prediction committed_{false,255};

    template<class V> V actual(V out,Byte fee) {
        // Debit before invoking the chosen operation; no free outcome inquiry.
        ++calls_;
        cost_=Byte(cost_+fee);
        std::stable_partition(out.begin(),out.end(),
            [this](Token token){return (positives_ & Byte(1u<<token))!=0;});
        return out;
    }

public:
    Source(bool h,bool e,bool u) noexcept
        : positives_(Byte((h ? (1u<<A)|(1u<<C) : (1u<<B)|(1u<<D)) |
                          (e ? 1u<<E : 0u))),
          task_(u ? Triplet{{E,C,D}} : Triplet{{C,D,E}}) {}
    Source(const Source&)=delete;
    Source& operator=(const Source&)=delete;
    Byte calls() const noexcept { return calls_; }
    Byte cost() const noexcept { return cost_; }

    bool teach(TeachingReceipt& result) {
        if (phase_!=Phase::Teach) return false;
        const TeachVec before{{A,B,C,D}};
        const auto after=actual(before,4);
        result={before,after,4,calls_};
        phase_=Phase::Offer;
        return true;
    }
    bool offer(Menu& menu,Triplet& task) noexcept {
        if (phase_!=Phase::Offer) return false;
        menu=menu_;
        task=task_;
        phase_=Phase::Choice;
        return true;
    }
    bool choose(Byte selected) noexcept {
        if (phase_!=Phase::Choice || (selected>=2 && selected!=255)) return false;
        selected_=selected;
        phase_=selected==255 ? Phase::Predict : Phase::Probe;
        return true;
    }
    bool probe(ProbeReceipt& result) {
        if (phase_!=Phase::Probe) return false;
        const Triplet before=menu_[selected_];
        const auto after=actual(before,1);
        result={before,after,selected_,1,calls_};
        phase_=Phase::Predict;
        return true;
    }
    bool commit(Prediction p) noexcept {
        if (phase_!=Phase::Predict) return false;
        if ((p.known && std::find(task_.begin(),task_.end(),p.first)==task_.end()) ||
            (!p.known && p.first!=255)) return false;
        committed_=p;
        phase_=Phase::Final;
        return true;
    }
    bool finish(FinalReceipt& result,bool& correct) {
        if (phase_!=Phase::Final) return false;
        const auto after=actual(task_,4);
        result={task_,after,4,calls_};
        correct=committed_.known && committed_.first==after[0];
        phase_=Phase::Done;
        return true;
    }
};
} // namespace fl02
