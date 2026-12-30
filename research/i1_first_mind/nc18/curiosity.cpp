#include "../individual.hpp"
#include <algorithm>
#include <cstdint>
#include <limits>
#include <set>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace fm17 {
namespace detail {
bool valid_binding_phrase(std::string_view) noexcept;
bool valid_goal_token(std::string_view) noexcept;
bool valid_autobiography(const IndividualSession&);
bool valid_memory(const IndividualSession&) noexcept;
void trim_autobiography(IndividualSession&,std::size_t);
}
namespace {
constexpr std::size_t max_needs=8,curiosity_limit=4*1024;
constexpr unsigned lifetime_limit=4,available_limit=4,renewable_total_limit=16;
static_assert(sizeof(bool)+sizeof(unsigned)<=256,"resource metadata exceeds bounded field payload");
bool accepted_state(const std::string& state) {
    return state=="unresolved"||state=="pending"||
           state=="declined"||state=="cancelled"||state=="expired";
}
std::string question(const IndividualSession& s) {
    return s.identity+":"+s.curiosity.epoch+":"+std::to_string(s.curiosity.serial);
}
UnknownNeed* find_need(CuriosityState& c,const std::string& phrase) {
    auto found=std::find_if(c.needs.begin(),c.needs.end(),[&](const UnknownNeed& n){return n.phrase==phrase;});
    return found==c.needs.end()?nullptr:&*found;
}
bool valid_policy(LearningPolicy policy) {
    return policy==LearningPolicy::NEVER||policy==LearningPolicy::FIRST||
           policy==LearningPolicy::SECOND||policy==LearningPolicy::RESERVE||
           policy==LearningPolicy::SIMPLE_RESERVE;
}
LearningDecision decision(const char* action,const char* reason,const std::string& phrase,
                          unsigned seen,unsigned before,unsigned after,const std::string& id={}) {
    return {action,reason,phrase,id,seen,before,after};
}
}
std::size_t CuriosityState::logical_bytes() const {
    std::size_t bytes=sizeof(*this);
    for(const auto* s:{&epoch,&pending_id,&pending_phrase})bytes+=s->size()+1;
    for(const auto& n:needs)bytes+=sizeof(UnknownNeed)+n.phrase.size()+1+n.state.size()+1;
    return bytes;
}
namespace detail {
// The checkpoint uses the same admission invariant before/after restore.
// It is not an independent source of claims, labels, or future demands.
bool valid_curiosity(const IndividualSession& s) {
    const auto& c=s.curiosity;
    // Renewable grants are conserved exactly: G=S+A. Legacy has no
    // grant ledger (G=0 sentinel) and retains its original lifetime cap.
    if(c.serial!=c.spent||c.needs.size()>max_needs||c.logical_bytes()>curiosity_limit)return false;
    if(c.renewable) {
        if(c.total_granted>renewable_total_limit||c.spent>c.total_granted||
           c.remaining>available_limit||c.remaining!=c.total_granted-c.spent)return false;
    }else if(c.total_granted||c.spent>lifetime_limit||c.remaining>lifetime_limit-c.spent)return false;
    if(c.epoch.empty()) {
        return !c.enabled&&!c.remaining&&!c.spent&&!c.total_granted&&!c.observation&&
               c.needs.empty()&&c.pending_id.empty()&&c.pending_phrase.empty();
    }
    if(!valid_goal_token(c.epoch))return false;
    if(c.pending_id.empty()!=c.pending_phrase.empty())return false;
    if(!c.pending_id.empty()&&(!c.enabled||!c.spent||c.pending_id!=question(s)))return false;
    std::set<std::string> phrases;
    std::set<unsigned> orders;
    std::uint64_t count=0;
    unsigned pending=0,questioned=0;
    for(const auto& n:c.needs) {
        if(!valid_binding_phrase(n.phrase)||!accepted_state(n.state)||
           !phrases.insert(n.phrase).second||!n.seen||!n.first_seen||n.first_seen>n.last_seen||
           n.seen>n.last_seen-n.first_seen+1||n.last_seen>c.observation||
           !orders.insert(n.first_seen).second||
           (n.last_seen!=n.first_seen&&!orders.insert(n.last_seen).second))return false;
        count+=n.seen;
        if(n.state!="unresolved")++questioned;
        if(n.state=="pending") {
            ++pending;
            if(n.phrase!=c.pending_phrase)return false;
        }
    }
    return count<=c.observation&&questioned<=c.spent&&
           pending==(c.pending_id.empty()?0u:1u);
}
void expire_curiosity_pending(IndividualSession& s) {
    auto& c=s.curiosity;
    if(c.pending_id.empty())return;
    auto* need=find_need(c,c.pending_phrase);
    if(!need||need->state!="pending")throw std::runtime_error("invalid pending learning need");
    need->state="expired";
    expire_learning_question(s,c.pending_id);
    c.pending_id.clear();
    c.pending_phrase.clear();
}
}
namespace {
bool valid_session(const IndividualSession& s) {
    return valid_identity(s.identity)&&!s.pending&&s.logical_bytes()<=PRIVATE_LIMIT&&
           detail::valid_curiosity(s)&&detail::valid_autobiography(s)&&detail::valid_memory(s);
}
// All request metadata/summary/admission is staged on a private copy. At
// near capacity, even pending metadata must fit with a hypothetical binding.
// No teacher call, external event or persistent cost occurs before commit.
bool stage_request(IndividualSession& candidate,const std::string& phrase,
                   const char* reason,LearningDecision& actual) {
    auto& c=candidate.curiosity;
    auto* n=find_need(c,phrase);
    if(!valid_session(candidate)||!n||!n->seen||!n->first_seen||
       (n->state!="unresolved"&&n->state!="expired")||!c.enabled||!c.remaining||
       c.epoch.empty()||!c.pending_id.empty()||!memory_can_learn(candidate,phrase))return false;
    const auto before=c.remaining;--c.remaining;++c.spent;++c.serial;
    n->state="pending";c.pending_phrase=phrase;c.pending_id=question(candidate);
    actual=decision("REQUEST_TEACHING",reason,phrase,n->seen,before,c.remaining,c.pending_id);
    detail::trim_autobiography(candidate,0);
    if(!valid_session(candidate))return false;
    record_learning(candidate,actual);
    return valid_session(candidate)&&memory_can_learn(candidate,phrase);
}
}
namespace detail {
bool can_request_existing(const IndividualSession& s,const std::string& phrase) {
    if(!s.activity.enabled||s.activity.operations>=64)return false;
    // Same staged capacity check as request_existing; discarded copy only.
    auto candidate=s;LearningDecision unused;
    return stage_request(candidate,phrase,"reconsider retained admitted need; no new observation",unused);
}
}
void start_curiosity_session(IndividualSession& s,const std::string& epoch) {
    if(!valid_session(s)||!detail::valid_goal_token(epoch)||epoch==s.curiosity.epoch)
        throw std::runtime_error("invalid or reused curiosity session epoch");
    auto candidate=s;
    detail::expire_curiosity_pending(candidate);
    candidate.curiosity.epoch=epoch;
    detail::trim_autobiography(candidate,0);
    if(!valid_session(candidate))throw std::runtime_error("curiosity session exceeds private bounds");
    s=std::move(candidate);
}
std::string curiosity_budget(IndividualSession& s,unsigned n) {
    if(!valid_session(s)||s.curiosity.epoch.empty()||s.curiosity.renewable||
       n>lifetime_limit-s.curiosity.spent)return "rejected";
    // Explicit remaining allowance may change within the lifetime cap,
    // but no grant, close, restore or reply ever resets spent or serial.
    s.curiosity.remaining=n;
    return "accepted";
}
std::string grant_curiosity(IndividualSession& s,const std::string& expected_identity,unsigned amount) {
    const auto& c=s.curiosity;
    if(!valid_session(s)||expected_identity!=s.identity||c.epoch.empty()||!c.renewable||
       !amount||amount>available_limit||amount>available_limit-c.remaining||
       amount>renewable_total_limit-c.total_granted)return "rejected";
    // All fields are fixed-size and the invariants were checked before
    // this one explicit whole grant. No partial fill, event wake, refund,
    // observation, teaching, binding update or activity is implied here.
    s.curiosity.total_granted+=amount;
    s.curiosity.remaining+=amount;
    return "accepted";
}
std::string curiosity_enable(IndividualSession& s,bool on) {
    if(!valid_session(s)||s.curiosity.epoch.empty())return "rejected";
    auto candidate=s;
    auto& c=candidate.curiosity;
    if(!on&&!c.pending_id.empty()) {
        auto* n=find_need(c,c.pending_phrase);
        if(!n||n->state!="pending")return "rejected";
        n->state="cancelled";
        record_response(candidate,c.pending_id,"cancel","");
        c.pending_id.clear();c.pending_phrase.clear();
    }
    c.enabled=on;
    if(!valid_session(candidate))return "rejected";
    s=std::move(candidate);return "accepted";
}
LearningDecision encounter(IndividualSession& s,const std::string& phrase,LearningPolicy policy) {
    const unsigned before=s.curiosity.remaining;
    const auto reject=[&](const char* reason){return decision("RETAIN_UNKNOWN",reason,phrase,0,before,before);};
    if(!valid_session(s)||!detail::valid_binding_phrase(phrase)||!valid_policy(policy))return reject("invalid learning encounter");
    Op known=Op::STATUS;
    if(lookup(s,phrase,known))
        return decision("EXECUTE_KNOWN","exact previously taught binding; explicit input only",phrase,0,before,before);
    if(s.curiosity.epoch.empty())return reject("no active curiosity session epoch");
    auto candidate=s;
    auto& c=candidate.curiosity;
    auto* n=find_need(c,phrase);
    if(!n) {
        if(c.needs.size()>=max_needs)
            return decision("RETAIN_UNKNOWN","bounded unknown-needs capacity exhausted; no eviction",phrase,0,before,before);
        c.needs.push_back({phrase,"unresolved",0,0,0});n=&c.needs.back();
    }
    if(c.observation==std::numeric_limits<unsigned>::max()||n->seen==std::numeric_limits<unsigned>::max())
        return reject("unknown observation order exhausted");
    ++c.observation;++n->seen;n->last_seen=c.observation;
    if(n->seen==1)n->first_seen=c.observation;
    const unsigned seen=n->seen;
    const auto commit=[&](const char* action,const char* reason,const std::string& id=std::string{}) {
        detail::trim_autobiography(candidate,0);
        if(!valid_session(candidate))return reject("learning state capacity exceeded; no change");
        auto result=decision(action,reason,phrase,seen,before,c.remaining,id);
        record_learning(candidate,result);
        if(!valid_session(candidate))return reject("learning summary state invalid; no change");
        s=std::move(candidate);return result;
    };
    if(!c.pending_id.empty())
        return commit("DEFER","one prior teaching question still outstanding",
                      n->state=="pending"?c.pending_id:std::string{});
    if(n->state=="declined"||n->state=="cancelled")
        return commit("RETAIN_UNKNOWN","prior refusal or cancellation; no inferred label or repeated solicitation");
    if(!c.enabled)return commit("RETAIN_UNKNOWN","curiosity disabled");
    if(!c.remaining)return commit("STOP","no remaining teaching budget");
    bool request=false;
    switch(policy) {
        case LearningPolicy::NEVER:break;
        case LearningPolicy::FIRST:request=true;break;
        case LearningPolicy::SECOND:request=seen>=2;break;
        case LearningPolicy::RESERVE:request=c.remaining>2||seen>=2;break;
        case LearningPolicy::SIMPLE_RESERVE:request=!(c.remaining<=2&&seen<2);break;
    }
    if(!request)return commit("RETAIN_UNKNOWN","fixed observed-needs policy chose not to spend");
    auto paid=candidate;LearningDecision actual;
    if(!stage_request(paid,phrase,"ask teacher for one explicit mapping",actual))
        return commit("RETAIN_UNKNOWN","no lawful binding/request admission; no paid teaching request");
    s=std::move(paid);return actual;
}
LearningDecision request_existing(IndividualSession& s,const std::string& phrase) {
    const auto before=s.curiosity.remaining;
    const auto reject=[&](const char* reason) {
        return decision("RETAIN_UNKNOWN",reason,phrase,0,before,before);
    };
    if(!valid_session(s)||!s.activity.enabled||s.activity.operations>=64||
       !s.curiosity.enabled||!before||s.curiosity.epoch.empty()||!s.curiosity.pending_id.empty()||
       !detail::valid_binding_phrase(phrase))return reject("no lawful activity teaching request");
    Op op=Op::STATUS;
    if(lookup(s,phrase,op))return reject("already known exact phrase; no activity execution");
    if(!memory_can_learn(s,phrase))return reject("no lawful binding admission; no paid teaching request");
    auto candidate=s;LearningDecision actual;
    // No encounter, count/order increment, new need, invented demand,
    // binding, effect or inferred operation. This is a real paid question.
    if(!stage_request(candidate,phrase,"reconsider retained admitted need; no new observation",actual))
        return reject("no lawful retained need/request admission; no paid teaching request");
    s=std::move(candidate);return actual;
}
std::string respond(IndividualSession& s,const std::string& id,const std::string& response,Op op) {
    if(!valid_session(s)||id.empty()||id!=s.curiosity.pending_id||
       (response!="answer"&&response!="decline"&&response!="cancel"))return "rejected";
    auto candidate=s;auto& c=candidate.curiosity;
    auto* n=find_need(c,c.pending_phrase);
    if(!n||n->state!="pending")return "rejected";
    if(response=="answer") {
        Op existing=Op::STATUS;
        if(lookup(candidate,n->phrase,existing))return "rejected";
        const auto phrase=n->phrase;
        // Existing explicit teaching interface, never execute(). teach()
        // may replace candidate, so reacquire the need pointer afterward.
        if(teach(candidate,phrase,op,false)!="accepted")return "rejected";
        auto& needs=candidate.curiosity.needs;
        const auto taught=std::find_if(needs.begin(),needs.end(),[&](const UnknownNeed& x){return x.phrase==phrase&&x.state=="pending";});
        if(taught==needs.end())return "rejected";
        needs.erase(taught); // resolved binding no longer occupies an unknown-needs slot
    }else n->state=response=="decline"?"declined":"cancelled";
    record_response(candidate,id,response,response=="answer"?op_name(op):std::string{});
    candidate.curiosity.pending_id.clear();candidate.curiosity.pending_phrase.clear();
    detail::trim_autobiography(candidate,0);
    if(!valid_session(candidate))return "rejected";
    s=std::move(candidate);return "accepted";
}
} // namespace fm17
