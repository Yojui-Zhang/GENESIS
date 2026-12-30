#include "controller.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
#include <tuple>
#include <utility>

namespace nc30 {
namespace {
constexpr unsigned slot_limit=24, arrival_limit=48;
constexpr std::size_t queue_limit=6,recent_limit=12,phrase_limit=256,management_limit=8192,scratch_charge=1024;
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
bool passive(fm17::Op op) noexcept {
    return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;
}
bool valid_phrase_bound(const std::string& p) noexcept {
    return !p.empty()&&p.size()<=phrase_limit&&p.find_first_not_of(' ')!=std::string::npos;
}
const fm17::Commit deny_source=[](const nc16::InquiryDecision&,const nc15::BeliefView&,unsigned){return false;};
StepReceipt rejected(Action action,const char* why) {
    StepReceipt r;r.accepted=false;r.action=action;r.reason=why;return r;
}
}
const char* action_name(Action a) noexcept {
    switch(a){case Action::WORK:return "WORK";case Action::TEACH:return "TEACH";case Action::WAIT:return "WAIT";}
    return "INVALID";
}
Controller::Controller(std::string owner,std::string epoch,const std::vector<std::pair<std::string,fm17::Op>>& initial)
    :state_(fm17::create_individual(owner,true)) {
    require(owner=="A"||owner=="B","NC30 fixed independent owner must be A or B");
    require(initial.size()==3,"NC30 exactly three initial explicit mappings required");
    std::array<bool,3> ops{};
    for(const auto& binding:initial){
        require(passive(binding.second)&&valid_phrase_bound(binding.first),"NC30 initial mapping must be passive and bounded");
        const auto i=static_cast<std::size_t>(binding.second);
        require(i<ops.size()&&!ops[i],"NC30 exactly one initial mapping per passive operation");
        ops[i]=true;
    }
    queue_.reserve(queue_limit);recent_.reserve(recent_limit);
    fm17::start_curiosity_session(state_,epoch);
    // Start renewable with zero actual granted resource; only the shared
    // pool can route a subsequent explicit actual grant in the formal run.
    require(state_.curiosity.total_granted==0&&state_.curiosity.remaining==0,"NC30 native start must not pregrant resource");
    require(fm17::curiosity_enable(state_,true)=="accepted","NC30 actual curiosity enable rejected");
    require(fm17::set_activity(state_,true)=="accepted","NC30 actual activity enable rejected");
    for(const auto& binding:initial)
        require(fm17::teach(state_,binding.first,binding.second,false)=="accepted","NC30 actual explicit initial teaching rejected");
    check_bounds();
}
Controller::Controller(const Controller& other)
    :state_(other.state_),queue_(other.queue_),recent_(other.recent_),
     slot_(other.slot_),arrivals_(other.arrivals_),in_slot_(other.in_slot_),open_(other.open_),acted_(other.acted_) {
    queue_.reserve(queue_limit);recent_.reserve(recent_limit);
    check_bounds();
}
Controller& Controller::operator=(const Controller& other) {
    if(this!=&other){Controller candidate(other);*this=std::move(candidate);}return *this;
}
std::size_t Controller::management_bytes() const noexcept {
    // Bound allocated vector buffers and string capacities conservatively
    // (including inline string content), Own size separate.
    std::size_t bytes=sizeof(*this)-sizeof(state_)+queue_.capacity()*sizeof(Work)+
        recent_.capacity()*sizeof(std::string)+scratch_charge;
    for(const auto& r:queue_)bytes+=r.phrase.capacity()+1;
    for(const auto& p:recent_)bytes+=p.capacity()+1;
    return bytes;
}
void Controller::check_bounds() const {
    const auto& c=state_.curiosity;
    require(queue_.size()<=queue_limit&&recent_.size()<=recent_limit&&management_bytes()<=management_limit&&
            own_bytes()<=fm17::PRIVATE_LIMIT,"NC30 bounded session or management capacity exceeded");
    require((state_.identity=="A"||state_.identity=="B")&&c.renewable&&c.total_granted<=4&&
            c.spent<=c.total_granted&&c.remaining==c.total_granted-c.spent&&c.remaining<=1&&c.serial==c.spent&&
            state_.activity.operations==c.spent&&state_.sequence==0&&state_.evidence_order==0&&state_.experiences.empty()&&
            !state_.goal.active&&!state_.goal.used&&!state_.goal.budget&&!state_.pending&&state_.memory_policy==fm17::MemoryPolicy::K0,
            "NC30 unexpected grant, world/source effect, or native state");
    require(slot_<=slot_limit&&arrivals_<=arrival_limit&&in_slot_<=2&&
            (slot_==0?arrivals_==0:arrivals_==2*(slot_-1)+in_slot_),"NC30 external arrival chronology invalid");
    for(const auto& job:queue_)
        require(job.id>0&&job.id<=arrivals_&&job.arrived>0&&job.arrived<=slot_&&job.due==job.arrived+2&&
                job.due>=slot_&&passive(job.op)&&valid_phrase_bound(job.phrase),"NC30 private work queue invalid");
}
void Controller::open_slot(unsigned slot) {
    require(!open_&&slot==slot_+1&&slot<=slot_limit,"NC30 invalid prospective opportunity chronology");
    check_bounds();
    // The preceding expire() removed every due job, even for WAIT.
    for(const auto& w:queue_)require(w.due>=slot,"NC30 overdue work cannot enter new opportunity");
    slot_=slot;in_slot_=0;open_=true;acted_=false;
}
std::string Controller::respond(const std::string& id,const std::string& response,fm17::Op op) {
    // The external driver owns the due time. This boundary admits only the
    // current exact paid ID at the beginning of a real open opportunity.
    if(!open_||acted_||in_slot_||id.empty()||id!=state_.curiosity.pending_id||
       (response!="answer"&&response!="decline")||(response=="answer"&&!passive(op)))return "rejected";
    check_bounds();
    const auto status=fm17::respond(state_,id,response,response=="answer"?op:fm17::Op::STATUS);
    check_bounds();return status;
}
ObservationReceipt Controller::observe(unsigned id,const std::string& phrase) {
    require(open_&&!acted_&&in_slot_<2&&id==arrivals_+1&&id<=arrival_limit&&valid_phrase_bound(phrase),
            "NC30 invalid external observation chronology or phrase bound");
    check_bounds();
    // Allocate external queue/recent value copies before calling native.
    // Each actual phrase enters the recent window once, even unknown,
    // refused, already learned, or native admission-limited.
    std::string recent_phrase=phrase;
    Work job{id,slot_,slot_+2,phrase,fm17::Op::STATUS};
    fm17::Op mapped=fm17::Op::STATUS;
    const bool lookup_before=fm17::lookup(state_,phrase,mapped);
    if(lookup_before)require(passive(mapped)&&queue_.size()<queue_limit,"NC30 known work outside passive/genuine queue bounds");
    ObservationReceipt result;result.id=id;result.slot=slot_;result.phrase=phrase;
    result.native=fm17::encounter(state_,phrase,fm17::LearningPolicy::NEVER);
    result.known=result.native.action=="EXECUTE_KNOWN";
    require(result.known==lookup_before&&result.native.action!="REQUEST_TEACHING"&&
            result.native.budget_before==result.native.budget_after,"NC30 native encounter/known mismatch or implicit spend");
    if(result.known){
        require(fm17::lookup(state_,phrase,mapped)&&passive(mapped),"NC30 known native mapping absent or sensitive");
        job.op=mapped;result.op=mapped;result.due=job.due;
        queue_.push_back(std::move(job));
    }
    if(recent_.size()==recent_limit)recent_.erase(recent_.begin());
    recent_.push_back(std::move(recent_phrase));
    ++arrivals_;++in_slot_;
    check_bounds();return result;
}
View Controller::view() const {
    require(open_&&!acted_&&in_slot_==2,"NC30 activity view requires two arrived inputs and unused opportunity");
    check_bounds();
    View v;v.slot=slot_;v.queue_count=static_cast<unsigned>(queue_.size());
    v.remaining=state_.curiosity.remaining;v.spent=state_.curiosity.spent;
    for(const auto& w:queue_)if(w.due==slot_)++v.due_now;
    const auto front=std::min_element(queue_.begin(),queue_.end(),[](const Work& a,const Work& b){
        return std::tie(a.due,a.id)<std::tie(b.due,b.id);
    });
    if(front!=queue_.end()){v.work=*front;v.work_legal=true;}
    const auto next=fm17::decide_next(state_,fm17::ActivityPolicy::FREQUENCY);
    require(next.action!="VERIFY_GOAL","NC30 no source/VERIFY goal permitted");
    if(next.action=="REQUEST_TEACHING"){
        v.teach_legal=true;v.teach_phrase=next.phrase;
        v.recent_count=static_cast<unsigned>(std::count(recent_.begin(),recent_.end(),v.teach_phrase));
    }
    return v;
}
StepReceipt Controller::act(Action action) {
    if(!open_||acted_||in_slot_!=2)return rejected(action,"no unused current opportunity after two observations");
    const auto v=view();
    const auto required=v.work_legal?Action::WORK:v.teach_legal?Action::TEACH:Action::WAIT;
    if(action!=required)return rejected(action,"NC30 fixed internal B2 activity order requires current legal work first");
    if(action==Action::WORK){
        if(!v.work_legal)return rejected(action,"no legal known queued work");
        const auto it=std::find_if(queue_.begin(),queue_.end(),[&](const Work& w){return w.id==v.work.id;});
        fm17::Op actual=fm17::Op::STATUS;
        if(it==queue_.end()||it->due<slot_||!passive(it->op)||!fm17::lookup(state_,it->phrase,actual)||actual!=it->op)
            return rejected(action,"queued mapping no longer uniquely lawful");
        StepReceipt result;result.action=action;result.work_id=it->id;result.phrase=it->phrase;result.op=it->op;
        // One actual passive dispatch, exactly once. An accepted native
        // receipt is not a confirmed world effect. UNKNOWN/failure remains
        // an attempted work, removed from queue (never implicitly retried).
        result.functional=fm17::execute(state_,it->op,"",deny_source);
        fm17::record_outcome(state_,it->op,it->phrase,result.functional);
        queue_.erase(it);acted_=true;result.accepted=true;
        result.reason="one actual passive work attempted in its opportunity";
        check_bounds();return result;
    }
    if(action==Action::TEACH){
        if(!v.teach_legal)return rejected(action,"no lawful existing teaching request");
        const auto decision=fm17::decide_next(state_,fm17::ActivityPolicy::FREQUENCY);
        if(decision.action!="REQUEST_TEACHING"||decision.phrase!=v.teach_phrase)
            return rejected(action,"stale native activity request");
        const auto receipt=fm17::apply_activity(state_,decision,"",deny_source);
        if(receipt.status!="accepted"||!receipt.progressed)
            return rejected(action,"native existing teaching request was rejected");
        StepReceipt result;result.action=action;result.phrase=decision.phrase;result.learning=receipt.learning;
        require(result.learning.action=="REQUEST_TEACHING"&&!result.learning.question_id.empty()&&
                result.learning.phrase==v.teach_phrase&&result.learning.budget_before==v.remaining&&
                result.learning.budget_before==result.learning.budget_after+1,
                "NC30 actual paid request receipt inconsistent");
        acted_=true;result.accepted=true;result.reason=receipt.reason;
        check_bounds();return result;
    }
    if(action==Action::WAIT){
        StepReceipt result;result.action=action;result.accepted=true;
        result.reason="current opportunity consumed without execution or spending";
        acted_=true;check_bounds();return result;
    }
    return rejected(action,"unsupported activity action");
}
std::vector<Work> Controller::expire() {
    require(open_&&acted_&&in_slot_==2,"NC30 expire requires exactly one consumed real opportunity");
    check_bounds();
    std::vector<Work> expired;expired.reserve(queue_.size());
    for(auto it=queue_.begin();it!=queue_.end();){
        if(it->due==slot_){expired.push_back(std::move(*it));it=queue_.erase(it);}
        else ++it;
    }
    open_=false;check_bounds();return expired;
}

const char* signal_name(NeedSignal s) noexcept {
    switch(s){case NeedSignal::NONE:return "NONE";case NeedSignal::REQUEST:return "REQUEST";case NeedSignal::REPEATED:return "REPEATED";}
    return "INVALID";
}
bool Controller::can_receive() const {
    if(!open_||acted_||in_slot_!=2)return false;
    check_bounds();
    const auto& c=state_.curiosity;
    // Need-independent lawful explicit grant admission used by B0 (NONE is
    // a valid reservation recipient). No environment or other owner input.
    return c.enabled&&state_.activity.enabled&&!state_.pending&&!c.epoch.empty()&&c.renewable&&
           c.total_granted<4&&c.remaining==0&&c.pending_id.empty()&&c.pending_phrase.empty();
}
NeedSignal Controller::signal() const {
    if(!can_receive())return NeedSignal::NONE;
    bool eligible=false;
    for(const auto& n:state_.curiosity.needs){
        if((n.state!="unresolved"&&n.state!="expired")||!n.seen||!n.first_seen)continue;
        fm17::Op op=fm17::Op::STATUS;
        if(fm17::lookup(state_,n.phrase,op)||!fm17::memory_can_learn(state_,n.phrase))continue;
        // Read-only native admission forecast for an observed need. No
        // temporary or actual grant, guessed mapping, spend or encounter.
        if(n.seen>=2)return NeedSignal::REPEATED;
        eligible=true;
    }
    return eligible?NeedSignal::REQUEST:NeedSignal::NONE;
}
std::string Controller::grant_one(const std::string& expected_owner) {
    if(expected_owner!=identity()||!can_receive())return "rejected";
    const auto before=state_.curiosity.total_granted;
    const auto spent=state_.curiosity.spent;
    const auto result=fm17::grant_curiosity(state_,expected_owner,1);
    if(result=="accepted"){
        require(state_.curiosity.total_granted==before+1&&state_.curiosity.remaining==1&&
                state_.curiosity.spent==spent,"NC30 actual single grant receipt mismatch");
    }else{
        require(result=="rejected"&&state_.curiosity.total_granted==before&&state_.curiosity.remaining==0&&
                state_.curiosity.spent==spent,"NC30 native grant rejection changed resource");
    }
    check_bounds();return result;
}
Action Controller::internal_action() const {
    const auto v=view();
    return v.work_legal?Action::WORK:v.teach_legal?Action::TEACH:Action::WAIT;
}

Pool::Pool(bool reserved):reserved_(reserved){check_bounds();}
void Pool::check_bounds() const {
    const auto& s=state_;
    require(s.unreleased<=4&&s.pool<=4&&s.allocated_a<=4&&s.allocated_b<=4&&
            s.unreleased+s.pool+s.allocated_a+s.allocated_b==4&&
            s.slot<=slot_limit&&s.last_transfer_slot<=s.slot&&logical_bytes()<=2048,
            "NC30 shared pool resource or chronology invariant");
    if(reserved_){
        require(s.reserved_a+s.reserved_b==s.pool&&s.reserved_a+s.allocated_a<=2&&
                s.reserved_b+s.allocated_b<=2,"NC30 fixed reservation identity invariant");
    }else{
        require(!s.reserved_a&&!s.reserved_b,"NC30 dynamic pool has no reserved stock");
    }
}
void Pool::release(unsigned slot) {
    check_bounds();
    require(slot==state_.slot+1&&slot<=slot_limit,"NC30 invalid/repeated shared release opportunity");
    // Fixed total four, no autonomous replenishment. One stock release at
    // each listed slot; all unused stock survives for later legal allocation.
    const bool issue=slot==2||slot==6||slot==10||slot==14;
    if(issue)require(state_.unreleased>0,"NC30 source stock exhausted prematurely");
    state_.slot=slot;
    if(issue){
        --state_.unreleased;++state_.pool;
        if(reserved_){
            if(slot==2||slot==10)++state_.reserved_a;
            else ++state_.reserved_b;
        }
    }
    check_bounds();
}
bool Pool::available(unsigned index) const noexcept {
    if(index>1||!state_.slot||!state_.pool||state_.last_transfer_slot==state_.slot)return false;
    return !reserved_||(index==0?state_.reserved_a:state_.reserved_b)>0;
}
bool Pool::transfer(unsigned index,Controller& recipient) {
    check_bounds();
    if(!available(index)||recipient.current_slot()!=state_.slot)return false;
    const char* owner=index==0?"A":"B";
    const auto allocated=index==0?state_.allocated_a:state_.allocated_b;
    if(recipient.identity()!=owner||!recipient.can_receive()||
       recipient.state().curiosity.total_granted!=allocated)return false;
    // All checks precede the actual native transfer. On native rejection
    // the shared stock/ownership ledger is untouched. Accepted primitive
    // decrements below cannot fail, allocate, or reach another owner.
    if(recipient.grant_one(owner)!="accepted")return false;
    --state_.pool;
    if(index==0){
        ++state_.allocated_a;if(reserved_)--state_.reserved_a;
    }else{
        ++state_.allocated_b;if(reserved_)--state_.reserved_b;
    }
    state_.last_transfer_slot=state_.slot;
    check_bounds();return true;
}
} // namespace nc30
