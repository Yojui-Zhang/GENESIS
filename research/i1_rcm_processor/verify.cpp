// Frozen independent hand expectations: no policy/learner, no world or replay.
#include "processor.hpp"
#include <array>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <string>

using namespace rcm_a1;
using Byte = std::uint8_t;
using A = Action;
using O = Observation;
using R = Result;
using T2 = std::array<Byte,2>;
using T3 = std::array<Byte,3>;

// Literal table layout: cut, C, active token/handle/remainder, output,
// next handle, raw/reserve/paid IDs, alive/local, observed kind/handle/elapsed,
// own stock and CURRENT claim key, supervisor-only output activation handle. IDs are supervisor-only, never actor inputs.
struct Want {
    Byte cut, C, in, handle, rem, out, next;
    T2 raw, reserve;
    T3 paid;
    bool alive, local;
    O obs;
    Byte obs_handle, elapsed, stock, key, out_handle;
};

constexpr Want N0{0,3,0,0,0,0,1,{2,3},{1,0},{0,0,0},true,true,O::None,0,0,0,0,0};
constexpr Want N1{1,3,2,1,1,0,2,{3,0},{1,0},{0,0,0},true,true,O::Tracking,1,0,0,0,0};
constexpr Want N2{2,2,0,0,0,2,2,{3,0},{1,0},{0,0,0},true,true,O::Complete,1,1,1,34,1};
constexpr Want N3{3,2,0,0,0,0,2,{3,0},{1,2},{0,0,0},true,true,O::Complete,1,1,0,0,0};
constexpr Want N4{4,2,0,0,0,0,2,{3,0},{2,0},{1,0,0},true,true,O::Complete,1,1,0,0,0};
constexpr Want N5{5,2,3,2,2,0,3,{0,0},{2,0},{1,0,0},true,true,O::Tracking,2,0,0,0,0};
constexpr Want N6{6,1,3,2,1,0,3,{0,0},{2,0},{1,0,0},true,true,O::Tracking,2,1,0,0,0};
constexpr Want N7{7,0,0,0,0,3,3,{0,0},{2,0},{1,0,0},true,false,O::Censored,2,1,255,0,2};
constexpr Want N8{8,0,0,0,0,3,3,{0,0},{0,0},{1,2,0},true,true,O::Censored,2,1,1,40,2};
constexpr Want N9{9,0,0,0,0,0,3,{0,0},{3,0},{1,2,0},true,true,O::Censored,2,1,0,0,0};

// No alternate hidden setup besides the preregistered controlled negatives.
constexpr Want NoRaw{0,3,0,0,0,0,1,{0,0},{1,0},{2,3,0},true,true,O::None,0,0,0,0,0};
constexpr Want NoC{0,1,0,0,0,0,1,{3,2},{1,0},{0,0,0},true,true,O::None,0,0,0,0,0};
constexpr Want Away1{1,3,0,0,0,0,1,{2,3},{1,0},{0,0,0},true,false,O::None,0,0,255,0,0};
constexpr Want Back2{2,3,0,0,0,0,1,{2,3},{1,0},{0,0,0},true,true,O::None,0,0,0,0,0};
constexpr Want Z0{0,3,0,0,0,0,1,{2,3},{0,0},{1,0,0},true,true,O::None,0,0,0,0,0};
constexpr Want Z1{1,3,2,1,1,0,2,{3,0},{0,0},{1,0,0},true,true,O::Tracking,1,0,0,0,0};
constexpr Want Z2{2,2,0,0,0,2,2,{3,0},{0,0},{1,0,0},true,true,O::Complete,1,1,1,34,1};
constexpr Want Z3{3,2,0,0,0,2,2,{3,0},{0,0},{1,0,0},true,true,O::Complete,1,1,1,35,1};
constexpr Want Z4{4,2,0,0,0,2,2,{3,0},{0,0},{1,0,0},false,true,O::Complete,1,1,255,0,1};

unsigned nrecords=0, nfailed=0, nseq=0, nupdates=0;
unsigned u(Byte x){return static_cast<unsigned>(x);}
unsigned u(O x){return static_cast<unsigned>(x);}
unsigned u(A x){return static_cast<unsigned>(x);}
unsigned u(R x){return static_cast<unsigned>(x);}
template<std::size_t N> unsigned occupied(const std::array<Byte,N>& a){
    unsigned n=0;for(Byte id:a)if(id)n++;return n;
}
template<class... V> std::string fields(const V&... values){
    std::ostringstream out; bool first=true;
    ((out<<(first?"":",")<<+values,first=false),...);
    return out.str();
}

