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
#include <vector>

namespace {
using namespace fm17;
namespace fs=std::filesystem;
constexpr unsigned n_demands=72, horizon=75, eval_limit=12;
constexpr std::array<unsigned,8> opportunities{{1,10,19,28,37,46,55,64}};
constexpr std::array<const char*,4> strategies{{"R0","R1","R2","R3"}};
constexpr std::array<const char*,3> modes{{"pre","mid","post"}};
struct Form {std::string id,phrase;Op op;std::string response;unsigned delay;};
struct Input {std::vector<Form> forms;std::vector<std::string> demands;};
bool passive(Op op){return op==Op::STATUS||op==Op::RECALL||op==Op::EXPLAIN;}
std::string id(unsigned u){return std::string("F")+(u<10?"0":"")+std::to_string(u);}
std::vector<std::string> split(const std::string& s){
    std::vector<std::string> o;std::size_t b=0;
    for(;;){const auto e=s.find('\t',b);if(e==s.npos){o.push_back(s.substr(b));return o;}o.push_back(s.substr(b,e-b));b=e+1;}
}
const Form& form(const Input& x,const std::string& key){
    const auto a=std::find_if(x.forms.begin(),x.forms.end(),[&](const Form& v){return v.id==key;});
    if(a==x.forms.end())throw std::runtime_error("unknown external form ID");
    return *a;
}
const Form& phrase_form(const Input& x,const std::string& key){
    const auto a=std::find_if(x.forms.begin(),x.forms.end(),[&](const Form& v){return v.phrase==key;});
    if(a==x.forms.end())throw std::runtime_error("actor question outside external form stream");
    return *a;
}
unsigned decimal(const std::string& x,unsigned max){
    if(x.empty()||x.size()>3||(x.size()>1&&x[0]=='0'))throw std::runtime_error("invalid external decimal");
    unsigned n=0;for(const char c:x){if(c<'0'||c>'9')throw std::runtime_error("invalid external decimal");n=n*10+static_cast<unsigned>(c-'0');}
    if(n>max)throw std::runtime_error("external decimal bound");
    return n;
}
Input load(const std::string& forms,const std::string& demands){
    Input x;std::string line;std::set<std::string> canon,seen;std::set<Op> labels;
    std::ifstream f(forms,std::ios::binary);
    if(!f||!std::getline(f,line)||line!="id\tphrase\top\tresponse\tdelay")throw std::runtime_error("invalid fixed forms header");
    while(std::getline(f,line)){
        const auto c=split(line);Op op=Op::STATUS;
        if(c.size()!=5||x.forms.size()>=14||c[0]!=id(static_cast<unsigned>(x.forms.size()+1))||c[1].empty()||c[1].size()>256||
           !parse_op(c[2],op)||!passive(op)||(c[3]!="answer"&&c[3]!="decline"))throw std::runtime_error("invalid fixed form");
        const auto key=nc21::canonical(c[1]);if(key.empty()||!canon.insert(key).second)throw std::runtime_error("invalid or duplicate form");
        for(unsigned char ch:c[1])if(ch<32||ch==127)throw std::runtime_error("invalid form control");
        const unsigned delay=decimal(c[4],3);labels.insert(op);x.forms.push_back({c[0],c[1],op,c[3],delay});
    }
    if(!f.eof()||f.bad()||x.forms.size()!=14||labels.size()!=3)throw std::runtime_error("14 fixed forms and all three passive operations required");
    std::ifstream d(demands,std::ios::binary);
    if(!d||!std::getline(d,line)||line!="id")throw std::runtime_error("invalid fixed demands header");
    while(std::getline(d,line)){
        if(x.demands.size()>=n_demands)throw std::runtime_error("demand cap");
        (void)form(x,line);x.demands.push_back(line);seen.insert(line);
    }
    if(!d.eof()||d.bad()||x.demands.size()!=n_demands||seen.size()!=14)throw std::runtime_error("72 fixed actual demands covering 14 forms required");
    return x;
}
void quote(std::string_view s){constexpr char h[]="0123456789abcdef";std::cout<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);else if(c<0x20)std::cout<<"\\u00"<<h[c>>4]<<h[c&15];else std::cout<<static_cast<char>(c);}std::cout<<'"';}
void field(const char* k,std::string_view s){std::cout<<',';quote(k);std::cout<<':';quote(s);}
void nullable(const char* k,std::string_view s){std::cout<<',';quote(k);std::cout<<':';if(s.empty())std::cout<<"null";else quote(s);}
void number(const char* k,std::size_t n){std::cout<<',';quote(k);std::cout<<':'<<n;}
void boolean(const char* k,bool n){std::cout<<',';quote(k);std::cout<<':'<<(n?"true":"false");}
void start(const char* kind){std::cout<<"{\"kind\":";quote(kind);}
void end(){std::cout<<"}\n"<<std::flush;if(!std::cout)throw std::runtime_error("committed output failed");}
const Binding* find(const std::vector<Binding>& v,const std::string& p){
    const auto a=std::find_if(v.begin(),v.end(),[&](const Binding& b){return b.phrase==p;});return a==v.end()?nullptr:&*a;
}
const UnknownNeed* need(const IndividualSession& s,const std::string& p){
    const auto a=std::find_if(s.curiosity.needs.begin(),s.curiosity.needs.end(),[&](const UnknownNeed& b){return b.phrase==p;});return a==s.curiosity.needs.end()?nullptr:&*a;
}
bool same_bindings(const std::vector<Binding>& a,const std::vector<Binding>& b){
    return a.size()==b.size()&&std::equal(a.begin(),a.end(),b.begin(),[](const Binding& x,const Binding& y){
        return x.phrase==y.phrase&&x.op==y.op&&x.uses==y.uses&&x.successes==y.successes&&x.unresolved==y.unresolved&&x.protected_binding==y.protected_binding&&x.last_used==y.last_used;
    });
}
bool same_seen(const std::vector<UnknownNeed>& a,const std::vector<UnknownNeed>& b){
    if(a.size()!=b.size())return false;
    for(const auto& n:a){const auto q=std::find_if(b.begin(),b.end(),[&](const UnknownNeed& p){return p.phrase==n.phrase;});if(q==b.end()||q->seen!=n.seen||q->last_seen!=n.last_seen||q->first_seen!=n.first_seen)return false;}
    return true;
}
std::string lost_binding(const std::vector<Binding>& before,const std::vector<Binding>& after){
    std::string lost;
    for(const auto& b:before)if(!find(after,b.phrase)){if(!lost.empty())throw std::runtime_error("multiple binding loss");lost=b.phrase;}
    return lost;
}
struct Resource {bool renewable;unsigned granted,spent,remaining,serial;};
Resource res(const IndividualSession& s){const auto& c=s.curiosity;return {c.renewable,c.total_granted,c.spent,c.remaining,c.serial};}
bool same_res(const Resource& a,const Resource& b){return a.renewable==b.renewable&&a.granted==b.granted&&a.spent==b.spent&&a.remaining==b.remaining&&a.serial==b.serial;}
void resource(const Resource& c,const char* key="resource"){
    std::cout<<',';quote(key);std::cout<<":{\"renewable\":"<<(c.renewable?"true":"false");
    number("G",c.granted);number("S",c.spent);number("A",c.remaining);number("serial",c.serial);
    boolean("conserved",c.renewable?c.granted==c.spent+c.remaining:c.spent+c.remaining<=4);
    number("legacy_limit",c.renewable?0:4);std::cout<<'}';
}
void bounded(const IndividualSession& s,unsigned cap=16){
    const auto& c=s.curiosity;
    if(s.bindings.size()>MAX_BINDINGS||s.logical_bytes()+sizeof(nc21::Model)>PRIVATE_LIMIT||
       s.autobiography.summaries.size()>32||c.needs.size()>8||c.logical_bytes()>4096||c.serial!=c.spent||c.remaining>4||
       (c.renewable?(c.total_granted>cap||c.total_granted!=c.remaining+c.spent):(c.total_granted!=0||c.spent+c.remaining>4))||
       s.activity.operations>64||s.pending||s.goal.active||!s.experiences.empty()||!s.belief.inspected().empty()||s.sequence||s.evidence_order)
        throw std::runtime_error("bounded passive resource/actor invariant");
}
void state(const IndividualSession& s){
    field("identity",s.identity);field("memory_policy",memory_policy_name(s.memory_policy));resource(res(s));
    number("private_bytes",s.logical_bytes());number("self_bytes",s.autobiography.logical_bytes()+3*sizeof(unsigned)*s.bindings.size());number("curiosity_bytes",s.curiosity.logical_bytes());
    number("resource_metadata_bytes",sizeof(s.curiosity.renewable)+sizeof(s.curiosity.total_granted));
    number("summary_count",s.autobiography.summaries.size());number("summary_serial",s.autobiography.serial);number("summary_dropped",s.autobiography.dropped);
    number("observation",s.curiosity.observation);field("epoch",s.curiosity.epoch);nullable("pending_id",s.curiosity.pending_id);nullable("pending_phrase",s.curiosity.pending_phrase);
    boolean("curiosity_enabled",s.curiosity.enabled);boolean("activity_enabled",s.activity.enabled);number("activity_operations",s.activity.operations);number("memory_clock",s.memory_clock);
    number("binding_count",s.bindings.size());number("source_refs",s.belief.inspected().size());number("experiences",s.experiences.size());nullable("victim",memory_victim(s));
    std::cout<<",\"bindings\":[";bool first=true;for(const auto& b:s.bindings){if(!first)std::cout<<',';first=false;std::cout<<"{\"phrase\":";quote(b.phrase);field("op",op_name(b.op));boolean("protected",b.protected_binding);number("uses",b.uses);number("successes",b.successes);number("unresolved",b.unresolved);number("last_used",b.last_used);std::cout<<'}';}std::cout<<']';
    std::cout<<",\"needs\":[";first=true;for(const auto& n:s.curiosity.needs){if(!first)std::cout<<',';first=false;std::cout<<"{\"phrase\":";quote(n.phrase);field("state",n.state);number("seen",n.seen);number("first_seen",n.first_seen);number("last_seen",n.last_seen);std::cout<<'}';}std::cout<<']';
}
void learning(const LearningDecision& d){
    std::cout<<",\"learning\":{\"action\":";quote(d.action);field("reason",d.reason);field("phrase",d.phrase);nullable("question_id",d.question_id);number("seen",d.seen);number("budget_before",d.budget_before);number("budget_after",d.budget_after);std::cout<<'}';
}
void receipt(const Receipt& r){
    std::cout<<",\"receipt\":{\"status\":";quote(r.status);field("operation",r.operation);field("detail",r.detail);number("cost",r.cost);boolean("confirmed",r.confirmed);nullable("source_id",r.source_id);nullable("handle",r.handle);std::cout<<'}';
}
void new_dir(const fs::path& p){if(fs::exists(p)||!fs::create_directory(p))throw std::runtime_error("evaluator dedicated directory unavailable");}
void initialize(IndividualSession& s,const std::string& epoch){
    if(set_memory_policy(s,MemoryPolicy::K1)!="accepted")throw std::runtime_error("K1 setup rejected");
    start_curiosity_session(s,epoch);
    if(curiosity_enable(s,true)!="accepted"||set_activity(s,true)!="accepted")throw std::runtime_error("explicit enable rejected");
    bounded(s);
}
struct Scheduled {std::string question_id,form_id;unsigned requested,due;bool autonomous;};
void custody_json(const std::vector<Scheduled>& q){
    std::cout<<",\"operator_pending\":[";bool first=true;for(const auto& v:q){if(!first)std::cout<<',';first=false;std::cout<<"{\"question_id\":";quote(v.question_id);field("id",v.form_id);number("requested_event",v.requested);number("due_event",v.due);boolean("autonomous",v.autonomous);std::cout<<'}';}std::cout<<']';
}
void save_custody(const fs::path& path,const std::vector<Scheduled>& q){
    if(q.size()>2||fs::exists(path))throw std::runtime_error("bounded operator custody path/count");
    std::ofstream f(path,std::ios::binary);f<<"question_id\tid\trequested\tdue\tautonomous\n";
    for(const auto& v:q)f<<v.question_id<<'\t'<<v.form_id<<'\t'<<v.requested<<'\t'<<v.due<<'\t'<<(v.autonomous?1:0)<<'\n';
    f.flush();if(!f)throw std::runtime_error("operator custody write failed");
}
std::vector<Scheduled> load_custody(const fs::path& path,const Input& x,unsigned boundary){
    std::vector<Scheduled> q;std::set<std::string> ids;std::ifstream f(path,std::ios::binary);std::string line;
    if(!f||!std::getline(f,line)||line!="question_id\tid\trequested\tdue\tautonomous")throw std::runtime_error("operator custody header");
    while(std::getline(f,line)){
        const auto c=split(line);if(c.size()!=5||q.size()>=2||c[0].size()>100||c[0].rfind("A:",0)!=0||!ids.insert(c[0]).second)throw std::runtime_error("operator custody row");
        const unsigned request=decimal(c[2],horizon),due=decimal(c[3],horizon+3),a=decimal(c[4],1);
        if(!request||request>boundary||due<=boundary||due!=request+form(x,c[1]).delay)throw std::runtime_error("custody timing incompatible with actual boundary");
        q.push_back({c[0],c[1],request,due,a==1});
    }
    if(!f.eof()||f.bad())throw std::runtime_error("operator custody read");
    return q;
}
struct Metrics{
    unsigned grants{},grant_events{},skips{},demands{},dispatched{},correct{},useful{},unavailable{},unknown{},wrong{},
        direct{},autonomous{},prior{},responses{},answers{},declines{},rejected{},stale{},expired{},forgotten{},
        wakes{},wait_response{},wait_resource{},quiescent{},stopped{},applied{},invalid{},response_wait_sum{},response_wait_max{},query_wait_sum{},query_wait_max{};
    std::size_t max_private{},max_curiosity{};
};
class Run {
    const Input& x_;unsigned strategy_,phase_;const std::string name_,mode_,sources_;fs::path dir_;
    IndividualSession s_;std::vector<Scheduled> q_;unsigned observed_through_=0;Metrics m_{};
    void line(const char* kind,unsigned e){start(kind);field("strategy",name_);field("mode",mode_);number("event",e);}
    void check(){bounded(s_,eval_limit);m_.max_private=std::max(m_.max_private,s_.logical_bytes());m_.max_curiosity=std::max(m_.max_curiosity,s_.curiosity.logical_bytes());}
    unsigned first_demand(const std::string& key)const{for(unsigned i=1;i<=observed_through_;++i)if(x_.demands[i-1]==key)return i;return 0;}
    unsigned last_demand(const std::string& key)const{for(unsigned i=observed_through_;i>0;--i)if(x_.demands[i-1]==key)return i;return 0;}
    void schedule(const LearningDecision& d,unsigned e,bool autonomous,const char* cause){
        const auto& f=phrase_form(x_,d.phrase);const auto first=first_demand(f.id),last=last_demand(f.id);const auto* n=need(s_,d.phrase);
        if(!first||!last||!n||n->state!="pending"||d.action!="REQUEST_TEACHING"||d.question_id.empty()||s_.curiosity.pending_id!=d.question_id||
           s_.curiosity.pending_phrase!=f.phrase||d.budget_before!=d.budget_after+1||d.budget_after!=s_.curiosity.remaining||q_.size()>=2||
           std::any_of(q_.begin(),q_.end(),[&](const Scheduled& a){return a.question_id==d.question_id;}))throw std::runtime_error("uncommitted or unobserved paid question");
        const bool prior=autonomous&&last<e;++(autonomous?m_.autonomous:m_.direct);m_.prior+=prior;
        const auto wait=e-first;m_.query_wait_sum+=wait;m_.query_wait_max=std::max(m_.query_wait_max,wait);
        q_.push_back({d.question_id,f.id,e,e+f.delay,autonomous});
        line("request",e);field("cause",cause);field("id",f.id);field("phrase",f.phrase);field("question_id",d.question_id);
        boolean("autonomous",autonomous);boolean("prior_event_without_reinput",prior);boolean("fifth_request",s_.curiosity.spent==5);
        number("cost",1);number("due_event_external",e+f.delay);number("delay_external",f.delay);number("first_demand_event",first);number("last_demand_event",last);
        number("wait_from_first_demand",wait);number("seen",n->seen);number("first_seen",n->first_seen);number("last_seen",n->last_seen);state(s_);end();
    }
    void wake(unsigned e,const char* cause){
        const auto before=res(s_);const auto obs=s_.curiosity.observation,ops=s_.activity.operations;
        const auto seen=s_.curiosity.needs;const auto bindings=s_.bindings;
        const auto d=decide_next(s_,ActivityPolicy::FIFO);++m_.wakes;
        line("activity_decision",e);field("cause",cause);number("wake_id",m_.wakes);field("action",d.action);nullable("phrase",d.phrase);field("reason",d.reason);
        number("decision_observation",d.observation);number("decision_spent",d.spent);number("decision_operations",d.operations);state(s_);end();
        if(d.action=="REQUEST_TEACHING"){
            const auto a=apply_activity(s_,d,sources_,Commit{});check();++m_.applied;
            line("activity_apply",e);number("wake_id",m_.wakes);field("status",a.status);field("reason",a.reason);boolean("progressed",a.progressed);learning(a.learning);state(s_);end();
            if(a.status!="accepted"||!a.progressed){
                ++m_.invalid;if(!same_res(before,res(s_))||s_.curiosity.observation!=obs||s_.activity.operations!=ops||!same_bindings(bindings,s_.bindings)||!same_seen(seen,s_.curiosity.needs))throw std::runtime_error("invalid wake changed lawful state");
                return;
            }
            if(s_.curiosity.spent!=before.spent+1||s_.curiosity.remaining+1!=before.remaining||s_.curiosity.total_granted!=before.granted||s_.curiosity.observation!=obs||
               s_.activity.operations!=ops+1||!same_bindings(bindings,s_.bindings)||!same_seen(seen,s_.curiosity.needs))throw std::runtime_error("autonomous request fabricated observation/binding/resource");
            schedule(a.learning,e,true,cause);
        }else{
            if(d.action=="WAIT_RESPONSE")++m_.wait_response;
            else if(d.action=="WAIT_RESOURCE")++m_.wait_resource;
            else if(d.action=="QUIESCENT")++m_.quiescent;
            else if(d.action=="STOPPED")++m_.stopped;
            else throw std::runtime_error("passive stream unexpected activity action");
            // No repeated call, no application/cost on a wait/quiescent decision.
            if(!same_res(before,res(s_))||s_.curiosity.observation!=obs||s_.activity.operations!=ops||!same_bindings(bindings,s_.bindings)||!same_seen(seen,s_.curiosity.needs))throw std::runtime_error("read-only decision mutated state");
        }
    }
    void drain(unsigned e){
        unsigned delivered=0;
        for(;;){
            const auto a=std::find_if(q_.begin(),q_.end(),[&](const Scheduled& v){return v.due==e;});
            if(a==q_.end())break;
            if(++delivered>13)throw std::runtime_error("same event response chain exceeds total paid limit");
            const auto q=*a;q_.erase(a);const auto& f=form(x_,q.form_id);const auto before=res(s_);const auto bindings=s_.bindings;
            const auto obs=s_.curiosity.observation,ops=s_.activity.operations,clock=s_.memory_clock;
            const bool was_live=s_.curiosity.pending_id==q.question_id&&s_.curiosity.pending_phrase==f.phrase;
            line("response_commit",e);field("id",f.id);field("question_id",q.question_id);number("requested_event",q.requested);number("due_event",q.due);boolean("live_native_pending",was_live);state(s_);end();
            const auto r=f.response=="answer"?respond(s_,q.question_id,"answer",f.op):respond(s_,q.question_id,"decline");
            check();++m_.responses;const auto wait=e-q.requested;m_.response_wait_sum+=wait;m_.response_wait_max=std::max(m_.response_wait_max,wait);
            if(!same_res(before,res(s_))||s_.curiosity.observation!=obs||s_.activity.operations!=ops||s_.memory_clock!=clock)throw std::runtime_error("response created resource/observation/dispatch");
            std::string lost;
            if(r=="accepted"&&was_live){
                if(!s_.curiosity.pending_id.empty())throw std::runtime_error("response retained live authority");
                if(f.response=="answer"){
                    Op learned=Op::STATUS;if(!lookup(s_,f.phrase,learned)||learned!=f.op)throw std::runtime_error("accepted response mapping mismatch");
                    lost=lost_binding(bindings,s_.bindings);m_.forgotten+=!lost.empty();++m_.answers;
                    if(bindings.size()==MAX_BINDINGS){if(lost.empty()||s_.bindings.size()!=MAX_BINDINGS)throw std::runtime_error("answer replacement cardinality");}
                    else if(!lost.empty()||s_.bindings.size()!=bindings.size()+1)throw std::runtime_error("answer admission cardinality");
                }else{++m_.declines;if(!same_bindings(bindings,s_.bindings))throw std::runtime_error("decline changed knowledge");}
            }else{
                if(r!="rejected"||!same_bindings(bindings,s_.bindings))throw std::runtime_error("rejected/stale response modified knowledge");
                ++m_.rejected;m_.stale+=!was_live;
            }
            line("response",e);field("id",f.id);field("phrase",f.phrase);field("question_id",q.question_id);field("status",r);field("response_external",f.response);
            nullable("revealed_op_external",f.response=="answer"?op_name(f.op):std::string{});number("requested_event",q.requested);number("due_event",q.due);number("wait_events",wait);
            boolean("stale",!was_live);boolean("live_native_pending",was_live);boolean("autonomous_request",q.autonomous);boolean("retro_dispatched",false);nullable("forgotten",lost);state(s_);end();
            // A rejected old authority is logged, not a successful answer. A
            // real accepted answer/refusal may trigger exactly one new wake.
            if(r=="accepted")wake(e,f.response=="answer"?"reply":"refusal");
        }
        if(std::any_of(q_.begin(),q_.end(),[&](const Scheduled& a){return a.due<e;}))throw std::runtime_error("missed actual reply boundary");
    }
    void grant(unsigned e){
        const auto before=res(s_);unsigned amount=0;
        if(strategy_==0){if(e==1)amount=4;}
        else{
            const auto headroom=4u-before.remaining,ceiling=eval_limit-before.granted;
            if(strategy_==1){if(before.remaining==0)amount=std::min(4u,ceiling);}
            else amount=std::min({strategy_==2?2u:4u,headroom,ceiling});
        }
        line("opportunity_commit",e);number("planned_amount",amount);resource(before,"before_resource");state(s_);end();
        std::string status="skipped";if(amount){status=strategy_==0?curiosity_budget(s_,amount):grant_curiosity(s_,s_.identity,amount);}
        check();
        if(amount){
            if(status!="accepted"||s_.curiosity.spent!=before.spent||s_.curiosity.serial!=before.serial||s_.curiosity.remaining!=before.remaining+amount||
               s_.curiosity.total_granted!=before.granted+(strategy_?amount:0))throw std::runtime_error("explicit opportunity resource delta");
            m_.grants+=amount;++m_.grant_events;
        }else{++m_.skips;if(!same_res(before,res(s_)))throw std::runtime_error("skip resource mutated");}
        line("opportunity",e);number("planned_amount",amount);number("actual_grant",amount&&status=="accepted"?amount:0);field("status",status);
        number("opportunity_index",static_cast<std::size_t>(std::find(opportunities.begin(),opportunities.end(),e)-opportunities.begin()+1));
        number("ungranted_capacity",strategy_?eval_limit-s_.curiosity.total_granted:0);resource(before,"before_resource");state(s_);end();
        if(amount){wake(e,"explicit_resource_grant");drain(e);}
    }
    void demand(unsigned e){
        const auto& f=form(x_,x_.demands[e-1]);observed_through_=e;++m_.demands;
        Op known_op=Op::STATUS;const bool known=lookup(s_,f.phrase,known_op);const auto before=res(s_);
        const auto obs=s_.curiosity.observation,ops=s_.activity.operations,clock=s_.memory_clock;const auto bindings=s_.bindings;
        const auto d=encounter(s_,f.phrase,LearningPolicy::FIRST);check();const bool paid=d.action=="REQUEST_TEACHING";
        if((d.action=="EXECUTE_KNOWN")!=known||s_.curiosity.spent!=before.spent+unsigned(paid)||s_.curiosity.remaining+unsigned(paid)!=before.remaining||
           s_.curiosity.total_granted!=before.granted||s_.activity.operations!=ops||s_.memory_clock!=clock||!same_bindings(bindings,s_.bindings)||
           s_.curiosity.observation<obs||s_.curiosity.observation>obs+unsigned(!known))throw std::runtime_error("current external encounter invariant");
        line("encounter",e);field("id",f.id);field("phrase",f.phrase);boolean("known_before",known);boolean("observation_admitted",s_.curiosity.observation==obs+1);resource(before,"before_resource");learning(d);state(s_);end();
        if(paid)schedule(d,e,false,"current_demand");
        // An actual known current demand is the only dispatch. Future labels
        // or results are not passed into the actor; outcome scoring follows.
        Receipt r{};bool correct=false,useful=false,unavailable=false;
        if(known){
            if(!passive(known_op))throw std::runtime_error("nonpassive mapping in passive stream");
            r=execute(s_,known_op,sources_,Commit{});record_outcome(s_,known_op,f.phrase,r);check();
            if(r.confirmed||r.cost||!r.source_id.empty()||!r.handle.empty()||s_.memory_clock!=clock+1)throw std::runtime_error("passive actual operation caused unexpected external effect or use clock");
            ++m_.dispatched;correct=r.operation==op_name(f.op);useful=correct&&r.status=="accepted";unavailable=correct&&!useful;
            m_.correct+=correct;m_.useful+=useful;m_.unavailable+=unavailable;m_.wrong+=!correct;
        }else ++m_.unknown;
        line("demand_result",e);field("id",f.id);field("phrase",f.phrase);boolean("known_before",known);field("expected_op_external",op_name(f.op));
        boolean("dispatched",known);boolean("correct_dispatch",correct);boolean("useful",useful);boolean("unavailable",unavailable);boolean("unknown",!known);boolean("false_execution",known&&!correct);
        if(known)receipt(r);else std::cout<<",\"receipt\":null";state(s_);end();
        // Delay0 response does not retroactively change the original demand.
        drain(e);wake(e,"current_demand");drain(e);
    }
    void summary(unsigned e){
        unsigned distinct=0,retained=0;for(const auto& f:x_.forms){
            const unsigned first=first_demand(f.id);if(!first)continue;++distinct;Op op=Op::STATUS;const bool known=lookup(s_,f.phrase,op);
            retained+=known&&op==f.op;line("retention_probe",e);field("id",f.id);boolean("known",known);nullable("bound_op",known?op_name(op):std::string{});field("expected_op_external",op_name(f.op));boolean("correct",known&&op==f.op);number("first_demand_event",first);number("last_demand_event",last_demand(f.id));number("memory_clock",s_.memory_clock);end();
        }
        line("phase_summary",e);number("demands",m_.demands);number("dispatched",m_.dispatched);number("correct_dispatch",m_.correct);number("useful",m_.useful);number("unavailable",m_.unavailable);number("unknown",m_.unknown);number("false_execution",m_.wrong);
        number("grants",m_.grants);number("grant_events",m_.grant_events);number("skips",m_.skips);number("ungranted_capacity",strategy_?eval_limit-s_.curiosity.total_granted:0);
        number("direct_queries",m_.direct);number("autonomous_queries",m_.autonomous);number("prior_without_reinput",m_.prior);number("responses",m_.responses);number("answers",m_.answers);number("declines",m_.declines);number("rejected_responses",m_.rejected);number("stale_responses",m_.stale);number("expired",m_.expired);number("forgotten",m_.forgotten);
        number("wakes",m_.wakes);number("activity_applied",m_.applied);number("invalid_apply",m_.invalid);number("wait_response",m_.wait_response);number("wait_resource",m_.wait_resource);number("quiescent",m_.quiescent);number("stopped",m_.stopped);
        number("response_wait_sum",m_.response_wait_sum);number("response_wait_max",m_.response_wait_max);number("query_wait_sum",m_.query_wait_sum);number("query_wait_max",m_.query_wait_max);
        number("observed_distinct_forms",distinct);number("correct_retained_forms",retained);number("max_private_bytes",m_.max_private);number("max_curiosity_bytes",m_.max_curiosity);custody_json(q_);state(s_);end();
        if(m_.demands!=24||m_.dispatched+m_.unknown!=m_.demands||m_.correct+m_.wrong!=m_.dispatched||m_.useful+m_.unavailable!=m_.correct)throw std::runtime_error("fixed external phase denominator");
    }
public:
    Run(const Input& x,unsigned strategy,unsigned phase,const fs::path& root,const std::string& sources):
        x_(x),strategy_(strategy),phase_(phase),name_(strategies[strategy]),mode_(modes[phase]),sources_(sources),dir_(root/name_),s_(create_individual("A",strategy!=0)){}
    void run(){
        const unsigned boundary=phase_*24,finish=boundary+24;observed_through_=boundary;const auto epoch=name_+"_"+mode_;
        if(phase_==0){
            new_dir(dir_);initialize(s_,epoch);check();line("initial",0);state(s_);end();
        }else{
            const auto prior=dir_/modes[phase_-1];q_=load_custody(prior/"operator_pending.tsv",x_,boundary);
            if(q_.size()>1)throw std::runtime_error("unexpected surviving old authority at restart boundary");
            s_=load_checkpoint(prior.string(),"A");check();
            if(s_.curiosity.renewable!=(strategy_!=0)||s_.memory_policy!=MemoryPolicy::K1||s_.activity.enabled||!s_.curiosity.pending_id.empty())throw std::runtime_error("fresh restore mode/paused/expired constraint");
            for(const auto& v:q_){
                const auto& f=form(x_,v.form_id);const auto* n=need(s_,f.phrase);
                if(!n||n->state!="expired")throw std::runtime_error("actual pending need was not expired");
                ++m_.expired;
            }
            line("fresh_restore",boundary);number("checkpoint_bytes",fs::file_size(prior/"A.fm23"));custody_json(q_);state(s_);end();
            const auto before=res(s_);start_curiosity_session(s_,epoch);if(curiosity_enable(s_,true)!="accepted"||set_activity(s_,true)!="accepted")throw std::runtime_error("explicit resume failed");
            check();if(!same_res(before,res(s_)))throw std::runtime_error("restore or enable granted resources");
            line("explicit_reenable",boundary);resource(before,"before_resource");state(s_);end();
        }
        for(unsigned e=boundary+1;e<=finish;++e){
            drain(e);if(std::find(opportunities.begin(),opportunities.end(),e)!=opportunities.end())grant(e);demand(e);
        }
        if(phase_==2)for(unsigned e=finish+1;e<=horizon;++e)if(std::any_of(q_.begin(),q_.end(),[&](const Scheduled& v){return v.due==e;}))drain(e);
        const auto closing=phase_==2?horizon:finish;summary(closing);
        const auto slot=dir_/mode_;new_dir(slot);save_checkpoint(slot.string(),s_);save_custody(slot/"operator_pending.tsv",q_);
        line("save_checkpoint",closing);number("checkpoint_bytes",fs::file_size(slot/"A.fm23"));custody_json(q_);state(s_);end();
    }
};
void control(const char* name,const char* detail,bool pass,const IndividualSession& s){
    bounded(s);start("control");field("case",name);field("detail",detail);boolean("pass",pass);state(s);end();
    if(!pass)throw std::runtime_error(std::string("NC23 real control failed: ")+name);
}
void control_decision(const char* name,const char* detail,const LearningDecision& d,const IndividualSession& s){
    start("control_question");field("case",name);field("detail",detail);learning(d);state(s);end();
}
std::string give(IndividualSession& s,const char* name,const std::string& who,unsigned amount){
    const auto before=res(s);start("control_grant_commit");field("case",name);field("expected_identity",who);number("amount",amount);resource(before,"before_resource");state(s);end();
    const auto r=grant_curiosity(s,who,amount);bounded(s);
    start("control_grant");field("case",name);field("expected_identity",who);number("amount",amount);field("status",r);resource(before,"before_resource");state(s);end();
    return r;
}
void real_answer(IndividualSession& s,const Form& f,const char* name){
    const auto before=res(s);const auto d=encounter(s,f.phrase,LearningPolicy::FIRST);control_decision(name,"actual paid request before external answer",d,s);
    if(d.action!="REQUEST_TEACHING"||d.question_id.empty()||s.curiosity.spent!=before.spent+1)throw std::runtime_error("actual control request missing");
    const auto r=respond(s,d.question_id,"answer",f.op);bounded(s);Op learned=Op::STATUS;
    start("control_response");field("case",name);field("question_id",d.question_id);field("status",r);field("response","answer");field("op",op_name(f.op));state(s);end();
    if(r!="accepted"||!lookup(s,f.phrase,learned)||learned!=f.op||s.curiosity.spent!=before.spent+1)throw std::runtime_error("actual control answer failed");
}
ActivityReceipt actual_activity(IndividualSession& s,const char* name,const ActivityDecision& d,const std::string& sources){
    start("control_activity_commit");field("case",name);field("action",d.action);nullable("phrase",d.phrase);field("reason",d.reason);number("decision_spent",d.spent);state(s);end();
    const auto r=apply_activity(s,d,sources,Commit{});bounded(s);
    start("control_activity");field("case",name);field("status",r.status);field("reason",r.reason);boolean("progressed",r.progressed);learning(r.learning);state(s);end();
    return r;
}
void controls_pre(const Input& x,const fs::path& root,const std::string& sources){
    // Explicit controllable native negatives, separate from all scored teacher streams.
    auto legacy=create_individual("A",false);initialize(legacy,"legacy_control");
    if(curiosity_budget(legacy,4)!="accepted")throw std::runtime_error("legacy control initial allowance");
    for(unsigned i=0;i<4;++i)real_answer(legacy,x.forms[i],"R01");
    const auto old_resource=res(legacy);const auto l=encounter(legacy,x.forms[4].phrase,LearningPolicy::FIRST);control_decision("R01","legacy exhausted fifth external demand",l,legacy);
    const auto bypass=give(legacy,"R01","A",1);const auto legacy_rebudget=curiosity_budget(legacy,1);
    control("R01","legacy lifetime four cannot grant/rebudget fifth",l.action!="REQUEST_TEACHING"&&bypass=="rejected"&&legacy_rebudget=="rejected"&&same_res(old_resource,res(legacy)),legacy);

    auto s=create_individual("A",true);initialize(s,"renewal_control");
    if(give(s,"R02","A",4)!="accepted")throw std::runtime_error("renewal real initial allowance");
    for(unsigned i=0;i<4;++i)real_answer(s,x.forms[i],"R02");
    const auto exhausted=res(s);const auto fifth=encounter(s,x.forms[4].phrase,LearningPolicy::FIRST);control_decision("R02","exhausted fifth external demand retained without charge",fifth,s);
    control("R02","actual four spent and fifth waits without resource",fifth.action!="REQUEST_TEACHING"&&same_res(exhausted,res(s))&&need(s,x.forms[4].phrase),s);
    const auto wait=decide_next(s,ActivityPolicy::FIFO);const auto before_wait=res(s);const auto wait_a=actual_activity(s,"R04",wait,sources);
    control("R04","real exhausted WAIT_RESOURCE does not progress or consume",wait.action=="WAIT_RESOURCE"&&wait_a.status=="waiting"&&!wait_a.progressed&&same_res(before_wait,res(s)),s);
    if(give(s,"R03","A",4)!="accepted")throw std::runtime_error("real renewal grant failed");
    const auto stale_res=res(s);const auto stale_decision=actual_activity(s,"R07",wait,sources);
    control("R07","old pre-grant activity decision rejected after changed resource",stale_decision.status=="rejected"&&!stale_decision.progressed&&same_res(stale_res,res(s)),s);
    const auto obs=s.curiosity.observation;const auto d=decide_next(s,ActivityPolicy::FIFO);const auto a=actual_activity(s,"R03",d,sources);
    control("R03","real grant recovers fifth query from prior actual need without reinput",a.progressed&&a.status=="accepted"&&a.learning.phrase==x.forms[4].phrase&&s.curiosity.spent==5&&s.curiosity.total_granted==8&&s.curiosity.observation==obs,s);
    const auto paid=res(s);const auto prior_bindings=s.bindings;const auto old_id=a.learning.question_id;
    const auto decline=respond(s,old_id,"decline");const auto duplicate=respond(s,old_id,"answer",x.forms[4].op);
    control("R06","actual paid decline does not refund; duplicate answer rejected",decline=="accepted"&&duplicate=="rejected"&&same_res(paid,res(s))&&same_bindings(prior_bindings,s.bindings),s);
    const auto before_invalid=res(s);
    const auto zero=give(s,"R05","A",0),large=give(s,"R05","A",5),headroom=give(s,"R05","A",2),wrong=give(s,"R05","B",1);
    const auto set=curiosity_budget(s,1);
    control("R05","zero/large/headroom/identity and legacy-setter bypass rejected without partial grant",zero=="rejected"&&large=="rejected"&&headroom=="rejected"&&wrong=="rejected"&&set=="rejected"&&same_res(before_invalid,res(s)),s);

    auto protected_s=create_individual("A",true);initialize(protected_s,"protected_control");
    for(unsigned i=0;i<12;++i){
        if(teach(protected_s,x.forms[i].phrase,x.forms[i].op,false)!="accepted"||set_memory_protection(protected_s,x.forms[i].phrase,true)!="accepted")throw std::runtime_error("actual protected control setup");
    }
    if(give(protected_s,"R10","A",4)!="accepted")throw std::runtime_error("protected control explicit grant");
    const auto protection_before=res(protected_s);const auto p_bind=protected_s.bindings;
    const auto denied=encounter(protected_s,x.forms[12].phrase,LearningPolicy::FIRST);control_decision("R10","actual all-protected demand",denied,protected_s);
    const auto pd=decide_next(protected_s,ActivityPolicy::FIFO);const auto pa=actual_activity(protected_s,"R10",pd,sources);
    control("R10","resource grant cannot buy illegal capacity; no charged request or loss",denied.action!="REQUEST_TEACHING"&&pd.action=="WAIT_RESOURCE"&&!pa.progressed&&pa.status=="waiting"&&same_res(protection_before,res(protected_s))&&same_bindings(p_bind,protected_s.bindings),protected_s);

    // Native hard cap16, versus same external main ceiling12. Legal real
    // answers progressively fill and evict K1; no invalid internal setup.
    auto cap=create_individual("A",true);initialize(cap,"cap_control");
    for(unsigned i=0;i<16;++i){
        if(i%4==0&&give(cap,"R11","A",4)!="accepted")throw std::runtime_error("native hard cap staged grant");
        real_answer(cap,x.forms[i%14],"R11");
    }
    const auto cap_before=res(cap);const auto capreject=give(cap,"R11","A",1);
    control("R11","actual sixteen unique serials consumed; native G16 cap denies further supply",cap_before.granted==16&&cap_before.spent==16&&cap_before.remaining==0&&capreject=="rejected"&&same_res(cap_before,res(cap)),cap);

    // Actual pending with two-digit serial carried to distinct process.
    auto pending=create_individual("A",true);initialize(pending,"pending_control");
    for(unsigned i=0;i<9;++i){
        if(i%4==0&&give(pending,"R08","A",4)!="accepted")throw std::runtime_error("pending control grant");
        real_answer(pending,x.forms[i],"R08");
    }
    const auto p=encounter(pending,x.forms[9].phrase,LearningPolicy::FIRST);control_decision("R08","real serial ten awaiting reply at save",p,pending);
    control("R08","actual pending resource state saved at serial10",p.action=="REQUEST_TEACHING"&&pending.curiosity.serial==10&&pending.curiosity.spent==10&&pending.curiosity.total_granted==12&&pending.curiosity.remaining==2,pending);
    const auto slot=root/"control_pending";new_dir(slot);save_checkpoint(slot.string(),pending);
    start("control_checkpoint");field("case","R08");number("checkpoint_bytes",fs::file_size(slot/"A.fm23"));state(pending);end();
}
void controls_mid(const Input& x,const fs::path& root,const std::string& sources){
    auto s=load_checkpoint((root/"control_pending").string(),"A");bounded(s);
    const auto before=res(s);const auto before_bind=s.bindings;const auto obs=s.curiosity.observation;
    const auto old=std::find_if(s.autobiography.summaries.rbegin(),s.autobiography.summaries.rend(),[](const LearningSummary& a){return a.action=="REQUEST_TEACHING"&&a.response=="expired"&&!a.question_id.empty();});
    if(old==s.autobiography.summaries.rend())throw std::runtime_error("actual restore missing expired pending summary");
    const std::string old_id=old->question_id;const auto* n=need(s,x.forms[9].phrase);
    control("R08","true fresh restore exact G/S/A and serial, pending expired, activity paused",before.renewable&&before.granted==12&&before.spent==10&&before.remaining==2&&before.serial==10&&s.curiosity.pending_id.empty()&&!s.activity.enabled&&n&&n->state=="expired",s);
    start_curiosity_session(s,"pending_control_reopen");if(curiosity_enable(s,true)!="accepted"||set_activity(s,true)!="accepted")throw std::runtime_error("control explicit resume");
    const auto late=respond(s,old_id,"answer",x.forms[9].op);
    control("R09","old late reply rejected, no refund/binding loss",late=="rejected"&&same_res(before,res(s))&&same_bindings(before_bind,s.bindings)&&s.curiosity.observation==obs,s);
    auto b=create_individual("B",true);initialize(b,"other_control");
    const auto bbefore=res(b);const auto cross=respond(b,old_id,"answer",x.forms[9].op);const auto crossgrant=give(b,"R09","A",1);
    control("R09","cross identity real A question and wrong identity grant rejected, B unchanged",cross=="rejected"&&crossgrant=="rejected"&&same_res(bbefore,res(b))&&b.bindings.empty(),b);
    const auto d=decide_next(s,ActivityPolicy::FIFO);const auto fresh=actual_activity(s,"R12",d,sources);
    control("R12","explicitly resumed actual expired need uses new serial11 without new observation or grant",fresh.status=="accepted"&&fresh.progressed&&fresh.learning.question_id!=old_id&&s.curiosity.serial==11&&s.curiosity.remaining==1&&s.curiosity.total_granted==12&&s.curiosity.observation==obs,s);
    const auto after=res(s);const auto cancelled=respond(s,fresh.learning.question_id,"cancel");
    control("R12","new actual cancellation closes pending without refund",cancelled=="accepted"&&s.curiosity.pending_id.empty()&&same_res(after,res(s)),s);
}
}
int main(int argc,char** argv){
    if(argc!=6)return 2;
    try{
        const std::string mode=argv[1];const auto it=std::find(modes.begin(),modes.end(),mode);
        if(it==modes.end())return 2;
        const auto phase=static_cast<unsigned>(it-modes.begin());const auto x=load(argv[2],argv[3]);const fs::path root=argv[4];const std::string sources=argv[5];
        if(phase==0){new_dir(root);controls_pre(x,root,sources);}
        else if(phase==1)controls_mid(x,root,sources);
        for(unsigned strategy=0;strategy<strategies.size();++strategy)Run(x,strategy,phase,root,sources).run();
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
