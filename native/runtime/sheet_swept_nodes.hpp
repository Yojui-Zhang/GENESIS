#pragma once
// B41b, private sheet checker only. Do not include the original or overlay Tree here:
// all translation units in the candidate executable must share the same Tree definition.
#include "runtime.hpp"
#include <algorithm>
#include <cerrno>
#include <cfenv>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <limits>
#include <set>
#include <stdexcept>
#include <type_traits>
#include <unistd.h>

namespace b41b {
using U = std::uint64_t;
constexpr std::size_t byte_cap=4u*1024u*1024u, tail_reserve=1536;
constexpr U cert_cap=8192;
inline double down(double v){return std::nextafter(v,-std::numeric_limits<double>::infinity());}
inline double up(double v){return std::nextafter(v,std::numeric_limits<double>::infinity());}
inline bool fp_ok(){
    volatile double s=std::numeric_limits<double>::denorm_min(),v=s+s;
    return std::numeric_limits<double>::is_iec559 && std::fegetround()==FE_TONEAREST && v>s;
}
struct Interval { double lo,hi; bool ok()const{return std::isfinite(lo)&&std::isfinite(hi)&&lo<=hi;} };
inline Interval bad(){return {NAN,NAN};}
inline Interval product(double a,double b){
    const double v=a*b;
    return std::isfinite(v)?Interval{down(v),up(v)}:bad();
}
inline Interval sum(Interval a,Interval b){
    if(!a.ok()||!b.ok())return bad();
    return {down(a.lo+b.lo),up(a.hi+b.hi)};
}
// Registered subdivision times are dyadic: both t and 1-t are exactly representable.
inline bool time_ok(double t){return t>=0 && t<=1 && std::ldexp(t,13)==std::floor(std::ldexp(t,13));}
inline Interval metres(double s,double e,double t){
    if(!std::isfinite(s)||!std::isfinite(e)||!time_ok(t))return bad();
    if(t==0||s==e)return {s,s};
    if(t==1)return {e,e};
    return sum(product(1.-t,s),product(t,e));
}
// This is the actual stored, rounded rest/delta trajectory, not interpreted in metres.
inline Interval normalized(double rest,double delta,double t){
    if(!std::isfinite(rest)||!std::isfinite(delta)||!time_ok(t))return bad();
    if(t==0||delta==0)return {rest,rest};
    return sum({rest,rest},product(t,delta));
}
inline Interval hull(Interval x,Interval y){
    if(!x.ok()||!y.ok())return bad();
    return {std::min(x.lo,y.lo),std::max(x.hi,y.hi)};
}
inline double physical_margin(const Vec& lo,const Vec& hi,double delta){
    if(!(delta>0)||!std::isfinite(delta)||!fp_ok())return NAN;
    double total=0;
    for(int k=0;k<3;k++){
        if(!std::isfinite(lo[k])||!std::isfinite(hi[k])||hi[k]<lo[k])return NAN;
        const double d=up(hi[k]-lo[k]);total=up(total+up(d*d));
    }
    // Envelop the exact input AABB diagonal, 2e-10 and the original clearance.
    const double m=up(up(delta)+up(up(std::sqrt(total))*up(2e-10)));
    return std::isfinite(m)?m:NAN;
}
inline bool strict(double upper,double lower,double margin){
    const double d=lower-upper;
    return std::isfinite(d)&&std::isfinite(margin)&&margin>0&&down(d)>margin;
}
inline std::string hex(double x){char b[80];std::snprintf(b,sizeof(b),"%a",x);return b;}
inline std::string jsonline(const Json::Value& x){
    Json::StreamWriterBuilder w;w["indentation"]="";w["commentStyle"]="None";return Json::writeString(w,x)+"\n";
}
struct SourceView{
    int id=-1,first_face=0,vertices=0;std::string name;const Vec* start=nullptr;const Vec* end=nullptr;
    double margin=NAN;
};
inline SourceView source(int id,const std::string& name,int ff,int n,const Vec* s,const Vec* e,
                         const Vec& glo,const Vec& ghi,double clearance){
    return {id,ff,n,name,s,e,physical_margin(glo,ghi,clearance)};
}

struct Journal{
    int fd=-1;std::size_t bytes=0;bool complete=true;
    U certs=0,unrecorded=0,considered=0,node_checks=0,survivors=0,leaf_pairs=0,refits=0,vertices=0,nodes=0;
    U rebuild_failed=0,parts=0,part_lines=0;
    std::set<int> emitted;
    explicit Journal(const char* path){
        if(!path||path[0]!='/'){complete=false;return;}
        fd=::open(path,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        Json::Value r;r["type"]="header";r["schema"]="b41b.swept-node-trace.v1";
        r["max_bytes"]=Json::UInt64(byte_cap);r["max_certs"]=Json::UInt64(cert_cap);
        if(!write_line(jsonline(r)))complete=false;
    }
    Journal(const Journal&)=delete;Journal& operator=(const Journal&)=delete;
    bool write_line(const std::string& line){
        if(fd<0||bytes>byte_cap||line.size()>byte_cap-bytes)return false;
        std::size_t done=0;while(done<line.size()){
            const auto got=::write(fd,line.data()+done,line.size()-done);
            if(got<0&&errno==EINTR)continue;
            if(got<=0)return false;
            done+=std::size_t(got);bytes+=std::size_t(got);
        }
        return true;
    }
    [[noreturn]] void refuse(){complete=false;++unrecorded;throw std::length_error("B41b node certificate/partition could not be fully recorded");}
    void put(const Json::Value& r){
        if(!complete||fd<0)refuse();
        const auto wire=jsonline(r);
        if(bytes>byte_cap-tail_reserve||wire.size()>byte_cap-tail_reserve-bytes||!write_line(wire))refuse();
    }
    // Original private Tree's preorder and [first,last) membership. Sort only copies
    // of the <=6 entries in each true leaf so unspecified within-leaf order is irrelevant.
    template<class Nodes> void partition(const SourceView& src,const Nodes& ns,const std::vector<int>& idx){
        if(emitted.count(src.id))return;
        Json::Value r;r["type"]="tree";r["id"]=src.id;r["layer"]=src.name;r["first_face"]=src.first_face;
        r["faces"]=Json::UInt64(idx.size());r["nodes"]=Json::UInt64(ns.size());put(r);
        Json::Value ids(Json::arrayValue);int ordinal=0;
        auto flush=[&](){if(!ids.size())return;
            Json::Value c;c["type"]="part";c["tree"]=src.id;c["first"]=ordinal-int(ids.size());c["faces"]=ids;put(c);
            ids=Json::Value(Json::arrayValue);++part_lines;
        };
        for(const auto& n:ns)if(n.left<0){
            const int count=n.last-n.first;
            if(n.first!=ordinal||count<1||count>6||n.last>int(idx.size()))refuse();
            std::array<int,6> v{};
            for(int k=0;k<count;++k)v[k]=src.first_face+idx[n.first+k];
            std::sort(v.begin(),v.begin()+count);
            for(int k=0;k<count;++k){ids.append(v[k]);++ordinal;if(ids.size()==192)flush();}
        }
        flush();if(ordinal!=int(idx.size()))refuse();
        emitted.insert(src.id);++parts;
    }
    void record(Json::Value& c){
        if(certs>=cert_cap)refuse();
        c["type"]="cert";c["seq"]=Json::UInt64(certs);put(c);++certs;
    }
    ~Journal()noexcept{
        if(fd<0)return;
        try{
            Json::Value r;r["type"]="end";r["complete"]=complete;r["certs"]=Json::UInt64(certs);
            r["unrecorded"]=Json::UInt64(unrecorded);r["considered"]=Json::UInt64(considered);r["skipped"]=Json::UInt64(considered>=certs?considered-certs:0);
            r["old_interval_node_checks"]=Json::UInt64(node_checks);r["old_interval_survivors"]=Json::UInt64(survivors);
            r["interval_leaf_pairs"]=Json::UInt64(leaf_pairs);r["refits"]=Json::UInt64(refits);
            r["refit_vertices"]=Json::UInt64(vertices);r["refit_nodes"]=Json::UInt64(nodes);
            r["refit_failed"]=Json::UInt64(rebuild_failed);r["partitions"]=Json::UInt64(parts);r["part_lines"]=Json::UInt64(part_lines);
            write_line(jsonline(r));
        }catch(...){}
        ::close(fd);
    }
};
inline Journal journal(std::getenv("GENESIS_B41_NODE_TRACE"));

struct Dual { std::array<Interval,3> m{},n{}; };
inline void merge(Dual& a,const Dual& b){
    for(int k=0;k<3;k++){a.m[k]=hull(a.m[k],b.m[k]);a.n[k]=hull(a.n[k],b.n[k]);}
}
struct Cache{
    bool tried=false,valid=false;std::vector<Dual> boxes;
    template<class S,class Nodes> bool prepare(const S& s,const Nodes& ns,const std::vector<int>& idx,double lo,double hi){
        if(tried)return valid;
        tried=true;++journal.refits;
        const auto& v=s.physical;
        if(!v.start||!v.end||v.vertices<1||int(s.delta.size())!=v.vertices||s.tree.rest.size()!=s.delta.size()||
           idx.size()!=s.tree.mesh.faces.size()||ns.empty()||!(std::isfinite(v.margin)&&v.margin>0))return false;
        std::vector<Dual> vert(static_cast<std::size_t>(v.vertices));
        for(int j=0;j<v.vertices;++j){
            ++journal.vertices;
            auto& x=vert[j];
            for(int k=0;k<3;++k){
                const double a=v.start[j][k],b=v.end[j][k],o=s.tree.rest[j][k],d=s.delta[j][k];
                x.m[k]=hull(metres(a,b,lo),metres(a,b,hi));
                x.n[k]=hull(normalized(o,d,lo),normalized(o,d,hi));
                if(!x.m[k].ok()||!x.n[k].ok())return false;
            }
        }
        boxes.resize(ns.size());
        for(int i=int(ns.size())-1;i>=0;--i){
            ++journal.nodes;
            const auto& q=ns[i];auto& box=boxes[i];
            if(q.left<0){
                if(q.first<0||q.last<=q.first||q.last>int(idx.size()))return false;
                bool first=true;
                for(int p=q.first;p<q.last;++p){
                    const int fi=idx[p];if(fi<0||fi>=int(s.tree.mesh.faces.size()))return false;
                    for(const int id:s.tree.mesh.faces[fi]){
                        if(id<0||id>=v.vertices)return false;
                        if(first){box=vert[id];first=false;}else merge(box,vert[id]);
                    }
                }
            }else{
                if(q.left<=i||q.right<=i||q.left>=int(ns.size())||q.right>=int(ns.size()))return false;
                box=boxes[q.left];merge(box,boxes[q.right]);
            }
        }
        valid=true;return true;
    }
};
inline Json::Value intervals(const Interval& a,const Interval& b){
    Json::Value v(Json::arrayValue);for(double x:{a.lo,a.hi,b.lo,b.hi})v.append(hex(x));return v;
}
struct NodeMarker{};
template<class V,class=void>struct guarded:std::false_type{};
template<class V>struct guarded<V,std::void_t<typename V::B41bMarker>>:std::is_same<typename V::B41bMarker,NodeMarker>{};

template<class Callback,class Sheet>struct Visitor{
    using B41bMarker=NodeMarker;
    Callback& cb;const Sheet& a;const Sheet& b;double t,half,lo,hi,mg_norm,old_bound;int probe;
    bool eligible;Cache ca,cbx;
    Visitor(Callback& callback,const Sheet& aa,const Sheet& bb,double tt,double hh,double gap,double tol,double old,int p):
        cb(callback),a(aa),b(bb),t(tt),half(hh),lo(tt-hh),hi(tt+hh),mg_norm(up(gap+tol)),old_bound(old),probe(p),
        eligible(hh>0&&lo<hi&&time_ok(lo)&&time_ok(hi)&&std::isfinite(mg_norm)&&mg_norm>0&&
                 std::isfinite(old)&&std::isfinite(a.physical.margin)&&a.physical.margin==b.physical.margin&&fp_ok()){}
    bool operator()(int i,int j){++journal.leaf_pairs;return cb(i,j);}
    void old_check(){++journal.node_checks;}
    void old_survive(){++journal.survivors;}
    template<class Nodes>bool guard(int i,int j,const Nodes& an,const std::vector<int>& ai,const Nodes& bn,const std::vector<int>& bi){
        if(&a==&b&&i==j)return false;
        ++journal.considered;
        if(!eligible)return false;
        auto& other=(&a==&b)?ca:cbx;
        if(!ca.prepare(a,an,ai,lo,hi)||!other.prepare(b,bn,bi,lo,hi)){++journal.rebuild_failed;return false;}
        const auto& x=ca.boxes[i];const auto& y=other.boxes[j];const double mm=a.physical.margin;
        for(int k=0;k<3;++k)for(int sign:{1,-1}){
            const auto& u=sign==1?x:y;const auto& v=sign==1?y:x;
            if(!strict(u.m[k].hi,v.m[k].lo,mm)||!strict(u.n[k].hi,v.n[k].lo,mg_norm))continue;
            journal.partition(a.physical,an,ai);journal.partition(b.physical,bn,bi);
            Json::Value c;c["a"]=a.physical.name;c["b"]=b.physical.name;c["tree_a"]=a.physical.id;c["tree_b"]=b.physical.id;
            c["i"]=i;c["j"]=j;c["lo"]=hex(lo);c["hi"]=hex(hi);c["t"]=hex(t);c["half"]=hex(half);
            c["probe"]=probe;c["axis"]=k;c["sign"]=sign;c["meters"]=intervals(x.m[k],y.m[k]);c["normalized"]=intervals(x.n[k],y.n[k]);
            c["margin_m"]=hex(mm);c["margin_norm"]=hex(mg_norm);c["old_bound"]=hex(old_bound);
            journal.record(c);return true;
        }
        return false;
    }
};
template<class F,class S> Visitor<F,S> visitor(F& f,const S& a,const S& b,double t,double half,double gap,double tol,double old,int probes){
    return Visitor<F,S>(f,a,b,t,half,gap,tol,old,probes);
}
} // namespace b41b