// Serialize all public Supervisor fields in explicit fixed order. Counts come
// from the *literal expectations* for Want, not from generated candidate data.
std::string snapshot_text(const Snapshot& s){
    return fields(s.cut,s.capacity,s.raw_n,s.active_token,s.active_handle,s.remaining,
        s.output_token,s.output_handle,s.reserve_n,s.paid_n,s.next_handle,s.raw[0],s.raw[1],
        s.reserve[0],s.reserve[1],s.paid[0],s.paid[1],s.paid[2],s.alive,s.local,
        u(s.observation),s.obs_handle,s.elapsed);
}
std::string snapshot_text(const Want& w){
    return fields(w.cut,w.C,occupied(w.raw),w.in,w.handle,w.rem,w.out,w.out_handle,
        occupied(w.reserve),occupied(w.paid),w.next,w.raw[0],w.raw[1],w.reserve[0],
        w.reserve[1],w.paid[0],w.paid[1],w.paid[2],w.alive,w.local,u(w.obs),
        w.obs_handle,w.elapsed);
}
std::string own_text(const Own& o){
    return fields(o.cut,o.reserve,o.stock,o.claim_key,o.obs_handle,o.elapsed,
        o.alive,o.local,u(o.observation));
}
std::string own_text(const Want& w){
    return fields(w.cut,occupied(w.reserve),w.stock,w.key,w.obs_handle,w.elapsed,
        w.alive,w.local,u(w.obs));
}

// Q4 invariant independently counts actual token locations: implicit body L=4
// plus raw, one active/one output, reserve and paid sink. IDs must occur once.
bool conservation(const Snapshot& s){
    std::array<unsigned,5> count{}; count[4]=1;
    bool ok=true;
    const auto add=[&](Byte x){ if(!x)return; if(x>4){ok=false;return;}++count[x];};
    for(Byte x:s.raw)add(x);
    for(Byte x:s.reserve)add(x);
    for(Byte x:s.paid)add(x);
    add(s.active_token); add(s.output_token);
    for(unsigned n=1;n<=4;++n)if(count[n]!=1)ok=false;
    return ok;
}

// C is a separate finite credit budget, not a material ID. A row also gives
// the hand-expected work-spend relative to that fixed setup's initial C.
bool record(const char* seq,const char* label,const Processor& p,const Want& w,
            Byte initial_C,const Command* cmd,R result,R want_result){
    const Snapshot s=p.snapshot(); const Own o=p.own();
    const std::string got_s=snapshot_text(s), want_s=snapshot_text(w);
    const std::string got_o=own_text(o), want_o=own_text(w);
    const bool q=conservation(s);
    const bool c=w.C<=initial_C && s.capacity<=initial_C &&
        unsigned(initial_C-s.capacity)==unsigned(initial_C-w.C);
    const bool ok=got_s==want_s && got_o==want_o && result==want_result && q && c;
    ++nrecords;if(!ok)++nfailed;
    std::cout<<"{\"sequence\":\""<<seq<<"\",\"label\":\""<<label<<"\",\"command\":";
    if(cmd)std::cout<<'['<<u(cmd->action)<<','<<u(cmd->cut)<<','<<u(cmd->quantity)<<','<<u(cmd->claim_key)<<']';
    else std::cout<<"null";
    std::cout<<",\"result\":"<<u(result)<<",\"expected_result\":"<<u(want_result)
        <<",\"snapshot\":\""<<got_s<<"\",\"expected_snapshot\":\""<<want_s
        <<"\",\"own\":\""<<got_o<<"\",\"expected_own\":\""<<want_o
        <<"\",\"Q4\":"<<(q?"true":"false")<<",\"C\":"<<(c?"true":"false")
        <<",\"spent_expected\":"<<unsigned(initial_C-w.C)<<",\"ok\":"<<(ok?"true":"false")<<"}\n";
    std::cout.flush();
    return ok;
}

struct Sequence {
    const char* name; Processor p; Byte initial_C; unsigned updates=0,commands=0;
    Sequence(const char* name_,Setup setup,Byte cap):name(name_),p(setup),initial_C(cap){++nseq;}
    bool init(const Want& w){return record(name,"mount",p,w,initial_C,nullptr,R::Advanced,R::Advanced);}
    bool call(const char* label,A a,Byte cut,Byte qty,Byte key,R wanted,const Want& w){
        if(++commands>16 || updates>=16){++nfailed;return false;}
        const Command cmd{a,cut,qty,key};
        const R got=p.step(cmd);
        if(got==R::Advanced){++updates;++nupdates;}
        return record(name,label,p,w,initial_C,&cmd,got,wanted);
    }
};

