// NC10 native goal consumer: fixed local captured scope, one teacher inquiry,
// no world action, target labels, future arrivals or archive lookup.
#include "../i1_continuous_concept/continuous.hpp"
#include "goal.hpp"
#include "goal_inquiry.hpp"
#include <array>
#include <cstring>
#include <fstream>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <string>
#include <string_view>

namespace {
using namespace genesis_nc;
using Word=std::string_view;
constexpr std::array<const char*,5> goal_names{"found","partial","no_match","unknown","contradiction"};
constexpr std::array<const char*,4> concept_names{"denied","supported","unknown","contradiction"};
template<class E> unsigned code(E e){return static_cast<unsigned>(e);}
const char* boolean(bool b){return b?"true":"false";}
void text(Word w){
    constexpr char hex[]="0123456789abcdef";std::cout<<'"';
    for(unsigned char c:w) {
        if(c=='"' || c=='\\')std::cout<<'\\'<<char(c);
        else if(c<32)std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
        else std::cout<<char(c);
    }
    std::cout<<'"';
}
template<class T> void optional_number(const std::optional<T>& v){if(v)std::cout<<*v;else std::cout<<"null";}
template<class T> void optional_enum(const std::optional<T>& v){if(v)std::cout<<code(*v);else std::cout<<"null";}
struct Pending {std::uint32_t id{};Tick tick{};const char* expired{};};
struct GoalState {
    std::optional<GoalScope> scope{};
    bool spent{};
    std::optional<Pending> pending{};
    void expire(const char* why) noexcept {if(pending && !pending->expired)pending->expired=why;}
    void clear() noexcept {scope.reset();pending.reset();spent=false;}
};
static_assert(sizeof(GoalState)<=2048,"NC10 added persistent per owner goal bound");
struct Person {
    Continuous<16> learner;
    GoalState goal;
    explicit Person(OwnerId id):learner(id){}
};
void header(const char* kind,const Person* p){
    std::cout<<"{\"kind\":\""<<kind<<"\",\"owner\":"<<(p?p->learner.memory().owner():0)
             <<",\"terminal\":"<<boolean(p && p->learner.memory().closed());
}
void end(){std::cout<<"}\n";}
void error(const Person* p,const char* reason){
    header("error",p);std::cout<<",\"status\":\"rejected\",\"reason\":";text(reason);end();
}
int fail(const char* why){std::cerr<<"NC10_INVALID: "<<why<<'\n';return 1;}
bool within(long long x,long long lo,long long hi){return x>=lo && x<=hi;}
bool parse_event(const char* line,OwnerId& owner,OwnEvent& e){
    std::array<long long,14>x{};std::istringstream in(line);
    for(auto& v:x)if(!(in>>v))return false;
    in>>std::ws;if(!in.eof())return false;
    if(!within(x[0],1,3)||!within(x[1],0,std::numeric_limits<Tick>::max())||
       !within(x[2],0,std::numeric_limits<Tick>::max())||!within(x[3],0,6)||
       !within(x[4],-1,4)||!within(x[5],-1,8)||!within(x[6],0,6)||
       !within(x[7],0,4)||!within(x[8],0,8)||!within(x[9],2,3)||
       !within(x[10],0,3)||!within(x[11],0,6)||!within(x[12],0,2)||!within(x[13],0,1))return false;
    owner=static_cast<OwnerId>(x[0]);e.source_tick=static_cast<Tick>(x[1]);e.receipt_tick=static_cast<Tick>(x[2]);
    e.actual=static_cast<Action>(x[3]);if(x[4]>=0)e.confirmed_direction=static_cast<Direction>(x[4]);
    if(x[5]>=0)e.confirmed_reason=static_cast<Reason>(x[5]);
    e.intent={static_cast<Action>(x[6]),static_cast<Direction>(x[7]),static_cast<Reason>(x[8])};
    e.outcome=static_cast<RecallOutcome>(x[9]);e.maintenance=static_cast<Maintenance>(x[10]);
    e.grant=static_cast<Grant>(x[11]);e.continuation=static_cast<Continuation>(x[12]);e.alive=x[13]!=0;
    return true;
}
bool number(Word w,std::uint32_t& v){
    if(w.empty())return false;
    v=0;
    for(char c:w){if(c<'0'||c>'9')return false;const auto d=unsigned(c-'0');
        if(v>(std::numeric_limits<std::uint32_t>::max()-d)/10)return false;
        v=v*10+d;
    }
    return true;
}
bool label(Word w,bool& value){if(w=="yes"){value=true;return true;}if(w=="no"){value=false;return true;}return false;}
bool ticks(Word w,std::array<Tick,16>& out,std::size_t& count){
    count=0;if(w.empty())return false;
    while(true){
        const auto comma=w.find(',');const auto sub=w.substr(0,comma);Tick t{};
        if(count>=out.size()||!number(sub,t))return false;
        out[count++]=t;if(comma==Word::npos)return true;w.remove_prefix(comma+1);
    }
}
void list(const std::array<Tick,16>& a,std::size_t n){std::cout<<'[';for(std::size_t i=0;i<n;++i){if(i)std::cout<<',';std::cout<<a[i];}std::cout<<']';}
bool task(const Person& p,Tick tick){return p.goal.scope && goal_detail::contains(p.goal.scope->tasks,p.goal.scope->task_count,tick);}
void event_fields(const OwnEvent& e){
    std::cout<<",\"source_tick\":"<<e.source_tick<<",\"receipt_tick\":"<<e.receipt_tick<<",\"actual\":"<<code(e.actual)
             <<",\"confirmed_direction\":";optional_enum(e.confirmed_direction);
    std::cout<<",\"confirmed_reason\":";optional_enum(e.confirmed_reason);
    std::cout<<",\"intent\":["<<code(e.intent.action)<<','<<code(e.intent.direction)<<','<<code(e.intent.reason)
             <<"],\"outcome\":"<<code(e.outcome)<<",\"maintenance\":"<<code(e.maintenance)<<",\"grant\":"<<code(e.grant)
             <<",\"continuation\":"<<code(e.continuation)<<",\"alive\":"<<boolean(e.alive);
}
void pending_fields(const Person& p){
    std::cout<<",\"query_spent\":"<<boolean(p.goal.spent)<<",\"pending_id\":";
    if(p.goal.pending)std::cout<<p.goal.pending->id;else std::cout<<"null";
    std::cout<<",\"pending_state\":\""<<(!p.goal.pending?"none":p.goal.pending->expired?"expired":"active")<<"\",\"expiry_reason\":";
    if(p.goal.pending&&p.goal.pending->expired)text(p.goal.pending->expired);else std::cout<<"null";
}
GoalResult result(const Person& p) {
    if(!p.goal.scope)return {};
    return goal_latest(p.learner.book(),p.learner.memory(),p.goal.scope->token(),*p.goal.scope);
}
void goal_fields(const Person& p){
    std::cout<<",\"goal_active\":"<<boolean(p.goal.scope.has_value());
    if(p.goal.scope){
        const auto& s=*p.goal.scope;const auto r=result(p);
        std::cout<<",\"word\":";text(s.token());
        std::cout<<",\"horizon\":"<<s.horizon<<",\"fixed_task_ticks\":";list(s.tasks,s.task_count);
        std::cout<<",\"teacher_ticks\":";list(s.teaching,s.teaching_count);
        std::cout<<",\"goal_status\":\""<<goal_names[code(r.status)]<<"\",\"answer_tick\":";
        optional_number(r.selected);
        std::cout<<",\"support\":"<<r.support<<",\"deny\":"<<r.deny<<",\"unknown\":"<<r.unknown
                 <<",\"candidate_count\":"<<r.candidate_count<<",\"scope_complete\":"<<boolean(r.scope_complete)
                 <<",\"scope_valid\":"<<boolean(r.valid);
    }
    pending_fields(p);
}
void goal_header(const Person& p,Word op,const char* status,const char* why=nullptr){
    header("goal",&p);std::cout<<",\"op\":";text(op);std::cout<<",\"command_status\":";text(status);
    if(why){std::cout<<",\"reason\":";text(why);}
}
void goal_latest_command(Person& p,Word w,const std::array<Tick,16>& teach,std::size_t n){
    const char* why=p.goal.scope?"goal_exists":p.learner.memory().closed()?"terminal":nullptr;
    if(!why){
        const auto s=make_scope(p.learner.book(),p.learner.memory(),w,teach,n);
        if(s){p.goal.scope=s;p.goal.spent=false;p.goal.pending.reset();}
        else why="scope_not_admitted";
    }
    goal_header(p,"latest",why?"rejected":"accepted",why);goal_fields(p);end();
}
void goal_clarify_command(Person& p,std::uint32_t& next_query){
    const char* why=!p.goal.scope?"no_active_goal":p.learner.memory().closed()?"terminal":
                    p.goal.spent?"query_budget_spent":!next_query?"query_id_exhausted":nullptr;
    GoalInquiry q{};
    if(!why){
        q=goal_clarify(p.learner.book(),p.learner.memory(),p.goal.scope->token(),*p.goal.scope);
        if(q.useful && q.source_tick){p.goal.pending=Pending{next_query++,*q.source_tick,nullptr};p.goal.spent=true;}
    }
    goal_header(p,"clarify",why?"rejected":q.useful&&q.source_tick?"query":"no_useful_query",why);
    std::cout<<",\"useful\":"<<boolean(q.useful&&q.source_tick)<<",\"query_id\":";
    if(q.useful&&q.source_tick)std::cout<<p.goal.pending->id;else std::cout<<"null";
    std::cout<<",\"source_tick\":";optional_number(q.source_tick);
    std::cout<<",\"current_candidates\":"<<q.current_candidates<<",\"yes_candidates\":"<<q.yes_candidates
             <<",\"no_candidates\":"<<q.no_candidates<<",\"worst_candidates\":"<<q.worst_candidates
             <<",\"current_answers\":"<<q.current_answers<<",\"yes_answers\":"<<q.yes_answers
             <<",\"no_answers\":"<<q.no_answers<<",\"worst_answers\":"<<q.worst_answers
             <<",\"scored_candidates\":"<<q.scored_candidates;
    goal_fields(p);end();
}
void goal_read(Person& p,Word op){
    if(!p.goal.scope){goal_header(p,op,"rejected","no_active_goal");goal_fields(p);end();return;}
    goal_header(p,op,"accepted");goal_fields(p);
    if(op=="explain"){
        const auto& s=*p.goal.scope;
        std::cout<<",\"task_evidence\":[";
        for(std::size_t i=0;i<s.task_count;++i){
            if(i)std::cout<<',';
            const auto t=s.tasks[i];
            const auto e=concept_detail::retained(p.learner.memory(),t);
            std::cout<<"{\"source_tick\":"<<t<<",\"retained\":"<<boolean(e!=nullptr)
                     <<",\"concept_status\":\""<<concept_names[code(p.learner.book().ask(p.learner.memory(),s.token(),t))]<<"\"}";
        }
        std::cout<<']';
    }
    end();
}
void goal_cancel(Person& p){
    const bool had=p.goal.scope.has_value();p.goal.clear();
    goal_header(p,"cancel",had?"accepted":"rejected",had?nullptr:"no_active_goal");goal_fields(p);end();
}
void response(Person& p,std::uint32_t id,bool label){
    header("answer",&p);std::cout<<",\"query_id\":"<<id<<",\"label\":"<<boolean(label);
    if(!p.goal.scope||!p.goal.pending||p.goal.pending->id!=id){
        std::cout<<",\"status\":\"rejected\",\"reason\":\"no_matching_pending\"";goal_fields(p);end();return;
    }
    const Pending prior=*p.goal.pending;const auto& s=*p.goal.scope;
    const char* why=prior.expired;
    if(!why){
        if(p.learner.memory().closed())why="terminal";
        else if(!goal_detail::contains(s.teaching,s.teaching_count,prior.tick)||task(p,prior.tick))why="not_allowed_teacher";
        else if(!concept_detail::retained(p.learner.memory(),prior.tick))why="event_not_retained";
        else if(goal_detail::marked(p.learner.book(),s.token(),prior.tick))why="already_marked";
        else if(const auto* w=p.learner.book().find(s.token());!w||w->mark_count>=mark_limit)why="mark_capacity_or_missing";
        else if(!result(p).valid)why="scope_stale";
    }
    const auto mark=why?std::optional<std::uint32_t>{}:p.learner.teach(s.token(),prior.tick,label);
    p.goal.pending.reset(); // budget remains spent even if answer expired or refused
    std::cout<<",\"source_tick\":"<<prior.tick<<",\"status\":\""<<(mark?"accepted":why?"expired":"rejected")<<"\",\"mark_id\":";
    optional_number(mark);
    if(!mark){std::cout<<",\"reason\":";text(why?why:"not_admitted");}
    goal_fields(p);end();
}
void teacher(Person& p,Word w,Tick t,bool v){
    const char* why=task(p,t)?"fixed_task_teaching_forbidden":p.learner.memory().closed()?"terminal":
                    !concept_detail::retained(p.learner.memory(),t)?"event_not_retained":nullptr;
    const auto id=why?std::optional<std::uint32_t>{}:p.learner.teach(w,t,v);
    if(id)p.goal.expire("teaching_changed");
    header("teach",&p);std::cout<<",\"word\":";text(w);std::cout<<",\"source_tick\":"<<t<<",\"label\":"<<boolean(v)
        <<",\"status\":\""<<(id?"accepted":"rejected")<<"\",\"mark_id\":";optional_number(id);
    if(!id){std::cout<<",\"reason\":";text(why?why:"not_admitted");}
    goal_fields(p);end();
}
void correction(Person& p,std::uint32_t id,bool v){
    std::optional<Tick> source;
    const auto& b=p.learner.book();
    for(std::size_t i=0;i<b.size();++i)for(std::size_t j=0;j<b.at(i).mark_count;++j)
        if(b.at(i).marks[j].id==id)source=b.at(i).marks[j].source_tick;
    const bool blocked=source&&task(p,*source);
    const bool ok=!blocked&&p.learner.correct(id,v);
    if(ok)p.goal.expire("correction_changed");
    header("correct",&p);std::cout<<",\"mark_id\":"<<id<<",\"label\":"<<boolean(v)
             <<",\"status\":\""<<(ok?"accepted":"rejected")<<"\"";
    if(!ok){std::cout<<",\"reason\":";text(blocked?"fixed_task_teaching_forbidden":"not_admitted");}
    goal_fields(p);end();
}
void memories(const Person& p,bool budget){
    const auto& m=p.learner.memory();
    header("memory",&p);std::cout<<",\"view\":\""<<(budget?"budget":"retained")<<"\",\"retained\":"<<m.size()
             <<",\"captured_complete\":"<<boolean(!m.evicted())<<",\"session_bytes\":"<<sizeof(Person)
             <<",\"learner_bytes\":"<<sizeof(Continuous<16>)<<",\"goal_bytes\":"<<sizeof(GoalState);
    if(!budget){
        std::cout<<",\"events\":[";
        for(std::size_t i=0;i<m.size();++i){if(i)std::cout<<',';std::cout<<"{\"kind\":\"own\"";event_fields(m.at(i));std::cout<<'}';}
        std::cout<<']';
    }
    goal_fields(p);end();
}
bool arrived(Person& p,OwnerId id,const OwnEvent& e){
    const auto r=p.learner.next(id,e);
    if(r.accepted)p.goal.expire(p.learner.memory().closed()?"terminal":"arrival_changed");
    header("next",&p);event_fields(e);std::cout<<",\"status\":\""<<(r.accepted?"accepted":"rejected")
        <<"\",\"watched\":"<<boolean(r.watched)<<",\"pre_label_status\":\""<<concept_names[code(r.status)]
        <<"\",\"pre_label_candidate_count\":"<<r.candidate_count<<",\"retained\":"<<p.learner.memory().size();
    goal_fields(p);end();return r.accepted;
}
} // namespace
int main(int argc,char** argv){
    if(argc!=2)return fail("expected events.tsv");
    std::ifstream stream(argv[1]);if(!stream)return fail("event input");
    Person a(1),b(2),c(3);const std::array<Person*,3> people{&a,&b,&c};
    Person* p=nullptr;std::array<unsigned,3> counts{};unsigned seen=0;Tick last=0;std::uint32_t next_query=1;
    char line[256];
    while(true){
        if(!std::cin.getline(line,sizeof line)){
            if(std::cin.bad())return fail("command input");
            if(std::cin.eof()&&std::cin.gcount()==0)break;
            std::cin.clear();std::cin.ignore(std::numeric_limits<std::streamsize>::max(),'\n');error(p,"line_too_long");continue;
        }
        const auto bytes=std::cin.gcount()-(std::cin.eof()?0:1);
        if(bytes<0||std::memchr(line,0,static_cast<std::size_t>(bytes))){error(p,"invalid_command_bytes");continue;}
        std::istringstream input(line);std::array<std::string,5> args{};std::size_t n=0;
        while(n<args.size()&&input>>args[n])++n;
        if(!n)continue;
        if(n==args.size()){error(p,"command_syntax");continue;}
        const Word cmd=args[0];
        if(cmd=="quit"&&n==1){header("quit",p);std::cout<<",\"arrivals\":"<<seen;end();break;}
        if(cmd=="select"&&n==2&&args[1].size()==1&&args[1][0]>='A'&&args[1][0]<='C'){
            p=people[std::size_t(args[1][0]-'A')];header("select",p);std::cout<<",\"status\":\"accepted\",\"session_bytes\":"
                <<sizeof(Person)<<",\"learner_bytes\":"<<sizeof(Continuous<16>)<<",\"goal_bytes\":"<<sizeof(GoalState);goal_fields(*p);end();continue;
        }
        if(cmd=="next"&&n==1){
            char row[256];
            if(!stream.getline(row,sizeof row)){
                if(!stream.eof()||stream.bad()||stream.gcount()!=0||seen!=41||counts!=std::array<unsigned,3>{16,12,13})return fail("event denominator");
                header("next",nullptr);std::cout<<",\"status\":\"end_of_stream\",\"arrivals\":"<<seen;end();continue;
            }
            const auto bsize=stream.gcount()-(stream.eof()?0:1);OwnerId id=0;OwnEvent e{};
            if(bsize<0||std::memchr(row,0,static_cast<std::size_t>(bsize))||seen>=41||!parse_event(row,id,e)||(seen&&e.receipt_tick<last))return fail("event input");
            ++seen;++counts[id-1];last=e.receipt_tick;
            if(!arrived(*people[id-1],id,e))return fail("arrival rejected");
            continue;
        }
        if(!p){error(p,"select_owner_first");continue;}
        std::uint32_t id=0;bool v=false;
        if(cmd=="memory"&&(n==1||(n==2&&args[1]=="budget"))){memories(*p,n==2);continue;}
        if(cmd=="memories"&&n==1){memories(*p,false);continue;}
        if(cmd=="answer"&&n==3&&number(args[1],id)&&label(args[2],v)){response(*p,id,v);continue;}
        if(cmd=="correct"&&n==3&&number(args[1],id)&&label(args[2],v)){correction(*p,id,v);continue;}
        if((cmd=="teach"||cmd=="watch")&&n>=2){
            const Word w=args[1];
            if(!concept_detail::valid_token(w)){error(p,"invalid_token");continue;}
            if(cmd=="teach"&&n==4&&number(args[2],id)&&label(args[3],v)){teacher(*p,w,id,v);continue;}
            if(cmd=="watch"&&n==2){const bool ok=p->learner.watch(w);header("watch",p);std::cout<<",\"word\":";text(w);std::cout<<",\"status\":\""<<(ok?"accepted":"rejected")<<"\"";goal_fields(*p);end();continue;}
        }
        if(cmd=="goal"&&n>=2){
            const Word op=args[1];
            if(op=="latest"&&(n==3||n==4)){
                const Word w=args[2];std::array<Tick,16> t{};std::size_t c=0;
                if(!concept_detail::valid_token(w)||(n==4&&!ticks(args[3],t,c))){error(p,"goal_scope_syntax");continue;}
                goal_latest_command(*p,w,t,c);continue;
            }
            if(op=="clarify"&&n==2){goal_clarify_command(*p,next_query);continue;}
            if((op=="status"||op=="resolve"||op=="explain")&&n==2){goal_read(*p,op);continue;}
            if(op=="cancel"&&n==2){goal_cancel(*p);continue;}
        }
        error(p,"command_syntax");
    }
    return std::cout?0:fail("output error");
}
