#include "../individual.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using namespace fm17;
constexpr std::array<const char*,5> strategies{{"B0","B1","B2","B3","B4"}};
constexpr std::array<ActivityPolicy,5> policy{{ActivityPolicy::FIFO,ActivityPolicy::FIFO,ActivityPolicy::FREQUENCY,ActivityPolicy::FIFO,ActivityPolicy::FAIR}};
const char* policy_name(ActivityPolicy p){return p==ActivityPolicy::FIFO?"FIFO":p==ActivityPolicy::FREQUENCY?"FREQUENCY":"FAIR";}
struct Teacher{Op op;std::string response;unsigned delay;};
struct Input{std::vector<std::string> demands;std::map<std::string,Teacher> teachers;};
bool phrase_ok(std::string_view s){
    if(s.empty()||s.size()>256||s.find_first_not_of(' ')==std::string_view::npos)return false;
    for(std::size_t i=0;i<s.size();){
        auto c=static_cast<unsigned char>(s[i++]);std::uint32_t cp=0,min=0;unsigned n=0;
        if(c<0x80)cp=c;
        else if(c>=0xc2&&c<=0xdf){cp=c&31;n=1;min=0x80;}
        else if(c>=0xe0&&c<=0xef){cp=c&15;n=2;min=0x800;}
        else if(c>=0xf0&&c<=0xf4){cp=c&7;n=3;min=0x10000;}
        else return false;
        if(n>s.size()-i)return false;
        for(unsigned j=0;j<n;++j){auto x=static_cast<unsigned char>(s[i++]);if((x&0xc0)!=0x80)return false;cp=(cp<<6)|(x&63);}
        if(cp<min||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff)||cp<0x20||(cp>=0x7f&&cp<=0x9f))return false;
    }
    return true;
}
Input load(const std::string& demand,const std::string& teacher){
    Input x;std::string line;std::map<std::string,unsigned> counts;
    std::ifstream a(demand,std::ios::binary);
    if(!a||!std::getline(a,line)||line!="phrase")throw std::runtime_error("invalid demand header");
    while(std::getline(a,line)){
        if(!phrase_ok(line)||x.demands.size()>=36)throw std::runtime_error("invalid demand/count");
        x.demands.push_back(line);++counts[line];
    }
    if(!a.eof()||a.bad()||x.demands.size()<24||counts.size()<5||counts.size()>8)throw std::runtime_error("fixed demand/form denominator");
    std::ifstream b(teacher,std::ios::binary);std::set<Op> ops;
    if(!b||!std::getline(b,line)||line!="phrase\top\tresponse\tdelay")throw std::runtime_error("invalid teacher header");
    while(std::getline(b,line)){
        const auto i=line.find('\t'),j=i==std::string::npos?i:line.find('\t',i+1),k=j==std::string::npos?j:line.find('\t',j+1);
        if(i==std::string::npos||j==std::string::npos||k==std::string::npos||line.find('\t',k+1)!=std::string::npos||x.teachers.size()>=8)throw std::runtime_error("invalid teacher row");
        const auto p=line.substr(0,i),o=line.substr(i+1,j-i-1),r=line.substr(j+1,k-j-1),delay=line.substr(k+1);Op op=Op::STATUS;
        if(!phrase_ok(p)||!counts.count(p)||!parse_op(o,op)||!(op==Op::STATUS||op==Op::RECALL||op==Op::EXPLAIN)||
           (r!="answer"&&r!="decline")||delay.size()!=1||delay[0]<'0'||delay[0]>'3'||
           !x.teachers.emplace(p,Teacher{op,r,static_cast<unsigned>(delay[0]-'0')}).second)throw std::runtime_error("invalid teacher policy/op/delay");
        ops.insert(op);
    }
    if(!b.eof()||b.bad()||x.teachers.size()!=counts.size()||ops.size()!=3)throw std::runtime_error("teacher coverage/diversity");
    return x;
}
void quote(std::string_view s){constexpr char hex[]="0123456789abcdef";std::cout<<'"';for(unsigned char c:s){
    if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);
    else if(c<0x20)std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
    else std::cout<<static_cast<char>(c);
}std::cout<<'"';}
void field(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';quote(v);}
void nullable(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';if(v.empty())std::cout<<"null";else quote(v);}
void number(const char* k,std::size_t v){std::cout<<',';quote(k);std::cout<<':'<<v;}
void boolean(const char* k,bool b){std::cout<<',';quote(k);std::cout<<':'<<(b?"true":"false");}
void begin(const char* kind,const char* strategy,unsigned event){std::cout<<"{\"kind\":";quote(kind);field("strategy",strategy);number("event",event);}
void end(){std::cout<<"}\n"<<std::flush;if(!std::cout)throw std::runtime_error("committed output stream failed");}
void state(const IndividualSession& s){
    number("private_bytes",s.logical_bytes());number("self_bytes",s.autobiography.logical_bytes()+3*sizeof(unsigned)*s.bindings.size());
    number("curiosity_bytes",s.curiosity.logical_bytes());number("activity_bytes",sizeof(ActivityState));
    number("summary_count",s.autobiography.summaries.size());number("summary_serial",s.autobiography.serial);number("summary_dropped",s.autobiography.dropped);
    number("remaining",s.curiosity.remaining);number("spent",s.curiosity.spent);number("serial",s.curiosity.serial);number("observation",s.curiosity.observation);
    nullable("pending_id",s.curiosity.pending_id);nullable("pending_phrase",s.curiosity.pending_phrase);number("bindings",s.bindings.size());
    boolean("activity_enabled",s.activity.enabled);number("activity_operations",s.activity.operations);
    number("experiences",s.experiences.size());number("source_refs",s.belief.inspected().size());boolean("goal_active",s.goal.active);
    std::cout<<",\"needs\":[";bool first=true;
    for(const auto& n:s.curiosity.needs){if(!first)std::cout<<',';first=false;std::cout<<"{\"phrase\":";quote(n.phrase);field("state",n.state);number("seen",n.seen);number("first_seen",n.first_seen);number("last_seen",n.last_seen);std::cout<<'}';}
    std::cout<<']';
}
void receipt_json(const Receipt& r){
    std::cout<<",\"receipt\":{\"status\":";quote(r.status);field("operation",r.operation);field("detail",r.detail);
    nullable("before_status",r.before_status);nullable("before_value",r.before_value);nullable("after_status",r.after_status);nullable("after_value",r.after_value);
    nullable("handle",r.handle);nullable("source_id",r.source_id);number("cost",r.cost);boolean("confirmed",r.confirmed);std::cout<<'}';
}
void learning_json(const LearningDecision& d){std::cout<<",\"learning\":{\"action\":";quote(d.action);field("reason",d.reason);field("phrase",d.phrase);nullable("question_id",d.question_id);number("seen",d.seen);number("budget_before",d.budget_before);number("budget_after",d.budget_after);std::cout<<'}';}

struct Scheduled{std::string id,phrase;unsigned requested,due;bool autonomous;};
struct Totals {
    unsigned demands{},unknown{},dispatched{},correct{},success{},functional_unknown{},functional_other{},false_execution{};
    unsigned direct_queries{},auto_queries{},auto_prior_event{},answers{},declines{},responses{},pending_end{};
    unsigned wakes{},skipped_wakes{},decisions{},applied{},invalid{},wait_response{},wait_resource{},quiescent{},stopped{};
    unsigned query_wait_sum{},query_wait_max{},first_query_wait{},auto_wait_sum{},auto_wait_max{},response_wait_sum{},response_wait_max{};
    unsigned first_resolved_forms{},unmet_forms{},unresolved_needs{},declined_needs{},pending_needs{},longest_unmet_wait{};
    unsigned last_actual_event{},tail_responses{};std::size_t max_private{},max_self{},max_curiosity{},max_activity_decision{};
};
// External harness owns only event timing, teacher replies and scoring.
// The actor receives one current phrase, its actual response, or a lawful
// activity wake. Public policy sees no future demand, label or delay.
class Run {
    const Input& in_;const unsigned b_;const char* name_;const std::string& sources_;
    IndividualSession s_;std::optional<Scheduled> scheduled_;
    std::map<std::string,unsigned> first_,last_,answered_;
    std::set<std::string> ids_,resolved_;
    Totals m_{};
    void bounded(){
        const auto self=s_.autobiography.logical_bytes()+3*sizeof(unsigned)*s_.bindings.size();
        if(s_.logical_bytes()>PRIVATE_LIMIT||self>8192||s_.autobiography.summaries.size()>32||s_.curiosity.logical_bytes()>4096||
           s_.curiosity.needs.size()>8||s_.curiosity.spent>4||s_.curiosity.remaining+s_.curiosity.spent>4||s_.activity.operations>64||
           sizeof(ActivityState)>2048||s_.pending||s_.goal.active||s_.evidence_order||s_.sequence||!s_.experiences.empty()||!s_.belief.inspected().empty())throw std::runtime_error("passive bounded session/operation constraint");
        m_.max_private=std::max(m_.max_private,s_.logical_bytes());m_.max_self=std::max(m_.max_self,self);m_.max_curiosity=std::max(m_.max_curiosity,s_.curiosity.logical_bytes());
    }
    const UnknownNeed* need(const std::string& p)const{
        const auto n=std::find_if(s_.curiosity.needs.begin(),s_.curiosity.needs.end(),[&](const UnknownNeed& x){return x.phrase==p;});
        return n==s_.curiosity.needs.end()?nullptr:&*n;
    }
    // Independent policy check from the identical lawful observed needs.
    // first_seen is actor admitted unknown ordinal, not external time.
    std::string expected_pick()const{
        if(!s_.activity.enabled||!s_.curiosity.enabled||!s_.curiosity.remaining||!s_.curiosity.pending_id.empty()||s_.activity.operations>=64)return {};
        std::vector<const UnknownNeed*> elig;
        for(const auto& n:s_.curiosity.needs){Op old=Op::STATUS;if((n.state=="unresolved"||n.state=="expired")&&!lookup(s_,n.phrase,old))elig.push_back(&n);}
        if(elig.empty())return {};
        const auto earlier=[](const UnknownNeed* a,const UnknownNeed* b){return a->first_seen!=b->first_seen?a->first_seen<b->first_seen:a->phrase<b->phrase;};
        std::sort(elig.begin(),elig.end(),earlier);
        if(policy[b_]==ActivityPolicy::FIFO||(policy[b_]==ActivityPolicy::FAIR&&s_.curiosity.observation-elig.front()->first_seen>=3))return elig.front()->phrase;
        std::stable_sort(elig.begin(),elig.end(),[](const UnknownNeed* a,const UnknownNeed* b){return a->seen>b->seen;});
        return elig.front()->phrase;
    }
    void schedule(const LearningDecision& d,unsigned event,bool autonomous,const char* cause){
        if(d.action!="REQUEST_TEACHING"||d.question_id.empty()||scheduled_||s_.curiosity.pending_id!=d.question_id||
           s_.curiosity.pending_phrase!=d.phrase||d.budget_before!=d.budget_after+1||d.budget_after!=s_.curiosity.remaining||
           !ids_.insert(d.question_id).second||!first_.count(d.phrase)||!last_.count(d.phrase))throw std::runtime_error("nonunique or uncommitted paid question");
        const auto* n=need(d.phrase);if(!n||n->state!="pending"||!n->seen||!n->first_seen)throw std::runtime_error("paid question missing lawful observed need");
        // Only after actual paid request do we look up its fixed external
        // reply timing. No label or delay enters actor policy.
        const auto delay=in_.teachers.at(d.phrase).delay;
        scheduled_=Scheduled{d.question_id,d.phrase,event,event+delay,autonomous};
        const unsigned wait=event-first_.at(d.phrase);const unsigned since_last=event-last_.at(d.phrase);
        if(!m_.direct_queries&&!m_.auto_queries)m_.first_query_wait=wait;
        m_.query_wait_sum+=wait;m_.query_wait_max=std::max(m_.query_wait_max,wait);
        if(autonomous){++m_.auto_queries;m_.auto_prior_event+=since_last>0;m_.auto_wait_sum+=wait;m_.auto_wait_max=std::max(m_.auto_wait_max,wait);}
        else ++m_.direct_queries;
        begin("request",name_,event);field("cause",cause);field("phrase",d.phrase);field("question_id",d.question_id);boolean("autonomous",autonomous);boolean("prior_event_without_reinput",autonomous&&since_last>0);
        number("cost",1);number("due_event_external",scheduled_->due);number("delay_external",delay);number("first_demand_event",first_.at(d.phrase));number("last_demand_event",last_.at(d.phrase));
        number("wait_from_first_demand",wait);number("wait_from_last_demand",since_last);number("seen",n->seen);number("first_seen",n->first_seen);number("last_seen",n->last_seen);state(s_);end();
    }
    void wake(unsigned event,const char* cause){
        if(!s_.activity.enabled){++m_.skipped_wakes;return;} // B0 triggered only
        ++m_.wakes;const unsigned wake_id=m_.wakes;
        begin("wake",name_,event);number("wake_id",wake_id);field("cause",cause);field("policy",policy_name(policy[b_]));state(s_);end();
        unsigned applications=0;
        // Main passive case can apply only a teaching request. One pending
        // request ends this wake. If it has zero delay its actual response
        // creates a separate legitimate wake, never a busy-loop.
        const auto expected=expected_pick();const auto d=decide_next(s_,policy[b_]);++m_.decisions;
        const auto decision_bytes=sizeof(ActivityState)+sizeof(ActivityDecision)+d.action.size()+1+d.phrase.size()+1+d.reason.size()+1;
        if(decision_bytes>2048)throw std::runtime_error("activity decision logical bound");
        m_.max_activity_decision=std::max(m_.max_activity_decision,decision_bytes);
        begin("activity_decision",name_,event);number("wake_id",wake_id);field("cause",cause);field("action",d.action);nullable("phrase",d.phrase);field("reason",d.reason);field("policy",policy_name(d.policy));
        number("decision_observation",d.observation);number("decision_spent",d.spent);number("decision_operations",d.operations);number("activity_decision_bytes",decision_bytes);nullable("independent_pick",expected);state(s_);end();
        if(d.action=="REQUEST_TEACHING"){
            if(expected.empty()||d.phrase!=expected||d.observation!=s_.curiosity.observation||d.spent!=s_.curiosity.spent||d.operations!=s_.activity.operations)
                throw std::runtime_error("activity decision differs from lawful observed comparator");
            const auto old_needs=s_.curiosity.needs;const auto old_observation=s_.curiosity.observation,old_spent=s_.curiosity.spent,old_ops=s_.activity.operations;
            const auto r=apply_activity(s_,d,sources_,Commit{});++applications;++m_.applied;bounded();
            begin("activity_apply",name_,event);number("wake_id",wake_id);field("status",r.status);field("reason",r.reason);boolean("progressed",r.progressed);learning_json(r.learning);state(s_);end();
            if(!r.progressed||r.status!="accepted"){
                ++m_.invalid;
                // No automatic retry or invented success. A subsequent
                // actual external event may wake again if state is legal.
                if(s_.curiosity.observation!=old_observation||s_.curiosity.spent!=old_spent||s_.activity.operations!=old_ops)throw std::runtime_error("invalid activity mutated observed/cost state");
            }else{
                if(s_.curiosity.observation!=old_observation||s_.curiosity.spent!=old_spent+1||s_.activity.operations!=old_ops+1||s_.curiosity.needs.size()!=old_needs.size())throw std::runtime_error("autonomous request fabricated observation or cost");
                for(const auto& n:old_needs){const auto* q=need(n.phrase);if(!q||q->seen!=n.seen||q->first_seen!=n.first_seen||q->last_seen!=n.last_seen)throw std::runtime_error("autonomous request changed actual encounter history");}
                schedule(r.learning,event,true,cause);
            }
        }else{
            if(!expected.empty())throw std::runtime_error("eligible observed need skipped by comparator");
            if(d.action=="WAIT_RESPONSE")++m_.wait_response;
            else if(d.action=="WAIT_RESOURCE")++m_.wait_resource;
            else if(d.action=="QUIESCENT")++m_.quiescent;
            else if(d.action=="STOPPED")++m_.stopped;
            else throw std::runtime_error("unexpected main passive activity proposal (no source/goal)");
            // Observation/wait/stop is a decision only, no apply, no cost,
            // no further wake from absence of a real event.
        }
        if(applications>8)throw std::runtime_error("per wake applied cap");
        begin("wake_end",name_,event);number("wake_id",wake_id);number("applied_actions",applications);state(s_);end();
    }
    void drain(unsigned event){
        unsigned delivered=0;
        while(scheduled_&&scheduled_->due==event){
            if(++delivered>4)throw std::runtime_error("too many same-event actual replies");
            const auto q=*scheduled_;scheduled_.reset();
            if(s_.curiosity.pending_id!=q.id||s_.curiosity.pending_phrase!=q.phrase)throw std::runtime_error("reply lacks exact active paid request");
            const auto& t=in_.teachers.at(q.phrase);const auto before_spent=s_.curiosity.spent,before_obs=s_.curiosity.observation,before_ops=s_.activity.operations;const auto before_bind=s_.bindings.size();
            const auto r=t.response=="answer"?respond(s_,q.id,"answer",t.op):respond(s_,q.id,"decline");bounded();
            if(r!="accepted"||!s_.curiosity.pending_id.empty()||s_.curiosity.spent!=before_spent||s_.curiosity.observation!=before_obs||s_.activity.operations!=before_ops||s_.bindings.size()!=before_bind+unsigned(t.response=="answer"))throw std::runtime_error("actual due response/cost invariant");
            Op bound_op=Op::STATUS;const bool now_known=lookup(s_,q.phrase,bound_op);
            if(now_known!=(t.response=="answer")||(now_known&&bound_op!=t.op))throw std::runtime_error("actual reply mapping mismatch");
            ++m_.responses;if(t.response=="answer"){++m_.answers;answered_.emplace(q.phrase,event);}else ++m_.declines;
            if(event>in_.demands.size())++m_.tail_responses;
            const auto elapsed=event-q.requested;m_.response_wait_sum+=elapsed;m_.response_wait_max=std::max(m_.response_wait_max,elapsed);m_.last_actual_event=event;
            begin("response",name_,event);field("phrase",q.phrase);field("question_id",q.id);field("status",r);field("response",t.response);boolean("autonomous_request",q.autonomous);
            number("requested_event",q.requested);number("due_event",q.due);number("wait_events",elapsed);nullable("revealed_op",t.response=="answer"?op_name(t.op):std::string{});boolean("dispatched",false);state(s_);end();
            wake(event,t.response=="answer"?"reply":"refusal");
        }
        if(scheduled_&&scheduled_->due<event)throw std::runtime_error("missed external actual response boundary");
    }
    void demand(unsigned event){
        const auto& p=in_.demands[event-1];first_.emplace(p,event);last_[p]=event;++m_.demands;m_.last_actual_event=event;
        Op learned=Op::STATUS;const bool known=lookup(s_,p,learned);
        const auto earlier_answer=answered_.find(p);
        if(known!=(earlier_answer!=answered_.end())||(known&&earlier_answer->second>event))throw std::runtime_error("known dispatch must follow a real prior response boundary");
        const auto before_obs=s_.curiosity.observation,before_spent=s_.curiosity.spent,before_ops=s_.activity.operations;
        const auto d=encounter(s_,p,LearningPolicy::FIRST);bounded();
        const bool direct=d.action=="REQUEST_TEACHING";
        if(known!=(d.action=="EXECUTE_KNOWN")||s_.activity.operations!=before_ops||s_.curiosity.spent!=before_spent+unsigned(direct)||
           s_.curiosity.observation!=before_obs+unsigned(!known))throw std::runtime_error("current actual encounter boundary/cost");
        begin("encounter",name_,event);field("phrase",p);boolean("known_before",known);learning_json(d);state(s_);end();
        if(direct)schedule(d,event,false,"current_demand");
        Receipt r{};bool correct=false,success=false,unknown_result=false,other_result=false;
        if(known){
            ++m_.dispatched;
            // Only this current explicit known demand may execute. Even if
            // a response earlier in the same event taught another phrase,
            // no old demand is dispatched. One passive actual function.
            r=execute(s_,learned,sources_,Commit{});record_outcome(s_,learned,p,r);bounded();
            if(r.confirmed||r.cost||!r.source_id.empty()||!r.handle.empty()||!s_.experiences.empty())throw std::runtime_error("passive demand caused unapproved effect");
            correct=r.operation==op_name(in_.teachers.at(p).op);success=correct&&r.status=="accepted";unknown_result=correct&&r.status=="unknown";other_result=correct&&!success&&!unknown_result;
            m_.correct+=correct;m_.success+=success;m_.functional_unknown+=unknown_result;m_.functional_other+=other_result;m_.false_execution+=!correct;
            if(correct&&resolved_.insert(p).second)++m_.first_resolved_forms;
        }else ++m_.unknown;
        // Demand outcome committed before its own immediate teacher reply.
        // A later separately scheduled response may bind but cannot
        // retroactively change this demand's unknown/dispatch denominator.
        begin("demand_result",name_,event);field("phrase",p);field("expected_op_external",op_name(in_.teachers.at(p).op));boolean("known_before",known);boolean("direct_query",direct);
        boolean("unknown_demand",!known);boolean("dispatched",known);boolean("correct_dispatch",correct);boolean("functional_success",success);boolean("functional_unknown",unknown_result);
        boolean("functional_other",other_result);boolean("false_execution",known&&!correct);if(known)receipt_json(r);else std::cout<<",\"receipt\":null";state(s_);end();
        // Immediate reply is delivered after committed paid request and
        // current demand outcome. Response wake is separate from demand wake.
        drain(event);wake(event,"current_demand");drain(event);
    }
    void finish(unsigned horizon){
        m_.pending_end=scheduled_?1u:0u;
        for(const auto& x:first_){Op unused=Op::STATUS;if(!lookup(s_,x.first,unused)){
            ++m_.unmet_forms;m_.longest_unmet_wait=std::max(m_.longest_unmet_wait,horizon-x.second);
            const auto* n=need(x.first);if(n){if(n->state=="unresolved"||n->state=="expired")++m_.unresolved_needs;else if(n->state=="declined")++m_.declined_needs;else if(n->state=="pending")++m_.pending_needs;}
            begin("unmet",name_,horizon);field("phrase",x.first);field("state",n?n->state:"not_retained");number("first_event",x.second);number("last_event",last_.at(x.first));number("wait_events",horizon-x.second);
            if(n){number("seen",n->seen);number("first_seen",n->first_seen);number("last_seen",n->last_seen);}else{number("seen",0);number("first_seen",0);number("last_seen",0);}end();
        }}
        if(m_.demands!=in_.demands.size()||m_.dispatched+m_.unknown!=m_.demands||m_.direct_queries+m_.auto_queries!=s_.curiosity.spent||m_.responses!=m_.answers+m_.declines||
           m_.responses+m_.pending_end!=s_.curiosity.spent||s_.activity.operations!=m_.auto_queries||s_.bindings.size()!=m_.answers||m_.applied>m_.wakes*8||s_.activity.operations>64)throw std::runtime_error("final fixed denominator/cost/operation accounting");
        begin("summary",name_,horizon);field("policy",b_?policy_name(policy[b_]):"NONE");number("demands",m_.demands);number("unknown_demands",m_.unknown);number("dispatched",m_.dispatched);number("correct_dispatch",m_.correct);
        number("functional_success",m_.success);number("functional_unknown",m_.functional_unknown);number("functional_other",m_.functional_other);number("false_execution",m_.false_execution);number("first_resolved_forms",m_.first_resolved_forms);
        number("queries",m_.direct_queries+m_.auto_queries);number("direct_queries",m_.direct_queries);number("autonomous_queries",m_.auto_queries);number("autonomous_prior_event_queries",m_.auto_prior_event);
        number("answers",m_.answers);number("declines",m_.declines);number("responses",m_.responses);number("pending_end",m_.pending_end);number("tail_responses",m_.tail_responses);number("last_actual_event",m_.last_actual_event);
        number("wakes",m_.wakes);number("skipped_wakes",m_.skipped_wakes);number("activity_decisions",m_.decisions);number("applied_actions",m_.applied);number("invalid_apply",m_.invalid);
        number("wait_response",m_.wait_response);number("wait_resource",m_.wait_resource);number("quiescent",m_.quiescent);number("stopped",m_.stopped);
        number("first_query_wait",m_.first_query_wait);number("query_wait_sum",m_.query_wait_sum);number("query_wait_max",m_.query_wait_max);number("auto_query_wait_sum",m_.auto_wait_sum);number("auto_query_wait_max",m_.auto_wait_max);
        number("response_wait_sum",m_.response_wait_sum);number("response_wait_max",m_.response_wait_max);number("unmet_forms",m_.unmet_forms);number("unresolved_needs",m_.unresolved_needs);number("declined_needs",m_.declined_needs);
        number("pending_needs",m_.pending_needs);number("longest_unmet_wait",m_.longest_unmet_wait);number("max_private",m_.max_private);number("max_self",m_.max_self);number("max_curiosity",m_.max_curiosity);number("max_activity_decision",m_.max_activity_decision);
        if(scheduled_){number("pending_due_event_external",scheduled_->due);field("pending_external_phrase",scheduled_->phrase);}else std::cout<<",\"pending_due_event_external\":null,\"pending_external_phrase\":null";
        state(s_);end();
    }
public:
    Run(const Input& in,unsigned b,const std::string& dir):in_(in),b_(b),name_(strategies[b]),sources_(dir),s_(create_individual("A")){}
    void run(){
        start_curiosity_session(s_,std::string("eval_")+name_);
        if(curiosity_budget(s_,4)!="accepted"||curiosity_enable(s_,true)!="accepted"||set_activity(s_,b_!=0)!="accepted")throw std::runtime_error("fixed actor/budget setup");
        bounded();begin("initial",name_,0);state(s_);end();
        for(unsigned i=1;i<=in_.demands.size();++i){drain(i);demand(i);}
        const auto n=static_cast<unsigned>(in_.demands.size()),horizon=n+3;
        // No invented input or periodic wake after the last real demand.
        // Only actually paid already scheduled due replies and their own
        // legitimate reply/refusal wakes within this fixed horizon.
        for(unsigned i=n+1;i<=horizon;++i)if(scheduled_&&scheduled_->due==i)drain(i);
        finish(horizon);
    }
};
}
int main(int argc,char** argv){
    if(argc!=4)return 2;
    try{const auto x=load(argv[1],argv[2]);const std::string dir=argv[3];for(unsigned b=0;b<strategies.size();++b)if(b!=3)Run(x,b,dir).run(); /* B3 merged into identical FIFO B1 */ return 0;}
    catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
