#include "local_recheck.hpp"
#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <stdexcept>

using Base=genesis::research::AttributeMemory<true>;
using Original=genesis::research::LocalRecheck;
using Word=std::uint32_t;
using Bytes=std::array<std::uint8_t,3>;
using Magnitude=std::array<unsigned,4>;
constexpr unsigned limit=12, ranks=1820;
static void need(bool v) { if(!v) throw std::logic_error("LC01 invariant"); }

struct State {
    std::array<int,4> margin{};
    unsigned used=0,paid=0;
};
static bool equal(const State& a,const State& b) {
    return a.margin==b.margin&&a.used==b.used&&a.paid==b.paid;
}
static unsigned choose(unsigned n,unsigned k) {
    unsigned out=1;
    for(unsigned i=1;i<=k;++i) out=out*(n-k+i)/i;
    return out;
}
static unsigned rank(const Magnitude& a) {
    unsigned result=0,left=limit;
    for(unsigned i=0;i<4;++i) {
        if(a[i]>left) throw std::invalid_argument("magnitude");
        const unsigned k=3-i;
        for(unsigned v=0;v<a[i];++v) result+=choose(left-v+k,k);
        left-=a[i];
    }
    return result;
}
static Magnitude unrank(unsigned r) {
    if(r>=ranks) throw std::invalid_argument("rank");
    Magnitude result{};
    unsigned left=limit;
    for(unsigned i=0;i<4;++i) {
        const unsigned k=3-i;
        unsigned v=0;
        for(;;++v) {
            need(v<=left);
            const unsigned block=choose(left-v+k,k);
            if(r<block) break;
            r-=block;
        }
        result[i]=v;left-=v;
    }
    need(r==0);
    return result;
}
static Word word(Bytes b) {
    return Word(b[0]) | (Word(b[1])<<8) | (Word(b[2])<<16);
}
static Bytes bytes(Word p) {
    need(p< (Word{1}<<24));
    return {std::uint8_t(p&255),std::uint8_t((p>>8)&255),std::uint8_t((p>>16)&255)};
}
static Magnitude validate(const State& s) {
    if(s.used>s.paid||s.paid>limit) throw std::invalid_argument("counter");
    Magnitude a{};
    unsigned total=0;
    for(unsigned i=0;i<4;++i) {
        if(s.margin[i]<-int(limit)||s.margin[i]>int(limit))
            throw std::invalid_argument("margin range");
        a[i]=unsigned(s.margin[i]<0?-s.margin[i]:s.margin[i]);
        total+=a[i];
    }
    if(total>s.used) throw std::invalid_argument("support sum");
    return a;
}
static Bytes encode(const State& s) {
    const auto a=validate(s);
    Word signs=0;
    for(unsigned i=0;i<4;++i) if(s.margin[i]<0) signs|=Word{1}<<i;
    return bytes(Word(rank(a))|(signs<<11)|(Word(s.used)<<15)|(Word(s.paid)<<19));
}
static State decode(Bytes b) {
    const Word p=word(b);
    if(p>>23) throw std::invalid_argument("reserved bit");
    const auto a=unrank(unsigned(p&2047));
    const Word signs=(p>>11)&15;
    State s{};
    s.used=(p>>15)&15;
    s.paid=(p>>19)&15;
    for(unsigned i=0;i<4;++i) {
        const bool negative=(signs&(Word{1}<<i))!=0;
        if(negative&&!a[i]) throw std::invalid_argument("negative zero");
        s.margin[i]=negative?-int(a[i]):int(a[i]);
    }
    (void)validate(s);
    return s;
}
template<class C> static void bad_encoding(C c) {
    bool caught=false;
    try { c(); } catch(const std::invalid_argument&) { caught=true; }
    need(caught);
}

