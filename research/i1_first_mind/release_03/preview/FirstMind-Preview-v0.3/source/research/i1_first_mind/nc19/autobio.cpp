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
bool valid_text(std::string_view,std::size_t,bool,bool) noexcept;
bool valid_binding_phrase(std::string_view) noexcept;
bool valid_goal_token(std::string_view) noexcept;
}
namespace {
constexpr std::size_t summary_limit=32, self_limit=8*1024;
constexpr unsigned count_limit=65535;
std::size_t self_bytes(const IndividualSession& s) {
    return s.autobiography.logical_bytes()+s.bindings.size()*3*sizeof(unsigned);
}
bool active_request(const IndividualSession& s,const LearningSummary& x) {
    return !s.curiosity.pending_id.empty()&&x.action=="REQUEST_TEACHING"&&
           x.response=="pending"&&x.question_id==s.curiosity.pending_id;
}
void drop_new(Autobiography& a) noexcept {
    if(a.serial<std::numeric_limits<unsigned>::max()){++a.serial;++a.dropped;}
}
void erase_summary(Autobiography& a,std::vector<LearningSummary>::iterator it) {
    a.summaries.erase(it);++a.dropped;
}
bool op_label(const std::string& value) {
    Op op=Op::STATUS;return parse_op(value,op);
}
bool actual_status(const std::string& status) {
    return status=="accepted"||status=="unknown"||status=="abstained"||
           status=="failed"||status=="rejected";
}
bool actual_response(const std::string& response) {
    return response=="answer"||response=="decline"||response=="cancel"||response=="expired";
}
bool valid_question_id(const IndividualSession& s,const std::string& id) {
    const auto prefix=s.identity+":";
    if(id.size()>80||id.rfind(prefix,0)!=0)return false;
    const auto end=id.find(':',prefix.size());
    if(end==std::string::npos||end+1>=id.size())return false;
    const auto suffix=std::string_view(id).substr(end+1);
    if(suffix.empty()||suffix.size()>2||suffix.front()<'1'||suffix.front()>'9')return false;
    unsigned serial=0;
    for(char digit:suffix){
        if(digit<'0'||digit>'9')return false;
        serial=serial*10+static_cast<unsigned>(digit-'0');
    }
    const unsigned cap=s.curiosity.renewable?16u:4u;
    if(serial>cap||serial>s.curiosity.spent)return false;
    // Prior valid epochs may appear in historical summaries, never as
    // current reply authority; respond still checks only exact pending ID.
    return detail::valid_goal_token(std::string_view(id).substr(prefix.size(),end-prefix.size()));
}
bool accepted_action(const std::string& action) {
    return action=="REQUEST_TEACHING"||action=="DEFER"||
           action=="RETAIN_UNKNOWN"||action=="STOP";
}
}
std::size_t Autobiography::logical_bytes() const {
    std::size_t bytes=sizeof(*this);
    for(const auto& f:functions)bytes+=f.last.size()+1;
    for(const auto& x:summaries) {
        bytes+=sizeof(LearningSummary);
        for(const auto* text:{&x.phrase,&x.question_id,&x.action,&x.response,&x.old_op,&x.new_op,&x.reason})
            bytes+=text->size()+1;
    }
    return bytes;
}
namespace detail {
void trim_autobiography(IndividualSession& s,std::size_t reserve) {
    auto& a=s.autobiography;
    while(a.summaries.size()>summary_limit||self_bytes(s)>self_limit||
          s.logical_bytes()>PRIVATE_LIMIT||reserve>PRIVATE_LIMIT-s.logical_bytes()) {
        const auto oldest=std::find_if(a.summaries.begin(),a.summaries.end(),
            [&](const LearningSummary& x){return !active_request(s,x);});
        if(oldest==a.summaries.end())break;
        erase_summary(a,oldest);
    }
}
bool valid_autobiography(const IndividualSession& s) {
    const auto& a=s.autobiography;
    if(a.summaries.size()>summary_limit||self_bytes(s)>self_limit||
       static_cast<std::uint64_t>(a.dropped)+a.summaries.size()!=a.serial)return false;
    for(const auto& b:s.bindings) {
        if(b.uses>count_limit||static_cast<std::uint64_t>(b.successes)+b.unresolved!=b.uses)return false;
    }
    for(const auto& f:a.functions){
        if(f.attempts>count_limit||
           static_cast<std::uint64_t>(f.successes)+f.unresolved+f.rejected!=f.attempts||
           (f.attempts==0?!f.last.empty():!actual_status(f.last)))return false;
    }
    unsigned previous=0,pending=0;
    std::set<std::string> questions;
    for(const auto& x:a.summaries) {
        if(x.serial<=previous||x.serial>a.serial||
           !valid_binding_phrase(x.phrase)||!valid_text(x.reason,512,false,false))return false;
        previous=x.serial;
        if(x.action=="CORRECTION") {
            if(x.cost||!x.question_id.empty()||x.response!="corrected"||
               !op_label(x.old_op)||!op_label(x.new_op)||x.old_op==x.new_op)return false;
        }else if(x.action=="REQUEST_TEACHING") {
            if(x.cost!=1||!valid_question_id(s,x.question_id)||!questions.insert(x.question_id).second||
               !x.old_op.empty())return false;
            if(x.response=="pending") {
                ++pending;
                if(x.question_id!=s.curiosity.pending_id||x.phrase!=s.curiosity.pending_phrase)return false;
            }else if(!actual_response(x.response))return false;
            if(x.response=="answer") {
                if(!op_label(x.new_op))return false;
            }else if(!x.new_op.empty())return false;
        }else if(accepted_action(x.action)) {
            if(x.cost||!x.response.empty()||!x.old_op.empty()||!x.new_op.empty())return false;
            if(!x.question_id.empty()&&(x.action!="DEFER"||!valid_question_id(s,x.question_id)))return false;
        }else return false;
    }
    // The actual pending request may have been dropped under a tighter
    // private cap; no retained summary is allowed to authorize a reply.
    return pending<=1;
}
}
namespace {
void append(IndividualSession& s,LearningSummary entry) {
    auto& a=s.autobiography;
    if(a.serial==std::numeric_limits<unsigned>::max())return;
    entry.serial=a.serial+1;
    try {a.summaries.push_back(std::move(entry));}
    catch(const std::exception&){drop_new(a);return;}
    ++a.serial;
    detail::trim_autobiography(s,0);
    // If the only protected active request itself cannot fit, drop that
    // optional summary rather than block the actual admitted question.
    if(a.summaries.size()>summary_limit||self_bytes(s)>self_limit||s.logical_bytes()>PRIVATE_LIMIT) {
        const auto newest=std::find_if(a.summaries.begin(),a.summaries.end(),
                                     [&](const LearningSummary& x){return x.serial==a.serial;});
        if(newest!=a.summaries.end())erase_summary(a,newest);
    }
}
std::string summarize(const LearningSummary& x) {
    std::string text="learning_serial="+std::to_string(x.serial)+"; phrase="+x.phrase+
                     "; action="+x.action+"; cost="+std::to_string(x.cost);
    if(!x.question_id.empty())text+="; question_id="+x.question_id;
    if(!x.response.empty())text+="; response="+x.response;
    if(!x.old_op.empty())text+="; old_op="+x.old_op;
    if(!x.new_op.empty())text+="; new_op="+x.new_op;
    return text;
}
}
void record_learning(IndividualSession& s,const LearningDecision& d) {
    if(!detail::valid_binding_phrase(d.phrase)||!accepted_action(d.action)||!d.seen||
       d.budget_after!=s.curiosity.remaining)return;
    const auto n=std::find_if(s.curiosity.needs.begin(),s.curiosity.needs.end(),
                            [&](const UnknownNeed& x){return x.phrase==d.phrase;});
    const bool request=d.action=="REQUEST_TEACHING";
    if(n==s.curiosity.needs.end()||n->seen!=d.seen||
       (!request&&n->last_seen!=s.curiosity.observation))return;
    // A real paid pending request may reconsider an older admitted need;
    // the exact budget/ID/state below still proves request custody. All
    // non-request observation summaries require the actual latest event.
    if(request) {
        if(d.budget_before!=d.budget_after+1||d.question_id.empty()||
           d.question_id!=s.curiosity.pending_id||d.phrase!=s.curiosity.pending_phrase||
           n->state!="pending")return;
    }else {
        if(d.budget_before!=d.budget_after)return;
        if(!d.question_id.empty()&&(d.action!="DEFER"||d.question_id!=s.curiosity.pending_id))return;
    }
    try {
        LearningSummary x;
        x.phrase=d.phrase;x.action=d.action;x.question_id=d.question_id;
        x.cost=request?1u:0u;
        if(request)x.response="pending";
        x.reason=(d.reason.rfind("reconsider retained",0)==0?"retained seen=":"observed seen=")+std::to_string(d.seen)+"; "+d.reason;
        if(!detail::valid_text(x.reason,512,false,false))x.reason="accepted observed learning decision";
        append(s,std::move(x));
    }catch(const std::exception&){drop_new(s.autobiography);}
}
void record_response(IndividualSession& s,const std::string& id,const std::string& response,const std::string& op) {
    if(id.empty()||id!=s.curiosity.pending_id||!actual_response(response))return;
    const auto& phrase=s.curiosity.pending_phrase;
    if(response=="answer") {
        Op learned=Op::STATUS;
        if(!lookup(s,phrase,learned)||op_name(learned)!=op)return;
    }else {
        if(!op.empty())return;
        const std::string state=response=="decline"?"declined":response=="cancel"?"cancelled":"expired";
        const auto n=std::find_if(s.curiosity.needs.begin(),s.curiosity.needs.end(),
                                [&](const UnknownNeed& x){return x.phrase==phrase;});
        if(n==s.curiosity.needs.end()||n->state!=state)return;
    }
    auto& a=s.autobiography;
    const auto request=std::find_if(a.summaries.begin(),a.summaries.end(),[&](const LearningSummary& x){
        return x.action=="REQUEST_TEACHING"&&x.question_id==id&&x.phrase==phrase&&x.response=="pending";
    });
    if(request==a.summaries.end())return; // optional history was dropped; do not reconstruct it
    try {
        auto updated=*request;
        updated.response=response;updated.new_op=op;
        *request=std::move(updated);
    }catch(const std::exception&){erase_summary(a,request);return;}
    // Actual reply updates the original correlated request only; cost and
    // serial stay intact. No second response event or functional effect.
    detail::trim_autobiography(s,0);
}
void expire_learning_question(IndividualSession& s,const std::string& id) {
    record_response(s,id,"expired","");
}
void record_correction(IndividualSession& s,const std::string& phrase,Op old_op,Op new_op) {
    Op current=Op::STATUS;
    if(old_op==new_op||!lookup(s,phrase,current)||current!=new_op)return;
    try {
        LearningSummary x;
        x.phrase=phrase;x.action="CORRECTION";x.response="corrected";
        x.old_op=op_name(old_op);x.new_op=op_name(new_op);
        if(!op_label(x.old_op)||!op_label(x.new_op))return;
        x.reason="explicit replacement of the exact private mapping";
        append(s,std::move(x));
    }catch(const std::exception&){drop_new(s.autobiography);}
}
std::string recall_learning(const IndividualSession& s) {
    const auto& history=s.autobiography.summaries;
    if(history.empty())return {};
    std::string text=summarize(history.back());
    const auto answered=std::find_if(history.rbegin(),history.rend(),[](const LearningSummary& x){
        return x.action=="REQUEST_TEACHING"&&x.response=="answer";
    });
    if(answered!=history.rend()&&answered->serial!=history.back().serial)
        text+="; most recent retained answered request: "+summarize(*answered);
    return text;
}
std::string explain_learning(const IndividualSession& s) {
    if(s.autobiography.summaries.empty())return {};
    const auto& x=s.autobiography.summaries.back();
    return recall_learning(s)+"; latest retained summary reason="+x.reason;
}
} // namespace fm17
