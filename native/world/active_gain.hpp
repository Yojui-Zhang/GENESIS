#pragma once
// Bounded continuous support for a known linear point-mass experiment, not a learnt physical-law family.
#include <array>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
namespace active_gain {
using U=unsigned char;
using C=std::array<U,48>;using G=std::array<U,34>;using P=std::array<U,73>;
inline int i16(const U*p){int z=256*p[0]+p[1];return z>=32768?z-65536:z;}
inline void put16(U*p,int x){p[0]=U(unsigned(x)>>8);p[1]=U(x);}
inline int i32(const U*p){uint32_t x=0;for(int i=0;i<4;++i)x=(x<<8)|p[i];int32_t r;std::memcpy(&r,&x,4);return r;}
inline void put32(U*p,int x){for(int i=0;i<4;++i)p[i]=U(unsigned(x)>>(24-8*i));}
inline double real(const U*p){uint64_t x=0;for(int i=0;i<8;++i)x=(x<<8)|p[i];double d;std::memcpy(&d,&x,8);return d;}
inline void put(U*p,double x){uint64_t d;std::memcpy(&d,&x,8);for(int i=0;i<8;++i)p[i]=U(d>>(56-8*i));}
inline bool validWire(const U*p,int at){int q=i32(p+8);return i32(p)==at&&i32(p+4)==at+1&&i32(p+12)==0&&q>=-1&&q<=3000;}
inline C initialize(char mode){C b{};put(b.data(),-4);put(b.data()+8,-.125);put(b.data()+16,.125);put(b.data()+24,4);
    b[32]=3;b[33]=1;b[37]=U(mode);for(int k=0;k<3;++k)put16(b.data()+38+2*k,-1);return b;}
struct Slice{double lo,hi;bool valid;};
inline std::array<Slice,2> exactSupport(const std::array<int,3>&q,int u,int last){
    std::array<Slice,2> z{{{-4,-.125,true},{.125,4,true}}};
    struct Band{double D,lo,hi;bool used;};
    std::array<Band,4>b{};b[0]={0.,0.,32000.,true};const std::array<double,3> d{{0.,1.,(40.+u)/8.}};
    for(int k=0;k<3;++k)b[k+1]={d[k],std::max(0.,q[k]-.5),std::min(3000.,q[k]+.5),q[k]>=0&&k<=last};
    for(auto&h:z){for(auto a:b)for(auto p:b)if(a.used&&p.used){
        double c=a.D-p.D,w=p.hi-a.lo;if(c>0)h.hi=std::min(h.hi,std::nextafter(w/c,std::numeric_limits<double>::infinity()));
        else if(c<0)h.lo=std::max(h.lo,std::nextafter(w/c,-std::numeric_limits<double>::infinity()));
        else if(w<0)h.valid=false;}
        if(h.lo>h.hi)h.valid=false;
    }return z;}
inline bool advance(C&c,const U*wire,int&force){
    int k=c[34];if(k>2||c[33]!=1||!validWire(wire,k*2)||!(c[37]=='A'||c[37]=='P'||c[37]=='N'))return false;
    const int mm=i32(wire+8);put16(c.data()+38+2*k,mm);std::array<int,3> q{{i16(c.data()+38),i16(c.data()+40),i16(c.data()+42)}};
    int u=i16(c.data()+44);force=0;
    if(k==0)force=8;
    else if(k==1){u=c[37]=='N'?-400:c[37]=='P'?400:q[0]>=0&&q[1]>=0&&q[1]>q[0]?-400:400;put16(c.data()+44,u);force=u;}
    G old{};std::copy_n(c.begin(),34,old.begin());auto s=exactSupport(q,u,k);c[32]=0;
    for(int i=0;i<2;++i){if(s[i].valid){c[32]|=U(1<<i);put(c.data()+16*i,s[i].lo);put(c.data()+16*i+8,s[i].hi);}else{put(c.data()+16*i,0);put(c.data()+16*i+8,0);}}
    if(k>0&&mm>=0){++c[35];if(!std::equal(old.begin(),old.end(),c.begin()))++c[36];}
    ++c[34];return true;
}
inline G freeze(const C&c){G g{};std::copy_n(c.begin(),34,g.begin());return g;}
inline bool valid(const G&g){
    if(g[33]!=1||g[32]>3)return false;
    for(int k=0;k<2;++k){double l=real(g.data()+16*k),h=real(g.data()+16*k+8);if(!std::isfinite(l)||!std::isfinite(h))return false;
        if(g[32]&(1<<k)){if(l>h||l<(k==0?-4:.125)||h>(k==0?-.125:4.))return false;}
        else if(l!=0||h!=0)return false;}
    return true;}
inline bool prediction(const G&g,const U*raw0,const U*raw1,P&out){
    if(!valid(g)||!validWire(raw0,0)||!validWire(raw1,0))return false;
    int left=i32(raw0+8),right=i32(raw1+8);out.fill(0);out[0]=g[32];
    if(g[32]==0||left<0||right<0){out[0]=0;return true;}
    double lo=g[32]&1?real(g.data()):real(g.data()+16),hi=g[32]&2?real(g.data()+24):real(g.data()+8);bool point=g[32]==1||g[32]==2;
    double mid=(lo+hi)/2.;auto field=[&](int slot,double a,double b,double m){put(out.data()+1+24*slot,a);put(out.data()+9+24*slot,b);put(out.data()+17+24*slot,m);};
    field(0,std::max(0.,left-1.-200*hi),std::min(3000.,left+1.-200*lo),point?std::floor(left-200*mid+.5):0.);
    field(1,std::max(0.,right-1.+200*lo),std::min(3000.,right+1.+200*hi),point?std::floor(right+200*mid+.5):0.);
    field(2,-400*hi,-400*lo,point?-400*mid:0.);
    return true;
}
}