static void codec() {
    unsigned mag_count=0,signed_count=0,bad_zero=0,counters=0;
    for(unsigned a=0;a<=12;++a)
    for(unsigned b=0;b<=12-a;++b)
    for(unsigned c=0;c<=12-a-b;++c)
    for(unsigned d=0;d<=12-a-b-c;++d) {
        const Magnitude m{a,b,c,d};
        const unsigned idx=mag_count++;
        need(rank(m)==idx && unrank(idx)==m);
        const unsigned sum=a+b+c+d;
        for(unsigned sign=0;sign<16;++sign) {
            bool invalid=false;
            for(unsigned i=0;i<4;++i) if(m[i]==0&&(sign&(1u<<i))) invalid=true;
            if(invalid) {
                const auto bits=bytes(idx|(Word(sign)<<11)|(Word{12}<<15)|(Word{12}<<19));
                bad_encoding([&]{(void)decode(bits);});++bad_zero;continue;
            }
            ++signed_count;
            State s{};
            for(unsigned i=0;i<4;++i) s.margin[i]=(sign&(1u<<i))?-int(m[i]):int(m[i]);
            for(unsigned u=sum;u<=12;++u)
            for(unsigned pay=u;pay<=12;++pay) {
                s.used=u;s.paid=pay;
                const Bytes expect=bytes(idx|(Word(sign)<<11)|(Word(u)<<15)|(Word(pay)<<19));
                const auto encoded=encode(s);
                need(encoded==expect && equal(decode(encoded),s) && encode(decode(expect))==expect);
                ++counters;
            }
        }
    }
    need(mag_count==1820&&signed_count==16641&&bad_zero==12479&&counters==139139);
    unsigned bad_rank=0;
    for(unsigned i=1820;i<2048;++i) {
        bad_encoding([&]{(void)decode(bytes(i));});++bad_rank;
    }
    // Fixed malformed exemplars, not an all-24-bit scan.
    unsigned raw_bad=0,encode_bad=0;
    for(Word w:{Word{1}<<23, Word{1}<<15,Word{13}<<19,
                (Word{13}<<15)|(Word{13}<<19),Word{1}}) {
        bad_encoding([&]{(void)decode(bytes(w));});++raw_bad;
    }
    for(const State s:{State{{13,0,0,0},12,12},
                      State{{std::numeric_limits<int>::min(),0,0,0},12,12},
                      State{{1,0,0,0},0,0},State{{0,0,0,0},1,0},
                      State{{0,0,0,0},0,13}}) {
        bad_encoding([&]{(void)encode(s);});++encode_bad;
    }
    need(raw_bad==5&&encode_bad==5&&bad_rank==228);
    std::cout<<"codec magnitude="<<mag_count<<" signed="<<signed_count<<" counters="<<counters
             <<" negative_zero_rejected="<<bad_zero<<" unused_rank_rejected="<<bad_rank
             <<" fixed_raw_rejected="<<raw_bad<<" fixed_encode_rejected="<<encode_bad<<'\n';
}

struct Reading {unsigned x;bool positive;};
using Result=std::optional<Reading>;
static void admission(unsigned site,unsigned paid) {
    if(site>=4) throw std::out_of_range("scene");
    if(paid>=limit) throw std::length_error("paid cap");
}