bool normal(){
    Sequence x("normal",Setup::Normal,3);
    return x.init(N0)
        && x.call("start_X",A::Start,0,1,0,R::Advanced,N1)
        && x.call("busy_start_atomic",A::Start,1,1,0,R::Rejected,N1)
        && x.call("claim_before_work_atomic",A::Claim,1,1,33,R::Rejected,N1)
        && x.call("work_X",A::Hold,1,0,0,R::Advanced,N2)
        && x.call("output_occupied_start_atomic",A::Start,2,1,0,R::Rejected,N2)
        && x.call("claim_X_next_cut",A::Claim,2,1,34,R::Advanced,N3)
        && x.call("duplicate_claim_atomic",A::Claim,3,1,34,R::Rejected,N3)
        && x.call("due4_pay_R_no_duplicate_finish",A::Hold,3,0,0,R::Advanced,N4)
        && x.call("start_Y",A::Start,4,1,0,R::Advanced,N5)
        && x.call("work_Y_first",A::Hold,5,0,0,R::Advanced,N6)
        && x.call("leave_keep_source_work_censor",A::Leave,6,0,0,R::Advanced,N7)
        && x.call("return_current_stock_due8_pay_X",A::Return,7,0,0,R::Advanced,N8)
        && x.call("stale_activation_not_claim",A::Claim,8,1,2,R::Rejected,N8)
        && x.call("claim_Y_fresh",A::Claim,8,1,40,R::Advanced,N9)
        && x.call("exhausted_third_start",A::Start,9,1,0,R::Rejected,N9);
}

bool nonlocal(){
    Sequence x("nonlocal",Setup::Normal,3);
    return x.init(N0)
        && x.call("leave",A::Leave,0,0,0,R::Advanced,Away1)
        && x.call("nonlocal_start_atomic",A::Start,1,1,0,R::Rejected,Away1)
        && x.call("nonlocal_claim_atomic",A::Claim,1,1,33,R::Rejected,Away1)
        && x.call("return",A::Return,1,0,0,R::Advanced,Back2);
}

bool invalid(){
    Sequence x("invalid",Setup::Normal,3);
    return x.init(N0)
        && x.call("wrong_cut",A::Start,1,1,0,R::Rejected,N0)
        && x.call("zero_quantity",A::Start,0,0,0,R::Rejected,N0)
        && x.call("excess_quantity",A::Start,0,2,0,R::Rejected,N0)
        && x.call("start_with_claim_key",A::Start,0,1,32,R::Rejected,N0)
        && x.call("empty_output_claim",A::Claim,0,1,32,R::Rejected,N0)
        && x.call("invalid_hold_quantity",A::Hold,0,1,0,R::Rejected,N0)
        && x.call("invalid_leave_key",A::Leave,0,0,1,R::Rejected,N0)
        && x.call("invalid_action",static_cast<A>(255),0,0,0,R::Rejected,N0);
}

bool no_raw(){
    Sequence x("no_raw",Setup::EmptyRaw,3);
    return x.init(NoRaw)&&x.call("insufficient_raw_atomic",A::Start,0,1,0,R::Rejected,NoRaw);
}
bool no_capacity(){
    Sequence x("no_capacity",Setup::InsufficientCapacity,1);
    return x.init(NoC)&&x.call("only_one_credit_for_work2_atomic",A::Start,0,1,0,R::Rejected,NoC);
}
bool terminal_due(){
    Sequence x("terminal_due",Setup::ZeroReserve,3);
    return x.init(Z0)
        && x.call("start_X",A::Start,0,1,0,R::Advanced,Z1)
        && x.call("work_X",A::Hold,1,0,0,R::Advanced,Z2)
        && x.call("hold_ready_no_duplicate_finish",A::Hold,2,0,0,R::Advanced,Z3)
        && x.call("legally_qualified_claim_due_first_no_rescue",A::Claim,3,1,35,R::Advanced,Z4)
        && x.call("terminal_cannot_claim",A::Claim,4,1,36,R::Rejected,Z4)
        && x.call("terminal_cannot_advance",A::Hold,4,0,0,R::Rejected,Z4);
}

int main(){
    // Stop the entire batch on its first mismatched row. Preserve partial
    // counts/output and do not retry or continue with any subsequent sequence.
    unsigned completed=0;
    if(normal()) ++completed;
    if(completed==1 && nonlocal()) ++completed;
    if(completed==2 && invalid()) ++completed;
    if(completed==3 && no_raw()) ++completed;
    if(completed==4 && no_capacity()) ++completed;
    if(completed==5 && terminal_due()) ++completed;
    const bool ok=nfailed==0&&completed==6&&nseq==6&&nupdates==15&&nrecords==41;
    std::cout<<"{\"summary\":true,\"sequences\":"<<nseq<<",\"completed\":"<<completed
        <<",\"updates\":"<<nupdates<<",\"records\":"<<nrecords<<",\"failures\":"<<nfailed
        <<",\"ok\":"<<(ok?"true":"false")<<"}\n";
    std::cout.flush();
    return ok?0:1;
}
