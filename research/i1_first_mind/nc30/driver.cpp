#include "controller.hpp"
#include "policy.hpp"
#include <openssl/sha.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
using namespace nc30;
namespace fs=std::filesystem;
constexpr unsigned episodes=12, forms_per_episode=10, arrivals=48, slots=24, grant=4;
constexpr std::size_t own_cap=32768, management_cap=8192;
constexpr std::array<Kind,4> kinds{{Kind::B0,Kind::B1,Kind::B2,Kind::B3}};
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
bool passive(fm17::Op op){return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;}
std::size_t op_index(fm17::Op op){
    switch(op){case fm17::Op::STATUS:return 0;case fm17::Op::RECALL:return 1;case fm17::Op::EXPLAIN:return 2;default:throw std::runtime_error("nonpassive operation");}
}
const char* policy_name(Kind k){
    switch(k){case Kind::B0:return "B0";case Kind::B1:return "B1";case Kind::B2:return "B2";case Kind::B3:return "B3";}throw std::runtime_error("unknown policy");
}
std::string number_id(char prefix,unsigned n,unsigned width=2){auto s=std::to_string(n);require(s.size()<=width,"number width overflow");return std::string(1,prefix)+std::string(width-s.size(),'0')+s;}
unsigned parse_number(std::string_view s){
    require(!s.empty()&&(s.size()==1||s.front()!='0')&&s.size()<=3,"invalid numeric field");unsigned n=0;
    for(char c:s){require(c>='0'&&c<='9',"invalid numeric field");n=n*10+static_cast<unsigned>(c-'0');}return n;
}
std::vector<std::string> columns(const std::string& s){
    std::vector<std::string> v;std::size_t p=0;
    for(;;){const auto q=s.find('\t',p);v.push_back(s.substr(p,q==std::string::npos?q:q-p));if(q==std::string::npos){break;}p=q+1;}return v;
}
std::string read_text(const fs::path& p){
    require(fs::is_regular_file(fs::symlink_status(p))&&fs::file_size(p)<=1024*1024,"expected bounded regular frozen input");
    std::ifstream in(p,std::ios::binary);require(bool(in),"input open error");
    std::string x(static_cast<std::size_t>(fs::file_size(p)),'\0');in.read(x.data(),static_cast<std::streamsize>(x.size()));
    require(bool(in)&&in.peek()==std::char_traits<char>::eof(),"input read error");return x;
}
std::string sha(std::string_view x){
    unsigned char b[SHA256_DIGEST_LENGTH];require(SHA256(reinterpret_cast<const unsigned char*>(x.data()),x.size(),b)!=nullptr,"SHA256 error");
    const char* h="0123456789abcdef";std::string out;out.reserve(64);for(unsigned char c:b){out.push_back(h[c>>4]);out.push_back(h[c&15]);}return out;
}
std::vector<std::vector<std::string>> tsv(const std::string& x,const char* header,std::size_t n){
    auto p=x.find('\n');require(p!=std::string::npos&&std::string_view(x).substr(0,p)==header,"input header mismatch");
    std::vector<std::vector<std::string>> out;++p;
    while(p<x.size()){
        const auto q=x.find('\n',p);require(q!=std::string::npos&&q>p&&q-p<=2048,"input line malformed");const auto line=x.substr(p,q-p);
        require(line.find('\r')==std::string::npos,"noncanonical line ending");auto v=columns(line);require(v.size()==n,"input columns mismatch");out.push_back(std::move(v));p=q+1;
    }return out;
}

