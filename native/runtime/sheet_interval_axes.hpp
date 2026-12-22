#pragma once
// Opt-in B41a private checker only. Nothing in the normal runtime includes this file.
// All new separating and area certificates are computed on *one fixed* vector.
// The independent auditor must also close the certificate in the input OBJ frame.
#include "contact_tree.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <cfenv>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <limits>
#include <memory>
#include <string>
#include <sys/stat.h>
#include <unistd.h>

namespace b41a {
using ::Vec;
using contact::detail::Tri;
using layer::cross; using layer::minus; using layer::dot;
using contact::detail::normal;
constexpr double min_area=1e-12;
constexpr std::size_t trace_bytes=4u*1024u*1024u;
constexpr std::uint64_t trace_count=8192;
inline const char* family(int k){return k==0?"ae":k==1?"be":"ee";}

struct Interval {
    double lo,hi;
    explicit Interval(double v=0):lo(v),hi(v){}
    Interval(double a,double b):lo(a),hi(b){}
    bool ok()const{return std::isfinite(lo)&&std::isfinite(hi)&&lo<=hi;}
};
using I=Interval;
inline I invalid(){return I(NAN,NAN);}
inline I out(double a,double b) {
    if(!std::isfinite(a)||!std::isfinite(b)||a>b)return invalid();
    return I(std::nextafter(a,-std::numeric_limits<double>::infinity()),
             std::nextafter(b, std::numeric_limits<double>::infinity()));
}
inline I add(I a,I b){return a.ok()&&b.ok()?out(a.lo+b.lo,a.hi+b.hi):invalid();}
inline I sub(I a,I b){return a.ok()&&b.ok()?out(a.lo-b.hi,a.hi-b.lo):invalid();}
inline I mul(I a,I b) {
    if(!a.ok()||!b.ok())return invalid();
    const std::array<double,4> p{a.lo*b.lo,a.lo*b.hi,a.hi*b.lo,a.hi*b.hi};
    for(double x:p)if(!std::isfinite(x))return invalid();
    const auto mm=std::minmax_element(p.begin(),p.end()); return out(*mm.first,*mm.second);
}
inline I square(I a){
    if(!a.ok())return invalid();
    const double m=std::max(std::abs(a.lo),std::abs(a.hi));
    const double n=a.lo>0?a.lo:(a.hi<0?-a.hi:0.);
    return out(n*n,m*m);
}
using V=std::array<I,3>;
using Q=std::array<V,3>;
struct Ends{Q l,r;};
inline V constv(const Vec& v){return {I(v[0]),I(v[1]),I(v[2])};}
inline V subtract(const V& a,const V& b){return {sub(a[0],b[0]),sub(a[1],b[1]),sub(a[2],b[2])};}
inline V icross(const V& a,const V& b){
    return {sub(mul(a[1],b[2]),mul(a[2],b[1])),sub(mul(a[2],b[0]),mul(a[0],b[2])),sub(mul(a[0],b[1]),mul(a[1],b[0]))};
}
inline I idot(const V& a,const V& b){return add(add(mul(a[0],b[0]),mul(a[1],b[1])),mul(a[2],b[2]));}
inline I norm2(const V& v){return add(add(square(v[0]),square(v[1])),square(v[2]));}
inline bool fp_ok(){
    volatile double tiny=std::numeric_limits<double>::denorm_min();
    volatile double twice=tiny+tiny;
    return std::numeric_limits<double>::is_iec559 && std::fegetround()==FE_TONEAREST && twice>tiny;
}
inline bool valid_axis(I sq){const I gate=square(I(min_area));return sq.ok()&&gate.ok()&&sq.lo>gate.hi;}
// Signed lower bound greater than sqrt(rhs). Strict uncertainty never earns a certificate.
inline int signed_proof(I d,I rhs){
    if(!d.ok()||!rhs.ok()||rhs.hi<0)return 0;
    const int sign=d.lo>0?1:(d.hi<0?-1:0); if(!sign)return 0;
    const I lower=square(I(sign>0?d.lo:-d.hi));
    return lower.ok()&&lower.lo>rhs.hi ? sign:0;
}
template<class Sheet> inline Ends endpoints(const Sheet& s,int face,double l,double r){
    Ends p;
    for(int k=0;k<3;k++){const auto id=s.tree.mesh.faces[face][k];for(int a=0;a<3;a++){
        const I p0(s.tree.rest[id][a]), dp(s.delta[id][a]);
        // Do not regard two *rounded* Sheet::at results as exact affine endpoints.
        p.l[k][a]=add(p0,mul(I(l),dp)); p.r[k][a]=add(p0,mul(I(r),dp));
    }}
    return p;
}
inline bool area_proof(const Ends& p,const Vec& direction){
    const V n=constv(direction);const I n2=norm2(n);if(!valid_axis(n2))return false;
    const I m2=mul(square(I(min_area)),n2);
    const V el=subtract(p.l[1],p.l[0]), fl=subtract(p.l[2],p.l[0]);
    const V er=subtract(p.r[1],p.r[0]), fr=subtract(p.r[2],p.r[0]);
    const V c0=icross(el,fl), c2=icross(er,fr), x=icross(el,fr),y=icross(er,fl);
    V c1; for(int k=0;k<3;k++)c1[k]=mul(I(.5),add(x[k],y[k]));
    const int s=signed_proof(idot(c0,n),m2);
    return s&&signed_proof(idot(c1,n),m2)==s&&signed_proof(idot(c2,n),m2)==s;
}
inline bool separation_proof(const Ends& a,const Ends& b,const Vec& direction,I margin){
    const V n=constv(direction);const I n2=norm2(n);
    if(!valid_axis(n2)||!margin.ok()||margin.lo<=0)return false;
    const I rhs=mul(square(margin),n2);int side=0;
    for(int t=0;t<2;t++)for(int i=0;i<3;i++)for(int j=0;j<3;j++){
        const V& x=t?a.r[i]:a.l[i];const V& y=t?b.r[j]:b.l[j];
        const int s=signed_proof(idot(subtract(x,y),n),rhs);
        if(!s||(side&&s!=side))return false;
        side=s;
    }
    return true;
}
inline std::string hx(double x){char b[80];std::snprintf(b,sizeof(b),"%a",x);return b;}
inline Json::Value vecjson(const Vec& v){Json::Value a(Json::arrayValue);for(double x:v)a.append(hx(x));return a;}
inline std::string line(const Json::Value& v){
    Json::StreamWriterBuilder s;s["indentation"]="";s["commentStyle"]="None";return Json::writeString(s,v)+"\n";
}
struct Journal{
    int fd=-1;std::size_t size=0;bool complete=true;std::uint64_t certs=0,unrecorded=0,considered=0,unproved=0,enclosures=0,proofs=0;
    std::array<std::uint64_t,3> attempts{},grants{};
    bool append(const std::string& s){
        if(fd<0||s.size()>trace_bytes-size)return false;
        std::size_t pos=0;
        while(pos<s.size()){
            auto n=::write(fd,s.data()+pos,s.size()-pos);
            if(n<0&&errno==EINTR)continue;
            if(n<=0)return false;
            pos+=static_cast<std::size_t>(n);size+=static_cast<std::size_t>(n);
        }
        return true;
    }
    explicit Journal(const char* path){
        if(!path||path[0]!='/'){complete=false;return;}
        fd=::open(path,O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC|O_NOFOLLOW,0600);
        if(fd<0){complete=false;return;}
        Json::Value z;z["type"]="header";z["schema"]="b41a.fixed-axis-trace.v1";
        z["max_certs"]=Json::UInt64(trace_count);z["max_bytes"]=Json::UInt64(trace_bytes);
        if(!append(line(z)))complete=false;
    }
    Journal(const Journal&)=delete;
    ~Journal(){
        if(fd<0)return;
        try{
            Json::Value z;z["type"]="end";z["complete"]=complete;z["certs"]=Json::UInt64(certs);
            z["unrecorded"]=Json::UInt64(unrecorded);z["considered"]=Json::UInt64(considered);
            z["degenerate_or_unproved"]=Json::UInt64(unproved);
            z["endpoint_enclosures"]=Json::UInt64(enclosures);z["axis_full_proofs"]=Json::UInt64(proofs);
            for(int k=0;k<3;k++){z["attempts"][family(k)]=Json::UInt64(attempts[k]);z["grants"][family(k)]=Json::UInt64(grants[k]);}
            if(append(line(z)))::fsync(fd);
        }catch(...){}
        ::close(fd);
    }
    void record(Json::Value& z,int fam){
        // Logging is part of the candidate. Refuse rather than apply an unlogged prune.
        z["type"]="cert";z["seq"]=Json::UInt64(certs);const auto s=line(z);
        if(!complete||certs>=trace_count||size+s.size()+2048>trace_bytes||!append(s)){
            complete=false;++unrecorded;throw std::length_error("new certificate evidence unavailable or budget exhausted");
        }
        ++certs;++grants[fam];
    }
};
// Only the candidate's sheet_contact.cpp translation unit is force-included with this header.
inline Journal journal(std::getenv("GENESIS_B41_AXIS_TRACE"));

struct PairBox{Ends a,b;};
// Cheap screen can only discard a proposed axis; it never approves a prune.
inline bool approx_possible(const Tri& al,const Tri& bl,const Tri& ar,const Tri& br,const Vec& n,double margin){
    const double n2=dot(n,n);if(!std::isfinite(n2)||n2<min_area*min_area)return false;
    const double threshold=margin*std::sqrt(n2);int side=0;
    for(int t=0;t<2;t++)for(int i=0;i<3;i++)for(int j=0;j<3;j++){
        const double p=dot(minus(t?ar[i]:al[i],t?br[j]:bl[j]),n);
        const int sign=p>threshold?1:(p< -threshold?-1:0);
        if(!sign||(side&&sign!=side))return false;
        side=sign;
    }
    return true;
}
template<class Sheet> inline bool extra(const Sheet& a,const Sheet& b,int i,int j,const Json::Value& ids,
        double t,double half,double unit,double gap,double tol,const Tri& x,const Tri& y,
        const Tri& xl,const Tri& yl,const Tri& xr,const Tri& yr){
    ++journal.considered;
    const double lo=t-half, hi=t+half;
    if(!(half>0&&lo>=0&&hi<=1&&lo<hi&&std::isfinite(unit)&&unit>0&&std::isfinite(gap)&&gap>0&&std::isfinite(tol)&&tol>=0&&fp_ok()))return false;
    const Vec pa=normal(x),pb=normal(y);
    std::array<Vec,3> ea,eb;
    for(int k=0;k<3;k++){ea[k]=minus(x[(k+1)%3],x[k]);eb[k]=minus(y[(k+1)%3],y[k]);}
    PairBox box;bool have=false, area_ok=false;
    const I margin=add(I(gap),I(tol));
    auto attempt=[&](int fam,int ei,int ej,const Vec& axis){
        ++journal.attempts[fam];
        if(!approx_possible(xl,yl,xr,yr,axis,gap+tol))return false;
        if(!have){
            box={endpoints(a,i,lo,hi),endpoints(b,j,lo,hi)};have=true;++journal.enclosures;
            area_ok=area_proof(box.a,pa)&&area_proof(box.b,pb);
            if(!area_ok)++journal.unproved;
        }
        if(!area_ok)return false;
        ++journal.proofs;
        if(!separation_proof(box.a,box.b,axis,margin))return false;
        Json::Value r;
        r["a"]=ids["a"];r["b"]=ids["b"];r["i"]=i;r["j"]=j;r["lo"]=hx(lo);r["hi"]=hx(hi);r["t"]=hx(t);r["half"]=hx(half);
        r["axis"]=vecjson(axis);r["normal_a"]=vecjson(pa);r["normal_b"]=vecjson(pb);
        r["unit"]=hx(unit);r["gap_norm"]=hx(gap);r["tol_norm"]=hx(tol);r["family"]=family(fam);
        r["edge_a"]=ei<0?Json::Value(Json::nullValue):Json::Value(ei);r["edge_b"]=ej<0?Json::Value(Json::nullValue):Json::Value(ej);
        journal.record(r,fam);return true;
    };
    // Fixed order: A in-plane 0..2, B in-plane 0..2, each A/B cyclic edge pair.
    for(int k=0;k<3;k++)if(attempt(0,k,-1,cross(pa,ea[k])))return true;
    for(int k=0;k<3;k++)if(attempt(1,-1,k,cross(pb,eb[k])))return true;
    for(int k=0;k<3;k++)for(int m=0;m<3;m++)if(attempt(2,k,m,cross(ea[k],eb[m])))return true;
    return false;
}
} // namespace b41a