// One already authorized, synchronously settled synthetic paid event only.
// No authority verification, callback replay, async request, or file codec.
struct Compact {
    Base base;
    Bytes packed{};
    State state() const {return decode(packed);}
    explicit Compact(const Base& b):base(b){}
    unsigned next() const { const auto p=state().paid; if(p>=limit) throw std::length_error("paid cap");return p%4; }
    bool reverse(unsigned site,bool latest) const {
        if(site>=4) throw std::out_of_range("scene");
        const auto v=state().margin[site];
        return latest?v<0:2*v+3<0;
    }
    int predict(unsigned site,unsigned x,bool latest) const {
        return base.predict(x)*(reverse(site,latest)?-1:1);
    }
    template<class Read> void buy(unsigned site,bool latest,Read read) {
        State s=state();
        admission(site,s.paid);
        ++s.paid;
        packed=encode(s); // known paid event precedes read, never refund for missing
        const Result r=read();
        if(!r) return;
        const int support=base.predict(r->x)*(r->positive?1:-1); // throws on malformed x
        s.margin[site]=latest?support:s.margin[site]+support;
        ++s.used;
        packed=encode(s);
    }
};
struct Reference {
    Original core;
    std::uint8_t paid=0;
    explicit Reference(const Base& b):core(b){}
    State state() const {
        State s;
        for(unsigned i=0;i<4;++i) s.margin[i]=core.margin(i);
        s.used=core.used();s.paid=paid;return s;
    }
    unsigned next() const {if(paid>=limit) throw std::length_error("paid cap");return paid%4;}
    bool reverse(unsigned s,bool latest) const {return core.reverse(s,latest);}
    int predict(unsigned s,unsigned x,bool latest) const {return core.predict(s,x,latest);}
    template<class Read> void buy(unsigned site,bool latest,Read read) {
        admission(site,paid);
        ++paid;
        const Result r=read();
        if(r) core.verify(site,r->x,r->positive,latest);
    }
};
static_assert(sizeof(Base)==29&&sizeof(Bytes)==3&&sizeof(Compact)==32);
static_assert(sizeof(Original)==32&&sizeof(Reference)==33);
static void compare(const Compact& c,const Reference& r) {
    need(equal(c.state(),r.state()));
    for(unsigned s=0;s<4;++s) for(bool latest:{false,true}) {
        need(c.reverse(s,latest)==r.reverse(s,latest));
        for(unsigned x=0;x<128;++x) need(c.predict(s,x,latest)==r.predict(s,x,latest));
    }
}
static unsigned paired_steps=0;
static void step(Compact& c,Reference& ref,unsigned site,bool latest,Result read,const char* name) {
    const auto before=c.state();
    unsigned ca=0,ra=0;
    c.buy(site,latest,[&]{++ca;need(c.state().paid==before.paid+1&&c.state().used==before.used);return read;});
    ref.buy(site,latest,[&]{++ra;need(ref.state().paid==before.paid+1&&ref.state().used==before.used);return read;});
    need(ca==1&&ra==1);
    compare(c,ref);
    const auto s=c.state();
    if(!read) need(s.margin==before.margin&&s.used==before.used);
    need(s.used==before.used+(read?1:0)&&s.paid==before.paid+1);
    ++paired_steps;
    std::cout<<name<<" paid="<<s.paid<<" used="<<s.used<<" site="<<site
             <<" receipt="<<(read?(read->positive?"+":"-"):"missing")
             <<" latest="<<latest<<" margin=";
    for(unsigned i=0;i<4;++i) std::cout<<(i?"/":"")<<s.margin[i];
    std::cout<<'\n';
}
static void cap_test(Compact& c,Reference& r) {
    const auto prev=c.state();
    const auto unused=[]()->Result {throw std::logic_error("overcap callback");};
    bool a=false,b=false;
    try{c.buy(0,false,unused);}catch(const std::length_error&){a=true;}
    try{r.buy(0,false,unused);}catch(const std::length_error&){b=true;}
    need(a&&b&&equal(c.state(),prev)&&equal(r.state(),prev));
}
static constexpr std::array<int,4> truth{1,-1,1,1};
static void flow(const Base& base,bool dead) {
    Compact c(base);Reference r(base);
    std::array<unsigned,4> got{},spent{};
    for(unsigned i=0;i<limit;++i) {
        const unsigned s=c.next();
        need(s==r.next()&&s==i%4);++spent[s];
        const Result read=dead&&s==0?Result{}:Result{Reading{1,truth[s]>0}};
        if(read) ++got[s];
        step(c,r,s,false,read,dead?"dead0":"complete");
    }
    cap_test(c,r);
    unsigned correct=0,wrong=0,unknown=0;
    for(unsigned s=0;s<4;++s) {
        const int p=c.predict(s,1,false);
        if(!p) ++unknown;else if(p==truth[s]) ++correct;else ++wrong;
    }
    need(spent==std::array<unsigned,4>{3,3,3,3}&&
         got==(dead?std::array<unsigned,4>{0,3,3,3}:spent)&&
         c.state().used==(dead?9u:12u)&&correct==4&&wrong==0&&unknown==0);
    std::cout<<(dead?"dead0":"complete")<<" full paid=12 used="<<c.state().used
             <<" missing="<<12-c.state().used<<" terminal="<<correct<<'/'<<wrong<<'/'<<unknown
             <<" 13th pre-read/reject=2/2\n";
}
static void extremes(const Base& base) {
    for(bool positive:{true,false}) {
        Compact c(base);Reference r(base);
        unsigned site=positive?0:1;
        for(unsigned i=0;i<limit;++i) step(c,r,site,false,Reading{1,positive},positive?"max_plus":"max_minus");
        need(c.state().margin[site]==(positive?12:-12));
        cap_test(c,r);
    }
}
static void latest_and_unknown(const Base& base) {
    Compact c(base);Reference r(base);
    step(c,r,2,false,Reading{1,true},"replace");
    step(c,r,2,false,Reading{1,true},"replace");
    need(c.state().margin[2]==2);
    step(c,r,2,true,Reading{1,false},"replace");need(c.state().margin[2]==-1);
    step(c,r,2,true,{},"replace");need(c.state().margin[2]==-1);
    step(c,r,2,true,Reading{1,true},"replace");need(c.state().margin[2]==1);
    Base unknown;
    for(unsigned i=0;i<96;++i) unknown.observe(0,true);
    for(unsigned x=0;x<128;++x) need(unknown.predict(x)==0);
    Compact u(unknown);Reference v(unknown);
    step(u,v,2,false,Reading{1,false},"unknown");
    step(u,v,2,true,{},"unknown");
    step(u,v,2,true,Reading{1,true},"unknown");
    const auto s=u.state();
    need(s.paid==3&&s.used==2&&s.margin==std::array<int,4>{0,0,0,0});
}
static void scope(const Base& base) {
    Compact c(base);Reference r(base);
    const auto unused=[]()->Result {throw std::logic_error("bad scene callback");};
    bool a=false,b=false;
    try{c.buy(4,false,unused);}catch(const std::out_of_range&){a=true;}
    try{r.buy(4,false,unused);}catch(const std::out_of_range&){b=true;}
    need(a&&b&&equal(c.state(),State{})&&equal(r.state(),State{}));
    a=b=false;
    try{c.buy(0,false,[&]()->Result {need(c.state().paid==1);return Reading{128,false};});}
    catch(const std::out_of_range&){a=true;}
    try{r.buy(0,false,[&]()->Result {need(r.state().paid==1);return Reading{128,false};});}
    catch(const std::out_of_range&){b=true;}
    need(a&&b&&equal(c.state(),State{{0,0,0,0},0,1}));
    compare(c,r);
    std::cout<<"bad scene unpaid/uncalled; bad x already paid=1 used=0; no label\n";
    step(c,r,1,false,Reading{1,false},"new_paid");
}
int main() {
    std::cout<<"base="<<sizeof(Base)<<" bytes="<<sizeof(Bytes)<<" compact="<<sizeof(Compact)
             <<" reference="<<sizeof(Reference)<<" decoded_state="<<sizeof(State)
             <<" magnitudes="<<sizeof(Magnitude)<<" reading="<<sizeof(Reading)<<'\n';
    codec();
    Base base;
    for(unsigned x=0;x<96;++x) base.observe(x,bool(x&1));
    for(unsigned x=0;x<128;++x) need(base.predict(x)==((x&1)?1:-1));
    flow(base,false);flow(base,true);
    extremes(base);latest_and_unknown(base);scope(base);
    need(paired_steps==57);
    std::cout<<"native paired successful buys="<<paired_steps
             <<" full_view_equal=57/57 no true root or training sample expansion\n";
}
