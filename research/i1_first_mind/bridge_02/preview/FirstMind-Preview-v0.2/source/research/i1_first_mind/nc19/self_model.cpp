#include "../individual.hpp"
#include <algorithm>
#include <cstdint>
#include <limits>
#include <utility>

namespace fm17 {
namespace detail {
// Shared bounded autobiographic retention; ordinary effects must not be
// prevented just to retain old non-active summaries.
void trim_autobiography(IndividualSession&,std::size_t reserve);
bool valid_memory(const IndividualSession&) noexcept;
}
namespace {
constexpr unsigned counter_limit=65535;
constexpr std::size_t self_limit=8192;
bool valid_op(Op op){return op==Op::STATUS||op==Op::RECALL||op==Op::EXPLAIN||op==Op::VERIFY||op==Op::STOP;}
std::size_t index(Op op){return static_cast<std::size_t>(op);}
bool receipt_status(const std::string& s){return s=="accepted"||s=="unknown"||s=="rejected"||s=="failed"||s=="abstained";}
std::string classification(const std::string& s){
    if(s=="accepted")return "SUCCESS";
    return receipt_status(s)?"UNAVAILABLE":"UNKNOWN";
}
bool session_ok(const IndividualSession& s){
    return valid_identity(s.identity)&&!s.pending&&s.bindings.size()<=MAX_BINDINGS&&
           s.experiences.size()<=MAX_EXPERIENCES&&s.logical_bytes()<=PRIVATE_LIMIT&&s.goal.budget<=1&&detail::valid_memory(s);
}
// Actual-dispatch use clock, not a prediction feature. Renumber current
// positive ranks only at integer exhaustion; ordering and zero stay exact.
void use_binding(IndividualSession& s,Binding& b){
    if(s.memory_clock==std::numeric_limits<unsigned>::max()){
        std::array<unsigned,MAX_BINDINGS> ranks{};std::size_t n=0;
        for(const auto& x:s.bindings)if(x.last_used)ranks[n++]=x.last_used;
        std::sort(ranks.begin(),ranks.begin()+n);
        for(auto& x:s.bindings)if(x.last_used)
            x.last_used=static_cast<unsigned>(std::lower_bound(ranks.begin(),ranks.begin()+n,x.last_used)-ranks.begin()+1);
        s.memory_clock=static_cast<unsigned>(n);
    }
    b.last_used=++s.memory_clock;
}
bool can_append_effect(const IndividualSession& s){return s.experiences.size()<MAX_EXPERIENCES&&s.sequence<std::numeric_limits<unsigned>::max();}
struct Current {std::string prediction,prerequisite,reason;};
Current current(const IndividualSession& s,Op op){
    if(!session_ok(s))return {"UNAVAILABLE","INVALID_OR_PENDING","the current native session fails an actual operation prerequisite"};
    if(op==Op::STATUS)return {"SUCCESS","READABLE_SESSION","status can read this lawful current session"};
    if(op==Op::RECALL){
        const bool confirmed=std::any_of(s.experiences.begin(),s.experiences.end(),[](const Experience& e){return e.outcome=="confirmed";});
        const bool summary=!s.autobiography.summaries.empty();
        if(confirmed||summary)return {"SUCCESS",confirmed?"CONFIRMED_OWN_RECEIPT":"RETAINED_OWN_LEARNING","current own retained content can be recalled"};
        return {"UNAVAILABLE","NO_OWN_RECALL_CONTENT","no confirmed experience or retained actual learning summary"};
    }
    if(op==Op::EXPLAIN){
        const bool effect_reason=!s.last_reason.empty(),learning_reason=!s.autobiography.summaries.empty();
        if(effect_reason||learning_reason)return {"SUCCESS",effect_reason?"RECORDED_EFFECT_REASON":"RECORDED_LEARNING_REASON","current actual recorded reason is available"};
        return {"UNAVAILABLE","NO_OWN_REASON","no actual recorded effect or learning reason available"};
    }
    if(op==Op::STOP){
        if(!s.goal.active||!can_append_effect(s))return {"UNAVAILABLE","NO_ACTIVE_GOAL_OR_RECEIPT_ROOM","stop needs an actual active goal and bounded effect receipt"};
        // Sufficient free logical space for the exact STOP receipt is a
        // conservative current prerequisite. Near the cap, ordinary
        // summary eviction may permit it; do not claim certain success.
        const std::string detail="stopped active goal "+s.goal.scope+"/"+s.goal.key+"; no source operation";
        const auto added=sizeof(Experience)+std::string("STOP").size()+1+std::string("confirmed").size()+1+detail.size()+1;
        const auto next=s.logical_bytes()-s.last_reason.size()+detail.size()+added;
        if(next>PRIVATE_LIMIT)return {"UNKNOWN","NEAR_PRIVATE_BOUND","actual stop admission may require lawful summary retention adjustment"};
        return {"SUCCESS","ACTIVE_GOAL","an actual active goal is present and can receive a stop effect"};
    }
    if(op==Op::VERIFY){
        if(!s.goal.active||s.goal.scope.empty()||s.goal.key.empty()||s.goal.used||s.goal.budget==0)
            return {"UNAVAILABLE","NO_LAWFUL_UNUSED_GOAL","verification needs an active scoped unused goal with remaining budget"};
        const auto d=nc16::decide(s.belief,s.goal.scope,s.goal.key,nc16::catalogue(),s.goal.budget);
        if(d.action=="ANSWER"&&s.belief.believe(s.goal.scope,s.goal.key).status=="supported")
            return {"SUCCESS","OBSERVED_ANSWER","already observed scoped evidence supports a bounded answer"};
        if(d.action!="ACQUIRE")return {"UNAVAILABLE","NO_LAWFUL_ACQUISITION","current observed evidence/menu does not admit an acquisition or answer"};
        if(!can_append_effect(s))return {"UNAVAILABLE","NO_RECEIPT_ROOM","a verified acquisition would need an own effect receipt"};
        return {"UNKNOWN","EXTERNAL_SOURCE_NOT_YET_ACQUIRED","a possible query is not an actual verified future receipt"};
    }
    return {"UNKNOWN","UNKNOWN_OPERATION","no defined current prerequisite"};
}
}
Capability predict(const IndividualSession& s,Op op,bool known){
    Capability c{};c.known=known&&valid_op(op);
    c.predictions={"UNKNOWN","UNKNOWN","UNKNOWN","UNKNOWN"};
    if(!c.known){c.prerequisite="UNKNOWN_EXPRESSION";c.history="not attributed to an unknown function";c.reason="no prediction licenses guessed execution";return c;}
    const auto& h=s.autobiography.functions[index(op)];
    c.previously_succeeded=h.successes!=0;c.previously_unresolved=h.unresolved!=0||h.rejected!=0;
    c.history="attempts="+std::to_string(h.attempts)+"; successes="+std::to_string(h.successes)+
              "; unresolved="+std::to_string(h.unresolved)+"; rejected="+std::to_string(h.rejected)+
              "; last="+(h.last.empty()?std::string("none"):h.last);
    const auto now=current(s,op);
    c.prerequisite=now.prerequisite;
    // B0: known expression/direct builtin implies success (naive).
    // B1: previous actual own function receipt only. Prior unavailability
    // or success cannot by itself establish the current prerequisite.
    // B2: lawful current state. B3: same current state plus own history;
    // history is explanatory and may never overwrite determinate current
    // facts or fabricate a future external receipt. Same-info control ties.
    c.predictions={"SUCCESS",classification(h.last),now.prediction,now.prediction};
    c.reason=now.reason+"; prior receipt history cannot override current prerequisites or verify a future source";
    return c;
}
void record_outcome(IndividualSession& s,Op op,const std::string& phrase,const Receipt& receipt){
    // Trusted native caller invokes once after actual execute. Do not
    // create an effect/learning summary, infer a phrase, or record a
    // prospective prediction as an outcome.
    if(!valid_op(op)||receipt.operation!=op_name(op)||!receipt_status(receipt.status)||s.pending||!detail::valid_memory(s))return;
    auto next=s;auto& h=next.autobiography.functions[index(op)];
    if(h.attempts<counter_limit){
        ++h.attempts;
        if(receipt.status=="accepted")++h.successes;
        else if(receipt.status=="rejected")++h.rejected;
        else ++h.unresolved;
    }
    h.last=receipt.status;
    if(!phrase.empty()){
        auto binding=std::find_if(next.bindings.begin(),next.bindings.end(),[&](const Binding& b){return b.phrase==phrase&&b.op==op;});
        if(binding!=next.bindings.end()){
            use_binding(next,*binding);
            if(binding->uses<counter_limit){
                ++binding->uses;
                if(receipt.status=="accepted")++binding->successes;
                else ++binding->unresolved;
            }
        }
    }
    // Logical counters saturate together with their conservation sums.
    // The last actual status remains current. If bounded memory is full,
    // oldest non-active learning summaries may drop, never the operation.
    detail::trim_autobiography(next,0);
    if(next.autobiography.logical_bytes()+3*sizeof(unsigned)*next.bindings.size()>self_limit||
       next.logical_bytes()>PRIVATE_LIMIT)return;
    s=std::move(next);
}
} // namespace fm17
