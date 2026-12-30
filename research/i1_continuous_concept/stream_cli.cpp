// Ordered external router; no future arrivals, labels, or raw archive lookup
// enter the learner. On every successful next, classification precedes teaching.
#include "continuous.hpp"
#include "semantic.hpp"
#include "../i1_selective_memory/selective_actor.hpp"
#include <type_traits>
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
constexpr std::array<const char*,4> statuses{"denied","supported","unknown","contradiction"};
constexpr std::array<const char*,11> features{"actual_action","confirmed_direction","outcome",
    "grant","maintenance","continuation","intent_action","intent_direction","intent_reason",
    "direction_known","reason_known"};
const char* boolean(bool v){return v?"true":"false";}
template<class E> unsigned code(E e){return static_cast<unsigned>(e);}
const char* name(ConceptStatus s){return statuses[code(s)];}
void text(Word s) {
    constexpr char hex[]="0123456789abcdef";
    std::cout<<'"';
    for(unsigned char c:s) {
        if(c=='"' || c=='\\')std::cout<<'\\'<<char(c);
        else if(c<32)std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
        else std::cout<<char(c);
    }
    std::cout<<'"';
}
template<class E> void optional_enum(const std::optional<E>& e){if(e)std::cout<<code(*e);else std::cout<<"null";}
struct Token {
    std::array<char,word_limit> bytes{};
    std::size_t len{};
    Word get() const noexcept{return{bytes.data(),len};}
    void set(Word w) noexcept {len=w.size();for(std::size_t i=0;i<len;++i)bytes[i]=w[i];}
};
struct Pending {std::uint32_t id{};Tick tick{};Token word{};};
struct R4Tag {};
template<class Book> struct ActorFor { using type=Continuous<4,Book>; };
template<> struct ActorFor<R4Tag> { using type=SelectiveActor<>; };
template<class Book> struct Session {
    typename ActorFor<Book>::type learner;
    Token watched;
    std::optional<Pending> pending;
    explicit Session(OwnerId id):learner(id){}
};
template<class B> void header(const char* kind,const char* mode,const Session<B>* p) {
    std::cout<<"{\"kind\":\""<<kind<<"\",\"mode\":\""<<mode<<"\",\"owner\":"
             <<(p?p->learner.memory().owner():0)<<",\"terminal\":"
             <<boolean(p && p->learner.memory().closed());
}
void end(){std::cout<<"}\n";}
template<class B> void error(const char* mode,const char* reason,const Session<B>* p) {
    header("error",mode,p);std::cout<<",\"status\":\"rejected\",\"reason\":";text(reason);end();
}
int fail(const char* reason){std::cerr<<"NC08_INVALID: "<<reason<<'\n';return 1;}
bool within(long long x,long long lo,long long hi){return x>=lo && x<=hi;}
bool parse_event(const char* line,OwnerId& owner,OwnEvent& e) {
    std::array<long long,14> x{};
    std::istringstream in(line);
    for(auto& v:x)if(!(in>>v))return false;
    in>>std::ws;if(!in.eof())return false;
    if(!within(x[0],1,3) || !within(x[1],0,std::numeric_limits<Tick>::max()) ||
       !within(x[2],0,std::numeric_limits<Tick>::max()) ||
       !within(x[3],0,6) || !within(x[4],-1,4) || !within(x[5],-1,8) ||
       !within(x[6],0,6) || !within(x[7],0,4) || !within(x[8],0,8) ||
       !within(x[9],2,3) || !within(x[10],0,3) || !within(x[11],0,6) ||
       !within(x[12],0,2) || !within(x[13],0,1))return false;
    owner=static_cast<OwnerId>(x[0]);e.source_tick=static_cast<Tick>(x[1]);
    e.receipt_tick=static_cast<Tick>(x[2]);e.actual=static_cast<Action>(x[3]);
    if(x[4]>=0)e.confirmed_direction=static_cast<Direction>(x[4]);
    if(x[5]>=0)e.confirmed_reason=static_cast<Reason>(x[5]);
    e.intent={static_cast<Action>(x[6]),static_cast<Direction>(x[7]),static_cast<Reason>(x[8])};
    e.outcome=static_cast<RecallOutcome>(x[9]);e.maintenance=static_cast<Maintenance>(x[10]);
    e.grant=static_cast<Grant>(x[11]);e.continuation=static_cast<Continuation>(x[12]);e.alive=x[13]!=0;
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
bool label(Word w,bool& v){if(w=="yes"){v=true;return true;}if(w=="no"){v=false;return true;}return false;}
void word_field(Word w){std::cout<<",\"word\":";text(w);}
void view_fields(const ConceptView& v) {
    std::cout<<",\"candidate_count\":"<<v.count<<",\"effective_marks\":"<<v.effective_marks
             <<",\"concept_status\":\""<<name(v.status)<<"\"";
}
template<class B> const char* ineligible(const Session<B>& p,Word w,Tick tick) {
    const auto& m=p.learner.memory();const auto& book=p.learner.book();
    if(m.closed())return "terminal";
    if(!concept_detail::retained(m,tick))return "event_not_retained";
    const auto* e=book.find(w);
    if(!e)return "missing_concept";
    if(e->mark_count>=mark_limit)return "mark_capacity";
    for(std::size_t i=0;i<e->mark_count;++i)if(e->marks[i].source_tick==tick)return "already_marked";
    return nullptr;
}
template<class B> void pending_fields(const Session<B>& p) {
    const auto why=p.pending?ineligible(p,p.pending->word.get(),p.pending->tick):nullptr;
    std::cout<<",\"pending_id\":";
    if(p.pending)std::cout<<p.pending->id;else std::cout<<"null";
    std::cout<<",\"pending_state\":\""<<(!p.pending?"none":why?"expired":"active")<<"\",\"expiry_reason\":";
    if(why)text(why);else std::cout<<"null";
}
void event_fields(const OwnEvent& e) {
    std::cout<<",\"source_tick\":"<<e.source_tick<<",\"receipt_tick\":"<<e.receipt_tick
             <<",\"actual\":"<<code(e.actual)<<",\"confirmed_direction\":";
    optional_enum(e.confirmed_direction);std::cout<<",\"confirmed_reason\":";
    optional_enum(e.confirmed_reason);
    std::cout<<",\"intent\":["<<code(e.intent.action)<<','<<code(e.intent.direction)<<','<<code(e.intent.reason)
             <<"],\"outcome\":"<<code(e.outcome)<<",\"maintenance\":"<<code(e.maintenance)
             <<",\"grant\":"<<code(e.grant)<<",\"continuation\":"<<code(e.continuation)
             <<",\"alive\":"<<boolean(e.alive);
}
template<class B> bool arrived(const char* mode,Session<B>& p,OwnerId owner,const OwnEvent& e) {
    // Sole arrival into this individual. Result is copied before any teacher.
    const auto result=p.learner.next(owner,e);
    const auto& m=p.learner.memory();
    const bool eligible=result.accepted && result.watched && !p.pending &&
        clarify(p.learner.book(),m,p.watched.get()).useful;
    header("next",mode,&p);event_fields(e);
    std::cout<<",\"status\":\""<<(result.accepted?"accepted":"rejected")<<"\",\"watched\":"<<boolean(result.watched)
             <<",\"pre_label_status\":\""<<name(result.status)<<"\",\"candidate_count\":"<<result.candidate_count
             <<",\"retained\":"<<m.size()<<",\"evicted\":"<<boolean(m.evicted())
             <<",\"query_eligible\":"<<boolean(eligible);
    if constexpr(std::is_same_v<B,R4Tag>)
        std::cout<<",\"recent_count\":"<<m.recent_size()<<",\"selected_retained_count\":"<<m.retained_size();
    pending_fields(p);end();
    return result.accepted;
}
template<class B> void teacher(const char* mode,Session<B>& p,Word w,Tick tick,bool v) {
    const auto id=p.learner.teach(w,tick,v);
    header("teach",mode,&p);word_field(w);
    std::cout<<",\"source_tick\":"<<tick<<",\"label\":"<<boolean(v)
             <<",\"status\":\""<<(id?"accepted":"rejected")<<"\",\"mark_id\":";
    if(id)std::cout<<*id;else std::cout<<"null";
    if(!id) {
        const auto why=ineligible(p,w,tick);
        std::cout<<",\"reason\":";text(why && Word(why)!="missing_concept"?why:
            p.learner.book().size()>=concept_limit && !p.learner.book().find(w)?"concept_capacity":"not_admitted");
    }
    view_fields(p.learner.book().view(p.learner.memory(),w));pending_fields(p);end();
}
template<class B> void watch(const char* mode,Session<B>& p,Word w) {
    const bool ok=p.learner.watch(w);
    if(ok)p.watched.set(w);
    header("watch",mode,&p);word_field(w);std::cout<<",\"status\":\""<<(ok?"accepted":"rejected")<<"\"";
    view_fields(p.learner.book().view(p.learner.memory(),w));pending_fields(p);end();
}
template<class B> void inquiry(const char* mode,Session<B>& p,Word w,std::uint32_t& next_id) {
    const auto& m=p.learner.memory();const auto& b=p.learner.book();
    Inquiry q{};
    const char* status="no_useful_query";const char* reason=nullptr;
    if(p.pending){status="pending_exists";reason="resolve_pending_first";}
    else if(m.closed()){status="rejected";reason="terminal";}
    else if(!next_id){status="rejected";reason="query_id_exhausted";}
    else {
        q=clarify(b,m,w);
        if(q.useful) {
            Pending x{};x.id=next_id++;x.tick=q.source_tick;x.word.set(w);p.pending=x;
            status="query";
        } else if(const auto* e=b.find(w);e && e->mark_count>=mark_limit)reason="mark_capacity";
    }
    header("clarify",mode,&p);word_field(w);std::cout<<",\"status\":";text(status);
    std::cout<<",\"useful\":"<<boolean(q.useful)<<",\"query_id\":";
    if(q.useful)std::cout<<p.pending->id;else std::cout<<"null";
    std::cout<<",\"source_tick\":";if(q.useful)std::cout<<q.source_tick;else std::cout<<"null";
    std::cout<<",\"yes_remaining\":"<<q.yes_remaining<<",\"no_remaining\":"<<q.no_remaining
             <<",\"worst_remaining\":"<<q.worst_remaining;
    if(reason){std::cout<<",\"reason\":";text(reason);}
    view_fields(b.view(m,w));pending_fields(p);end();
}
template<class B> void answer(const char* mode,Session<B>& p,std::uint32_t id,bool v) {
    if(!p.pending || p.pending->id!=id) {
        header("answer",mode,&p);std::cout<<",\"query_id\":"<<id<<",\"label\":"<<boolean(v)
            <<",\"status\":\"rejected\",\"reason\":\"no_matching_pending\"";pending_fields(p);end();return;
    }
    const Pending prior=*p.pending;const auto w=prior.word.get();
    const auto why=ineligible(p,w,prior.tick);
    const auto mark=why?std::optional<std::uint32_t>{}:p.learner.teach(w,prior.tick,v);
    // Explicit matching answer consumes even expired inquiry; no other owner
    // or unmatched ID may clear it, and arrival never auto-overwrites it.
    p.pending.reset();
    header("answer",mode,&p);word_field(w);
    std::cout<<",\"query_id\":"<<id<<",\"source_tick\":"<<prior.tick<<",\"label\":"<<boolean(v)
             <<",\"status\":\""<<(mark?"accepted":why?"expired":"rejected")<<"\",\"mark_id\":";
    if(mark)std::cout<<*mark;else std::cout<<"null";
    if(!mark){std::cout<<",\"reason\":";text(why?why:"not_admitted");}
    view_fields(p.learner.book().view(p.learner.memory(),w));pending_fields(p);end();
}
template<class B> void correct(const char* mode,Session<B>& p,std::uint32_t id,bool v) {
    Word w{};const auto& b=p.learner.book();
    for(std::size_t i=0;i<b.size();++i)
        for(std::size_t j=0;j<b.at(i).mark_count;++j)
            if(b.at(i).marks[j].id==id)w=b.at(i).token();
    const bool ok=p.learner.correct(id,v);
    header("correct",mode,&p);word_field(w);
    std::cout<<",\"mark_id\":"<<id<<",\"label\":"<<boolean(v)<<",\"status\":\""<<(ok?"accepted":"rejected")<<"\"";
    view_fields(b.view(p.learner.memory(),w));pending_fields(p);end();
}
template<class B> void explain(const char* mode,const Session<B>& p,Word w,std::optional<Tick> tick) {
    const auto& m=p.learner.memory();const auto& b=p.learner.book();const auto v=b.view(m,w);
    header("explain",mode,&p);word_field(w);view_fields(v);
    if constexpr(std::is_same_v<B,R4Tag>)std::cout<<",\"retention_unresolved\":"<<boolean(b.unresolved(w));
    if(tick) {
        const auto* e=concept_detail::retained(m,*tick);std::size_t yes=0,no=0,unknown=0;
        for(std::size_t i=0;i<v.count;++i) {
            const auto t=e?evaluate(v.candidates[i],*e):Truth::unknown;
            if(t==Truth::yes)++yes;else if(t==Truth::no)++no;else ++unknown;
        }
        std::cout<<",\"source_tick\":"<<*tick<<",\"event_retained\":"<<boolean(e!=nullptr)
                 <<",\"status\":\""<<name(b.ask(m,w,*tick))<<"\",\"support\":"<<yes<<",\"deny\":"<<no<<",\"unknown\":"<<unknown;
    } else std::cout<<",\"status\":\""<<name(v.status)<<"\"";
    std::cout<<",\"candidates\":[";
    for(std::size_t i=0;i<v.count;++i) {
        if(i)std::cout<<',';
        const auto& h=v.candidates[i];
        std::cout<<"{\"feature\":\""<<features[code(h.feature)]<<"\",\"value\":"<<unsigned(h.value)
                 <<",\"negate\":"<<boolean(h.negate)<<'}';
    }
    std::cout<<"],\"marks\":[";
    if(const auto* e=b.find(w))
        for(std::size_t i=0;i<e->mark_count;++i) {
            if(i)std::cout<<',';
            const auto& x=e->marks[i];
            std::cout<<"{\"id\":"<<x.id<<",\"source_tick\":"<<x.source_tick
                     <<",\"original_label\":"<<boolean(x.original_label)<<",\"label\":"<<boolean(x.label)
                     <<",\"corrected\":"<<boolean(x.corrected)<<",\"retained\":"
                     <<boolean(concept_detail::retained(m,x.source_tick)!=nullptr)<<'}';
        }
    std::cout<<']';pending_fields(p);end();
}
// Only the already retained OwnEvent may be displayed. No source file
// lookup, future arrival, material identity or reconstructed forgotten data.
void tick_or_null(const std::optional<Tick>& t){if(t)std::cout<<*t;else std::cout<<"null";}
template<class M> bool contiguous(const M& m) {
    for(std::size_t i=1;i<m.size();++i)
        if(m.at(i-1).receipt_tick!=m.at(i).source_tick)return false;
    return true;
}
template<class B> void memory_view(const char* mode,const Session<B>& p,Word which) {
    const auto& m=p.learner.memory();
    const std::size_t recent=[&](){
        if constexpr(std::is_same_v<B,R4Tag>)return m.recent_size();
        else return m.size();
    }();
    const std::size_t retained=m.size()-recent;
    const bool complete=!m.evicted() && contiguous(m);
    header("memory",mode,&p);std::cout<<",\"view\":";text(which);
    std::cout<<",\"recent_count\":"<<recent<<",\"selected_retained_count\":"<<retained
             <<",\"total_count\":"<<m.size()<<",\"evicted\":"<<boolean(m.evicted())
             <<",\"captured_complete\":"<<boolean(complete);
    if(which=="budget") {
        std::cout<<",\"recent_capacity\":4,\"selected_capacity\":"
                 <<(std::is_same_v<B,R4Tag>?2:0)<<",\"session_bytes\":"<<sizeof(p)
                 <<",\"learner_bytes\":"<<sizeof(p.learner)<<",\"memory_bytes\":"<<sizeof(m)
                 <<",\"book_bytes\":"<<sizeof(p.learner.book());
    } else {
        const bool older=which=="retained";
        const auto n=older?retained:recent;
        std::cout<<",\"view_complete\":"<<boolean(complete && n==m.size())<<",\"events\":[";
        for(std::size_t i=0;i<n;++i) {
            if(i)std::cout<<',';
            const OwnEvent* e=nullptr;
            if constexpr(std::is_same_v<B,R4Tag>)
                e=older?&m.retained_at(i):&m.recent_at(i);
            else e=&m.at(i); // n==0 for retained in an ordinary ring
            std::cout<<"{\"kind\":\"own\"";event_fields(*e);std::cout<<'}';
        }
        std::cout<<']';
    }
    pending_fields(p);end();
}
template<class B> void explain_retention(const char* mode,const Session<B>& p) {
    const auto& m=p.learner.memory();
    header("explain-retention",mode,&p);
    if constexpr(std::is_same_v<B,R4Tag>) {
        const auto& r=p.learner.last_retention();
        const auto& d=p.learner.last_decision();
        const auto& b=p.learner.book();
        std::size_t unresolved=0;for(std::size_t i=0;i<b.size();++i)unresolved+=b.unresolved(b.at(i).token());
        std::cout<<",\"status\":\""<<(!r.accepted?"no_arrival":r.selection_called?(r.valid_selection?"selected":"invalid_selection"):"no_selection")
                 <<"\",\"accepted\":"<<boolean(r.accepted)<<",\"selection_called\":"<<boolean(r.selection_called)
                 <<",\"valid_selection\":"<<boolean(r.valid_selection)
                 <<",\"evictee_tick\":";tick_or_null(r.evictee_tick);
        std::cout<<",\"proposed_drop\":";tick_or_null(r.proposed_drop);
        std::cout<<",\"dropped_tick\":";tick_or_null(r.dropped_tick);
        std::cout<<",\"older_candidates\":"<<r.older_candidates
                 <<",\"recent_count\":"<<m.recent_size()<<",\"selected_retained_count\":"<<m.retained_size()
                 <<",\"lost_candidate_constraint_score\":";
        if(r.selection_called && r.valid_selection)std::cout<<d.loss;else std::cout<<"null";
        std::cout<<",\"contradictions_lost\":";
        if(r.selection_called && r.valid_selection)std::cout<<d.contradictions_lost;else std::cout<<"null";
        std::cout<<",\"scored_candidates\":"<<(r.selection_called?d.scored_candidates:0)
                 <<",\"concept_views\":"<<(r.selection_called?d.concept_views:0)
                 <<",\"unresolved_concepts\":"<<unresolved<<",\"retained_ticks\":[";
        for(std::size_t i=0;i<m.retained_size();++i){if(i)std::cout<<',';std::cout<<m.retained_at(i).source_tick;}
        std::cout<<']';
    } else std::cout<<",\"status\":\"not_selective\",\"recent_count\":"<<m.size()<<",\"selected_retained_count\":0";
    pending_fields(p);end();
}
template<class B> int run(const char* path,const char* mode) {
    std::ifstream stream(path);
    if(!stream)return fail("event input");
    Session<B> a(1),b(2),c(3);
    const std::array<Session<B>*,3> people{&a,&b,&c};
    Session<B>* selected=nullptr;
    std::array<unsigned,3> arrived_count{};
    Tick last=0;unsigned seen=0;std::uint32_t query_id=1;
    char line[256];
    while(true) {
        if(!std::cin.getline(line,sizeof line)) {
            if(std::cin.bad())return fail("command input");
            if(std::cin.eof() && std::cin.gcount()==0)break;
            std::cin.clear();std::cin.ignore(std::numeric_limits<std::streamsize>::max(),'\n');
            error(mode,"line_too_long",selected);continue;
        }
        const auto bytes=std::cin.gcount()-(std::cin.eof()?0:1);
        if(bytes<0 || std::memchr(line,0,static_cast<std::size_t>(bytes))) {
            error(mode,"invalid_command_bytes",selected);continue;
        }
        std::istringstream input(line);
        std::array<std::string,5> args{};std::size_t n=0;
        while(n<args.size() && input>>args[n])++n;
        if(n==0)continue;
        if(n==args.size()){error(mode,"command_syntax",selected);continue;}
        const Word cmd=args[0];
        if(cmd=="quit" && n==1){header("quit",mode,selected);std::cout<<",\"arrivals\":"<<seen;end();break;}
        if(cmd=="select" && n==2 && args[1].size()==1 && args[1][0]>='A' && args[1][0]<='C') {
            selected=people[std::size_t(args[1][0]-'A')];
            header("select",mode,selected);std::cout<<",\"status\":\"accepted\",\"persistent_bytes\":"<<sizeof(Session<B>)
                <<",\"learner_bytes\":"<<sizeof(selected->learner);
            pending_fields(*selected);end();continue;
        }
        if(cmd=="next" && n==1) {
            char event_line[256];
            if(!stream.getline(event_line,sizeof event_line)) {
                if(!stream.eof() || stream.bad() || stream.gcount()!=0 || seen!=41 || arrived_count!=std::array<unsigned,3>{16,12,13})
                    return fail("event input or denominator");
                header("next",mode,static_cast<const Session<B>*>(nullptr));
                std::cout<<",\"status\":\"end_of_stream\",\"arrivals\":"<<seen;end();continue;
            }
            const auto nbytes=stream.gcount()-(stream.eof()?0:1);
            OwnerId owner=0;OwnEvent e{};
            if(nbytes<0 || std::memchr(event_line,0,static_cast<std::size_t>(nbytes)) || seen>=41 ||
               !parse_event(event_line,owner,e) || (seen && e.receipt_tick<last))return fail("event input");
            ++seen;++arrived_count[owner-1];last=e.receipt_tick;
            if(!arrived(mode,*people[owner-1],owner,e))return fail("arrival rejected");
            continue;
        }
        if(!selected){error(mode,"select_owner_first",selected);continue;}
        auto& p=*selected;std::uint32_t id=0;bool mark=false;
        if(cmd=="memory" && (n==1 || (n==2 && (args[1]=="recent" || args[1]=="retained" || args[1]=="budget")))) {
            memory_view(mode,p,n==1?Word("budget"):Word(args[1]));continue;
        }
        if(cmd=="explain-retention" && n==1){explain_retention(mode,p);continue;}
        if(cmd=="answer" && n==3 && number(args[1],id) && label(args[2],mark)){answer(mode,p,id,mark);continue;}
        if(cmd=="correct" && n==3 && number(args[1],id) && label(args[2],mark)){correct(mode,p,id,mark);continue;}
        if((cmd=="teach" || cmd=="watch" || cmd=="clarify" || cmd=="explain") && n>=2) {
            const Word w=args[1];
            if(!concept_detail::valid_token(w)){error(mode,"invalid_token",selected);continue;}
            if(cmd=="teach" && n==4 && number(args[2],id) && label(args[3],mark)){teacher(mode,p,w,id,mark);continue;}
            if(cmd=="watch" && n==2){watch(mode,p,w);continue;}
            if(cmd=="clarify" && n==2){inquiry(mode,p,w,query_id);continue;}
            if(cmd=="explain" && n==2){explain(mode,p,w,std::nullopt);continue;}
            if(cmd=="explain" && n==3 && number(args[2],id)){explain(mode,p,w,id);continue;}
        }
        error(mode,"command_syntax",selected);
    }
    return std::cout?0:fail("output error");
}
} // namespace
int main(int argc,char** argv) {
    if(argc!=2 && argc!=3)return fail("expected events.tsv [M0|M1|R4]");
    const Word mode=argc==3?argv[2]:"M0";
    if(mode=="M0")return run<ConceptBook>(argv[1],"M0");
    if(mode=="M1")return run<SemanticBook>(argv[1],"M1");
    if(mode=="R4")return run<R4Tag>(argv[1],"R4");
    return fail("mode");
}
