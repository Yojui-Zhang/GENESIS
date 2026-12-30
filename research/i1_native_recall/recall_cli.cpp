// NC06-03 bounded native offline CLI. Inputs are the frozen legal projection,
// not E126 raw data, expected answers, a live world or any new action.
#include "memory.hpp"
#include "recall.hpp"
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>

namespace {
using namespace genesis_nc;

constexpr std::array<RecallQuery,8> queries{
    RecallQuery::last_action,RecallQuery::last_successful_collection,
    RecallQuery::collection_directions,RecallQuery::collection_count,
    RecallQuery::last_maintenance,RecallQuery::last_consent,
    RecallQuery::query_intent,RecallQuery::confirmed_query_success
};
constexpr std::array<const char*,8> query_names{
    "last_action","last_successful_collection","collection_directions",
    "collection_count","last_maintenance","last_consent","query_intent",
    "confirmed_query_success"
};
constexpr std::array<const char*,3> status_names{"KNOWN","PARTIAL","UNKNOWN"};
constexpr std::array<const char*,6> evidence_names{
    "none","actual_action","own_receipt","retained_aggregate","intent","current_own"
};
struct OwnerMemory {
    Memory<1> one;
    Memory<4> four;
    Memory<16> sixteen;
    CurrentOwn current{};
    unsigned events{};
    bool has_current{};
    explicit OwnerMemory(OwnerId o):one(o),four(o),sixteen(o){}
    bool append(OwnerId o,const OwnEvent& e) {
        if(!one.append(o,e) || !four.append(o,e) || !sixteen.append(o,e)) return false;
        ++events;
        return true;
    }
};

bool within(long long x,long long lo,long long hi) { return x>=lo && x<=hi; }
bool tick_shape(long long x) {
    return within(x,0,std::numeric_limits<Tick>::max());
}
template<std::size_t N,class F>
bool read_rows(const char* path,F consume) {
    std::ifstream in(path);
    if(!in) return false;
    char line[256];
    while(in.getline(line,sizeof line)) {
        std::array<long long,N> values{};
        std::istringstream row(line);
        for(auto& x:values) if(!(row>>x)) return false;
        row>>std::ws;
        if(!row.eof() || !consume(values)) return false;
    }
    return in.eof() && !in.bad();
}
bool parse_event(const std::array<long long,14>& x,OwnEvent& e) {
    if(!within(x[0],1,3) || !tick_shape(x[1]) || !tick_shape(x[2]) ||
       !within(x[3],0,6) || !within(x[4],-1,4) || !within(x[5],-1,8) ||
       !within(x[6],0,6) || !within(x[7],0,4) || !within(x[8],0,8) ||
       !within(x[9],2,3) || !within(x[10],0,3) || !within(x[11],0,6) ||
       !within(x[12],0,2) || !within(x[13],0,1)) return false;
    // NC05 projected events in this batch are actual resolved receipts only.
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
bool parse_current(const std::array<long long,7>& x,CurrentOwn& o) {
    if(!within(x[0],1,3) || !tick_shape(x[1]) || !within(x[2],0,1) ||
       !within(x[3],0,7) || !within(x[4],0,3) || !within(x[5],0,6) ||
       !within(x[6],0,2)) return false;
    o={static_cast<OwnerId>(x[0]),static_cast<Tick>(x[1]),x[2]!=0,
       static_cast<Action>(x[3]),static_cast<Maintenance>(x[4]),
       static_cast<Grant>(x[5]),static_cast<Continuation>(x[6])};
    return true;
}
template<class M>
bool final_consistent(const M& m,const CurrentOwn& o) {
    if(m.size()==0 || m.owner()!=o.owner || m.closed()==o.alive) return false;
    const auto& last=m.at(m.size()-1);
    return last.receipt_tick==o.tick && last.alive==o.alive &&
           last.actual==o.previous && last.maintenance==o.maintenance &&
           last.grant==o.grant && last.continuation==o.continuation;
}

// Logical field fingerprint, never raw object bytes/padding. This checks
// observable state stability, not hidden process/page identity or authority.
using Fingerprint=std::uint64_t;
constexpr Fingerprint basis=14695981039346656037ULL;
void mix(Fingerprint& h,Fingerprint v) {
    for(unsigned i=0;i<8;++i) {
        h^=v&0xffu;
        h*=1099511628211ULL;
        v>>=8;
    }
}
template<class E> Fingerprint code(E x) { return static_cast<Fingerprint>(x); }
template<class E> void mix_optional(Fingerprint& h,const std::optional<E>& x) {
    mix(h,x.has_value());
    if(x)mix(h,code(*x));
}
void mix_event(Fingerprint& h,const OwnEvent& e) {
    mix(h,e.source_tick);mix(h,e.receipt_tick);mix(h,code(e.actual));
    mix_optional(h,e.confirmed_direction);mix_optional(h,e.confirmed_reason);
    mix(h,code(e.intent.action));mix(h,code(e.intent.direction));mix(h,code(e.intent.reason));
    mix(h,code(e.outcome));mix(h,code(e.maintenance));mix(h,code(e.grant));
    mix(h,code(e.continuation));mix(h,e.alive);
}
template<class M> Fingerprint memory_state(const M& m) {
    Fingerprint h=basis;
    mix(h,m.owner());mix(h,m.size());mix(h,m.evicted());mix(h,m.closed());
    for(std::size_t i=0;i<m.size();++i) mix_event(h,m.at(i));
    return h;
}
Fingerprint current_state(const CurrentOwn& o) {
    Fingerprint h=basis;
    mix(h,o.owner);mix(h,o.tick);mix(h,o.alive);mix(h,code(o.previous));
    mix(h,code(o.maintenance));mix(h,code(o.grant));mix(h,code(o.continuation));
    return h;
}
bool same_answer(const RecallAnswer& a,const RecallAnswer& b) {
    return a.status==b.status && a.value==b.value && a.evidence_kind==b.evidence_kind &&
           a.retained_scope==b.retained_scope && a.complete==b.complete;
}
const char* json_bool(bool v){return v?"true":"false";}
struct Counts{unsigned answers{},repeat_checks{};};

template<class Answer,class State>
bool emit_queries(OwnerId owner,const char* cfg,bool terminal,std::size_t scope,bool complete,
                  Answer answer,State state,Counts& n) {
    for(std::size_t i=0;i<queries.size();++i) {
        const auto before=state();
        const auto a=answer(queries[i]);
        const auto first=state();
        const auto again=answer(queries[i]);
        if(before!=first || before!=state() || !same_answer(a,again)) return false;
        ++n.repeat_checks;
        if(code(a.status)>=status_names.size() || code(a.evidence_kind)>=evidence_names.size() ||
           a.retained_scope!=scope || a.complete!=complete ||
           (a.status==RecallStatus::unknown && a.value)) return false;
        std::cout<<"{\"kind\":\"answer\",\"owner\":"<<owner<<",\"cfg\":\""<<cfg
                 <<"\",\"query\":\""<<query_names[i]<<"\",\"status\":\""<<status_names[code(a.status)]
                 <<"\",\"value\":";
        if(a.value)std::cout<<*a.value;else std::cout<<"null";
        std::cout<<",\"evidence_kind\":\""<<evidence_names[code(a.evidence_kind)]
                 <<"\",\"retained_scope\":"<<unsigned(a.retained_scope)
                 <<",\"complete\":"<<json_bool(a.complete)<<",\"terminal\":"<<json_bool(terminal)<<"}\n";
        ++n.answers;
    }
    return true;
}
template<class M>
bool memory_answers(const M& m,const char* cfg,Counts& n) {
    return emit_queries(m.owner(),cfg,m.closed(),m.size(),!m.evicted(),
        [&m](RecallQuery q){return recall(m,q);},[&m](){return memory_state(m);},n);
}
bool current_answers(const CurrentOwn& o,Counts& n) {
    return emit_queries(o.owner,"B0",!o.alive,1,false,
        [&o](RecallQuery q){return recall_current(o,q);},[&o](){return current_state(o);},n);
}
int fail(const char* reason){std::cerr<<"NC06_INVALID: "<<reason<<'\n';return 1;}
} // namespace

int main(int argc,char** argv) {
    if(argc!=3) return fail("expected events.tsv current.tsv");
    OwnerMemory a(1),b(2),c(3);
    const std::array<OwnerMemory*,3> owners{&a,&b,&c};
    unsigned events=0,current_rows=0;
    Tick last_receipt=0;
    if(!read_rows<14>(argv[1],[&](const auto& row) {
        OwnEvent e{};
        if(events>=41 || !parse_event(row,e) || (events && e.receipt_tick<last_receipt))return false;
        const auto id=static_cast<OwnerId>(row[0]);
        if(!owners[id-1]->append(id,e))return false;
        last_receipt=e.receipt_tick;++events;return true;
    }))return fail("event input or append");
    if(events!=41 || a.events!=16 || b.events!=12 || c.events!=13)
        return fail("event denominator");
    if(!read_rows<7>(argv[2],[&](const auto& row) {
        CurrentOwn o{};
        if(current_rows>=3 || !parse_current(row,o))return false;
        auto& owner=*owners[o.owner-1];
        if(owner.has_current)return false;
        owner.current=o;owner.has_current=true;++current_rows;return true;
    }))return fail("current input");
    if(current_rows!=3)return fail("current denominator");
    for(const auto* o:owners) {
        if(!o->has_current || o->one.size()!=1 || !o->one.evicted() ||
           o->four.size()!=4 || !o->four.evicted() ||
           o->sixteen.size()!=o->events || o->sixteen.evicted() ||
           !final_consistent(o->one,o->current) || !final_consistent(o->four,o->current) ||
           !final_consistent(o->sixteen,o->current)) return fail("retained or final receipt consistency");
    }
    // Both file streams closed before any query. Each baseline receives
    // only its own const input; no file scans or cross-owner lookup here.
    Counts n;
    for(const auto* o:owners)
        if(!current_answers(o->current,n) || !memory_answers(o->one,"B1",n) ||
           !memory_answers(o->four,"B2",n) || !memory_answers(o->sixteen,"B3",n))
            return fail("answer shape or repeat/state instability");
    if(n.answers!=96 || n.repeat_checks!=96 || !std::cout)return fail("answer denominator");
    std::cout<<"{\"kind\":\"summary\",\"answers\":"<<n.answers<<",\"repeat_checks\":"<<n.repeat_checks
             <<",\"repeat_stable\":true,\"read_only\":true,\"events\":"<<events
             <<",\"current_rows\":"<<current_rows<<",\"per_owner\":["<<a.events<<','<<b.events<<','<<c.events
             <<"],\"abi_sizes\":{\"CurrentOwn\":"<<sizeof(CurrentOwn)<<",\"OwnEvent\":"<<sizeof(OwnEvent)
             <<",\"RecallAnswer\":"<<sizeof(RecallAnswer)<<",\"Memory1\":"<<sizeof(Memory<1>)
             <<",\"Memory4\":"<<sizeof(Memory<4>)<<",\"Memory16\":"<<sizeof(Memory<16>)<<"}}\n";
    return std::cout?0:fail("output error");
}
