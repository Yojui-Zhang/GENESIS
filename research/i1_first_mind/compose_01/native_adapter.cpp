#include "native_adapter.hpp"
#include <stdexcept>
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
bool can_execute(const nc32::Owner& owner,const RefSeq& refs,unsigned count) noexcept{
    if(count==0||count>2||!owner.active()||!owner.queue().empty()||owner.current_slot()>nc32::OPPORTUNITY_LIMIT-count||owner.seen_arrivals()>nc32::ARRIVAL_LIMIT-count)return false;
    const auto& q=owner.state().curiosity;
    if(q.total_granted||q.spent||q.remaining||!q.pending_id.empty())return false;
    for(unsigned j=0;j<count;++j)if(!binding_current(owner,refs[j]))return false;
    return true;
}
Execution execute(nc32::Owner& owner,const RefSeq& refs,unsigned count,const NativeHooks& hooks){
    if(!hooks.arrival_commit||!hooks.observation_receipt||!hooks.decision_commit||!hooks.step_receipt||!hooks.expiry_receipt||!can_execute(owner,refs,count))return {"rejected","current exact native bindings or full prospective opportunity authority unavailable",{}};
    const auto id=owner.identity(),epoch=owner.context();const auto first_slot=owner.current_slot(),first_arrival=owner.seen_arrivals();
    std::array<std::string,2> phrases;
    for(unsigned i=0;i<count;++i)phrases[i]=owner.state().bindings[refs[i].index].phrase;
    Execution out{"accepted","actual native passive attempt sequence completed",{}};out.actual.reserve(count);
    for(unsigned i=0;i<count;++i){
        const auto check=[&]{return owner.identity()==id&&owner.context()==epoch&&owner.current_slot()==first_slot+i&&owner.seen_arrivals()==first_arrival+i&&can_execute(owner,RefSeq{refs[i],refs[i]},1)&&owner.state().bindings[refs[i].index].phrase==phrases[i];};
        require(check(),"actual current native owner/opportunity changed after sequence commitment");
        const auto slot=first_slot+i+1,arrival=first_arrival+i+1;
        hooks.arrival_commit(refs[i],phrases[i],slot,arrival,i+1);require(check(),"native arrival authorization changed after commit");
        const auto observation=owner.submit(phrases[i]);hooks.observation_receipt(observation,i+1);const auto view=owner.view();
        require(observation.known&&observation.id==arrival&&observation.slot==slot&&observation.phrase==phrases[i]&&observation.op==refs[i].op&&observation.due==slot+2&&observation.native.action=="EXECUTE_KNOWN"&&observation.native.budget_before==0&&observation.native.budget_after==0,"actual observation not exact lawful known passive input");
        require(view.slot==slot&&view.work_legal&&view.work.id==arrival&&view.work.op==refs[i].op&&view.work.phrase==phrases[i]&&view.work.due==slot+2&&owner.queue().size()==1,"actual queued native work does not match committed sequence primitive");
        hooks.decision_commit(view,i+1);
        const auto after_view=owner.view();
        require(owner.identity()==id&&owner.context()==epoch&&owner.current_slot()==slot-1&&owner.seen_arrivals()==arrival&&binding_current(owner,refs[i])&&owner.queue().size()==1&&after_view.work_legal&&after_view.work.id==arrival&&after_view.work.op==refs[i].op&&after_view.work.phrase==phrases[i],"actual decision authorization changed before native step");
        const auto receipt=owner.step();
        NativeStep step{id,epoch,phrases[i],refs[i],arrival,slot,observation,receipt,{}};
        hooks.step_receipt(step,i+1);
        require(receipt.accepted,"native committed step unexpectedly rejected; preserve actual preceding evidence");
        step.expired=owner.expire();hooks.expiry_receipt(step,i+1);
        // An honest UNKNOWN is an actual attempted primitive, never a
        // successful function. Unexpected rejection/failure stops rather
        // than teaching from a fabricated or incomplete sequence.
        require(receipt.action==nc31::Action::WORK&&receipt.work_id==arrival&&receipt.op==refs[i].op&&receipt.phrase==phrases[i]&&receipt.functional.operation==fm17::op_name(refs[i].op)&&(receipt.functional.status=="accepted"||receipt.functional.status=="unknown")&&receipt.functional.cost==0&&!receipt.functional.confirmed&&receipt.functional.source_id.empty()&&receipt.learning.question_id.empty()&&step.expired.empty()&&owner.current_slot()==slot&&owner.seen_arrivals()==arrival,"actual native committed primitive receipt failed custody");
        out.actual.push_back(std::move(step));
    }
    return out;
}
}
