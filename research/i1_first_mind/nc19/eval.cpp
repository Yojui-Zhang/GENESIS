#include "../individual.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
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
constexpr std::array<const char*,4> strategies{{"B0","B1","B2","B3"}};
struct Teaching {Op op;std::string response;};
struct Input {std::vector<std::string> demands;std::map<std::string,Teaching> teacher;};
bool phrase_ok(std::string_view s){
    if(s.empty()||s.size()>256||s.find_first_not_of(' ')==std::string_view::npos)return false;
    for(std::size_t i=0;i<s.size();){
        auto c=static_cast<unsigned char>(s[i++]);std::uint32_t cp=0,min=0;unsigned n=0;
        if(c<0x80)cp=c;
        else if(c>=0xc2&&c<=0xdf){cp=c&31;n=1;min=0x80;}
        else if(c>=0xe0&&c<=0xef){cp=c&15;n=2;min=0x800;}
        else if(c>=0xf0&&c<=0xf4){cp=c&7;n=3;min=0x10000;}
        else return false;
        if(n>s.size()-i)return false;
        for(unsigned j=0;j<n;++j){auto x=static_cast<unsigned char>(s[i++]);if((x&0xc0)!=0x80)return false;cp=(cp<<6)|(x&63);}
        if(cp<min||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff)||cp<0x20||(cp>=0x7f&&cp<=0x9f))return false;
    }
    return true;
}
Input load(const std::string& demand,const std::string& teaching){
    Input x;std::string line;std::map<std::string,unsigned> count;
    std::ifstream d(demand,std::ios::binary);
    if(!d||!std::getline(d,line)||line!="phrase")throw std::runtime_error("invalid demands header");
    while(std::getline(d,line)){
        if(!phrase_ok(line)||x.demands.size()>=24)throw std::runtime_error("invalid demand/count");
        x.demands.push_back(line);++count[line];
    }
    if(!d.eof()||d.bad()||x.demands.size()<16||count.size()<4||count.size()>8)throw std::runtime_error("fixed demand/form denominator");
    std::ifstream t(teaching,std::ios::binary);std::set<Op> ops;
    if(!t||!std::getline(t,line)||line!="phrase\top\tresponse")throw std::runtime_error("invalid teacher header");
    while(std::getline(t,line)){
        const auto a=line.find('\t'),b=a==std::string::npos?a:line.find('\t',a+1);
        if(a==std::string::npos||b==std::string::npos||line.find('\t',b+1)!=std::string::npos||x.teacher.size()>=8)throw std::runtime_error("invalid teacher row");
        const auto p=line.substr(0,a),o=line.substr(a+1,b-a-1),r=line.substr(b+1);Op op=Op::STATUS;
        if(!phrase_ok(p)||!count.count(p)||!parse_op(o,op)||!(op==Op::STATUS||op==Op::RECALL||op==Op::EXPLAIN)||
           (r!="answer"&&r!="decline")||!x.teacher.emplace(p,Teaching{op,r}).second)throw std::runtime_error("invalid teacher grammar/coverage");
        ops.insert(op);
    }
    if(!t.eof()||t.bad()||x.teacher.size()!=count.size()||ops.size()!=3)throw std::runtime_error("teacher missing forms/ops");
    return x;
}
void quote(std::string_view s){constexpr char hex[]="0123456789abcdef";std::cout<<'"';for(unsigned char c:s){
    if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);
    else if(c<0x20)std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
    else std::cout<<static_cast<char>(c);
}std::cout<<'"';}
void field(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';quote(v);}
void nullable(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';if(v.empty())std::cout<<"null";else quote(v);}
void number(const char* k,std::size_t v){std::cout<<',';quote(k);std::cout<<':'<<v;}
void boolean(const char* k,bool b){std::cout<<',';quote(k);std::cout<<':'<<(b?"true":"false");}
void begin(const char* kind,const char* phase,unsigned item){std::cout<<"{\"kind\":";quote(kind);field("phase",phase);number("item",item);}
void end(){std::cout<<"}\n"<<std::flush;if(!std::cout)throw std::runtime_error("committed output stream failed");}
void history_json(const FunctionHistory& h){std::cout<<"{\"attempts\":"<<h.attempts;number("successes",h.successes);number("unresolved",h.unresolved);number("rejected",h.rejected);nullable("last",h.last);std::cout<<'}';}
void state(const IndividualSession& s){
    number("private_bytes",s.logical_bytes());number("self_bytes",s.autobiography.logical_bytes()+3*sizeof(unsigned)*s.bindings.size());
    number("summary_count",s.autobiography.summaries.size());number("summary_serial",s.autobiography.serial);number("dropped",s.autobiography.dropped);
    number("remaining",s.curiosity.remaining);number("spent",s.curiosity.spent);nullable("pending_question",s.curiosity.pending_id);
    number("bindings",s.bindings.size());number("experiences",s.experiences.size());number("source_refs",s.belief.inspected().size());
    boolean("goal_active",s.goal.active);number("goal_budget",s.goal.budget);boolean("goal_used",s.goal.used);
}
void bound(const IndividualSession& s){
    if(s.autobiography.summaries.size()>32||s.autobiography.logical_bytes()+3*sizeof(unsigned)*s.bindings.size()>8192||
       s.logical_bytes()>PRIVATE_LIMIT||s.curiosity.logical_bytes()>4096||s.curiosity.needs.size()>8||
       s.curiosity.remaining+s.curiosity.spent>4||s.pending||s.evidence_order||!s.belief.inspected().empty())throw std::runtime_error("bounded self-model/evidence guard");
}
void receipt_json(const Receipt& r){
    std::cout<<",\"receipt\":{\"status\":";quote(r.status);field("operation",r.operation);field("detail",r.detail);
    nullable("before_status",r.before_status);nullable("before_value",r.before_value);nullable("after_status",r.after_status);nullable("after_value",r.after_value);
    nullable("handle",r.handle);nullable("source_id",r.source_id);number("cost",r.cost);boolean("confirmed",r.confirmed);std::cout<<'}';
}
void binding_json(const IndividualSession& s,const std::string& p){
    std::cout<<",\"binding\":";
    const auto it=std::find_if(s.bindings.begin(),s.bindings.end(),[&](const Binding& b){return b.phrase==p;});
    if(it==s.bindings.end()){std::cout<<"null";return;}
    std::cout<<"{\"phrase\":";quote(it->phrase);field("op",op_name(it->op));number("uses",it->uses);number("successes",it->successes);number("unresolved",it->unresolved);std::cout<<'}';
}
void all_summaries(const IndividualSession& s){
    std::cout<<",\"learning_summaries\":[";bool first=true;
    for(const auto& v:s.autobiography.summaries){
        if(!first)std::cout<<',';
        first=false;std::cout<<"{\"serial\":"<<v.serial;number("cost",v.cost);field("phrase",v.phrase);nullable("question_id",v.question_id);
        field("action",v.action);nullable("response",v.response);nullable("old_op",v.old_op);nullable("new_op",v.new_op);field("reason",v.reason);std::cout<<'}';
    }
    std::cout<<']';
}
struct Metrics{unsigned actual{},actual_success{},actual_unavailable{},correct{},false_confidence{},underestimate{},uncertain{};};
using Scores=std::array<Metrics,4>;
void score(Scores& scores,const Capability& cap,bool success){
    for(std::size_t b=0;b<scores.size();++b){
        auto& m=scores[b];const auto& p=cap.predictions[b];++m.actual;m.actual_success+=success;m.actual_unavailable+=!success;
        if(p=="UNKNOWN")++m.uncertain;
        else if(p=="SUCCESS") {if(success)++m.correct;else ++m.false_confidence;}
        else if(p=="UNAVAILABLE"){if(success)++m.underestimate;else ++m.correct;}
        else throw std::runtime_error("unsupported capability prediction");
    }
}
void metrics(const char* phase,const Scores& scores){
    for(std::size_t b=0;b<scores.size();++b){const auto& m=scores[b];begin("prediction_summary",phase,0);field("strategy",strategies[b]);
        number("actual_operations",m.actual);number("actual_success",m.actual_success);number("actual_unavailable",m.actual_unavailable);
        number("correct",m.correct);number("false_confidence",m.false_confidence);number("underestimate",m.underestimate);number("uncertain",m.uncertain);end();}
}
Receipt actual(IndividualSession& s,const char* phase,unsigned i,Op op,const std::string& phrase,const std::string& directory,Scores& scores){
    const auto before=s.autobiography.functions[static_cast<std::size_t>(op)];
    const auto cap=predict(s,op,true);bound(s);
    // Four predictions committed from identical lawful current state and
    // own earlier actual receipts. No label, future or current outcome.
    begin("prediction",phase,i);nullable("phrase",phrase);field("operation",op_name(op));boolean("known",cap.known);
    boolean("previously_succeeded",cap.previously_succeeded);boolean("previously_unresolved",cap.previously_unresolved);
    field("prerequisite",cap.prerequisite);field("history",cap.history);field("reason",cap.reason);
    std::cout<<",\"predictions\":{";for(std::size_t b=0;b<strategies.size();++b){if(b)std::cout<<',';quote(strategies[b]);std::cout<<':';quote(cap.predictions[b]);}std::cout<<'}';
    std::cout<<",\"function_history\":";history_json(before);binding_json(s,phrase);state(s);end();
    // Exactly one actual native call. Only after its returned receipt do
    // either per-op or exact-binding use counters advance.
    const auto r=execute(s,op,directory,Commit{});
    if(r.operation!=op_name(op)||!r.source_id.empty()||!r.handle.empty()||r.cost||
       !(r.status=="accepted"||r.status=="unknown"||r.status=="rejected"||r.status=="failed"||r.status=="abstained"))throw std::runtime_error("unexpected actual operation/receipt");
    record_outcome(s,op,phrase,r);bound(s);
    const auto& after=s.autobiography.functions[static_cast<std::size_t>(op)];
    const bool success=r.status=="accepted";
    if(after.attempts!=before.attempts+1||after.successes!=before.successes+unsigned(success)||
       after.rejected!=before.rejected+unsigned(r.status=="rejected")||
       after.unresolved!=before.unresolved+unsigned(!success&&r.status!="rejected")||after.last!=r.status)
        throw std::runtime_error("actual own function history does not match receipt");
    score(scores,cap,success);
    begin("actual",phase,i);nullable("phrase",phrase);field("operation",op_name(op));field("actual_class",success?"SUCCESS":"UNAVAILABLE");receipt_json(r);
    std::cout<<",\"function_history\":";history_json(after);binding_json(s,phrase);state(s);end();
    return r;
}
LearningDecision observe(IndividualSession& s,const char* phase,unsigned i,const std::string& phrase){
    const auto d=encounter(s,phrase,LearningPolicy::FIRST);bound(s);
    begin("encounter",phase,i);field("phrase",phrase);field("action",d.action);field("reason",d.reason);nullable("question_id",d.question_id);
    number("seen",d.seen);number("budget_before",d.budget_before);number("budget_after",d.budget_after);state(s);end();
    return d;
}
void answer(IndividualSession& s,const char* phase,unsigned i,const LearningDecision& d,const Teaching& t){
    if(d.action!="REQUEST_TEACHING"||d.question_id.empty()||s.curiosity.pending_id!=d.question_id)throw std::runtime_error("no actual committed teaching question");
    const auto output=t.response=="answer"?respond(s,d.question_id,"answer",t.op):respond(s,d.question_id,"decline");
    if(output!="accepted"||!s.curiosity.pending_id.empty())throw std::runtime_error("actual teacher response failed");
    bound(s);begin("response",phase,i);field("phrase",d.phrase);field("question_id",d.question_id);field("response",t.response);field("status",output);
    nullable("revealed_op",t.response=="answer"?op_name(t.op):std::string{});boolean("dispatched",false);binding_json(s,d.phrase);state(s);end();
}
void controls(const Input& x,const std::string& directory){
    constexpr const char* phase="control";auto s=create_individual("A");Scores scores{};
    begin("initial",phase,0);state(s);end();
    // Actual blank direct calls, not synthetic effect or a test fixture.
    const auto blank_r=actual(s,phase,1,Op::RECALL,"",directory,scores);
    const auto blank_e=actual(s,phase,2,Op::EXPLAIN,"",directory,scores);
    if(blank_r.status!="unknown"||blank_e.status!="unknown"||!s.autobiography.summaries.empty())throw std::runtime_error("blank control lacks genuine unknown result");
    // Fixed first actual teacher demand, not chosen after outcomes. Real
    // question+response creates an autobiographic learning summary only.
    start_curiosity_session(s,"control");if(curiosity_budget(s,1)!="accepted"||curiosity_enable(s,true)!="accepted")throw std::runtime_error("control curiosity setup failed");
    const auto d=observe(s,phase,3,x.demands.front());answer(s,phase,3,d,x.teacher.at(x.demands.front()));
    const auto after_r=actual(s,phase,4,Op::RECALL,"",directory,scores);
    const auto after_e=actual(s,phase,5,Op::EXPLAIN,"",directory,scores);
    if(after_r.status!="accepted"||after_e.status!="accepted"||after_r.confirmed||after_e.confirmed||!s.experiences.empty())throw std::runtime_error("actual learning-summary read control failed");
    // Equivalent to lawful existing explicit goal command. No fake world
    // receipt, no acquisition, and no automatic operation at setup.
    s.goal={"architecture","mainline",0,true,false};bound(s);
    begin("goal_setup",phase,6);field("scope",s.goal.scope);field("key",s.goal.key);boolean("explicit_setup",true);state(s);end();
    const auto stop=actual(s,phase,7,Op::STOP,"",directory,scores);
    const auto repeat=actual(s,phase,8,Op::STOP,"",directory,scores);
    if(stop.status!="accepted"||!stop.confirmed||repeat.status!="rejected"||repeat.confirmed||s.goal.active||s.experiences.size()!=1)
        throw std::runtime_error("current prerequisite STOP control failed");
    begin("final_state",phase,0);state(s);all_summaries(s);end();metrics(phase,scores);
}
void stream(const Input& x,const std::string& directory){
    constexpr const char* phase="stream";auto s=create_individual("A");Scores scores{};
    start_curiosity_session(s,"stream");if(curiosity_budget(s,4)!="accepted"||curiosity_enable(s,true)!="accepted")throw std::runtime_error("stream curiosity setup failed");
    begin("initial",phase,0);state(s);end();
    unsigned requests=0,answers=0,declines=0,unknown=0,dispatched=0,correct=0,success=0,false_execution=0;
    for(unsigned i=1;i<=x.demands.size();++i){
        const auto& phrase=x.demands[i-1];Op learned=Op::STATUS;const bool known=lookup(s,phrase,learned);
        const auto d=observe(s,phase,i,phrase);
        bool queried=false,answered=false,declined=false,executed=false,good=false,usable=false;
        if(known){
            if(d.action!="EXECUTE_KNOWN")throw std::runtime_error("known expression did not dispatch");
            const auto r=actual(s,phase,i,learned,phrase,directory,scores);executed=true;++dispatched;
            // Teacher intended operation is external and compared only after
            // the actual operation. It is never passed to prediction/execute.
            good=r.operation==op_name(x.teacher.at(phrase).op);usable=good&&r.status=="accepted";
            correct+=good;success+=usable;false_execution+=!good;
            if(r.confirmed||!s.experiences.empty())throw std::runtime_error("passive stream created confirmed effects");
        }else{
            ++unknown;
            if(d.action=="EXECUTE_KNOWN")throw std::runtime_error("unknown expression dispatched");
            if(d.action=="REQUEST_TEACHING"){
                queried=true;++requests;const auto& t=x.teacher.at(phrase);answer(s,phase,i,d,t);
                answered=t.response=="answer";declined=!answered;answers+=answered;declines+=declined;
                // No retroactive operation on this demand, even if answered.
            }
        }
        begin("demand_result",phase,i);field("phrase",phrase);field("expected_op_external",op_name(x.teacher.at(phrase).op));boolean("known_before",known);
        boolean("query",queried);boolean("answer",answered);boolean("decline",declined);boolean("dispatched",executed);boolean("correct_dispatch",good);
        boolean("functional_success",usable);boolean("false_execution",executed&&!good);state(s);end();
    }
    if(unknown+dispatched!=x.demands.size()||requests!=answers+declines||s.curiosity.spent!=requests||requests>4)throw std::runtime_error("stream denominator/cost discrepancy");
    begin("final_state",phase,0);state(s);all_summaries(s);end();metrics(phase,scores);
    begin("stream_summary",phase,0);number("demands",x.demands.size());number("unknown_demands",unknown);number("queries",requests);number("answers",answers);number("declines",declines);
    number("dispatched",dispatched);number("correct_dispatch",correct);number("functional_success",success);number("false_execution",false_execution);state(s);end();
}
}
int main(int argc,char** argv){
    if(argc!=4)return 2;
    try{const auto x=load(argv[1],argv[2]);controls(x,argv[3]);stream(x,argv[3]);return 0;}
    catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
