// NC07-03 offline native teaching interface. The CLI never supplies
// teacher labels, changes world facts, or reads an archive during queries.
#include "../i1_native_recall/memory.hpp"
#include "concept.hpp"
#include "inquiry.hpp"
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
struct Person {
    Memory<16> memory;
    ConceptBook book;
    explicit Person(OwnerId id):memory(id),book(id){}
};
const char* boolean(bool v){return v?"true":"false";}
template<class E> unsigned code(E e){return static_cast<unsigned>(e);}
const char* name(ConceptStatus s){return statuses[code(s)];}
void text(Word s) {
    constexpr char hex[]="0123456789abcdef";
    std::cout<<'"';
    for(unsigned char c:s) {
        if(c=='"' || c=='\\') std::cout<<'\\'<<char(c);
        else if(c<32) std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
        else std::cout<<char(c);
    }
    std::cout<<'"';
}
template<class E> void optional_enum(const std::optional<E>& e) {
    if(e)std::cout<<code(*e);else std::cout<<"null";
}
void header(const char* kind,const Person* p) {
    std::cout<<"{\"kind\":\""<<kind<<"\",\"owner\":"<<(p?p->memory.owner():0)
             <<",\"terminal\":"<<boolean(p && p->memory.closed());
}
void end(){std::cout<<"}\n";}
void error(const char* reason,const Person* p) {
    header("error",p);std::cout<<",\"status\":\"rejected\",\"reason\":";text(reason);end();
}
int fail(const char* reason){std::cerr<<"NC07_INVALID: "<<reason<<'\n';return 1;}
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
bool read_events(const char* path,const std::array<Person*,3>& people) {
    std::ifstream in(path);
    if(!in)return false;
    char line[256];unsigned n=0;Tick last=0;
    while(in.getline(line,sizeof line)) {
        const auto bytes=in.gcount()-(in.eof()?0:1);
        if(bytes<0 || std::memchr(line,0,static_cast<std::size_t>(bytes)))return false;
        OwnerId owner=0;OwnEvent e{};
        if(n>=41 || !parse_event(line,owner,e) || (n && e.receipt_tick<last) ||
           !people[owner-1]->memory.append(owner,e))return false;
        last=e.receipt_tick;++n;
    }
    return in.eof() && !in.bad() && n==41 && people[0]->memory.size()==16 &&
           people[1]->memory.size()==12 && people[2]->memory.size()==13 &&
           !people[0]->memory.closed() && people[1]->memory.closed() && !people[2]->memory.closed();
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
void choice(const Choice& c) {
    std::cout<<'['<<code(c.action)<<','<<code(c.direction)<<','<<code(c.reason)<<']';
}
void word_field(Word w){std::cout<<",\"word\":";text(w);}
void view_fields(const ConceptView& v) {
    std::cout<<",\"candidate_count\":"<<v.count<<",\"effective_marks\":"<<v.effective_marks
             <<",\"concept_status\":\""<<name(v.status)<<"\"";
}
void event_fields(const Person& p,Word w,Tick tick,const ConceptView& v) {
    const auto* event=concept_detail::retained(p.memory,tick);
    std::size_t support=0,deny=0,unknown=0;
    for(std::size_t i=0;i<v.count;++i) {
        const auto t=event?evaluate(v.candidates[i],*event):Truth::unknown;
        if(t==Truth::yes)++support;else if(t==Truth::no)++deny;else ++unknown;
    }
    std::cout<<",\"source_tick\":"<<tick<<",\"event_retained\":"<<boolean(event!=nullptr)
             <<",\"status\":\""<<name(p.book.ask(p.memory,w,tick))<<"\",\"support\":"<<support
             <<",\"deny\":"<<deny<<",\"unknown\":"<<unknown;
}
void memories(const Person& p) {
    header("memories",&p);
    std::cout<<",\"retained\":"<<p.memory.size()<<",\"complete\":"<<boolean(!p.memory.evicted())<<",\"events\":[";
    for(std::size_t i=0;i<p.memory.size();++i) {
        if(i)std::cout<<',';
        const auto& e=p.memory.at(i);
        std::cout<<"{\"source_tick\":"<<e.source_tick<<",\"receipt_tick\":"<<e.receipt_tick
                 <<",\"actual\":"<<code(e.actual)<<",\"confirmed_direction\":";
        optional_enum(e.confirmed_direction);std::cout<<",\"confirmed_reason\":";
        optional_enum(e.confirmed_reason);std::cout<<",\"intent\":";choice(e.intent);
        std::cout<<",\"outcome\":"<<code(e.outcome)<<",\"maintenance\":"<<code(e.maintenance)
                 <<",\"grant\":"<<code(e.grant)<<",\"continuation\":"<<code(e.continuation)
                 <<",\"alive\":"<<boolean(e.alive)<<'}';
    }
    std::cout<<']';end();
}
void teach(Person& p,Word w,Tick tick,bool v) {
    const auto id=p.memory.closed()?std::optional<std::uint32_t>{}:p.book.teach(p.memory,w,tick,v);
    header("teach",&p);word_field(w);
    std::cout<<",\"source_tick\":"<<tick<<",\"label\":"<<boolean(v)
             <<",\"status\":\""<<(id?"accepted":"rejected")<<"\",\"mark_id\":";
    if(id)std::cout<<*id;else std::cout<<"null";
    if(!id)std::cout<<",\"reason\":\""<<(p.memory.closed()?"terminal":"not_admitted")<<"\"";
    view_fields(p.book.view(p.memory,w));end();
}
void ask(const Person& p,Word w,Tick tick) {
    const auto v=p.book.view(p.memory,w);
    header("ask",&p);word_field(w);view_fields(v);event_fields(p,w,tick,v);end();
}
void clarification(const Person& p,Word w) {
    const auto v=p.book.view(p.memory,w);
    const auto q=p.memory.closed()?Inquiry{}:clarify(p.book,p.memory,w);
    header("clarify",&p);word_field(w);view_fields(v);
    std::cout<<",\"status\":\""<<(p.memory.closed()?"rejected":q.useful?"query":"no_useful_query")
             <<"\",\"useful\":"<<boolean(q.useful)<<",\"source_tick\":";
    if(q.useful)std::cout<<q.source_tick;else std::cout<<"null";
    std::cout<<",\"yes_remaining\":"<<q.yes_remaining<<",\"no_remaining\":"<<q.no_remaining
             <<",\"worst_remaining\":"<<q.worst_remaining;
    if(p.memory.closed())std::cout<<",\"reason\":\"terminal\"";
    end();
}
const ConceptEntry* mark_entry(const ConceptBook& book,std::uint32_t id) {
    for(std::size_t i=0;i<book.size();++i) {
        const auto& e=book.at(i);
        for(std::size_t j=0;j<e.mark_count;++j)
            if(e.marks[j].id==id)return &e;
    }
    return nullptr;
}
void correction(Person& p,std::uint32_t id,bool v) {
    const auto* entry=mark_entry(p.book,id);
    const auto w=entry?entry->token():Word{};
    const bool ok=!p.memory.closed() && p.book.correct(p.memory,id,v);
    header("correct",&p);std::cout<<",\"word\":";
    if(entry)text(w);else std::cout<<"null";
    std::cout<<",\"mark_id\":"<<id<<",\"label\":"<<boolean(v)
             <<",\"status\":\""<<(ok?"accepted":"rejected")<<"\"";
    if(!ok)std::cout<<",\"reason\":\""<<(p.memory.closed()?"terminal":"not_admitted")<<"\"";
    view_fields(p.book.view(p.memory,w));end();
}
void explain(const Person& p,Word w,std::optional<Tick> tick) {
    const auto v=p.book.view(p.memory,w);
    header("explain",&p);word_field(w);view_fields(v);
    if(tick)event_fields(p,w,*tick,v);else std::cout<<",\"status\":\""<<name(v.status)<<"\"";
    std::cout<<",\"candidates\":[";
    for(std::size_t i=0;i<v.count;++i) {
        if(i)std::cout<<',';
        const auto& h=v.candidates[i];
        std::cout<<"{\"feature\":\""<<features[code(h.feature)]<<"\",\"value\":"<<unsigned(h.value)
                 <<",\"negate\":"<<boolean(h.negate)<<'}';
    }
    std::cout<<"],\"marks\":[";
    if(const auto* e=p.book.find(w))
        for(std::size_t i=0;i<e->mark_count;++i) {
            if(i)std::cout<<',';
            const auto& m=e->marks[i];
            std::cout<<"{\"id\":"<<m.id<<",\"source_tick\":"<<m.source_tick
                     <<",\"original_label\":"<<boolean(m.original_label)<<",\"label\":"<<boolean(m.label)
                     <<",\"corrected\":"<<boolean(m.corrected)<<",\"retained\":"
                     <<boolean(concept_detail::retained(p.memory,m.source_tick)!=nullptr)<<'}';
        }
    std::cout<<']';end();
}
void concepts(const Person& p) {
    header("concepts",&p);
    std::cout<<",\"count\":"<<p.book.size()<<",\"entries\":[";
    for(std::size_t i=0;i<p.book.size();++i) {
        if(i)std::cout<<',';
        const auto w=p.book.at(i).token();
        std::cout<<"{\"word\":";text(w);view_fields(p.book.view(p.memory,w));std::cout<<'}';
    }
    std::cout<<']';end();
}
} // namespace

