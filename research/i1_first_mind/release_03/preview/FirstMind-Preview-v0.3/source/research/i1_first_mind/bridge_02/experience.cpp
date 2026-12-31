#include "experience.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace bridge_02 {
namespace {
bool passive(fm17::Op op) noexcept{return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;}
unsigned pop(std::uint64_t mask) noexcept{unsigned n=0;while(mask){mask&=mask-1u;++n;}return n;}
std::uint64_t bit(unsigned id) noexcept{return id>0&&id<=nc32::ARRIVAL_LIMIT?std::uint64_t{1}<<(id-1):0;}
// A completed paid native answer is a pre-existing resource/history fact,
// not fresh compound permission. Keep the exact single paid scope from
// Stage I. No pending authority, unspent balance or optional-history loss.
bool paid_profile(const nc32::Owner& o) noexcept{
    const auto& s=o.state();const auto& q=s.curiosity;const auto& a=s.autobiography;
    if(!q.renewable||!q.enabled||q.total_granted!=1||q.spent!=1||q.serial!=1||q.remaining||
       !q.pending_id.empty()||!q.pending_phrase.empty()||s.activity.operations!=1||
       !q.observation||a.dropped||a.serial!=a.summaries.size()||s.pending||
       s.sequence||s.evidence_order||!s.experiences.empty()||s.goal.active||s.goal.used||s.goal.budget||
       s.memory_policy!=fm17::MemoryPolicy::K0)return false;
    unsigned requests=0;
    for(const auto& x:a.summaries)if(x.action=="REQUEST_TEACHING"){
        if(++requests!=1||x.cost!=1||x.response!="answer"||x.question_id.empty()||x.new_op.empty())return false;
        bool found=false;for(const auto& b:s.bindings)if(b.phrase==x.phrase)found=true;
        if(!found)return false;
    }
    return requests==1;
}
unsigned correction_count(const nc32::Owner& o) noexcept{
    unsigned n=0;for(const auto& s:o.state().autobiography.summaries)if(s.action=="CORRECTION")++n;return n;
}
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
    const auto m=bit(x.work_id);
    const auto prefix=(std::uint64_t{1}<<x.work_id)-1;
    return m&&x.slot==owner.state().curiosity.spent+pop(owner.attempted_mask()&prefix)&&
        (owner.known_mask()&m)&&(owner.attempted_mask()&m)&&!(owner.expired_mask()&m)&&
        bool(owner.valid_mask()&m)==(f.status=="accepted");
}
Primitive primitive(const compose_01::NativeStep& x) noexcept{
    return {static_cast<std::uint8_t>(x.work_id),static_cast<std::uint8_t>(x.slot),x.binding.index,x.binding.op,
        x.receipt.functional.status=="accepted"?Functional::ACCEPTED:Functional::UNKNOWN};
}
}
bool binding_scope_current(const nc32::Owner& o) noexcept{
    const auto& b=o.state().bindings;if(b.size()!=3)return false;
    std::array<unsigned,3> counts{};
    for(std::size_t i=0;i<b.size();++i){if(!passive(b[i].op)||!compose_01::binding_current(o,{static_cast<std::uint8_t>(i),b[i].op}))return false;++counts[static_cast<unsigned>(b[i].op)];}
    return counts[0]==1&&counts[1]==1&&counts[2]==1;
}
const char* kind_name(Kind k) noexcept{switch(k){case Kind::DEMO:return "DEMO";case Kind::CORRECTION:return "CORRECTION";}return "INVALID";}
const char* transition_name(Transition x) noexcept{
    switch(x){case Transition::REDUCED:return "REDUCED";case Transition::FIRST_UNIQUE:return "FIRST_UNIQUE";case Transition::UNCHANGED:return "UNCHANGED";case Transition::CONTRADICTION:return "CONTRADICTION";case Transition::CORRECTION:return "CORRECTION";}return "INVALID";
}
const char* functional_name(Functional x) noexcept{switch(x){case Functional::ACCEPTED:return "ACCEPTED";case Functional::UNKNOWN:return "UNKNOWN";}return "INVALID";}
Ledger::Ledger(const nc32::Owner& o){
    if(!fm17::valid_identity(o.identity())||o.identity().size()>owner_.size()||o.context().empty()||o.context().size()>epoch_.size())throw std::invalid_argument("BRIDGE-02 invalid exact own session");
    owner_size_=static_cast<std::uint8_t>(o.identity().size());epoch_size_=static_cast<std::uint8_t>(o.context().size());
    std::copy(o.identity().begin(),o.identity().end(),owner_.begin());std::copy(o.context().begin(),o.context().end(),epoch_.begin());
}
bool Ledger::matches(const nc32::Owner& o) const noexcept{
    return std::string_view(owner_.data(),owner_size_)==std::string_view(o.identity())&&std::string_view(epoch_.data(),epoch_size_)==std::string_view(o.context());
}
bool Ledger::can_admit(const nc32::Owner& o) const noexcept{return matches(o)&&count_<capacity&&o.queue().empty()&&paid_profile(o);}
unsigned Ledger::last_correction_id() const noexcept{
    for(std::size_t i=count_;i>0;--i)if(records_[i-1].kind==Kind::CORRECTION)return records_[i-1].id;
    return 0;
}
unsigned Ledger::current_demo_count() const noexcept{
    unsigned n=0;for(std::size_t i=count_;i>0&&records_[i-1].kind==Kind::DEMO;--i)++n;return n;
}
unsigned Ledger::historical_demo_count() const noexcept{
    unsigned n=0;for(std::size_t i=0;i<count_;++i)if(records_[i].kind==Kind::DEMO)++n;return n;
}
bool Ledger::monotonic(const nc32::Owner& o,const compose_01::Learner& l,unsigned gen) const noexcept{
    if(!can_admit(o)||gen!=o.state().bindings.size()+count_+boundaries_||gen==std::numeric_limits<unsigned>::max()||!o.queue().empty()||o.current_slot()>nc32::OPPORTUNITY_LIMIT||o.seen_arrivals()>nc32::ARRIVAL_LIMIT)return false;
    if(l.demonstration_count()!=current_demo_count())return false;
    if(!count_)return l.candidate_mask()==0x0fffu;
    const auto& last=records_[count_-1];return gen>=last.generation_after&&o.current_slot()>=last.observed_slot&&o.seen_arrivals()>=last.observed_arrivals&&l.candidate_mask()==last.mask_after;
}
bool Ledger::admit_demo(const nc32::Owner& o,compose_01::Learner& l,compose_01::Pair pair,const compose_01::Execution& e,unsigned gen){
    if(!monotonic(o,l,gen)||correction_count(o)!=count_-historical_demo_count()||!o.active()||!binding_scope_current(o)||pair.first>=3||pair.second>=3||e.status!="accepted"||e.actual.size()!=2||l.demonstration_count()>=compose_01::Learner::demo_limit)return false;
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
    x.mask_after=l.candidate_mask();x.transition=change(x.mask_before,x.mask_after);set_origin(x);records_[count_++]=x;return true;
}
bool Ledger::record_correction(const nc32::Owner& o,compose_01::Learner& l,compose_01::BindingRef old,unsigned gen){
    if(!monotonic(o,l,gen)||correction_count(o)!=count_-historical_demo_count()+1||o.state().bindings.size()!=3||!passive(old.op)||old.index>=o.state().bindings.size())return false;
    const auto& s=o.state();const auto& b=s.bindings[old.index];
    if(!passive(b.op)||b.op==old.op||s.autobiography.summaries.empty()||!compose_01::binding_current(o,{old.index,b.op}))return false;
    const auto& a=s.autobiography.summaries.back();
    if(a.action!="CORRECTION"||a.response!="corrected"||a.phrase!=b.phrase||a.old_op!=fm17::op_name(old.op)||a.new_op!=fm17::op_name(b.op)||a.cost||
       !a.question_id.empty()||!a.serial||a.serial!=s.autobiography.serial)return false;
    for(std::size_t i=0;i<static_cast<std::size_t>(count_);++i)if(records_[i].kind==Kind::CORRECTION&&records_[i].correction_summary_serial>=a.serial)return false;
    Record x;x.kind=Kind::CORRECTION;x.transition=Transition::CORRECTION;x.id=static_cast<std::uint8_t>(count_+1);
    x.observed_slot=static_cast<std::uint8_t>(o.current_slot());x.observed_arrivals=static_cast<std::uint8_t>(o.seen_arrivals());
    x.mask_before=l.candidate_mask();x.generation_before=gen;x.generation_after=gen+1;
    // All accepted-native correction provenance established above. Preserve
    // every old Record; replace only the derived finite current stage.
    const std::array<std::string_view,3> names{{l.token_name(0),l.token_name(1),l.token_name(2)}};
    compose_01::Learner fresh(names);x.mask_after=fresh.candidate_mask();
    x.correction_binding=old.index;x.old_op=old.op;x.new_op=b.op;x.correction_summary_serial=a.serial;
    set_origin(x);l=std::move(fresh);records_[count_++]=x;return true;
}
namespace {
void require(bool condition,const char* reason){if(!condition)throw std::runtime_error(reason);}
bool epoch_token(std::string_view e) noexcept{
    if(e.empty()||e.size()>64)return false;
    for(const char c:e)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'))return false;
    return true;
}
unsigned op_index(fm17::Op op){require(passive(op),"BRIDGE-02 forbidden historical operation");return static_cast<unsigned>(op);}
std::uint64_t prefix(unsigned n){require(n<=nc32::ARRIVAL_LIMIT,"BRIDGE-02 arrival prefix cap");return (std::uint64_t{1}<<n)-1;}
bool same_prediction(const compose_01::Prediction& a,const compose_01::Prediction& b) noexcept{
    return a.status==b.status&&a.sequence==b.sequence&&a.candidates==b.candidates;
}
}
void Ledger::set_origin(Record& r) const noexcept{
    r.original_epoch=epoch_;r.original_epoch_size=epoch_size_;
}
bool Ledger::rebind(const nc32::Owner& o,unsigned new_generation) noexcept{
    const std::string_view current(epoch_.data(),epoch_size_);const std::string_view next(o.context());
    if(std::string_view(owner_.data(),owner_size_)!=std::string_view(o.identity())||o.active()||!epoch_token(next)||next==current||
       boundaries_==std::numeric_limits<unsigned>::max()||std::uint64_t(o.state().bindings.size())+count_+boundaries_+1!=new_generation||
       new_generation<=epoch_generation_||!o.queue().empty())return false;
    for(std::size_t i=0;i<count_;++i)if(records_[i].origin_epoch()==next||records_[i].generation_after>=new_generation)return false;
    epoch_.fill(0);std::copy(next.begin(),next.end(),epoch_.begin());epoch_size_=static_cast<std::uint8_t>(next.size());
    ++boundaries_;epoch_generation_=new_generation;return true;
}
Ledger Ledger::restore(const nc32::Owner& o,compose_01::Learner& blank,const std::vector<Record>& records,unsigned generation,unsigned boundaries,unsigned epoch_generation){
    Ledger out(o);const auto& s=o.state();const auto& q=s.curiosity;const auto& hist=s.autobiography;
    // Native Owner already validates masks, actual function totals,
    // attempts+spent==slot, pending and resource conservation. Do not
    // equate arrivals to paid/ordinary opportunities or assume a prefix.
    // For the scoped closed demo and correction boundaries after the one
    // paid slot, work IDs are chronological (NC32 queue picks due/id in
    // order); a slot is spent+rank(attempted IDs <= that arrival ID).
    const bool bootstrap=records.empty()&&!q.total_granted&&!q.spent&&!q.remaining&&!q.serial&&
        q.pending_id.empty()&&q.pending_phrase.empty()&&!s.activity.operations&&!correction_count(o);
    // Empty typed evidence may persist lawful native life without a paid
    // answer. This never admits a demo/correction or gives skill authority.
    // Retain the existing strict paid-answer path, including empty answered
    // histories, and require actual retained settlement for declined/expired.
    bool closed_life=false;
    if(records.empty()&&q.renewable&&q.enabled&&q.total_granted==1&&q.spent<=1&&
       q.remaining==1-q.spent&&q.serial==q.spent&&s.activity.operations==q.spent&&
       q.pending_id.empty()&&q.pending_phrase.empty()&&!hist.dropped&&!correction_count(o)){
        const fm17::LearningSummary* request=nullptr;unsigned requests=0;
        for(const auto& a:hist.summaries)if(a.action=="REQUEST_TEACHING"){++requests;request=&a;}
        if(!q.spent)closed_life=!requests;
        else if(requests==1&&request->cost==1&&!request->question_id.empty()&&request->old_op.empty()&&request->new_op.empty()&&
                (request->response=="decline"||request->response=="expired")){
            const auto expected=request->response=="decline"?"declined":"expired";
            closed_life=std::any_of(q.needs.begin(),q.needs.end(),[&](const auto& n){return n.phrase==request->phrase&&n.state==expected;})&&
                std::none_of(s.bindings.begin(),s.bindings.end(),[&](const auto& b){return b.phrase==request->phrase;});
        }
    }
    require(!o.active()&&epoch_token(o.context())&&o.queue().empty()&&(bootstrap||closed_life||paid_profile(o))&&
        o.known_mask()==(o.attempted_mask()|o.expired_mask())&&s.last_reason.empty()&&s.belief.inspected().empty(),
        "BRIDGE-02 snapshot outside closed lawful native-life or paid-history passive-work scope");
    require(records.size()<=capacity&&s.bindings.size()<=3&&std::uint64_t(s.bindings.size())+records.size()+boundaries==generation&&
        ((boundaries==0&&epoch_generation==0)||(boundaries>0&&epoch_generation>=boundaries&&epoch_generation<=generation)),"BRIDGE-02 invalid generation/boundary accounting");
    require(blank.candidate_mask()==0x0fff&&blank.demonstration_count()==0,"BRIDGE-02 reconstruction must begin at finite prior");
    // No-record native-only state cannot acquire any compound authority.
    // The native closed state is already verified by Owner and its codec.
    if(bootstrap||closed_life){out.boundaries_=boundaries;out.epoch_generation_=epoch_generation;return out;}
    auto learner=blank;
    std::array<fm17::Op,fm17::MAX_BINDINGS> mappings{};
    for(std::size_t j=0;j<s.bindings.size();++j){require(passive(s.bindings[j].op),"BRIDGE-02 forbidden binding");mappings[j]=s.bindings[j].op;}
    // Walk accepted corrections backwards to establish historical meaning of
    // each stable K0 binding slot. No discarded or external binding source.
    for(auto it=records.rbegin();it!=records.rend();++it)if(it->kind==Kind::CORRECTION){
        require(it->correction_binding<s.bindings.size()&&passive(it->old_op)&&passive(it->new_op)&&it->old_op!=it->new_op&&mappings[it->correction_binding]==it->new_op,"BRIDGE-02 correction binding chain mismatch");
        mappings[it->correction_binding]=it->old_op;
    }
    // The retained real native paid answer predates every admitted
    // compound demo. Its original binding must agree with the reversed
    // exact correction chain (no teacher truth fed to the learner).
    const fm17::LearningSummary* paid=nullptr;
    std::vector<const fm17::LearningSummary*> native_corrections;
    for(const auto& x:hist.summaries){
        if(x.action=="REQUEST_TEACHING")paid=&x;
        else if(x.action=="CORRECTION")native_corrections.push_back(&x);
    }
    require(paid,"BRIDGE-02 paid native answer history missing");
    bool paid_mapping=false;
    for(std::size_t j=0;j<s.bindings.size();++j)
        if(s.bindings[j].phrase==paid->phrase&&fm17::op_name(mappings[j])==paid->new_op)paid_mapping=true;
    require(paid_mapping,"BRIDGE-02 paid native binding provenance mismatch");
    unsigned last_gen=0,last_slot=0,last_arrivals=0,corrections=0,epoch_switches=0;
    std::array<unsigned,3> attempted{},accepted{};
    std::array<unsigned,fm17::MAX_BINDINGS> current_uses{},current_successes{};
    std::string_view prior_epoch;
    for(std::size_t i=0;i<records.size();++i){
        const auto& r=records[i];require(r.original_epoch_size<=r.original_epoch.size()&&epoch_token(r.origin_epoch()),"BRIDGE-02 invalid evidence origin epoch");
        const auto origin=r.origin_epoch();
        require(r.id==i+1&&r.generation_before>=last_gen&&r.generation_before<generation&&r.generation_after==r.generation_before+1&&
            r.observed_slot>=last_slot&&r.observed_arrivals>=last_arrivals&&r.observed_arrivals<=o.seen_arrivals()&&r.observed_slot<=o.current_slot()&&
            r.observed_slot==q.spent+pop(o.attempted_mask()&prefix(r.observed_arrivals)),"BRIDGE-02 evidence sequence/generation/chronology mismatch");
        require((origin==o.context())==(r.generation_before>=epoch_generation),"BRIDGE-02 original epoch/current boundary mismatch");
        if(i&&origin!=prior_epoch){
            require(r.generation_before>last_gen,"BRIDGE-02 origin change without generation boundary");
            for(std::size_t j=0;j<i;++j)require(records[j].origin_epoch()!=origin,"BRIDGE-02 reused historical epoch block");
            ++epoch_switches;
        }
        require(r.generation_before>=i+epoch_switches&&epoch_switches<=boundaries&&r.mask_before==learner.candidate_mask(),"BRIDGE-02 record pre-mask/boundary mismatch");
        if(r.kind==Kind::DEMO){
            // Historical scope is reconstructed from the native final exact
            // slots and reverse/forward accepted correction chain, not from
            // the currently executable scope or a supplied hypothesis.
            std::array<unsigned,3> historical_scope{};
            for(std::size_t j=0;j<s.bindings.size();++j)++historical_scope[op_index(mappings[j])];
            require(s.bindings.size()==3&&historical_scope[0]==1&&historical_scope[1]==1&&historical_scope[2]==1&&r.generation_before>=i+epoch_switches+3u,"BRIDGE-02 historical demo had incomplete/duplicate binding scope");
            require(r.token1<3&&r.token2<3&&!r.correction_summary_serial&&r.actual[0].slot>last_slot&&r.actual[0].work_id>last_arrivals&&
                unsigned(r.actual[0].slot)+1==r.actual[1].slot&&unsigned(r.actual[0].work_id)+1==r.actual[1].work_id&&
                r.actual[1].slot==r.observed_slot&&r.actual[1].work_id==r.observed_arrivals,"BRIDGE-02 incomplete/out-of-order two-attempt record");
            for(const auto& a:r.actual){
                require(a.work_id&&a.work_id<=r.observed_arrivals&&a.slot==q.spent+pop(o.attempted_mask()&prefix(a.work_id))&&a.binding_index<s.bindings.size()&&passive(a.op)&&mappings[a.binding_index]==a.op&&
                    r.generation_before>=i+epoch_switches+a.binding_index+1u&&
                    (a.outcome==Functional::ACCEPTED||a.outcome==Functional::UNKNOWN),"BRIDGE-02 historical primitive identity/op invalid");
                const auto m=bit(a.work_id);const bool ok=a.outcome==Functional::ACCEPTED;
                require((a.op!=fm17::Op::STATUS||ok)&&m&&(o.known_mask()&m)&&(o.attempted_mask()&m)&&!(o.expired_mask()&m)&&bool(o.valid_mask()&m)==ok,"BRIDGE-02 evidence is not actual own native attempted/valid work");
                const auto recent_start=o.seen_arrivals()-o.recent().size();
                if(a.work_id>recent_start)require(o.recent()[a.work_id-recent_start-1]==s.bindings[a.binding_index].phrase,"BRIDGE-02 retained native phrase provenance mismatch");
                ++attempted[op_index(a.op)];accepted[op_index(a.op)]+=ok?1u:0u;
                ++current_uses[a.binding_index];current_successes[a.binding_index]+=ok?1u:0u;
            }
            require(learner.add_demo({r.token1,r.token2},{r.actual[0].op,r.actual[1].op})&&
                r.mask_after==learner.candidate_mask()&&r.transition==change(r.mask_before,r.mask_after),"BRIDGE-02 impossible receipt-derived candidate/transition");
        }else if(r.kind==Kind::CORRECTION){
            require(s.bindings.size()==3&&r.transition==Transition::CORRECTION&&r.mask_after==0x0fff&&r.correction_binding<s.bindings.size()&&
                r.generation_before>=i+epoch_switches+r.correction_binding+1u&&passive(r.old_op)&&passive(r.new_op)&&r.old_op!=r.new_op&&
                mappings[r.correction_binding]==r.old_op&&r.correction_summary_serial>paid->serial&&corrections<native_corrections.size()&&r.correction_summary_serial==native_corrections[corrections]->serial,"BRIDGE-02 invalid correction generation or source");
            const auto& a=*native_corrections[corrections];const auto& b=s.bindings[r.correction_binding];
            require(a.serial==r.correction_summary_serial&&a.action=="CORRECTION"&&a.response=="corrected"&&a.phrase==b.phrase&&
                a.old_op==fm17::op_name(r.old_op)&&a.new_op==fm17::op_name(r.new_op)&&a.question_id.empty()&&!a.cost,"BRIDGE-02 native correction receipt mismatch");
            mappings[r.correction_binding]=r.new_op;current_uses[r.correction_binding]=0;current_successes[r.correction_binding]=0;++corrections;
            // Reconstruct this stage boundary only after the exact actual
            // native correction source and its genuine generation validated.
            const std::array<std::string_view,3> names{{learner.token_name(0),learner.token_name(1),learner.token_name(2)}};
            compose_01::Learner fresh(names);require(r.mask_after==fresh.candidate_mask(),"BRIDGE-02 invalid correction reset prior");learner=std::move(fresh);
        }else throw std::runtime_error("BRIDGE-02 unknown record kind");
        out.records_[out.count_++]=r;last_gen=r.generation_after;last_slot=r.observed_slot;last_arrivals=r.observed_arrivals;prior_epoch=origin;
    }
    require(epoch_switches+(!records.empty()&&prior_epoch!=o.context()?1u:0u)<=boundaries&&native_corrections.size()==corrections&&!hist.dropped,"BRIDGE-02 incomplete own correction/boundary provenance");
    for(std::size_t j=0;j<3;++j){const auto& h=hist.functions[j];require(!h.rejected&&(j!=0||h.attempts==h.successes)&&attempted[j]<=h.attempts&&accepted[j]<=h.successes&&attempted[j]-accepted[j]<=h.unresolved,"BRIDGE-02 native operation history insufficient for evidence");}
    for(std::size_t j=0;j<s.bindings.size();++j){const auto& b=s.bindings[j];require(mappings[j]==b.op&&current_uses[j]<=b.uses&&current_successes[j]<=b.successes&&current_uses[j]-current_successes[j]<=b.unresolved,"BRIDGE-02 native binding history insufficient for evidence");}
    out.boundaries_=boundaries;out.epoch_generation_=epoch_generation;blank=std::move(learner);return out;
}
void Ledger::validate(const nc32::Owner& o,const compose_01::Learner& current,unsigned generation) const{
    require(matches(o),"BRIDGE-02 ledger/native owner or current epoch mismatch");
    const std::array<std::string_view,3> tokens{{current.token_name(0),current.token_name(1),current.token_name(2)}};
    compose_01::Learner derived(tokens);const std::vector<Record> records(records_.begin(),records_.begin()+count_);
    const auto rebuilt=restore(o,derived,records,generation,boundaries_,epoch_generation_);
    require(rebuilt.invalidated()==invalidated()&&rebuilt.last_correction_id()==last_correction_id()&&rebuilt.historical_demo_count()==historical_demo_count()&&rebuilt.current_demo_count()==current_demo_count()&&derived.demonstration_count()==current.demonstration_count()&&derived.candidate_mask()==current.candidate_mask(),"BRIDGE-02 live finite state disagrees with actual retained evidence");
    for(std::uint8_t a=0;a<3;++a)for(std::uint8_t b=0;b<3;++b){
        require(same_prediction(derived.exact({a,b}),current.exact({a,b}))&&same_prediction(derived.prediction({a,b}),current.prediction({a,b})),"BRIDGE-02 live derived capabilities inconsistent");
    }
}
}
