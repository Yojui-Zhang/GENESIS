#include "controller.hpp"
#include <algorithm>
#include <stdexcept>
#include <tuple>
#include <utility>

namespace nc32 {
namespace {
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
bool passive(fm17::Op op) noexcept{return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;}
std::uint64_t bit(unsigned id){require(id>0&&id<=ARRIVAL_LIMIT,"NC32 invalid historical arrival ID");return std::uint64_t{1}<<(id-1);}
unsigned pop(std::uint64_t x) noexcept{unsigned n=0;while(x){x&=x-1;++n;}return n;}
std::uint64_t prefix(unsigned n){require(n<=ARRIVAL_LIMIT,"NC32 arrival prefix exceeds cap");return (std::uint64_t{1}<<n)-1;}
const fm17::Commit deny_source=[](const nc16::InquiryDecision&,const nc15::BeliefView&,unsigned){return false;};
StepReceipt idle(const char* why){StepReceipt r;r.reason=why;return r;}
}
Owner::Owner(const std::string& id,const std::string& epoch,const std::string& display_name,LifetimeProfile profile):native_(fm17::create_individual(id,true)),display_name_(display_name.empty()?id:display_name),profile_(profile){
    queue_.reserve(QUEUE_LIMIT);recent_.reserve(RECENT_LIMIT);
    fm17::start_curiosity_session(native_,epoch);
    require(fm17::curiosity_enable(native_,true)=="accepted"&&fm17::set_activity(native_,false)=="accepted","NC32 native initial state rejected");
    check_bounds();
}
Owner::Owner(const OwnerSnapshot& s):native_(s.native),queue_(s.queue),recent_(s.recent),slot_(s.slot),arrivals_(s.arrivals),
    known_mask_(s.known_mask),attempted_mask_(s.attempted_mask),valid_mask_(s.valid_mask),expired_mask_(s.expired_mask),display_name_(s.display_name),profile_(s.profile),retired_(s.retired){
    queue_.reserve(QUEUE_LIMIT);recent_.reserve(RECENT_LIMIT);check_bounds();
}
Owner::Owner(const Owner& x):native_(x.native_),queue_(x.queue_),recent_(x.recent_),slot_(x.slot_),arrivals_(x.arrivals_),
    known_mask_(x.known_mask_),attempted_mask_(x.attempted_mask_),valid_mask_(x.valid_mask_),expired_mask_(x.expired_mask_),needs_expire_(x.needs_expire_),display_name_(x.display_name_),profile_(x.profile_),retired_(x.retired_){
    queue_.reserve(QUEUE_LIMIT);recent_.reserve(RECENT_LIMIT);check_bounds();
}
Owner& Owner::operator=(const Owner& x){if(this!=&x){Owner next(x);*this=std::move(next);}return *this;}
std::size_t Owner::management_bytes() const noexcept{
    std::size_t n=sizeof(*this)-sizeof(native_)+queue_.capacity()*sizeof(Work)+recent_.capacity()*sizeof(std::string)+display_name_.capacity()+1+1024;
    for(const auto& w:queue_)n+=w.phrase.capacity()+1;
    for(const auto& p:recent_)n+=p.capacity()+1;
    return n;
}
void Owner::require_closed() const{require(!needs_expire_,"NC32 complete actual expiry boundary first");check_bounds();}
std::uint64_t Owner::local_bit(unsigned global_id) const{
    require(global_id>retired_.arrivals&&global_id<=ARRIVAL_LIMIT,"LIFETIME-01 retired or invalid work ID cannot enter current slice");
    return bit(global_id-retired_.arrivals);
}
void Owner::check_bounds() const{
    const auto& c=native_.curiosity;
    require(profile_==LifetimeProfile::Legacy24||profile_==LifetimeProfile::A26||profile_==LifetimeProfile::B24x2,"invalid fixed native research profile");
    const auto& r=retired_;
    const auto end=opportunity_end();
    const bool research=profile_!=LifetimeProfile::Legacy24;
    require(slot_<=end&&arrivals_<=ARRIVAL_LIMIT,"NC32 chronology bound");
    // Validate the cut and offsets before any shift or subtraction. The
    // current mask slice is real storage, never a cached derived union.
    if(r.switched){
        require(profile_==LifetimeProfile::B24x2&&slot_>=OPPORTUNITY_LIMIT&&r.arrivals>0&&r.arrivals<=arrivals_&&r.arrivals<=ARRIVAL_LIMIT,
                "LIFETIME-01 invalid retired segment boundary");
        require(r.granted==r.spent&&r.granted<=1&&c.total_granted==r.granted&&c.spent==r.spent&&c.observation>=r.observation,
                "LIFETIME-01 retired resource or observation counter mismatch");
        require((r.known_mask&~prefix(r.arrivals))==0&&(r.attempted_mask&~r.known_mask)==0&&(r.valid_mask&~r.attempted_mask)==0&&
                (r.expired_mask&~r.known_mask)==0&&(r.attempted_mask&r.expired_mask)==0&&r.known_mask==(r.attempted_mask|r.expired_mask)&&
                r.observation<=r.arrivals-pop(r.known_mask)&&pop(r.attempted_mask)+r.spent==OPPORTUNITY_LIMIT,
                "LIFETIME-01 retired prefix masks or actual cumulative cut inconsistent");
        require(pop(attempted_mask_)+c.spent-r.spent==slot_-OPPORTUNITY_LIMIT,
                "LIFETIME-01 local opportunities disagree with actual attempts/resources");
    }else require(!r.arrivals&&!r.spent&&!r.granted&&!r.observation&&!r.known_mask&&!r.attempted_mask&&!r.valid_mask&&!r.expired_mask,
                   "LIFETIME-01 unswitched owner has retired authority");
    const auto local_count=arrivals_-r.arrivals;
    require((known_mask_&~prefix(local_count))==0&&(attempted_mask_&~known_mask_)==0&&(valid_mask_&~attempted_mask_)==0&&
            (expired_mask_&~known_mask_)==0&&(attempted_mask_&expired_mask_)==0&&c.observation-r.observation<=local_count-pop(known_mask_),
            "NC32 historical arrival masks/native observation mismatch");
    const auto global_known=known_mask(),global_attempted=attempted_mask(),global_valid=valid_mask(),global_expired=expired_mask();
    require(display_name_.size()<=128&&nc31::valid_input_phrase(display_name_),"NC32 invalid display name");
    require(queue_.size()<=QUEUE_LIMIT&&recent_.size()<=RECENT_LIMIT&&management_bytes()<=MANAGEMENT_LIMIT&&own_bytes()<=fm17::PRIVATE_LIMIT,"NC32 own/management bounds exceeded");
    require(fm17::valid_identity(native_.identity)&&c.renewable&&c.enabled&&!c.epoch.empty()&&c.total_granted<=(research?1u:GRANT_LIMIT)&&c.spent<=c.total_granted&&c.remaining==c.total_granted-c.spent&&c.remaining<=AVAILABLE_LIMIT&&c.serial==c.spent&&native_.activity.operations==c.spent,"NC32 native resource bound/conservation");
    require(native_.sequence==0&&native_.evidence_order==0&&native_.experiences.empty()&&native_.belief.inspected().empty()&&!native_.goal.active&&!native_.goal.used&&!native_.goal.budget&&!native_.pending&&native_.memory_policy==fm17::MemoryPolicy::K0,"NC32 prohibited native source/goal/effect state");
    require(recent_.size()==std::min<std::size_t>(RECENT_LIMIT,arrivals_)&&(!needs_expire_||active()),"NC32 chronology/recent bound");
    require(!research||queue_.size()<=end-slot_,"LIFETIME-01 current opportunity cannot strand queued known work");
    for(const auto& p:recent_)require(nc31::valid_input_phrase(p),"NC32 invalid recent phrase");
    std::uint64_t live=0;unsigned previous_id=0,previous_arrival=0;
    for(const auto& w:queue_){
        require(w.id>previous_id&&w.id>r.arrivals&&w.id<=arrivals_&&w.arrived>=previous_arrival&&w.arrived>(r.switched?OPPORTUNITY_LIMIT:0u)&&w.arrived<=slot_+1&&w.arrived<=end&&w.due==w.arrived+2&&(needs_expire_?w.due>=slot_:w.due>slot_),"NC32 invalid queued work chronology/deadline");
        const auto m=bit(w.id);require((global_known&m)&&!(m&(global_attempted|global_expired|live)),"NC32 historical completed/expired/duplicate work regained");
        fm17::Op op=fm17::Op::STATUS;
        require(passive(w.op)&&nc31::valid_input_phrase(w.phrase)&&fm17::lookup(native_,w.phrase,op)&&op==w.op,"NC32 queued owner binding mismatch");
        if(w.id>arrivals_-recent_.size())require(recent_[w.id-(arrivals_-recent_.size())-1]==w.phrase,"NC32 queued recent source mismatch");
        live|=m;previous_id=w.id;previous_arrival=w.arrived;
    }
    require(live==(global_known&~(global_attempted|global_expired)),"NC32 live mask does not equal owner queue");
    unsigned attempts=0,successes=0;
    for(std::size_t i=0;i<native_.autobiography.functions.size();++i){
        const auto& f=native_.autobiography.functions[i];require((i<3||!f.attempts)&&f.attempts<=end&&f.successes+f.unresolved+f.rejected==f.attempts,"NC32 invalid native function history");attempts+=f.attempts;successes+=f.successes;
    }
    for(const auto& b:native_.bindings)require(passive(b.op)&&b.uses<=end&&b.successes+b.unresolved==b.uses,"NC32 invalid passive binding history");
    require(attempts==pop(global_attempted)&&successes==pop(global_valid)&&native_.memory_clock==attempts&&attempts+c.spent==slot_,"NC32 native function/mask/slot continuity mismatch");
    require(active()||(c.pending_id.empty()&&c.pending_phrase.empty()),"NC32 paused owner may not retain active pending authority");
}
OwnerSnapshot Owner::snapshot() const{require_closed();return {native_,queue_,recent_,slot_,arrivals_,known_mask_,attempted_mask_,valid_mask_,expired_mask_,display_name_,profile_,retired_};}
ObservationReceipt Owner::submit(const std::string& phrase){
    require_closed();require(slot_<opportunity_end()&&arrivals_<ARRIVAL_LIMIT&&nc31::valid_input_phrase(phrase),"NC32 invalid phrase or exhausted arrival/opportunity limit");
    fm17::Op mapped=fm17::Op::STATUS;const bool known=fm17::lookup(native_,phrase,mapped);
    if(known)require(passive(mapped)&&queue_.size()<QUEUE_LIMIT&&
        (profile_==LifetimeProfile::Legacy24||queue_.size()<opportunity_end()-slot_),"NC32 known work queue capacity or passive bound");
    Owner next(*this);ObservationReceipt r;r.id=arrivals_+1;r.slot=slot_+1;r.phrase=phrase;
    r.native=fm17::encounter(next.native_,phrase,fm17::LearningPolicy::NEVER);r.known=r.native.action=="EXECUTE_KNOWN";
    require(r.known==known&&r.native.action!="REQUEST_TEACHING"&&r.native.budget_before==r.native.budget_after,"NC32 implicit request/dispatch or native known mismatch");
    if(known){r.op=mapped;r.due=r.slot+2;next.queue_.push_back({r.id,r.slot,r.due,phrase,mapped});next.known_mask_|=next.local_bit(r.id);}
    if(next.recent_.size()==RECENT_LIMIT)next.recent_.erase(next.recent_.begin());
    next.recent_.push_back(phrase);++next.arrivals_;next.check_bounds();*this=std::move(next);return r;
}
std::string Owner::teach(const std::string& phrase,fm17::Op op,bool correction){
    require_closed();if(!nc31::valid_input_phrase(phrase)||!passive(op)||phrase==native_.curiosity.pending_phrase||
       (correction&&std::any_of(queue_.begin(),queue_.end(),[&](const Work& w){return w.phrase==phrase;})))return "rejected";
    Owner next(*this);if(fm17::teach(next.native_,phrase,op,correction)!="accepted")return "rejected";
    next.check_bounds();*this=std::move(next);return "accepted";
}
std::string Owner::respond(const std::string& qid,const std::string& response,fm17::Op op){
    require_closed();if(qid.empty()||qid!=native_.curiosity.pending_id||(response!="answer"&&response!="decline")||(response=="answer"&&!passive(op)))return "rejected";
    Owner next(*this);if(fm17::respond(next.native_,qid,response,response=="answer"?op:fm17::Op::STATUS)!="accepted")return "rejected";
    next.check_bounds();*this=std::move(next);return "accepted";
}
std::string Owner::grant_one(const std::string& expected){
    require_closed();const auto& c=native_.curiosity;
    if(expected!=identity()||slot_>=opportunity_end()||retired_.switched||
       c.total_granted>=(profile_==LifetimeProfile::Legacy24?GRANT_LIMIT:1u)||c.remaining>=AVAILABLE_LIMIT||!c.pending_id.empty())return "rejected";
    Owner next(*this);if(fm17::grant_curiosity(next.native_,expected,1)!="accepted")return "rejected";
    next.check_bounds();*this=std::move(next);return "accepted";
}
void Owner::pause(const std::string& epoch){require_closed();Owner next(*this);fm17::start_curiosity_session(next.native_,epoch);require(fm17::set_activity(next.native_,false)=="accepted","NC32 native pause rejected");next.check_bounds();*this=std::move(next);}
void Owner::resume(){require_closed();require(profile_==LifetimeProfile::Legacy24||slot_<opportunity_end(),"LIFETIME-01 effective segment horizon completed");Owner next(*this);require(fm17::set_activity(next.native_,true)=="accepted","NC32 native resume rejected");next.check_bounds();*this=std::move(next);}
bool Owner::switch_segment(){
    if(needs_expire_)return false;
    require_closed();const auto& c=native_.curiosity;
    if(profile_!=LifetimeProfile::B24x2||retired_.switched||slot_!=OPPORTUNITY_LIMIT||active()||!queue_.empty()||
       !c.pending_id.empty()||!c.pending_phrase.empty()||c.remaining||c.total_granted!=c.spent)return false;
    Owner next(*this);
    // Capture one real closed prefix, then clear only the current local
    // bit slice. Absolute slot/arrival IDs, native owner/history and resource
    // counters are unchanged. No new grant or work is implicit in a cut.
    next.retired_={true,arrivals_,c.spent,c.total_granted,c.observation,known_mask_,attempted_mask_,valid_mask_,expired_mask_};
    next.known_mask_=next.attempted_mask_=next.valid_mask_=next.expired_mask_=0;
    next.check_bounds();*this=std::move(next);return true;
}
View Owner::view() const{
    require_closed();View v;v.slot=std::min(slot_+1,opportunity_end());v.queue_count=static_cast<unsigned>(queue_.size());v.remaining=native_.curiosity.remaining;v.spent=native_.curiosity.spent;
    if(!active()||slot_>=opportunity_end())return v;
    for(const auto& w:queue_)if(w.due==v.slot)++v.due_now;
    const auto front=std::min_element(queue_.begin(),queue_.end(),[](const Work& a,const Work& b){return std::tie(a.due,a.id)<std::tie(b.due,b.id);});
    if(front!=queue_.end()){v.work_legal=true;v.work=*front;}
    const auto d=fm17::decide_next(native_,fm17::ActivityPolicy::FREQUENCY);require(d.action!="VERIFY_GOAL","NC32 source goal not authorized");
    if(d.action=="REQUEST_TEACHING"){v.teach_legal=true;v.teach_phrase=d.phrase;v.recent_count=static_cast<unsigned>(std::count(recent_.begin(),recent_.end(),v.teach_phrase));}
    return v;
}
StepReceipt Owner::step(){
    const auto v=view();if(!v.work_legal&&!v.teach_legal)return idle(!active()?"activity paused":slot_>=opportunity_end()?"effective opportunity cap reached":"no eligible work or teaching; no clock advance");
    Owner next(*this);StepReceipt r;
    if(v.work_legal){
        const auto it=std::find_if(next.queue_.begin(),next.queue_.end(),[&](const Work& w){return w.id==v.work.id;});
        fm17::Op op=fm17::Op::STATUS;require(it!=next.queue_.end()&&it->arrived<=v.slot&&it->due>=v.slot&&passive(it->op)&&fm17::lookup(next.native_,it->phrase,op)&&op==it->op,"NC32 stale queued work");
        r.action=Action::WORK;r.work_id=it->id;r.phrase=it->phrase;r.op=it->op;
        r.functional=fm17::execute(next.native_,it->op,"",deny_source);
        fm17::record_outcome(next.native_,it->op,it->phrase,r.functional);
        const auto m=next.local_bit(it->id);next.attempted_mask_|=m;if(r.functional.status=="accepted")next.valid_mask_|=m;next.queue_.erase(it);r.reason="one actual passive work attempted";
    }else{
        const auto d=fm17::decide_next(next.native_,fm17::ActivityPolicy::FREQUENCY);
        require(d.action=="REQUEST_TEACHING"&&d.phrase==v.teach_phrase,"NC32 stale teaching request");
        const auto receipt=fm17::apply_activity(next.native_,d,"",deny_source);
        if(receipt.status!="accepted"||!receipt.progressed)return idle("actual existing teaching request rejected");
        r.action=Action::TEACH;r.phrase=d.phrase;r.learning=receipt.learning;r.reason=receipt.reason;
        require(r.learning.action=="REQUEST_TEACHING"&&!r.learning.question_id.empty()&&r.learning.phrase==d.phrase&&r.learning.budget_before==v.remaining&&r.learning.budget_before==r.learning.budget_after+1,"NC32 paid request receipt inconsistency");
    }
    ++next.slot_;next.needs_expire_=true;r.accepted=true;next.check_bounds();*this=std::move(next);return r;
}
std::vector<Work> Owner::expire(){
    require(needs_expire_,"NC32 expiry requires actual accepted step");check_bounds();Owner next(*this);std::vector<Work> expired;expired.reserve(next.queue_.size());
    for(auto it=next.queue_.begin();it!=next.queue_.end();){if(it->due==next.slot_){next.expired_mask_|=next.local_bit(it->id);expired.push_back(std::move(*it));it=next.queue_.erase(it);}else ++it;}
    next.needs_expire_=false;next.check_bounds();*this=std::move(next);return expired;
}
}
