#include "runtime.hpp"
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string_view>
#include <utility>
#include <unistd.h>

namespace compose_01 {
namespace {
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
Result reject(const char* why){return {"rejected",why,0,false};}
Result accept(const char* why,unsigned steps=0){return {"accepted",why,steps,false};}
bool passive(fm17::Op op){return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;}
bool token(std::string_view s,std::size_t max){
    if(s.empty()||s.size()>max)return false;
    for(char c:s)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'))return false;
    return true;
}
void quote(std::string_view s){
    constexpr char h[]="0123456789abcdef";std::cout<<'"';
    for(unsigned char c:s){if(c=='"'||c=='\\'){std::cout<<'\\'<<static_cast<char>(c);}else if(c<32){std::cout<<"\\u00"<<h[c>>4]<<h[c&15];}else{std::cout<<static_cast<char>(c);}}
    std::cout<<'"';
}
void begin(const char* k){std::cout<<"{\"kind\":";quote(k);}
void field(const char* k,std::string_view v){std::cout<<",\""<<k<<"\":";quote(v);}
void num(const char* k,std::uint64_t v){std::cout<<",\""<<k<<"\":"<<v;}
void flag(const char* k,bool v){std::cout<<",\""<<k<<"\":"<<(v?"true":"false");}
void nullfield(const char* k){std::cout<<",\""<<k<<"\":null";}
void end(){std::cout<<"}\n"<<std::flush;require(bool(std::cout),"actual JSONL stream write failed");}
void work_obj(const nc31::Work& w){std::cout<<"{\"id\":"<<w.id;num("arrived",w.arrived);num("due",w.due);field("phrase",w.phrase);field("op",fm17::op_name(w.op));std::cout<<'}';}
void work_array(const std::vector<nc31::Work>& w){std::cout<<'[';for(std::size_t i=0;i<w.size();++i){if(i)std::cout<<',';work_obj(w[i]);}std::cout<<']';}
void learning(const fm17::LearningDecision& d){std::cout<<"{\"action\":";quote(d.action);field("reason",d.reason);field("phrase",d.phrase);field("question_id",d.question_id);num("seen",d.seen);num("budget_before",d.budget_before);num("budget_after",d.budget_after);std::cout<<'}';}
void functional(const fm17::Receipt& r){std::cout<<"{\"status\":";quote(r.status);field("operation",r.operation);field("detail",r.detail);field("before_status",r.before_status);field("before_value",r.before_value);field("after_status",r.after_status);field("after_value",r.after_value);field("handle",r.handle);field("source_id",r.source_id);num("cost",r.cost);flag("confirmed",r.confirmed);std::cout<<'}';}
void native_view(const nc31::View& v){std::cout<<"{\"slot\":"<<v.slot;flag("work_legal",v.work_legal);flag("teach_legal",v.teach_legal);std::cout<<",\"work\":";if(v.work_legal)work_obj(v.work);else std::cout<<"null";field("teach_phrase",v.teach_phrase);num("due_now",v.due_now);num("recent_count",v.recent_count);num("remaining",v.remaining);num("spent",v.spent);num("queue_count",v.queue_count);std::cout<<'}';}
void resource(const fm17::CuriosityState& q){std::cout<<"{\"renewable\":"<<(q.renewable?"true":"false");flag("enabled",q.enabled);num("total_granted",q.total_granted);num("remaining",q.remaining);num("spent",q.spent);num("serial",q.serial);num("observation",q.observation);field("pending_id",q.pending_id);field("pending_phrase",q.pending_phrase);field("epoch",q.epoch);std::cout<<'}';}
void opseq(const char* key,const std::optional<OpSeq>& seq){std::cout<<",\""<<key<<"\":";if(!seq){std::cout<<"null";return;}std::cout<<'[';quote(fm17::op_name((*seq)[0]));std::cout<<',';quote(fm17::op_name((*seq)[1]));std::cout<<']';}
void refseq(const RefSeq& refs){opseq("sequence",OpSeq{refs[0].op,refs[1].op});}
void actualseq(const Execution& e){std::cout<<",\"sequence\":[";for(std::size_t i=0;i<e.actual.size();++i){if(i)std::cout<<',';quote(fm17::op_name(e.actual[i].receipt.op));}std::cout<<']';}
std::string proposal_id(unsigned i){return "P"+std::to_string(i);}
}
void Runtime::validate()const{
    require(bool(owner_)==bool(learner_)&&count_<=proposals_.size()&&sizeof(*this)<=2048,"COMPOSE-01 bounded private model/proposal storage exceeded");
    if(!owner_)return;
    const auto& o=*owner_;const auto& s=o.state();const auto& q=s.curiosity;
    require(o.own_bytes()+sizeof(*this)<=fm17::PRIVATE_LIMIT&&o.management_bytes()<=nc32::MANAGEMENT_LIMIT&&q.total_granted==0&&q.spent==0&&q.remaining==0&&q.pending_id.empty()&&s.sequence==0&&s.evidence_order==0&&s.experiences.empty()&&s.belief.inspected().empty()&&!s.goal.active&&!s.pending&&s.memory_policy==fm17::MemoryPolicy::K0,"COMPOSE-01 no resource/source/world authority or private overflow");
    require(o.current_slot()<=nc32::OPPORTUNITY_LIMIT&&o.seen_arrivals()<=nc32::ARRIVAL_LIMIT&&learner_->demonstration_count()<=Learner::demo_limit,"COMPOSE-01 actual horizon or demonstration cap exceeded");
    for(unsigned i=0;i<count_;++i)require(proposals_[i].id==i+1&&proposals_[i].generation<=generation_,"COMPOSE-01 immutable proposal identity invalid");
}
void Runtime::event(const char* k,const char* role,unsigned part,unsigned slot)const{
    begin(k);num("command_id",command_id_);num("pid",static_cast<unsigned>(::getpid()));field("owner",owner_->identity());field("context",owner_->context());field("role",role);num("part",part);num("slot",slot);
}
NativeHooks Runtime::hooks(const char* role){
    return NativeHooks{
        [this,role](BindingRef ref,std::string_view phrase,unsigned slot,unsigned id,unsigned part){event("arrival_commit",role,part,slot);num("event_id",id);field("phrase",phrase);field("op",fm17::op_name(ref.op));num("binding_index",ref.index);end();},
        [this,role](const nc31::ObservationReceipt& r,unsigned part){
            event("observation_receipt",role,part,r.slot);field("status","accepted");num("event_id",r.id);field("phrase",r.phrase);flag("known",r.known);field("op",fm17::op_name(r.op));num("due",r.due);std::cout<<",\"native\":";learning(r.native);end();},
        [this,role](const nc31::View& v,unsigned part){event("decision_commit",role,part,v.slot);field("action","WORK");std::cout<<",\"view\":";native_view(v);end();},
        [this,role](const NativeStep& x,unsigned part){const auto& r=x.receipt;
            event("step_receipt",role,part,x.slot);flag("accepted",r.accepted);field("action",nc31::action_name(r.action));num("work_id",r.work_id);field("phrase",r.phrase);field("op",fm17::op_name(r.op));num("binding_index",x.binding.index);field("reason",r.reason);std::cout<<",\"functional\":";functional(r.functional);std::cout<<",\"learning\":";learning(r.learning);flag("valid_work",r.accepted&&r.functional.status=="accepted");end();},
        [this,role](const NativeStep& x,unsigned part){event("expiry_receipt",role,part,x.slot);std::cout<<",\"expired\":";work_array(x.expired);end();}
    };
}
std::optional<Pair> Runtime::tokens(const std::string& a,const std::string& b)const{
    const auto x=learner_->token_id(a),y=learner_->token_id(b);
    if(!x||!y)return {};
    return Pair{*x,*y};
}
void Runtime::state()const{
    validate();if(!owner_){std::cout<<"null";return;}
    const auto& o=*owner_;const auto& s=o.state();const auto& l=*learner_;
    std::cout<<"{\"owner\":";quote(o.identity());field("context",o.context());flag("active",o.active());num("slot",o.current_slot());num("arrivals",o.seen_arrivals());num("known_mask",o.known_mask());num("attempted_mask",o.attempted_mask());num("valid_mask",o.valid_mask());num("expired_mask",o.expired_mask());
    num("queue_count",o.queue().size());num("experience_count",s.experiences.size());num("belief_count",s.belief.inspected().size());num("sequence",s.sequence);num("evidence_order",s.evidence_order);num("activity_operations",s.activity.operations);num("memory_clock",s.memory_clock);num("autobio_count",s.autobiography.summaries.size());num("autobio_serial",s.autobiography.serial);flag("native_pending_effect",s.pending);flag("goal_active",s.goal.active);
    std::cout<<",\"bindings\":[";for(std::size_t i=0;i<s.bindings.size();++i){if(i)std::cout<<',';const auto& b=s.bindings[i];std::cout<<"{\"index\":"<<i;field("phrase",b.phrase);field("op",fm17::op_name(b.op));num("uses",b.uses);num("successes",b.successes);num("unresolved",b.unresolved);num("last_used",b.last_used);std::cout<<'}';}std::cout<<']';
    std::cout<<",\"resource\":";resource(s.curiosity);num("candidate_count",l.candidate_count());num("candidate_mask",l.candidate_mask());num("demonstration_count",l.demonstration_count());flag("contradiction",l.contradiction());num("generation",generation_);num("proposal_count",count_);
    std::cout<<",\"proposals\":[";for(unsigned i=0;i<count_;++i){if(i)std::cout<<',';const auto& p=proposals_[i];std::cout<<"{\"id\":";quote(proposal_id(p.id));num("generation",p.generation);field("token1",l.token_name(p.pair.first));field("token2",l.token_name(p.pair.second));refseq(p.refs);flag("used",p.used);flag("current",!p.used&&p.generation==generation_&&binding_current(o,p.refs[0])&&binding_current(o,p.refs[1]));std::cout<<'}';}std::cout<<']';
    num("learner_bytes",l.logical_bytes());num("proposal_bytes",sizeof(proposals_));num("additional_private_bytes",sizeof(*this));num("own_bytes",o.own_bytes());num("total_own_bytes",o.own_bytes()+sizeof(*this));num("management_bytes",o.management_bytes());num("shared_bytes",0);
    std::cout<<",\"caps\":{\"max_slots\":24,\"max_arrivals\":48,\"queue_cap\":6,\"max_demo_pairs\":12,\"max_proposals\":9,\"native_lifetime_grant\":16,\"native_remaining\":4,\"native_activity_operations\":64,\"session_total_grant\":4,\"max_available_grant_per_owner\":1,\"effective_grant\":0,\"own_bytes\":32768,\"management_bytes\":8192,\"additional_private_bytes\":2048,\"shared_bytes\":2048}}";
}
void Runtime::result(const std::string& name,const Result& r)const{
    begin("result");num("command_id",command_id_);num("pid",static_cast<unsigned>(::getpid()));field("command",name);field("status",r.status);field("reason",r.reason);num("steps",r.steps);std::cout<<",\"state\":";state();end();
}
Result Runtime::command(const std::vector<std::string>& f,unsigned id){
    command_id_=id;const auto name=f.empty()?std::string{}:f.front();
    if(name=="create"){
        if(owner_||f.size()!=6||!fm17::valid_identity(f[1])||!token(f[2],64))return reject("create requires one fresh legal owner, epoch, and three opaque tokens");
        try{
            Learner l(std::array<std::string_view,3>{f[3],f[4],f[5]});auto o=std::make_unique<nc32::Owner>(f[1],f[2]);
            require(o->state().bindings.empty()&&o->state().experiences.empty()&&!o->active(),"new actual owner must be blank and paused");
            owner_=std::move(o);learner_.emplace(std::move(l));
        }catch(const std::invalid_argument&){return reject("invalid or duplicate opaque token specification");}
        validate();return accept("created actual blank independent owner and finite opaque-token learner; explicitly resume");
    }
    if(name=="exit"&&f.size()==1)return {"accepted","explicit exit, no implicit native activity",0,true};
    if(!owner_)return reject("create actual blank owner first");
    validate();auto& o=*owner_;auto& l=*learner_;
    if(name=="inspect")return f.size()==1?accept("read-only native owner and actual learner/proposal state"):reject("inspect takes no arguments");
    if(name=="resume"){
        if(f.size()!=1||o.active()||o.current_slot()>=nc32::OPPORTUNITY_LIMIT)return reject("resume requires a paused owner with remaining opportunity horizon");
        o.resume();validate();return accept("explicit native activity enabled; no automatic work");
    }
    if(name=="teach"||name=="correct"){
        if(generation_==std::numeric_limits<unsigned>::max())return reject("mapping generation horizon exhausted");
        fm17::Op op=fm17::Op::STATUS;
        if(f.size()!=3||!nc31::valid_input_phrase(f[1])||!fm17::parse_op(f[2],op)||!passive(op)||fm17::op_name(op)!=f[2])return reject("explicit teaching requires bounded exact phrase and STATUS/RECALL/EXPLAIN");
        event("teach_commit",name.c_str(),0,o.current_slot());field("operation",name);field("phrase",f[1]);field("op",f[2]);end();
        const auto r=o.teach(f[1],op,name=="correct");event("teach_receipt",name.c_str(),0,o.current_slot());field("operation",name);field("phrase",f[1]);field("op",f[2]);field("status",r);end();
        if(r!="accepted")return reject("actual native explicit teaching/correction rejected");
        ++generation_;validate();return accept("actual exact native passive mapping changed; older proposals stale");
    }
    if(name=="work"){
        if(f.size()!=2)return reject("work requires one actual exact passive phrase");
        const auto ref=binding_ref(o,f[1]);
        if(!ref||!can_execute(o,RefSeq{*ref,*ref},1))return reject("no lawful current exact passive work");
        const auto r=execute(o,RefSeq{*ref,*ref},1,hooks("work"));require(r.status=="accepted"&&r.actual.size()==1,"actual single committed native work failed");validate();return accept("one actual native passive work attempted; no demonstration",1);
    }
    if(name=="demo"||name=="demo_partial"){
        const bool complete=name=="demo";const unsigned n=complete?2u:1u;
        if(complete&&generation_==std::numeric_limits<unsigned>::max())return reject("demonstration generation horizon exhausted");
        if(f.size()!=(complete?5u:4u))return reject("demo requires two opaque tokens and actual exact mapped operation phrases");
        const auto p=tokens(f[1],f[2]);const auto first=binding_ref(o,f[3]);const auto second=complete?binding_ref(o,f[4]):first;
        if(!p||!first||!second||(complete&&l.demonstration_count()>=Learner::demo_limit)||!can_execute(o,RefSeq{*first,*second},n))return reject("actual demonstration token/mapping/full opportunity authority unavailable");
        const auto r=execute(o,RefSeq{*first,*second},n,hooks(name.c_str()));require(r.status=="accepted"&&r.actual.size()==n,"actual committed demonstration incomplete; preserve without learning");
        bool admitted=false;if(complete){const OpSeq seq{r.actual[0].receipt.op,r.actual[1].receipt.op};admitted=l.add_demo(*p,seq);require(admitted,"actual complete own demonstration admission failed");++generation_;}
        event("demo_receipt",name.c_str(),0,o.current_slot());field("token1",f[1]);field("token2",f[2]);flag("complete",complete);flag("admitted",admitted);actualseq(r);num("candidates",l.candidate_count());num("demonstrations",l.demonstration_count());end();
        validate();return accept(complete?"actual complete own native order demonstration admitted":"actual incomplete demonstration attempted; no effective knowledge admitted",n);
    }
    if(name=="propose"){
        if(f.size()!=3)return reject("propose requires two opaque tokens");
        const auto p=tokens(f[1],f[2]);const auto prediction=p?l.prediction(*p):Prediction{Status::REJECTED,std::nullopt,l.candidate_count()};const auto exact=p?l.exact(*p):Prediction{Status::REJECTED,std::nullopt,0};
        unsigned new_id=0;bool available=true;
        if(prediction.status==Status::KNOWN&&prediction.sequence){
            const auto first=primitive_ref(o,(*prediction.sequence)[0]),second=primitive_ref(o,(*prediction.sequence)[1]);
            available=bool(first)&&bool(second)&&count_<proposals_.size();
            if(available){new_id=count_+1;proposals_[count_++]={new_id,generation_,*p,RefSeq{*first,*second},false};}
        }
        event("prediction","propose",0,o.current_slot());field("token1",f[1]);field("token2",f[2]);field("status",status_name(prediction.status));opseq("sequence",prediction.sequence);field("b0_status",status_name(exact.status));opseq("b0_sequence",exact.sequence);num("candidates",prediction.candidates);num("arrivals",o.seen_arrivals());if(new_id)field("proposal_id",proposal_id(new_id));else nullfield("proposal_id");end();
        validate();
        if(!p)return reject("unknown opaque token; no native work or knowledge");
        if(!available)return reject("definite finite order lacks unique current exact passive bindings or proposal room");
        return accept(new_id?"definite exact own two-operation order frozen; explicit confirm required":"honest finite ambiguity or contradiction; no proposal or execution");
    }
    if(name=="confirm"){
        if(f.size()!=2||f[1].size()!=2||f[1][0]!='P'||f[1][1]<'1'||f[1][1]>'9')return reject("confirm requires exact frozen proposal ID");
        const auto index=static_cast<unsigned>(f[1][1]-'1');
        if(index>=count_)return reject("unknown frozen proposal ID");
        auto& p=proposals_[index];
        if(p.used||p.generation!=generation_||!can_execute(o,p.refs,2))return reject("stale, used, or insufficient full two-step current proposal authority");
        event("confirm_commit","confirm",0,o.current_slot());field("proposal_id",f[1]);refseq(p.refs);end();
        const auto r=execute(o,p.refs,2,hooks("confirm"));require(r.status=="accepted"&&r.actual.size()==2,"actual committed confirmation incomplete; stop without reexecution");
        p.used=true;unsigned valid=0;for(const auto& step:r.actual)valid+=step.receipt.functional.status=="accepted"?1u:0u;
        event("confirm_receipt","confirm",0,o.current_slot());field("proposal_id",f[1]);actualseq(r);flag("completed",true);num("valid_work_count",valid);end();validate();return accept("exact frozen proposal actually attempted, functional result separately reported",2);
    }
    return reject("unknown or unsupported command; no source, grant, world, reset or execution authority");
}
}
