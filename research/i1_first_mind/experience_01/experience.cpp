#include "experience.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>
#include <string_view>

namespace experience_01 {
namespace {
bool passive(fm17::Op op) noexcept{return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;}
unsigned pop(std::uint16_t mask) noexcept{unsigned n=0;while(mask){mask=static_cast<std::uint16_t>(mask&(mask-1u));++n;}return n;}
std::uint64_t bit(unsigned id) noexcept{return id>0&&id<=nc32::ARRIVAL_LIMIT?std::uint64_t{1}<<(id-1):0;}
Transition change(std::uint16_t before,std::uint16_t after) noexcept{
    if(before==after)return Transition::UNCHANGED;
    if(after==0)return Transition::CONTRADICTION;
    if(pop(before)>1&&pop(after)==1)return Transition::FIRST_UNIQUE;
    return Transition::REDUCED;
}
bool receipt_valid(const nc32::Owner& owner,const compose_01::NativeStep& x) {
    if(x.owner!=owner.identity()||x.epoch!=owner.context()||!x.work_id||x.work_id>nc32::ARRIVAL_LIMIT||!x.slot||x.slot>nc32::OPPORTUNITY_LIMIT||
       !compose_01::binding_current(owner,x.binding)||owner.state().bindings[x.binding.index].phrase!=x.phrase||!x.expired.empty())return false;
    const auto& o=x.observation;const auto& r=x.receipt;const auto& f=r.functional;
    if(!o.known||o.id!=x.work_id||o.slot!=x.slot||o.due!=x.slot+2||o.op!=x.binding.op||o.phrase!=x.phrase||o.native.action!="EXECUTE_KNOWN"||
       o.native.phrase!=x.phrase||o.native.seen||o.native.budget_before||o.native.budget_after||!o.native.question_id.empty())return false;
    if(!r.accepted||r.action!=nc31::Action::WORK||r.work_id!=x.work_id||r.op!=x.binding.op||r.phrase!=x.phrase||f.operation!=fm17::op_name(x.binding.op)||
       (f.status!="accepted"&&f.status!="unknown")||f.confirmed||f.cost||!f.source_id.empty()||!f.handle.empty()||!r.learning.question_id.empty())return false;
    const auto m=bit(x.work_id);return m&&(owner.known_mask()&m)&&(owner.attempted_mask()&m)&&!(owner.expired_mask()&m)&&
        bool(owner.valid_mask()&m)==(f.status=="accepted");
}
Primitive primitive(const compose_01::NativeStep& x) noexcept{
    return {static_cast<std::uint8_t>(x.work_id),static_cast<std::uint8_t>(x.slot),x.binding.index,x.binding.op,
        x.receipt.functional.status=="accepted"?Functional::ACCEPTED:Functional::UNKNOWN};
}
}
const char* kind_name(Kind k) noexcept{switch(k){case Kind::DEMO:return "DEMO";case Kind::CORRECTION:return "CORRECTION";}return "INVALID";}
const char* transition_name(Transition x) noexcept{
    switch(x){case Transition::REDUCED:return "REDUCED";case Transition::FIRST_UNIQUE:return "FIRST_UNIQUE";case Transition::UNCHANGED:return "UNCHANGED";case Transition::CONTRADICTION:return "CONTRADICTION";case Transition::CORRECTION:return "CORRECTION";}return "INVALID";
}
const char* functional_name(Functional x) noexcept{switch(x){case Functional::ACCEPTED:return "ACCEPTED";case Functional::UNKNOWN:return "UNKNOWN";}return "INVALID";}
Ledger::Ledger(const nc32::Owner& o){
    if(!fm17::valid_identity(o.identity())||o.identity().size()>owner_.size()||o.context().empty()||o.context().size()>epoch_.size())throw std::invalid_argument("EXPERIENCE-01 invalid exact own session");
    owner_size_=static_cast<std::uint8_t>(o.identity().size());epoch_size_=static_cast<std::uint8_t>(o.context().size());
    std::copy(o.identity().begin(),o.identity().end(),owner_.begin());std::copy(o.context().begin(),o.context().end(),epoch_.begin());
}
bool Ledger::matches(const nc32::Owner& o) const noexcept{
    return std::string_view(owner_.data(),owner_size_)==std::string_view(o.identity())&&std::string_view(epoch_.data(),epoch_size_)==std::string_view(o.context());
}
bool Ledger::can_admit(const nc32::Owner& o) const noexcept{return matches(o)&&count_<capacity;}
bool Ledger::monotonic(const nc32::Owner& o,const compose_01::Learner& l,unsigned gen) const noexcept{
    if(!can_admit(o)||gen==std::numeric_limits<unsigned>::max()||!o.queue().empty()||o.current_slot()>nc32::OPPORTUNITY_LIMIT||o.seen_arrivals()>nc32::ARRIVAL_LIMIT)return false;
    const auto& s=o.state();const auto& q=s.curiosity;
    if(q.total_granted||q.spent||q.remaining||!q.pending_id.empty()||s.sequence||s.evidence_order||!s.experiences.empty()||s.goal.active||s.pending||s.memory_policy!=fm17::MemoryPolicy::K0)return false;
    unsigned demos=0;for(std::size_t i=0;i<static_cast<std::size_t>(count_);++i)if(records_[i].kind==Kind::DEMO)++demos;
    if(l.demonstration_count()!=demos)return false;
    if(!count_)return l.candidate_mask()==0x0fffu;
    const auto& last=records_[count_-1];return gen>=last.generation_after&&o.current_slot()>=last.observed_slot&&o.seen_arrivals()>=last.observed_arrivals&&l.candidate_mask()==last.mask_after;
}
bool Ledger::admit_demo(const nc32::Owner& o,compose_01::Learner& l,compose_01::Pair pair,const compose_01::Execution& e,unsigned gen){
    if(!monotonic(o,l,gen)||!o.active()||pair.first>=3||pair.second>=3||e.status!="accepted"||e.actual.size()!=2||l.demonstration_count()>=compose_01::Learner::demo_limit)return false;
    const auto& first=e.actual[0];const auto& second=e.actual[1];
    if(!receipt_valid(o,first)||!receipt_valid(o,second)||first.slot+1!=second.slot||first.work_id+1!=second.work_id||
       second.slot!=o.current_slot()||second.work_id!=o.seen_arrivals()||
       (count_&&(first.slot<=records_[count_-1].observed_slot||first.work_id<=records_[count_-1].observed_arrivals)))return false;
    Record x;x.kind=Kind::DEMO;x.id=static_cast<std::uint8_t>(count_+1);x.token1=pair.first;x.token2=pair.second;
    x.observed_slot=static_cast<std::uint8_t>(o.current_slot());x.observed_arrivals=static_cast<std::uint8_t>(o.seen_arrivals());
    x.actual={primitive(first),primitive(second)};x.mask_before=l.candidate_mask();x.generation_before=gen;x.generation_after=gen+1;
    // This existing real learner is the sole state transition. All checks
    // and fixed record room precede it; no supplied mask or output label.
    if(!l.add_demo(pair,compose_01::OpSeq{first.receipt.op,second.receipt.op}))return false;
    x.mask_after=l.candidate_mask();x.transition=change(x.mask_before,x.mask_after);records_[count_++]=x;return true;
}
bool Ledger::record_correction(const nc32::Owner& o,const compose_01::Learner& l,compose_01::BindingRef old,unsigned gen){
    if(!monotonic(o,l,gen)||!passive(old.op)||old.index>=o.state().bindings.size())return false;
    const auto& s=o.state();const auto& b=s.bindings[old.index];
    if(!passive(b.op)||b.op==old.op||s.autobiography.summaries.empty()||!compose_01::binding_current(o,{old.index,b.op}))return false;
    const auto& a=s.autobiography.summaries.back();
    if(a.action!="CORRECTION"||a.response!="corrected"||a.phrase!=b.phrase||a.old_op!=fm17::op_name(old.op)||a.new_op!=fm17::op_name(b.op)||a.cost||
       !a.question_id.empty()||!a.serial||a.serial!=s.autobiography.serial)return false;
    for(std::size_t i=0;i<static_cast<std::size_t>(count_);++i)if(records_[i].kind==Kind::CORRECTION&&records_[i].correction_summary_serial>=a.serial)return false;
    Record x;x.kind=Kind::CORRECTION;x.transition=Transition::CORRECTION;x.id=static_cast<std::uint8_t>(count_+1);
    x.observed_slot=static_cast<std::uint8_t>(o.current_slot());x.observed_arrivals=static_cast<std::uint8_t>(o.seen_arrivals());
    x.mask_before=l.candidate_mask();x.mask_after=x.mask_before;x.generation_before=gen;x.generation_after=gen+1;
    x.correction_binding=old.index;x.old_op=old.op;x.new_op=b.op;x.correction_summary_serial=a.serial;
    records_[count_++]=x;return true;
}
}
