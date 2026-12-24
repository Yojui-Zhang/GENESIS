// LB01: paid attempts are distinct from completed, legal labeled receipts.
#include "local_recheck.hpp"
#include <array>
#include <cstdint>
#include <iostream>
#include <optional>

using Base=genesis::research::AttributeMemory<true>;
using Core=genesis::research::LocalRecheck;
constexpr unsigned cap=12;
constexpr unsigned input=1;
constexpr std::array<int,4> truth{1,-1,1,1};
static void require(bool pass) { if(!pass) throw std::logic_error("LB01 invariant"); }

static Base train() {
    Base b;
    for(unsigned x=0;x<96;++x) b.observe(x,bool(x&1));
    for(unsigned x=0;x<128;++x) require(b.predict(x)==((x&1)?1:-1));
    return b;
}
struct Attempts {
    Core core;
    std::uint8_t paid=0;
    unsigned next(bool paid_clock) const {
        // Admission is a checked paid budget, before either selector.
        if(paid>=cap) throw std::length_error("paid attempt cap");
        return paid_clock?unsigned(paid)%4:core.choose(false);
    }
    // This study's synchronous paid event has a final result or no result.
    // Caller must validate that it matches the admitted attempt.
    void settle(unsigned s,std::optional<bool> result) {
        if(paid>=cap) throw std::length_error("paid attempt cap");
        ++paid;
        if(result.has_value()) core.verify(s,input,*result);
    }
};
static_assert(sizeof(Core)==32);
static_assert(sizeof(std::uint8_t)==1);

struct Tally {
    std::array<unsigned,4> spent{},received{},missing{};
};

static bool same_core(const Core& a,const Core& b) {
    if(a.used()!=b.used()) return false;
    for(unsigned s=0;s<4;++s) {
        if(a.margin(s)!=b.margin(s)||a.reverse(s)!=b.reverse(s)) return false;
        for(unsigned x=0;x<128;++x)
            if(a.predict(s,x)!=b.predict(s,x)) return false;
    }
    return true;
}

static std::optional<bool> acquisition(bool dead,unsigned scene) {
    if(dead && scene==0) return std::nullopt;
    return truth[scene]>0;
}

static unsigned sum(const std::array<unsigned,4>& v) {
    return v[0]+v[1]+v[2]+v[3];
}