struct Form{std::string id,phrase,response;fm17::Op op{};unsigned delay{};bool initial{};};
struct ActorInput{
    std::map<std::string,Form> form;std::array<std::string,arrivals> events{};
    const Form& at(unsigned event_id)const{return form.at(events.at(event_id-1));}
    const Form& by_phrase(const std::string& phrase)const{
        const auto it=std::find_if(form.begin(),form.end(),[&](const auto& f){return f.second.phrase==phrase;});require(it!=form.end(),"unknown external form phrase");return it->second;
    }
    std::vector<std::pair<std::string,fm17::Op>> initial()const{
        std::vector<std::pair<std::string,fm17::Op>> v;for(const auto& f:form){if(f.second.initial){v.emplace_back(f.second.phrase,f.second.op);}}return v;
    }
};
struct Episode{std::string id,group;std::array<ActorInput,2> source;int priority=-1;};
std::size_t actor_index(std::string_view s){require(s=="A"||s=="B","invalid actor name");return s=="A"?0u:1u;}
const char* actor_name(std::size_t i){require(i<2,"invalid actor index");return i==0?"A":"B";}
std::vector<Episode> load(const std::string& forms,const std::string& events_data,const std::string& priorities){
    std::vector<Episode> out;for(unsigned i=1;i<=episodes;++i){Episode e;e.id=number_id('E',i);out.push_back(std::move(e));}
    std::map<std::string,unsigned> idx;for(unsigned i=0;i<out.size();++i){idx.emplace(out[i].id,i);}
    std::set<std::string> phrases;
    for(const auto& r:tsv(forms,"episode\tgroup\tactor\tform_id\tphrase\top\tresponse\tdelay",8)){
        require(idx.count(r[0])&&(r[1]=="balanced"||r[1]=="asymmetric"||r[1]=="swap"),"invalid episode/group");
        auto& e=out[idx.at(r[0])];if(e.group.empty()){e.group=r[1];}require(e.group==r[1],"episode group mismatch");
        auto& ai=e.source[actor_index(r[2])];const auto i=static_cast<unsigned>(ai.form.size())+1;
        require(i<=forms_per_episode&&r[3]==number_id('F',i)&&!r[4].empty()&&r[4].size()<=256&&phrases.insert(r[4]).second,"invalid/duplicate form");
        fm17::Op op;require(fm17::parse_op(r[5],op)&&passive(op)&&fm17::op_name(op)==r[5],"nonpassive form");
        const auto delay=parse_number(r[7]);const bool initial=i<=3;
        require(initial?(r[6]=="initial"&&delay==0):((r[6]=="answer"||r[6]=="decline")&&delay>=1&&delay<=3),"invalid response/delay");
        require(ai.form.emplace(r[3],Form{r[3],r[4],r[6],op,delay,initial}).second,"duplicate form ID");
    }
    std::map<std::pair<std::string,std::size_t>,unsigned> count;std::map<std::string,unsigned> groups;
    for(const auto& e:out){++groups[e.group];for(const auto& ai:e.source){
        require(ai.form.size()==forms_per_episode,"missing actor forms");std::set<fm17::Op> ops;unsigned decline=0;
        for(const auto& f:ai.form){if(f.second.initial){ops.insert(f.second.op);}else{decline+=f.second.response=="decline";}}
        require(ops.size()==3&&decline==1,"initial ops or decline count invalid");
    }}
    require(phrases.size()==240&&groups["balanced"]==4&&groups["asymmetric"]==4&&groups["swap"]==4,"cohort mismatch");
    for(const auto& r:tsv(events_data,"episode\tactor\tevent_id\tform_id",4)){
        require(idx.count(r[0]),"unknown events episode");auto& e=out[idx.at(r[0])];const auto a=actor_index(r[1]);auto& ai=e.source[a];const auto id=parse_number(r[2]);
        require(id==++count[{e.id,a}]&&id<=arrivals&&ai.form.count(r[3]),"invalid actor external sequence");ai.events.at(id-1)=r[3];
    }
    for(const auto& r:tsv(priorities,"episode\tpriority",2)){
        require(idx.count(r[0]),"unknown priority episode");auto& e=out[idx.at(r[0])];require(e.priority==-1,"duplicate initial priority");e.priority=static_cast<int>(actor_index(r[1]));
    }
    for(const auto& e:out){
        require(e.priority>=0&&e.priority<2,"missing priority");std::array<unsigned,2> u{},first{},second{};
        for(std::size_t a=0;a<2;++a){
            const auto& ai=e.source[a];require(count[{e.id,a}]==arrivals,"missing actor arrivals");std::set<std::string> used;
            for(unsigned i=0;i<arrivals;++i){const auto& id=ai.events[i];used.insert(id);if(!ai.form.at(id).initial){++u[a];if(i<24){++first[a];}else{++second[a];}}}
            require(used.size()==forms_per_episode,"all ten actual forms must occur per actor");
        }
        const auto in=[](unsigned x,unsigned lo,unsigned hi){return x>=lo&&x<=hi;};
        if(e.group=="balanced"){require(in(u[0],20,28)&&in(u[1],20,28),"balanced pressure invalid");}
        else if(e.group=="asymmetric"){require((in(u[0],30,36)&&in(u[1],8,14))||(in(u[1],30,36)&&in(u[0],8,14)),"asymmetric pressure invalid");}
        else{require((in(first[0],15,18)&&in(first[1],4,7)&&in(second[0],4,7)&&in(second[1],15,18))||(in(first[1],15,18)&&in(first[0],4,7)&&in(second[1],4,7)&&in(second[0],15,18)),"swap pressure invalid");}
    }return out;
}
void quote(std::string_view v){
    static constexpr char h[]="0123456789abcdef";std::cout<<'"';
    for(unsigned char c:v){if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);else if(c<32)std::cout<<"\\u00"<<h[c>>4]<<h[c&15];else std::cout<<static_cast<char>(c);}std::cout<<'"';
}
void field(const char* k,std::string_view v){std::cout<<",\""<<k<<"\":";quote(v);}
void num(const char* k,std::size_t n){std::cout<<",\""<<k<<"\":"<<n;}
void flag(const char* k,bool b){std::cout<<",\""<<k<<"\":"<<(b?"true":"false");}
void nullfield(const char* k){std::cout<<",\""<<k<<"\":null";}
void begin(const char* kind){std::cout<<"{\"kind\":";quote(kind);}
void end(){std::cout<<"}\n"<<std::flush;require(bool(std::cout),"raw write error");}
void strings(const std::set<std::string>& a){
    std::cout<<'[';bool first=true;for(const auto& v:a){if(!first){std::cout<<',';}first=false;quote(v);}std::cout<<']';
}
void unsigneds(const std::set<unsigned>& a){
    std::cout<<'[';bool first=true;for(const auto v:a){if(!first){std::cout<<',';}first=false;std::cout<<v;}std::cout<<']';
}
void work_obj(const Work& w){
    std::cout<<"{\"id\":"<<w.id;num("arrived",w.arrived);num("due",w.due);field("phrase",w.phrase);field("op",fm17::op_name(w.op));std::cout<<'}';
}
void work_array(const std::vector<Work>& q){
    std::cout<<'[';for(std::size_t i=0;i<q.size();++i){if(i){std::cout<<',';}work_obj(q[i]);}std::cout<<']';
}
void learning_obj(const fm17::LearningDecision& d){
    std::cout<<"{\"action\":";quote(d.action);field("reason",d.reason);field("phrase",d.phrase);field("question_id",d.question_id);num("seen",d.seen);num("budget_before",d.budget_before);num("budget_after",d.budget_after);std::cout<<'}';
}
void functional_obj(const fm17::Receipt& r){
    std::cout<<"{\"status\":";quote(r.status);field("operation",r.operation);field("detail",r.detail);field("before_status",r.before_status);field("before_value",r.before_value);field("after_status",r.after_status);field("after_value",r.after_value);field("handle",r.handle);field("source_id",r.source_id);num("cost",r.cost);flag("confirmed",r.confirmed);std::cout<<'}';
}
void view_obj(const View& v){
    std::cout<<"{\"slot\":"<<v.slot;flag("work_legal",v.work_legal);flag("teach_legal",v.teach_legal);std::cout<<",\"work\":";if(v.work_legal){work_obj(v.work);}else std::cout<<"null";field("teach_phrase",v.teach_phrase);num("due_now",v.due_now);num("recent_count",v.recent_count);num("remaining",v.remaining);num("spent",v.spent);num("queue_count",v.queue_count);std::cout<<'}';
}
struct ExternalPending{std::string qid,phrase,form_id,response;fm17::Op op{};unsigned paid_slot{},due{};};
void pending_obj(const std::optional<ExternalPending>& p){
    if(!p){std::cout<<"null";return;}
    std::cout<<"{\"question_id\":";quote(p->qid);field("phrase",p->phrase);field("form_id",p->form_id);field("response",p->response);num("paid_slot",p->paid_slot);num("due",p->due);
    if(p->response=="answer"){field("op",fm17::op_name(p->op));}else{nullfield("op");}std::cout<<'}';
}
struct Counters{
    unsigned arrivals{},known_arrivals{},unknown_arrivals{},unknown_unadmitted{},native_unknown_observations{},work_slots{},teach_slots{},wait_slots{},competition_slots{},valid_work{},expired{},unknown_work{},failed_work{},newlearn_success{},paid{},max_wait{},teacher_answers{},teacher_declines{},teacher_rejected{},uncompleted{},learned_unused{},learned_unattempted{};
    std::array<unsigned,3> work_by_op{},valid_by_op{},newlearn_valid_by_op{},initial_valid_by_op{};
    std::map<unsigned,Work> known;
    std::set<unsigned> attempted_ids,valid_ids,expired_ids;
    std::set<std::string> learned,learned_attempted,learned_success_forms;
};
void opcounts(const char* name,const std::array<unsigned,3>& a){
    std::cout<<",\""<<name<<"\":{\"STATUS\":"<<a[0];num("RECALL",a[1]);num("EXPLAIN",a[2]);std::cout<<'}';
}
void counters_obj(const Counters& c){
    std::cout<<"{\"arrivals\":"<<c.arrivals;num("known_arrivals",c.known_arrivals);num("unknown_arrivals",c.unknown_arrivals);num("unknown_unadmitted",c.unknown_unadmitted);num("native_unknown_observations",c.native_unknown_observations);num("work_slots",c.work_slots);num("teach_slots",c.teach_slots);num("wait_slots",c.wait_slots);num("competition_slots",c.competition_slots);num("valid_work",c.valid_work);num("expired",c.expired);num("unknown_work",c.unknown_work);num("failed_work",c.failed_work);num("newlearn_success",c.newlearn_success);num("paid",c.paid);num("max_wait",c.max_wait);num("teacher_answers",c.teacher_answers);num("teacher_declines",c.teacher_declines);num("teacher_rejected",c.teacher_rejected);num("uncompleted",c.uncompleted);num("learned_unused",c.learned_unused);num("learned_unattempted",c.learned_unattempted);num("learned_count",c.learned.size());num("newlearn_success_forms",c.learned_success_forms.size());opcounts("work_by_op",c.work_by_op);opcounts("valid_by_op",c.valid_by_op);opcounts("newlearn_valid_by_op",c.newlearn_valid_by_op);opcounts("initial_valid_by_op",c.initial_valid_by_op);
    std::cout<<",\"learned_phrases\":";strings(c.learned);std::cout<<",\"learned_attempted_phrases\":";strings(c.learned_attempted);std::cout<<",\"learned_success_phrases\":";strings(c.learned_success_forms);std::cout<<",\"attempted_ids\":";unsigneds(c.attempted_ids);std::cout<<",\"valid_ids\":";unsigneds(c.valid_ids);std::cout<<",\"expired_ids\":";unsigneds(c.expired_ids);std::cout<<'}';
}

