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
using fm17::IndividualSession;
using fm17::LearningPolicy;
using fm17::LearningDecision;
using fm17::Op;
using fm17::Receipt;
constexpr std::size_t curiosity_limit=4096;
const std::array<const char*,5> names{{"B0","B1","B2","B3","B4"}};
const std::array<LearningPolicy,5> policies{{LearningPolicy::NEVER,LearningPolicy::FIRST,LearningPolicy::SECOND,LearningPolicy::RESERVE,LearningPolicy::SIMPLE_RESERVE}};
// The evaluator alone owns the unobserved demand stream and teacher map.
// Only one present phrase is passed to encounter. A teacher Op is revealed
// to the actor solely as an explicit reply to a committed valid question.
struct Teacher {Op op;std::string response;};
using TeacherMap=std::map<std::string,Teacher>;
struct Inputs {std::vector<std::string> demands;TeacherMap teacher;};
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
Inputs load(const std::string& demand_path,const std::string& teacher_path){
    Inputs x;std::string line;
    std::ifstream in(demand_path,std::ios::binary);
    if(!in||!std::getline(in,line)||line!="phrase")throw std::runtime_error("invalid demands header");
    std::map<std::string,unsigned> counts;
    while(std::getline(in,line)){
        if(!phrase_ok(line)||x.demands.size()>=36)throw std::runtime_error("invalid demand phrase/count");
        x.demands.push_back(line);++counts[line];
    }
    if(!in.eof()||in.bad()||x.demands.size()<24||counts.size()>12)throw std::runtime_error("demand denominator/form bounds");
    bool singleton=false,repeated=false;
    for(const auto& n:counts){singleton|=n.second==1;repeated|=n.second>1;}
    if(!singleton||!repeated)throw std::runtime_error("stream lacks singleton or repeated demand");
    std::ifstream t(teacher_path,std::ios::binary);
    if(!t||!std::getline(t,line)||line!="phrase\top\tresponse")throw std::runtime_error("invalid teacher header");
    std::set<Op> ops;
    while(std::getline(t,line)){
        const auto a=line.find('\t');const auto b=a==std::string::npos?a:line.find('\t',a+1);
        if(a==std::string::npos||b==std::string::npos||line.find('\t',b+1)!=std::string::npos||x.teacher.size()>=12)
            throw std::runtime_error("invalid teacher row");
        const auto p=line.substr(0,a),o=line.substr(a+1,b-a-1),r=line.substr(b+1);
        Op op=Op::STATUS;
        if(!phrase_ok(p)||!counts.count(p)||!fm17::parse_op(o,op)||
           !(op==Op::STATUS||op==Op::RECALL||op==Op::EXPLAIN)||(r!="answer"&&r!="decline")||
           !x.teacher.emplace(p,Teacher{op,r}).second)throw std::runtime_error("invalid teacher policy/op/duplicate");
        ops.insert(op);
    }
    if(!t.eof()||t.bad()||x.teacher.size()!=counts.size()||ops.size()!=3)throw std::runtime_error("teacher coverage or functional diversity");
    return x;
}
void quote(std::string_view s){
    constexpr char hex[]="0123456789abcdef";std::cout<<'"';
    for(unsigned char c:s){
        if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);
        else if(c<0x20)std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
        else std::cout<<static_cast<char>(c);
    }
    std::cout<<'"';
}
void field(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';quote(v);}
void nullable(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';if(v.empty())std::cout<<"null";else quote(v);}
void number(const char* k,std::size_t v){std::cout<<',';quote(k);std::cout<<':'<<v;}
void boolean(const char* k,bool b){std::cout<<',';quote(k);std::cout<<':'<<(b?"true":"false");}
void null_number(const char* k,bool known,unsigned n){std::cout<<',';quote(k);std::cout<<':';if(known)std::cout<<n;else std::cout<<"null";}
void start(const char* kind,const char* strategy,unsigned demand){
    std::cout<<"{\"kind\":";quote(kind);field("strategy",strategy);number("demand",demand);
}
void end(){std::cout<<"}\n"<<std::flush;if(!std::cout)throw std::runtime_error("committed output stream failed");}
void raw_receipt(const Receipt& r){
    std::cout<<",\"receipt\":{\"status\":";quote(r.status);field("operation",r.operation);field("detail",r.detail);
    nullable("before_status",r.before_status);nullable("before_value",r.before_value);nullable("after_status",r.after_status);nullable("after_value",r.after_value);
    nullable("handle",r.handle);nullable("source_id",r.source_id);number("cost",r.cost);boolean("confirmed",r.confirmed);std::cout<<'}';
}
void state(const IndividualSession& s){
    number("remaining",s.curiosity.remaining);number("spent",s.curiosity.spent);number("observation",s.curiosity.observation);
    number("serial",s.curiosity.serial);number("needs",s.curiosity.needs.size());number("bindings",s.bindings.size());
    nullable("pending_id",s.curiosity.pending_id);number("curiosity_bytes",s.curiosity.logical_bytes());number("private_bytes",s.logical_bytes());
    number("experiences",s.experiences.size());number("source_refs",s.belief.inspected().size());
}
void bound(const IndividualSession& s){
    if(s.curiosity.remaining+s.curiosity.spent>4||s.curiosity.spent>4||s.curiosity.needs.size()>8||
       s.curiosity.logical_bytes()>curiosity_limit||s.logical_bytes()>fm17::PRIVATE_LIMIT||
       s.bindings.size()>fm17::MAX_BINDINGS||s.pending||!s.experiences.empty()||s.sequence||s.evidence_order||
       !s.belief.inspected().empty())throw std::runtime_error("bounded passive evaluation violated session/curiosity state");
}
// Independent same-information reference for the simple reserve gate (and
// other baseline thresholds): inspect only prior actor state/current phrase,
// never labels, response policy, future stream, or selected result.
bool direct_request(const IndividualSession& s,const std::string& p,bool known,unsigned policy){
    if(known||policy==0||!s.curiosity.enabled||!s.curiosity.remaining||!s.curiosity.pending_id.empty())return false;
    const auto n=std::find_if(s.curiosity.needs.begin(),s.curiosity.needs.end(),[&](const auto& v){return v.phrase==p;});
    unsigned seen=1;
    if(n!=s.curiosity.needs.end()){
        if(n->state!="unresolved"&&n->state!="expired")return false;
        seen=n->seen+1;
    }else if(s.curiosity.needs.size()>=8)return false;
    if(policy==1)return true;
    if(policy==2)return seen>=2;
    return s.curiosity.remaining>2||seen>=2;
}
struct Sum {
    unsigned demands{},unknown_demands{},queries{},answers{},declines{},correct_dispatch{},functional_success{},functional_unknown{},functional_other{},false_execution{},first_resolved_forms{},first_encounter_lag_sum{},first_answer_lag_sum{};
    std::size_t max_private{},max_curiosity{};
    unsigned remaining{},spent{},known_bindings{},retained_needs{};
};
// Each strategy receives the exact same fixed demand sequence and response
// rules. Unknown demand never retro-executes after an immediate answer.
Sum run(const Inputs& input,unsigned b,const std::string& source_dir){
    auto s=fm17::create_individual("A");const char* name=names[b];
    fm17::start_curiosity_session(s,std::string("eval_")+name);
    if(fm17::curiosity_budget(s,4)!="accepted"||fm17::curiosity_enable(s,true)!="accepted")throw std::runtime_error("cannot initialize fixed curiosity budget");
    bound(s);Sum sum{};sum.max_private=s.logical_bytes();sum.max_curiosity=s.curiosity.logical_bytes();
    std::map<std::string,unsigned> first,answered;std::set<std::string> resolved;
    start("initial",name,0);state(s);end();
    for(unsigned i=1;i<=input.demands.size();++i){
        const auto& phrase=input.demands[i-1];++sum.demands;first.emplace(phrase,i);
        Op learned=Op::STATUS;const bool known=fm17::lookup(s,phrase,learned);
        const auto expected_request=direct_request(s,phrase,known,b);
        const auto remaining_before=s.curiosity.remaining,spent_before=s.curiosity.spent;
        const auto private_before=s.logical_bytes();const auto bindings_before=s.bindings.size();
        const auto d=fm17::encounter(s,phrase,policies[b]);bound(s);
        sum.max_private=std::max(sum.max_private,s.logical_bytes());sum.max_curiosity=std::max(sum.max_curiosity,s.curiosity.logical_bytes());
        const bool request=d.action=="REQUEST_TEACHING";
        if(request!=expected_request)throw std::runtime_error("actual request differs from same-information direct threshold");
        if(known!=(d.action=="EXECUTE_KNOWN"))throw std::runtime_error("known dispatch disagreement");
        if(d.budget_before!=remaining_before||d.budget_after!=s.curiosity.remaining||s.curiosity.spent!=spent_before+unsigned(request)||
           s.curiosity.remaining+unsigned(request)!=remaining_before||s.bindings.size()!=bindings_before)
            throw std::runtime_error("unexpected encounter budget/binding state");
        if(request&&(d.question_id.empty()||s.curiosity.pending_id!=d.question_id||s.curiosity.pending_phrase!=phrase))throw std::runtime_error("invalid active question");
        // Decision before teacher: do not print or reveal an unrequested label.
        start("decision",name,i);field("phrase",phrase);boolean("known_before",known);number("private_before",private_before);
        field("action",d.action);field("reason",d.reason);nullable("question_id",d.question_id);number("seen",d.seen);
        number("budget_before",d.budget_before);number("budget_after_decision",d.budget_after);boolean("direct_request",expected_request);state(s);end();
        const auto& teacher=input.teacher.at(phrase); // evaluator only, after decision commit
        bool response_answer=false,response_decline=false,dispatched=false;Receipt actual{};
        if(request){
            ++sum.queries;
            std::string result;
            if(teacher.response=="answer"){
                result=fm17::respond(s,d.question_id,"answer",teacher.op);
                response_answer=true;++sum.answers;
            }else{
                // No Op label delivered on decline: default enum is outside
                // response semantics and must never become a binding.
                result=fm17::respond(s,d.question_id,"decline");response_decline=true;++sum.declines;
            }
            if(result!="accepted"||!s.curiosity.pending_id.empty()||s.curiosity.spent!=spent_before+1||s.curiosity.remaining!=remaining_before-1)
                throw std::runtime_error("actual teacher response rejected or changed request budget");
            Op now=Op::STATUS;const bool bound_now=fm17::lookup(s,phrase,now);
            if(bound_now!=response_answer||(bound_now&&now!=teacher.op)||s.bindings.size()!=bindings_before+unsigned(response_answer))
                throw std::runtime_error("unexpected actual response binding");
            if(bound_now)answered.emplace(phrase,i);
            bound(s);start("response",name,i);field("phrase",phrase);field("question_id",d.question_id);field("response",teacher.response);field("status",result);
            nullable("revealed_op",response_answer?fm17::op_name(teacher.op):std::string{});boolean("functional_dispatch",false);state(s);end();
        }else if(known){
            // Actual passive function, not a predicted answer or simulated
            // flag. Scope deliberately has no earlier confirmed experience
            // or reason: RECALL/EXPLAIN may correctly return unknown.
            dispatched=true;actual=fm17::execute(s,learned,source_dir,fm17::Commit{});
            if(actual.confirmed||actual.cost||!actual.source_id.empty()||!actual.handle.empty())throw std::runtime_error("passive evaluation unexpectedly acquired/confirmed effect");
        }
        bound(s);
        const bool correct=dispatched&&actual.operation==fm17::op_name(teacher.op);
        const bool false_execution=dispatched&&!correct;
        const bool success=correct&&actual.status=="accepted";
        const bool unknown_result=correct&&actual.status=="unknown";
        const bool other_result=correct&&!success&&!unknown_result;
        const bool first_resolved=correct&&resolved.insert(phrase).second;
        const auto taught=answered.find(phrase);
        if(dispatched&&(taught==answered.end()||taught->second>=i))throw std::runtime_error("dispatch without a previous explicit answer");
        const unsigned since_first=dispatched?i-first.at(phrase):0,since_answer=dispatched?i-taught->second:0;
        sum.unknown_demands+=!known;sum.correct_dispatch+=correct;sum.false_execution+=false_execution;
        sum.functional_success+=success;sum.functional_unknown+=unknown_result;sum.functional_other+=other_result;
        if(first_resolved){++sum.first_resolved_forms;sum.first_encounter_lag_sum+=since_first;sum.first_answer_lag_sum+=since_answer;}
        sum.max_private=std::max(sum.max_private,s.logical_bytes());sum.max_curiosity=std::max(sum.max_curiosity,s.curiosity.logical_bytes());
        start("result",name,i);field("phrase",phrase);field("expected_op_external",fm17::op_name(teacher.op));boolean("known_before",known);
        boolean("unknown_demand",!known);boolean("query",request);boolean("answer",response_answer);boolean("decline",response_decline);
        boolean("dispatched",dispatched);boolean("correct_dispatch",correct);boolean("functional_success",success);boolean("functional_unknown",unknown_result);
        boolean("functional_other",other_result);boolean("false_execution",false_execution);boolean("first_resolved_form",first_resolved);
        null_number("lag_from_first",dispatched,since_first);null_number("lag_from_answer",dispatched,since_answer);
        number("private_before",private_before);if(dispatched)raw_receipt(actual);else std::cout<<",\"receipt\":null";
        state(s);end();
    }
    sum.remaining=s.curiosity.remaining;sum.spent=s.curiosity.spent;sum.known_bindings=static_cast<unsigned>(s.bindings.size());sum.retained_needs=static_cast<unsigned>(s.curiosity.needs.size());
    if(sum.demands!=input.demands.size()||sum.queries!=sum.answers+sum.declines||sum.spent!=sum.queries||sum.remaining+sum.spent!=4||
       sum.known_bindings!=sum.answers||sum.retained_needs>8)throw std::runtime_error("denominator/receipt accounting mismatch");
    return sum;
}
void summary(const char* name,const Sum& s){
    std::cout<<"{\"kind\":\"summary\"";field("strategy",name);number("demands",s.demands);number("unknown_demands",s.unknown_demands);
    number("queries",s.queries);number("answers",s.answers);number("declines",s.declines);number("correct_dispatch",s.correct_dispatch);
    number("functional_success",s.functional_success);number("functional_unknown",s.functional_unknown);number("functional_other",s.functional_other);number("false_execution",s.false_execution);
    number("first_resolved_forms",s.first_resolved_forms);number("first_encounter_lag_sum",s.first_encounter_lag_sum);number("first_answer_lag_sum",s.first_answer_lag_sum);
    number("max_private",s.max_private);number("max_curiosity",s.max_curiosity);number("remaining",s.remaining);number("spent",s.spent);number("known_bindings",s.known_bindings);number("retained_needs",s.retained_needs);end();
}
}
int main(int argc,char** argv){
    if(argc!=4)return 2;
    try{
        const auto x=load(argv[1],argv[2]);
        std::array<Sum,5> results{};
        for(unsigned b=0;b<policies.size();++b)results[b]=run(x,b,argv[3]);
        for(unsigned b=0;b<results.size();++b)summary(names[b],results[b]);
        // External relaxed hindsight bound only, after actual trajectories.
        // Up to four answered forms, each cannot execute before a first
        // demand/query. Ignores request-order/need-cap restrictions and
        // therefore does not imply a feasible policy or actual oracle run.
        std::map<std::string,unsigned> occurrence;
        for(const auto& p:x.demands)++occurrence[p];
        std::vector<unsigned> potential;
        for(const auto& p:occurrence)if(x.teacher.at(p.first).response=="answer")potential.push_back(p.second-1);
        std::sort(potential.begin(),potential.end(),[](unsigned a,unsigned b){return a>b;});
        unsigned upper=0;for(std::size_t j=0;j<std::min<std::size_t>(4,potential.size());++j)upper+=potential[j];
        std::cout<<"{\"kind\":\"external_bound\"";number("relaxed_correct_dispatch_upper_bound",upper);
        number("demand_denominator",x.demands.size());boolean("hindsight_only",true);boolean("candidate_input",false);end();
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
