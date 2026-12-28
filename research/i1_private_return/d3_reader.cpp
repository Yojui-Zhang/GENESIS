// D3 passive-only private participant. The supervisor sends one projected event
// at a time. No root identifiers, clocks, scores, files, or unseen replies.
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
enum Mode : unsigned { Full, Clear, Recent2, Last2Valid, LastSource, Sum, Analytic };
constexpr std::string_view modes[] = {"full","clear","recent2","last2_valid","last_source","sum","analytic"};
using Byte = std::uint8_t;
constexpr Byte absent = 2;
constexpr int slots = 4;
constexpr int width = 20; // v, mode, 4 x(tag, claim A, claim B), 4 counts, 2 history records
struct State {
    std::array<Byte, width> b{};
    explicit State(Mode m) {
        b[0] = 1; b[1] = static_cast<Byte>(m);
        for (int i = 0; i < slots; ++i) b[2+3*i+1] = b[2+3*i+2] = absent;
    }
    Mode mode() const { return static_cast<Mode>(b[1]); }
    int active() const {
        int n = 0;
        for (int i = 0; i < slots; ++i) n += (b[2+3*i] >= 3);
        return n;
    }
};
static_assert(sizeof(State) == width);
constexpr unsigned retained_bytes = sizeof(State) + sizeof(bool); // process load gating

