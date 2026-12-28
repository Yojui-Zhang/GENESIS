// One paid query, one private outcome, no world or hidden mechanism input.
// D3's fixed-size slot, alternating tag and atomic update approach retained.
#include <array>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {
using Byte = std::uint8_t;
enum Policy : Byte { Short, Full, Analytic, Last, Clear, FixedA, FixedB, Uniform, Retry, None };
constexpr std::string_view policies[] = {"short", "full", "full_analytic", "last_source",
                                          "clear", "fixed_a", "fixed_b", "uniform", "retry", "none"};
constexpr Byte absent = 2, no_wait = 255;
struct Slot { Byte tag{}, kind{}, source{absent}, a{absent}, b{absent}; };
struct Evidence { Byte kind{}, a{}, b{}; }; // 0 missing, 1 mismatch, 2 match
using Counts = std::array<Byte,8>; // 2 types x 2 sources x match/mismatch
struct State {
    Byte mode{}, waiting{no_wait}, last_source{absent}, last_failed{};
    std::array<Slot,4> slots{};
    Counts all{};
    std::array<Evidence,2> recent{};
    explicit State(Policy p) : mode(p) {}
    unsigned active() const {
        unsigned n=0;
        for (const auto& s:slots) n += s.tag>=3;
        return n;
    }
};
static_assert(sizeof(Slot)==5 && sizeof(Evidence)==3);
static_assert(sizeof(State)==38 && sizeof(State)*2<=256);

void require(bool b) { if (!b) throw std::invalid_argument("invalid private event"); }
bool end(std::istringstream& in) { std::string extra; return !(in>>extra); }
bool valid_tag(int s,int g) { return s>=0 && s<4 && (g==0 || g==1); }
bool bit(int v) { return v==0 || v==1; }
bool cumulative(const State& s) { return s.mode==Full || s.mode==Analytic; }

Counts add(Counts c, Evidence e) {
    require(e.kind<=1 && e.a<=2 && e.b<=2);
    for (unsigned q=0;q<2;++q) {
        auto v=q?e.b:e.a;
        if (v) {
            auto& j=c[4*e.kind+2*q+(v==1)];
            require(j<18);
            ++j;
        }
    }
    return c;
}
Counts counts(const State& s) {
    if (cumulative(s)) return s.all;
    Counts c{};
    if (s.mode!=Clear) for (const auto& e:s.recent) c=add(c,e);
    return c;
}
void learn(State& s,Evidence e) {
    if ((!e.a && !e.b) || s.mode==Clear) return;
    if (cumulative(s)) {
        s.all=add(s.all,e);
    } else if (s.mode==Last) {
        if (e.a) s.recent[0]={e.kind,e.a,0};
        if (e.b) s.recent[1]={e.kind,0,e.b};
    } else {
        s.recent[1]=s.recent[0];
        s.recent[0]=e;
    }
}
double posterior(const State& s) {
    auto c=counts(s);
    constexpr double ratios[]={1.5,.5,1.25,.75};
    double x=0, a=1, b=1;
    for (unsigned kind=0;kind<2;++kind) {
        for (unsigned v=0;v<2;++v) {
            const auto i=4*kind+v;
            const double ratio=ratios[2*kind+v];
            if (s.mode==Analytic) {
                a*=std::pow(ratio,c[i]);
                b*=std::pow(ratio,c[i+2]);
            } else {
                x+=(int(c[i])-int(c[i+2]))*std::log(ratio);
            }
        }
    }
    const double odds=s.mode==Analytic?a/b:std::exp(x);
    return odds/(1.+odds);
}
int choose(const State& s,int coin) {
    if (s.mode==None) return -1;
    if (s.mode==FixedA) return 0;
    if (s.mode==FixedB) return 1;
    if (s.mode==Uniform) return coin;
    if (s.mode==Retry) {
        if (s.last_source==absent) return coin;
        return s.last_failed?s.last_source:1-s.last_source;
    }
    const double h=posterior(s);
    return std::abs(h-.5)<=1e-12?coin:int(h<.5);
}
Slot& opened(State& s,int slot,int gen,int lease,Byte kind) {
    require(s.waiting==no_wait && valid_tag(slot,gen) && (lease==1 || lease==2));
    Slot& x=s.slots[slot];
    require(x.tag<3 && x.tag!=1+gen && s.active()<2);
    x=Slot{};
    x.tag=Byte(3+gen);
    x.kind=kind;
    return x;
}
std::string snapshot(const State& s) {
    // All fields are byte-aligned fixed sizes; no external history or pointers.
    constexpr char hex[]="0123456789abcdef";
    const auto* bytes=reinterpret_cast<const unsigned char*>(&s);
    std::string out;
    for (unsigned i=0;i<sizeof(State);++i) {
        out+=hex[bytes[i]>>4]; out+=hex[bytes[i]&15];
    }
    return out;
}
void prediction(int hard,double p) {
    std::cout<<"P "<<hard<<' '<<std::setprecision(17)<<p<<std::endl;
}
} // namespace

