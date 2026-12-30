#include "policy.hpp"
#include <stdexcept>

namespace nc29 {
Policy::Policy(Kind k):kind_(k){
    switch(k){
        case Kind::B0:case Kind::B1:case Kind::B2:case Kind::B3:case Kind::B4:return;
    }
    throw std::invalid_argument("invalid NC29 strategy");
}
Decision Policy::choose(const View& v){
    // B0 deliberately never learns, even if teaching is the sole legal
    // activity. Other methods take the sole legal activity; only B3 has
    // persistent scheduling state, and it does not rotate on these cases.
    if(kind_==Kind::B0){
        return v.work_legal?Decision{Action::WORK,"work-only legal queue"}:
                            Decision{Action::WAIT,"work-only: no legal work"};
    }
    if(v.work_legal&&!v.teach_legal)return {Action::WORK,"only legal activity is work"};
    if(v.teach_legal&&!v.work_legal)return {Action::TEACH,"only legal activity is teaching"};
    if(!v.work_legal&&!v.teach_legal)return {Action::WAIT,"neither activity legal"};
    // Both candidates already verified by the same native controller.
    switch(kind_){
        case Kind::B1:return {Action::TEACH,"both legal: teaching first"};
        case Kind::B2:return {Action::WORK,"both legal: work first"};
        case Kind::B3:{
            const auto a=next_work_?Action::WORK:Action::TEACH;
            next_work_=!next_work_;
            return {a,"both legal: alternating work/teaching"};
        }
        case Kind::B4:
            if(v.due_now>0)return {Action::WORK,"both legal: actual work due now"};
            if(v.recent_count>=2)return {Action::TEACH,"both legal: repeated current unknown need in last12"};
            return {Action::WORK,"both legal: no sufficiently repeated teaching candidate"};
        case Kind::B0:break; // handled above
    }
    throw std::logic_error("invalid NC29 policy state");
}
}
