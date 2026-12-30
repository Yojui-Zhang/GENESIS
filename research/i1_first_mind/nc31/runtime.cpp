#include "runtime.hpp"
#include <algorithm>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <utility>
#include <unistd.h>

namespace nc31 {
namespace {
namespace fs=std::filesystem;
constexpr unsigned max_slots=24;
constexpr std::size_t own_cap=32768,management_cap=8192,shared_cap=2048;
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
CommandResult okay(const char* why){return {"accepted",why,false};}
CommandResult reject(std::string why){return {"rejected",std::move(why),false};}
const char* name(std::size_t i){require(i<2,"invalid actor index");return i==0?"A":"B";}
std::size_t index(std::string_view actor){require(actor=="A"||actor=="B","actor must be A or B");return actor=="A"?0u:1u;}
bool passive(fm17::Op op){return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;}
fm17::Op parse(const std::string& text){fm17::Op op;require(fm17::parse_op(text,op)&&passive(op)&&fm17::op_name(op)==text,"expected exact passive operation STATUS, RECALL or EXPLAIN");return op;}
bool token(std::string_view s,std::size_t max,bool colon=false){
    if(s.empty()||s.size()>max)return false;
    for(char c:s)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'||(colon&&c==':')))return false;
    return true;
}
std::string epoch(const std::string& base,std::size_t i){require(token(base,60),"invalid bounded epoch base");return base+"-"+name(i);}
fs::path checkpoint_path(const std::string& filename){
    require(token(filename,128)&&filename!="."&&filename!="..","checkpoint must be a bounded filename in dedicated current directory");
    fs::path p(filename);const auto st=fs::symlink_status(p);
    require(!fs::exists(st)||fs::is_regular_file(st),"checkpoint path is not a regular file");return p;
}
void quote(std::string_view s){
    constexpr char h[]="0123456789abcdef";std::cout<<'"';
    for(unsigned char c:s){if(c=='"'||c=='\\'){std::cout<<'\\'<<static_cast<char>(c);}else if(c<32){std::cout<<"\\u00"<<h[c>>4]<<h[c&15];}else{std::cout<<static_cast<char>(c);}}
    std::cout<<'"';
}
void field(const char* k,std::string_view v){std::cout<<",\""<<k<<"\":";quote(v);}
void num(const char* k,std::uint64_t v){std::cout<<",\""<<k<<"\":"<<v;}
void integer(const char* k,int v){std::cout<<",\""<<k<<"\":"<<v;}
void flag(const char* k,bool v){std::cout<<",\""<<k<<"\":"<<(v?"true":"false");}
void nullfield(const char* k){std::cout<<",\""<<k<<"\":null";}
void begin(const char* k){std::cout<<"{\"kind\":";quote(k);}
void end(){std::cout<<"}\n"<<std::flush;require(bool(std::cout),"actual JSONL stream write failed");}
void work_obj(const Work& w){std::cout<<"{\"id\":"<<w.id;num("arrived",w.arrived);num("due",w.due);field("phrase",w.phrase);field("op",fm17::op_name(w.op));std::cout<<'}';}
void work_array(const std::vector<Work>& w){std::cout<<'[';for(std::size_t i=0;i<w.size();++i){if(i){std::cout<<',';}work_obj(w[i]);}std::cout<<']';}
void strings(const std::vector<std::string>& v){std::cout<<'[';for(std::size_t i=0;i<v.size();++i){if(i){std::cout<<',';}quote(v[i]);}std::cout<<']';}
void native_decision(const fm17::LearningDecision& d){std::cout<<"{\"action\":";quote(d.action);field("reason",d.reason);field("phrase",d.phrase);field("question_id",d.question_id);num("seen",d.seen);num("budget_before",d.budget_before);num("budget_after",d.budget_after);std::cout<<'}';}
void functional(const fm17::Receipt& r){std::cout<<"{\"status\":";quote(r.status);field("operation",r.operation);field("detail",r.detail);field("before_status",r.before_status);field("before_value",r.before_value);field("after_status",r.after_status);field("after_value",r.after_value);field("handle",r.handle);field("source_id",r.source_id);num("cost",r.cost);flag("confirmed",r.confirmed);std::cout<<'}';}
void native_view(const View& v){std::cout<<"{\"slot\":"<<v.slot;flag("work_legal",v.work_legal);flag("teach_legal",v.teach_legal);std::cout<<",\"work\":";if(v.work_legal){work_obj(v.work);}else{std::cout<<"null";}field("teach_phrase",v.teach_phrase);num("due_now",v.due_now);num("recent_count",v.recent_count);num("remaining",v.remaining);num("spent",v.spent);num("queue_count",v.queue_count);std::cout<<'}';}
void resource(const fm17::CuriosityState& q){
    std::cout<<"{\"renewable\":"<<(q.renewable?"true":"false");flag("enabled",q.enabled);num("total_granted",q.total_granted);num("remaining",q.remaining);num("spent",q.spent);num("serial",q.serial);num("observation",q.observation);field("pending_id",q.pending_id);field("pending_phrase",q.pending_phrase);field("epoch",q.epoch);std::cout<<'}';
}
nc30::NeedSignal adapt(NeedSignal s){
    switch(s){case NeedSignal::NONE:return nc30::NeedSignal::NONE;case NeedSignal::REQUEST:return nc30::NeedSignal::REQUEST;case NeedSignal::REPEATED:return nc30::NeedSignal::REPEATED;}
    throw std::runtime_error("invalid actual local need signal");
}
const char* coarse_name(nc30::NeedSignal s){
    switch(s){case nc30::NeedSignal::NONE:return "NONE";case nc30::NeedSignal::REQUEST:return "REQUEST";case nc30::NeedSignal::REPEATED:return "REPEATED";}
    throw std::runtime_error("invalid allocation signal");
}
void booleans(const std::array<bool,2>& b){std::cout<<'['<<(b[0]?"true":"false")<<','<<(b[1]?"true":"false")<<']';}
void allocation_view(const nc30::AllocationView& v){
    std::cout<<"{\"slot\":"<<v.slot<<",\"can_receive\":";booleans(v.can_receive);std::cout<<",\"available\":";booleans(v.available);std::cout<<",\"signals\":[";quote(coarse_name(v.signals[0]));std::cout<<',';quote(coarse_name(v.signals[1]));std::cout<<"],\"allocated\":["<<v.allocated[0]<<','<<v.allocated[1]<<"]}";
}
}
Runtime::Pair::Pair(Controller a,Controller b,Pool p,bool reserve,int tie)
    :actors{{std::move(a),std::move(b)}},pool(std::move(p)),reserved(reserve),allocator(reserve?nc30::Kind::B0:nc30::Kind::B1,tie){}
Runtime::Pair::Pair(const PairSnapshot& s):Pair(Controller(s.a),Controller(s.b),Pool(s.reserved,s.pool),s.reserved,s.tie_priority){}
std::size_t Runtime::Buffer::logical_bytes() const noexcept{
    std::size_t bytes=sizeof(*this);
    for(const auto& p:arrivals)bytes+=p.capacity()+1;
    for(const auto& r:responses)bytes+=r.question_id.capacity()+1;
    return bytes;
}
bool Runtime::buffered() const noexcept{
    return buffers_[0].arrival_count||buffers_[1].arrival_count||buffers_[0].response_count||buffers_[1].response_count;
}
bool Runtime::active() const {return pair_&&pair_->actors[0].state().activity.enabled&&pair_->actors[1].state().activity.enabled;}
void Runtime::validate_pair(const Pair& p) const{
    const auto& a=p.actors[0];const auto& b=p.actors[1];const auto l=p.pool.ledger();
    require(a.identity()=="A"&&b.identity()=="B"&&a.context()!=b.context()&&!a.slot_open()&&!b.slot_open()&&a.current_slot()==b.current_slot()&&a.current_slot()==l.slot&&l.slot<=max_slots&&a.state().activity.enabled==b.state().activity.enabled,"invalid closed own pair state");
    const auto& qa=a.state().curiosity;const auto& qb=b.state().curiosity;
    require(l.allocated_a==qa.total_granted&&l.allocated_b==qb.total_granted&&qa.remaining+qa.spent==qa.total_granted&&qb.remaining+qb.spent==qb.total_granted&&l.unreleased+l.pool+qa.remaining+qb.remaining+qa.spent+qb.spent==4&&p.pool.logical_bytes()+p.allocator.logical_bytes()<=shared_cap,"actual shared and private resource conservation failed");
    for(std::size_t i=0;i<2;++i)require(p.actors[i].own_bytes()<=own_cap&&p.actors[i].management_bytes()+buffers_[i].logical_bytes()<=management_cap,"own or buffered activity capacity exceeded");
}
PairSnapshot Runtime::snapshot() const{
    require(pair_&&!buffered(),"clean closed runtime required for checkpoint");validate_pair(*pair_);
    return {pair_->actors[0].snapshot(),pair_->actors[1].snapshot(),pair_->pool.ledger(),pair_->reserved,pair_->allocator.tie_priority()};
}
void Runtime::event(const char* k,unsigned slot) const{begin(k);num("command_id",command_id_);num("pid",static_cast<unsigned>(::getpid()));num("slot",slot);}
void Runtime::actor_event(const char* k,const Controller& c,unsigned slot) const{event(k,slot);field("actor",c.identity());field("owner",c.identity());field("context",c.context());}
void Runtime::pool_state(const Pair& p) const{
    const auto l=p.pool.ledger();std::cout<<"{\"unreleased\":"<<l.unreleased;num("pool",l.pool);num("reserved_a",l.reserved_a);num("reserved_b",l.reserved_b);num("allocated_a",l.allocated_a);num("allocated_b",l.allocated_b);num("slot",l.slot);num("last_transfer_slot",l.last_transfer_slot);num("pool_bytes",p.pool.logical_bytes());num("allocator_bytes",p.allocator.logical_bytes());num("shared_bytes",p.pool.logical_bytes()+p.allocator.logical_bytes());std::cout<<'}';
}
void Runtime::actor_state(const Controller& c,std::size_t i) const{
    const auto& s=c.state();const auto& q=s.curiosity;const auto mg=c.management_bytes()+buffers_[i].logical_bytes();
    require(c.own_bytes()<=own_cap&&mg<=management_cap,"actual actor snapshot exceeds local capacity");
    std::cout<<"{\"slot\":"<<c.current_slot();num("seen_arrivals",c.seen_arrivals());num("arrivals_in_slot",c.arrivals_in_slot());flag("slot_open",c.slot_open());flag("acted",c.acted());num("own_bytes",c.own_bytes());num("controller_management_bytes",c.management_bytes());num("buffer_bytes",buffers_[i].logical_bytes());num("management_bytes",mg);num("policy_bytes",0);num("combined_management_bytes",mg);
    num("known_mask",c.known_mask());num("attempted_mask",c.attempted_mask());num("valid_mask",c.valid_mask());num("expired_mask",c.expired_mask());
    num("sequence",s.sequence);num("evidence_order",s.evidence_order);num("experience_count",s.experiences.size());flag("goal_active",s.goal.active);flag("native_pending_effect",s.pending);num("memory_clock",s.memory_clock);std::cout<<",\"resource\":";resource(q);
    flag("activity_enabled",s.activity.enabled);num("activity_operations",s.activity.operations);num("autobio_serial",s.autobiography.serial);num("autobio_dropped",s.autobiography.dropped);num("autobio_count",s.autobiography.summaries.size());
    std::cout<<",\"functions\":[";for(std::size_t j=0;j<s.autobiography.functions.size();++j){if(j){std::cout<<',';}const auto& f=s.autobiography.functions[j];std::cout<<"{\"op\":";quote(fm17::op_name(static_cast<fm17::Op>(j)));num("attempts",f.attempts);num("successes",f.successes);num("unresolved",f.unresolved);num("rejected",f.rejected);field("last",f.last);std::cout<<'}';}
    std::cout<<"],\"bindings\":[";for(std::size_t j=0;j<s.bindings.size();++j){if(j){std::cout<<',';}const auto& b=s.bindings[j];std::cout<<"{\"phrase\":";quote(b.phrase);field("op",fm17::op_name(b.op));num("uses",b.uses);num("successes",b.successes);num("unresolved",b.unresolved);num("last_used",b.last_used);flag("protected",b.protected_binding);std::cout<<'}';}
    std::cout<<"],\"needs\":[";for(std::size_t j=0;j<q.needs.size();++j){if(j){std::cout<<',';}const auto& n=q.needs[j];std::cout<<"{\"phrase\":";quote(n.phrase);field("state",n.state);num("seen",n.seen);num("first_seen",n.first_seen);num("last_seen",n.last_seen);std::cout<<'}';}
    std::cout<<"],\"queue\":";work_array(c.queue());std::cout<<",\"recent\":";strings(c.recent());
    std::cout<<",\"autobiography\":[";for(std::size_t j=0;j<s.autobiography.summaries.size();++j){if(j){std::cout<<',';}const auto& x=s.autobiography.summaries[j];std::cout<<"{\"serial\":"<<x.serial;num("cost",x.cost);field("phrase",x.phrase);field("question_id",x.question_id);field("action",x.action);field("response",x.response);field("old_op",x.old_op);field("new_op",x.new_op);field("reason",x.reason);std::cout<<'}';}
    std::cout<<"],\"experiences\":[";for(std::size_t j=0;j<s.experiences.size();++j){if(j){std::cout<<',';}const auto& x=s.experiences[j];std::cout<<"{\"sequence\":"<<x.sequence;field("operation",x.operation);field("outcome",x.outcome);field("detail",x.detail);std::cout<<'}';}
    std::cout<<']';field("last_reason",s.last_reason);field("memory_policy",fm17::memory_policy_name(s.memory_policy));num("belief_count",s.belief.inspected().size());std::cout<<",\"goal\":{\"scope\":";quote(s.goal.scope);field("key",s.goal.key);num("budget",s.goal.budget);flag("active",s.goal.active);flag("used",s.goal.used);std::cout<<"}}";
}
void Runtime::state() const{
    if(!pair_){std::cout<<"null";return;}const auto& p=*pair_;
    std::cout<<"{\"allocator\":";quote(p.reserved?"B0":"B1");num("slot",p.pool.ledger().slot);flag("active",active());integer("tie_priority",p.allocator.tie_priority());std::cout<<",\"pool\":";pool_state(p);
    std::cout<<",\"actors\":[";for(std::size_t i=0;i<2;++i){if(i){std::cout<<',';}const auto& a=p.actors[i];std::cout<<"{\"actor\":";quote(a.identity());field("owner",a.identity());field("context",a.context());std::cout<<",\"state\":";actor_state(a,i);std::cout<<'}';}
    std::cout<<"],\"buffers\":[";for(std::size_t i=0;i<2;++i){if(i){std::cout<<',';}const auto& b=buffers_[i];std::cout<<"{\"actor\":";quote(name(i));std::cout<<",\"arrivals\":[";for(std::size_t j=0;j<b.arrival_count;++j){if(j){std::cout<<',';}quote(b.arrivals[j]);}std::cout<<"],\"responses\":[";for(std::size_t j=0;j<b.response_count;++j){if(j){std::cout<<',';}const auto& r=b.responses[j];std::cout<<"{\"question_id\":";quote(r.question_id);field("response",r.answer?"answer":"decline");if(r.answer){field("op",fm17::op_name(r.op));}else{nullfield("op");}std::cout<<'}';}std::cout<<"]}";}
    std::cout<<"]}";
}
void Runtime::print_result(const std::string& command,const CommandResult& r,unsigned command_id) const{
    begin("result");num("command_id",command_id);num("pid",static_cast<unsigned>(::getpid()));field("command",command);field("status",r.status);field("reason",r.reason);std::cout<<",\"state\":";state();end();
}
void Runtime::advance(){
    auto& p=*pair_;validate_pair(p);const unsigned slot=p.actors[0].current_slot()+1;
    require(active()&&slot<=max_slots&&buffers_[0].arrival_count==2&&buffers_[1].arrival_count==2,"advance without complete actual input");
    for(auto& c:p.actors){c.open_slot(slot);actor_event("slot_open",c,slot);end();}
    // All supplied responses for BOTH actors precede either actor's new
    // arrivals. A stale/foreign question ID is passed to the actual native
    // refusal boundary, never made into a new answer or refunded.
    for(std::size_t i=0;i<2;++i){
        auto& c=p.actors[i];auto& b=buffers_[i];
        for(std::size_t j=0;j<b.response_count;++j){
            const auto& r=b.responses[j];const auto before=c.state().curiosity.spent;
            actor_event("response_commit",c,slot);field("question_id",r.question_id);field("response",r.answer?"answer":"decline");if(r.answer){field("op",fm17::op_name(r.op));}else{nullfield("op");}end();
            const auto status=r.answer?c.respond(r.question_id,"answer",r.op):c.respond(r.question_id,"decline");
            actor_event("response_receipt",c,slot);field("question_id",r.question_id);field("response",r.answer?"answer":"decline");if(r.answer){field("op",fm17::op_name(r.op));}else{nullfield("op");}field("status",status);std::cout<<",\"resource\":";resource(c.state().curiosity);end();
            require((status=="accepted"||status=="rejected")&&c.state().curiosity.spent==before,"actual response refunded or invalid status");
            std::string{}.swap(b.responses[j].question_id);b.responses[j].answer=false;b.responses[j].op=fm17::Op::STATUS;
            require(c.management_bytes()+b.logical_bytes()<=management_cap,"actual response activity capacity exceeded");
        }
        b.response_count=0;
    }
    for(std::size_t i=0;i<2;++i){
        auto& c=p.actors[i];auto& b=buffers_[i];
        for(std::size_t j=0;j<2;++j){
            const auto id=c.seen_arrivals()+1;const auto before=c.state().curiosity.spent;
            actor_event("arrival_commit",c,slot);num("event_id",id);field("phrase",b.arrivals[j]);end();
            const auto r=c.observe(id,b.arrivals[j]);
            actor_event("observation_receipt",c,slot);num("event_id",r.id);field("phrase",r.phrase);flag("known",r.known);if(r.known){field("op",fm17::op_name(r.op));num("due",r.due);}else{nullfield("op");nullfield("due");}std::cout<<",\"native\":";native_decision(r.native);end();
            require(r.id==id&&r.slot==slot&&r.phrase==b.arrivals[j]&&c.state().curiosity.spent==before&&r.native.action!="REQUEST_TEACHING","actual observation chronology/spend violation");
            std::string{}.swap(b.arrivals[j]);
            require(c.management_bytes()+b.logical_bytes()<=management_cap,"actual observation activity capacity exceeded");
        }
        b.arrival_count=0;
    }
    // Explicit operator-supplied complete slot, no wall clock or autonomous
    // grant. Coarse own signals only are adapted to the unchanged NC30 B0/B1.
    event("release_commit",slot);std::cout<<",\"pool\":";pool_state(p);end();
    p.pool.release(slot);
    event("release_receipt",slot);std::cout<<",\"pool\":";pool_state(p);end();
    const auto led=p.pool.ledger();const nc30::AllocationView view{slot,{p.actors[0].can_receive(),p.actors[1].can_receive()},{p.pool.available(0),p.pool.available(1)},{adapt(p.actors[0].signal()),adapt(p.actors[1].signal())},{led.allocated_a,led.allocated_b}};
    const auto choice=p.allocator.choose(view);
    event("allocation_commit",slot);field("allocator",p.reserved?"B0":"B1");std::cout<<",\"view\":";allocation_view(view);integer("recipient",choice.recipient);field("reason",choice.reason);integer("tie_priority",p.allocator.tie_priority());std::cout<<",\"pool\":";pool_state(p);end();
    bool transferred=false;
    require(choice.recipient>=-1&&choice.recipient<=1,"invalid allocation recipient");
    if(choice.recipient>=0){
        const auto i=static_cast<std::size_t>(choice.recipient);
        transferred=p.pool.transfer(static_cast<unsigned>(i),p.actors[i]);
        if(transferred)p.allocator.commit(choice.recipient,view);
    }
    event("allocation_receipt",slot);field("allocator",p.reserved?"B0":"B1");integer("recipient",choice.recipient);flag("transferred",transferred);integer("tie_priority",p.allocator.tie_priority());std::cout<<",\"pool\":";pool_state(p);std::cout<<",\"actor_resources\":[";
    for(std::size_t i=0;i<2;++i){if(i){std::cout<<',';}const auto& a=p.actors[i];std::cout<<"{\"actor\":";quote(a.identity());field("owner",a.identity());field("context",a.context());std::cout<<",\"resource\":";resource(a.state().curiosity);std::cout<<'}';}std::cout<<']';end();
    require(choice.recipient<0||transferred,"actual legal allocation unexpectedly refused");
    for(std::size_t i=0;i<2;++i){
        auto& c=p.actors[i];const auto v=c.view();const auto selected=c.internal_action();
        require(selected==(v.work_legal?Action::WORK:v.teach_legal?Action::TEACH:Action::WAIT),"fixed native internal work-first policy mismatch");
        actor_event("decision_commit",c,slot);std::cout<<",\"view\":";native_view(v);field("action",action_name(selected));end();
        const auto r=c.act(selected);
        actor_event("step_receipt",c,slot);flag("accepted",r.accepted);field("action",action_name(r.action));num("work_id",r.work_id);field("phrase",r.phrase);if(r.action==Action::WORK){field("op",fm17::op_name(r.op));}else{nullfield("op");}field("reason",r.reason);std::cout<<",\"functional\":";functional(r.functional);std::cout<<",\"learning\":";native_decision(r.learning);flag("valid_work",r.accepted&&r.action==Action::WORK&&r.functional.status=="accepted");end();
        require(r.accepted&&r.action==selected,"actual committed individual activity refused");
        const auto expired=c.expire();actor_event("expiry_receipt",c,slot);std::cout<<",\"expired\":";work_array(expired);end();
        actor_event("slot_end",c,slot);std::cout<<",\"state\":";actor_state(c,i);end();
    }
    validate_pair(p);event("pair_slot_end",slot);std::cout<<",\"pool\":";pool_state(p);integer("tie_priority",p.allocator.tie_priority());end();
}
CommandResult Runtime::command(const std::vector<std::string>& f,bool test_mode,unsigned id){
    command_id_=id;const std::string cmd=f.empty()?"":f[0];
    // No actual native action is attempted unless a complete user input
    // slot is available. Unexpected failures after prospective commits
    // are fatal rather than silently rolling back/retrying work receipts.
    if(cmd=="advance"||cmd=="run"){
        if(f.size()!=1)return reject("advance/run takes no arguments");
        if(!pair_||!active())return reject("no active runtime; explicitly resume a created or opened pair");
        if(pair_->actors[0].current_slot()>=max_slots)return reject("fixed 24-slot horizon completed");
        if(buffers_[0].arrival_count!=2||buffers_[1].arrival_count!=2)return {"idle","no complete current pair of two arrivals per individual; no activity or time advance",false};
        advance();return okay("one complete actual input slot consumed");
    }
    try{
        if(cmd=="create"){
            require(f.size()==15,"create requires policy, epoch base and three phrase/op mappings for each owner");
            require(!buffered(),"unprocessed input prevents runtime replacement");require(f[1]=="B0"||f[1]=="B1","only B0 reference and B1 integration control permitted");
            std::array<std::vector<std::pair<std::string,fm17::Op>>,2> mappings;
            for(std::size_t i=0;i<2;++i){for(std::size_t j=0;j<3;++j){const auto n=3+i*6+j*2;require(valid_input_phrase(f[n]),"invalid bounded initial phrase");mappings[i].emplace_back(f[n],parse(f[n+1]));}}
            const bool reserved=f[1]=="B0";
            auto candidate=std::make_unique<Pair>(Controller("A",epoch(f[2],0),mappings[0]),Controller("B",epoch(f[2],1),mappings[1]),Pool(reserved),reserved,0);
            require(!candidate->actors[0].state().activity.enabled&&!candidate->actors[1].state().activity.enabled,"new runtime must start paused");validate_pair(*candidate);pair_.swap(candidate);return okay("created independent paused pair; explicit resume required");
        }
        if(cmd=="open"){
            require(f.size()==3,"open requires checkpoint filename and fresh epoch base");require(!buffered(),"unprocessed input prevents runtime replacement");
            const auto pa=epoch(f[2],0),pb=epoch(f[2],1);const auto loaded=load_pair(checkpoint_path(f[1]));
            auto candidate=std::make_unique<Pair>(loaded);
            require(!candidate->actors[0].state().activity.enabled&&!candidate->actors[1].state().activity.enabled,"restored pair must be paused");
            // Existing native decoder already expired the saved outstanding
            // authorization. The new epoch is set with native pause only;
            // no fresh request, action, grant, or second old expiry.
            candidate->actors[0].pause(pa);candidate->actors[1].pause(pb);validate_pair(*candidate);pair_.swap(candidate);return okay("opened validated paused pair with fresh native authority epochs");
        }
        if(cmd=="exit"){
            require(f.size()==1,"exit takes no arguments");require(!buffered(),"unprocessed accepted input cannot be discarded by exit");return {"accepted","explicit clean process exit; no implicit save or activity",true};
        }
        if(cmd=="test_mutate"){
            require(test_mode&&f.size()==4,"test_mutate requires isolated --test mode/source/destination/case");require(!buffered(),"unprocessed accepted input cannot be discarded");
            require(f[1]!=f[2]&&(f[3]=="N01"||f[3]=="N02"||f[3]=="N03"||f[3]=="N04"||f[3]=="N05"||f[3]=="N06"||f[3]=="N07"||f[3]=="N12"),"invalid dedicated negative-copy case");
            const auto src=checkpoint_path(f[1]),dst=checkpoint_path(f[2]);require(!fs::exists(fs::symlink_status(dst)),"negative copy destination already exists");negative_copy(src,dst,f[3]);return okay("dedicated malformed checkpoint copy created; live runtime unchanged");
        }
        require(pair_!=nullptr,"create or open a runtime first");
        if(cmd=="inspect"){require(f.size()==1,"inspect takes no arguments");return okay("read-only actual runtime inspection; no activity");}
        if(cmd=="save"||cmd=="test_save_fail"){
            require(f.size()==2,"save/test_save_fail requires checkpoint filename");require(cmd=="save"||test_mode,"test_save_fail requires isolated --test mode");
            const auto pa=checkpoint_path(f[1]);const auto snap=snapshot();
            save_pair(pa,snap,cmd=="test_save_fail");
            return okay(cmd=="save"?"actual clean atomic pair checkpoint saved":"unexpected injected save returned success");
        }
        if(cmd=="pause"){
            require(f.size()==2,"pause requires fresh epoch base");require(!buffered(),"unprocessed accepted input prevents pause");require(active(),"runtime is already paused");
            auto candidate=std::make_unique<Pair>(*pair_);candidate->actors[0].pause(epoch(f[1],0));candidate->actors[1].pause(epoch(f[1],1));validate_pair(*candidate);pair_.swap(candidate);return okay("paused both owners; old pending teaching authority expired without refund");
        }
        if(cmd=="resume"){
            require(f.size()==1,"resume takes no arguments");require(!buffered(),"cannot resume with buffered input");require(!active(),"runtime is already active");require(pair_->actors[0].current_slot()<max_slots,"fixed horizon completed");
            auto candidate=std::make_unique<Pair>(*pair_);candidate->actors[0].resume();candidate->actors[1].resume();validate_pair(*candidate);pair_.swap(candidate);return okay("explicit native activity enabled; no input executed");
        }
        if(cmd=="submit"||cmd=="respond"){
            require(active()&&pair_->actors[0].current_slot()<max_slots,"current runtime paused or terminal");
            require(f.size()==(cmd=="submit"?3u:5u),"invalid submit/respond fields");const auto i=index(f[1]);auto candidate=buffers_[i];
            if(cmd=="submit"){
                require(valid_input_phrase(f[2])&&candidate.arrival_count<candidate.arrivals.size(),"invalid or excessive current arrival");candidate.arrivals[candidate.arrival_count++]=f[2];
            }else{
                require(!buffers_[0].arrival_count&&!buffers_[1].arrival_count,"queue explicit responses before either actor's arrivals");
                require(token(f[2],160,true)&&(f[3]=="answer"||f[3]=="decline")&&candidate.response_count<candidate.responses.size(),"invalid or excessive current response");
                const auto op=parse(f[4]);const bool answer=f[3]=="answer";
                candidate.responses[candidate.response_count++]={f[2],answer,answer?op:fm17::Op::STATUS};
            }
            require(pair_->actors[i].management_bytes()+candidate.logical_bytes()<=management_cap,"bounded current activity buffer capacity exceeded");
            buffers_[i]=std::move(candidate);return okay(cmd=="submit"?"current input buffered only":"current response buffered only; actual native receipt after complete slot");
        }
        return reject("unknown command");
    }catch(const std::exception& e){return reject(e.what());}
}
} // namespace nc31