void require(bool x) { if (!x) throw std::invalid_argument("invalid event/state"); }
bool end(std::istringstream& in) { std::string extra; return !(in >> extra); }
bool tag_ok(int s, int g) { return s >= 0 && s < slots && (g == 0 || g == 1); }
bool evidence_ok(Byte e) { return e == 0 || e == 5 || e == 6 || e == 9 || e == 10; }
using Counts = std::array<unsigned,4>; // A succeeded, A failed, B succeeded, B failed
void add(Counts& c, Byte e) {
    if (!e) return;
    for (unsigned i = 0; i < 2; ++i) {
        auto v = (e >> (i*2)) & 3;
        if (v) ++c[2*i + (v == 1)]; // 1 incorrect, 2 correct
    }
}
Counts counts(const State& s) {
    Counts c{};
    if (s.mode() == Recent2 || s.mode() == Last2Valid) {
        add(c,s.b[18]); add(c,s.b[19]);
    } else {
        for (unsigned i=0; i<4; ++i) c[i] = s.b[14+i];
    }
    return c;
}
void validate(const State& s, Mode mode) {
    require(s.b[0] == 1 && s.b[1] == mode);
    for (int i = 0; i < slots; ++i) {
        int k = 2+3*i;
        require(s.b[k] <= 4);
        auto a=s.b[k+1], b=s.b[k+2];
        if (s.b[k] < 3) require(a == absent && b == absent);
        else require((a < 2 && b < 2) || (a == absent && b == absent));
    }
    require(s.active() <= 2);
    require(evidence_ok(s.b[18]) && evidence_ok(s.b[19]));
    if (mode != Recent2 && mode != Last2Valid) require(s.b[18] == 0 && s.b[19] == 0);
    if (mode == Recent2 || mode == Last2Valid || mode == Clear) {
        for (int i = 14; i < 18; ++i) require(s.b[i] == 0);
    } else {
        unsigned a = unsigned(s.b[14])+s.b[15], b=unsigned(s.b[16])+s.b[17];
        // In D3 only both-source matched receipts are ever learned.
        require(a == b && a <= (mode == LastSource ? 1u : 18u));
    }
}
void learn(State& s, Byte evidence) {
    if (s.mode() == Recent2 || (s.mode() == Last2Valid && evidence)) {
        s.b[19] = s.b[18]; s.b[18] = evidence;
    } else if (evidence && s.mode() != Clear && s.mode() != Last2Valid) {
        auto c=counts(s);
        if (s.mode() == LastSource) c={0,0,0,0};
        add(c,evidence);
        for (unsigned i=0; i<4; ++i) {
            require(c[i] <= 18);
            s.b[14+i]=static_cast<Byte>(c[i]);
        }
    }
}
struct Prediction { int hard; double p; int prefers; };
Prediction predict(const State& s, int a, int b) {
    auto c=counts(s);
    int ds=int(c[0])-int(c[2]), df=int(c[1])-int(c[3]);
    double odds;
    if (s.mode() == Sum) {
        odds=std::pow(3.,ds);
    } else if (s.mode() == Analytic) {
        odds=std::pow(1.5,int(c[0])) * std::pow(.5,int(c[1])) /
             (std::pow(1.5,int(c[2])) * std::pow(.5,int(c[3])));
    } else {
        odds=std::exp(ds*std::log(1.5)+df*std::log(.5));
    }
    double h = odds/(1.+odds); // posterior that A is the good source
    int pref = std::abs(h-.5) <= 1e-12 ? -1 : int(h < .5);
    double p=.5;
    if (a >= 0 && b >= 0) {
        if (a == b) p = a ? .75 : .25;
        else {
            // Conditional on opposite reports, the good source reports
            // Z correctly with .75 and the weak source with .25.
            double pa=.25+.5*h;
            p=a ? pa : 1.-pa;
        }
    }
    return {std::abs(p-.5)<=1e-12 ? -1 : int(p>.5), p, pref};
}
std::string encode(const State& s) {
    constexpr char hex[]="0123456789abcdef";
    std::string out;
    out.reserve(2*width);
    for (auto x:s.b) { out+=hex[x>>4]; out+=hex[x&15]; }
    return out;
}
int nibble(char c) {
    if (c >= '0' && c <= '9') return c-'0';
    if (c >= 'a' && c <= 'f') return c-'a'+10;
    throw std::invalid_argument("hex");
}
State decode(const std::string& hex, Mode m) {
    require(hex.size() == 2*width);
    State next(m);
    for (int i=0; i<width; ++i) next.b[i]=static_cast<Byte>(16*nibble(hex[2*i])+nibble(hex[2*i+1]));
    validate(next,m);
    return next;
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    unsigned i=0;
    while (i < sizeof(modes)/sizeof(modes[0]) && modes[i]!=argv[1]) ++i;
    if (i == sizeof(modes)/sizeof(modes[0])) return 2;
    Mode mode=static_cast<Mode>(i);
    State state(mode);
    bool pristine=true; // loading is only legal into a fresh process
    std::string line;
    while (std::getline(std::cin,line)) {
        try {
            require(line.size() <= 96);
            std::istringstream in(line);
            std::string op;
            require(bool(in>>op));
            auto next=state; // reject atomically
            if (op == "S") {
                require(end(in));
                std::cout<<"S "<<encode(state)<<' '<<retained_bytes<<std::endl;
                continue;
            } else if (op == "L") {
                std::string hex;
                require(pristine && bool(in>>hex) && end(in));
                next=decode(hex,mode);
            } else if (op == "N") {
                require(end(in));
                learn(next,0);
            } else if (op == "O") {
                int slot,gen,a,b,lease;
                require(bool(in>>slot>>gen>>a>>b>>lease) && end(in));
                require(tag_ok(slot,gen) && (lease==1 || lease==2) &&
                        ((a>=0 && a<2 && b>=0 && b<2) || (a==-1 && b==-1)));
                int k=2+3*slot;
                require(next.b[k] < 3 && next.b[k] != Byte(1+gen) && next.active() < 2);
                auto p=predict(state,a,b); // before current observation becomes old history
                next.b[k]=Byte(3+gen);
                next.b[k+1]=a==-1?absent:Byte(a);
                next.b[k+2]=b==-1?absent:Byte(b);
                learn(next,0);
                validate(next,mode);
                state=next; pristine=false;
                std::cout<<"P "<<p.hard<<' '<<std::setprecision(17)<<p.p<<' '<<p.prefers<<std::endl;
                continue;
            } else if (op == "R" || op == "E") {
                int slot,gen,actual=-1;
                require(bool(in>>slot>>gen));
                if (op=="R") require(bool(in>>actual) && (actual==0 || actual==1));
                require(end(in) && tag_ok(slot,gen));
                int k=2+3*slot;
                require(next.b[k] == Byte(3+gen));
                Byte evidence=0;
                if (op=="R" && next.b[k+1]!=absent)
                    evidence=Byte((next.b[k+1]==actual?2:1) | ((next.b[k+2]==actual?2:1)<<2));
                learn(next,evidence);
                next.b[k]=Byte(1+gen); next.b[k+1]=next.b[k+2]=absent;
                validate(next,mode);
                state=next; pristine=false;
                std::cout<<"OK "<<int(bool(evidence))<<std::endl;
                continue;
            } else {
                require(false);
            }
            validate(next,mode);
            state=next; pristine=false;
            std::cout<<"OK 0"<<std::endl;
        } catch (const std::exception&) {
            std::cout<<"X"<<std::endl;
        }
    }
    return std::cin.eof()?0:3;
}
