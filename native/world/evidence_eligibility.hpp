#pragma once
// L06: exact rational inequalities of the known A0 ruler; no world or old data access.
#include "active_gain.hpp"
namespace evidence_eligibility {
using namespace active_gain;
struct R{int64_t n,d;};
inline R rat(int64_t n,int64_t d){return d<0?R{-n,-d}:R{n,d};}
inline bool less(R a,R b){return a.n*b.d<b.n*a.d;}
inline R neg(R a){return {-a.n,a.d};}
inline R scale(R a,int k){return {a.n*k,a.d};}
inline R minR(R a,R b){return less(a,b)?a:b;}
inline R maxR(R a,R b){return less(a,b)?b:a;}
struct RS{R lo,hi;bool valid;};
using Support=std::array<RS,2>;
struct Band{int D8,lo2,hi2;bool used;};
inline constexpr Support prior{{{{-4,1},{-1,8},true},{{1,8},{4,1},true}}};
// With the registered integer force/position bounds denominator is <=2048, hence an
// IEEE binary64 significand times the integer denominator is exact in binary80 (>=64 bits).
static_assert(std::numeric_limits<long double>::digits>=64,"directed exact-bound arithmetic needs wide audit ABI");
inline double directed(R a,bool upper){
    double v=double(a.n)/double(a.d);
    long double product=static_cast<long double>(v)*a.d;
    if(upper?product<a.n:product>a.n)v=std::nextafter(v,upper?std::numeric_limits<double>::infinity():-std::numeric_limits<double>::infinity());
    return v;
}
inline double directed10(double a,bool upper){
    const long double exact=static_cast<long double>(a)*10;
    double v=static_cast<double>(exact);
    if(upper?v<exact:v>exact)v=std::nextafter(v,upper?std::numeric_limits<double>::infinity():-std::numeric_limits<double>::infinity());
    return v;
}
inline G encode(const Support&s){
    G g{};g[33]=1;for(int k=0;k<2;++k)if(s[k].valid){g[32]|=U(1<<k);put(g.data()+16*k,directed(s[k].lo,false));put(g.data()+16*k+8,directed(s[k].hi,true));}return g;
}
inline bool legalQ(int q){return q>=-1&&q<=3000;}
inline Support intersect(Support s,const Band* b,int n){
    for(auto&h:s)for(int x=0;x<n;++x)for(int y=0;y<n;++y)if(b[x].used&&b[y].used){
        int k=b[x].D8-b[y].D8,w=4*(b[y].hi2-b[x].lo2);
        // k==0 with inconsistent receipt bands means empty support.
        if(k>0)h.hi=minR(h.hi,rat(w,k));else if(k<0)h.lo=maxR(h.lo,rat(w,k));else if(w<0)h.valid=false;
        if(less(h.hi,h.lo))h.valid=false;
    }
    return s;
}
inline Band band(int q,int D){return {D,std::max(0,2*q-1),std::min(6000,2*q+1),q>=0};}
inline void magnitude(const Support&s,R&lo,R&hi){
    lo={4,1};hi={1,8};
    if(s[0].valid){lo=minR(lo,neg(s[0].hi));hi=maxR(hi,neg(s[0].lo));}
    if(s[1].valid){lo=minR(lo,s[1].lo);hi=maxR(hi,s[1].hi);}
}
inline bool build(const U*in,G&up,G&fresh,Support&live){
    int q0=i16(in+1),q2=i16(in+3),f=i16(in+5),u=i16(in+7);
    if(f!=8||std::abs(u)!=400||!legalQ(q0)||!legalQ(q2))return false;
    const std::array<Band,3>b{{{0,0,64000,true},band(q0,0),band(q2,8)}};
    auto s=intersect(prior,b.data(),b.size());up=encode(s);if(!valid(up)||!up[32])return false;
    // A declared same-magnitude remount; discard inherited sign and use only currently licensed observations.
    R lo,hi;magnitude(s,lo,hi);Support range{{{neg(hi),neg(lo),true},{lo,hi,true}}};
    int a=i16(in+17),z=i16(in+19),c=i16(in+21);
    if(std::abs(a)>128||std::abs(z)>128||std::abs(c)>128||a+z+c!=0)return false;
    const std::array<int,4>D{{0,a,5*a+z,9*a+5*z+c}};
    std::array<Band,5> q{};q[0]={0,0,64000,true};
    for(int k=0;k<4;++k){int y=i16(in+9+2*k);if(!legalQ(y))return false;q[k+1]=band(y,D[k]);}
    for(auto h:q)for(auto j:q)if(std::abs(h.D8-j.D8)>2048)return false;
    live=intersect(range,q.data(),q.size());fresh=encode(live);return valid(fresh)&&fresh[32]!=0;
}
inline bool effect(const G&g,int action,int limit,std::array<U,17>&result,const Support* exact){
    if(!valid(g)||!g[32]||action!=80||limit!=10)return false;
    double a,b;U verdict;
    if(exact){
        R lo,hi;magnitude(*exact,lo,hi);
        a=directed(scale(lo,10),false);b=directed(scale(hi,10),true);
        verdict=!less(R{1,1},hi)?1:less(R{1,1},lo)?2:0;
    }else{
        double lo=4,hi=.125;
        if(g[32]&1){lo=std::min(lo,-real(g.data()+8));hi=std::max(hi,-real(g.data()));}
        if(g[32]&2){lo=std::min(lo,real(g.data()+16));hi=std::max(hi,real(g.data()+24));}
        a=directed10(lo,false);b=directed10(hi,true);
        verdict=hi<=1.?1:lo>1.?2:0;
    }
    result[0]=verdict;put(result.data()+1,a);put(result.data()+9,b);return true;
}
}