int main(int argc,char** argv) {
    if (argc!=2) return 2;
    unsigned m=0;
    while (m<sizeof(policies)/sizeof(policies[0]) && policies[m]!=argv[1]) ++m;
    if (m==sizeof(policies)/sizeof(policies[0])) return 2;
    State state(static_cast<Policy>(m));
    std::string line;
    while (std::getline(std::cin,line)) {
        try {
            require(line.size()<=96);
            std::istringstream in(line);
            std::string op;
            require(bool(in>>op));
            auto next=state;
            if (op=="S") {
                require(end(in));
                std::cout<<"S "<<snapshot(state)<<' '<<sizeof(State)<<std::endl;
                continue;
            }
            if (op=="W") {
                int slot,gen,a,b,lease;
                require(bool(in>>slot>>gen>>a>>b>>lease) && end(in) && bit(a) && bit(b));
                auto& x=opened(next,slot,gen,lease,0);
                x.a=Byte(a);x.b=Byte(b);
            } else if (op=="N") {
                require(next.waiting==no_wait && end(in));
            } else if (op=="Q") {
                int slot,gen,lease,coin;
                require(bool(in>>slot>>gen>>lease>>coin) && end(in) && bit(coin));
                auto& x=opened(next,slot,gen,lease,1);
                const auto q=choose(state,coin);
                if (q>=0) { x.source=Byte(q); next.waiting=Byte(slot); }
                state=next;
                if (q<0) std::cout<<"Q -1 -1 0.5"<<std::endl;
                else std::cout<<"Q "<<q<<std::endl;
                continue;
            } else if (op=="C") {
                int slot,gen,q,v; char kind;
                require(bool(in>>slot>>gen>>q>>kind>>v) && end(in) && valid_tag(slot,gen) &&
                        bit(q) && next.waiting==slot);
                auto& x=next.slots[slot];
                require(x.tag==3+gen && x.kind==1 && x.source==q &&
                        ((kind=='V' && bit(v)) || ((kind=='R' || kind=='T') && v==-1)));
                if (kind=='V') { if (q==0) x.a=Byte(v); else x.b=Byte(v); }
                next.waiting=no_wait;
                next.last_source=Byte(q); next.last_failed=Byte(kind!='V');
                const double h=posterior(state), useful=.5+(q==0?h:1.-h)/8.;
                state=next;
                prediction(v,v<0?.5:v?useful:1.-useful);
                continue;
            } else if (op=="R" || op=="E") {
                int slot,gen,actual=-1;
                require(next.waiting==no_wait && bool(in>>slot>>gen) && valid_tag(slot,gen));
                if (op=="R") require(bool(in>>actual) && bit(actual));
                require(end(in));
                auto& x=next.slots[slot];
                require(x.tag==3+gen);
                Evidence e{x.kind,0,0};
                if (op=="R") {
                    if (x.a!=absent) e.a=Byte(x.a==actual?2:1);
                    if (x.b!=absent) e.b=Byte(x.b==actual?2:1);
                }
                learn(next,e);
                x=Slot{}; x.tag=Byte(1+gen);
                state=next;
                std::cout<<"OK "<<int(e.a!=0 || e.b!=0)<<std::endl;
                continue;
            } else {
                require(false);
            }
            state=next;
            std::cout<<"OK 0"<<std::endl;
        } catch (const std::exception&) {
            std::cout<<"X"<<std::endl;
        }
    }
    return std::cin.eof()?0:3;
}
