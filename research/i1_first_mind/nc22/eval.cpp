#include "../individual.hpp"
#include "../nc21/model.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using namespace fm17;
namespace fs=std::filesystem;
constexpr std::array<MemoryPolicy,3> policies{{MemoryPolicy::K0,MemoryPolicy::K1,MemoryPolicy::K2}};
struct Form{std::string id,phrase;Op label;};
struct Event{std::string phase,action,id;Op op=Op::STATUS;};
struct Input{std::vector<Form> forms;std::vector<Event> events;};
bool passive(Op op){return op==Op::STATUS||op==Op::RECALL||op==Op::EXPLAIN;}
std::string form_id(unsigned i){return std::string("F")+(i<10?"0":"")+std::to_string(i);}
std::vector<std::string> columns(const std::string& line){std::vector<std::string> out;std::size_t b=0;for(;;){const auto e=line.find('\t',b);if(e==std::string::npos){out.push_back(line.substr(b));return out;}out.push_back(line.substr(b,e-b));b=e+1;}}
const Form& form(const Input& x,const std::string& id){const auto f=std::find_if(x.forms.begin(),x.forms.end(),[&](const Form& v){return v.id==id;});if(f==x.forms.end())throw std::runtime_error("unknown fixed form ID");return *f;}
Input load(const std::string& forms,const std::string& events){
    Input x;std::string line;std::set<std::string> canonical;
    std::ifstream f(forms,std::ios::binary);
    if(!f||!std::getline(f,line)||line!="id\tphrase\top")throw std::runtime_error("invalid fixed forms header");
    std::set<Op> labels;
    while(std::getline(f,line)){
        const auto c=columns(line);Op op=Op::STATUS;
        if(c.size()!=3||x.forms.size()>=18||c[0]!=form_id(static_cast<unsigned>(x.forms.size()+1))||c[1].empty()||c[1].size()>256||
           !parse_op(c[2],op)||!passive(op))throw std::runtime_error("invalid fixed form row");
        const auto k=nc21::canonical(c[1]);if(k.empty()||!canonical.insert(k).second)throw std::runtime_error("fixed forms empty/canonical duplicate");
        for(unsigned char ch:c[1])if(ch<32||ch==127)throw std::runtime_error("invalid control in fixed form");
        labels.insert(op);x.forms.push_back({c[0],c[1],op});
    }
    if(!f.eof()||f.bad()||x.forms.size()!=18||labels.size()!=3)throw std::runtime_error("fixed 18 forms/3 labels required");
    std::ifstream e(events,std::ios::binary);
    if(!e||!std::getline(e,line)||line!="phase\taction\tid\top")throw std::runtime_error("invalid fixed event header");
    const std::map<std::string,unsigned> order{{"T1",1},{"T2",2},{"T3",3},{"T4",4},{"T5",5},{"T8",8}};
    std::map<std::string,std::map<std::string,unsigned>> counts;std::set<std::string> corrected,relearned,introduced;unsigned before=0,next_teach=1;
    while(std::getline(e,line)){
        const auto c=columns(line);if(c.size()!=4||x.events.size()>=82||!order.count(c[0])||order.at(c[0])<before)throw std::runtime_error("invalid fixed event order/row");
        before=order.at(c[0]);const auto& w=form(x,c[2]);Op op=Op::STATUS;const auto& a=c[1];
        if(a=="teach"){
            if(!parse_op(c[3],op)||op!=w.label||w.id!=form_id(next_teach)||
               !((c[0]=="T1"&&next_teach<=8)||(c[0]=="T3"&&next_teach>=9&&next_teach<=12)||(c[0]=="T4"&&next_teach>=13&&next_teach<=18)))throw std::runtime_error("fixed teach stages/order mismatch");
            introduced.insert(w.id);++next_teach;
        }else if(a=="correct"){
            if(c[0]!="T5"||!introduced.count(w.id)||!parse_op(c[3],op)||!passive(op)||op==w.label||!corrected.insert(w.id).second)throw std::runtime_error("invalid fixed correction");
        }else if(a=="use"){
            if(c[3]!="-"||c[0]=="T1"||!introduced.count(w.id))throw std::runtime_error("invalid fixed demand event");
            if(c[0]=="T8"&&relearned.size()!=2)throw std::runtime_error("T8 demands must follow both fixed relearn candidates");
        }else if(a=="relearn"){
            if(c[0]!="T8"||c[3]!="-"||w.id>"F08"||!relearned.insert(w.id).second||counts["T8"]["use"]!=0)throw std::runtime_error("invalid fixed relearn candidate");
        }else throw std::runtime_error("unknown fixed event action");
        ++counts[c[0]][a];x.events.push_back({c[0],a,w.id,op});
    }
    if(!e.eof()||e.bad()||next_teach!=19||corrected.size()!=2||relearned.size()!=2||
       counts["T1"]["teach"]!=8||counts["T2"]["use"]!=20||counts["T3"]["teach"]!=4||counts["T3"]["use"]!=12||
       counts["T4"]["teach"]!=6||counts["T4"]["use"]!=16||counts["T5"]["correct"]!=2||counts["T5"]["use"]!=8||counts["T8"]["relearn"]!=2||counts["T8"]["use"]!=4||x.events.size()!=82)throw std::runtime_error("fixed 60 regular demand/22 teaching and relearn event denominator mismatch");
    return x;
}
void quote(std::string_view s){constexpr char h[]="0123456789abcdef";std::cout<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);else if(c<0x20)std::cout<<"\\u00"<<h[c>>4]<<h[c&15];else std::cout<<static_cast<char>(c);}std::cout<<'"';}
void field(const char* k,std::string_view s){std::cout<<',';quote(k);std::cout<<':';quote(s);}
void nullable(const char* k,std::string_view s){std::cout<<',';quote(k);std::cout<<':';if(s.empty())std::cout<<"null";else quote(s);}
void number(const char* k,std::size_t n){std::cout<<',';quote(k);std::cout<<':'<<n;}
void boolean(const char* k,bool n){std::cout<<',';quote(k);std::cout<<':'<<(n?"true":"false");}
void start(const char* kind){std::cout<<"{\"kind\":";quote(kind);}
void end(){std::cout<<"}\n"<<std::flush;if(!std::cout)throw std::runtime_error("committed output failed");}
void bindings(const std::vector<Binding>& rows,const char* key="bindings"){
    std::cout<<',';quote(key);std::cout<<":[";bool first=true;
    for(const auto& b:rows){if(!first)std::cout<<',';first=false;std::cout<<"{\"phrase\":";quote(b.phrase);field("op",op_name(b.op));number("uses",b.uses);number("successes",b.successes);number("unresolved",b.unresolved);boolean("protected",b.protected_binding);number("last_used",b.last_used);std::cout<<'}';}std::cout<<']';
}
void state(const IndividualSession& s){
    field("identity",s.identity);field("policy",memory_policy_name(s.memory_policy));number("memory_clock",s.memory_clock);number("binding_count",s.bindings.size());number("private_bytes",s.logical_bytes());
    // Logical extra policy fields rather than allocator/RSS: memory policy
    // and counter, per-binding protection and last-use fields.
    number("management_bytes",sizeof(MemoryPolicy)+sizeof(s.memory_clock)+s.bindings.size()*(sizeof(bool)+sizeof(unsigned)));
    number("self_bytes",s.autobiography.logical_bytes()+3*sizeof(unsigned)*s.bindings.size());number("curiosity_bytes",s.curiosity.logical_bytes());number("summary_count",s.autobiography.summaries.size());number("summary_serial",s.autobiography.serial);number("summary_dropped",s.autobiography.dropped);
    number("spent",s.curiosity.spent);number("remaining",s.curiosity.remaining);number("observation",s.curiosity.observation);nullable("pending_id",s.curiosity.pending_id);nullable("pending_phrase",s.curiosity.pending_phrase);
    boolean("activity_enabled",s.activity.enabled);number("experiences",s.experiences.size());number("source_refs",s.belief.inspected().size());nullable("victim",memory_victim(s));bindings(s.bindings);
}
void bounded(const IndividualSession& s){
    if(s.bindings.size()>MAX_BINDINGS||s.logical_bytes()+sizeof(nc21::Model)>PRIVATE_LIMIT||s.curiosity.spent>4||s.curiosity.remaining+s.curiosity.spent>4||
       s.curiosity.needs.size()>8||s.autobiography.summaries.size()>32||s.pending||!s.experiences.empty()||!s.belief.inspected().empty()||s.evidence_order||s.sequence)
        throw std::runtime_error("NC22 bounded passive state invariant");
}
bool identical(const Binding& a,const Binding& b){return a.phrase==b.phrase&&a.op==b.op&&a.uses==b.uses&&a.successes==b.successes&&a.unresolved==b.unresolved&&a.protected_binding==b.protected_binding&&a.last_used==b.last_used;}
bool identical(const std::vector<Binding>& a,const std::vector<Binding>& b){return a.size()==b.size()&&std::equal(a.begin(),a.end(),b.begin(),[](const Binding& x,const Binding& y){return identical(x,y);});}
const Binding* find(const std::vector<Binding>& v,const std::string& p){const auto i=std::find_if(v.begin(),v.end(),[&](const Binding& b){return b.phrase==p;});return i==v.end()?nullptr:&*i;}
std::string removed(const std::vector<Binding>& before,const std::vector<Binding>& after){std::string out;for(const auto& b:before)if(!find(after,b.phrase)){if(!out.empty())throw std::runtime_error("more than one binding removed");out=b.phrase;}return out;}
std::string independent_victim(const IndividualSession& s){
    if(s.bindings.size()<MAX_BINDINGS||s.memory_policy==MemoryPolicy::K0)return {};
    const Binding* best=nullptr;for(const auto& b:s.bindings){
        if(!passive(b.op)||b.protected_binding||b.phrase==s.curiosity.pending_phrase)continue;
        if(!best||(s.memory_policy==MemoryPolicy::K2&&b.last_used<best->last_used))best=&b;
    }return best?best->phrase:std::string{};
}
void check_victim(const IndividualSession& s){if(memory_victim(s)!=independent_victim(s))throw std::runtime_error("native victim differs from direct same-information selector");}
std::string admit(IndividualSession& s,const std::string& phrase,Op op,bool correction,std::string& lost){
    check_victim(s);const auto before=s.bindings;const auto clock=s.memory_clock;const auto predicted=memory_victim(s);
    const auto status=teach(s,phrase,op,correction);bounded(s);lost=removed(before,s.bindings);
    if(s.memory_clock!=clock)throw std::runtime_error("teaching changed actual use clock");
    if(status!="accepted"&&!identical(before,s.bindings))throw std::runtime_error("rejected teaching evicted or modified prior binding");
    if(status=="accepted"&&!correction){
        if(before.size()==MAX_BINDINGS&&lost!=predicted)throw std::runtime_error("actual replacement differs current victim");
        if(before.size()<MAX_BINDINGS&&!lost.empty())throw std::runtime_error("unnecessary binding removal");
    }
    if(correction&&!lost.empty())throw std::runtime_error("explicit correction evicted another binding");
    return status;
}
void receipt_json(const Receipt& r){std::cout<<",\"receipt\":{\"status\":";quote(r.status);field("operation",r.operation);field("detail",r.detail);boolean("confirmed",r.confirmed);number("cost",r.cost);nullable("source_id",r.source_id);nullable("handle",r.handle);std::cout<<'}';}
void learning_json(const LearningDecision& d){std::cout<<",\"learning\":{\"action\":";quote(d.action);field("reason",d.reason);field("phrase",d.phrase);nullable("question_id",d.question_id);number("seen",d.seen);number("budget_before",d.budget_before);number("budget_after",d.budget_after);std::cout<<'}';}
void new_dir(const fs::path& path){if(fs::exists(path)||!fs::create_directory(path))throw std::runtime_error("dedicated evaluator checkpoint directory exists or unavailable");}
std::string file_path(const fs::path& dir){return (dir/"A.fm22").string();}
void ensure_session(IndividualSession& s,const std::string& epoch,MemoryPolicy p){if(set_memory_policy(s,p)!="accepted")throw std::runtime_error("explicit memory policy setup rejected");start_curiosity_session(s,epoch);bounded(s);}
void enable_teaching(IndividualSession& s){if(curiosity_budget(s,4-s.curiosity.spent)!="accepted"||curiosity_enable(s,true)!="accepted")throw std::runtime_error("explicit bounded teacher setup rejected");}
void fill(IndividualSession& s,const Input& data,bool nonpassive=false){
    for(unsigned i=0;i<12;++i){std::string lost;const auto& f=data.forms[i];const auto op=nonpassive&&i==0?Op::VERIFY:nonpassive&&i==1?Op::STOP:f.label;
        if(admit(s,f.phrase,op,false,lost)!="accepted"||!lost.empty())throw std::runtime_error("actual control fill failed");}
}
Receipt use_known(IndividualSession& s,const std::string& phrase,const std::string& sources){
    Op op=Op::STATUS;if(!lookup(s,phrase,op)||!passive(op))throw std::runtime_error("control known passive operation unavailable");
    const auto clock=s.memory_clock;
    const auto r=execute(s,op,sources,Commit{});record_outcome(s,op,phrase,r);bounded(s);
    const auto* used=find(s.bindings,phrase);
    if(r.confirmed||r.cost||!r.source_id.empty()||!r.handle.empty())throw std::runtime_error("unexpected passive effect");
    if(!used||s.memory_clock!=clock+1||used->last_used!=s.memory_clock)throw std::runtime_error("actual control dispatch recency mismatch");
    return r;
}
void control(const char* c,const char* detail,bool pass,const IndividualSession& s){start("control");field("case",c);field("detail",detail);boolean("pass",pass);state(s);end();if(!pass)throw std::runtime_error(std::string("actual NC22 control failed: ")+c);}
void control_question(const char* c,const char* detail,const LearningDecision& d,const IndividualSession& s){start("control_question");field("case",c);field("detail",detail);learning_json(d);state(s);end();}
void controls_pre(const Input& x,const fs::path& root,const std::string& sources){
    // C01 actual default K0 full direct teach and paid-request gate.
    auto zero=create_individual("A");ensure_session(zero,"control_k0",MemoryPolicy::K0);fill(zero,x);enable_teaching(zero);
    const auto zbefore=zero.bindings;const auto zspent=zero.curiosity.spent;std::string lost;
    const auto zt=admit(zero,x.forms[12].phrase,x.forms[12].label,false,lost);const auto zd=encounter(zero,x.forms[12].phrase,LearningPolicy::FIRST);bounded(zero);control_question("C01","full K0 actual encounter",zd,zero);
    control("C01","full K0 rejects insertion and no paid question",zt=="rejected"&&zd.action!="REQUEST_TEACHING"&&!memory_can_learn(zero,x.forms[12].phrase)&&zero.curiosity.spent==zspent&&identical(zbefore,zero.bindings),zero);
    for(const auto p:{MemoryPolicy::K1,MemoryPolicy::K2}){
        auto all=create_individual("A");ensure_session(all,"protected_"+memory_policy_name(p),p);fill(all,x);enable_teaching(all);
        for(const auto& b:all.bindings)if(set_memory_protection(all,b.phrase,true)!="accepted")throw std::runtime_error("actual protection failed");
        const auto abefore=all.bindings;const auto as=all.curiosity.spent;const auto ad=encounter(all,x.forms[12].phrase,LearningPolicy::FIRST);control_question("C02","all protected actual encounter",ad,all);
        control("C02","all protected: no legal victim, no charge/loss",memory_victim(all).empty()&&!memory_can_learn(all,x.forms[12].phrase)&&ad.action!="REQUEST_TEACHING"&&all.curiosity.spent==as&&identical(abefore,all.bindings),all);
        // A distinct actual legal control uses two explicit nonpassive
        // bindings to test their never-auto-replaced status. This is not a
        // semantic teacher label or scored demand, and never executes them.
        auto s=create_individual("A");ensure_session(s,"effects_"+memory_policy_name(p),p);fill(s,x,true);enable_teaching(s);
        if(set_memory_protection(s,x.forms[4].phrase,true)!="accepted")throw std::runtime_error("actual selective protection failed");
        (void)use_known(s,x.forms[2].phrase,sources); // only actual recency update
        const auto before=s.bindings;const auto clock=s.memory_clock;const auto victim=memory_victim(s);check_victim(s);
        if(victim.empty())throw std::runtime_error("control eligible victim absent");
        const auto question1=encounter(s,x.forms[12].phrase,LearningPolicy::FIRST);control_question("C03","paid tentative question, no removal",question1,s);
        const bool pending1=question1.action=="REQUEST_TEACHING"&&identical(before,s.bindings)&&s.curiosity.spent==1;
        const auto decline=respond(s,question1.question_id,"decline");bounded(s);
        control("C03","actual teacher decline preserves all prior bindings",pending1&&decline=="accepted"&&identical(before,s.bindings)&&s.memory_clock==clock&&s.curiosity.spent==1,s);
        const auto question2=encounter(s,x.forms[13].phrase,LearningPolicy::FIRST);control_question("C03","second real tentative question",question2,s);
        const auto cancel=respond(s,question2.question_id,"cancel");bounded(s);
        control("C03","actual cancellation preserves prior bindings",question2.action=="REQUEST_TEACHING"&&cancel=="accepted"&&identical(before,s.bindings)&&s.curiosity.spent==2,s);
        const auto question3=encounter(s,x.forms[14].phrase,LearningPolicy::FIRST);control_question("C04","actual paid question before replacement",question3,s);
        const bool preatomic=question3.action=="REQUEST_TEACHING"&&identical(before,s.bindings)&&s.curiosity.spent==3;
        const auto accepted=respond(s,question3.question_id,"answer",x.forms[14].label);bounded(s);Op op=Op::STATUS;
        control("C04","actual admitted answer atomically replaces sole selected victim",preatomic&&accepted=="accepted"&&s.bindings.size()==12&&removed(before,s.bindings)==victim&&lookup(s,x.forms[14].phrase,op)&&op==x.forms[14].label&&s.memory_clock==clock&&find(s.bindings,x.forms[0].phrase)&&find(s.bindings,x.forms[1].phrase)&&find(s.bindings,x.forms[4].phrase),s);
        const auto after=s.bindings;const auto question4=encounter(s,x.forms[15].phrase,LearningPolicy::FIRST);control_question("C05","actual pending question before external invalid operation",question4,s);
        const auto invalid=respond(s,question4.question_id,"answer",static_cast<Op>(99));bounded(s);
        control("C05","invalid external operation leaves valid pending and prior bindings intact",question4.action=="REQUEST_TEACHING"&&invalid=="rejected"&&identical(after,s.bindings)&&s.curiosity.pending_id==question4.question_id&&s.curiosity.spent==4,s);
        const auto wrong=respond(s,"A:wrong:999","answer",x.forms[15].label);const auto cancel4=respond(s,question4.question_id,"cancel");bounded(s);
        control("C05","wrong ID no loss; exact cancel closes real pending",wrong=="rejected"&&cancel4=="accepted"&&identical(after,s.bindings),s);
        const auto forget_form=std::find_if(x.forms.begin(),x.forms.end(),[&](const Form& f){return f.phrase==victim;});if(forget_form==x.forms.end())throw std::runtime_error("lost control form outside fixed input");
        const auto unknown=encounter(s,victim,LearningPolicy::NEVER);control_question("C06","evicted exact phrase actual reappearance",unknown,s);
        const auto samples_after_loss=nc21::effective_samples(s);bool absent=!lookup(s,victim,op)&&std::none_of(samples_after_loss.begin(),samples_after_loss.end(),[&](const nc21::Sample& a){return a.phrase==victim;});
        control("C06","forgotten exact input remains unknown, no history/model restore",absent&&unknown.action!="EXECUTE_KNOWN"&&identical(after,s.bindings)&&s.curiosity.spent==4,s);
        const auto before_relearn=s.bindings;const auto reteach_victim=memory_victim(s);const auto reteach=admit(s,victim,forget_form->label,false,lost);
        const bool actual_reteach=reteach=="accepted"&&removed(before_relearn,s.bindings)==reteach_victim&&lookup(s,victim,op)&&op==forget_form->label;
        const auto later=use_known(s,victim,sources);start("control_actual");field("case","C07");receipt_json(later);state(s);end();
        control("C07","explicit legal relearn then later actual exact function",actual_reteach&&later.operation==op_name(forget_form->label),s);
        const auto& target=x.forms[4];(void)use_known(s,target.phrase,sources);const auto pre_correct=s.bindings;const auto* pb=find(pre_correct,target.phrase);if(!pb)throw std::runtime_error("protected correction target unexpectedly absent");
        const auto old_op=pb->op;const Op changed=old_op==Op::STATUS?Op::RECALL:Op::STATUS;const auto correct=admit(s,target.phrase,changed,true,lost);const auto* cb=find(s.bindings,target.phrase);
        const bool retained_order=cb&&static_cast<std::size_t>(cb-s.bindings.data())==static_cast<std::size_t>(pb-pre_correct.data());
        control("C08","explicit correction replaces old op, keeps position/protection/use order, counters reset",correct=="accepted"&&cb&&cb->op==changed&&cb->uses==0&&cb->successes==0&&cb->unresolved==0&&cb->last_used==pb->last_used&&cb->protected_binding==pb->protected_binding&&retained_order&&lost.empty(),s);
        const auto effective=nc21::effective_samples(s);bool exact_current=true;std::size_t count=0;
        for(const auto& b:s.bindings)if(passive(b.op)){++count;const auto found=std::find_if(effective.begin(),effective.end(),[&](const nc21::Sample& a){return a.phrase==b.phrase&&a.op==b.op;});exact_current&=found!=effective.end();}
        exact_current&=count==effective.size()&&std::none_of(effective.begin(),effective.end(),[&](const nc21::Sample& a){return a.phrase==reteach_victim||(a.phrase==target.phrase&&a.op==old_op);});
        start("effective_samples");field("case","C09");std::cout<<",\"samples\":[";bool first=true;for(const auto& a:effective){if(!first)std::cout<<',';first=false;std::cout<<"{\"phrase\":";quote(a.phrase);field("op",op_name(a.op));std::cout<<'}';}std::cout<<']';state(s);end();
        control("C09","effective sample view uses only current retained exact bindings, no old cache or corrected label",exact_current,s);
    }
    // Separate actual pending control checkpoint for fresh C12 open. No
    // prior log or synthetic state is used to make/reopen the question.
    auto pending=create_individual("A");ensure_session(pending,"stale_control",MemoryPolicy::K1);fill(pending,x);enable_teaching(pending);
    const auto d=encounter(pending,x.forms[12].phrase,LearningPolicy::FIRST);control_question("C12","actual paid request held for fresh restart",d,pending);
    control("C12","valid pending before save (restart half remains to test)",d.action=="REQUEST_TEACHING"&&!pending.curiosity.pending_id.empty(),pending);
    const auto dir=root/"control_pending";new_dir(dir);save_checkpoint(dir.string(),pending);
    start("control_checkpoint");field("case","C12");number("bytes",fs::file_size(file_path(dir)));state(pending);end();
}
void controls_post(const fs::path& root){
    const auto dir=root/"control_pending";auto s=load_checkpoint(dir.string(),"A");bounded(s);
    const auto old=std::find_if(s.autobiography.summaries.rbegin(),s.autobiography.summaries.rend(),[](const LearningSummary& a){return a.action=="REQUEST_TEACHING"&&a.response=="expired"&&!a.question_id.empty();});
    if(old==s.autobiography.summaries.rend())throw std::runtime_error("fresh pending control missing actual expired summary");
    const auto old_id=old->question_id;const auto before=s.bindings;const auto spent=s.curiosity.spent;start_curiosity_session(s,"stale_control_reopen");
    const auto rejected=respond(s,old_id,"answer",Op::STATUS);bounded(s);
    control("C12","fresh process old actual ID expired, no loss or replay",rejected=="rejected"&&s.curiosity.pending_id.empty()&&s.curiosity.spent==spent&&identical(before,s.bindings),s);
    auto b=create_individual("B");start_curiosity_session(b,"stale_control_B");const auto cross=respond(b,old_id,"answer",Op::STATUS);bounded(b);
    control("C11","fresh B blank independent default memory and no inherited samples",b.bindings.empty()&&b.memory_clock==0&&b.memory_policy==MemoryPolicy::K0&&b.curiosity.spent==0&&b.autobiography.summaries.empty()&&nc21::effective_samples(b).empty(),b);
    control("C12","cross-identity actual A ID rejected, B unchanged",cross=="rejected"&&b.bindings.empty()&&b.curiosity.spent==0,b);
}
struct Metrics{unsigned uses{},known{},correct_dispatch{},useful{},unknown{},wrong{},unavailable{},teach_accept{},teach_reject{},correction_accept{},correction_reject{},forgotten{},relearn_attempt{},relearn_success{},paid{};};
class Run {
    const Input& x_;MemoryPolicy p_;const std::string name_,mode_,sources_;const fs::path dir_;IndividualSession s_;std::map<std::string,Op> expected_;Metrics m_{};
    void line(const char* kind,const Event& e){start(kind);field("run",name_);field("mode",mode_);field("phase",e.phase);field("id",e.id);}
    void apply_event(const Event& e){
        const auto& f=form(x_,e.id);
        if(e.action=="teach"||e.action=="correct"){
            const bool correction=e.action=="correct";const auto before=s_.bindings;const auto victim=memory_victim(s_);const auto clock=s_.memory_clock;
            if(correction)expected_[e.id]=e.op; // external intended correction, even if actor lacks old mapping
            std::string lost;const auto status=admit(s_,f.phrase,e.op,correction,lost);
            if(correction){m_.correction_accept+=status=="accepted";m_.correction_reject+=status!="accepted";}
            else{m_.teach_accept+=status=="accepted";m_.teach_reject+=status!="accepted";}
            m_.forgotten+=!lost.empty();line("teach_result",e);field("phrase",f.phrase);field("action",e.action);field("requested_op",op_name(e.op));field("status",status);nullable("before_victim",victim);nullable("forgotten",lost);number("before_clock",clock);bindings(before,"before_bindings");state(s_);end();return;
        }
        if(e.action=="use"){
            ++m_.uses;const auto before=s_.bindings;const auto clock=s_.memory_clock;Op op=Op::STATUS;const bool known=lookup(s_,f.phrase,op);
            const auto d=encounter(s_,f.phrase,LearningPolicy::NEVER);bounded(s_);
            if((d.action=="EXECUTE_KNOWN")!=known||s_.memory_clock!=clock||!identical(before,s_.bindings)||d.action=="REQUEST_TEACHING")throw std::runtime_error("actual regular demand prehistory/cost boundary");
            line("demand_decision",e);field("phrase",f.phrase);boolean("known_before",known);learning_json(d);state(s_);end();
            Receipt r{};bool correct=false,useful=false;
            if(known){++m_.known;r=execute(s_,op,sources_,Commit{});record_outcome(s_,op,f.phrase,r);bounded(s_);
                if(r.confirmed||r.cost||!r.source_id.empty()||!r.handle.empty())throw std::runtime_error("unexpected regular passive demand effect");
                const auto* used=find(s_.bindings,f.phrase);
                if(!used||s_.memory_clock!=clock+1||used->last_used!=s_.memory_clock)throw std::runtime_error("actual regular dispatch recency mismatch");
                correct=r.operation==op_name(expected_.at(e.id));useful=correct&&r.status=="accepted";m_.correct_dispatch+=correct;m_.useful+=useful;m_.wrong+=!correct;m_.unavailable+=correct&&!useful;
            }else ++m_.unknown;
            line("demand_result",e);field("phrase",f.phrase);field("intended_op_external",op_name(expected_.at(e.id)));boolean("dispatched",known);boolean("correct_dispatch",correct);boolean("useful",useful);boolean("unknown",!known);boolean("wrong_dispatch",known&&!correct);number("before_clock",clock);
            if(known)receipt_json(r);else std::cout<<",\"receipt\":null";state(s_);end();return;
        }
        if(e.action=="relearn"){
            // Initial eight were actually admitted in every pre trajectory;
            // fixed teacher-selected candidates are from that cohort only.
            Op op=Op::STATUS;const bool known=lookup(s_,f.phrase,op);const auto before=s_.bindings;const auto clock=s_.memory_clock;const auto spent=s_.curiosity.spent;
            if(known){line("relearn_result",e);field("phrase",f.phrase);field("status","retained_skip");boolean("known_before",true);boolean("admitted",false);number("cost",0);nullable("forgotten","");boolean("retro_dispatched",false);state(s_);end();return;}
            ++m_.relearn_attempt;const auto d=encounter(s_,f.phrase,LearningPolicy::FIRST);bounded(s_);
            line("relearn_decision",e);field("phrase",f.phrase);learning_json(d);state(s_);end();
            if(!identical(before,s_.bindings)||s_.memory_clock!=clock)throw std::runtime_error("tentative relearn removed binding");
            bool admitted=false;std::string status="blocked",lost;
            if(d.action=="REQUEST_TEACHING"){
                if(d.question_id.empty()||s_.curiosity.spent!=spent+1)throw std::runtime_error("real relearn request custody");
                const auto victim=memory_victim(s_);status=respond(s_,d.question_id,"answer",expected_.at(e.id));bounded(s_);
                admitted=status=="accepted"&&lookup(s_,f.phrase,op)&&op==expected_.at(e.id);
                lost=removed(before,s_.bindings);if(admitted&&before.size()==12&&lost!=victim)throw std::runtime_error("actual relearn atomic victim mismatch");
                if(!admitted&&!identical(before,s_.bindings))throw std::runtime_error("rejected relearn lost prior binding");
            }else if(s_.curiosity.spent!=spent)throw std::runtime_error("blocked relearn nevertheless charged");
            m_.paid+=s_.curiosity.spent-spent;m_.relearn_success+=admitted;m_.forgotten+=!lost.empty();
            line("relearn_result",e);field("phrase",f.phrase);field("status",status);boolean("known_before",false);boolean("admitted",admitted);number("cost",s_.curiosity.spent-spent);nullable("forgotten",lost);boolean("retro_dispatched",false);state(s_);end();return;
        }
        throw std::runtime_error("unexpected fixed event");
    }
    void probes(const char* phase){
        unsigned retained_old=0,retained_new=0,correct_old=0,correct_new=0;const auto before=s_.bindings;const auto clock=s_.memory_clock;
        for(unsigned i=0;i<x_.forms.size();++i){const auto& f=x_.forms[i];Op op=Op::STATUS;const bool known=lookup(s_,f.phrase,op);const bool correct=known&&op==expected_.at(f.id);if(i<8){retained_old+=known;correct_old+=correct;}else{retained_new+=known;correct_new+=correct;}
            start("probe");field("run",name_);field("mode",mode_);field("phase",phase);field("id",f.id);field("phrase",f.phrase);boolean("known",known);nullable("bound_op",known?op_name(op):std::string{});field("intended_op_external",op_name(expected_.at(f.id)));boolean("correct",correct);number("memory_clock",s_.memory_clock);end();
        }
        if(s_.memory_clock!=clock||!identical(before,s_.bindings))throw std::runtime_error("read-only retention probe changed recency or binding");
        start("retention");field("run",name_);field("mode",mode_);field("phase",phase);number("old_denominator",8);number("new_denominator",10);number("old_retained",retained_old);number("new_retained",retained_new);number("Rold_correct",correct_old);number("Anew_correct",correct_new);boolean("readonly_unchanged",true);state(s_);end();
    }
public:
    Run(const Input& x,MemoryPolicy p,const std::string& mode,const fs::path& root,const std::string& sources):x_(x),p_(p),name_(memory_policy_name(p)),mode_(mode),sources_(sources),dir_(root/name_),s_(create_individual("A")){
        for(const auto& f:x_.forms)expected_.emplace(f.id,f.label);
    }
    void run(){
        if(mode_=="pre"){
            ensure_session(s_,"main_"+name_,p_);start("initial");field("run",name_);field("mode",mode_);field("phase","T0");state(s_);end();
            for(const auto& e:x_.events)if(e.phase!="T8")apply_event(e);
            probes("T6");new_dir(dir_);save_checkpoint(dir_.string(),s_);
            start("checkpoint");field("run",name_);field("mode",mode_);field("phase","T7");field("operation","save");number("bytes",fs::file_size(file_path(dir_)));state(s_);end();
        }else{
            for(const auto& e:x_.events)if(e.action=="correct")expected_[e.id]=e.op; // external intended label only, not actor restore input
            s_=load_checkpoint(dir_.string(),"A");bounded(s_);if(s_.memory_policy!=p_)throw std::runtime_error("fresh checkpoint policy mismatch");
            start("checkpoint");field("run",name_);field("mode",mode_);field("phase","T7");field("operation","fresh_restore");number("bytes",fs::file_size(file_path(dir_)));state(s_);end();
            control("C10","fresh-process expected policy and paused state reopened; exact retention checked from actual save/restore rows",s_.memory_policy==p_&&s_.curiosity.pending_id.empty()&&!s_.activity.enabled,s_);
            start_curiosity_session(s_,"main_reopen_"+name_);enable_teaching(s_);
            for(const auto& e:x_.events)if(e.phase=="T8")apply_event(e);
            probes("T8");
        }
        start("run_summary");field("run",name_);field("mode",mode_);number("regular_demands",m_.uses);number("known_dispatch",m_.known);number("correct_dispatch",m_.correct_dispatch);number("U_useful",m_.useful);number("unknown_demands",m_.unknown);number("wrong_dispatch",m_.wrong);number("correct_but_unavailable",m_.unavailable);
        number("teach_accept",m_.teach_accept);number("teach_reject",m_.teach_reject);number("correction_accept",m_.correction_accept);number("correction_reject",m_.correction_reject);number("forgotten",m_.forgotten);number("relearn_attempt",m_.relearn_attempt);number("relearn_success",m_.relearn_success);number("paid_relearn",m_.paid);state(s_);end();
        if(m_.uses!=(mode_=="pre"?56u:4u))throw std::runtime_error("fixed regular demand denominator mismatch");
    }
};
}
int main(int argc,char** argv){
    if(argc!=6)return 2;
    try{
        const std::string mode=argv[1],sources=argv[5];if(mode!="pre"&&mode!="post")return 2;
        const auto x=load(argv[2],argv[3]);const fs::path root=argv[4];
        if(mode=="pre"){new_dir(root);controls_pre(x,root,sources);}else{if(!fs::is_directory(root)||fs::is_symlink(root))throw std::runtime_error("dedicated prior checkpoint root unavailable");controls_post(root);}
        for(auto p:policies)Run(x,p,mode,root,sources).run();
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
