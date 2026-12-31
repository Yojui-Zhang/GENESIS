#include "setup.hpp"
#include "../compose_01/native_adapter.hpp"
#include <algorithm>
#include <cstdint>
#include <initializer_list>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using nc32::Owner;
using fm17::Op;
using compose_01::BindingRef;
using compose_01::RefSeq;
using compose_01::NativeStep;
using compose_01::NativeHooks;
using compose_01::Execution;
using Fields=std::initializer_list<std::pair<std::string_view,std::string>>;
using Scope=std::string_view;
constexpr std::string_view recall_phrase="own remembered event";
constexpr std::string_view explain_phrase="explain own reason";
constexpr std::string_view status_phrase="present own condition";
constexpr std::string_view other_phrase="unresolved unfamiliar demand";

void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string q(std::string_view s){
    std::string out="\"";constexpr char hex[]="0123456789abcdef";
    for(unsigned char c:s){
        if(c=='"'||c=='\\'){out+='\\';out+=static_cast<char>(c);}
        else if(c<32){out+="\\u00";out+=hex[c>>4];out+=hex[c&15];}
        else out+=static_cast<char>(c);
    }
    out+='"';return out;
}
std::string n(std::uint64_t x){return std::to_string(x);}
std::string b(bool x){return x?"true":"false";}
std::string op(Op x){return q(fm17::op_name(x));}
std::string obj(Fields fields){
    std::string out="{";bool first=true;
    for(const auto& p:fields){
        if(!first)out+=',';
        first=false;out+=q(p.first);out+=':';out+=p.second;
    }
    out+='}';return out;
}
template<class T,class F>std::string arr(const T& xs,F f){
    std::string out="[";bool first=true;
    for(const auto& x:xs){
        if(!first)out+=',';
        first=false;out+=f(x);
    }
    out+=']';return out;
}
void emit(std::string s){std::cout<<s<<'\n'<<std::flush;require(bool(std::cout),"raw JSONL write failed");}
std::string work(const nc31::Work& w){return obj({{"id",n(w.id)},{"arrived",n(w.arrived)},{"due",n(w.due)},{"phrase",q(w.phrase)},{"op",op(w.op)}});}
std::string works(const std::vector<nc31::Work>& xs){return arr(xs,work);}
std::string learning(const fm17::LearningDecision& x){return obj({{"action",q(x.action)},{"reason",q(x.reason)},{"phrase",q(x.phrase)},{"question_id",q(x.question_id)},{"seen",n(x.seen)},{"budget_before",n(x.budget_before)},{"budget_after",n(x.budget_after)}});}
std::string obs(const nc31::ObservationReceipt& x){return obj({{"id",n(x.id)},{"slot",n(x.slot)},{"phrase",q(x.phrase)},{"known",b(x.known)},{"op",x.known?op(x.op):"null"},{"due",x.known?n(x.due):"null"},{"native",learning(x.native)}});}
std::string functional(const fm17::Receipt& x){return obj({{"status",q(x.status)},{"operation",q(x.operation)},{"detail",q(x.detail)},{"before_status",q(x.before_status)},{"before_value",q(x.before_value)},{"after_status",q(x.after_status)},{"after_value",q(x.after_value)},{"handle",q(x.handle)},{"source_id",q(x.source_id)},{"cost",n(x.cost)},{"confirmed",b(x.confirmed)}});}
std::string receipt(const nc31::StepReceipt& x){return obj({{"accepted",b(x.accepted)},{"action",q(nc31::action_name(x.action))},{"work_id",n(x.work_id)},{"phrase",q(x.phrase)},{"op",x.action==nc31::Action::WORK?op(x.op):"null"},{"functional",functional(x.functional)},{"learning",learning(x.learning)},{"reason",q(x.reason)}});}
std::string view(const nc31::View& x){return obj({{"slot",n(x.slot)},{"work_legal",b(x.work_legal)},{"teach_legal",b(x.teach_legal)},{"work",x.work_legal?work(x.work):"null"},{"teach_phrase",q(x.teach_phrase)},{"due_now",n(x.due_now)},{"recent_count",n(x.recent_count)},{"remaining",n(x.remaining)},{"spent",n(x.spent)},{"queue_count",n(x.queue_count)}});}
std::string ref(BindingRef r){return obj({{"index",n(r.index)},{"op",op(r.op)}});}
std::string refs_json(const RefSeq& rs){return arr(rs,ref);}
std::string state(const Owner& o){
    // Public actual state/accessors only. Valid even before expiry closure;
    // does not snapshot(), mutate, query source, or replay any operation.
    const auto& s=o.state();const auto& c=s.curiosity;const auto& a=s.autobiography;
    const auto needs=arr(c.needs,[](const auto& x){return obj({{"phrase",q(x.phrase)},{"state",q(x.state)},{"seen",n(x.seen)},{"first_seen",n(x.first_seen)},{"last_seen",n(x.last_seen)}});});
    const auto resource=obj({{"enabled",b(c.enabled)},{"renewable",b(c.renewable)},{"remaining",n(c.remaining)},{"spent",n(c.spent)},{"serial",n(c.serial)},{"total_granted",n(c.total_granted)},{"observation",n(c.observation)},{"epoch",q(c.epoch)},{"pending_id",q(c.pending_id)},{"pending_phrase",q(c.pending_phrase)},{"needs",needs}});
    const auto bindings=arr(s.bindings,[](const auto& x){return obj({{"phrase",q(x.phrase)},{"op",op(x.op)},{"uses",n(x.uses)},{"successes",n(x.successes)},{"unresolved",n(x.unresolved)},{"protected",b(x.protected_binding)},{"last_used",n(x.last_used)}});});
    const auto summaries=arr(a.summaries,[](const auto& x){return obj({{"serial",n(x.serial)},{"cost",n(x.cost)},{"phrase",q(x.phrase)},{"question_id",q(x.question_id)},{"action",q(x.action)},{"response",q(x.response)},{"old_op",q(x.old_op)},{"new_op",q(x.new_op)},{"reason",q(x.reason)}});});
    const auto functions=arr(a.functions,[](const auto& x){return obj({{"attempts",n(x.attempts)},{"successes",n(x.successes)},{"unresolved",n(x.unresolved)},{"rejected",n(x.rejected)},{"last",q(x.last)}});});
    const auto experiences=arr(s.experiences,[](const auto& x){return obj({{"sequence",n(x.sequence)},{"operation",q(x.operation)},{"outcome",q(x.outcome)},{"detail",q(x.detail)}});});
    const auto belief=arr(s.belief.inspected(),[](const auto& x){return obj({{"source_reference",q(x.source_reference)},{"source_revision",q(x.source_revision)},{"source_digest",q(x.source_digest)},{"effective_scope",q(x.effective_scope)},{"claim_key",q(x.claim_key)},{"claim_value",q(x.claim_value)},{"evidence_location",q(x.evidence_location)},{"authority_basis",q(x.authority_basis)},{"version",q(x.version)},{"supersedes_version",q(x.supersedes_version)},{"original_line",q(x.original_line)},{"observed_order",n(x.observed_order)},{"eligible",b(x.eligible)}});});
    const auto goal=obj({{"scope",q(s.goal.scope)},{"key",q(s.goal.key)},{"budget",n(s.goal.budget)},{"active",b(s.goal.active)},{"used",b(s.goal.used)}});
    return obj({{"owner",q(o.identity())},{"display_name",q(o.display_name())},{"context",q(o.context())},{"active",b(o.active())},{"slot",n(o.current_slot())},{"arrivals",n(o.seen_arrivals())},{"known_mask",n(o.known_mask())},{"attempted_mask",n(o.attempted_mask())},{"valid_mask",n(o.valid_mask())},{"expired_mask",n(o.expired_mask())},{"queue",works(o.queue())},{"recent",arr(o.recent(),[](const auto& x){return q(x);})},{"resource",resource},{"bindings",bindings},{"summaries",summaries},{"autobio_serial",n(a.serial)},{"autobio_dropped",n(a.dropped)},{"functions",functions},{"experiences",experiences},{"belief",belief},{"goal",goal},{"sequence",n(s.sequence)},{"evidence_order",n(s.evidence_order)},{"pending_effect",b(s.pending)},{"last_reason",q(s.last_reason)},{"memory_policy",q(fm17::memory_policy_name(s.memory_policy))},{"memory_clock",n(s.memory_clock)},{"activity_enabled",b(s.activity.enabled)},{"activity_operations",n(s.activity.operations)},{"own_bytes",n(o.own_bytes())},{"management_bytes",n(o.management_bytes())}});
}
void setup_event(Scope scope,const Owner& o,const bridge_01::SetupEvent& e){
    emit(obj({{"kind",q(scope=="SETUP"?"setup_event":"control_setup_event")},{"scope",q(scope)},{"stage",q(e.stage)},{"event",q(e.kind)},{"phrase",q(e.phrase)},{"qid",q(e.qid)},{"op",op(e.op)},{"status",q(e.status)},{"slot",n(e.slot)},{"arrival",n(e.arrival)},{"part",n(e.part)},{"observation",e.observation?obs(*e.observation):"null"},{"view",e.view?view(*e.view):"null"},{"receipt",e.receipt?receipt(*e.receipt):"null"},{"expired",e.expired?works(*e.expired):"null"},{"state",state(o)}}));
}
Owner paid(Scope scope,const std::string& owner,const std::string& epoch){
    return bridge_01::setup({owner,epoch,std::string(recall_phrase),std::string(explain_phrase),std::string(status_phrase),std::string(other_phrase)},[scope](const Owner& o,const bridge_01::SetupEvent& e){setup_event(scope,o,e);});
}
RefSeq refs(const Owner& o){
    const auto r=compose_01::binding_ref(o,recall_phrase),e=compose_01::binding_ref(o,explain_phrase);
    require(r.has_value()&&e.has_value(),"actual exact own references absent");return {*r,*e};
}
void native_event(Scope scope,const Owner& o,std::string_view event,unsigned part,std::string data){
    emit(obj({{"kind",q("native_event")},{"scope",q(scope)},{"event",q(event)},{"part",n(part)},{"data",std::move(data)},{"state",state(o)}}));
}
NativeHooks hooks(Scope scope,Owner& o){
    return {
        [scope,&o](BindingRef r,std::string_view phrase,unsigned slot,unsigned id,unsigned part){native_event(scope,o,"arrival_commit",part,obj({{"ref",ref(r)},{"phrase",q(phrase)},{"slot",n(slot)},{"id",n(id)}}));},
        [scope,&o](const nc31::ObservationReceipt& x,unsigned part){native_event(scope,o,"observation_receipt",part,obs(x));},
        [scope,&o](const nc31::View& x,unsigned part){native_event(scope,o,"decision_commit",part,view(x));},
        [scope,&o](const NativeStep& x,unsigned part){native_event(scope,o,"step_receipt",part,obj({{"owner",q(x.owner)},{"epoch",q(x.epoch)},{"phrase",q(x.phrase)},{"ref",ref(x.binding)},{"work_id",n(x.work_id)},{"slot",n(x.slot)},{"observation",obs(x.observation)},{"receipt",receipt(x.receipt)}}));},
        [scope,&o](const NativeStep& x,unsigned part){native_event(scope,o,"expiry_receipt",part,obj({{"work_id",n(x.work_id)},{"slot",n(x.slot)},{"expired",works(x.expired)}}));}
    };
}
std::string execution(const Execution& x){
    return obj({{"status",q(x.status)},{"reason",q(x.reason)},{"steps",arr(x.actual,[](const auto& y){return obj({{"owner",q(y.owner)},{"epoch",q(y.epoch)},{"phrase",q(y.phrase)},{"ref",ref(y.binding)},{"work_id",n(y.work_id)},{"slot",n(y.slot)},{"observation",obs(y.observation)},{"receipt",receipt(y.receipt)},{"expired",works(y.expired)}});})}});
}
void envelope(Scope kind,Scope scope,const Owner& o,const RefSeq& rs){emit(obj({{"kind",q(kind)},{"scope",q(scope)},{"refs",refs_json(rs)},{"state",state(o)}}));}
void end_branch(Scope scope,const Owner& o,const Execution& x,const char* used="null"){emit(obj({{"kind",q("branch_end")},{"scope",q(scope)},{"execution",execution(x)},{"permit_used",used},{"state",state(o)}}));}
void auth_event(Scope scope,const Owner& o,Scope event,const RefSeq& rs,bool permit){emit(obj({{"kind",q(event)},{"scope",q(scope)},{"refs",refs_json(rs)},{"expected_owner",q(o.identity())},{"expected_epoch",q(o.context())},{"permit_present",b(permit)},{"state",state(o)}}));}
// These helpers are solely ordinary user-authorized negative-control setup.
// No private writes, manual counter increments, or invented receipts.
void control_action(Scope scope,const Owner& o,Scope event,Scope phrase,std::string data){emit(obj({{"kind",q("control_action")},{"scope",q(scope)},{"event",q(event)},{"phrase",q(phrase)},{"data",std::move(data)},{"state",state(o)}}));}
void teach(Scope scope,Owner& o,Scope phrase,Op operation,bool correction=false){
    const auto input=obj({{"op",op(operation)},{"correction",b(correction)}});
    control_action(scope,o,"teach_commit",phrase,input);
    const auto actual=o.teach(std::string(phrase),operation,correction);
    control_action(scope,o,"teach_receipt",phrase,obj({{"op",op(operation)},{"correction",b(correction)},{"status",q(actual)}}));
    require(actual=="accepted","ordinary control teaching unexpectedly rejected");
}
Owner basic(Scope scope,const std::string& owner,const std::string& epoch){
    Owner o(owner,epoch);control_action(scope,o,"create","",obj({{"status",q("accepted")}}));
    teach(scope,o,recall_phrase,Op::RECALL);teach(scope,o,explain_phrase,Op::EXPLAIN);teach(scope,o,status_phrase,Op::STATUS);
    control_action(scope,o,"resume_commit","","null");o.resume();control_action(scope,o,"resume_receipt","",obj({{"status",q("accepted")}}));return o;
}
void grant(Scope scope,Owner& o){
    control_action(scope,o,"grant_commit","",obj({{"owner",q(o.identity())},{"amount",n(1)}}));
    const auto actual=o.grant_one(o.identity());control_action(scope,o,"grant_receipt","",obj({{"status",q(actual)}}));require(actual=="accepted","ordinary control grant unexpectedly rejected");
}
void submit(Scope scope,Owner& o,Scope phrase){
    control_action(scope,o,"arrival_commit",phrase,obj({{"id",n(o.seen_arrivals()+1)},{"slot",n(o.current_slot()+1)}}));
    const auto x=o.submit(std::string(phrase));control_action(scope,o,"observation_receipt",phrase,obs(x));
}
void step(Scope scope,Owner& o,bool work_expected){
    const auto v=o.view();require(work_expected?v.work_legal:(!v.work_legal&&v.teach_legal),"control actual native opportunity unavailable");
    control_action(scope,o,"decision_commit",work_expected?v.work.phrase:v.teach_phrase,view(v));
    const auto x=o.step();control_action(scope,o,"step_receipt",x.phrase,receipt(x));
    require(x.accepted&&x.action==(work_expected?nc31::Action::WORK:nc31::Action::TEACH),"ordinary control actual work/teaching unexpectedly unavailable");
    const auto expired=o.expire();control_action(scope,o,"expiry_receipt",x.phrase,works(expired));
}
void control_begin(Scope scope,const Owner& o,const RefSeq& rs,Scope basis){emit(obj({{"kind",q("control_start")},{"scope",q(scope)},{"basis",q(basis)},{"refs",refs_json(rs)},{"state",state(o)}}));}
void control_end(Scope scope,const Owner& o,Scope status,Scope reason,const Execution* x=nullptr,const char* used="null"){emit(obj({{"kind",q("control_end")},{"scope",q(scope)},{"status",q(status)},{"reason",q(reason)},{"execution",x?execution(*x):"null"},{"permit_used",used},{"state",state(o)}}));}
void preflight_control(Scope scope,Owner& o,Scope basis){
    const auto rs=refs(o);control_begin(scope,o,rs,basis);auth_event(scope,o,"authorize_commit",rs,false);
    auto permit=compose_01::authorize_paid_history(o,o.identity(),o.context(),rs);
    auth_event(scope,o,"authorize_receipt",rs,permit.has_value());
    if(!permit){control_end(scope,o,"REJECTED","candidate returned no lawful permit");return;}
    // A failed preflight control must not attempt unauthorized execution.
    control_end(scope,o,"UNEXPECTED_AUTHORIZATION","preflight admitted a forbidden state; no native dispatch attempted");
}
void execute_control(Scope scope,Owner& o,const RefSeq& rs,compose_01::PaidHistoryPermit& p,Scope basis){
    control_begin(scope,o,rs,basis);envelope("execute_commit",scope,o,rs);
    const auto x=compose_01::execute_paid_history(o,p,hooks(scope,o));
    control_end(scope,o,x.status=="rejected"?"REJECTED":"UNEXPECTED_EXECUTION",x.reason,&x,p.used()?"true":"false");
}
} // namespace
int main(){
    try{
        emit(obj({{"kind",q("config")},{"protocol",q("BRIDGE-01-v1")},{"scope",q("isolated native paid-history bridge")},{"recall_phrase",q(recall_phrase)},{"explain_phrase",q(explain_phrase)},{"status_phrase",q(status_phrase)},{"other_phrase",q(other_phrase)},{"formal_grant",n(1)},{"max_slots",n(nc32::OPPORTUNITY_LIMIT)},{"max_arrivals",n(nc32::ARRIVAL_LIMIT)},{"own_limit",n(fm17::PRIVATE_LIMIT)},{"management_limit",n(nc32::MANAGEMENT_LIMIT)}}));
        auto initial=paid("SETUP","A","bridge-formal");const auto rs=refs(initial);
        // Exact source owner is B0; only two counterfactual local copies
        // for B1/B2, neither persistent identity nor transferable resource.
        Owner b1(initial),b2(initial);
        envelope("branch_start","B0",initial,rs);envelope("execute_commit","B0",initial,rs);const auto old=compose_01::execute(initial,rs,2,hooks("B0",initial));end_branch("B0",initial,old);
        envelope("branch_start","B1",b1,rs);envelope("execute_commit","B1",b1,rs);const auto manual=bridge_01::direct(b1,rs,hooks("B1",b1));end_branch("B1",b1,manual);
        envelope("branch_start","B2",b2,rs);auth_event("B2",b2,"authorize_commit",rs,false);
        auto permit=compose_01::authorize_paid_history(b2,b2.identity(),b2.context(),rs);auth_event("B2",b2,"authorize_receipt",rs,permit.has_value());
        if(permit){envelope("execute_commit","B2",b2,rs);const auto actual=compose_01::execute_paid_history(b2,*permit,hooks("B2",b2));end_branch("B2",b2,actual,permit->used()?"true":"false");}
        else end_branch("B2",b2,{"rejected","no actual authorization",{}});
        // All controls start independent normal owner histories; no re-use of
        // formal paid branch state or resources for further experiments.
        {auto o=basic("PENDING","A","bridge-pending");submit("PENDING",o,other_phrase);grant("PENDING",o);step("PENDING",o,false);preflight_control("PENDING",o,"actual outstanding paid question");}
        {auto o=paid("UNSPENT","A","bridge-unspent");grant("UNSPENT",o);preflight_control("UNSPENT",o,"actual authorized unused grant");}
        {auto o=paid("STALE","A","bridge-stale");const auto r=refs(o);auth_event("STALE",o,"authorize_commit",r,false);auto p=compose_01::authorize_paid_history(o,o.identity(),o.context(),r);auth_event("STALE",o,"authorize_receipt",r,p.has_value());
            if(p){teach("STALE",o,recall_phrase,Op::EXPLAIN,true);teach("STALE",o,recall_phrase,Op::RECALL,true);execute_control("STALE",o,r,*p,"real two corrections restore exact mapping but invalidate prior consent");}
            else {control_begin("STALE",o,r,"actual permit prerequisite not reached");control_end("STALE",o,"UNVERIFIED","no actual permit for stale-control setup");}}
        {auto source=paid("FOREIGN_A","A","bridge-foreign-a");const auto r=refs(source);auth_event("FOREIGN_A",source,"authorize_commit",r,false);auto p=compose_01::authorize_paid_history(source,source.identity(),source.context(),r);auth_event("FOREIGN_A",source,"authorize_receipt",r,p.has_value());
            auto target=paid("FOREIGN","B","bridge-foreign-b");
            if(p){execute_control("FOREIGN",target,r,*p,"actual different native owner presented prior A consent");}
            else {control_begin("FOREIGN",target,r,"actual permit prerequisite not reached");control_end("FOREIGN",target,"UNVERIFIED","no actual A permit for foreign-control setup");}
            envelope("foreign_source_end","FOREIGN_A",source,r);}
        {auto o=paid("ALIAS","A","bridge-alias");teach("ALIAS",o,"extra recall alias",Op::RECALL);preflight_control("ALIAS",o,"actual competing exact RECALL alias");}
        {auto o=paid("CAPACITY","A","bridge-capacity");for(unsigned i=3;i<23;++i){submit("CAPACITY",o,status_phrase);step("CAPACITY",o,true);}preflight_control("CAPACITY",o,"actual slot23 leaves only one opportunity");}
        {auto o=paid("QUEUE","A","bridge-queue");submit("QUEUE",o,status_phrase);preflight_control("QUEUE",o,"actual live preexisting queued known work");}
        emit(obj({{"kind",q("summary")},{"formal_branches",n(3)},{"control_count",n(7)},{"status",q("activity complete; independent grade required")}}));
        return 0;
    }catch(const std::exception& e){std::cerr<<"BRIDGE-01 actual activity stopped: "<<e.what()<<'\n';return 1;}
}
