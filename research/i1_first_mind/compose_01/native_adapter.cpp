#include "native_adapter.hpp"
#include <stdexcept>
#include <limits>
#include <utility>

namespace compose_01 {
namespace {
bool passive(fm17::Op op) noexcept{return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;}
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
}
bool binding_current(const nc32::Owner& owner,BindingRef ref) noexcept{
    const auto& s=owner.state();
    if(!passive(ref.op)||s.memory_policy!=fm17::MemoryPolicy::K0||ref.index>=s.bindings.size())return false;
    const auto& b=s.bindings[ref.index];return b.op==ref.op&&nc31::valid_input_phrase(b.phrase);
}
std::optional<BindingRef> binding_ref(const nc32::Owner& owner,std::string_view phrase){
    const auto& bindings=owner.state().bindings;
    for(std::size_t i=0;i<bindings.size();++i)if(bindings[i].phrase==phrase){
        const BindingRef r{static_cast<std::uint8_t>(i),bindings[i].op};if(binding_current(owner,r))return r;return {};
    }
    return {};
}
std::optional<BindingRef> primitive_ref(const nc32::Owner& owner,fm17::Op op){
    // If more than one exact phrase maps to a primitive, don't invent a
    // preferred phrase. Operator needs unique actual binding authority.
    std::optional<BindingRef> result;const auto& bindings=owner.state().bindings;
    for(std::size_t i=0;i<bindings.size();++i)if(bindings[i].op==op){
        const BindingRef r{static_cast<std::uint8_t>(i),op};if(result||!binding_current(owner,r))return {};result=r;
    }
    return result;
}
namespace {
bool same_ref(BindingRef a,BindingRef b) noexcept{return a.index==b.index&&a.op==b.op;}
bool unique_ref(const nc32::Owner& owner,BindingRef ref){
    const auto actual=primitive_ref(owner,ref.op);return actual&&same_ref(*actual,ref);
}
bool closed(const nc32::Owner& owner) noexcept{
    try{(void)owner.snapshot();return true;}catch(...){return false;}
}
bool can_execute_mode(const nc32::Owner& owner,const RefSeq& refs,unsigned count,bool paid) noexcept{
    if(count==0||count>2||!owner.active()||!owner.queue().empty()||owner.current_slot()>owner.opportunity_end()-count||owner.seen_arrivals()>nc32::ARRIVAL_LIMIT-count)return false;
    const auto& q=owner.state().curiosity;
    if(paid){
        if(!q.total_granted||q.total_granted!=q.spent||q.remaining||!q.pending_id.empty()||!q.pending_phrase.empty()||!closed(owner))return false;
        try{for(unsigned j=0;j<count;++j)if(!unique_ref(owner,refs[j]))return false;}catch(...){return false;}
    }else if(q.total_granted||q.spent||q.remaining||!q.pending_id.empty())return false;
    for(unsigned j=0;j<count;++j)if(!binding_current(owner,refs[j]))return false;
    return true;
}
bool hooks_ready(const NativeHooks& h) noexcept{
    return bool(h.arrival_commit)&&bool(h.observation_receipt)&&bool(h.decision_commit)&&bool(h.step_receipt)&&bool(h.expiry_receipt);
}
bool same_need(const fm17::UnknownNeed& a,const fm17::UnknownNeed& b){
    return a.phrase==b.phrase&&a.state==b.state&&a.seen==b.seen&&a.first_seen==b.first_seen&&a.last_seen==b.last_seen;
}
bool same_summary(const fm17::LearningSummary& a,const fm17::LearningSummary& b){
    return a.serial==b.serial&&a.cost==b.cost&&a.phrase==b.phrase&&a.question_id==b.question_id&&a.action==b.action&&a.response==b.response&&a.old_op==b.old_op&&a.new_op==b.new_op&&a.reason==b.reason;
}
struct PaidStable {
    // Temporary comparison of the actual pre-existing paid history; not
    // saved, merged into the actor, or used as a second writable authority.
    fm17::CuriosityState curiosity;
    fm17::ActivityState activity;
    std::vector<fm17::LearningSummary> summaries;
    unsigned summary_serial=0,summary_dropped=0;
    std::size_t binding_count=0;
    explicit PaidStable(const nc32::Owner& o):curiosity(o.state().curiosity),activity(o.state().activity),summaries(o.state().autobiography.summaries),summary_serial(o.state().autobiography.serial),summary_dropped(o.state().autobiography.dropped),binding_count(o.state().bindings.size()){}
    bool unchanged(const nc32::Owner& o) const{
        const auto& s=o.state();const auto& q=s.curiosity;const auto& a=s.autobiography;
        if(q.enabled!=curiosity.enabled||q.renewable!=curiosity.renewable||q.total_granted!=curiosity.total_granted||q.spent!=curiosity.spent||q.remaining!=curiosity.remaining||q.serial!=curiosity.serial||q.observation!=curiosity.observation||q.epoch!=curiosity.epoch||q.pending_id!=curiosity.pending_id||q.pending_phrase!=curiosity.pending_phrase||q.needs.size()!=curiosity.needs.size()||s.activity.enabled!=activity.enabled||s.activity.operations!=activity.operations||a.serial!=summary_serial||a.dropped!=summary_dropped||a.summaries.size()!=summaries.size()||s.bindings.size()!=binding_count)return false;
        for(std::size_t i=0;i<q.needs.size();++i)if(!same_need(q.needs[i],curiosity.needs[i]))return false;
        for(std::size_t i=0;i<a.summaries.size();++i)if(!same_summary(a.summaries[i],summaries[i]))return false;
        return true;
    }
};
Execution execute_mode(nc32::Owner& owner,const RefSeq& refs,unsigned count,const NativeHooks& hooks,bool paid){
    if(!hooks_ready(hooks)||!can_execute_mode(owner,refs,count,paid))return {"rejected","current exact native bindings or full prospective opportunity authority unavailable",{}};
    const auto id=owner.identity(),epoch=owner.context();const auto first_slot=owner.current_slot(),first_arrival=owner.seen_arrivals();
    std::array<std::string,2> phrases;
    for(unsigned i=0;i<count;++i)phrases[i]=owner.state().bindings[refs[i].index].phrase;
    std::optional<PaidStable> stable;
    if(paid)stable.emplace(owner);
    const auto paid_unchanged=[&]{
        if(!stable)return true;
        if(owner.identity()!=id||owner.context()!=epoch||!stable->unchanged(owner))return false;
        for(unsigned j=0;j<count;++j)if(!unique_ref(owner,refs[j])||owner.state().bindings[refs[j].index].phrase!=phrases[j])return false;
        return true;
    };
    const unsigned allowance=paid?owner.state().curiosity.remaining:0;
    Execution out{"accepted","actual native passive attempt sequence completed",{}};out.actual.reserve(count);
    for(unsigned i=0;i<count;++i){
        const auto check=[&]{return owner.identity()==id&&owner.context()==epoch&&owner.current_slot()==first_slot+i&&owner.seen_arrivals()==first_arrival+i&&can_execute_mode(owner,RefSeq{refs[i],refs[i]},1,paid)&&owner.state().bindings[refs[i].index].phrase==phrases[i]&&paid_unchanged();};
        require(check(),"actual current native owner/opportunity changed after sequence commitment");
        const auto slot=first_slot+i+1,arrival=first_arrival+i+1;
        const auto old_known=owner.known_mask(),old_attempted=owner.attempted_mask(),old_valid=owner.valid_mask(),old_expired=owner.expired_mask();
        hooks.arrival_commit(refs[i],phrases[i],slot,arrival,i+1);require(check(),"native arrival authorization changed after commit");
        const auto observation=owner.submit(phrases[i]);hooks.observation_receipt(observation,i+1);const auto view=owner.view();
        require(observation.known&&observation.id==arrival&&observation.slot==slot&&observation.phrase==phrases[i]&&observation.op==refs[i].op&&observation.due==slot+2&&observation.native.action=="EXECUTE_KNOWN"&&observation.native.budget_before==allowance&&observation.native.budget_after==allowance,"actual observation not exact lawful known passive input");
        require(view.slot==slot&&view.work_legal&&view.work.id==arrival&&view.work.op==refs[i].op&&view.work.phrase==phrases[i]&&view.work.due==slot+2&&owner.queue().size()==1&&paid_unchanged(),"actual queued native work does not match committed sequence primitive");
        if(paid)require(observation.native.phrase==phrases[i]&&observation.native.question_id.empty()&&!observation.native.seen&&view.work.arrived==slot&&!view.teach_legal&&view.remaining==allowance&&view.spent==owner.state().curiosity.spent,"paid-history exact observation/work must not admit a teaching request");
        hooks.decision_commit(view,i+1);
        const auto after_view=owner.view();
        require(owner.identity()==id&&owner.context()==epoch&&owner.current_slot()==slot-1&&owner.seen_arrivals()==arrival&&binding_current(owner,refs[i])&&owner.queue().size()==1&&after_view.work_legal&&after_view.work.id==arrival&&after_view.work.op==refs[i].op&&after_view.work.phrase==phrases[i]&&paid_unchanged(),"actual decision authorization changed before native step");
        if(paid)require(after_view.slot==slot&&after_view.work.arrived==slot&&after_view.work.due==slot+2&&!after_view.teach_legal&&after_view.remaining==allowance&&after_view.spent==view.spent,"paid-history prospective decision changed work or teaching authority");
        const auto receipt=owner.step();
        NativeStep step{id,epoch,phrases[i],refs[i],arrival,slot,observation,receipt,{}};
        hooks.step_receipt(step,i+1);
        require(receipt.accepted,"native committed step unexpectedly rejected; preserve actual preceding evidence");
        step.expired=owner.expire();hooks.expiry_receipt(step,i+1);
        // An honest UNKNOWN is an actual attempted primitive, never a
        // successful function. Unexpected rejection/failure stops rather
        // than teaching from a fabricated or incomplete sequence.
        require(receipt.action==nc31::Action::WORK&&receipt.work_id==arrival&&receipt.op==refs[i].op&&receipt.phrase==phrases[i]&&receipt.functional.operation==fm17::op_name(refs[i].op)&&(receipt.functional.status=="accepted"||receipt.functional.status=="unknown")&&receipt.functional.cost==0&&!receipt.functional.confirmed&&receipt.functional.source_id.empty()&&receipt.learning.question_id.empty()&&step.expired.empty()&&owner.current_slot()==slot&&owner.seen_arrivals()==arrival,"actual native committed primitive receipt failed custody");
        if(paid){
            const auto m=std::uint64_t{1}<<(arrival-1);
            require(receipt.functional.handle.empty()&&paid_unchanged()&&closed(owner)&&owner.queue().empty()&&owner.known_mask()==(old_known|m)&&owner.attempted_mask()==(old_attempted|m)&&owner.valid_mask()==(old_valid|(receipt.functional.status=="accepted"?m:std::uint64_t{0}))&&owner.expired_mask()==old_expired,"paid-history actual work changed prior resource/history or work custody; preserve actual evidence and stop");
        }
        out.actual.push_back(std::move(step));
    }
    return out;
}
}
bool can_execute(const nc32::Owner& owner,const RefSeq& refs,unsigned count) noexcept{
    // Exact original default admission, including zero resource history.
    return can_execute_mode(owner,refs,count,false);
}
Execution execute(nc32::Owner& owner,const RefSeq& refs,unsigned count,const NativeHooks& hooks){
    return execute_mode(owner,refs,count,hooks,false);
}
PaidHistoryPermit::PaidHistoryPermit(Stamp stamp):stamp_(std::move(stamp)){}
PaidHistoryPermit::PaidHistoryPermit(PaidHistoryPermit&& other) noexcept:stamp_(std::move(other.stamp_)){other.stamp_.reset();}
bool can_execute_paid_pair(const nc32::Owner& owner,const RefSeq& refs) noexcept{
    return can_execute_mode(owner,refs,2,true);
}
std::optional<PaidHistoryPermit> authorize_paid_history(const nc32::Owner& owner,std::string_view expected_owner,std::string_view expected_epoch,const RefSeq& refs){
    if(refs[0].op!=fm17::Op::RECALL||refs[1].op!=fm17::Op::EXPLAIN)return {};
    return authorize_paid_pair(owner,expected_owner,expected_epoch,refs);
}
std::optional<PaidHistoryPermit> authorize_paid_pair(const nc32::Owner& owner,std::string_view expected_owner,std::string_view expected_epoch,const RefSeq& refs){
    if(std::string_view(owner.identity())!=expected_owner||std::string_view(owner.context())!=expected_epoch||!can_execute_paid_pair(owner,refs))return {};
    PaidHistoryPermit::Stamp x;const auto& s=owner.state();const auto& q=s.curiosity;
    if(s.autobiography.serial==std::numeric_limits<unsigned>::max())return {};
    x.owner=&owner;x.identity=owner.identity();x.epoch=owner.context();x.refs=refs;
    for(unsigned j=0;j<2;++j)x.phrases[j]=s.bindings[refs[j].index].phrase;
    x.slot=owner.current_slot();x.arrivals=owner.seen_arrivals();x.memory_clock=s.memory_clock;
    x.summary_serial=s.autobiography.serial;x.summary_dropped=s.autobiography.dropped;x.binding_count=s.bindings.size();
    x.granted=q.total_granted;x.spent=q.spent;x.remaining=q.remaining;x.serial=q.serial;x.observation=q.observation;x.operations=s.activity.operations;
    return std::optional<PaidHistoryPermit>(PaidHistoryPermit(std::move(x)));
}
Execution execute_paid_history(nc32::Owner& owner,PaidHistoryPermit& permit,const NativeHooks& hooks){
    if(!permit.stamp_||!hooks_ready(hooks))return {"rejected","explicit unused paid-history permission unavailable",{}};
    const auto& x=*permit.stamp_;const auto& s=owner.state();const auto& q=s.curiosity;
    if(x.owner!=&owner||x.identity!=owner.identity()||x.epoch!=owner.context()||x.slot!=owner.current_slot()||x.arrivals!=owner.seen_arrivals()||x.memory_clock!=s.memory_clock||x.summary_serial!=s.autobiography.serial||x.summary_dropped!=s.autobiography.dropped||x.binding_count!=s.bindings.size()||x.granted!=q.total_granted||x.spent!=q.spent||x.remaining!=q.remaining||x.serial!=q.serial||x.observation!=q.observation||x.operations!=s.activity.operations||!can_execute_mode(owner,x.refs,2,true))return {"rejected","stale, foreign or currently illegal paid-history permission",{}};
    for(unsigned j=0;j<2;++j)if(s.bindings[x.refs[j].index].phrase!=x.phrases[j])return {"rejected","actual exact paid-history binding changed",{}};
    const auto refs=x.refs;
    // Consume before any committed input. No recovery or retry following
    // a successful first native action even if the second later fails.
    permit.stamp_.reset();
    return execute_mode(owner,refs,2,hooks,true);
}
}