int main(int argc,char** argv) {
    if(argc!=2)return fail("expected events.tsv");
    Person a(1),b(2),c(3);
    const std::array<Person*,3> people{&a,&b,&c};
    if(!read_events(argv[1],people))return fail("factual input");
    // Event file closed; command processing cannot reopen it. No selected
    // owner until explicit command, no authority beyond supplied own events.
    Person* selected=nullptr;
    char line[256];
    while(true) {
        if(!std::cin.getline(line,sizeof line)) {
            if(std::cin.bad())return fail("command input");
            if(std::cin.eof() && std::cin.gcount()==0)break;
            std::cin.clear();std::cin.ignore(std::numeric_limits<std::streamsize>::max(),'\n');
            error("line_too_long",selected);continue;
        }
        const auto bytes=std::cin.gcount()-(std::cin.eof()?0:1);
        if(bytes<0 || std::memchr(line,0,static_cast<std::size_t>(bytes))) {
            error("invalid_command_bytes",selected);continue;
        }
        std::istringstream input(line);
        std::array<std::string,5> args{};
        std::size_t n=0;
        while(n<args.size() && input>>args[n])++n;
        if(n==0)continue;
        if(n==args.size()){error("command_syntax",selected);continue;}
        const Word cmd=args[0];
        if(cmd=="quit" && n==1) {header("quit",selected);end();break;}
        if(cmd=="select" && n==2 && args[1].size()==1 && args[1][0]>='A' && args[1][0]<='C') {
            selected=people[std::size_t(args[1][0]-'A')];
            header("select",selected);std::cout<<",\"status\":\"accepted\",\"persistent_bytes\":"<<sizeof(Person)
                <<",\"memory_bytes\":"<<sizeof(Memory<16>)<<",\"book_bytes\":"<<sizeof(ConceptBook);end();continue;
        }
        if(!selected){error("select_owner_first",selected);continue;}
        auto& p=*selected;
        if(cmd=="memories" && n==1){memories(p);continue;}
        if(cmd=="concepts" && n==1){concepts(p);continue;}
        std::uint32_t id=0;bool mark=false;
        if(cmd=="correct" && n==3 && number(args[1],id) && label(args[2],mark)) {
            correction(p,id,mark);continue;
        }
        if((cmd=="teach" || cmd=="ask" || cmd=="clarify" || cmd=="explain") && n>=2) {
            const Word w=args[1];
            if(!concept_detail::valid_token(w)){error("invalid_token",selected);continue;}
            if(cmd=="teach" && n==4 && number(args[2],id) && label(args[3],mark)) {
                teach(p,w,id,mark);continue;
            }
            if(cmd=="ask" && n==3 && number(args[2],id)) {ask(p,w,id);continue;}
            if(cmd=="clarify" && n==2){clarification(p,w);continue;}
            if(cmd=="explain" && n==2){explain(p,w,std::nullopt);continue;}
            if(cmd=="explain" && n==3 && number(args[2],id)){explain(p,w,id);continue;}
        }
        error("command_syntax",selected);
    }
    return std::cout?0:fail("output error");
}
