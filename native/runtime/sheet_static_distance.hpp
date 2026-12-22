#pragma once
// B41c is force-included in the private candidate's sheet translation unit only.
#include "contact_tree.hpp"
#include <boost/multiprecision/cpp_int.hpp>
#include <boost/rational.hpp>
#include <array>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <limits>
#include <unistd.h>

namespace b41c {
using Z=boost::multiprecision::cpp_int;
using R=boost::rational<Z>;
using V=std::array<Z,3>;
using Tri=contact::detail::Tri;
using U=std::uint64_t;
constexpr U cert_cap=8192;
constexpr std::size_t byte_cap=4u<<20,tail_hold=1536;
inline bool same(const std::vector<Vec>& a,const std::vector<Vec>& b){
    if(a.size()!=b.size())return false;
    for(std::size_t i=0;i<a.size();++i)if(std::memcmp(a[i].data(),b[i].data(),3*sizeof(double))!=0)return false;
    return true;
}
inline std::string hx(double x){char s[80];std::snprintf(s,sizeof(s),"%a",x);return s;}
inline std::string fraction(const R& q){
    const auto n=q.numerator().str();return q.denominator()==1?n:n+"/"+q.denominator().str();
}
inline Json::Value vector_json(const Vec& v){
    Json::Value a(Json::arrayValue);for(double x:v)a.append(hx(x));return a;
}
struct Dy{std::uint64_t mant;int exp;bool neg;};
inline Dy dy(double v){
    if(!std::isfinite(v)||!std::numeric_limits<double>::is_iec559||sizeof(double)!=8)
        throw std::domain_error("unsupported/nonfinite static coordinate");
    std::uint64_t bits;std::memcpy(&bits,&v,sizeof(bits));
    const unsigned e=(bits>>52)&2047;std::uint64_t m=bits&((U(1)<<52)-1);
    if(e)m|=U(1)<<52;
    int k=e?int(e)-1023-52:-1074;
    if(!m)return {0,0,false};
    while(!(m&1)){m>>=1;++k;}
    return {m,k,(bits>>63)!=0};
}
inline Z integer(const Dy& d,int e){
    if(!d.mant)return 0;
    if(d.exp<e)throw std::domain_error("incompatible dyadic scaling");
    Z n=Z(d.mant)<<(d.exp-e);return d.neg?-n:n;
}
inline R exact(double v){const auto d=dy(v);const int e=std::min(d.exp,0);return R(integer(d,e),Z(1)<<(-e));}
inline Z dotz(const V& a,const V& b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
inline V sub(const V& a,const V& b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
inline V cross(const V& a,const V& b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
inline R sq(const R& n){return n*n;}
struct Pair{
    Z scale;std::array<V,3>a,b;std::array<V,9>d;
    Pair(const Tri& A,const Tri& B){
        int e=0;
        for(const Tri* u:{&A,&B})for(const auto& v:*u)for(double q:v)e=std::min(e,dy(q).exp);
        scale=Z(1)<<(-e);
        for(int i=0;i<3;++i)for(int j=0;j<3;++j){a[i][j]=integer(dy(A[i][j]),e);b[i][j]=integer(dy(B[i][j]),e);}
        for(int i=0;i<3;++i)for(int j=0;j<3;++j)d[3*i+j]=sub(a[i],b[j]);
    }
    bool area_ok(const R& min_area)const{
        for(const auto* p:{&a,&b}){
            const V n=cross(sub((*p)[1],(*p)[0]),sub((*p)[2],(*p)[0]));
            const R ar2(dotz(n,n),scale*scale*scale*scale);
            if(ar2<=sq(min_area))return false;
        }
        return true;
    }
};
using Matrix=std::array<std::array<Z,3>,3>;
inline Z det(const Matrix& m,int n){
    if(n==1)return m[0][0];
    if(n==2)return m[0][0]*m[1][1]-m[0][1]*m[1][0];
    return m[0][0]*(m[1][1]*m[2][2]-m[1][2]*m[2][1])-m[0][1]*(m[1][0]*m[2][2]-m[1][2]*m[2][0])+m[0][2]*(m[1][0]*m[2][1]-m[1][1]*m[2][0]);
}
struct Proof{
    bool valid=false;unsigned trials=0,n=0;std::array<int,4> idx{};std::array<R,4>w{};
    std::array<R,3> ba{},bb{};R d2{};std::string reason="no certificate";
};
inline bool test_support(const Pair& p,const std::array<int,4>& ids,unsigned count,Proof& q){
    std::array<Z,4>w{};const V& base=p.d[ids[0]];const int dim=int(count)-1;
    Z den=1;
    if(dim){
        std::array<V,3> v{};Matrix G{};std::array<Z,3> rhs{};
        for(int i=0;i<dim;++i){v[i]=sub(p.d[ids[i+1]],base);rhs[i]=-dotz(v[i],base);}
        for(int i=0;i<dim;++i)for(int j=0;j<dim;++j)G[i][j]=dotz(v[i],v[j]);
        den=det(G,dim);if(den<=0)return false; // dependent supports have a smaller representation
        w[0]=den;
        for(int j=0;j<dim;++j){
            auto H=G;for(int i=0;i<dim;++i)H[i][j]=rhs[i];w[j+1]=det(H,dim);
            if(w[j+1]<=0||w[j+1]>=den)return false;
            w[0]-=w[j+1];
        }
        if(w[0]<=0)return false;
    }else w[0]=1;
    V n{};for(unsigned j=0;j<count;++j)for(int k=0;k<3;++k)n[k]+=w[j]*p.d[ids[j]][k];
    const Z n2=dotz(n,n);
    // No numerical epsilon: equality is REQUIRED for the positive-weight support.
    for(const V& d:p.d)if(den*dotz(n,d)<n2)return false;
    q.valid=true;q.n=count;q.idx=ids;q.d2=R(n2,den*den*p.scale*p.scale);q.reason="";
    for(unsigned j=0;j<count;++j){q.w[j]=R(w[j],den);q.ba[ids[j]/3]+=q.w[j];q.bb[ids[j]%3]+=q.w[j];}
    return true;
}
inline Proof closest(const Pair& p,unsigned max_trials=255){
    Proof q;std::array<int,4>ids{};
    for(unsigned k=1;k<=4;++k){
        for(unsigned j=0;j<k;++j)ids[j]=int(j);
        for(;;){
            if(q.trials>=std::min(max_trials,255u)){q.reason="support budget";return q;}
            ++q.trials;if(test_support(p,ids,k,q))return q;
            int j=int(k)-1;while(j>=0&&ids[j]==9-int(k)+j)--j;
            if(j<0)break;
            ++ids[j];for(int h=j+1;h<int(k);++h)ids[h]=ids[h-1]+1;
        }
    }
    return q;
}
inline R distance_at(const Pair& p,const Proof& witness){
    R z(0);
    for(int k=0;k<3;++k){R n(0);for(int i=0;i<3;++i)n+=witness.ba[i]*R(p.a[i][k])-witness.bb[i]*R(p.b[i][k]);z+=sq(n/R(p.scale));}
    return z;
}
struct Limits{R g0,g1,t20,t21;};
// Compare sqrt(d2) with g +/- sqrt(t2) without rounding or squaring a negative gap.
inline bool separated(const R& d2,const R& g,const R& t2){
    const R z=d2-sq(g)-t2;return z>0&&sq(z)>R(4)*sq(g)*t2;
}
inline bool close_enough(const R& d2,const R& g,const R& t2){
    const R z=sq(g)-d2-t2;return g>0&&z>0&&sq(z)>R(4)*d2*t2;
}
inline bool upper_covers(const R& d2,const R& g,const R& t2){
    const R z=sq(g)-d2-t2;return g>=0&&z>=0&&sq(z)>=R(4)*d2*t2;
}
inline std::string classify(const R& d2,const Limits& lim){
    if(separated(d2,lim.g1,lim.t21))return "clear";
    if(close_enough(d2,lim.g0,lim.t21))return "close";
    if(!separated(d2,lim.g0,lim.t20)&&!close_enough(d2,lim.g1,lim.t20))return "band";
    return "unverified";
}
struct Source{bool stationary=false;const Vec* points=nullptr;Vec lo{},hi{};double delta=0,tau=0;};
inline Limits physical(const Source& s){
    const R g=exact(s.delta),nom=(s.delta==1e-5?R(1,100000):g),e=exact(2e-10),en(1,Z(5000000000LL));
    R span2(0);for(int k=0;k<3;++k)span2+=sq(exact(s.hi[k])-exact(s.lo[k]));
    const R f=sq(exact(s.tau)),t0=span2*sq(std::min(e,en)),t1=span2*sq(std::max(e,en));
    return {std::min(g,nom),std::max(g,nom),std::min(t0,f),std::max(t1,f)};
}
inline Limits normalized(double gap,double tol){const R g=exact(gap),t=sq(exact(tol));return {g,g,t,t};}
inline double conservative_upper(const R& d2,const Limits& p,double g){
    // A certified finite upper bound including tau; it is not itself the exact minimum.
    double v=std::nextafter(g,0.);
    if(!std::isfinite(v)||v<0||exact(v)>=p.g0||!upper_covers(d2,exact(v),p.t21))return NAN;
    // Deterministic tightening in binary64, with rational validation on every accepted side.
    double lo=0,hi=v;
    for(int k=0;k<35;++k){const double m=lo+(hi-lo)*.5;if(m==hi||m==lo)break;
        if(upper_covers(d2,exact(m),p.t21))hi=m;else lo=m;}
    return hi;
}
inline Json::Value info(const Proof& p,const std::string& label){
    Json::Value j;j["kkt"]=p.valid;j["attempts"]=p.trials;j["label"]=label;
    if(!p.valid){j["reason"]=p.reason;return j;}
    for(unsigned h=0;h<p.n;++h){j["support"].append(p.idx[h]);j["weights"].append(fraction(p.w[h]));}
    for(int k=0;k<3;k++){j["bary_a"].append(fraction(p.ba[k]));j["bary_b"].append(fraction(p.bb[k]));}
    j["min2"]=fraction(p.d2);return j;
}
inline Json::Value axes(const Tri& a,const Tri& b,double margin){
    using namespace layer;Json::Value out(Json::arrayValue);std::array<Vec,3>e,f;
    for(int k=0;k<3;k++){e[k]=minus(a[(k+1)%3],a[k]);f[k]=minus(b[(k+1)%3],b[k]);}
    const auto na=layer::cross(e[0],e[1]),nb=layer::cross(f[0],f[1]);
    auto emit=[&](const char* fam,int i,int j,const Vec& n,bool coord){
        const double n2=layer::dot(n,n);
        std::array<double,3>pa,pb;for(int k=0;k<3;k++){pa[k]=layer::dot(a[k],n);pb[k]=layer::dot(b[k],n);}
        auto aa=std::minmax_element(pa.begin(),pa.end()),bb=std::minmax_element(pb.begin(),pb.end());
        const double h=std::max(*aa.first-*bb.second,*bb.first-*aa.second);
        const bool active=coord||!(n2<1.e-44);
        const bool sep=coord?(*aa.first>*bb.second+margin||*bb.first>*aa.second+margin):
            (active&&h>margin*std::sqrt(n2));
        Json::Value v;v["family"]=fam;v["i"]=i;v["j"]=j;v["axis"]=vector_json(n);
        v["norm2"]=hx(n2);v["projected_gap"]=hx(h);v["active"]=active;v["separated"]=sep;out.append(v);
    };
    for(int k=0;k<3;k++){Vec n{};n[k]=1;emit("coord",k,-1,n,true);}
    emit("face_a",-1,-1,na,false);emit("face_b",-1,-1,nb,false);
    for(int i=0;i<3;i++){emit("ae",i,-1,layer::cross(na,e[i]),false);emit("be",-1,i,layer::cross(nb,f[i]),false);
        for(int j=0;j<3;j++)emit("ee",i,j,layer::cross(e[i],f[j]),false);}
    return out;
}
inline std::string wire(const Json::Value& v){Json::StreamWriterBuilder w;w["indentation"]="";w["commentStyle"]="None";return Json::writeString(w,v)+"\n";}
struct Journal{
    int fd=-1;std::size_t bytes=0;U certs=0,attempted=0,unrecorded=0,clear=0,close=0,band=0,unknown=0,world_trials=0,norm_trials=0;
    double elapsed=0;bool complete=true;
    explicit Journal(const char* path){
        if(!path||path[0]!='/'){complete=false;return;}
        fd=::open(path,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        Json::Value h;h["type"]="header";h["schema"]="b41c.static-distance-trace.v1";h["max_bytes"]=Json::UInt64(byte_cap);h["max_certs"]=Json::UInt64(cert_cap);
        if(!write(wire(h)))complete=false;
    }
    Journal(const Journal&)=delete;Journal& operator=(const Journal&)=delete;
    bool write(const std::string& s){
        if(fd<0||bytes>byte_cap||s.size()>byte_cap-bytes)return false;
        std::size_t i=0;while(i<s.size()){
            const auto q=::write(fd,s.data()+i,s.size()-i);
            if(q<0&&errno==EINTR)continue;
            if(q<=0)return false;
            i+=std::size_t(q);bytes+=std::size_t(q);
        }
        return true;
    }
    void record(Json::Value& r){
        r["seq"]=Json::UInt64(certs);r["type"]="pair";const auto s=wire(r);
        if(!complete||certs>=cert_cap||bytes>byte_cap-tail_hold||s.size()>byte_cap-tail_hold-bytes||!write(s)){
            complete=false;++unrecorded;throw std::length_error("B41c static certificate trace exhausted");
        }
        ++certs;
    }
    ~Journal()noexcept{
        if(fd<0)return;
        try{Json::Value v;v["type"]="end";v["complete"]=complete;v["certs"]=Json::UInt64(certs);v["unrecorded"]=Json::UInt64(unrecorded);
            v["attempted"]=Json::UInt64(attempted);v["clear"]=Json::UInt64(clear);v["close"]=Json::UInt64(close);
            v["band"]=Json::UInt64(band);v["unverified"]=Json::UInt64(unknown);
            v["world_trials"]=Json::UInt64(world_trials);v["normalized_trials"]=Json::UInt64(norm_trials);v["exact_seconds"]=elapsed;write(wire(v));}catch(...){}
        ::close(fd);
    }
};
inline Journal journal(std::getenv("GENESIS_B41_STATIC_TRACE"));
enum class Outcome{clear,close,other};
template<class Sheet> Outcome examine(const Sheet& a,const Sheet& b,int i,int j,double t,double gap,double tol,double unit,
                                     long long visit,int probe,Json::Value& row,const Tri& x,const Tri& y){
    const auto begin=std::chrono::steady_clock::now();const bool first=journal.attempted++==0;
    Json::Value r;r["first"]=first;r["a"]=row["a"];r["b"]=row["b"];r["i"]=i;r["j"]=j;r["t"]=hx(t);r["visit"]=Json::Int64(visit);r["probe"]=probe;
    r["unit"]=hx(unit);r["gap_norm"]=hx(gap);r["tol_norm"]=hx(tol);r["clearance_m"]=hx(a.original.delta);r["tol_m"]=hx(a.original.tau);
    if(first)r["legacy_axes"]=axes(x,y,gap+tol);
    Proof w,n;std::string wl="unverified",nl="unverified",action="unverified";double upper=NAN;
    try{
        if(!a.original.stationary||!b.original.stationary||!a.original.points||!b.original.points||t!=0||
           !std::isfinite(unit)||unit<=0||!std::isfinite(gap)||gap<=0||!std::isfinite(tol)||tol<0)
            throw std::domain_error("not a complete valid stationary input");
        Tri xa,xb;for(int k=0;k<3;k++){xa[k]=a.original.points[a.tree.mesh.faces[i][k]];xb[k]=b.original.points[b.tree.mesh.faces[j][k]];}
        Pair pp(xa,xb),nn(x,y);
        const R floor=std::max(exact(1e-12),R(1,Z(1000000000000LL)));
        if(!pp.area_ok(floor*sq(exact(unit)))||!nn.area_ok(floor)||
           !(contact::detail::length(contact::detail::normal(x))>1e-12&&contact::detail::length(contact::detail::normal(y))>1e-12))
            throw std::domain_error("uncertified original triangle area");
        Limits pw=physical(a.original),pn=normalized(gap,tol);w=closest(pp);n=closest(nn);
        if(w.valid)wl=classify(w.d2,pw);
        if(n.valid){
            nl=classify(n.d2,pn);
            // Also require the actual legacy binary64 sum for a normalized clearance.
            if(nl=="clear"&&n.d2<=sq(exact(gap+tol)))nl="unverified";
        }
        if(wl==nl&&wl=="clear")action="clear";
        else if(wl==nl&&wl=="band")action="band";
        else if(wl==nl&&wl=="close"&&close_enough(distance_at(nn,w),pn.g0,pn.t21)){
            upper=conservative_upper(w.d2,pw,a.original.delta);
            if(std::isfinite(upper))action="close";
        }
    }catch(const std::domain_error& ex){if(!w.valid)w.reason=ex.what();if(!n.valid)n.reason=ex.what();}
    r["action"]=action;r["world"]=info(w,wl);r["normalized"]=info(n,nl);
    if(action=="close")r["distance_upper_bound_m"]=hx(upper);
    journal.world_trials+=w.trials;journal.norm_trials+=n.trials;
    journal.elapsed+=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
    journal.record(r); // no newly published decision may bypass a missing, full or failed journal
    if(action=="clear"){++journal.clear;return Outcome::clear;}
    if(action=="close"){++journal.close;auto& z=row["witness"];z["face_a"]=i;z["face_b"]=j;z["t"]=t;z["distance_upper_bound"]=upper;return Outcome::close;}
    if(action=="band")++journal.band;else ++journal.unknown;
    return Outcome::other;
}
} // namespace b41c
