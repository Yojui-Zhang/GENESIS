#include "runtime.hpp"
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <utility>
#include <unistd.h>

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
        require(fm17::valid_identity(o.identity())&&o.current_slot()<=max_slots&&o.seen_arrivals()<=max_arrivals&&q.renewable&&q.remaining<=1&&q.spent<=q.total_granted&&q.remaining==q.total_granted-q.spent&&o.own_bytes()<=own_cap&&o.management_bytes()<=management_cap,"actual individual authority or capacity invalid");
        for(std::size_t j=0;j<i;++j)require(owners_[j]->identity()!=o.identity(),"duplicate native owner");
        sum+=q.total_granted;
    }
    require(sum<=max_grants,"actual shared explicit grant allowance exhausted");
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
    std::cout<<"{\"selected\":";quote(owners_[selected_]->identity());num("owner_count",count_);num("session_granted",granted());num("session_remaining_grants",max_grants-granted());num("shared_bytes",sizeof(*this));
    std::cout<<",\"caps\":{\"max_owners\":2,\"max_slots_per_owner\":24,\"max_arrivals_per_owner\":48,\"session_total_grant\":4,\"max_available_grant_per_owner\":1,\"max_run_steps\":16,\"queue_cap\":6,\"native_lifetime_grant\":16,\"native_remaining\":4,\"native_activity_operations\":64,\"own_bytes\":32768,\"management_bytes\":8192,\"shared_bytes\":2048,\"checkpoint_bytes\":262144},\"owners\":[";
    for(std::size_t i=0;i<count_;++i){if(i)std::cout<<',';const auto& o=*owners_[i];const auto& q=o.state().curiosity;
        std::cout<<"{\"owner\":";quote(o.identity());field("display_name",o.display_name());field("context",o.context());flag("active",o.active());field("status_zh",!o.active()?"已暫停，需明確恢復":o.current_slot()>=max_slots?"活動上限已達，可儲存":o.seen_arrivals()>=max_arrivals?"需求接收上限已達，仍可處理合法待辦":q.pending_id.empty()?"已啟用，等待合法輸入或工作":"等待操作者回覆實際詢問");std::cout<<",\"state\":";actor_state(o);std::cout<<'}';}
    std::cout<<"]}";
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
        if(o.current_slot()>=max_slots)break;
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
    if(!steps)return idle(o.current_slot()>=max_slots?"effective 24 activity opportunities exhausted; save remains available":"no lawful current known work or paid teaching opportunity; no time advance",o.current_slot()>=max_slots?"已達活動步數上限，仍可儲存。":"目前無合法工作或付費詢問；時間與狀態不變。");
    return okay(steps==n?"requested actual activity steps completed":"bounded activity stopped at lawful idle or effective limit",steps==n?"已完成指定的實際活動步數。":"已執行可用活動，在無合法工作或達上限時停止。",steps);
}
CommandResult Runtime::command(const std::vector<std::string>& f,bool test_mode,unsigned id){
    command_id_=id;const auto cmd=f.empty()?std::string{}:f[0];
    // No recovery or second dispatch after a genuine prospective run
    // commitment. Only input/authority rejection is handled as a user error.
    if(cmd=="run")return run(f);
    bool actual_commit=false;
    try{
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
            require(f.size()==1,"resume takes no arguments");require(!o.active(),"selected individual already active");require(o.current_slot()<max_slots,"effective activity horizon completed");o.resume();actual_commit=true;validate();return okay("explicit selected individual enable; no automatic activity","個體已恢復啟用；尚未自動執行任何工作。");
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
            event("teach_commit",o,o.current_slot());field("operation",cmd);field("phrase",f[1]);field("op",f[2]);end();
            actual_commit=true;const auto status=o.teach(f[1],op,cmd=="correct");
            event("teach_receipt",o,o.current_slot());field("operation",cmd);field("phrase",f[1]);field("op",f[2]);field("status",status);end();validate();
            require(status=="accepted"||status=="rejected","invalid native explicit teaching receipt");
            if(status=="rejected")return reject("actual native explicit teaching or correction rejected","原生個體拒絕這項教導或修正；既有映射未被覆蓋。");
            return okay(cmd=="teach"?"actual exact passive mapping taught; no retrospective work":"actual exact mapping explicitly corrected; only future observations use it",cmd=="teach"?"已實際教導精確映射；既往未知需求不會補成工作。":"已實際修正精確映射；僅供後續需求使用，不更改過往結果。");
        }
        if(cmd=="answer"||cmd=="decline"){
            const bool answer=cmd=="answer";require(f.size()==(answer?3u:2u)&&token(f[1],160,true),"answer/decline requires actual question ID and answer operation if applicable");const auto op=answer?parse(f[2]):fm17::Op::STATUS;
            event("response_commit",o,o.current_slot());field("question_id",f[1]);field("response",cmd);if(answer){field("op",f[2]);}else{nullfield("op");}end();
            actual_commit=true;const auto status=o.respond(f[1],cmd,op);
            event("response_receipt",o,o.current_slot());field("question_id",f[1]);field("response",cmd);if(answer){field("op",f[2]);}else{nullfield("op");}field("status",status);std::cout<<",\"resource\":";resource(o.state().curiosity);end();validate();
            require(status=="accepted"||status=="rejected","invalid native response receipt");if(status=="rejected")return reject("actual native question response rejected","這不是該個體目前有效的實際詢問，或答案無法合法接納；沒有新增知識或退費。");
            return okay(answer?"actual authorized explicit answer accepted; no retrospective execution":"actual authorized explicit decline recorded; no mapping or refund",answer?"有效詢問已接受明確答案；不會補做過去未知需求。":"已記錄拒絕回答；不會猜測映射或退還已支付資源。");
        }
        if(cmd=="grant"){
            require(f.size()==1,"grant takes no arguments");event("grant_commit",o,o.current_slot());num("amount",1);num("session_granted",granted());end();
            const bool allowed=granted()<max_grants;actual_commit=allowed;const auto status=allowed?o.grant_one(o.identity()):std::string("rejected");
            event("grant_receipt",o,o.current_slot());num("amount",1);field("status",status);field("reason",allowed?"actual native explicit grant admission":"effective global four-unit session cap reached; native grant not invoked");std::cout<<",\"resource\":";resource(o.state().curiosity);num("session_granted",granted());end();validate();
            require(status=="accepted"||status=="rejected","invalid actual grant receipt");if(status=="rejected")return reject(allowed?"native grant rejected: current allowance or authority limit":"effective global four-unit session cap reached","資源授權未通過；每個體最多保留一單位，整個候選階段最多四單位。");
            return okay("actual explicitly authorized single native resource unit; no activity or spend","已明確授權選定個體一單位學習資源；未自動執行或消耗。");
        }
        return reject("unknown or unsupported command","不支援此指令。僅接受已列明的個體、教導、回覆、資源、活動與存檔操作。");
    }catch(const std::exception& e){if(actual_commit)throw;return reject(e.what());}
}
} // namespace nc32
