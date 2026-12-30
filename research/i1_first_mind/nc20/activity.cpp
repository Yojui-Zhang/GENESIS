#include "../individual.hpp"
#include <algorithm>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace fm17 {
namespace detail {
bool valid_curiosity(const IndividualSession&);
bool valid_autobiography(const IndividualSession&);
bool valid_memory(const IndividualSession&) noexcept;
bool can_request_existing(const IndividualSession&,const std::string&);
bool valid_goal_token(std::string_view) noexcept;
}
namespace {
constexpr unsigned activity_limit=64;
constexpr std::size_t activity_bytes_limit=2*1024;
bool valid_policy(ActivityPolicy p) {
    return p==ActivityPolicy::FIFO||p==ActivityPolicy::FREQUENCY||p==ActivityPolicy::FAIR;
}
bool valid_session(const IndividualSession& s) {
    return valid_identity(s.identity)&&!s.pending&&s.activity.operations<=activity_limit&&
           s.goal.budget<=1&&s.logical_bytes()<=PRIVATE_LIMIT&&detail::valid_curiosity(s)&&detail::valid_autobiography(s)&&detail::valid_memory(s);
}
std::size_t decision_bytes(const ActivityDecision& d) {
    return sizeof(ActivityState)+sizeof(ActivityDecision)+d.action.size()+1+d.phrase.size()+1+d.reason.size()+1;
}
std::string stamp(const IndividualSession& s) {
    // Identity/session and relevant visible resource/goal state are part
    // of the rechecked commitment, not hidden prediction features.
    return "; owner="+s.identity+"; epoch="+s.curiosity.epoch+
           "; resource_mode="+(s.curiosity.renewable?"renewable":"legacy")+
           "; total_granted="+std::to_string(s.curiosity.total_granted)+
           "; remaining="+std::to_string(s.curiosity.remaining)+
           "; evidence_order="+std::to_string(s.evidence_order)+
           "; effect_sequence="+std::to_string(s.sequence)+
           "; goal="+s.goal.scope+"/"+s.goal.key+
           "; goal_budget="+std::to_string(s.goal.budget)+
           "; goal_active="+(s.goal.active?"1":"0")+"; goal_used="+(s.goal.used?"1":"0");
}
ActivityDecision decision(const IndividualSession& s,ActivityPolicy policy,const char* action,
                          const std::string& phrase,const std::string& reason) {
    ActivityDecision d{action,phrase,reason+stamp(s),policy,s.curiosity.observation,s.curiosity.spent,s.activity.operations};
    if(decision_bytes(d)>activity_bytes_limit) {
        d.action="STOPPED";d.phrase.clear();d.reason="activity decision exceeds bounded private interface";
    }
    return d;
}
bool same(const ActivityDecision& a,const ActivityDecision& b) {
    return a.action==b.action&&a.phrase==b.phrase&&a.reason==b.reason&&a.policy==b.policy&&
           a.observation==b.observation&&a.spent==b.spent&&a.operations==b.operations;
}
bool eligible(const IndividualSession& s,const UnknownNeed& n) {
    Op op=Op::STATUS;
    return (n.state=="unresolved"||n.state=="expired")&&n.seen&&n.first_seen&&
           !lookup(s,n.phrase,op);
}
bool ready_goal(const IndividualSession& s) {
    return s.goal.active&&!s.goal.used&&s.goal.budget>0&&
           detail::valid_goal_token(s.goal.scope)&&detail::valid_goal_token(s.goal.key);
}
ActivityReceipt receipt(const std::string& status,const std::string& reason,bool progressed=false) {
    ActivityReceipt r;r.status=status;r.reason=reason;r.progressed=progressed;return r;
}
}
std::string set_activity(IndividualSession& s,bool on) {
    if(!valid_session(s))return "rejected";
    // Independent explicit enable only. Do not run, spend, cancel a
    // teaching question, or alter an authorized goal on either toggle.
    s.activity.enabled=on;return "accepted";
}
ActivityDecision decide_next(const IndividualSession& s,ActivityPolicy policy) {
    if(!valid_session(s)||!valid_policy(policy))
        return decision(s,policy,"STOPPED","","invalid bounded activity session or policy");
    if(!s.activity.enabled)return decision(s,policy,"STOPPED","","activity explicitly paused");
    if(s.activity.operations==activity_limit)return decision(s,policy,"STOPPED","","activity lifetime operation cap reached");
    if(ready_goal(s))
        return decision(s,policy,"VERIFY_GOAL","","explicit existing unused scoped goal has authorized budget");
    if(!s.curiosity.pending_id.empty())
        return decision(s,policy,"WAIT_RESPONSE","","one actual paid teaching question awaits response");
    const UnknownNeed* oldest=nullptr;const UnknownNeed* frequent=nullptr;bool blocked=false;
    for(const auto& n:s.curiosity.needs) {
        if(!eligible(s,n))continue;
        if(!memory_can_learn(s,n.phrase)||
           (s.curiosity.enabled&&!s.curiosity.epoch.empty()&&s.curiosity.remaining&&!detail::can_request_existing(s,n.phrase))){blocked=true;continue;}
        if(!oldest||n.first_seen<oldest->first_seen)oldest=&n;
        if(!frequent||n.seen>frequent->seen||
           (n.seen==frequent->seen&&n.first_seen<frequent->first_seen))frequent=&n;
    }
    if(!oldest) {
        if(blocked)return decision(s,policy,"WAIT_RESOURCE","","retained needs have no lawful binding admission; no paid teaching request");
        if(s.goal.active&&!s.goal.used&&!s.goal.budget)
            return decision(s,policy,"WAIT_RESOURCE","","explicit unused goal lacks budget");
        return decision(s,policy,"QUIESCENT","","no eligible retained need or ready authorized goal");
    }
    if(!s.curiosity.enabled||s.curiosity.epoch.empty()||!s.curiosity.remaining)
        return decision(s,policy,"WAIT_RESOURCE","","eligible retained need lacks teaching enable or budget");
    const auto age=s.curiosity.observation-oldest->first_seen;
    const UnknownNeed* selected=oldest;
    const char* rule="FIFO earliest actual first observation";
    if(policy==ActivityPolicy::FREQUENCY||(policy==ActivityPolicy::FAIR&&age<3)) {
        selected=frequent;rule="maximum retained observed count, FIFO tie";
    }else if(policy==ActivityPolicy::FAIR)rule="oldest retained need age at least three admitted unknown observations";
    return decision(s,policy,"REQUEST_TEACHING",selected->phrase,
                    std::string(rule)+"; first_seen="+std::to_string(selected->first_seen)+
                    "; seen="+std::to_string(selected->seen)+"; state="+selected->state);
}
ActivityReceipt apply_activity(IndividualSession& s,const ActivityDecision& d,const std::string& source_dir,const Commit& commit) {
    // Recompute before any state mutation or source I/O. Caller must have
    // already committed/flushed its decision; mismatched current input or
    // stale identity/session/observations/cost/goal cannot be applied.
    const auto current=decide_next(s,d.policy);
    if(decision_bytes(d)>activity_bytes_limit||!same(d,current))
        return receipt("rejected","activity decision stale or not currently legal");
    if(d.action=="STOPPED")return receipt("stopped",d.reason);
    if(d.action=="WAIT_RESPONSE"||d.action=="WAIT_RESOURCE"||d.action=="QUIESCENT")
        return receipt("waiting",d.reason);
    if(d.action=="REQUEST_TEACHING") {
        auto candidate=s;
        const auto actual=request_existing(candidate,d.phrase);
        if(actual.action!="REQUEST_TEACHING"||actual.question_id.empty())
            return receipt("rejected","existing retained teaching request could not be committed");
        ++candidate.activity.operations;
        if(!valid_session(candidate))return receipt("rejected","activity request exceeds current bounded state");
        auto r=receipt("accepted","actual paid request for previously admitted need",true);
        r.learning=actual;s=std::move(candidate);return r;
    }
    if(d.action=="VERIFY_GOAL") {
        // Native VERIFY has its own actual NC16 source commitment callback.
        // An explicit authorized goal is independent of teacher awaiting;
        // no user expression is guessed/executed as a side effect.
        auto candidate=s;
        const auto actual=execute(candidate,Op::VERIFY,source_dir,commit);
        record_outcome(candidate,Op::VERIFY,"",actual);
        ++candidate.activity.operations; // every real VERIFY invocation, even a rejected attempt
        auto r=receipt(actual.status,"actual existing goal verification returned "+actual.status,
                       actual.status!="rejected");
        r.functional=actual;s=std::move(candidate);return r;
    }
    return receipt("rejected","unsupported activity decision");
}
} // namespace fm17
