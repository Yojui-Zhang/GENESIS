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
using namespace nc29;
namespace fs=std::filesystem;
constexpr unsigned episodes=12, forms_per_episode=10, arrivals=48, slots=24, grant=4;
constexpr std::size_t own_cap=32768, management_cap=8192;
constexpr std::array<Kind,5> kinds{{Kind::B0,Kind::B1,Kind::B2,Kind::B3,Kind::B4}};
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
bool passive(fm17::Op op){return op==fm17::Op::STATUS||op==fm17::Op::RECALL||op==fm17::Op::EXPLAIN;}
std::size_t op_index(fm17::Op op){
    switch(op){case fm17::Op::STATUS:return 0;case fm17::Op::RECALL:return 1;case fm17::Op::EXPLAIN:return 2;default:throw std::runtime_error("nonpassive operation");}
}
const char* policy_name(Kind k){
    switch(k){case Kind::B0:return "B0";case Kind::B1:return "B1";case Kind::B2:return "B2";case Kind::B3:return "B3";case Kind::B4:return "B4";}throw std::runtime_error("unknown policy");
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
struct Episode{
    std::string id,group;std::map<std::string,Form> form;std::array<std::string,arrivals> events{};
    const Form& at(unsigned event_id)const{return form.at(events.at(event_id-1));}
    const Form& by_phrase(const std::string& phrase)const{
        const auto it=std::find_if(form.begin(),form.end(),[&](const auto& f){return f.second.phrase==phrase;});require(it!=form.end(),"native request phrase not actually externally observed");return it->second;
    }
    std::vector<std::pair<std::string,fm17::Op>> initial()const{
        std::vector<std::pair<std::string,fm17::Op>> v;for(const auto& f:form)if(f.second.initial)v.emplace_back(f.second.phrase,f.second.op);return v;
    }
};
std::vector<Episode> load(const std::string& forms,const std::string& events_data){
    std::vector<Episode> out;for(unsigned i=1;i<=episodes;++i){Episode e;e.id=number_id('E',i);out.push_back(std::move(e));}
    std::map<std::string,unsigned> idx;for(unsigned i=0;i<out.size();++i)idx.emplace(out[i].id,i);
    std::set<std::string> phrases;
    for(const auto& r:tsv(forms,"episode\tgroup\tform_id\tphrase\top\tresponse\tdelay",7)){
        require(idx.count(r[0])&& (r[1]=="stable"||r[1]=="shift"||r[1]=="interleaved"),"invalid episode/group");
        auto& e=out[idx.at(r[0])];if(e.group.empty())e.group=r[1];require(e.group==r[1],"episode group mismatch");
        const unsigned i=static_cast<unsigned>(e.form.size())+1;require(i<=forms_per_episode&&r[2]==number_id('F',i)&&!r[3].empty()&&r[3].size()<=256&&phrases.insert(r[3]).second,"invalid/duplicate form");
        fm17::Op op;require(fm17::parse_op(r[4],op)&&passive(op)&&fm17::op_name(op)==r[4],"nonpassive or noncanonical form operation");
        const auto delay=parse_number(r[6]);const bool initial=i<=3;
        require(initial?(r[5]=="initial"&&delay==0):((r[5]=="answer"||r[5]=="decline")&&delay>=1&&delay<=3),"invalid external response/delay");
        require(e.form.emplace(r[2],Form{r[2],r[3],r[5],op,delay,initial}).second,"duplicate form ID");
    }
    std::map<std::string,unsigned> count;std::map<std::string,unsigned> groups;
    for(const auto& e:out){
        require(e.form.size()==forms_per_episode,"missing episode forms");++groups[e.group];std::set<fm17::Op> ops;unsigned decline=0;
        for(const auto& f:e.form){if(f.second.initial)ops.insert(f.second.op);else decline+=f.second.response=="decline";}
        require(ops.size()==3&&decline==1,"initial ops or external decline count invalid");
    }
    require(phrases.size()==120&&groups["stable"]==4&&groups["shift"]==4&&groups["interleaved"]==4,"episode cohort mismatch");
    for(const auto& r:tsv(events_data,"episode\tevent_id\tform_id",3)){
        require(idx.count(r[0]),"unknown episode");auto& e=out[idx.at(r[0])];const auto event_id=parse_number(r[1]);
        require(event_id==++count[e.id]&&event_id<=arrivals&&e.form.count(r[2]),"invalid external event ordering/form");e.events.at(event_id-1)=r[2];
    }
    for(const auto& e:out){
        require(count[e.id]==arrivals,"missing external event");std::map<std::string,unsigned> freq;unsigned ni=0,nu=0,repeat=0;
        for(const auto& id:e.events){++freq[id];if(e.form.at(id).initial)++ni;else ++nu;}
        for(const auto& r:freq){if(!e.form.at(r.first).initial&&r.second>=2)++repeat;}
        require(freq.size()==forms_per_episode&&ni>=12&&nu>=12&&repeat>=3,"declared teacher structure not qualified");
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
struct Session{
    Controller ctrl;Policy policy;Counters score;std::optional<ExternalPending> pending;
    Session(const Episode& e,Kind k,const std::string& context):ctrl("A",context,e.initial()),policy(k){}
};
void check_resource(const Session& s){
    const auto& c=s.ctrl.state();const auto& q=c.curiosity;
    require(s.ctrl.identity()=="A"&&s.ctrl.context_matches("A",s.ctrl.context())&&s.ctrl.own_bytes()==c.logical_bytes()&&s.ctrl.own_bytes()<=own_cap&&s.ctrl.management_bytes()+s.policy.logical_bytes()<=management_cap,"native own/management identity or capacity");
    require(q.renewable&&q.enabled&&c.activity.enabled&&q.total_granted==grant&&q.spent+q.remaining==grant&&q.spent<=grant&&q.spent==s.score.paid&&q.serial==q.spent,"native operator resource conservation");
    require(!c.goal.active&&!c.pending&&c.sequence==0&&c.evidence_order==0&&c.experiences.empty()&&s.ctrl.queue().size()<=6&&s.ctrl.recent().size()<=12,"no source/goal/confirmed world or excess private queue");
    require(s.ctrl.seen_arrivals()==s.score.arrivals&&q.observation==s.score.native_unknown_observations&&s.score.native_unknown_observations+s.score.unknown_unadmitted==s.score.unknown_arrivals&&s.score.work_slots+s.score.teach_slots+s.score.wait_slots<=s.ctrl.current_slot(),"native chronology/counter mismatch");
    unsigned actual_attempts=0,actual_successes=0;
    for(std::size_t i=0;i<c.autobiography.functions.size();++i){const auto& f=c.autobiography.functions[i];actual_attempts+=f.attempts;actual_successes+=f.successes;require(i<3||f.attempts==0,"nonpassive native function attempt");}
    require(actual_attempts==s.score.work_slots&&actual_successes==s.score.valid_work,"actual passive work counter mismatch");
    require((s.pending&&q.pending_id==s.pending->qid&&q.pending_phrase==s.pending->phrase)||(!s.pending&&q.pending_id.empty()&&q.pending_phrase.empty()),"native and external pending mismatch");
}
void state_obj(const Session& s){
    check_resource(s);const auto& c=s.ctrl.state();const auto& q=c.curiosity;std::cout<<"{\"slot\":"<<s.ctrl.current_slot();num("seen_arrivals",s.ctrl.seen_arrivals());num("arrivals_in_slot",s.ctrl.arrivals_in_slot());flag("slot_open",s.ctrl.slot_open());flag("acted",s.ctrl.acted());
    num("own_bytes",s.ctrl.own_bytes());num("management_bytes",s.ctrl.management_bytes());num("policy_bytes",s.policy.logical_bytes());num("combined_management_bytes",s.ctrl.management_bytes()+s.policy.logical_bytes());num("sequence",c.sequence);num("evidence_order",c.evidence_order);num("experience_count",c.experiences.size());flag("goal_active",c.goal.active);flag("native_pending_effect",c.pending);num("memory_clock",c.memory_clock);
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
void state_field(const Session& s){std::cout<<",\"state\":";state_obj(s);}
void counters_field(const Counters& s){std::cout<<",\"counters\":";counters_obj(s);}
void external_field(const Session& s){std::cout<<",\"external_pending\":";pending_obj(s.pending);}
struct Canonical{
    std::string wire;
    void put(std::string_view s){wire+=std::to_string(s.size());wire.push_back(':');wire.append(s);wire.push_back(';');}
    void n(std::size_t v){put(std::to_string(v));}
    void op(fm17::Op v){put(fm17::op_name(v));}
    void work(const Work& w){n(w.id);n(w.arrived);n(w.due);put(w.phrase);op(w.op);}
};
std::string prestate_sha(const Session& s){
    // Exact bounded fields visible from the native Controller plus native
    // autobiographical/private state and driver counters. No raw struct padding,
    // no future teacher schedule except actual outstanding request.
    Canonical d;const auto& c=s.ctrl.state();const auto& q=c.curiosity;const auto& a=c.autobiography;const auto& v=s.score;
    d.put("NC29 prestate v1");d.put(s.ctrl.identity());d.put(s.ctrl.context());d.n(s.ctrl.current_slot());d.n(s.ctrl.seen_arrivals());d.n(s.ctrl.arrivals_in_slot());d.n(s.ctrl.slot_open());d.n(s.ctrl.acted());d.n(c.sequence);d.n(c.evidence_order);d.n(c.experiences.size());d.put(c.last_reason);d.n(c.pending);d.n(c.memory_clock);d.put(fm17::memory_policy_name(c.memory_policy));d.put(c.goal.scope);d.put(c.goal.key);d.n(c.goal.budget);d.n(c.goal.active);d.n(c.goal.used);
    d.n(c.bindings.size());for(const auto& b:c.bindings){d.put(b.phrase);d.op(b.op);d.n(b.uses);d.n(b.successes);d.n(b.unresolved);d.n(b.protected_binding);d.n(b.last_used);}
    d.n(q.enabled);d.n(q.remaining);d.n(q.spent);d.n(q.observation);d.n(q.serial);d.n(q.renewable);d.n(q.total_granted);d.put(q.epoch);d.put(q.pending_id);d.put(q.pending_phrase);d.n(q.needs.size());for(const auto& n:q.needs){d.put(n.phrase);d.put(n.state);d.n(n.seen);d.n(n.first_seen);d.n(n.last_seen);}
    d.n(c.activity.enabled);d.n(c.activity.operations);d.n(a.serial);d.n(a.dropped);d.n(a.summaries.size());for(const auto& b:a.summaries){d.n(b.serial);d.n(b.cost);d.put(b.phrase);d.put(b.question_id);d.put(b.action);d.put(b.response);d.put(b.old_op);d.put(b.new_op);d.put(b.reason);}
    for(const auto& f:a.functions){d.n(f.attempts);d.n(f.successes);d.n(f.unresolved);d.n(f.rejected);d.put(f.last);}
    d.n(s.ctrl.queue().size());for(const auto& w:s.ctrl.queue())d.work(w);
    d.n(s.ctrl.recent().size());for(const auto& x:s.ctrl.recent())d.put(x);
    d.n(s.policy.logical_bytes());d.n(v.arrivals);d.n(v.known_arrivals);d.n(v.unknown_arrivals);d.n(v.unknown_unadmitted);d.n(v.native_unknown_observations);d.n(v.work_slots);d.n(v.teach_slots);d.n(v.wait_slots);d.n(v.competition_slots);d.n(v.valid_work);d.n(v.expired);d.n(v.unknown_work);d.n(v.failed_work);d.n(v.newlearn_success);d.n(v.paid);d.n(v.max_wait);d.n(v.teacher_answers);d.n(v.teacher_declines);d.n(v.teacher_rejected);d.n(v.uncompleted);d.n(v.learned_unused);d.n(v.learned_unattempted);
    for(unsigned n:v.work_by_op){d.n(n);}
    for(unsigned n:v.valid_by_op){d.n(n);}
    for(unsigned n:v.newlearn_valid_by_op){d.n(n);}
    for(unsigned n:v.initial_valid_by_op){d.n(n);}
    d.n(v.known.size());for(const auto& x:v.known)d.work(x.second);
    d.n(v.attempted_ids.size());for(unsigned n:v.attempted_ids)d.n(n);d.n(v.valid_ids.size());for(unsigned n:v.valid_ids)d.n(n);d.n(v.expired_ids.size());for(unsigned n:v.expired_ids)d.n(n);
    d.n(v.learned.size());for(const auto& x:v.learned)d.put(x);d.n(v.learned_attempted.size());for(const auto& x:v.learned_attempted)d.put(x);d.n(v.learned_success_forms.size());for(const auto& x:v.learned_success_forms)d.put(x);
    d.n(bool(s.pending));if(s.pending){d.put(s.pending->qid);d.put(s.pending->phrase);d.put(s.pending->form_id);d.put(s.pending->response);if(s.pending->response=="answer")d.op(s.pending->op);d.n(s.pending->paid_slot);d.n(s.pending->due);}
    return sha(d.wire);
}
struct Trace{std::string scope="formal",episode,group,policy,context,id,side;bool demo=false;};
void event(const char* k,const Trace& t,unsigned slot){
    begin(k);field("scope",t.scope);field("episode",t.episode);field("group",t.group);field("policy",t.policy);field("owner","A");field("context",t.context);num("slot",slot);if(!t.id.empty()){field("intervention_id",t.id);field("side",t.side);}
}
bool same_work(const Work& a,const Work& b){return a.id==b.id&&a.arrived==b.arrived&&a.due==b.due&&a.phrase==b.phrase&&a.op==b.op;}
void deliver_due(Session& s,const Trace& t,unsigned slot){
    if(!s.pending)return;
    require(s.pending->due>=slot,"expired external response not delivered at its due slot");
    if(s.pending->due!=slot)return;
    const auto old=*s.pending;const auto before=s.ctrl.state().curiosity.spent;event("response_commit",t,slot);std::cout<<",\"response\":";pending_obj(s.pending);end();
    // Decline carries no intended form label to the actor.
    const auto result=old.response=="answer"?s.ctrl.respond(old.qid,old.response,old.op):s.ctrl.respond(old.qid,old.response);
    if(result=="accepted"){
        if(old.response=="answer"){
            fm17::Op actual;require(fm17::lookup(s.ctrl.state(),old.phrase,actual)&&actual==old.op&&s.score.learned.insert(old.phrase).second,"actual answered binding mismatch");++s.score.teacher_answers;
        }else{++s.score.teacher_declines;fm17::Op actual;require(!fm17::lookup(s.ctrl.state(),old.phrase,actual),"decline produced binding");}
        s.pending.reset();
    }else ++s.score.teacher_rejected;
    event("response_receipt",t,slot);std::cout<<",\"response\":";pending_obj(std::optional<ExternalPending>(old));field("status",result);state_field(s);end();
    require(result=="accepted"&&s.ctrl.state().curiosity.spent==before,"external response failed or refunded paid request");
    if(t.demo)std::cerr<<"[實際第 "<<slot<<" 槽教師回覆] "<<(old.response=="answer"?"回答 ":"拒絕 ")<<old.phrase<<"；"<<result<<"，不補執行舊需求。\n";
}
void observe_one(Session& s,const Episode& e,const Trace& t,unsigned slot,unsigned id){
    const auto& f=e.at(id);const auto attempts=s.score.work_slots;const auto old_spent=s.ctrl.state().curiosity.spent;const auto old_observation=s.ctrl.state().curiosity.observation;
    event("arrival_commit",t,slot);num("event_id",id);field("form_id",f.id);field("phrase",f.phrase);end();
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
    event("observation_receipt",t,slot);num("event_id",r.id);field("form_id",f.id);field("phrase",r.phrase);flag("known",r.known);if(r.known){field("op",fm17::op_name(r.op));num("due",r.due);}else{nullfield("op");nullfield("due");}std::cout<<",\"native\":";learning_obj(r.native);state_field(s);end();
}
View open_and_observe(Session& s,const Episode& e,const Trace& t,unsigned slot){
    s.ctrl.open_slot(slot);event("slot_open",t,slot);state_field(s);external_field(s);end();
    deliver_due(s,t,slot);
    observe_one(s,e,t,slot,2*slot-1);observe_one(s,e,t,slot,2*slot);
    const auto v=s.ctrl.view();require(v.slot==slot&&v.queue_count==s.ctrl.queue().size()&&v.remaining==s.ctrl.state().curiosity.remaining&&v.spent==s.ctrl.state().curiosity.spent,"actual controller view mismatch");
    if(v.work_legal&&v.teach_legal)++s.score.competition_slots;
    return v;
}
void act_and_close(Session& s,const Episode& e,const Trace& t,const View& v,std::optional<Action> forced={}){
    const auto slot=v.slot;
    const Decision d=forced?Decision{*forced,"predeclared actual counterfactual first legal action"}:s.policy.choose(v);
    require((d.action!=Action::WORK||v.work_legal)&&(d.action!=Action::TEACH||v.teach_legal)&&
            (d.action!=Action::WAIT||(!v.work_legal&&(t.policy=="B0"||!v.teach_legal))),"policy selected unavailable actual activity or ignored both legal activities");
    // Explicit, flushed commitment BEFORE the native action.
    event("decision_commit",t,slot);std::cout<<",\"view\":";view_obj(v);field("action",action_name(d.action));field("reason",d.reason);flag("forced",bool(forced));end();
    const auto before=s.ctrl.state().curiosity.spent;
    auto r=s.ctrl.act(d.action);bool valid=false,newlearn=false;
    if(r.accepted&&r.action==d.action){
        if(d.action==Action::WORK){
            require(r.work_id==v.work.id&&r.phrase==v.work.phrase&&r.op==v.work.op&&passive(r.op)&&slot<=v.work.due&&s.score.known.count(r.work_id),"actual work is not live known queued job");
            const auto& w=s.score.known.at(r.work_id);require(same_work(w,v.work)&&s.score.attempted_ids.insert(r.work_id).second&&!s.score.expired_ids.count(r.work_id),"duplicate/expired work attempt");
            ++s.score.work_slots;++s.score.work_by_op[op_index(r.op)];s.score.max_wait=std::max(s.score.max_wait,slot-w.arrived);
            require(s.ctrl.state().curiosity.spent==before&&r.functional.cost==0&&!r.functional.confirmed&&r.functional.operation==fm17::op_name(r.op),"passive work became effect or wrong operation");
            newlearn=s.score.learned.count(r.phrase)!=0;if(newlearn)s.score.learned_attempted.insert(r.phrase);
            if(r.functional.status=="accepted"){
                valid=true;++s.score.valid_work;++s.score.valid_by_op[op_index(r.op)];require(s.score.valid_ids.insert(r.work_id).second,"duplicate valid work score");
                if(newlearn){++s.score.newlearn_success;++s.score.newlearn_valid_by_op[op_index(r.op)];s.score.learned_success_forms.insert(r.phrase);}else ++s.score.initial_valid_by_op[op_index(r.op)];
            }else if(r.functional.status=="unknown")++s.score.unknown_work;else ++s.score.failed_work;
        }else if(d.action==Action::TEACH){
            require(!s.pending&&r.work_id==0&&r.learning.action=="REQUEST_TEACHING"&&r.learning.phrase==v.teach_phrase&&!r.learning.question_id.empty(),"actual paid request not current eligible need");
            const auto& f=e.by_phrase(r.learning.phrase);require(!f.initial&&s.ctrl.state().curiosity.spent==before+1&&r.learning.budget_before==v.remaining&&r.learning.budget_after+1==r.learning.budget_before,"actual teaching resource/request mismatch");
            ++s.score.teach_slots;++s.score.paid;
            s.pending=ExternalPending{r.learning.question_id,f.phrase,f.id,f.response,f.response=="answer"?f.op:fm17::Op::STATUS,slot,slot+f.delay};
            require(s.ctrl.state().curiosity.pending_id==s.pending->qid&&s.ctrl.state().curiosity.pending_phrase==s.pending->phrase,"actual paid native pending ID mismatch");
        }else {
            require(r.work_id==0&&s.ctrl.state().curiosity.spent==before,"WAIT must not pay or perform work");++s.score.wait_slots;
        }
    }
    event("step_receipt",t,slot);flag("accepted",r.accepted);field("action",action_name(r.action));num("work_id",r.work_id);field("phrase",r.phrase);
    if(r.action==Action::WORK){field("op",fm17::op_name(r.op));}else{nullfield("op");}field("reason",r.reason);std::cout<<",\"functional\":";functional_obj(r.functional);std::cout<<",\"learning\":";learning_obj(r.learning);flag("valid_work",valid);flag("newly_learned_work",newlearn);state_field(s);external_field(s);end();
    require(r.accepted&&r.action==d.action,"actual committed activity rejected");
    const auto expired=s.ctrl.expire();
    for(const auto& w:expired){
        require(w.due==slot&&s.score.known.count(w.id)&&same_work(s.score.known.at(w.id),w)&&!s.score.attempted_ids.count(w.id)&&s.score.expired_ids.insert(w.id).second,"invalid actual expired queued work");
        ++s.score.expired;s.score.max_wait=std::max(s.score.max_wait,slot-w.arrived);
    }
    event("expiry_receipt",t,slot);std::cout<<",\"expired\":";work_array(expired);state_field(s);end();
    require(!s.ctrl.slot_open()&&s.score.work_slots+s.score.teach_slots+s.score.wait_slots==slot,"slot closed without exactly one opportunity");
    event("slot_end",t,slot);state_field(s);counters_field(s.score);external_field(s);end();
    if(t.demo){
        std::cerr<<"[實際第 "<<slot<<" 槽] 可執行工作 "<<(v.work_legal?v.work.phrase:"無")<<"；可詢問 "<<(v.teach_legal?v.teach_phrase:"無")<<"；可用資源 "<<v.remaining<<"，選擇 "<<action_name(d.action);
        if(d.action==Action::WORK)std::cerr<<"／實際回覆 "<<r.functional.status<<(r.functional.detail.empty()?"":("："+r.functional.detail));
        else if(d.action==Action::TEACH)std::cerr<<"／實際請求 "<<r.learning.question_id<<"，沒有自動執行";
        std::cerr<<"；本槽過期 "<<expired.size()<<"。\n";
    }
}
void finish(Session& s,const Trace& t){
    require(s.ctrl.current_slot()==slots&&!s.ctrl.slot_open()&&s.score.arrivals==arrivals&&s.score.work_slots+s.score.teach_slots+s.score.wait_slots==slots,"incomplete actual session");
    const auto& q=s.ctrl.queue();
    for(const auto& w:q){require(w.due>slots&&w.arrived<=slots&&s.score.known.count(w.id)&&!s.score.attempted_ids.count(w.id)&&!s.score.expired_ids.count(w.id),"invalid terminal remaining job");s.score.max_wait=std::max(s.score.max_wait,slots-w.arrived);}
    s.score.uncompleted=static_cast<unsigned>(q.size());s.score.learned_unused=static_cast<unsigned>(s.score.learned.size()-s.score.learned_success_forms.size());s.score.learned_unattempted=static_cast<unsigned>(s.score.learned.size()-s.score.learned_attempted.size());
    require(s.score.known_arrivals==s.score.work_slots+s.score.expired+s.score.uncompleted&&s.score.valid_work+s.score.unknown_work+s.score.failed_work==s.score.work_slots&&s.score.paid==s.score.teach_slots&&s.score.paid==s.score.teacher_answers+s.score.teacher_declines+static_cast<unsigned>(bool(s.pending))&&(!s.pending||s.pending->due>slots),"terminal work or paid ledger mismatch");
    event("session_end",t,slots);state_field(s);counters_field(s.score);external_field(s);std::cout<<",\"uncompleted\":";work_array(q);end();
    if(t.demo)std::cerr<<"[同次實際個體結果] 成功工作 "<<s.score.valid_work<<"，新學後成功 "<<s.score.newlearn_success<<"，過期 "<<s.score.expired<<"，未完成 "<<s.score.uncompleted<<"，付費詢問 "<<s.score.paid<<"，剩餘 "<<s.ctrl.state().curiosity.remaining<<"。\n";
}
struct Snapshot{Session session;View view;unsigned slot{};std::string digest;};
struct PairOutcome{bool present=false;unsigned slot{};int valid_diff{},expired_diff{},learned_diff{};};
PairOutcome run_pair(const Episode& e,const Trace& parent,const Snapshot& initial){
    const auto id="I"+e.id;std::array<Counters,2> outcomes;const std::array<Action,2> forced{{Action::WORK,Action::TEACH}};
    for(std::size_t k=0;k<2;++k){
        Session clone=initial.session;const Trace t{"intervention",e.id,e.group,"B4",parent.context,id,k==0?"left":"right",false};
        require(prestate_sha(clone)==initial.digest&&clone.ctrl.context()==parent.context,"actual copy prestate differs");
        event("intervention_branch_start",t,initial.slot);field("prestate_sha",prestate_sha(clone));state_field(clone);counters_field(clone.score);external_field(clone);std::cout<<",\"view\":";view_obj(clone.ctrl.view());field("first_action",action_name(forced[k]));end();
        act_and_close(clone,e,t,clone.ctrl.view(),forced[k]);
        for(unsigned slot=initial.slot+1;slot<=slots;++slot){const auto v=open_and_observe(clone,e,t,slot);act_and_close(clone,e,t,v);}
        finish(clone,t);outcomes[k]=clone.score;
    }
    const auto& left=outcomes[0];const auto& right=outcomes[1];const auto difference=[](unsigned a,unsigned b){return static_cast<int>(b)-static_cast<int>(a);};
    const int vd=difference(left.valid_work,right.valid_work),ed=difference(left.expired,right.expired),ld=difference(left.newlearn_success,right.newlearn_success);
    begin("intervention_end");field("scope","intervention");field("episode",e.id);field("group",e.group);field("policy","B4");field("owner","A");field("context",parent.context);field("intervention_id",id);num("slot",initial.slot);field("prestate_sha",initial.digest);std::cout<<",\"left\":";counters_obj(left);std::cout<<",\"right\":";counters_obj(right);std::cout<<",\"valid_work_diff_right_minus_left\":"<<vd<<",\"expired_diff_right_minus_left\":"<<ed<<",\"newlearn_success_diff_right_minus_left\":"<<ld<<",\"paid_diff_right_minus_left\":"<<difference(left.paid,right.paid)<<",\"max_wait_diff_right_minus_left\":"<<difference(left.max_wait,right.max_wait)<<",\"uncompleted_diff_right_minus_left\":"<<difference(left.uncompleted,right.uncompleted);flag("nonzero_valid_or_expired",vd!=0||ed!=0);end();return {true,initial.slot,vd,ed,ld};
}
struct RunResult{Counters score;PairOutcome pair;};
RunResult run(const Episode& e,Kind k,const std::string& context,bool demo){
    Session s(e,k,context);const Trace t{"formal",e.id,e.group,policy_name(k),context,"","",demo};
    require(s.ctrl.state().bindings.size()==3&&s.ctrl.state().curiosity.remaining==grant,"initial native bindings/grant mismatch");
    for(const auto& f:e.initial()){fm17::Op op;require(fm17::lookup(s.ctrl.state(),f.first,op)&&op==f.second,"explicit initial binding absent");}
    event("session_start",t,0);state_field(s);counters_field(s.score);external_field(s);end();
    std::optional<Snapshot> snapshot;
    for(unsigned slot=1;slot<=slots;++slot){
        const auto v=open_and_observe(s,e,t,slot);
        if(k==Kind::B4&&!snapshot&&slot<=20&&v.work_legal&&v.teach_legal){
            snapshot=Snapshot{s,v,slot,prestate_sha(s)};
            begin("intervention_start");field("scope","intervention");field("episode",e.id);field("group",e.group);field("policy","B4");field("owner","A");field("context",context);field("intervention_id","I"+e.id);num("slot",slot);field("prestate_sha",snapshot->digest);state_field(s);counters_field(s.score);external_field(s);std::cout<<",\"view\":";view_obj(v);field("left_first_action","WORK");field("right_first_action","TEACH");end();
        }
        act_and_close(s,e,t,v);
    }
    finish(s,t);
    PairOutcome pair;
    if(snapshot)pair=run_pair(e,t,*snapshot);
    else if(k==Kind::B4){begin("intervention_none");field("scope","intervention");field("episode",e.id);field("group",e.group);field("policy","B4");field("reason","no actual both-legal slot at or before 20");end();}
    return {s.score,pair};
}
} // namespace

int main(int argc,char** argv){
    try{
        require((argc==5||argc==6)&&std::string_view(argv[1])=="--run","usage: genesis_mind --run forms.tsv events.tsv originals/ [--demo-zh]");
        const bool demo=argc==6;require(!demo||std::string_view(argv[5])=="--demo-zh","invalid display option");
        require(fs::is_directory(fs::symlink_status(fs::path(argv[4]))),"dedicated output directory required");
        const auto forms=read_text(argv[2]),events_data=read_text(argv[3]);const auto input=load(forms,events_data);
        begin("configuration");field("forms_sha",sha(forms));field("events_sha",sha(events_data));num("episodes",episodes);num("strategies",kinds.size());num("forms_per_episode",forms_per_episode);num("events_per_episode",arrivals);num("slots_per_episode",slots);num("paid_cap",grant);num("own_cap",own_cap);num("management_cap",management_cap);num("intervention_max_slot",20);num("intervention_cap",episodes);field("diff_sign","right TEACH minus left WORK");end();
        unsigned count=0,form_events=0,form_slots=0,paid=0,pairs=0,nonzero=0,competition_count=0,learned_count=0;
        for(const auto& e:input)for(auto k:kinds){
            const auto context="NC29-"+number_id('C',++count,4);
            const auto r=run(e,k,context,demo&&e.id=="E01"&&k==Kind::B4);form_events+=r.score.arrivals;form_slots+=r.score.work_slots+r.score.teach_slots+r.score.wait_slots;paid+=r.score.paid;
            if(k==Kind::B4){competition_count+=r.score.competition_slots!=0;learned_count+=r.score.newlearn_success!=0;}
            if(r.pair.present){++pairs;nonzero+=r.pair.valid_diff!=0||r.pair.expired_diff!=0;}
        }
        require(count==episodes*kinds.size()&&form_events==count*arrivals&&form_slots==count*slots&&paid<=count*grant&&pairs<=episodes,"formal denominator/cap mismatch");
        begin("summary");num("formal_sessions",count);num("formal_arrivals",form_events);num("formal_slots",form_slots);num("formal_paid",paid);num("interventions",pairs);num("intervention_nonzero",nonzero);num("B4_competition_episodes",competition_count);num("B4_learned_success_episodes",learned_count);flag("source_effects",false);flag("retroactive_execution",false);flag("extra_opportunities",false);end();return 0;
    }catch(const std::exception& e){std::cerr<<"NC29_DRIVER_STOP: "<<e.what()<<'\n';return 1;}
}
