#include "setup.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
#include <utility>
namespace bridge_01 {
namespace {
using O=fm17::Op;
using compose_01::BindingRef;
using compose_01::NativeStep;
using compose_01::NativeHooks;
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::uint64_t bit(unsigned id){require(id>0&&id<=nc32::ARRIVAL_LIMIT,"BRIDGE invalid native arrival ID");return std::uint64_t{1}<<(id-1);}
bool same_curiosity(const fm17::CuriosityState& a,const fm17::CuriosityState& b){
    if(a.enabled!=b.enabled||a.renewable!=b.renewable||a.total_granted!=b.total_granted||a.remaining!=b.remaining||a.spent!=b.spent||a.serial!=b.serial||a.observation!=b.observation||a.epoch!=b.epoch||a.pending_id!=b.pending_id||a.pending_phrase!=b.pending_phrase||a.needs.size()!=b.needs.size())return false;
    for(std::size_t i=0;i<a.needs.size();++i){const auto& x=a.needs[i];const auto& y=b.needs[i];if(x.phrase!=y.phrase||x.state!=y.state||x.seen!=y.seen||x.first_seen!=y.first_seen||x.last_seen!=y.last_seen)return false;}
    return true;
}
bool all_hooks(const NativeHooks& h){return h.arrival_commit&&h.observation_receipt&&h.decision_commit&&h.step_receipt&&h.expiry_receipt;}
bool paid_closed(const nc32::Owner& o){
    const auto& s=o.state();const auto& q=s.curiosity;
    return o.active()&&o.queue().empty()&&q.enabled&&q.renewable&&q.total_granted==1&&q.spent==1&&!q.remaining&&q.serial==1&&q.pending_id.empty()&&q.pending_phrase.empty()&&s.activity.operations==1&&!s.pending&&!s.goal.active;
}
// Independent ordinary manual step. No adapter execute/can_execute or new
// executor; actual Owner supplies each prospective observation/decision/step.
NativeStep manual_one(nc32::Owner& o,BindingRef ref,const NativeHooks& h,unsigned part){
    require(all_hooks(h)&&o.active()&&o.queue().empty()&&compose_01::binding_current(o,ref)&&o.current_slot()<nc32::OPPORTUNITY_LIMIT&&o.seen_arrivals()<nc32::ARRIVAL_LIMIT,"BRIDGE manual exact known work not lawful");
    const auto id=o.identity(),epoch=o.context(),phrase=o.state().bindings[ref.index].phrase;
    const auto prior=o.state().curiosity;const auto operations=o.state().activity.operations;
    const unsigned slot=o.current_slot()+1,arrival=o.seen_arrivals()+1;
    const auto check=[&]{return o.identity()==id&&o.context()==epoch&&o.active()&&o.queue().empty()&&o.current_slot()+1==slot&&o.seen_arrivals()+1==arrival&&compose_01::binding_current(o,ref)&&o.state().bindings[ref.index].phrase==phrase&&same_curiosity(prior,o.state().curiosity)&&operations==o.state().activity.operations;};
    require(prior.pending_id.empty()&&prior.pending_phrase.empty()&&check(),"BRIDGE manual pending or stale authority");
    h.arrival_commit(ref,phrase,slot,arrival,part);require(check(),"BRIDGE manual observation changed after commit");
    const auto observation=o.submit(phrase);h.observation_receipt(observation,part);
    require(observation.known&&observation.id==arrival&&observation.slot==slot&&observation.phrase==phrase&&observation.op==ref.op&&observation.due==slot+2&&observation.native.action=="EXECUTE_KNOWN"&&observation.native.phrase==phrase&&observation.native.question_id.empty()&&observation.native.budget_before==prior.remaining&&observation.native.budget_after==prior.remaining&&same_curiosity(prior,o.state().curiosity),"BRIDGE manual known native receipt mismatch");
    const auto view=o.view();require(view.slot==slot&&view.work_legal&&view.work.id==arrival&&view.work.arrived==slot&&view.work.due==slot+2&&view.work.phrase==phrase&&view.work.op==ref.op&&o.queue().size()==1&&!view.teach_legal,"BRIDGE manual prospective real work mismatch");
    h.decision_commit(view,part);const auto recheck=o.view();require(recheck.work_legal&&recheck.work.id==arrival&&recheck.work.op==ref.op&&recheck.work.phrase==phrase&&o.identity()==id&&o.context()==epoch&&o.current_slot()+1==slot&&o.seen_arrivals()==arrival&&compose_01::binding_current(o,ref)&&same_curiosity(prior,o.state().curiosity)&&o.state().activity.operations==operations,"BRIDGE manual stale native decision");
    const auto receipt=o.step();NativeStep out{id,epoch,phrase,ref,arrival,slot,observation,receipt,{}};h.step_receipt(out,part);
    require(receipt.accepted,"BRIDGE actual manual step refused; preserve prior work");out.expired=o.expire();h.expiry_receipt(out,part);
    const auto& f=receipt.functional;
    require(receipt.action==nc31::Action::WORK&&receipt.work_id==arrival&&receipt.phrase==phrase&&receipt.op==ref.op&&f.operation==fm17::op_name(ref.op)&&(f.status=="accepted"||f.status=="unknown")&&!f.cost&&!f.confirmed&&f.source_id.empty()&&f.handle.empty()&&receipt.learning.question_id.empty()&&out.expired.empty()&&o.current_slot()==slot&&o.seen_arrivals()==arrival&&o.queue().empty()&&same_curiosity(prior,o.state().curiosity)&&operations==o.state().activity.operations&&(o.known_mask()&bit(arrival))&&(o.attempted_mask()&bit(arrival))&&!(o.expired_mask()&bit(arrival))&&bool(o.valid_mask()&bit(arrival))==(f.status=="accepted"),"BRIDGE actual manual work/resource receipt mismatch");
    return out;
}
SetupEvent event(std::string_view stage,std::string_view kind,unsigned slot=0,unsigned arrival=0,unsigned part=0){SetupEvent e{};e.stage=stage;e.kind=kind;e.slot=slot;e.arrival=arrival;e.part=part;return e;}
NativeHooks setup_work_hooks(nc32::Owner& o,const SetupSink& sink,std::string_view stage){
    return {
        [&o,&sink,stage](BindingRef ref,std::string_view phrase,unsigned slot,unsigned arrival,unsigned part){auto e=event(stage,"arrival_commit",slot,arrival,part);e.phrase=phrase;e.op=ref.op;sink(o,e);},
        [&o,&sink,stage](const nc31::ObservationReceipt& r,unsigned part){auto e=event(stage,"observation_receipt",r.slot,r.id,part);e.phrase=r.phrase;e.op=r.op;e.status="accepted";e.observation=&r;sink(o,e);},
        [&o,&sink,stage](const nc31::View& v,unsigned part){auto e=event(stage,"decision_commit",v.slot,v.work.id,part);e.phrase=v.work.phrase;e.op=v.work.op;e.view=&v;sink(o,e);},
        [&o,&sink,stage](const NativeStep& r,unsigned part){auto e=event(stage,"step_receipt",r.slot,r.work_id,part);e.phrase=r.phrase;e.op=r.binding.op;e.status=r.receipt.accepted?"accepted":"rejected";e.receipt=&r.receipt;sink(o,e);},
        [&o,&sink,stage](const NativeStep& r,unsigned part){auto e=event(stage,"expiry_receipt",r.slot,r.work_id,part);e.phrase=r.phrase;e.op=r.binding.op;e.expired=&r.expired;sink(o,e);}
    };
}
void teach(nc32::Owner& o,const SetupSink& sink,std::string_view stage,const std::string& phrase,O op){
    auto e=event(stage,"teach_commit",o.current_slot());e.phrase=phrase;e.op=op;sink(o,e);
    const auto status=o.teach(phrase,op);e.kind="teach_receipt";e.status=status;sink(o,e);require(status=="accepted","BRIDGE actual explicit primitive teaching rejected");
}
void observe_unknown(nc32::Owner& o,const SetupSink& sink,std::string_view stage,const std::string& phrase){
    const unsigned slot=o.current_slot()+1,arrival=o.seen_arrivals()+1;const auto before=o.current_slot();const auto known=o.known_mask(),attempted=o.attempted_mask();
    auto e=event(stage,"arrival_commit",slot,arrival,1);e.phrase=phrase;sink(o,e);
    const auto r=o.submit(phrase);e.kind="observation_receipt";e.observation=&r;e.status="accepted";sink(o,e);
    require(!r.known&&r.id==arrival&&r.slot==slot&&r.phrase==phrase&&!r.due&&r.native.action=="STOP"&&r.native.question_id.empty()&&!r.native.budget_before&&!r.native.budget_after&&o.current_slot()==before&&o.seen_arrivals()==arrival&&o.known_mask()==known&&o.attempted_mask()==attempted&&o.queue().empty(),"BRIDGE actual unknown observation or no-backfill mismatch");
}
}
nc32::Owner setup(const SetupSpec& s,const SetupSink& sink){
    require(bool(sink)&&fm17::valid_identity(s.owner),"BRIDGE setup requires legitimate owner and actual receipt sink");
    const std::array<std::string_view,4> phrases{{s.recall_phrase,s.explain_phrase,s.status_phrase,s.unknown_phrase}};
    for(std::size_t i=0;i<phrases.size();++i){require(nc31::valid_input_phrase(phrases[i]),"BRIDGE invalid setup phrase");for(std::size_t j=0;j<i;++j)require(phrases[i]!=phrases[j],"BRIDGE setup phrases must be exact distinct");}
    nc32::Owner o(s.owner,s.epoch);require(!o.active()&&o.state().bindings.empty()&&o.state().autobiography.summaries.empty()&&!o.current_slot()&&!o.seen_arrivals(),"BRIDGE owner not blank");sink(o,event("create","create"));
    teach(o,sink,"teach_recall",s.recall_phrase,O::RECALL);teach(o,sink,"teach_explain",s.explain_phrase,O::EXPLAIN);
    sink(o,event("resume","resume_commit"));o.resume();auto resumed=event("resume","resume_receipt");resumed.status="accepted";sink(o,resumed);
    const auto early=compose_01::binding_ref(o,s.recall_phrase);require(early.has_value(),"BRIDGE missing explicitly taught recall");
    const auto blank=manual_one(o,*early,setup_work_hooks(o,sink,"blank_recall"),1);require(blank.receipt.functional.status=="unknown"&&o.state().autobiography.summaries.empty()&&!o.valid_mask(),"BRIDGE blank native recall should honestly be UNKNOWN");
    observe_unknown(o,sink,"observe_status",s.status_phrase);
    auto grant=event("grant","grant_commit",o.current_slot());sink(o,grant);const auto gs=o.grant_one(o.identity());grant.kind="grant_receipt";grant.status=gs;sink(o,grant);require(gs=="accepted"&&o.state().curiosity.total_granted==1&&o.state().curiosity.remaining==1&&!o.state().curiosity.spent,"BRIDGE actual explicit grant did not yield one legal allowance");
    const auto v=o.view();require(v.teach_legal&&!v.work_legal&&v.teach_phrase==s.status_phrase&&v.slot==2&&v.remaining==1,"BRIDGE actual retained need not selected by native activity");
    auto ask=event("paid_ask","decision_commit",v.slot,0,1);ask.phrase=v.teach_phrase;ask.view=&v;sink(o,ask);
    const auto paid=o.step();auto paid_event=event("paid_ask","step_receipt",v.slot,0,1);paid_event.phrase=paid.phrase;paid_event.qid=paid.learning.question_id;paid_event.receipt=&paid;paid_event.status=paid.accepted?"accepted":"rejected";sink(o,paid_event);
    require(paid.accepted&&paid.action==nc31::Action::TEACH&&paid.phrase==s.status_phrase&&paid.work_id==0&&paid.learning.action=="REQUEST_TEACHING"&&paid.learning.phrase==s.status_phrase&&paid.learning.budget_before==1&&paid.learning.budget_after==0&&!paid.learning.question_id.empty()&&paid.learning.question_id==o.state().curiosity.pending_id,"BRIDGE actual paid native question receipt mismatch");
    const auto expired=o.expire();auto ex=event("paid_ask","expiry_receipt",v.slot,0,1);ex.expired=&expired;sink(o,ex);require(expired.empty(),"BRIDGE unexpected paid inquiry expiry");
    const auto qid=paid.learning.question_id;auto reply=event("answer","response_commit",o.current_slot());reply.phrase=s.status_phrase;reply.qid=qid;reply.op=O::STATUS;sink(o,reply);const auto response=o.respond(qid,"answer",O::STATUS);reply.kind="response_receipt";reply.status=response;sink(o,reply);
    require(response=="accepted"&&o.state().curiosity.pending_id.empty()&&o.state().curiosity.pending_phrase.empty()&&o.current_slot()==2&&o.seen_arrivals()==2&&o.known_mask()==1&&o.attempted_mask()==1&&!o.valid_mask(),"BRIDGE actual authorized answer or no-backfill mismatch");
    const auto known=compose_01::binding_ref(o,s.status_phrase);require(known.has_value()&&known->op==O::STATUS,"BRIDGE actual answer did not establish exact future mapping");
    const auto future=manual_one(o,*known,setup_work_hooks(o,sink,"future_status"),1);require(future.receipt.functional.status=="accepted"&&future.work_id==3&&future.slot==3,"BRIDGE actual future known STATUS work failed");
    observe_unknown(o,sink,"observe_other",s.unknown_phrase);const auto& q=o.state().curiosity;
    require(paid_closed(o)&&o.current_slot()==3&&o.seen_arrivals()==4&&o.known_mask()==5&&o.attempted_mask()==5&&o.valid_mask()==4&&!o.expired_mask()&&q.observation==2&&q.needs.size()==1&&q.needs[0].phrase==s.unknown_phrase&&q.needs[0].state=="unresolved"&&q.needs[0].seen==1&&q.needs[0].first_seen==2&&q.needs[0].last_seen==2,"BRIDGE actual closed paid-history owner/remaining unknown mismatch");
    const auto& a=o.state().autobiography;const auto answered=std::find_if(a.summaries.begin(),a.summaries.end(),[&](const fm17::LearningSummary& x){return x.action=="REQUEST_TEACHING"&&x.question_id==qid&&x.phrase==s.status_phrase&&x.response=="answer"&&x.new_op=="STATUS"&&x.cost==1;});
    require(answered!=a.summaries.end()&&!a.dropped&&o.state().bindings.size()==3&&o.state().memory_clock==2,"BRIDGE missing actual prior paid answer provenance");
    // Closed snapshot is a final native invariant check, not persistent save.
    (void)o.snapshot();sink(o,event("closed_setup","state",o.current_slot(),o.seen_arrivals()));return o;
}
compose_01::Execution direct(nc32::Owner& o,const compose_01::RefSeq& refs,const NativeHooks& hooks){
    if(!all_hooks(hooks)||!paid_closed(o)||o.current_slot()>nc32::OPPORTUNITY_LIMIT-2||o.seen_arrivals()>nc32::ARRIVAL_LIMIT-2||refs[0].op!=O::RECALL||refs[1].op!=O::EXPLAIN)return {"rejected","BRIDGE direct same-information manual preflight refused",{}};
    for(const auto& ref:refs){const auto unique=compose_01::primitive_ref(o,ref.op);if(!unique||unique->index!=ref.index||unique->op!=ref.op)return {"rejected","BRIDGE direct exact unique current manual reference unavailable",{}};}
    // Both full steps preflighted. Only actual native work is invoked after
    // prospective callbacks. If a later actual step fails, stop and preserve
    // earlier actual receipt; no rollback/retry or invented completion.
    compose_01::Execution out{"accepted","actual normal native manual work sequence completed",{}};out.actual.reserve(2);
    for(unsigned j=0;j<2;++j)out.actual.push_back(manual_one(o,refs[j],hooks,j+1));
    return out;
}
}
