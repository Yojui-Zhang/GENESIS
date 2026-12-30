// NC12 local revision explanation/disposition over the exact NC11 stream.
// One projected arrival per observe; no future event, invented teacher truth,
// world action, or service send. Prior committed choices are read-only.
#include "revision_actor.hpp"
#include "../i1_continuous_concept/continuous.hpp"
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
using Actor=RevisionActor;
static_assert(sizeof(Actor)<=sizeof(StandingActor)+512,
              "NC12 bounded added revision state");
constexpr std::array<const char*,3> actions{"NOTIFY","SILENT","ABSTAIN"};
constexpr std::array<const char*,4> statuses{"denied","supported","unknown","contradiction"};
constexpr std::array<const char*,5> impacts{"STABLE","CHANGED","UNRESOLVED","CONFLICT","UNAVAILABLE"};
template<class E> unsigned code(E e){return static_cast<unsigned>(e);}
const char* boolean(bool b){return b?"true":"false";}
void text(Word w) {
    constexpr char hex[]="0123456789abcdef";
    std::cout<<'"';
    for(unsigned char c:w) {
        if(c=='"' || c=='\\') std::cout<<'\\'<<char(c);
        else if(c<32) std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
        else std::cout<<char(c);
    }
    std::cout<<'"';
}
template<class T> void optional_enum(const std::optional<T>& e) {
    if(e)std::cout<<code(*e);
    else std::cout<<"null";
}
void header(const char* kind,const Actor* a,bool notify=false) {
    std::cout<<"{\"kind\":\""<<kind<<"\",\"owner\":"<<(a?a->memory().owner():0)
             <<",\"terminal\":"<<boolean(a && a->memory().closed())
             <<",\"notify\":"<<boolean(notify);
}
void end(){std::cout<<"}\n";}
void error(const Actor* a,const char* why) {
    header("error",a);
    std::cout<<",\"status\":\"rejected\",\"reason\":";
    text(why);
    end();
}
int fail(const char* why){std::cerr<<"NC12_INVALID: "<<why<<'\n';return 1;}
bool within(long long x,long long lo,long long hi){return x>=lo && x<=hi;}
bool parse_event(const char* line,OwnerId& owner,OwnEvent& e) {
    std::array<long long,14>x{};
    std::istringstream in(line);
    for(auto& v:x) if(!(in>>v))return false;
    in>>std::ws;
    if(!in.eof())return false;
    if(!within(x[0],1,3)||!within(x[1],0,std::numeric_limits<Tick>::max())||
       !within(x[2],0,std::numeric_limits<Tick>::max())||!within(x[3],0,6)||
       !within(x[4],-1,4)||!within(x[5],-1,8)||!within(x[6],0,6)||
       !within(x[7],0,4)||!within(x[8],0,8)||!within(x[9],2,3)||
       !within(x[10],0,3)||!within(x[11],0,6)||!within(x[12],0,2)||!within(x[13],0,1))return false;
    owner=static_cast<OwnerId>(x[0]);
    e.source_tick=static_cast<Tick>(x[1]);
    e.receipt_tick=static_cast<Tick>(x[2]);
    e.actual=static_cast<Action>(x[3]);
    if(x[4]>=0)e.confirmed_direction=static_cast<Direction>(x[4]);
    if(x[5]>=0)e.confirmed_reason=static_cast<Reason>(x[5]);
    e.intent={static_cast<Action>(x[6]),static_cast<Direction>(x[7]),static_cast<Reason>(x[8])};
    e.outcome=static_cast<RecallOutcome>(x[9]);
    e.maintenance=static_cast<Maintenance>(x[10]);
    e.grant=static_cast<Grant>(x[11]);
    e.continuation=static_cast<Continuation>(x[12]);
    e.alive=x[13]!=0;
    return true;
}
bool number(Word w,std::uint32_t& v) {
    if(w.empty())return false;
    v=0;
    for(char c:w) {
        if(c<'0'||c>'9')return false;
        const auto d=unsigned(c-'0');
        if(v>(std::numeric_limits<std::uint32_t>::max()-d)/10)return false;
        v=v*10+d;
    }
    return true;
}
bool label(Word w,bool& v) {
    if(w=="yes"){v=true;return true;}
    if(w=="no"){v=false;return true;}
    return false;
}
void event_fields(const OwnEvent& e) {
    std::cout<<",\"source_tick\":"<<e.source_tick<<",\"receipt_tick\":"<<e.receipt_tick<<",\"actual\":"<<code(e.actual)
             <<",\"confirmed_direction\":";
    optional_enum(e.confirmed_direction);
    std::cout<<",\"confirmed_reason\":";
    optional_enum(e.confirmed_reason);
    std::cout<<",\"intent\":["<<code(e.intent.action)<<','<<code(e.intent.direction)<<','<<code(e.intent.reason)
             <<"],\"outcome\":"<<code(e.outcome)<<",\"maintenance\":"<<code(e.maintenance)
             <<",\"grant\":"<<code(e.grant)<<",\"continuation\":"<<code(e.continuation)<<",\"alive\":"<<boolean(e.alive);
}
void choice(const FunctionalChoice& c) {
    // Copy from committed native decision, not a new concept query.
    std::cout<<"{\"owner\":"<<c.owner<<",\"source_tick\":"<<c.source_tick<<",\"word\":";
    text(c.token());
    std::cout<<",\"action\":\""<<actions[code(c.action)]<<"\",\"concept_status\":\""<<statuses[code(c.concept_status)]
             <<"\",\"candidate_count\":"<<c.candidate_count<<",\"effective_marks\":"<<c.effective_marks
             <<",\"was_emitted\":"<<boolean(c.emitted)<<'}';
}
void state_fields(const Actor& a) {
    std::cout<<",\"active\":"<<boolean(a.active())<<",\"word\":";
    if(a.active())text(a.token());
    else std::cout<<"null";
    std::cout<<",\"retained\":"<<a.memory().size()<<",\"captured_complete\":"<<boolean(!a.memory().evicted());
    std::cout<<",\"tracked\":"<<boolean(a.tracked())<<",\"pending\":"<<boolean(a.pending())
             <<",\"resolved_current\":"<<boolean(a.resolved_current())<<",\"tracked_id\":";
    if(a.tracked())std::cout<<a.tracked_id();
    else std::cout<<"null";
    std::cout<<",\"tracked_word\":";
    if(a.tracked())text(a.tracked_token());
    else std::cout<<"null";
}
void sizes() {
    std::cout<<",\"actor_bytes\":"<<sizeof(Actor)<<",\"base_bytes\":"<<sizeof(StandingActor)
             <<",\"added_bytes\":"<<(sizeof(Actor)>sizeof(StandingActor)?sizeof(Actor)-sizeof(StandingActor):0);
}
void label_or_null(const std::optional<bool>& v) {
    if(v)std::cout<<boolean(*v);
    else std::cout<<"null";
}
void impact(const RevisionImpact& v) {
    // Counterfactual dependence on exactly one archived correction; neither
    // branch establishes teacher truth nor retroactively changes a decision.
    std::cout<<"{\"status\":\""<<impacts[code(v.status)]
             <<"\",\"owner\":"<<v.owner<<",\"tick\":"<<v.tick
             <<",\"mark_id\":"<<v.mark_id<<",\"source_tick\":"<<v.source_tick
             <<",\"old_status\":\""<<statuses[code(v.old_status)]
             <<"\",\"new_status\":\""<<statuses[code(v.new_status)]
             <<"\",\"old_action\":\""<<actions[code(v.old_action)]
             <<"\",\"new_action\":\""<<actions[code(v.new_action)]
             <<"\",\"old_candidates\":"<<v.old_candidates<<",\"new_candidates\":"<<v.new_candidates
             <<",\"effective_marks\":"<<v.effective_marks<<",\"evaluations\":"<<v.evaluations
             <<",\"original_label\":";
    label_or_null(v.original_label);
    std::cout<<",\"current_label\":";
    label_or_null(v.current_label);
    std::cout<<",\"sensitive\":"<<boolean(v.status==ImpactStatus::changed)
             <<",\"truth_established\":false}";
}
void review(const Actor& a) {
    header("review",&a);
    std::cout<<",\"status\":\""<<(a.review()?"available":"unavailable")<<"\",\"impact\":";
    if(a.review())impact(*a.review());
    else std::cout<<"null";
    state_fields(a);
    end();
}
void resolve(Actor& a,bool current) {
    const bool ok=current?a.resolve_current():a.resolve_defer();
    header("resolve",&a);
    std::cout<<",\"disposition\":\""<<(current?"current":"defer")
             <<"\",\"status\":\""<<(ok?"accepted":"rejected")
             <<"\",\"independent_evidence\":false,\"truth_established\":false";
    state_fields(a);
    end();
}
void last_fields(const Actor& a) {
    std::cout<<",\"last_choice\":";
    if(a.last_choice())choice(*a.last_choice());
    else std::cout<<"null";
}
bool observe(Actor& a,OwnerId id,const OwnEvent& e) {
    const auto r=a.next(id,e);
    const bool notified=r.accepted && r.eligible && r.action==FunctionalAction::notify;
    // An inconsistent notification flag is an engineering failure, not
    // a second notification or a fabricated successful decision.
    if(r.emitted!=notified || (r.eligible && (!r.accepted || r.owner!=id || r.source_tick!=e.source_tick)))
        return false;
    header("observe",&a,notified);
    event_fields(e);
    std::cout<<",\"status\":\""<<(r.accepted?"accepted":"rejected")<<"\",\"eligible\":"<<boolean(r.eligible)
             <<",\"choice\":";
    if(r.eligible)choice(r);
    else std::cout<<"null";
    state_fields(a);
    end();
    return r.accepted;
}
void teach(Actor& a,Word w,Tick t,bool v) {
    const auto id=a.teach(w,t,v);
    header("teach",&a);
    std::cout<<",\"term\":";text(w);
    std::cout<<",\"source_tick\":"<<t<<",\"label\":"<<boolean(v)
             <<",\"status\":\""<<(id?"accepted":"rejected")<<"\",\"mark_id\":";
    if(id)std::cout<<*id;
    else {
        std::cout<<"null,\"reason\":";
        text(a.memory().closed()?"terminal":!concept_detail::retained(a.memory(),t)?"event_not_retained":"not_admitted");
    }
    state_fields(a);
    end();
}
void watch(Actor& a,Word w) {
    const bool ok=a.watch(w);
    header("watch",&a);
    std::cout<<",\"term\":";text(w);
    std::cout<<",\"status\":\""<<(ok?"accepted":"rejected")<<"\"";
    if(!ok){std::cout<<",\"reason\":";text(a.memory().closed()?"terminal":"unknown_or_invalid_term");}
    state_fields(a);
    end();
}
void correction(Actor& a,std::uint32_t id,bool v) {
    const bool ok=a.correct(id,v);
    header("correct",&a);
    std::cout<<",\"mark_id\":"<<id<<",\"label\":"<<boolean(v)
             <<",\"status\":\""<<(ok?"accepted":"rejected")<<"\"";
    state_fields(a);
    end();
}
void status(const Actor& a,bool why) {
    header(why?"why":"status",&a);
    state_fields(a);
    last_fields(a);
    if(!why)sizes();
    end();
}
void cancel(Actor& a) {
    const bool ok=a.cancel();
    header("cancel",&a);
    std::cout<<",\"status\":\""<<(ok?"accepted":"rejected")<<"\"";
    state_fields(a);
    end();
}
} // namespace
int main(int argc,char** argv) {
    if(argc!=2)return fail("expected events.tsv");
    std::ifstream stream(argv[1]);
    if(!stream)return fail("event input");
    Actor a(1),b(2),c(3);
    const std::array<Actor*,3> people{&a,&b,&c};
    Actor* selected=nullptr;
    std::array<unsigned,3> counts{};
    unsigned seen=0;
    Tick last=0;
    char line[256];
    while(true) {
        if(!std::cin.getline(line,sizeof line)) {
            if(std::cin.bad())return fail("command input");
            if(std::cin.eof()&&std::cin.gcount()==0)break;
            std::cin.clear();
            std::cin.ignore(std::numeric_limits<std::streamsize>::max(),'\n');
            error(selected,"line_too_long");
            continue;
        }
        const auto bytes=std::cin.gcount()-(std::cin.eof()?0:1);
        if(bytes<0||std::memchr(line,0,static_cast<std::size_t>(bytes))) {
            error(selected,"invalid_command_bytes");
            continue;
        }
        std::istringstream input(line);
        std::array<std::string,5> args{};
        std::size_t n=0;
        while(n<args.size()&&input>>args[n])++n;
        if(!n)continue;
        if(n==args.size()){error(selected,"command_syntax");continue;}
        const Word cmd=args[0];
        if(cmd=="quit"&&n==1) {
            header("quit",selected);
            std::cout<<",\"arrivals\":"<<seen;
            end();
            break;
        }
        if(cmd=="select"&&n==2&&args[1].size()==1&&args[1][0]>='A'&&args[1][0]<='C') {
            selected=people[std::size_t(args[1][0]-'A')];
            header("select",selected);
            std::cout<<",\"status\":\"accepted\"";
            state_fields(*selected);
            sizes();
            end();
            continue;
        }
        if(cmd=="observe"&&n==1) {
            char row[256];
            if(!stream.getline(row,sizeof row)) {
                if(!stream.eof()||stream.bad()||stream.gcount()!=0||seen!=41||counts!=std::array<unsigned,3>{16,12,13})
                    return fail("event denominator");
                header("observe",nullptr);
                std::cout<<",\"status\":\"end_of_stream\",\"arrivals\":"<<seen<<",\"choice\":null";
                end();
                continue;
            }
            const auto bsize=stream.gcount()-(stream.eof()?0:1);
            OwnerId id=0;
            OwnEvent e{};
            if(bsize<0||std::memchr(row,0,static_cast<std::size_t>(bsize))||seen>=41||
               !parse_event(row,id,e)||(seen&&e.receipt_tick<last))return fail("event input");
            ++seen;
            ++counts[id-1];
            last=e.receipt_tick;
            if(!observe(*people[id-1],id,e))return fail("arrival rejected or inconsistent choice");
            continue;
        }
        if(!selected){error(selected,"select_owner_first");continue;}
        auto& p=*selected;
        std::uint32_t id=0;
        bool v=false;
        if(cmd=="status"&&n==1){status(p,false);continue;}
        if(cmd=="why"&&n==1){status(p,true);continue;}
        if(cmd=="review"&&n==1){review(p);continue;}
        if(cmd=="resolve"&&n==2&&(args[1]=="current"||args[1]=="defer")) {
            resolve(p,args[1]=="current");
            continue;
        }
        if(cmd=="cancel"&&n==1){cancel(p);continue;}
        if(cmd=="correct"&&n==3&&number(args[1],id)&&label(args[2],v)){correction(p,id,v);continue;}
        if((cmd=="teach"||cmd=="watch")&&n>=2) {
            const Word w=args[1];
            if(!concept_detail::valid_token(w)){error(selected,"invalid_token");continue;}
            if(cmd=="teach"&&n==4&&number(args[2],id)&&label(args[3],v)){teach(p,w,id,v);continue;}
            if(cmd=="watch"&&n==2){watch(p,w);continue;}
        }
        error(selected,"command_syntax");
    }
    return std::cout?0:fail("output error");
}
