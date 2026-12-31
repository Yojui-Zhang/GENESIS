#include "runtime.hpp"
#include <iostream>
#include <filesystem>
#include <system_error>
#include <limits>
#include <stdexcept>
#include <string_view>
#include <utility>
#include <unistd.h>

namespace relearn_01 {
using compose_01::BindingRef;
using compose_01::NativeStep;
using compose_01::Execution;
using compose_01::OpSeq;
using compose_01::Prediction;
using compose_01::Status;
using compose_01::binding_ref;
using compose_01::binding_current;
using compose_01::primitive_ref;
using compose_01::can_execute;
using compose_01::execute;
using compose_01::status_name;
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
std::string proposal_id(unsigned generation,std::string_view epoch,unsigned ordinal){
    return "P"+std::to_string(generation)+":"+std::string(epoch)+":"+std::to_string(ordinal);
}
bool checkpoint_name(std::string_view s){
    constexpr std::string_view ext=".relearn";
    if(s.size()<=ext.size()||s.size()>64||s.substr(s.size()-ext.size())!=ext)return false;
    const auto base=s.substr(0,s.size()-ext.size());
    for(char c:base)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'))return false;
    return !base.empty();
}
bool safe_file(const std::string& name,bool must_exist){
    if(!checkpoint_name(name))return false;
    std::error_code ec;const auto st=std::filesystem::symlink_status(name,ec);
    if(st.type()==std::filesystem::file_type::not_found)return !must_exist;
    return !ec&&std::filesystem::is_regular_file(st);
}
void checkpoint_event(const char* kind,unsigned command_id,std::string_view operation,
                      std::string_view name,std::string_view requested_owner,std::string_view owner,
                      std::string_view context,std::string_view destination,std::string_view control,
                      std::string_view status){
    begin(kind);num("command_id",command_id);num("pid",static_cast<unsigned>(::getpid()));
    field("operation",operation);field("name",name);field("requested_owner",requested_owner);
    field("owner",owner);field("context",context);field("destination",destination);field("control",control);
    if(!status.empty())field("status",status);
    end();
}
}
void Runtime::validate()const{
    require(bool(owner_)==bool(learner_)&&bool(owner_)==bool(ledger_)&&count_<=proposals_.size()&&sizeof(*this)<=2048,"RELEARN-01 bounded private model/proposal storage exceeded");
    if(!owner_)return;
    const auto& o=*owner_;const auto& s=o.state();const auto& q=s.curiosity;
    require(o.own_bytes()+sizeof(*this)<=fm17::PRIVATE_LIMIT&&o.management_bytes()<=nc32::MANAGEMENT_LIMIT&&q.total_granted==0&&q.spent==0&&q.remaining==0&&q.pending_id.empty()&&s.sequence==0&&s.evidence_order==0&&s.experiences.empty()&&s.belief.inspected().empty()&&!s.goal.active&&!s.pending&&s.memory_policy==fm17::MemoryPolicy::K0,"RELEARN-01 no resource/source/world authority or private overflow");
    require(s.bindings.size()<=3&&o.current_slot()<=nc32::OPPORTUNITY_LIMIT&&o.seen_arrivals()<=nc32::ARRIVAL_LIMIT&&learner_->demonstration_count()<=Learner::demo_limit&&ledger_->matches(o)&&ledger_->size()<=8&&ledger_->size()>=ledger_->historical_demo_count()&&ledger_->current_demo_count()==learner_->demonstration_count()&&generation_==o.state().bindings.size()+ledger_->size()+ledger_->boundaries()&&ledger_->epoch_generation()<=generation_,"RELEARN-01 actual horizon or evidence cap exceeded");
    for(unsigned i=0;i<count_;++i)require(proposals_[i].id==i+1&&proposals_[i].generation<=generation_,"RELEARN-01 immutable proposal identity invalid");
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
    std::cout<<",\"resource\":";resource(s.curiosity);num("candidate_count",l.candidate_count());num("candidate_mask",l.candidate_mask());num("demonstration_count",l.demonstration_count());num("current_demo_count",ledger_->current_demo_count());num("historical_demo_count",ledger_->historical_demo_count());num("last_correction_id",ledger_->last_correction_id());field("current_stage",current_stage());flag("contradiction",l.contradiction());num("generation",generation_);num("boundaries",ledger_->boundaries());num("epoch_generation",ledger_->epoch_generation());num("proposal_count",count_);
    std::cout<<",\"proposals\":[";for(unsigned i=0;i<count_;++i){if(i)std::cout<<',';const auto& p=proposals_[i];std::cout<<"{\"id\":";quote(proposal_id(p.generation,o.context(),p.id));num("generation",p.generation);field("token1",l.token_name(p.pair.first));field("token2",l.token_name(p.pair.second));refseq(p.refs);flag("used",p.used);flag("current",!p.used&&authority_current()&&p.generation==generation_&&binding_current(o,p.refs[0])&&binding_current(o,p.refs[1]));std::cout<<'}';}std::cout<<']';
    num("ledger_count",ledger_->size());num("ledger_bytes",ledger_->logical_bytes());num("ledger_dropped",ledger_->dropped());flag("ledger_invalidated",std::string_view(current_stage())=="INVALIDATED");std::cout<<",\"ledger\":[";for(std::size_t j=0;j<ledger_->size();++j){if(j)std::cout<<',';record_state(ledger_->at(j));}std::cout<<']';
    num("learner_bytes",l.logical_bytes());num("proposal_bytes",sizeof(proposals_));num("additional_private_bytes",sizeof(*this));num("own_bytes",o.own_bytes());num("total_own_bytes",o.own_bytes()+sizeof(*this));num("management_bytes",o.management_bytes());num("shared_bytes",0);
    std::cout<<",\"caps\":{\"max_slots\":24,\"max_arrivals\":48,\"queue_cap\":6,\"max_demo_pairs\":12,\"ledger_cap\":8,\"max_proposals\":9,\"native_lifetime_grant\":16,\"native_remaining\":4,\"native_activity_operations\":64,\"session_total_grant\":4,\"max_available_grant_per_owner\":1,\"effective_grant\":0,\"own_bytes\":32768,\"management_bytes\":8192,\"additional_private_bytes\":2048,\"shared_bytes\":2048}}";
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
            ledger_.emplace(*o);owner_=std::move(o);learner_.emplace(std::move(l));
        }catch(const std::invalid_argument&){return reject("invalid or duplicate opaque token specification");}
        validate();return accept("created actual blank independent owner and finite opaque-token learner; explicitly resume");
    }
    if(name=="exit"&&f.size()==1)return {"accepted","explicit exit, no implicit native activity",0,true};
    if(name=="open"){
        if(owner_||f.size()!=3||!fm17::valid_identity(f[2])||!safe_file(f[1],true))return reject("open requires fresh blank runtime, safe checkpoint basename and expected owner");
        checkpoint_event("checkpoint_commit",id,name,f[1],f[2],"","","","","");
        try{
            auto restored=load(std::filesystem::path(f[1]),f[2]);
            require(restored.owner.identity()==f[2]&&!restored.owner.active()&&restored.ledger.matches(restored.owner)&&restored.owner.own_bytes()+sizeof(*this)<=fm17::PRIVATE_LIMIT&&restored.owner.management_bytes()<=nc32::MANAGEMENT_LIMIT,"invalid bounded paused own restore");
            auto o=std::make_unique<nc32::Owner>(std::move(restored.owner));
            learner_.emplace(std::move(restored.learner));ledger_.emplace(std::move(restored.ledger));generation_=restored.generation;owner_=std::move(o);validate();
        }catch(const std::exception&){
            owner_.reset();learner_.reset();ledger_.reset();generation_=0;
            checkpoint_event("checkpoint_receipt",id,name,f[1],f[2],"","","","","rejected");
            return reject("checkpoint invalid, incomplete, wrong owner or not admissible; no native state opened");
        }
        checkpoint_event("checkpoint_receipt",id,name,f[1],f[2],owner_->identity(),owner_->context(),"","","accepted");
        return accept("actual existing own bounded checkpoint restored paused; explicit resume required");
    }
    if(!owner_)return reject("create or open actual blank owner first");
    validate();auto& o=*owner_;auto& l=*learner_;
    if(name=="recall"||name=="explain")return query(f);
    if(name=="inspect")return f.size()==1?accept("read-only native owner and actual learner/proposal state"):reject("inspect takes no arguments");
    if(name=="pause"){
        if(f.size()!=2||!o.active()||!token(f[1],64)||o.context()==f[1]||generation_==std::numeric_limits<unsigned>::max())return reject("pause requires active own session and a different bounded epoch");
        const auto prior=o.context();const auto discarded=count_;const auto old_generation=generation_;
        event("pause_commit","pause",0,o.current_slot());field("old_context",prior);field("new_context",f[1]);num("discarded_proposals",discarded);num("generation_before",old_generation);end();
        try{
            auto next=o;auto history=*ledger_;next.pause(f[1]);require(history.rebind(next,old_generation+1),"actual historical epoch rebind rejected");
            require(next.context()==f[1]&&!next.active()&&history.matches(next)&&next.own_bytes()+sizeof(*this)<=fm17::PRIVATE_LIMIT&&next.management_bytes()<=nc32::MANAGEMENT_LIMIT,"actual owner pause boundary invalid");
            o=std::move(next);*ledger_=std::move(history);
        }catch(const std::exception&){
            event("pause_receipt","pause",0,o.current_slot());field("old_context",prior);field("new_context",f[1]);num("discarded_proposals",0);num("generation_before",old_generation);num("generation_after",old_generation);field("status","rejected");end();
            return reject("actual native pause or historical scope rebind rejected; old authority retained");
        }
        proposals_={};count_=0;++generation_;validate();
        event("pause_receipt","pause",0,o.current_slot());field("old_context",prior);field("new_context",o.context());num("discarded_proposals",discarded);num("generation_before",old_generation);num("generation_after",generation_);field("status","accepted");end();
        return accept("actual owner paused; transient proposals invalidated; history preserved");
    }
    if(name=="save"||name=="test_partial_save"){
        const bool partial=name=="test_partial_save";
        if((partial&&!test_mode_)||f.size()!=2||o.active()||!ledger_->boundaries()||count_!=0||!safe_file(f[1],partial))return reject("save requires paused own session at semantic boundary and safe basename");
        checkpoint_event("checkpoint_commit",id,name,f[1],o.identity(),o.identity(),o.context(),"",partial?"N10":"","");
        try{save(std::filesystem::path(f[1]),o,l,*ledger_,generation_,partial);}
        catch(const std::exception&){checkpoint_event("checkpoint_receipt",id,name,f[1],o.identity(),o.identity(),o.context(),"",partial?"N10":"","rejected");return reject("checkpoint save failed; no own state change");}
        checkpoint_event("checkpoint_receipt",id,name,f[1],o.identity(),o.identity(),o.context(),"",partial?"N10":"","accepted");
        return accept("actual own checkpoint saved; no native activity");
    }
    if(name=="resume"){
        if(f.size()!=1||o.active()||o.current_slot()>=nc32::OPPORTUNITY_LIMIT)return reject("resume requires a paused owner with remaining opportunity horizon");
        o.resume();validate();return accept("explicit native activity enabled; no automatic work");
    }
    if(name=="teach"||name=="correct"){
        if(generation_==std::numeric_limits<unsigned>::max())return reject("mapping generation horizon exhausted");
        fm17::Op op=fm17::Op::STATUS;
        if(f.size()!=3||!nc31::valid_input_phrase(f[1])||!fm17::parse_op(f[2],op)||!passive(op)||fm17::op_name(op)!=f[2])return reject("explicit teaching requires bounded exact phrase and STATUS/RECALL/EXPLAIN");
        if(name=="teach"&&o.state().bindings.size()>=3)return reject("fixed three-binding study scope already full");
        if(name=="correct"&&o.state().bindings.size()!=3)return reject("actual corrective learning requires three existing bindings");
        const auto old=name=="correct"?binding_ref(o,f[1]):std::optional<BindingRef>{};
        if(name=="correct"&&(!old||old->op==op||!ledger_->can_admit(o)))return reject("actual correction or bounded evidence admission unavailable");
        event("teach_commit",name.c_str(),0,o.current_slot());field("operation",name);field("phrase",f[1]);field("op",f[2]);end();
        const auto r=o.teach(f[1],op,name=="correct");event("teach_receipt",name.c_str(),0,o.current_slot());field("operation",name);field("phrase",f[1]);field("op",f[2]);field("status",r);end();
        if(r!="accepted")return reject("actual native explicit teaching/correction rejected");
        if(name=="correct"){require(ledger_->record_correction(o,l,*old,generation_),"actual accepted correction could not be retained; preserve raw evidence");++generation_;evidence_event("correct");}
        else ++generation_;
        validate();return accept(name=="correct"?"actual explicit correction; previous finite inference retained historically, current stage reset":"actual exact native passive mapping changed; older proposals stale");
    }
    if(name=="work"){
        if(f.size()!=2)return reject("work requires one actual exact passive phrase");
        const auto ref=binding_ref(o,f[1]);
        if(!binding_scope_current()||!ref||!can_execute(o,RefSeq{*ref,*ref},1))return reject("no lawful current exact passive work");
        const auto r=execute(o,RefSeq{*ref,*ref},1,hooks("work"));require(r.status=="accepted"&&r.actual.size()==1,"actual single committed native work failed");validate();return accept("one actual native passive work attempted; no demonstration",1);
    }
    if(name=="demo"||name=="demo_partial"){
        const bool complete=name=="demo";const unsigned n=complete?2u:1u;
        if(complete&&generation_==std::numeric_limits<unsigned>::max())return reject("demonstration generation horizon exhausted");
        if(f.size()!=(complete?5u:4u))return reject("demo requires two opaque tokens and actual exact mapped operation phrases");
        const auto p=tokens(f[1],f[2]);const auto first=binding_ref(o,f[3]);const auto second=complete?binding_ref(o,f[4]):first;
        if(!binding_scope_current()||!p||!first||!second||(complete&&(l.demonstration_count()>=Learner::demo_limit||!ledger_->can_admit(o)))||!can_execute(o,RefSeq{*first,*second},n))return reject("actual demonstration token/mapping/full opportunity authority unavailable");
        const auto r=execute(o,RefSeq{*first,*second},n,hooks(name.c_str()));require(r.status=="accepted"&&r.actual.size()==n,"actual committed demonstration incomplete; preserve without learning");
        bool admitted=false;if(complete){admitted=ledger_->admit_demo(o,l,*p,r,generation_);require(admitted,"actual complete own demonstration evidence admission failed");++generation_;}
        event("demo_receipt",name.c_str(),0,o.current_slot());field("token1",f[1]);field("token2",f[2]);flag("complete",complete);flag("admitted",admitted);actualseq(r);num("candidates",l.candidate_count());num("demonstrations",l.demonstration_count());if(admitted)num("evidence_id",ledger_->at(ledger_->size()-1).id);else nullfield("evidence_id");end();
        if(admitted)evidence_event("demo");
        validate();return accept(complete?"actual complete own native order demonstration admitted":"actual incomplete demonstration attempted; no effective knowledge admitted",n);
    }
    if(name=="propose"){
        if(f.size()!=3)return reject("propose requires two opaque tokens");
        const auto p=tokens(f[1],f[2]);const auto prediction=p?l.prediction(*p):Prediction{Status::REJECTED,std::nullopt,l.candidate_count()};const auto exact=p?l.exact(*p):Prediction{Status::REJECTED,std::nullopt,0};
        const std::string_view stage=current_stage();
        const bool invalidated=bool(p)&&stage=="INVALIDATED";
        // Diagnostic finite consensus is not current permission. Even when
        // all partial hypotheses agree on one pair, only a unique current
        // hypothesis with actual new evidence can grant a frozen proposal.
        const bool unique=bool(p)&&stage=="CONFIRMED"&&prediction.status==Status::KNOWN&&bool(prediction.sequence);
        const char* status=!p?"REJECTED":invalidated?"INVALIDATED":stage=="CONTRADICTION"?"CONTRADICTION":unique?"KNOWN":"UNKNOWN";
        unsigned new_id=0;bool available=true;
        if(unique){
            const auto first=primitive_ref(o,(*prediction.sequence)[0]),second=primitive_ref(o,(*prediction.sequence)[1]);
            available=authority_current()&&bool(first)&&bool(second)&&count_<proposals_.size();
            if(available)available=can_execute(o,RefSeq{*first,*second},2);
            if(available){new_id=count_+1;proposals_[count_++]={new_id,generation_,*p,RefSeq{*first,*second},false};}
        }
        event("prediction","propose",0,o.current_slot());field("token1",f[1]);field("token2",f[2]);field("status",status);field("current_stage",stage);opseq("sequence",unique?prediction.sequence:std::optional<OpSeq>{});field("historical_status",status_name(prediction.status));opseq("historical_sequence",prediction.sequence);flag("authority_current",authority_current());field("b0_status",status_name(exact.status));opseq("b0_sequence",exact.sequence);num("candidates",prediction.candidates);num("arrivals",o.seen_arrivals());if(new_id)field("proposal_id",proposal_id(generation_,o.context(),new_id));else nullfield("proposal_id");end();
        validate();
        if(!p)return reject("unknown opaque token; no native work or knowledge");
        if(invalidated)return reject("current finite learning stage invalidated by actual correction or incomplete binding scope; no executable proposal");
        if(!available)return reject("unique finite order lacks current exact binding, full opportunity or proposal room");
        return accept(new_id?"unique current own two-operation order frozen; explicit confirm required":"honest finite uncertainty or contradiction; no proposal or execution");
    }
    if(name=="confirm"){
        if(f.size()!=2)return reject("confirm requires exact frozen generation/epoch proposal ID");
        unsigned index=count_;
        for(unsigned i=0;i<count_;++i)
            if(f[1]==proposal_id(proposals_[i].generation,o.context(),proposals_[i].id)){index=i;break;}
        if(index>=count_)return reject("unknown or expired generation/epoch proposal ID");
        auto& p=proposals_[index];
        if(!authority_current()||p.used||p.generation!=generation_||!can_execute(o,p.refs,2))return reject("stale, used, or insufficient full two-step current proposal authority");
        event("confirm_commit","confirm",0,o.current_slot());field("proposal_id",f[1]);refseq(p.refs);end();
        const auto r=execute(o,p.refs,2,hooks("confirm"));require(r.status=="accepted"&&r.actual.size()==2,"actual committed confirmation incomplete; stop without reexecution");
        p.used=true;unsigned valid=0;for(const auto& step:r.actual)valid+=step.receipt.functional.status=="accepted"?1u:0u;
        event("confirm_receipt","confirm",0,o.current_slot());field("proposal_id",f[1]);actualseq(r);flag("completed",true);num("valid_work_count",valid);end();validate();return accept("exact frozen proposal actually attempted, functional result separately reported",2);
    }
    return reject("unknown or unsupported command; no source, grant, world, reset or execution authority");
}

