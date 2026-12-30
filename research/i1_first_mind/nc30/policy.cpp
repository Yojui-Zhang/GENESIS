#include "policy.hpp"
#include <stdexcept>

namespace nc30 {
namespace {
bool has_request(NeedSignal s) noexcept {
    return s==NeedSignal::REQUEST||s==NeedSignal::REPEATED;
}
}
Policy::Policy(Kind k,int initial_priority):kind_(k),priority_(initial_priority){
    if(priority_!=0&&priority_!=1)throw std::invalid_argument("NC30 invalid initial tie priority");
    switch(kind_){case Kind::B0:case Kind::B1:case Kind::B2:case Kind::B3:return;}
    throw std::invalid_argument("NC30 invalid allocation strategy");
}
bool Policy::eligible(const AllocationView& v,int i) const noexcept {
    if(!v.can_receive[i]||!v.available[i])return false;
    // B0 must not use the need signal, even if NONE or a repeated request.
    return kind_==Kind::B0||has_request(v.signals[i]);
}
bool Policy::tied(const AllocationView& v) const noexcept {
    if(kind_==Kind::B0||!eligible(v,0)||!eligible(v,1))return false;
    if(kind_==Kind::B1)return true;
    if(v.allocated[0]!=v.allocated[1])return false;
    return kind_==Kind::B2||v.signals[0]==v.signals[1];
}
AllocationDecision Policy::choose(const AllocationView& v) const {
    const bool a=eligible(v,0),b=eligible(v,1);
    if(!a&&!b)return {-1,kind_==Kind::B0?"no eligible released reservation":"no eligible current request with released supply"};
    if(a!=b)return {a?0:1,kind_==Kind::B0?"sole eligible released reservation":"sole eligible current request"};
    if(kind_==Kind::B0){
        // A's first/second reserved units release at slots 2/10, B's
        // at 6/14. Pool retains owner order, cannot transfer reservations.
        // An actor with available reservation can have only 0 or 1 prior
        // allocations. Select the earliest outstanding eligible release.
        if(v.allocated[0]>1||v.allocated[1]>1)throw std::logic_error("NC30 inconsistent reservation count");
        const unsigned first_a=2+8*v.allocated[0],first_b=6+8*v.allocated[1];
        return {first_a<first_b?0:1,"oldest eligible fixed released reservation"};
    }
    if(kind_==Kind::B1)return {priority_,"both legal requests: actual tie priority"};
    if(kind_==Kind::B3&&v.signals[0]!=v.signals[1])
        return {v.signals[0]==NeedSignal::REPEATED?0:1,"both legal requests: repeated signal first"};
    if(v.allocated[0]!=v.allocated[1])
        return {v.allocated[0]<v.allocated[1]?0:1,"both legal requests: fewer actual prior allocations"};
    return {priority_,"both legal requests: equal allocation count, actual tie priority"};
}
void Policy::commit(int recipient,const AllocationView& v){
    if(recipient==-1)return; // no accepted allocation, no state change
    if((recipient!=0&&recipient!=1)||!eligible(v,recipient))
        throw std::logic_error("NC30 commit requires lawful recipient in pre-transfer view");
    // Prospective choose() is const; an actual grant is paid by the Pool.
    // A forced lawful unequal-strength choice is permitted in the frozen
    // intervention, so only the genuine tie updates the rotation state.
    if(tied(v)){
        if(recipient!=priority_)throw std::logic_error("NC30 wrong recipient for actual tied allocation");
        priority_=1-recipient;
    }
}
}
