#include "runtime.hpp"
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <utility>
#include <unistd.h>
#ifdef GENESIS_BRIDGE_02
#include <limits>
#endif

namespace nc32 {
namespace {
namespace fs=std::filesystem;
constexpr unsigned max_slots=24,max_arrivals=48,max_grants=4,max_steps=16;
constexpr std::size_t own_cap=32768,management_cap=8192,shared_cap=2048;
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
CommandResult okay(const char* why,const char* zh,unsigned steps=0,int display=-1){return {"accepted",why,zh,steps,display,false};}
CommandResult reject(std::string why,const char* zh="指令未通過限制；未執行新動作。") {return {"rejected",std::move(why),zh,0,-1,false};}
CommandResult idle(const char* why,const char* zh){return {"idle",why,zh,0,-1,false};}
bool passive(fm17::Op op){return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;}
fm17::Op parse(const std::string& text){fm17::Op op;require(fm17::parse_op(text,op)&&passive(op)&&fm17::op_name(op)==text,"expected exact passive operation STATUS, RECALL or EXPLAIN");return op;}
bool token(std::string_view s,std::size_t max,bool colon=false){
    if(s.empty()||s.size()>max)return false;
    for(char c:s)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'||(colon&&c==':')))return false;
    return true;
}
std::string epoch_for(const std::string& base,const std::string& id){require(token(base,59),"invalid bounded fresh epoch base");return base+"-"+id;}
fs::path checkpoint_path(const std::string& filename){
    require(token(filename,128)&&filename!="."&&filename!="..","checkpoint must be a bounded basename in the dedicated current directory");
    fs::path p(filename);const auto st=fs::symlink_status(p);
    require(!fs::exists(st)||fs::is_regular_file(st),"checkpoint path is not a regular file");return p;
}
unsigned step_count(const std::string& s){
    require(!s.empty()&&s.size()<=2,"run requires an integer 1..16");unsigned n=0;
    for(char c:s){require(c>='0'&&c<='9',"run requires an integer 1..16");n=n*10+static_cast<unsigned>(c-'0');}
    require(n>=1&&n<=max_steps,"run requires an integer 1..16");return n;
}
void quote(std::string_view s){
    constexpr char h[]="0123456789abcdef";std::cout<<'"';
    for(unsigned char c:s){if(c=='"'||c=='\\'){std::cout<<'\\'<<static_cast<char>(c);}else if(c<32){std::cout<<"\\u00"<<h[c>>4]<<h[c&15];}else{std::cout<<static_cast<char>(c);}}
    std::cout<<'"';
}
void field(const char* k,std::string_view v){std::cout<<",\""<<k<<"\":";quote(v);}
void num(const char* k,std::uint64_t v){std::cout<<",\""<<k<<"\":"<<v;}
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
#ifdef GENESIS_BRIDGE_02
bool lifetime_mode(LifetimeProfile p) noexcept{return p!=LifetimeProfile::Legacy24;}
const char* lifetime_name(LifetimeProfile p) noexcept{
    switch(p){case LifetimeProfile::A26:return "A26";case LifetimeProfile::B24x2:return "B24x2";case LifetimeProfile::Legacy24:return "Legacy24";}return "INVALID";
}
void lifetime_values(const Owner& o){
    const auto& r=o.retired();num("segment",o.segment());num("local_slot",o.local_slot());num("local_arrivals",o.local_arrivals());num("opportunity_end",o.opportunity_end());num("global_slot",o.current_slot());num("global_arrivals",o.seen_arrivals());
    std::cout<<",\"retired\":{\"switched\":"<<(r.switched?"true":"false");num("arrivals",r.arrivals);num("spent",r.spent);num("granted",r.granted);num("observation",r.observation);num("known_mask",r.known_mask);num("attempted_mask",r.attempted_mask);num("valid_mask",r.valid_mask);num("expired_mask",r.expired_mask);std::cout<<'}';
    std::cout<<",\"current\":{\"known_mask\":"<<o.local_known_mask();num("attempted_mask",o.local_attempted_mask());num("valid_mask",o.local_valid_mask());num("expired_mask",o.local_expired_mask());std::cout<<'}';
    num("metadata_bytes",LIFETIME_METADATA_WIRE_BYTES);num("metadata_memory_bytes",sizeof(LifetimeProfile)+sizeof(RetiredCut));num("metadata_limit",512);
}
#endif
}
void Runtime::actor_state(const Owner& c) const{
    const auto& s=c.state();const auto& q=s.curiosity;const auto mg=c.management_bytes();
    require(c.own_bytes()<=own_cap&&mg<=management_cap,"actual owner snapshot exceeds local capacity");
    std::cout<<"{\"slot\":"<<c.current_slot();num("seen_arrivals",c.seen_arrivals());num("own_bytes",c.own_bytes());num("management_bytes",mg);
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
unsigned Runtime::granted() const noexcept{
    unsigned n=0;for(std::size_t i=0;i<count_;++i)n+=owners_[i]->state().curiosity.total_granted;return n;
}
int Runtime::find(const std::string& id) const noexcept{
    for(std::size_t i=0;i<count_;++i)if(owners_[i]->identity()==id)return static_cast<int>(i);
    return -1;
}
Owner& Runtime::selected(){require(count_&&selected_<count_,"create or open an individual first");return *owners_[selected_];}
void Runtime::validate() const{
    require(count_<=owners_.size()&&(!count_||selected_<count_)&&sizeof(*this)<=shared_cap,"candidate owner selection or shared capacity invalid");
    unsigned sum=0;
    for(std::size_t i=0;i<count_;++i){
        require(owners_[i]!=nullptr,"missing actual owner");const auto& o=*owners_[i];const auto& q=o.state().curiosity;
        require(fm17::valid_identity(o.identity())&&o.current_slot()<=o.opportunity_end()&&o.seen_arrivals()<=max_arrivals&&q.renewable&&q.remaining<=1&&q.spent<=q.total_granted&&q.remaining==q.total_granted-q.spent&&o.own_bytes()<=own_cap&&o.management_bytes()<=management_cap,"actual individual authority or capacity invalid");
        for(std::size_t j=0;j<i;++j)require(owners_[j]->identity()!=o.identity(),"duplicate native owner");
        sum+=q.total_granted;
    }
    require(sum<=max_grants,"actual shared explicit grant allowance exhausted");
#ifdef GENESIS_BRIDGE_02
    if(bridge_mode_)bridge_validate();
#endif
}
CandidateSnapshot Runtime::snapshot() const{
    validate();require(count_!=0,"no actual owner to save");CandidateSnapshot s;s.owners.reserve(count_);s.selected=selected_;
    for(std::size_t i=0;i<count_;++i){s.owners.push_back(owners_[i]->snapshot());}
    return s;
}
void Runtime::event(const char* k,const Owner& o,unsigned slot) const{
    begin(k);num("command_id",command_id_);num("pid",static_cast<unsigned>(::getpid()));field("owner",o.identity());field("context",o.context());num("slot",slot);
}
void Runtime::state() const{
    if(!count_){std::cout<<"null";return;}validate();
    unsigned profile_grants=max_grants,profile_owners=2,profile_slots=max_slots;
#ifdef GENESIS_BRIDGE_02
    if(bridge_mode_){profile_grants=1;profile_owners=1;if(lifetime_mode(lifetime_profile_))profile_slots=26;}
#endif
    std::cout<<"{\"selected\":";quote(owners_[selected_]->identity());num("owner_count",count_);num("session_granted",granted());num("session_remaining_grants",profile_grants-granted());num("shared_bytes",sizeof(*this));
    std::cout<<",\"caps\":{\"max_owners\":"<<profile_owners<<",\"max_slots_per_owner\":"<<profile_slots<<",\"max_arrivals_per_owner\":48,\"session_total_grant\":"<<profile_grants<<",\"max_available_grant_per_owner\":1,\"max_run_steps\":16,\"queue_cap\":6,\"native_lifetime_grant\":16,\"native_remaining\":4,\"native_activity_operations\":64,\"own_bytes\":32768,\"management_bytes\":8192,\"shared_bytes\":2048,\"checkpoint_bytes\":262144},\"owners\":[";
    for(std::size_t i=0;i<count_;++i){if(i)std::cout<<',';const auto& o=*owners_[i];const auto& q=o.state().curiosity;
        std::cout<<"{\"owner\":";quote(o.identity());field("display_name",o.display_name());field("context",o.context());flag("active",o.active());field("status_zh",!o.active()?"已暫停，需明確恢復":o.current_slot()>=o.opportunity_end()?"活動上限已達，可儲存":o.seen_arrivals()>=max_arrivals?"需求接收上限已達，仍可處理合法待辦":q.pending_id.empty()?"已啟用，等待合法輸入或工作":"等待操作者回覆實際詢問");std::cout<<",\"state\":";actor_state(o);std::cout<<'}';}
    std::cout<<']';
#ifdef GENESIS_BRIDGE_02
    if(bridge_mode_){std::cout<<",\"bridge\":";bridge_state();}
    if(lifetime_mode(lifetime_profile_)){const auto& o=*owners_[selected_];std::cout<<",\"lifetime\":{\"profile\":";quote(lifetime_name(o.profile()));lifetime_values(o);std::cout<<'}';}
#endif
    std::cout<<'}';
}
void Runtime::print_result(const std::string& command,const CommandResult& r,unsigned command_id) const{
    begin("result");num("command_id",command_id);num("pid",static_cast<unsigned>(::getpid()));field("command",command);field("status",r.status);field("reason",r.reason);field("reason_zh",r.reason_zh);num("steps",r.steps);
    std::cout<<",\"display\":";if(!count_){std::cout<<"null";}else{const auto i=r.display<0?selected_:static_cast<std::size_t>(r.display);require(i<count_,"invalid actual display owner");std::cout<<"{\"owner\":";quote(owners_[i]->identity());field("kind",command);field("display_name",owners_[i]->display_name());std::cout<<'}';}
    std::cout<<",\"state\":";state();end();
}
CommandResult Runtime::run(const std::vector<std::string>& f){
    if(f.size()!=2)return reject("run requires integer 1..16","請指定 1 到 16 個實際活動步數。");
    unsigned n=0;try{n=step_count(f[1]);}catch(const std::exception& e){return reject(e.what(),"請指定 1 到 16 個實際活動步數。");}
    if(!count_)return reject("create or open an individual first","請先建立或開啟個體。");
    auto& o=selected();if(!o.active())return reject("selected individual paused; explicitly resume first","個體已暫停，請先執行 resume。");
    unsigned steps=0;
    for(;steps<n;++steps){
        if(o.current_slot()>=o.opportunity_end())break;
        const auto v=o.view();if(!v.work_legal&&!v.teach_legal)break;
        require(v.slot==o.current_slot()+1,"invalid actual prospective activity opportunity");
        const auto a=v.work_legal?Action::WORK:Action::TEACH;
        event("decision_commit",o,v.slot);std::cout<<",\"view\":";native_view(v);field("action",nc31::action_name(a));end();
        // After actual decision, no speculative retry or rollback. Any
        // surprising native failure is fatal and leaves actual raw receipts.
        const auto r=o.step();
        event("step_receipt",o,v.slot);flag("accepted",r.accepted);field("action",nc31::action_name(r.action));num("work_id",r.work_id);field("phrase",r.phrase);if(r.action==Action::WORK){field("op",fm17::op_name(r.op));}else{nullfield("op");}field("reason",r.reason);std::cout<<",\"functional\":";functional(r.functional);std::cout<<",\"learning\":";native_decision(r.learning);flag("valid_work",r.accepted&&r.action==Action::WORK&&r.functional.status=="accepted");end();
        require(r.accepted&&r.action==a&&o.current_slot()==v.slot,"actual committed native action failed");
        const auto expired=o.expire();event("expiry_receipt",o,v.slot);std::cout<<",\"expired\":";work_array(expired);end();validate();
    }
    if(!steps)return idle(o.current_slot()>=o.opportunity_end()?(o.opportunity_end()==24?"effective 24 activity opportunities exhausted; save remains available":"effective 26 activity opportunities exhausted; save remains available"):"no lawful current known work or paid teaching opportunity; no time advance",o.current_slot()>=o.opportunity_end()?"已達活動步數上限，仍可儲存。":"目前無合法工作或付費詢問；時間與狀態不變。");
    return okay(steps==n?"requested actual activity steps completed":"bounded activity stopped at lawful idle or effective limit",steps==n?"已完成指定的實際活動步數。":"已執行可用活動，在無合法工作或達上限時停止。",steps);
}
CommandResult Runtime::command(const std::vector<std::string>& f,bool test_mode,unsigned id){
    command_id_=id;const auto cmd=f.empty()?std::string{}:f[0];
    // No recovery or second dispatch after a genuine prospective run
    // commitment. Only input/authority rejection is handled as a user error.
    if(cmd=="run")return run(f);
    bool actual_commit=false;
    try{
#ifdef GENESIS_BRIDGE_02
        if(bridge_mode_){auto special=bridge_command(f,test_mode,actual_commit);if(special)return *special;}
#endif
        if(cmd=="create"){
            require(f.size()==3||f.size()==4,"create requires legal identity, epoch and optional display label");
            require(count_<owners_.size()&&fm17::valid_identity(f[1])&&find(f[1])<0,"one or two distinct legal native identities A, B or test only");
            require(token(f[2],64),"invalid bounded epoch token");
            if(f.size()==4)require(f[3].size()<=128&&nc31::valid_input_phrase(f[3]),"invalid bounded UTF8 display label");
            auto o=std::make_unique<Owner>(f[1],f[2],f.size()==4?f[3]:f[1]);const auto& q=o->state().curiosity;
            require(!o->active()&&q.total_granted==0&&q.spent==0&&o->state().bindings.empty()&&o->state().experiences.empty()&&o->queue().empty()&&o->own_bytes()<=own_cap&&o->management_bytes()<=management_cap,"new owner must be blank, independent and paused");
            selected_=count_;owners_[count_++]=std::move(o);actual_commit=true;validate();
            return okay("created one actual blank paused independent individual; explicitly resume to run","已建立空白獨立個體；尚無映射、資源或經驗。請明確恢復後再運行。");
        }
        if(cmd=="open"){
            require(f.size()==3,"open requires checkpoint basename and fresh epoch base");const auto loaded=load_candidate(checkpoint_path(f[1]));
            require(!loaded.owners.empty()&&loaded.owners.size()<=owners_.size()&&loaded.selected<loaded.owners.size(),"invalid candidate owner selection");
            std::array<std::unique_ptr<Owner>,2> candidate{};unsigned total=0;
            for(std::size_t i=0;i<loaded.owners.size();++i){
                auto o=std::make_unique<Owner>(loaded.owners[i]);const auto fresh=epoch_for(f[2],o->identity());
                require(!o->active()&&fresh!=o->context(),"fresh epoch must differ from saved authority");
                const int old=find(o->identity());if(old>=0){const auto& prev=*owners_[static_cast<std::size_t>(old)];const auto& q=prev.state().curiosity;const auto& restored=o->state().curiosity;
                    require(fresh!=prev.context()&&restored.total_granted>=q.total_granted&&restored.spent>=q.spent&&o->current_slot()>=prev.current_slot()&&o->seen_arrivals()>=prev.seen_arrivals()&&o->display_name()==prev.display_name(),"live open must not reuse current epoch, roll back effective authorization/chronology or relabel an existing owner");}
                for(std::size_t j=0;j<i;++j)require(candidate[j]->identity()!=o->identity(),"duplicate native owner in checkpoint");
                // Native codec already expired old pending authority, no
                // refund. Establish caller-provided fresh own epoch while
                // keeping actual restored activity paused.
                o->pause(fresh);require(!o->active()&&o->own_bytes()<=own_cap&&o->management_bytes()<=management_cap,"restored owner capacity/pause invalid");
                total+=o->state().curiosity.total_granted;candidate[i]=std::move(o);
            }
            for(std::size_t i=0;i<count_;++i){bool retained=false;for(std::size_t j=0;j<loaded.owners.size();++j)if(candidate[j]->identity()==owners_[i]->identity())retained=true;require(retained,"live open must not drop an existing owner or its authorization");}
            require(total<=max_grants,"restored explicit session grant limit exceeded");
            // Commit only after complete both-owner validation; no mutation
            // of prior valid candidate when a user opens an invalid file.
            owners_.swap(candidate);count_=loaded.owners.size();selected_=loaded.selected;actual_commit=true;validate();
            return okay("opened actual validated paused individual checkpoint with fresh authority epochs","已開啟驗證完成的個體存檔；舊詢問權限失效且不退還資源，需明確恢復運行。");
        }
        if(cmd=="exit"){
            require(f.size()==1,"exit takes no arguments");return {"accepted","explicit exit; no implicit save, activity or automatic answer","已結束；不會自動儲存、執行或回覆詢問。",0,-1,true};
        }
        auto& o=selected();
        if(cmd=="choose"){
            require(f.size()==2,"choose requires existing legal identity");const auto i=find(f[1]);require(i>=0,"unknown candidate owner");selected_=static_cast<std::size_t>(i);return okay("selected actual existing independent individual","已切換目前操作的個體，不會交換個體記憶。");
        }
        if(cmd=="inspect"){
            require(f.size()==1||f.size()==2,"inspect accepts zero or one existing identity");const auto i=f.size()==2?find(f[1]):static_cast<int>(selected_);require(i>=0,"unknown candidate owner");return okay("read-only actual individual state; selection, resource and time unchanged","僅檢視真實狀態，不改變目前選擇、資源或時間。",0,i);
        }
        if(cmd=="capabilities"||cmd=="experience"){
            require(f.size()==1,"capabilities/experience takes no arguments");return okay(cmd=="capabilities"?"read-only exact own taught bindings and actual function history":"read-only actual own learning and experience history",cmd=="capabilities"?"僅列出個體已知的精確映射與真實執行紀錄；未教導的近似語句不代表已知。":"僅列出個體自己的實際學習與經驗；尚無紀錄時不會捏造內容。");
        }
        if(cmd=="save"||cmd=="test_save_fail"){
            require(f.size()==2,"save requires checkpoint basename");require(cmd=="save"||test_mode,"test_save_fail only in explicit test mode");
            save_candidate(checkpoint_path(f[1]),snapshot(),cmd=="test_save_fail");
            return okay(cmd=="save"?"actual atomic candidate checkpoint saved":"unexpected injected save returned success",cmd=="save"?"已儲存實際個體及待辦；不執行額外活動。":"測試注入未使儲存失敗，須視為測試異常。");
        }
        if(cmd=="resume"){
            require(f.size()==1,"resume takes no arguments");require(!o.active(),"selected individual already active");require(o.current_slot()<o.opportunity_end(),"effective activity horizon completed");o.resume();actual_commit=true;validate();return okay("explicit selected individual enable; no automatic activity","個體已恢復啟用；尚未自動執行任何工作。");
        }
        if(cmd=="pause"){
            require(f.size()==2&&token(f[1],64),"pause requires a bounded fresh epoch token");require(o.active(),"selected individual already paused");require(f[1]!=o.context(),"fresh epoch must differ from current authority");o.pause(f[1]);actual_commit=true;validate();return okay("selected individual paused, old pending authorization expired without refund","已暫停個體，舊詢問權限失效且已使用資源不退還。");
        }
        if(cmd=="submit"){
            require(f.size()==2&&nc31::valid_input_phrase(f[1]),"submit requires one bounded valid UTF8 phrase");
            const auto next=o.seen_arrivals()+1;const auto slot=o.current_slot()+1;
            event("arrival_commit",o,slot);num("event_id",next);field("phrase",f[1]);end();
            ObservationReceipt r;
            try{r=o.submit(f[1]);}catch(const std::exception& ex){event("observation_rejected",o,slot);field("phrase",f[1]);field("status","rejected");field("reason",ex.what());end();return reject(ex.what(),"個體拒絕接收此需求；沒有新增觀察或工作。");}
            actual_commit=true;event("observation_receipt",o,r.slot);field("status","accepted");num("event_id",r.id);field("phrase",r.phrase);flag("known",r.known);if(r.known){field("op",fm17::op_name(r.op));num("due",r.due);}else{nullfield("op");nullfield("due");}std::cout<<",\"native\":";native_decision(r.native);end();
            require(r.id==next&&r.slot==slot&&r.phrase==f[1]&&r.native.action!="REQUEST_TEACHING","actual observation did not match submitted demand");validate();
            return okay(r.known?"actual known observation queued without execution":"actual unknown observation; no inferred operation, dispatch or paid request",r.known?"精確映射已知，實際工作已排隊，尚未執行。":"個體並不知道這個語句的操作含義；沒有猜測、執行或付費詢問。");
        }
        if(cmd=="teach"||cmd=="correct"){
            require(f.size()==3&&nc31::valid_input_phrase(f[1]),"teach/correct requires exact bounded phrase and passive operation");const auto op=parse(f[2]);
#ifdef GENESIS_BRIDGE_02
            std::optional<compose_01::BindingRef> bridge_old;
            if(bridge_mode_){
                require(bridge_->generation<std::numeric_limits<unsigned>::max(),"bridge learning generation exhausted");
                if(cmd=="correct"){
                    bridge_old=compose_01::binding_ref(o,f[1]);
                    require(o.state().bindings.size()==3&&bridge_old&&bridge_old->op!=op&&bridge_->ledger.can_admit(o)&&o.queue().empty(),"bridge correction must be real, own, closed and have retained evidence capacity");
                    const auto& q=o.state().curiosity;
                    require(q.total_granted==1&&q.spent==1&&!q.remaining&&q.pending_id.empty()&&q.pending_phrase.empty(),"bridge correction requires settled own paid history");
                }else require(o.state().bindings.size()<3&&!compose_01::binding_ref(o,f[1]),"bridge at most three explicit passive mappings");
            }
#endif
            event("teach_commit",o,o.current_slot());field("operation",cmd);field("phrase",f[1]);field("op",f[2]);end();
            std::string status;
#ifdef GENESIS_BRIDGE_02
            if(bridge_mode_&&cmd=="correct"){
                // Same actual native correction, staged together with its
                // required typed evidence before publishing one owner. An
                // inadmissible/drop-prone correction cannot leave an
                // accepted unrecorded mapping in the live owner.
                auto next=o;auto history=bridge_->ledger;auto learner=bridge_->learner;
                status=next.teach(f[1],op,true);
                if(status=="accepted"){
                    if(!history.record_correction(next,learner,*bridge_old,bridge_->generation)||next.own_bytes()+bridge_bytes>own_cap)status="rejected";
                    else{o=std::move(next);bridge_->ledger=std::move(history);bridge_->learner=std::move(learner);++bridge_->generation;actual_commit=true;}
                }
            }else
#endif
            {actual_commit=true;status=o.teach(f[1],op,cmd=="correct");
#ifdef GENESIS_BRIDGE_02
                if(bridge_mode_&&status=="accepted")++bridge_->generation;
#endif
            }
            event("teach_receipt",o,o.current_slot());field("operation",cmd);field("phrase",f[1]);field("op",f[2]);field("status",status);end();
#ifdef GENESIS_BRIDGE_02
            if(bridge_mode_&&cmd=="correct"&&status=="accepted")bridge_evidence("correct");
#endif
            validate();
            require(status=="accepted"||status=="rejected","invalid native explicit teaching receipt");
            if(status=="rejected")return reject("actual native explicit teaching or correction rejected","原生個體拒絕這項教導或修正；既有映射未被覆蓋。");
            return okay(cmd=="teach"?"actual exact passive mapping taught; no retrospective work":"actual exact mapping explicitly corrected; only future observations use it",cmd=="teach"?"已實際教導精確映射；既往未知需求不會補成工作。":"已實際修正精確映射；僅供後續需求使用，不更改過往結果。");
        }
        if(cmd=="answer"||cmd=="decline"){
            const bool answer=cmd=="answer";require(f.size()==(answer?3u:2u)&&token(f[1],160,true),"answer/decline requires actual question ID and answer operation if applicable");const auto op=answer?parse(f[2]):fm17::Op::STATUS;
#ifdef GENESIS_BRIDGE_02
            if(bridge_mode_&&answer)require(o.state().bindings.size()<3&&bridge_->generation<std::numeric_limits<unsigned>::max(),"bridge exact mapping/generation capacity exhausted");
#endif
            event("response_commit",o,o.current_slot());field("question_id",f[1]);field("response",cmd);if(answer){field("op",f[2]);}else{nullfield("op");}end();
            actual_commit=true;const auto status=o.respond(f[1],cmd,op);
            event("response_receipt",o,o.current_slot());field("question_id",f[1]);field("response",cmd);if(answer){field("op",f[2]);}else{nullfield("op");}field("status",status);std::cout<<",\"resource\":";resource(o.state().curiosity);end();
#ifdef GENESIS_BRIDGE_02
            if(bridge_mode_&&answer&&status=="accepted")++bridge_->generation;
#endif
            validate();
            require(status=="accepted"||status=="rejected","invalid native response receipt");if(status=="rejected")return reject("actual native question response rejected","這不是該個體目前有效的實際詢問，或答案無法合法接納；沒有新增知識或退費。");
            return okay(answer?"actual authorized explicit answer accepted; no retrospective execution":"actual authorized explicit decline recorded; no mapping or refund",answer?"有效詢問已接受明確答案；不會補做過去未知需求。":"已記錄拒絕回答；不會猜測映射或退還已支付資源。");
        }
        if(cmd=="grant"){
            require(f.size()==1,"grant takes no arguments");event("grant_commit",o,o.current_slot());num("amount",1);num("session_granted",granted());end();
            unsigned grant_limit=max_grants;
#ifdef GENESIS_BRIDGE_02
            if(bridge_mode_)grant_limit=1;
#endif
            const bool allowed=granted()<grant_limit;actual_commit=allowed;const auto status=allowed?o.grant_one(o.identity()):std::string("rejected");
            event("grant_receipt",o,o.current_slot());num("amount",1);field("status",status);field("reason",allowed?"actual native explicit grant admission":grant_limit==1?"bridge single-unit lifetime profile reached; native grant not invoked":"effective global four-unit session cap reached; native grant not invoked");std::cout<<",\"resource\":";resource(o.state().curiosity);num("session_granted",granted());end();validate();
            require(status=="accepted"||status=="rejected","invalid actual grant receipt");if(status=="rejected")return reject(allowed?"native grant rejected: current allowance or authority limit":grant_limit==1?"bridge single-unit lifetime profile reached":"effective global four-unit session cap reached",grant_limit==1?"橋接研究模式僅允許一單位終身學習資源。":"資源授權未通過；每個體最多保留一單位，整個候選階段最多四單位。");
            return okay("actual explicitly authorized single native resource unit; no activity or spend","已明確授權選定個體一單位學習資源；未自動執行或消耗。");
        }
        return reject("unknown or unsupported command","不支援此指令。僅接受已列明的個體、教導、回覆、資源、活動與存檔操作。");
    }catch(const std::exception& e){if(actual_commit)throw;return reject(e.what());}
}
#ifdef GENESIS_BRIDGE_02
namespace {
using compose_01::BindingRef;
using compose_01::RefSeq;
using compose_01::OpSeq;
using compose_01::Pair;
using compose_01::Learner;
using compose_01::Prediction;
using compose_01::Status;
using compose_01::NativeStep;
using compose_01::Execution;
using bridge_02::Record;
using bridge_02::Kind;
using bridge_02::Functional;
std::string bridge_id(unsigned generation,std::string_view epoch,unsigned ordinal){return "P"+std::to_string(generation)+":"+std::string(epoch)+":"+std::to_string(ordinal);}
bool paid_settled(const Owner& o) noexcept{
    const auto& q=o.state().curiosity;return q.total_granted==1&&q.spent==1&&!q.remaining&&q.pending_id.empty()&&q.pending_phrase.empty();
}
unsigned population(std::uint16_t m) noexcept{unsigned n=0;while(m){m=static_cast<std::uint16_t>(m&(m-1u));++n;}return n;}
const char* historical_status(std::uint16_t mask) noexcept{return !mask?"CONTRADICTION":population(mask)==1?"CONFIRMED":"PARTIAL";}
void bridge_opseq(const char* key,const std::optional<OpSeq>& value){
    std::cout<<",\""<<key<<"\":";if(!value){std::cout<<"null";return;}std::cout<<'[';quote(fm17::op_name((*value)[0]));std::cout<<',';quote(fm17::op_name((*value)[1]));std::cout<<']';
}
void bridge_actualseq(const Execution& e){
    std::cout<<",\"sequence\":[";for(std::size_t i=0;i<e.actual.size();++i){if(i)std::cout<<',';quote(fm17::op_name(e.actual[i].receipt.op));}std::cout<<']';
}
bool legal_bridge_file(std::string_view name,LifetimeProfile profile){
    const std::string_view ext=lifetime_mode(profile)?".lifetime":".bridge";
    if(name.size()<=ext.size()||name.size()>64||name.substr(name.size()-ext.size())!=ext)return false;
    const auto base=name.substr(0,name.size()-ext.size());for(char c:base)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'))return false;
    return !base.empty();
}
fs::path bridge_path(const std::string& name,bool existing,LifetimeProfile profile){
    require(legal_bridge_file(name,profile),"bridge/lifetime checkpoint requires its exact safe typed basename");
    const auto p=checkpoint_path(name);if(existing)require(fs::is_regular_file(fs::symlink_status(p)),"bridge checkpoint does not exist");return p;
}
void bridge_checkpoint_event(const char* kind,unsigned id,std::string_view operation,std::string_view name,std::string_view requested_owner,std::string_view fresh_epoch,std::string_view owner,std::string_view context,std::string_view destination,std::string_view status){
    begin(kind);num("command_id",id);num("pid",static_cast<unsigned>(::getpid()));field("operation",operation);field("name",name);field("requested_owner",requested_owner);field("fresh_epoch",fresh_epoch);field("owner",owner);field("context",context);field("destination",destination);if(!status.empty())field("status",status);end();
}
}
void Runtime::bridge_validate() const{
    require(count_<=1&&bool(bridge_)==bool(count_),"bridge requires exactly one selected own state");if(!count_)return;
    const auto& o=*owners_[0];const auto& x=*bridge_;const auto& s=o.state();const auto& q=s.curiosity;
    require(o.profile()==lifetime_profile_&&o.own_bytes()+bridge_bytes<=own_cap&&q.total_granted<=1&&s.bindings.size()<=3&&x.proposal_count<=x.proposals.size()&&x.ledger.matches(o)&&x.ledger.size()<=bridge_02::Ledger::capacity&&x.generation==s.bindings.size()+x.ledger.size()+x.ledger.boundaries()&&x.ledger.epoch_generation()<=x.generation&&x.ledger.current_demo_count()==x.learner.demonstration_count(),"bridge private, generation or actual own evidence bounds invalid");
    if(x.ledger.size())require(paid_settled(o)&&!s.autobiography.dropped,"bridge learned records require original settled paid history and exact retained provenance");
    for(unsigned i=0;i<x.proposal_count;++i)require(x.proposals[i].id==i+1&&x.proposals[i].generation<=x.generation,"invalid bound frozen bridge proposal");
}
const char* Runtime::bridge_stage() const{
    const auto& x=*bridge_;const auto& o=*owners_[0];
    if((x.ledger.historical_demo_count()||x.ledger.has_correction())&&!bridge_02::binding_scope_current(o))return "INVALIDATED";
    if(!x.ledger.current_demo_count())return x.ledger.has_correction()?"INVALIDATED":"UNKNOWN";
    if(x.learner.contradiction())return "CONTRADICTION";
    return x.learner.candidate_count()==1?"CONFIRMED":"PARTIAL";
}
bool Runtime::bridge_authority() const{
    const auto& o=*owners_[0];return o.active()&&bridge_->ledger.matches(o)&&paid_settled(o)&&!o.state().autobiography.dropped&&bridge_02::binding_scope_current(o)&&std::string_view(bridge_stage())=="CONFIRMED"&&o.queue().empty()&&o.current_slot()<=o.opportunity_end()-2&&o.seen_arrivals()<=ARRIVAL_LIMIT-2;
}
bool Runtime::bridge_proposal_current(const FrozenBridge& f) const{
    if(f.used||f.generation!=bridge_->generation||!bridge_authority())return false;
    const auto& o=*owners_[0];
    if(f.slot!=o.current_slot()||f.arrivals!=o.seen_arrivals()||!compose_01::can_execute_paid_pair(o,f.refs))return false;
    const auto p=bridge_->learner.prediction(f.pair);
    return p.status==Status::KNOWN&&p.sequence&&(*p.sequence)[0]==f.refs[0].op&&(*p.sequence)[1]==f.refs[1].op;
}
std::optional<Pair> Runtime::bridge_tokens(const std::string& a,const std::string& b) const{
    const auto x=bridge_->learner.token_id(a),y=bridge_->learner.token_id(b);if(!x||!y)return {};return Pair{*x,*y};
}
void Runtime::bridge_event(const char* kind,const char* role,unsigned part,unsigned slot) const{
    event(kind,*owners_[0],slot);field("role",role);num("part",part);
}
compose_01::NativeHooks Runtime::bridge_hooks(const char* role){
    // Exactly the same flushed native receipt schemas as normal submit/run,
    // augmented only by the pair role/part and real exact binding index.
    return {
        [this,role](BindingRef r,std::string_view phrase,unsigned slot,unsigned id,unsigned part){bridge_event("arrival_commit",role,part,slot);num("event_id",id);field("phrase",phrase);field("op",fm17::op_name(r.op));num("binding_index",r.index);end();},
        [this,role](const ObservationReceipt& r,unsigned part){bridge_event("observation_receipt",role,part,r.slot);field("status","accepted");num("event_id",r.id);field("phrase",r.phrase);flag("known",r.known);field("op",fm17::op_name(r.op));num("due",r.due);std::cout<<",\"native\":";native_decision(r.native);end();},
        [this,role](const View& v,unsigned part){bridge_event("decision_commit",role,part,v.slot);std::cout<<",\"view\":";native_view(v);field("action","WORK");end();},
        [this,role](const NativeStep& x,unsigned part){const auto& r=x.receipt;bridge_event("step_receipt",role,part,x.slot);flag("accepted",r.accepted);field("action",nc31::action_name(r.action));num("work_id",r.work_id);field("phrase",r.phrase);field("op",fm17::op_name(r.op));num("binding_index",x.binding.index);field("reason",r.reason);std::cout<<",\"functional\":";functional(r.functional);std::cout<<",\"learning\":";native_decision(r.learning);flag("valid_work",r.accepted&&r.functional.status=="accepted");end();},
        [this,role](const NativeStep& x,unsigned part){bridge_event("expiry_receipt",role,part,x.slot);std::cout<<",\"expired\":";work_array(x.expired);end();}
    };
}
void Runtime::bridge_record(const Record& r) const{
    const auto& l=bridge_->learner;
    std::cout<<"{\"id\":"<<static_cast<unsigned>(r.id);field("owner",owners_[0]->identity());field("context",r.origin_epoch());field("kind",bridge_02::kind_name(r.kind));field("transition",bridge_02::transition_name(r.transition));
    if(r.kind==Kind::DEMO){num("token1_id",r.token1);num("token2_id",r.token2);field("token1",l.token_name(r.token1));field("token2",l.token_name(r.token2));}
    else{nullfield("token1_id");nullfield("token2_id");nullfield("token1");nullfield("token2");}
    std::cout<<",\"actual\":[";
    if(r.kind==Kind::DEMO){for(std::size_t i=0;i<r.actual.size();++i){if(i)std::cout<<',';const auto& a=r.actual[i];std::cout<<"{\"work_id\":"<<static_cast<unsigned>(a.work_id);num("slot",a.slot);num("binding_index",a.binding_index);field("op",fm17::op_name(a.op));field("functional_status",bridge_02::functional_name(a.outcome));flag("valid_work",a.outcome==Functional::ACCEPTED);std::cout<<'}';}}
    std::cout<<']';num("mask_before",r.mask_before);num("mask_after",r.mask_after);num("generation_before",r.generation_before);num("generation_after",r.generation_after);num("observed_slot",r.observed_slot);num("observed_arrivals",r.observed_arrivals);
    std::cout<<",\"correction\":";if(r.kind==Kind::CORRECTION){std::cout<<"{\"binding_index\":"<<static_cast<unsigned>(r.correction_binding);field("old_op",fm17::op_name(r.old_op));field("new_op",fm17::op_name(r.new_op));num("summary_serial",r.correction_summary_serial);std::cout<<'}';}else std::cout<<"null";std::cout<<'}';
}
void Runtime::bridge_evidence(const char* role) const{
    bridge_event("experience_recorded",role,0,owners_[0]->current_slot());std::cout<<",\"record\":";bridge_record(bridge_->ledger.at(bridge_->ledger.size()-1));end();
}
void Runtime::bridge_state() const{
    const auto& o=*owners_[0];const auto& x=*bridge_;const auto& l=x.learner;
    std::cout<<"{\"tokens\":[";for(std::uint8_t i=0;i<3;++i){if(i)std::cout<<',';quote(l.token_name(i));}std::cout<<']';
    num("candidate_count",l.candidate_count());num("candidate_mask",l.candidate_mask());num("demonstration_count",l.demonstration_count());num("current_demo_count",x.ledger.current_demo_count());num("historical_demo_count",x.ledger.historical_demo_count());num("last_correction_id",x.ledger.last_correction_id());field("current_stage",bridge_stage());flag("contradiction",l.contradiction());num("generation",x.generation);num("boundaries",x.ledger.boundaries());num("epoch_generation",x.ledger.epoch_generation());flag("authority_current",bridge_authority());num("proposal_count",x.proposal_count);
    std::cout<<",\"proposals\":[";for(unsigned i=0;i<x.proposal_count;++i){if(i)std::cout<<',';const auto& f=x.proposals[i];std::cout<<"{\"id\":";quote(bridge_id(f.generation,o.context(),f.id));num("generation",f.generation);num("slot",f.slot);num("arrivals",f.arrivals);field("token1",l.token_name(f.pair.first));field("token2",l.token_name(f.pair.second));bridge_opseq("sequence",OpSeq{f.refs[0].op,f.refs[1].op});flag("used",f.used);flag("current",bridge_proposal_current(f));std::cout<<'}';}std::cout<<']';
    num("ledger_count",x.ledger.size());num("ledger_dropped",x.ledger.dropped());
    flag("ledger_invalidated",std::string_view(bridge_stage())=="INVALIDATED");std::cout<<",\"ledger\":[";for(std::size_t j=0;j<x.ledger.size();++j){if(j)std::cout<<',';bridge_record(x.ledger.at(j));}std::cout<<']';
    num("learner_bytes",l.logical_bytes());num("ledger_bytes",x.ledger.logical_bytes());num("proposal_bytes",sizeof(x.proposals));num("additional_private_bytes",bridge_bytes);num("total_own_bytes",o.own_bytes()+bridge_bytes);
    std::cout<<",\"caps\":{\"ledger_cap\":"<<bridge_02::Ledger::capacity<<",\"max_proposals\":9,\"additional_private_bytes\":2048,\"effective_grant\":1,\"max_slots\":"<<(lifetime_mode(lifetime_profile_)?26:24)<<",\"max_arrivals\":48}}";
}
CommandResult Runtime::bridge_query(const std::vector<std::string>& f) const{
    const bool recall=f[0]=="recall";if(f.size()!=2&&!(recall&&f.size()==3))return reject("recall OWNER [ID] or explain OWNER requires exact own scope");
    const auto& x=*bridge_;const auto& o=*owners_[0];const bool id_present=recall&&f.size()==3;
    const bool legal_id=!id_present||(f[2].size()==1&&f[2][0]>='1'&&f[2][0]<='6');unsigned requested=0;if(id_present&&legal_id)requested=static_cast<unsigned>(f[2][0]-'0');
    const bool own=f[1]==o.identity()&&x.ledger.matches(o);const bool allowed=own&&legal_id;
    const Record* selected=nullptr;unsigned last_demo=0,last_correction=0;const char* historical="UNKNOWN";const char* status="REJECTED";
    if(allowed){
        for(std::size_t i=0;i<x.ledger.size();++i){const auto& r=x.ledger.at(i);if(r.kind==Kind::DEMO)last_demo=r.id;else last_correction=r.id;}
        if(recall){const unsigned want=id_present?requested:static_cast<unsigned>(x.ledger.size());if(want&&want<=x.ledger.size()){selected=&x.ledger.at(want-1);historical=selected->kind==Kind::CORRECTION?"INVALIDATED":historical_status(selected->mask_after);status="CONFIRMED";}else status="UNKNOWN";}
        else{historical=last_demo?historical_status(x.ledger.at(last_demo-1).mask_after):"UNKNOWN";status=bridge_stage();}
    }
    bridge_event("experience_receipt",recall?"recall":"explain",0,o.current_slot());field("query",recall?"RECALL":"EXPLAIN");field("requested_owner",f[1]);if(id_present&&legal_id)num("requested_sequence",requested);else nullfield("requested_sequence");field("status",status);field("historical_status",historical);if(allowed)field("current_stage",bridge_stage());else nullfield("current_stage");flag("authority_current",allowed&&bridge_authority());
    if(allowed){num("candidate_mask",x.learner.candidate_mask());num("candidate_count",x.learner.candidate_count());num("ledger_count",x.ledger.size());num("ledger_dropped",x.ledger.dropped());}else{nullfield("candidate_mask");nullfield("candidate_count");nullfield("ledger_count");nullfield("ledger_dropped");}
    if(last_demo)num("last_demo_id",last_demo);else nullfield("last_demo_id");if(last_correction)num("last_correction_id",last_correction);else nullfield("last_correction_id");std::cout<<",\"record\":";if(selected)bridge_record(*selected);else std::cout<<"null";std::cout<<",\"evidence\":[";if(allowed&&!recall){for(std::size_t i=0;i<x.ledger.size();++i){if(i)std::cout<<',';bridge_record(x.ledger.at(i));}}else if(selected)bridge_record(*selected);std::cout<<']';end();
    if(!allowed)return reject("wrong owner or invalid historical ID; no evidence exposed in query receipt");
    return okay(recall?"read-only own actual historical evidence; missing record unknown":"read-only retained own evidence and current finite authority",recall?"僅回顧自己實際保留的記錄；缺少記錄仍為未知。":"僅說明實際保留的學習證據及目前能力，不會自動執行。");
}
std::optional<CommandResult> Runtime::bridge_command(const std::vector<std::string>& f,bool test_mode,bool& actual_commit){
    const auto cmd=f.empty()?std::string{}:f[0];
    if(cmd=="create"){
        require(!count_&&(f.size()==6||f.size()==7)&&fm17::valid_identity(f[1])&&token(f[2],64),"bridge create requires a single fresh legal owner, epoch, three opaque tokens and optional display label");
        if(f.size()==7)require(f[6].size()<=128&&nc31::valid_input_phrase(f[6]),"invalid bounded UTF8 display label");
        Learner l(std::array<std::string_view,3>{f[3],f[4],f[5]});auto o=std::make_unique<Owner>(f[1],f[2],f.size()==7?f[6]:f[1],lifetime_profile_);auto x=std::make_unique<BridgeState>(std::move(l),bridge_02::Ledger(*o));
        require(!o->active()&&!o->state().curiosity.total_granted&&o->state().bindings.empty()&&o->own_bytes()+bridge_bytes<=own_cap,"bridge owner must be actual blank paused within bound");
        owners_[0]=std::move(o);bridge_=std::move(x);count_=1;selected_=0;actual_commit=true;validate();return okay("actual blank single bridge owner; finite opaque tokens, no learned mapping or resource","已建立單一空白橋接個體；沒有預先教導對應、順序、經驗或資源。");
    }
    if(cmd=="open"){
        require(!count_&&f.size()==4&&fm17::valid_identity(f[2])&&token(f[3],64),"bridge/lifetime open requires blank process, exact typed basename, expected owner and fresh epoch");const auto p=bridge_path(f[1],true,lifetime_profile_);
        bridge_checkpoint_event("checkpoint_commit",command_id_,cmd,f[1],f[2],f[3],"","","","");
        try{
            auto restored=bridge_02::load(p,f[2],f[3],lifetime_profile_);require(restored.owner.identity()==f[2]&&restored.owner.context()==f[3]&&!restored.owner.active()&&restored.owner.own_bytes()+bridge_bytes<=own_cap&&restored.owner.management_bytes()<=management_cap&&restored.ledger.matches(restored.owner),"bridge restored owner or freshness invalid");
            auto o=std::make_unique<Owner>(std::move(restored.owner));auto x=std::make_unique<BridgeState>(std::move(restored.learner),std::move(restored.ledger),restored.generation);
            owners_[0]=std::move(o);bridge_=std::move(x);count_=1;selected_=0;validate();
        }catch(const std::exception&){owners_[0].reset();bridge_.reset();count_=0;selected_=0;bridge_checkpoint_event("checkpoint_receipt",command_id_,cmd,f[1],f[2],f[3],"","","","rejected");return reject("bridge checkpoint invalid, wrong owner or semantic mismatch; no actual owner opened");}
        actual_commit=true;bridge_checkpoint_event("checkpoint_receipt",command_id_,cmd,f[1],f[2],f[3],owners_[0]->identity(),owners_[0]->context(),"","accepted");return okay("actual own checkpoint restored paused with new epoch; no native replay, refund or authority reuse","已恢復自己實際存檔並建立新權限時段，仍暫停；沒有重播、退款或自動運行。");
    }
    if(cmd=="test_copy"||cmd=="test_negative_retired"){
        const bool retired=cmd=="test_negative_retired";
        require(test_mode&&f.size()==3&&(retired?lifetime_profile_==LifetimeProfile::B24x2:!lifetime_mode(lifetime_profile_)),"isolated test copy requires explicit test mode and matching research profile");const auto source=bridge_path(f[1],true,lifetime_profile_),dest=bridge_path(f[2],false,lifetime_profile_);require(!fs::exists(fs::symlink_status(dest)),"negative checkpoint copy must be new and distinct");
        bridge_checkpoint_event("checkpoint_commit",command_id_,cmd,f[1],"","","","",f[2],"");
        try{if(retired)bridge_02::negative_retired_copy(source,dest);else bridge_02::negative_copy(source,dest);}catch(const std::exception&){bridge_checkpoint_event("checkpoint_receipt",command_id_,cmd,f[1],"","","","",f[2],"rejected");return reject("bridge isolated negative copy rejected");}
        actual_commit=true;bridge_checkpoint_event("checkpoint_receipt",command_id_,cmd,f[1],"","","","",f[2],"accepted");return okay("isolated semantic-negative file copy written; source unchanged","已建立獨立語義不一致測試副本；原存檔未修改。");
    }
    if(cmd=="test_save_fail")return reject("bridge mode uses only test_partial_save, not native candidate save injection");
    if(cmd=="exit")return {};
    require(count_==1&&bool(bridge_),"create or open a bridge individual first");auto& o=selected();auto& x=*bridge_;auto& l=x.learner;
    if(cmd=="recall"||cmd=="explain")return bridge_query(f);
    if(cmd=="switch"){
        require(f.size()==1&&lifetime_mode(lifetime_profile_),"switch requires explicit lifetime research mode and no arguments");
        bridge_event("lifetime_switch_commit","switch",0,o.current_slot());field("profile",lifetime_name(o.profile()));lifetime_values(o);end();
        const bool accepted=o.switch_segment();
        if(accepted){actual_commit=true;require(x.proposal_count==0,"lifetime switch requires prior pause clearing all live proposals");validate();}
        const char* reason=accepted?"actual closed retired prefix retained; second segment paused":!o.queue().empty()?"nonempty actual work queue prevents segment switch":o.segment()!=0?"already switched; no additional segment":o.active()?"explicit pause before switch required":"exact closed first 24-slot cutoff required";
        bridge_event("lifetime_switch_receipt","switch",0,o.current_slot());field("profile",lifetime_name(o.profile()));lifetime_values(o);field("status",accepted?"accepted":"rejected");field("reason",reason);end();
        if(!accepted)return reject(reason,"區段切換未通過；沒有增加活動、資源或變更歷史。");
        return okay(reason,"已保留第一區段實際歷史，進入第二區段但仍暫停；須明確恢復。");
    }
    if(cmd=="pause"){
        require(f.size()==2&&token(f[1],64)&&o.active()&&f[1]!=o.context()&&x.generation<std::numeric_limits<unsigned>::max(),"bridge pause requires active owner and genuinely new bounded epoch");const auto prior=o.context();const auto generation=x.generation,discarded=x.proposal_count;
        bridge_event("pause_commit","pause",0,o.current_slot());field("old_context",prior);field("new_context",f[1]);num("discarded_proposals",discarded);num("generation_before",generation);end();
        try{auto next=o;auto records=x.ledger;next.pause(f[1]);require(records.rebind(next,generation+1)&&!next.active()&&next.own_bytes()+bridge_bytes<=own_cap,"bridge paused historical rebind failed");o=std::move(next);x.ledger=std::move(records);}catch(const std::exception&){bridge_event("pause_receipt","pause",0,o.current_slot());field("old_context",prior);field("new_context",f[1]);num("discarded_proposals",0);num("generation_before",generation);num("generation_after",generation);field("status","rejected");end();return reject("actual native pause or historical epoch transition rejected; previous state retained");}
        x.generation=generation+1;x.proposals={};x.proposal_count=0;actual_commit=true;validate();bridge_event("pause_receipt","pause",0,o.current_slot());field("old_context",prior);field("new_context",o.context());num("discarded_proposals",discarded);num("generation_before",generation);num("generation_after",x.generation);field("status","accepted");end();return okay("actual owner paused with new epoch; cleared live proposals, historical records unchanged","已暫停並更換當前權限時段；舊提案失效，歷史證據保持不變。");
    }
    if(cmd=="save"||cmd=="test_partial_save"){
        const auto& q=o.state().curiosity;const bool bootstrap=!x.ledger.size()&&!q.total_granted&&!q.spent&&!q.remaining&&q.pending_id.empty()&&q.pending_phrase.empty();
        require(f.size()==2&&(cmd=="save"||test_mode)&&!o.active()&&(bootstrap||paid_settled(o))&&o.queue().empty(),"bridge save requires explicitly paused closed blank/unpaid or settled paid owner and test permission if applicable");const auto p=bridge_path(f[1],false,lifetime_profile_);
        bridge_checkpoint_event("checkpoint_commit",command_id_,cmd,f[1],o.identity(),"",o.identity(),o.context(),"","");
        try{bridge_02::save(p,o,l,x.ledger,x.generation,cmd=="test_partial_save");}catch(const std::exception&){bridge_checkpoint_event("checkpoint_receipt",command_id_,cmd,f[1],o.identity(),"",o.identity(),o.context(),"","rejected");return reject("bridge save rejected or injected partial write; prior state and valid file retained");}
        actual_commit=true;bridge_checkpoint_event("checkpoint_receipt",command_id_,cmd,f[1],o.identity(),"",o.identity(),o.context(),"","accepted");return okay(cmd=="save"?"actual bounded own bridge checkpoint saved":"unexpected partial save returned success; test did not pass",cmd=="save"?"實際橋接個體與學習證據已儲存；沒有額外活動。":"部分寫入測試未拒絕，須視為異常。");
    }
    if(cmd=="demonstrate"){
        require(f.size()==5&&x.generation<std::numeric_limits<unsigned>::max(),"demonstrate requires opaque pair and two exact own native phrases");const auto pair=bridge_tokens(f[1],f[2]);const auto first=compose_01::binding_ref(o,f[3]),second=compose_01::binding_ref(o,f[4]);
        require(pair&&first&&second&&bridge_02::binding_scope_current(o)&&x.ledger.can_admit(o)&&l.demonstration_count()<Learner::demo_limit&&paid_settled(o),"demo requires actual complete own exact scope, settled paid history and retained record room");const RefSeq refs{*first,*second};auto permit=compose_01::authorize_paid_pair(o,o.identity(),o.context(),refs);require(permit.has_value(),"demo current full paid-history opportunity not lawful");
        actual_commit=true;const auto r=compose_01::execute_paid_history(o,*permit,bridge_hooks("demonstrate"));require(r.status=="accepted"&&r.actual.size()==2&&permit->used(),"actual committed bridge demo incomplete; preserve and stop");
        require(x.ledger.admit_demo(o,l,*pair,r,x.generation),"actual complete own bridge demo evidence failed admission; preserve and stop");++x.generation;
        bridge_event("demo_receipt","demonstrate",0,o.current_slot());field("token1",f[1]);field("token2",f[2]);flag("complete",true);flag("admitted",true);bridge_actualseq(r);num("candidates",l.candidate_count());num("demonstrations",l.demonstration_count());num("evidence_id",x.ledger.at(x.ledger.size()-1).id);end();bridge_evidence("demonstrate");validate();return okay("actual two committed native attempts retained as own finite demonstration","已實際執行兩項原生操作並儲存自己的有限示範；成功或未知仍由原生收據判定。",2);
    }
    if(cmd=="propose"){
        require(f.size()==3,"propose requires two opaque tokens");const auto pair=bridge_tokens(f[1],f[2]);const auto prediction=pair?l.prediction(*pair):Prediction{Status::REJECTED,std::nullopt,l.candidate_count()};const auto exact=pair?l.exact(*pair):Prediction{Status::REJECTED,std::nullopt,0};const std::string_view stage=bridge_stage();
        const bool invalidated=bool(pair)&&stage=="INVALIDATED";const bool unique=bool(pair)&&stage=="CONFIRMED"&&prediction.status==Status::KNOWN&&bool(prediction.sequence);const char* status=!pair?"REJECTED":invalidated?"INVALIDATED":stage=="CONTRADICTION"?"CONTRADICTION":unique?"KNOWN":"UNKNOWN";
        unsigned new_id=0;bool available=true;if(unique){const auto a=compose_01::primitive_ref(o,(*prediction.sequence)[0]),b=compose_01::primitive_ref(o,(*prediction.sequence)[1]);available=bridge_authority()&&a&&b&&x.proposal_count<x.proposals.size();if(available)available=compose_01::can_execute_paid_pair(o,RefSeq{*a,*b});if(available){new_id=x.proposal_count+1;x.proposals[x.proposal_count++]={new_id,x.generation,o.current_slot(),o.seen_arrivals(),*pair,RefSeq{*a,*b},false};}}
        bridge_event("prediction","propose",0,o.current_slot());field("token1",f[1]);field("token2",f[2]);field("status",status);field("current_stage",stage);bridge_opseq("sequence",unique?prediction.sequence:std::optional<OpSeq>{});field("historical_status",compose_01::status_name(prediction.status));bridge_opseq("historical_sequence",prediction.sequence);flag("authority_current",bridge_authority());field("b0_status",compose_01::status_name(exact.status));bridge_opseq("b0_sequence",exact.sequence);num("candidates",prediction.candidates);num("arrivals",o.seen_arrivals());if(new_id)field("proposal_id",bridge_id(x.generation,o.context(),new_id));else nullfield("proposal_id");end();validate();
        if(!pair||invalidated||!available)return reject(!pair?"unknown opaque token":invalidated?"current finite knowledge invalidated; no execution authority":"unique inference lacks current full exact operation authority or bounded proposal room");
        return okay(new_id?"unique current own proposal frozen; explicit confirmation required":"honest finite ambiguity or contradiction; no native execution",new_id?"已凍結當前唯一推論的操作順序；須明確確認後才執行。":"仍有不確定性或矛盾；沒有可執行提案或自動工作。");
    }
    if(cmd=="confirm"){
        require(f.size()==2,"confirm requires exact frozen current proposal ID");unsigned idx=x.proposal_count;for(unsigned i=0;i<x.proposal_count;++i)if(f[1]==bridge_id(x.proposals[i].generation,o.context(),x.proposals[i].id)){idx=i;break;}
        require(idx<x.proposal_count&&bridge_proposal_current(x.proposals[idx]),"stale, consumed or otherwise unavailable exact proposal; no execution");auto& p=x.proposals[idx];auto permit=compose_01::authorize_paid_pair(o,o.identity(),o.context(),p.refs);require(permit.has_value(),"current paid-history authority unavailable");
        bridge_event("confirm_commit","confirm",0,o.current_slot());field("proposal_id",f[1]);bridge_opseq("sequence",OpSeq{p.refs[0].op,p.refs[1].op});end();p.used=true;actual_commit=true;const auto r=compose_01::execute_paid_history(o,*permit,bridge_hooks("confirm"));require(r.status=="accepted"&&r.actual.size()==2&&permit->used(),"actual confirmed native sequence incomplete; preserve without replay");unsigned valid=0;for(const auto& step:r.actual)valid+=step.receipt.functional.status=="accepted"?1u:0u;
        bridge_event("confirm_receipt","confirm",0,o.current_slot());field("proposal_id",f[1]);bridge_actualseq(r);flag("completed",true);num("valid_work_count",valid);end();validate();return okay("explicit current proposal consumed; actual native work results returned","已消耗這次明確確認並實際執行兩項操作；原生收據保留各自結果。",2);
    }
    // All other commands use the original normal NC32 path. The bridge
    // mode owns only one identity and never invokes a second runtime/parser.
    return {};
}
#endif
} // namespace nc32