namespace {
unsigned population(std::uint16_t mask) noexcept{
    unsigned n=0;while(mask){mask=static_cast<std::uint16_t>(mask&(mask-1u));++n;}return n;
}
// Finite historical identification, not a confirmed native effect or
// subjective self-knowledge. Presence of a record is distinct from the
// strength of the inference represented by that actual record's mask.
const char* historical(std::uint16_t mask,bool demos) noexcept{
    if(!demos)return "UNKNOWN";
    if(!mask)return "CONTRADICTION";
    return population(mask)==1?"CONFIRMED":"PARTIAL";
}
}
void Runtime::record_state(const Record& r)const{
    std::cout<<"{\"id\":"<<static_cast<unsigned>(r.id);field("owner",owner_->identity());field("context",r.origin_epoch());field("kind",kind_name(r.kind));field("transition",transition_name(r.transition));
    if(r.kind==Kind::DEMO){num("token1_id",r.token1);num("token2_id",r.token2);field("token1",learner_->token_name(r.token1));field("token2",learner_->token_name(r.token2));}
    else{nullfield("token1_id");nullfield("token2_id");nullfield("token1");nullfield("token2");}
    std::cout<<",\"actual\":[";
    if(r.kind==Kind::DEMO){for(std::size_t i=0;i<r.actual.size();++i){if(i)std::cout<<',';const auto& x=r.actual[i];std::cout<<"{\"work_id\":"<<static_cast<unsigned>(x.work_id);num("slot",x.slot);num("binding_index",x.binding_index);field("op",fm17::op_name(x.op));field("functional_status",functional_name(x.outcome));flag("valid_work",x.outcome==Functional::ACCEPTED);std::cout<<'}';}}
    std::cout<<']';num("mask_before",r.mask_before);num("mask_after",r.mask_after);num("generation_before",r.generation_before);num("generation_after",r.generation_after);num("observed_slot",r.observed_slot);num("observed_arrivals",r.observed_arrivals);
    std::cout<<",\"correction\":";if(r.kind==Kind::CORRECTION){std::cout<<"{\"binding_index\":"<<static_cast<unsigned>(r.correction_binding);field("old_op",fm17::op_name(r.old_op));field("new_op",fm17::op_name(r.new_op));num("summary_serial",r.correction_summary_serial);std::cout<<'}';}else std::cout<<"null";
    std::cout<<'}';
}
void Runtime::evidence_event(const char* role)const{
    require(ledger_->size()!=0,"no actual retained evidence to report");
    event("experience_recorded",role,0,owner_->current_slot());std::cout<<",\"record\":";record_state(ledger_->at(ledger_->size()-1));end();
}
bool Runtime::binding_scope_current()const{
    return relearn_01::binding_scope_current(*owner_);
}
const char* Runtime::current_stage()const{
    const bool prior=ledger_->historical_demo_count()!=0||ledger_->last_correction_id()!=0;
    if(prior&&!binding_scope_current())return "INVALIDATED";
    if(ledger_->current_demo_count()==0)return ledger_->last_correction_id()!=0?"INVALIDATED":"UNKNOWN";
    if(learner_->candidate_count()==0)return "CONTRADICTION";
    return learner_->candidate_count()==1?"CONFIRMED":"PARTIAL";
}
bool Runtime::authority_current()const{
    // Current finite authority is never recovered from old historical
    // evidence, an otherwise unique native binding scope, or partial pair
    // consensus. Actual confirmation still revalidates the exact action.
    return bool(ledger_)&&owner_->active()&&ledger_->matches(*owner_)&&
        std::string_view(current_stage())=="CONFIRMED"&&binding_scope_current()&&
        owner_->current_slot()+2<=nc32::OPPORTUNITY_LIMIT&&owner_->seen_arrivals()+2<=nc32::ARRIVAL_LIMIT&&owner_->queue().empty();
}
Result Runtime::query(const std::vector<std::string>& f){
    const bool recall=f[0]=="recall";
    if(f.size()!=2&&!(recall&&f.size()==3))return reject("explicit own recall OWNER [sequence] or explain OWNER required");
    const auto& history=*ledger_;const auto& o=*owner_;const auto& l=*learner_;
    const bool id_present=recall&&f.size()==3;unsigned requested=0;
    const bool legal_id=!id_present||(f[2].size()==1&&f[2][0]>='1'&&f[2][0]<='8');
    if(id_present&&legal_id)requested=static_cast<unsigned>(f[2][0]-'0');
    const bool own=f[1]==o.identity()&&history.matches(o);const bool authorized=own&&legal_id;
    // Wrong-owner queries never expose any evidence record/reference in
    // their query receipt; the ordinary user-privileged result snapshot
    // remains the existing selected actual owner's state, unchanged.
    const Record* selected=nullptr;unsigned last_demo=0,last_correction=0;const char* factual="UNKNOWN";const char* status="REJECTED";
    if(authorized){
        for(std::size_t i=0;i<history.size();++i){const auto& x=history.at(i);if(x.kind==Kind::DEMO)last_demo=x.id;else last_correction=x.id;}
        if(recall){
            const unsigned want=id_present?requested:static_cast<unsigned>(history.size());
            if(want&&want<=history.size()){
                selected=&history.at(want-1);
                factual=selected->kind==Kind::CORRECTION?"INVALIDATED":historical(selected->mask_after,true);status="CONFIRMED";
            }else status="UNKNOWN";
        }else{
            factual=last_demo?historical(history.at(last_demo-1).mask_after,true):"UNKNOWN";
            status=current_stage();
        }
    }
    event("experience_receipt",recall?"recall":"explain",0,o.current_slot());field("query",recall?"RECALL":"EXPLAIN");field("requested_owner",f[1]);
    if(id_present&&legal_id)num("requested_sequence",requested);else nullfield("requested_sequence");
    field("status",status);field("historical_status",factual);if(authorized)field("current_stage",current_stage());else nullfield("current_stage");flag("authority_current",authorized&&authority_current());
    if(authorized){num("candidate_mask",l.candidate_mask());num("candidate_count",l.candidate_count());num("ledger_count",history.size());num("ledger_dropped",history.dropped());}
    else{nullfield("candidate_mask");nullfield("candidate_count");nullfield("ledger_count");nullfield("ledger_dropped");}
    if(last_demo)num("last_demo_id",last_demo);else nullfield("last_demo_id");if(last_correction)num("last_correction_id",last_correction);else nullfield("last_correction_id");
    std::cout<<",\"record\":";if(selected)record_state(*selected);else std::cout<<"null";
    std::cout<<",\"evidence\":[";if(authorized&&!recall){for(std::size_t i=0;i<history.size();++i){if(i)std::cout<<',';record_state(history.at(i));}}else if(selected)record_state(*selected);std::cout<<']';end();
    // No canonical RECALL/EXPLAIN call, observation, correction, candidate
    // update, summary append, resource spend, proposal or activity here.
    validate();if(!authorized)return reject(own?"invalid bounded experience sequence; no own evidence query":"wrong native owner scope; no evidence query");
    return accept(recall?"read-only actual own historical evidence, missing record remains unknown":"read-only actual own finite evidence and current authority; no native effect");
}
} // namespace experience_01