static void print_vec(const std::array<unsigned,4>& a) {
    for(unsigned i=0;i<4;++i) std::cout<<(i?"/":"")<<a[i];
}
struct Score { int ok=0,wrong=0,unknown=0,utility=0; };
static Score score(const Core& c) {
    Score result;
    for(unsigned s=0;s<4;++s) {
        const int p=c.predict(s,input);
        if(!p) ++result.unknown;
        else if(p==truth[s]) {++result.ok;++result.utility;}
        else {++result.wrong;--result.utility;}
    }
    require(result.ok+result.wrong+result.unknown==4);
    return result;
}
static void print_score(const Score& s) {
    std::cout<<s.ok<<'/'<<s.wrong<<'/'<<s.unknown<<" terminal="<<s.utility;
}
static void snapshot(const Attempts& a,const Tally& t,const char* arm) {
    std::cout<<' '<<arm<<" paid="<<unsigned(a.paid)<<" used="<<a.core.used()<<" spent_by_scene=";
    print_vec(t.spent);
    std::cout<<" received=";print_vec(t.received);
    std::cout<<" missing=";print_vec(t.missing);
    std::cout<<" outcome=";print_score(score(a.core));
}
static void bought(Attempts& a,bool paid_clock,bool dead,Tally& tally,const char* arm) {
    const unsigned s=a.next(paid_clock);
    const auto observed=acquisition(dead,s);
    a.settle(s,observed);
    ++tally.spent[s];
    if(observed.has_value()) ++tally.received[s];
    else ++tally.missing[s];
    require(a.paid==sum(tally.spent) && a.core.used()==sum(tally.received) &&
            a.paid==sum(tally.received)+sum(tally.missing));
    std::cout<<' '<<arm<<" scene="<<s<<" receipt=";
    if(observed.has_value()) std::cout<<(*observed?"+":"-");
    else std::cout<<"absent";
    std::cout<<" paid="<<unsigned(a.paid)<<" used="<<a.core.used()<<" margins=";
    for(unsigned i=0;i<4;++i) std::cout<<(i?"/":"")<<a.core.margin(i);
}
static bool next_denied(const Attempts& a,bool paid_clock) {
    try { (void)a.next(paid_clock); return false; }
    catch(const std::length_error&) { return true; }
}
static void condition(const Core& initial,bool dead) {
    Attempts d{initial},p{initial};
    Tally dt,pt;
    for(unsigned i=0;i<cap;++i) {
        std::cout<<(dead?"dead0":"complete")<<" step="<<i;
        bought(d,false,dead,dt,"D");
        bought(p,true,dead,pt,"P");
        std::cout<<'\n';
        if(!dead) require(same_core(d.core,p.core));
    }
    require(d.paid==cap&&p.paid==cap&&next_denied(d,false)&&next_denied(p,true));
    const bool native_d_at_cap=dead ? d.core.choose(false)==0 : [&]{
        try { (void)d.core.choose(false); return false; }
        catch(const std::length_error&) { return true; }
    }();
    require(native_d_at_cap);
    if(dead) {
        require(dt.spent==std::array<unsigned,4>{12,0,0,0} &&
                d.core.used()==0 && same_core(d.core,initial));
        require(pt.spent==std::array<unsigned,4>{3,3,3,3} &&
                pt.received==std::array<unsigned,4>{0,3,3,3} &&
                pt.missing==std::array<unsigned,4>{3,0,0,0} && p.core.used()==9);
        require(p.core.margin(0)==0 && p.core.margin(1)==-3 &&
                p.core.margin(2)==3 && p.core.margin(3)==3);
        require(!d.core.reverse(1) && p.core.reverse(1));
        require(score(d.core).ok==3 && score(d.core).wrong==1 &&
                score(p.core).ok==4 && score(p.core).wrong==0);
    } else {
        require(dt.spent==std::array<unsigned,4>{3,3,3,3} && dt.spent==pt.spent &&
                d.core.used()==cap && p.core.used()==cap &&
                sum(dt.missing)==0 && sum(pt.missing)==0 &&
                same_core(d.core,p.core) && score(d.core).ok==4);
    }
    std::cout<<(dead?"dead0":"complete")<<" final";
    snapshot(d,dt,"D");snapshot(p,pt,"P");
    std::cout<<" 13th_paid_denied=2/2 native_D_next="<<(dead?"0 (not authority)":"denied")
             << (!dead?" same_core_each_step=12/12":"") <<'\n';
}

// Deliberate misuse: present no observation as a negative label twice.
static void fabricated_negative(const Core& initial) {
    Core bad=initial,safe=initial;
    unsigned paid=0;
    for(unsigned i=0;i<2;++i) {
        ++paid; // an attempted acquisition with no label, in either arm
        bad.verify(0,input,false);
    }
    require(bad.used()==2 && bad.margin(0)==-2 && bad.reverse(0) &&
            bad.predict(0,input)==-1 && safe.used()==0 && safe.margin(0)==0 &&
            !safe.reverse(0) && safe.predict(0,input)==1);
    std::cout<<"illegal_imputation paid="<<paid<<" real_receipts=0 safe=used"
             <<safe.used()<<" margin0="<<safe.margin(0)<<" pred0="<<safe.predict(0,input)
             <<" fake=used"<<bad.used()<<" margin0="<<bad.margin(0)<<" pred0="<<bad.predict(0,input)
             <<" (not an authorized receipt)\n";
}
int main() {
    Core initial(train());
    std::cout<<"core_bytes="<<sizeof(Core)<<" core_plus_paid_bytes="<<sizeof(Attempts)
             <<" paid_counter_bytes="<<sizeof(std::uint8_t)<<" full-domain-base=128/128\n";
    std::cout<<"no_buy baseline=";print_score(score(initial));std::cout<<" fee=0\n";
    condition(initial,false);
    condition(initial,true);
    fabricated_negative(initial);
}