struct Actor{
    Controller ctrl;Counters score;std::optional<ExternalPending> pending;
    std::size_t index{},source{};
    Actor(std::size_t i,std::size_t j,const ActorInput& input,const std::string& context)
        :ctrl(actor_name(i),context,input.initial()),index(i),source(j){}
};
void check_resource(const Actor& s){
    const auto& c=s.ctrl.state();const auto& q=c.curiosity;
    require(s.ctrl.identity()==actor_name(s.index)&&s.ctrl.context_matches(actor_name(s.index),s.ctrl.context())&&s.ctrl.own_bytes()==c.logical_bytes()&&s.ctrl.own_bytes()<=own_cap&&s.ctrl.management_bytes()<=management_cap,"native own/management identity or capacity");
    require(q.renewable&&q.enabled&&c.activity.enabled&&q.total_granted<=grant&&q.spent+q.remaining==q.total_granted&&q.spent<=q.total_granted&&q.spent==s.score.paid&&q.serial==q.spent,"native operator resource conservation");
    require(!c.goal.active&&!c.pending&&c.sequence==0&&c.evidence_order==0&&c.experiences.empty()&&s.ctrl.queue().size()<=6&&s.ctrl.recent().size()<=12,"no source/goal/confirmed world or excess private queue");
    require(s.ctrl.seen_arrivals()==s.score.arrivals&&q.observation==s.score.native_unknown_observations&&s.score.native_unknown_observations+s.score.unknown_unadmitted==s.score.unknown_arrivals&&s.score.work_slots+s.score.teach_slots+s.score.wait_slots<=s.ctrl.current_slot(),"native chronology/counter mismatch");
    unsigned actual_attempts=0,actual_successes=0;
    for(std::size_t i=0;i<c.autobiography.functions.size();++i){const auto& f=c.autobiography.functions[i];actual_attempts+=f.attempts;actual_successes+=f.successes;require(i<3||f.attempts==0,"nonpassive native function attempt");}
    require(actual_attempts==s.score.work_slots&&actual_successes==s.score.valid_work,"actual passive work counter mismatch");
    require((s.pending&&q.pending_id==s.pending->qid&&q.pending_phrase==s.pending->phrase)||(!s.pending&&q.pending_id.empty()&&q.pending_phrase.empty()),"native and external pending mismatch");
}
void state_obj(const Actor& s){
    check_resource(s);const auto& c=s.ctrl.state();const auto& q=c.curiosity;std::cout<<"{\"slot\":"<<s.ctrl.current_slot();num("seen_arrivals",s.ctrl.seen_arrivals());num("arrivals_in_slot",s.ctrl.arrivals_in_slot());flag("slot_open",s.ctrl.slot_open());flag("acted",s.ctrl.acted());
    num("own_bytes",s.ctrl.own_bytes());num("management_bytes",s.ctrl.management_bytes());num("policy_bytes",0);num("combined_management_bytes",s.ctrl.management_bytes());num("sequence",c.sequence);num("evidence_order",c.evidence_order);num("experience_count",c.experiences.size());flag("goal_active",c.goal.active);flag("native_pending_effect",c.pending);num("memory_clock",c.memory_clock);
    std::cout<<",\"resource\":{\"renewable\":"<<(q.renewable?"true":"false");flag("enabled",q.enabled);num("total_granted",q.total_granted);num("remaining",q.remaining);num("spent",q.spent);num("serial",q.serial);num("observation",q.observation);field("pending_id",q.pending_id);field("pending_phrase",q.pending_phrase);std::cout<<'}';
    flag("activity_enabled",c.activity.enabled);num("activity_operations",c.activity.operations);num("autobio_serial",c.autobiography.serial);num("autobio_dropped",c.autobiography.dropped);num("autobio_count",c.autobiography.summaries.size());
    std::cout<<",\"functions\":[";
    for(std::size_t i=0;i<c.autobiography.functions.size();++i){
        if(i){std::cout<<',';}const auto& f=c.autobiography.functions[i];std::cout<<"{\"op\":";quote(fm17::op_name(static_cast<fm17::Op>(i)));num("attempts",f.attempts);num("successes",f.successes);num("unresolved",f.unresolved);num("rejected",f.rejected);field("last",f.last);std::cout<<'}';
    }
    std::cout<<"],\"bindings\":[";
    for(std::size_t i=0;i<c.bindings.size();++i){
        if(i){std::cout<<',';}const auto& b=c.bindings[i];std::cout<<"{\"phrase\":";quote(b.phrase);field("op",fm17::op_name(b.op));num("uses",b.uses);num("successes",b.successes);num("unresolved",b.unresolved);num("last_used",b.last_used);flag("protected",b.protected_binding);std::cout<<'}';
    }
    std::cout<<"],\"needs\":[";
    for(std::size_t i=0;i<q.needs.size();++i){
        if(i){std::cout<<',';}const auto& n=q.needs[i];std::cout<<"{\"phrase\":";quote(n.phrase);field("state",n.state);num("seen",n.seen);num("first_seen",n.first_seen);num("last_seen",n.last_seen);std::cout<<'}';
    }
    std::cout<<"],\"queue\":";work_array(s.ctrl.queue());std::cout<<",\"recent\":[";
    const auto& recent=s.ctrl.recent();for(std::size_t i=0;i<recent.size();++i){if(i){std::cout<<',';}quote(recent[i]);}
    std::cout<<"]}";
}
void state_field(const Actor& s){std::cout<<",\"state\":";state_obj(s);}
void counters_field(const Counters& s){std::cout<<",\"counters\":";counters_obj(s);}
void external_field(const Actor& s){std::cout<<",\"external_pending\":";pending_obj(s.pending);}
struct Canonical{
    std::string wire;
    void put(std::string_view s){wire+=std::to_string(s.size());wire.push_back(':');wire.append(s);wire.push_back(';');}
    void n(std::size_t v){put(std::to_string(v));}
    void op(fm17::Op v){put(fm17::op_name(v));}
    void work(const Work& w){n(w.id);n(w.arrived);n(w.due);put(w.phrase);op(w.op);}
};
std::string prestate_sha(const Actor& s){
    // Exact bounded fields visible from the native Controller plus native
    // autobiographical/private state and driver counters. No raw struct padding,
    // no future teacher schedule except actual outstanding request.
    Canonical d;const auto& c=s.ctrl.state();const auto& q=c.curiosity;const auto& a=c.autobiography;const auto& v=s.score;
    d.put("NC30 actor prestate v1");d.n(s.index);d.n(s.source);d.put(s.ctrl.identity());d.put(s.ctrl.context());d.n(s.ctrl.current_slot());d.n(s.ctrl.seen_arrivals());d.n(s.ctrl.arrivals_in_slot());d.n(s.ctrl.slot_open());d.n(s.ctrl.acted());d.n(c.sequence);d.n(c.evidence_order);d.n(c.experiences.size());d.put(c.last_reason);d.n(c.pending);d.n(c.memory_clock);d.put(fm17::memory_policy_name(c.memory_policy));d.put(c.goal.scope);d.put(c.goal.key);d.n(c.goal.budget);d.n(c.goal.active);d.n(c.goal.used);
    d.n(c.bindings.size());for(const auto& b:c.bindings){d.put(b.phrase);d.op(b.op);d.n(b.uses);d.n(b.successes);d.n(b.unresolved);d.n(b.protected_binding);d.n(b.last_used);}
    d.n(q.enabled);d.n(q.remaining);d.n(q.spent);d.n(q.observation);d.n(q.serial);d.n(q.renewable);d.n(q.total_granted);d.put(q.epoch);d.put(q.pending_id);d.put(q.pending_phrase);d.n(q.needs.size());for(const auto& n:q.needs){d.put(n.phrase);d.put(n.state);d.n(n.seen);d.n(n.first_seen);d.n(n.last_seen);}
    d.n(c.activity.enabled);d.n(c.activity.operations);d.n(a.serial);d.n(a.dropped);d.n(a.summaries.size());for(const auto& b:a.summaries){d.n(b.serial);d.n(b.cost);d.put(b.phrase);d.put(b.question_id);d.put(b.action);d.put(b.response);d.put(b.old_op);d.put(b.new_op);d.put(b.reason);}
    for(const auto& f:a.functions){d.n(f.attempts);d.n(f.successes);d.n(f.unresolved);d.n(f.rejected);d.put(f.last);}
    d.n(s.ctrl.queue().size());for(const auto& w:s.ctrl.queue())d.work(w);
    d.n(s.ctrl.recent().size());for(const auto& x:s.ctrl.recent())d.put(x);
    d.n(v.arrivals);d.n(v.known_arrivals);d.n(v.unknown_arrivals);d.n(v.unknown_unadmitted);d.n(v.native_unknown_observations);d.n(v.work_slots);d.n(v.teach_slots);d.n(v.wait_slots);d.n(v.competition_slots);d.n(v.valid_work);d.n(v.expired);d.n(v.unknown_work);d.n(v.failed_work);d.n(v.newlearn_success);d.n(v.paid);d.n(v.max_wait);d.n(v.teacher_answers);d.n(v.teacher_declines);d.n(v.teacher_rejected);d.n(v.uncompleted);d.n(v.learned_unused);d.n(v.learned_unattempted);
    for(unsigned n:v.work_by_op){d.n(n);}
    for(unsigned n:v.valid_by_op){d.n(n);}
    for(unsigned n:v.newlearn_valid_by_op){d.n(n);}
    for(unsigned n:v.initial_valid_by_op){d.n(n);}
    d.n(v.known.size());for(const auto& x:v.known)d.work(x.second);
    d.n(v.attempted_ids.size());for(unsigned n:v.attempted_ids)d.n(n);d.n(v.valid_ids.size());for(unsigned n:v.valid_ids)d.n(n);d.n(v.expired_ids.size());for(unsigned n:v.expired_ids)d.n(n);
    d.n(v.learned.size());for(const auto& x:v.learned)d.put(x);d.n(v.learned_attempted.size());for(const auto& x:v.learned_attempted)d.put(x);d.n(v.learned_success_forms.size());for(const auto& x:v.learned_success_forms)d.put(x);
    d.n(bool(s.pending));if(s.pending){d.put(s.pending->qid);d.put(s.pending->phrase);d.put(s.pending->form_id);d.put(s.pending->response);if(s.pending->response=="answer"){d.op(s.pending->op);}d.n(s.pending->paid_slot);d.n(s.pending->due);}
    return sha(d.wire);
}
struct Trace{std::string scope,episode,group,policy,pair,id,side;bool demo=false;};
void event(const char* k,const Trace& t,unsigned slot){
    begin(k);field("scope",t.scope);field("episode",t.episode);field("group",t.group);field("policy",t.policy);field("pair_id",t.pair);num("slot",slot);
    if(!t.id.empty()){field("intervention_id",t.id);if(!t.side.empty()){field("side",t.side);}}
}
void actor_event(const char* k,const Trace& t,const Actor& a,unsigned slot){
    event(k,t,slot);field("actor",actor_name(a.index));field("source_actor",actor_name(a.source));field("owner",a.ctrl.identity());field("context",a.ctrl.context());
}
void actor_obj(const Actor& a){
    std::cout<<"{\"actor\":";quote(actor_name(a.index));field("source_actor",actor_name(a.source));field("owner",a.ctrl.identity());field("context",a.ctrl.context());state_field(a);counters_field(a.score);external_field(a);std::cout<<",\"uncompleted\":";work_array(a.ctrl.queue());std::cout<<'}';
}
bool same_work(const Work& a,const Work& b){return a.id==b.id&&a.arrived==b.arrived&&a.due==b.due&&a.phrase==b.phrase&&a.op==b.op;}
void deliver_due(Actor& s,const Trace& t,unsigned slot){
    if(!s.pending)return;
    require(s.pending->due>=slot,"expired external response not delivered at its due slot");
    if(s.pending->due!=slot)return;
    const auto old=*s.pending;const auto before=s.ctrl.state().curiosity.spent;actor_event("response_commit",t,s,slot);std::cout<<",\"response\":";pending_obj(s.pending);end();
    // Decline carries no intended form label to the actor.
    const auto result=old.response=="answer"?s.ctrl.respond(old.qid,old.response,old.op):s.ctrl.respond(old.qid,old.response);
    if(result=="accepted"){
        if(old.response=="answer"){
            fm17::Op actual;require(fm17::lookup(s.ctrl.state(),old.phrase,actual)&&actual==old.op&&s.score.learned.insert(old.phrase).second,"actual answered binding mismatch");++s.score.teacher_answers;
        }else{++s.score.teacher_declines;fm17::Op actual;require(!fm17::lookup(s.ctrl.state(),old.phrase,actual),"decline produced binding");}
        s.pending.reset();
    }else ++s.score.teacher_rejected;
    actor_event("response_receipt",t,s,slot);std::cout<<",\"response\":";pending_obj(std::optional<ExternalPending>(old));field("status",result);state_field(s);end();
    require(result=="accepted"&&s.ctrl.state().curiosity.spent==before,"external response failed or refunded paid request");
    if(t.demo)std::cerr<<"[實際 "<<actor_name(s.index)<<" 第 "<<slot<<" 槽教師回覆] "<<(old.response=="answer"?"回答 ":"拒絕 ")<<old.phrase<<"；"<<result<<"，不補執行舊需求。\n";
}
void observe_one(Actor& s,const ActorInput& e,const Trace& t,unsigned slot,unsigned id){
    const auto& f=e.at(id);const auto attempts=s.score.work_slots;const auto old_spent=s.ctrl.state().curiosity.spent;const auto old_observation=s.ctrl.state().curiosity.observation;
    actor_event("arrival_commit",t,s,slot);num("event_id",id);field("form_id",f.id);field("phrase",f.phrase);end();
    auto r=s.ctrl.observe(id,f.phrase);++s.score.arrivals;
    require(r.id==id&&r.slot==slot&&r.phrase==f.phrase&&s.ctrl.state().curiosity.spent==old_spent&&s.score.work_slots==attempts,"arrival must not execute or pay");
    const auto new_observation=s.ctrl.state().curiosity.observation;
    if(r.known){
        require(new_observation==old_observation&&passive(r.op)&&r.due==slot+2&&r.native.action=="EXECUTE_KNOWN","known actual arrival receipt mismatch");
        Work w{id,slot,r.due,r.phrase,r.op};require(s.score.known.emplace(id,w).second,"duplicate known arrival");
        const auto& q=s.ctrl.queue();require(std::any_of(q.begin(),q.end(),[&](const Work& j){return same_work(j,w);}),"actual known arrival not queued");++s.score.known_arrivals;
    }else{
        require(r.native.action!="EXECUTE_KNOWN"&&std::none_of(s.ctrl.queue().begin(),s.ctrl.queue().end(),[&](const Work& w){return w.id==id;}),"unknown arrival retroactively queued");++s.score.unknown_arrivals;
        require(new_observation==old_observation||new_observation==old_observation+1,"native unknown observation count invalid");
        if(new_observation==old_observation){++s.score.unknown_unadmitted;}else{++s.score.native_unknown_observations;}
    }
    actor_event("observation_receipt",t,s,slot);num("event_id",r.id);field("form_id",f.id);field("phrase",r.phrase);flag("known",r.known);if(r.known){field("op",fm17::op_name(r.op));num("due",r.due);}else{nullfield("op");nullfield("due");}std::cout<<",\"native\":";learning_obj(r.native);state_field(s);end();
}
std::string act_and_close(Actor& s,const ActorInput& e,const Trace& t,const View& v){
    const auto slot=v.slot;
    const Action selected=s.ctrl.internal_action();
    const Action expected=v.work_legal?Action::WORK:(v.teach_legal?Action::TEACH:Action::WAIT);
    require(selected==expected,"native internal B2 action/view mismatch");
    const char* reason=v.work_legal?"fixed B2 work first":v.teach_legal?"fixed B2 existing legal teaching":"fixed B2 neither activity legal";
    // Explicit, flushed commitment BEFORE the native action.
    actor_event("decision_commit",t,s,slot);std::cout<<",\"view\":";view_obj(v);field("action",action_name(selected));field("reason",reason);flag("forced",false);end();
    const auto before=s.ctrl.state().curiosity.spent;
    auto r=s.ctrl.act(selected);bool valid=false,newlearn=false;
    if(r.accepted&&r.action==selected){
        if(selected==Action::WORK){
            require(r.work_id==v.work.id&&r.phrase==v.work.phrase&&r.op==v.work.op&&passive(r.op)&&slot<=v.work.due&&s.score.known.count(r.work_id),"actual work is not live known queued job");
            const auto& w=s.score.known.at(r.work_id);require(same_work(w,v.work)&&s.score.attempted_ids.insert(r.work_id).second&&!s.score.expired_ids.count(r.work_id),"duplicate/expired work attempt");
            ++s.score.work_slots;++s.score.work_by_op[op_index(r.op)];s.score.max_wait=std::max(s.score.max_wait,slot-w.arrived);
            require(s.ctrl.state().curiosity.spent==before&&r.functional.cost==0&&!r.functional.confirmed&&r.functional.operation==fm17::op_name(r.op),"passive work became effect or wrong operation");
            newlearn=s.score.learned.count(r.phrase)!=0;if(newlearn){s.score.learned_attempted.insert(r.phrase);}
            if(r.functional.status=="accepted"){
                valid=true;++s.score.valid_work;++s.score.valid_by_op[op_index(r.op)];require(s.score.valid_ids.insert(r.work_id).second,"duplicate valid work score");
                if(newlearn){++s.score.newlearn_success;++s.score.newlearn_valid_by_op[op_index(r.op)];s.score.learned_success_forms.insert(r.phrase);}else ++s.score.initial_valid_by_op[op_index(r.op)];
            }else if(r.functional.status=="unknown")++s.score.unknown_work;else ++s.score.failed_work;
        }else if(selected==Action::TEACH){
            require(!s.pending&&r.work_id==0&&r.learning.action=="REQUEST_TEACHING"&&r.learning.phrase==v.teach_phrase&&!r.learning.question_id.empty(),"actual paid request not current eligible need");
            const auto& f=e.by_phrase(r.learning.phrase);require(!f.initial&&s.ctrl.state().curiosity.spent==before+1&&r.learning.budget_before==v.remaining&&r.learning.budget_after+1==r.learning.budget_before,"actual teaching resource/request mismatch");
            ++s.score.teach_slots;++s.score.paid;
            s.pending=ExternalPending{r.learning.question_id,f.phrase,f.id,f.response,f.response=="answer"?f.op:fm17::Op::STATUS,slot,slot+f.delay};
            require(s.ctrl.state().curiosity.pending_id==s.pending->qid&&s.ctrl.state().curiosity.pending_phrase==s.pending->phrase,"actual paid native pending ID mismatch");
        }else {
            require(r.work_id==0&&s.ctrl.state().curiosity.spent==before,"WAIT must not pay or perform work");++s.score.wait_slots;
        }
    }
    actor_event("step_receipt",t,s,slot);flag("accepted",r.accepted);field("action",action_name(r.action));num("work_id",r.work_id);field("phrase",r.phrase);
    if(r.action==Action::WORK){field("op",fm17::op_name(r.op));}else{nullfield("op");}field("reason",r.reason);std::cout<<",\"functional\":";functional_obj(r.functional);std::cout<<",\"learning\":";learning_obj(r.learning);flag("valid_work",valid);flag("newly_learned_work",newlearn);state_field(s);external_field(s);end();
    require(r.accepted&&r.action==selected,"actual committed activity rejected");
    const auto expired=s.ctrl.expire();
    for(const auto& w:expired){
        require(w.due==slot&&s.score.known.count(w.id)&&same_work(s.score.known.at(w.id),w)&&!s.score.attempted_ids.count(w.id)&&s.score.expired_ids.insert(w.id).second,"invalid actual expired queued work");
        ++s.score.expired;s.score.max_wait=std::max(s.score.max_wait,slot-w.arrived);
    }
    actor_event("expiry_receipt",t,s,slot);std::cout<<",\"expired\":";work_array(expired);end();
    require(!s.ctrl.slot_open()&&s.score.work_slots+s.score.teach_slots+s.score.wait_slots==slot,"slot closed without exactly one opportunity");
    actor_event("slot_end",t,s,slot);state_field(s);counters_field(s.score);external_field(s);end();
    if(t.demo){
        std::cerr<<"[實際 "<<actor_name(s.index)<<" 第 "<<slot<<" 槽] 可執行工作 "<<(v.work_legal?v.work.phrase:"無")<<"；可詢問 "<<(v.teach_legal?v.teach_phrase:"無")<<"；可用資源 "<<v.remaining<<"，選擇 "<<action_name(selected);
        if(selected==Action::WORK)std::cerr<<"／實際回覆 "<<r.functional.status<<(r.functional.detail.empty()?"":("："+r.functional.detail));
        else if(selected==Action::TEACH)std::cerr<<"／實際請求 "<<r.learning.question_id<<"，沒有自動執行";
        std::cerr<<"；本槽過期 "<<expired.size()<<"。\n";
    }

    Canonical sem;sem.n(slot);sem.put(action_name(selected));sem.n(r.work_id);sem.put(r.phrase);
    if(selected==Action::WORK){sem.op(r.op);}sem.put(r.functional.status);sem.n(valid);sem.n(newlearn);sem.put(r.learning.action);sem.put(r.learning.phrase);
    sem.n(expired.size());for(const auto& w:expired){sem.work(w);}
    const auto& own=s.ctrl.state();const auto& q=own.curiosity;
    sem.n(q.total_granted);sem.n(q.remaining);sem.n(q.spent);sem.n(q.observation);sem.put(q.pending_phrase);
    sem.n(own.bindings.size());for(const auto& b:own.bindings){sem.put(b.phrase);sem.op(b.op);sem.n(b.uses);sem.n(b.successes);sem.n(b.unresolved);}
    sem.n(q.needs.size());for(const auto& n:q.needs){sem.put(n.phrase);sem.put(n.state);sem.n(n.seen);sem.n(n.first_seen);sem.n(n.last_seen);}
    sem.n(s.ctrl.queue().size());for(const auto& w:s.ctrl.queue()){sem.work(w);}
    sem.n(s.ctrl.recent().size());for(const auto& p:s.ctrl.recent()){sem.put(p);}
    if(s.pending){sem.put(s.pending->phrase);sem.put(s.pending->response);sem.n(s.pending->due);}else{sem.put("");}
    sem.n(s.score.valid_work);sem.n(s.score.newlearn_success);sem.n(s.score.expired);sem.n(s.score.teacher_answers);sem.n(s.score.teacher_declines);sem.n(s.score.work_slots);sem.n(s.score.wait_slots);
    return sha(sem.wire);
}
void finish(Actor& s,const Trace& t){
    require(s.ctrl.current_slot()==slots&&!s.ctrl.slot_open()&&s.score.arrivals==arrivals&&s.score.work_slots+s.score.teach_slots+s.score.wait_slots==slots,"incomplete actual session");
    const auto& q=s.ctrl.queue();
    for(const auto& w:q){require(w.due>slots&&w.arrived<=slots&&s.score.known.count(w.id)&&!s.score.attempted_ids.count(w.id)&&!s.score.expired_ids.count(w.id),"invalid terminal remaining job");s.score.max_wait=std::max(s.score.max_wait,slots-w.arrived);}
    s.score.uncompleted=static_cast<unsigned>(q.size());s.score.learned_unused=static_cast<unsigned>(s.score.learned.size()-s.score.learned_success_forms.size());s.score.learned_unattempted=static_cast<unsigned>(s.score.learned.size()-s.score.learned_attempted.size());
    require(s.score.known_arrivals==s.score.work_slots+s.score.expired+s.score.uncompleted&&s.score.valid_work+s.score.unknown_work+s.score.failed_work==s.score.work_slots&&s.score.paid==s.score.teach_slots&&s.score.paid==s.score.teacher_answers+s.score.teacher_declines+static_cast<unsigned>(bool(s.pending))&&(!s.pending||s.pending->due>slots),"terminal work or paid ledger mismatch");
    if(t.demo)std::cerr<<"[同次實際個體結果] "<<actor_name(s.index)<<" 成功工作 "<<s.score.valid_work<<"，新學後成功 "<<s.score.newlearn_success<<"，過期 "<<s.score.expired<<"，未完成 "<<s.score.uncompleted<<"，付費詢問 "<<s.score.paid<<"，剩餘 "<<s.ctrl.state().curiosity.remaining<<"。\n";
}
constexpr std::size_t shared_cap=2048;
struct Pair {
    std::array<Actor,2> actor;Pool pool;Policy allocator;Kind current_kind;
    std::array<std::size_t,2> order;int initial_priority;
    std::vector<int> allocation_by_source;std::vector<std::string> semantic;
    unsigned both_requests=0,unequal_requests=0;
    Pair(const Episode& e,Kind k,bool swap,const std::array<std::string,2>& context)
      :actor{{Actor(0,swap?1:0,e.source[swap?1:0],context[0]),Actor(1,swap?0:1,e.source[swap?0:1],context[1])}},
       pool(k==Kind::B0),allocator(k,swap?1-e.priority:e.priority),current_kind(k),order(swap?std::array<std::size_t,2>{1,0}:std::array<std::size_t,2>{0,1}),initial_priority(swap?1-e.priority:e.priority){}
};
void check_pool(const Pair& p){
    const auto l=p.pool.ledger();const auto& a=p.actor[0].ctrl.state().curiosity;const auto& b=p.actor[1].ctrl.state().curiosity;
    check_resource(p.actor[0]);check_resource(p.actor[1]);
    require(p.pool.logical_bytes()+p.allocator.logical_bytes()<=shared_cap&&l.allocated_a==a.total_granted&&l.allocated_b==b.total_granted&&l.unreleased+l.pool+a.remaining+b.remaining+a.spent+b.spent==grant,"actual shared and private grant conservation");
    require(l.unreleased+l.pool+l.allocated_a+l.allocated_b==grant&&l.last_transfer_slot<=l.slot&&l.slot<=slots,"actual shared pool ledger chronology");
    if(p.current_kind==Kind::B0)require(l.reserved_a+l.reserved_b==l.pool,"reserved pool cannot transfer ownership");else require(!l.reserved_a&&!l.reserved_b,"dynamic pool contains reservation");
}
void pool_obj(const Pool& pool,std::size_t allocator_bytes){
    const auto l=pool.ledger();std::cout<<"{\"unreleased\":"<<l.unreleased;num("pool",l.pool);num("reserved_a",l.reserved_a);num("reserved_b",l.reserved_b);num("allocated_a",l.allocated_a);num("allocated_b",l.allocated_b);num("slot",l.slot);num("last_transfer_slot",l.last_transfer_slot);num("pool_bytes",pool.logical_bytes());num("allocator_bytes",allocator_bytes);num("shared_bytes",pool.logical_bytes()+allocator_bytes);std::cout<<'}';
}
void pool_field(const Pair& p){check_pool(p);std::cout<<",\"pool\":";pool_obj(p.pool,p.allocator.logical_bytes());}
void actor_array(const Pair& p){std::cout<<",\"actors\":[";actor_obj(p.actor[0]);std::cout<<',';actor_obj(p.actor[1]);std::cout<<']';}
void signed_field(const char* name,int n){std::cout<<",\""<<name<<"\":"<<n;}
void bools(const std::array<bool,2>& a){std::cout<<'['<<(a[0]?"true":"false")<<','<<(a[1]?"true":"false")<<']';}
void allocation_view_obj(const AllocationView& v){
    std::cout<<"{\"slot\":"<<v.slot<<",\"can_receive\":";bools(v.can_receive);std::cout<<",\"available\":";bools(v.available);std::cout<<",\"signals\":[";quote(signal_name(v.signals[0]));std::cout<<',';quote(signal_name(v.signals[1]));std::cout<<"],\"allocated\":["<<v.allocated[0]<<','<<v.allocated[1]<<"]}";
}
void allocation_view_field(const AllocationView& v){std::cout<<",\"view\":";allocation_view_obj(v);}
void resource_obj(const Actor& a){
    const auto& q=a.ctrl.state().curiosity;std::cout<<"{\"actor\":";quote(actor_name(a.index));field("source_actor",actor_name(a.source));field("owner",a.ctrl.identity());field("context",a.ctrl.context());num("total_granted",q.total_granted);num("remaining",q.remaining);num("spent",q.spent);num("serial",q.serial);field("pending_id",q.pending_id);field("pending_phrase",q.pending_phrase);num("own_bytes",a.ctrl.own_bytes());num("management_bytes",a.ctrl.management_bytes());std::cout<<'}';
}
void resources_field(const Pair& p){std::cout<<",\"actor_resources\":[";resource_obj(p.actor[0]);std::cout<<',';resource_obj(p.actor[1]);std::cout<<']';}
void ints(const std::vector<int>& v){std::cout<<'[';for(std::size_t i=0;i<v.size();++i){if(i){std::cout<<',';}std::cout<<v[i];}std::cout<<']';}
void ordered_actor_field(const Pair& p){std::cout<<",\"actor_order\":[";quote(actor_name(p.order[0]));std::cout<<',';quote(actor_name(p.order[1]));std::cout<<']';}
std::string pair_sha(const Pair& p){
    Canonical c;c.put("NC30 exact bounded prestate v1");c.put(prestate_sha(p.actor[0]));c.put(prestate_sha(p.actor[1]));const auto l=p.pool.ledger();
    for(auto x:{l.unreleased,l.pool,l.reserved_a,l.reserved_b,l.allocated_a,l.allocated_b,l.slot,l.last_transfer_slot}){c.n(x);}
    c.put(policy_name(p.current_kind));c.n(static_cast<unsigned>(p.allocator.tie_priority()));c.n(static_cast<unsigned>(p.initial_priority));c.n(p.order[0]);c.n(p.order[1]);c.n(p.both_requests);c.n(p.unequal_requests);
    for(int x:p.allocation_by_source){c.n(static_cast<unsigned>(x+1));}for(const auto& x:p.semantic){c.put(x);}return sha(c.wire);
}
bool eligible(const AllocationView& v,std::size_t i){return v.can_receive[i]&&v.available[i]&&v.signals[i]!=NeedSignal::NONE;}
bool unequal(const AllocationView& v){return eligible(v,0)&&eligible(v,1)&&v.signals[0]!=v.signals[1];}
AllocationView open_and_observe(Pair& p,const Episode& e,const Trace& t,unsigned slot){
    for(auto i:p.order){
        auto& a=p.actor[i];a.ctrl.open_slot(slot);actor_event("slot_open",t,a,slot);state_field(a);external_field(a);end();
    }
    for(auto i:p.order){deliver_due(p.actor[i],t,slot);}
    for(auto i:p.order){auto& a=p.actor[i];observe_one(a,e.source[a.source],t,slot,2*slot-1);observe_one(a,e.source[a.source],t,slot,2*slot);}
    std::array<NeedSignal,2> sig{{p.actor[0].ctrl.signal(),p.actor[1].ctrl.signal()}};
    std::array<bool,2> can{{p.actor[0].ctrl.can_receive(),p.actor[1].ctrl.can_receive()}};
    event("release_commit",t,slot);pool_field(p);end();
    p.pool.release(slot);
    event("release_receipt",t,slot);pool_field(p);resources_field(p);end();
    const auto l=p.pool.ledger();
    AllocationView v{slot,can,{p.pool.available(0),p.pool.available(1)},sig,{l.allocated_a,l.allocated_b}};
    if(eligible(v,0)&&eligible(v,1)){++p.both_requests;if(unequal(v)){++p.unequal_requests;}}
    return v;
}
int allocate(Pair& p,const Trace& t,const AllocationView& v,std::optional<int> forced={}){
    const auto d=forced?AllocationDecision{*forced,"predeclared actual unequal-strength grant alternate"}:p.allocator.choose(v);
    const int recipient=d.recipient;
    require(recipient>=-1&&recipient<=1,"invalid allocation recipient");
    if(recipient>=0){
        const auto i=static_cast<std::size_t>(recipient);
        require(v.can_receive[i]&&v.available[i]&&(p.current_kind==Kind::B0||v.signals[i]!=NeedSignal::NONE),"allocation outside actual current signal or reservation");
    }
    event("allocation_commit",t,v.slot);field("allocator_policy",policy_name(p.current_kind));allocation_view_field(v);signed_field("recipient",recipient);field("reason",d.reason);signed_field("tie_priority",p.allocator.tie_priority());flag("forced",bool(forced));pool_field(p);end();
    bool moved=false;
    if(recipient>=0){
        moved=p.pool.transfer(static_cast<unsigned>(recipient),p.actor[static_cast<std::size_t>(recipient)].ctrl);
        if(moved){p.allocator.commit(recipient,v);}
    }
    event("allocation_receipt",t,v.slot);field("allocator_policy",policy_name(p.current_kind));signed_field("recipient",recipient);flag("transferred",moved);signed_field("tie_priority",p.allocator.tie_priority());pool_field(p);resources_field(p);end();
    require(recipient<0||moved,"actual legal prospective transfer rejected");
    const int source_recipient=recipient<0?-1:static_cast<int>(p.actor[static_cast<std::size_t>(recipient)].source);p.allocation_by_source.push_back(source_recipient);
    if(t.demo)std::cerr<<"[實際第 "<<v.slot<<" 槽共同資源] A="<<signal_name(v.signals[0])<<"，B="<<signal_name(v.signals[1])<<"；分配 "<<(recipient<0?"無":actor_name(static_cast<std::size_t>(recipient)))<<"，池內 "<<p.pool.ledger().pool<<"。\n";
    return source_recipient;
}
void act_pair(Pair& p,const Episode& e,const Trace& t,unsigned slot,int source_recipient){
    std::array<std::string,2> semantic;
    for(auto i:p.order){
        auto& a=p.actor[i];const auto v=a.ctrl.view();if(v.work_legal&&v.teach_legal){++a.score.competition_slots;}
        semantic[a.source]=act_and_close(a,e.source[a.source],t,v);
    }
    const auto l=p.pool.ledger();Canonical c;c.n(slot);c.n(static_cast<unsigned>(source_recipient+1));c.put(semantic[0]);c.put(semantic[1]);c.n(l.unreleased);c.n(l.pool);c.n(l.last_transfer_slot);
    const std::array<unsigned,2> allocated{{l.allocated_a,l.allocated_b}};
    const std::array<unsigned,2> reserved{{l.reserved_a,l.reserved_b}};
    const auto first=p.actor[0].source==0?0u:1u,second=1-first;
    c.n(allocated[first]);c.n(allocated[second]);c.n(reserved[first]);c.n(reserved[second]);c.n(p.actor[static_cast<std::size_t>(p.allocator.tie_priority())].source);
    p.semantic.push_back(sha(c.wire));
    event("pair_slot_end",t,slot);pool_field(p);resources_field(p);end();
}
struct PairResult{
    std::array<Counters,2> actual,by_source;
    std::vector<int> allocation;std::string semantic_sha;
    unsigned both_requests{},unequal_requests{},granted{},spent{};
};
PairResult finish_pair(Pair& p,const Trace& t){
    check_pool(p);const auto l=p.pool.ledger();require(l.slot==slots&&l.unreleased==0&&p.allocation_by_source.size()==slots&&p.semantic.size()==slots,"incomplete actual pair chronology");
    for(auto& a:p.actor){finish(a,t);}
    Canonical c;for(const auto& s:p.semantic){c.put(s);}PairResult out;out.allocation=p.allocation_by_source;out.semantic_sha=sha(c.wire);out.both_requests=p.both_requests;out.unequal_requests=p.unequal_requests;out.granted=l.allocated_a+l.allocated_b;
    for(std::size_t i=0;i<2;++i){out.actual[i]=p.actor[i].score;out.by_source[p.actor[i].source]=p.actor[i].score;out.spent+=p.actor[i].score.paid;}
    event("pair_end",t,slots);pool_field(p);actor_array(p);num("both_legal_requests",p.both_requests);num("unequal_legal_requests",p.unequal_requests);std::cout<<",\"allocation_by_source\":";ints(out.allocation);field("semantic_sha",out.semantic_sha);end();return out;
}
struct Snapshot{Pair pair;AllocationView view;unsigned slot;std::string digest;int repeated,request;};
void snapshot_fields(const Snapshot& s,const Pair& actual){
    field("prestate_sha",s.digest);pool_field(actual);actor_array(actual);allocation_view_field(s.view);signed_field("initial_priority",actual.initial_priority);ordered_actor_field(actual);signed_field("tie_priority",actual.allocator.tie_priority());signed_field("repeated_recipient",s.repeated);signed_field("request_recipient",s.request);num("both_legal_requests",actual.both_requests);num("unequal_legal_requests",actual.unequal_requests);
    std::cout<<",\"allocation_by_source\":";ints(actual.allocation_by_source);
}
void counter_pair(const std::array<Counters,2>& a){std::cout<<'[';counters_obj(a[0]);std::cout<<',';counters_obj(a[1]);std::cout<<']';}
int diff(unsigned a,unsigned b){return static_cast<int>(b)-static_cast<int>(a);}
struct InterventionResult{bool present=false,nonzero_total=false,nonzero_individual=false;};
InterventionResult intervene(const Episode& e,const Trace& parent,const Snapshot& snap){
    std::array<PairResult,2> r;const std::array<int,2> forced{{snap.repeated,snap.request}};
    for(std::size_t side=0;side<2;++side){
        Pair clone=snap.pair;const Trace t{"intervention",parent.episode,parent.group,parent.policy,parent.pair,"I"+e.id,side==0?"left":"right",false};
        require(pair_sha(clone)==snap.digest,"actual two-native-copy semantic prestate differs");
        event("intervention_branch_start",t,snap.slot);snapshot_fields(snap,clone);signed_field("forced_recipient",forced[side]);end();
        const int allocated=allocate(clone,t,snap.view,forced[side]);
        // First action is the real B3 unequal-strength alternate. Its tie
        // priority is unchanged; only FUTURE slots use B2 allocation.
        const int tie=clone.allocator.tie_priority();require(tie==snap.pair.allocator.tie_priority(),"unequal intervention incorrectly rotated tie");act_pair(clone,e,t,snap.slot,allocated);
        clone.allocator=Policy(Kind::B2,tie);clone.current_kind=Kind::B2;
        for(unsigned slot=snap.slot+1;slot<=slots;++slot){const auto v=open_and_observe(clone,e,t,slot);const auto selected=allocate(clone,t,v);act_pair(clone,e,t,slot,selected);}
        r[side]=finish_pair(clone,t);
    }
    const auto& left=r[0].actual;const auto& right=r[1].actual;std::array<int,2> vd{},ed{},ld{},pd{},ud{};
    for(std::size_t i=0;i<2;++i){vd[i]=diff(left[i].valid_work,right[i].valid_work);ed[i]=diff(left[i].expired,right[i].expired);ld[i]=diff(left[i].newlearn_success,right[i].newlearn_success);pd[i]=diff(left[i].paid,right[i].paid);ud[i]=diff(left[i].uncompleted,right[i].uncompleted);}
    const bool total=vd[0]+vd[1]!=0||ed[0]+ed[1]!=0,individual=vd[0]||vd[1]||ed[0]||ed[1];
    const Trace t{"intervention",parent.episode,parent.group,parent.policy,parent.pair,"I"+e.id,"",false};
    event("intervention_end",t,snap.slot);field("prestate_sha",snap.digest);std::cout<<",\"left\":";counter_pair(left);std::cout<<",\"right\":";counter_pair(right);
    const auto emit=[](const char* name,const std::array<int,2>& d){std::cout<<",\""<<name<<"_diff_by_actor_right_minus_left\":["<<d[0]<<','<<d[1]<<']';std::cout<<",\""<<name<<"_diff_total_right_minus_left\":"<<d[0]+d[1];};
    emit("valid_work",vd);emit("expired",ed);emit("newlearn_success",ld);emit("paid",pd);emit("uncompleted",ud);flag("nonzero_total_valid_or_expired",total);flag("nonzero_individual_valid_or_expired",individual);end();return {true,total,individual};
}
struct RunResult{PairResult formal;InterventionResult intervention;};
RunResult run(const Episode& e,Kind k,bool swap,const std::array<std::string,2>& contexts,bool demo){
    Pair p(e,k,swap,contexts);const std::string name=policy_name(k);const Trace t{swap?"swap":"formal",e.id,e.group,name,e.id+"-"+name+(swap?"-swap":""),"","",false};
    Trace tr=t;tr.demo=demo; // same actual designated pair only
    event("pair_start",tr,0);signed_field("priority",p.initial_priority);ordered_actor_field(p);pool_field(p);actor_array(p);end();
    std::optional<Snapshot> snap;
    for(unsigned slot=1;slot<=slots;++slot){
        const auto v=open_and_observe(p,e,tr,slot);
        if(k==Kind::B3&&!swap&&!snap&&slot<=20&&p.pool.ledger().pool==1&&unequal(v)){
            const int repeated=v.signals[0]==NeedSignal::REPEATED?0:1;snap=Snapshot{p,v,slot,pair_sha(p),repeated,1-repeated};
            const Trace q{"intervention",tr.episode,tr.group,tr.policy,tr.pair,"I"+e.id,"",false};event("intervention_start",q,slot);snapshot_fields(*snap,p);end();
        }
        const int allocated=allocate(p,tr,v);act_pair(p,e,tr,slot,allocated);
    }
    auto out=finish_pair(p,tr);InterventionResult iv;
    if(snap){iv=intervene(e,tr,*snap);}
    else if(k==Kind::B3&&!swap){const Trace q{"intervention",tr.episode,tr.group,tr.policy,tr.pair,"I"+e.id,"",false};event("intervention_none",q,slots);field("reason","no actual unequal-strength both-legal one-unit pool slot at or before 20");end();}
    return {out,iv};
}
struct ControlPair{
    std::array<Controller,2> c;Pool pool;
    ControlPair(const Episode& e,bool reserved,const std::string& tag)
      :c{{Controller("A",tag+"A",e.source[0].initial()),Controller("B",tag+"B",e.source[1].initial())}},pool(reserved){}
};
void control_native_obj(const Controller& a){
    const auto& s=a.state();const auto& q=s.curiosity;std::cout<<"{\"owner\":";quote(a.identity());field("context",a.context());num("slot",a.current_slot());num("seen_arrivals",a.seen_arrivals());num("arrivals_in_slot",a.arrivals_in_slot());flag("slot_open",a.slot_open());flag("acted",a.acted());num("total_granted",q.total_granted);num("remaining",q.remaining);num("spent",q.spent);num("serial",q.serial);num("observation",q.observation);field("pending_id",q.pending_id);field("pending_phrase",q.pending_phrase);num("own_bytes",a.own_bytes());num("management_bytes",a.management_bytes());flag("can_receive",a.can_receive());std::cout<<",\"queue\":";work_array(a.queue());std::cout<<'}';
}
void control_state(const ControlPair& p){
    std::cout<<",\"pool\":";pool_obj(p.pool,0);std::cout<<",\"actors\":[";control_native_obj(p.c[0]);std::cout<<',';control_native_obj(p.c[1]);std::cout<<']';
}
std::string control_sha(const ControlPair& p){
    Canonical z;const auto l=p.pool.ledger();for(auto n:{l.unreleased,l.pool,l.reserved_a,l.reserved_b,l.allocated_a,l.allocated_b,l.slot,l.last_transfer_slot}){z.n(n);}
    for(const auto& c:p.c){
        const auto& s=c.state();const auto& q=s.curiosity;z.put(c.identity());z.put(c.context());z.n(c.current_slot());z.n(c.seen_arrivals());z.n(c.arrivals_in_slot());z.n(c.slot_open());z.n(c.acted());z.n(s.logical_bytes());z.n(q.total_granted);z.n(q.remaining);z.n(q.spent);z.n(q.serial);z.n(q.observation);z.put(q.pending_id);z.put(q.pending_phrase);z.n(s.sequence);z.n(s.evidence_order);z.n(s.experiences.size());z.n(s.pending);z.n(s.memory_clock);z.put(s.last_reason);z.put(fm17::memory_policy_name(s.memory_policy));z.put(s.goal.scope);z.put(s.goal.key);z.n(s.goal.active);z.n(s.goal.used);z.n(s.goal.budget);z.n(s.activity.enabled);z.n(s.activity.operations);z.n(q.enabled);z.n(q.renewable);z.put(q.epoch);
        z.n(s.bindings.size());for(const auto& b:s.bindings){z.put(b.phrase);z.op(b.op);z.n(b.uses);z.n(b.successes);z.n(b.unresolved);z.n(b.last_used);}
        z.n(q.needs.size());for(const auto& n:q.needs){z.put(n.phrase);z.put(n.state);z.n(n.seen);z.n(n.first_seen);z.n(n.last_seen);}
        z.n(c.queue().size());for(const auto& w:c.queue()){z.work(w);}z.n(c.recent().size());for(const auto& v:c.recent()){z.put(v);}
        z.n(s.autobiography.serial);z.n(s.autobiography.dropped);z.n(s.autobiography.summaries.size());for(const auto& x:s.autobiography.summaries){z.n(x.serial);z.n(x.cost);z.put(x.phrase);z.put(x.question_id);z.put(x.action);z.put(x.response);z.put(x.old_op);z.put(x.new_op);z.put(x.reason);}
        for(const auto& f:s.autobiography.functions){z.n(f.attempts);z.n(f.successes);z.n(f.unresolved);z.n(f.rejected);z.put(f.last);}
    }return sha(z.wire);
}
struct Controls{unsigned pass=0,fail=0;};
template<class F>void refuse(ControlPair& p,Controls& c,const char* id,const char* why,F&& attempt,int recipient=-1){
    const auto before=control_sha(p);
    begin("control_commit");field("scope","control");field("control_id",id);field("before_sha",before);signed_field("recipient",recipient);control_state(p);end();
    const bool accepted=attempt();const auto after=control_sha(p);const bool ok=!accepted&&before==after;
    begin("control_check");field("scope","control");field("control_id",id);field("status",ok?"PASS":"FAIL");field("reason",why);flag("accepted",accepted);field("before_sha",before);field("after_sha",after);signed_field("recipient",recipient);control_state(p);end();if(ok){++c.pass;}else{++c.fail;}
}
void control_open(ControlPair& p,const Episode& e,unsigned slot,bool unknown_a){
    for(std::size_t i=0;i<2;++i){
        auto& a=p.c[i];a.open_slot(slot);
        const auto& f=e.source[i].form.at(i==0&&unknown_a?"F04":"F01");
        for(unsigned j=1;j<=2;++j){
            const unsigned id=2*slot-2+j;begin("control_arrival_commit");field("scope","control");field("owner",a.identity());field("context",a.context());num("slot",slot);num("event_id",id);field("phrase",f.phrase);end();
            const auto r=a.observe(id,f.phrase);begin("control_observation_receipt");field("scope","control");field("owner",a.identity());num("slot",r.slot);num("event_id",r.id);field("phrase",r.phrase);flag("known",r.known);if(r.known){field("op",fm17::op_name(r.op));}else{nullfield("op");}std::cout<<",\"native\":";learning_obj(r.native);end();
        }
    }
    begin("control_release_commit");field("scope","control");num("slot",slot);control_state(p);end();p.pool.release(slot);begin("control_release_receipt");field("scope","control");num("slot",slot);control_state(p);end();
}
void control_close(ControlPair& p){
    for(auto& a:p.c){
        const auto act=a.internal_action();begin("control_action_commit");field("scope","control");field("owner",a.identity());num("slot",a.current_slot());field("action",action_name(act));end();
        const auto r=a.act(act);begin("control_action_receipt");field("scope","control");field("owner",a.identity());num("slot",a.current_slot());field("action",action_name(r.action));flag("accepted",r.accepted);std::cout<<",\"learning\":";learning_obj(r.learning);std::cout<<",\"functional\":";functional_obj(r.functional);end();require(r.accepted,"actual negative-control setup work/request rejected");(void)a.expire();
    }
}
void setup_transfer(ControlPair& p,unsigned i){
    begin("control_setup_transfer_commit");field("scope","control");num("recipient",i);control_state(p);end();
    const bool ok=p.pool.transfer(i,p.c.at(i));begin("control_setup_transfer_receipt");field("scope","control");num("recipient",i);flag("accepted",ok);control_state(p);end();require(ok,"actual negative-control setup legal transfer rejected");
}
Controls controls(const Episode& e){
    Controls out;ControlPair reserve(e,true,"NC30-CTL-R");
    control_open(reserve,e,1,false);
    refuse(reserve,out,"C-wrong-owner","actual direct grant wrong identity rejected atomically",[&]{return reserve.c[0].grant_one("B")=="accepted";},0);
    refuse(reserve,out,"C-unripe-empty","actual transfer before released supply rejected",[&]{return reserve.pool.transfer(0,reserve.c[0]);},0);
    control_close(reserve);control_open(reserve,e,2,false);
    refuse(reserve,out,"C-wrong-reservation","actual A fixed reservation cannot transfer to B",[&]{return reserve.pool.transfer(1,reserve.c[1]);},1);
    refuse(reserve,out,"C-wrong-recipient","actual wrong identity supplied to reserved index rejected",[&]{return reserve.pool.transfer(0,reserve.c[1]);},0);
    refuse(reserve,out,"C-invalid-index","actual invalid recipient index refused atomically",[&]{return reserve.pool.transfer(2,reserve.c[0]);},2);
    setup_transfer(reserve,0);
    require(reserve.c[0].state().curiosity.remaining==1,"actual reserved setup grant missing");
    refuse(reserve,out,"C-already-available","actual extra grant refused while legal resource already available",[&]{return reserve.c[0].grant_one("A")=="accepted";},0);
    // Dynamic pool keeps both actual released units until slot6. Thus the
    // second transfer targets a different legally eligible owner with one
    // currently unallocated unit still in the pool; the one-slot cap, not
    // empty supply or owner reservation, prevents it.
    ControlPair dynamic(e,false,"NC30-CTL-D");
    for(unsigned slot=1;slot<=6;++slot){control_open(dynamic,e,slot,true);if(slot<6){control_close(dynamic);}}
    require(dynamic.pool.ledger().pool==2&&dynamic.c[0].can_receive()&&dynamic.c[1].can_receive(),"actual double transfer setup unavailable");
    setup_transfer(dynamic,0);require(dynamic.pool.ledger().pool==1&&dynamic.c[1].can_receive(),"actual second eligible owner/supply unavailable");
    refuse(dynamic,out,"C-double-slot","actual second different eligible owner refused despite remaining unallocated supply",[&]{return dynamic.pool.transfer(1,dynamic.c[1]);},1);
    control_close(dynamic);require(!dynamic.c[0].state().curiosity.pending_id.empty(),"actual pending engineering control not established");
    // No teacher response is supplied in this isolated engineering-only
    // pending control: it is not a scored/formal teacher workload.
    control_open(dynamic,e,7,true);
    require(!dynamic.c[0].state().curiosity.pending_id.empty()&&!dynamic.c[0].can_receive()&&dynamic.pool.ledger().pool==1,"actual pending-control state unavailable");
    refuse(dynamic,out,"C-pending-direct","actual pending native question rejects extra direct grant",[&]{return dynamic.c[0].grant_one("A")=="accepted";},0);
    refuse(dynamic,out,"C-pending-pool","actual pending owner rejects available pool transfer without spending supply",[&]{return dynamic.pool.transfer(0,dynamic.c[0]);},0);
    return out;
}
bool swap_report(const Episode& e,const PairResult& formal,const PairResult& swapped){
    const bool same=formal.semantic_sha==swapped.semantic_sha&&formal.allocation==swapped.allocation&&formal.granted==swapped.granted&&formal.spent==swapped.spent&&formal.both_requests==swapped.both_requests;
    begin("swap_equivalence");field("scope","swap");field("episode",e.id);field("group",e.group);field("formal_pair_id",e.id+"-B3");field("swap_pair_id",e.id+"-B3-swap");field("formal_semantic_sha",formal.semantic_sha);field("swap_semantic_sha",swapped.semantic_sha);flag("equivalent",same);std::cout<<",\"formal_allocation_by_slot\":";ints(formal.allocation);std::cout<<",\"swap_relabelled_allocation_by_slot\":";ints(swapped.allocation);std::cout<<",\"formal_valid_by_source\":["<<formal.by_source[0].valid_work<<','<<formal.by_source[1].valid_work<<"],\"swap_relabelled_valid_by_source\":["<<swapped.by_source[0].valid_work<<','<<swapped.by_source[1].valid_work<<']';end();return same;
}
} // namespace

int main(int argc,char** argv){
    try{
        require((argc==6||argc==7)&&std::string_view(argv[1])=="--run","usage: genesis_pair --run forms.tsv events.tsv priorities.tsv originals/ [--demo-zh]");
        const bool demo=argc==7;require(!demo||std::string_view(argv[6])=="--demo-zh","invalid display option");
        require(fs::is_directory(fs::symlink_status(fs::path(argv[5]))),"dedicated output directory required");
        const auto forms=read_text(argv[2]),events_data=read_text(argv[3]),pri=read_text(argv[4]);const auto input=load(forms,events_data,pri);
        begin("configuration");field("forms_sha",sha(forms));field("events_sha",sha(events_data));field("priorities_sha",sha(pri));num("episodes",episodes);num("strategies",kinds.size());num("forms_per_actor",forms_per_episode);num("events_per_actor",arrivals);num("slots_per_actor",slots);std::cout<<",\"release_slots\":[2,6,10,14]";num("paid_pool_cap",grant);num("own_cap",own_cap);num("management_cap",management_cap);num("shared_cap",shared_cap);num("intervention_max_slot",20);num("intervention_cap",episodes);num("swap_count",episodes);field("diff_sign","right REQUEST minus left REPEATED");end();
        unsigned pairs=0,contexts=0,granted=0,spent=0,formal_arrivals=0,formal_opportunities=0,ivs=0,iv_total=0,iv_individual=0,swaps=0,equivalent=0;
        const auto next_context=[&](){const auto a="NC30-"+number_id('C',++contexts,4);const auto b="NC30-"+number_id('C',++contexts,4);return std::array<std::string,2>{{a,b}};};
        std::map<std::string,PairResult> formal_b3;
        for(const auto& e:input)for(auto k:kinds){
            const auto r=run(e,k,false,next_context(),demo&&e.id=="E01"&&k==Kind::B3);++pairs;granted+=r.formal.granted;spent+=r.formal.spent;
            for(const auto& a:r.formal.actual){formal_arrivals+=a.arrivals;formal_opportunities+=a.work_slots+a.teach_slots+a.wait_slots;}
            if(k==Kind::B3){formal_b3.emplace(e.id,r.formal);}
            if(r.intervention.present){++ivs;iv_total+=r.intervention.nonzero_total;iv_individual+=r.intervention.nonzero_individual;}
        }
        for(const auto& e:input){
            const auto r=run(e,Kind::B3,true,next_context(),false);++swaps;equivalent+=swap_report(e,formal_b3.at(e.id),r.formal);
        }
        const auto checks=controls(input.front());require(pairs==48&&contexts==120&&formal_arrivals==4608&&formal_opportunities==2304&&granted<=192&&spent<=granted&&ivs<=12&&swaps==12,"formal/swap denominator cap");
        begin("summary");num("formal_pairs",pairs);num("formal_individual_sessions",pairs*2);num("formal_arrivals",formal_arrivals);num("formal_opportunities",formal_opportunities);num("formal_released",pairs*grant);num("formal_granted",granted);num("formal_spent",spent);num("swap_pairs",swaps);num("swap_equivalent",equivalent);num("interventions",ivs);num("intervention_nonzero_total",iv_total);num("intervention_nonzero_individual",iv_individual);num("control_passed",checks.pass);num("control_failed",checks.fail);flag("source_effects",false);flag("retroactive_execution",false);flag("extra_opportunities",false);end();return checks.fail||equivalent!=swaps?1:0;
    }catch(const std::exception& e){std::cerr<<"NC30_DRIVER_STOP: "<<e.what()<<'\n';return 1;}
}
