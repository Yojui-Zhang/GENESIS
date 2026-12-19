#include "contact_tree.hpp"
#include <chrono>
#include <set>

namespace contact {
namespace {
using namespace detail;
using JsonV=Json::Value;

struct Sheet {
    Tree tree;
    std::vector<Vec> delta;
    double speed=0;
    void move(double t){
        for(size_t i=0;i<delta.size();++i)
            tree.mesh.points[i]=plus(tree.rest[i],scaled(delta[i],t));
        tree.refit();
    }
};

// Vertex/face and interior edge/edge witnesses. The separation proof below
// never depends on finding the minimum or on a choice of surface orientation.
double witness(const Tri& a,const Tri& b){
    if(crossing(a,b))return 0;
    double best=1.e100;
    for(int i=0;i<3;++i){
        best=std::min({best,distance2(a[i],b),distance2(b[i],a)});
        Vec u=minus(a[(i+1)%3],a[i]);
        for(int j=0;j<3;++j){
            Vec v=minus(b[(j+1)%3],b[j]),w=minus(b[j],a[i]),n=cross(u,v);
            double denom=dot(n,n);
            if(denom<=1.e-44)continue;
            double s=dot(cross(w,v),n)/denom,t=dot(cross(w,u),n)/denom;
            if(s<0 || s>1 || t<0 || t>1)continue;
            Vec d=minus(scaled(u,s),plus(w,scaled(v,t)));
            best=std::min(best,dot(d,d));
        }
    }
    return std::sqrt(best);
}

struct Sweep {
    Sheet& a;
    Sheet& b;
    Work& work;
    JsonV& pair;
    double gap,unit,tolerance;
    int certified=0;
    bool probe(double t,double half,int level){
        if(++work.probes>work.opt.max_probes)throw std::length_error("motion probe budget exhausted");
        a.move(t);b.move(t);
        auto violation=[&](int i,int j){
            auto x=a.tree.tri(i),y=b.tree.tri(j);
            if(!overlap(x,y,gap))return false;
            if(length(normal(x))<1.e-12 || length(normal(y))<1.e-12)
                throw std::length_error("degenerate intermediate face");
            double d=witness(x,y);
            if(!(d+tolerance<gap))return false;
            auto& hit=pair["witness"];
            hit["face_a"]=i;hit["face_b"]=j;hit["t"]=t;
            hit["distance_upper_bound"]=(d+tolerance)*unit;
            return true;
        };
        if(a.tree.pairs(b.tree,gap,violation,work))return false;
        // Any barycentric point moves at most max vertex speed times half-width.
        const double bound=gap+tolerance+(a.speed+b.speed)*half;
        auto possible=[&](int i,int j){return overlap(a.tree.tri(i),b.tree.tri(j),bound);};
        if(!a.tree.pairs(b.tree,bound,possible,work)){++certified;return true;}
        if(half==0 || level>=work.opt.subdivisions){
            if(!pair.isMember("unresolved_interval")){
                pair["unresolved_interval"].append(t-half);
                pair["unresolved_interval"].append(t+half);
            }
            return true;
        }
        return probe(t-half*.5,half*.5,level+1) && probe(t+half*.5,half*.5,level+1);
    }
};
}

Json::Value sheetAudit(const Mesh& start,const Mesh& end,const JsonV& asset,const Options& opt){
    auto begin=std::chrono::steady_clock::now();
    check(opt.clearance>0 && std::isfinite(opt.clearance) && !opt.sweep &&
          opt.max_probes>0 && opt.max_tests>0,"positive sheet clearance and budgets required");
    check(start.points.size()==end.points.size() && start.faces==end.faces,"changed sheet topology");
    const auto& links=asset["links"];
    check(links.isArray() && links.size()>=2 && links.size()<=512 && asset["pose"].empty(),
          "expected independent sheet layers");
    Box bounds;
    for(auto p:start.points)bounds.extend(p);
    for(auto p:end.points)bounds.extend(p);
    // Mesh degeneracy depends on shape, never on the length of another
    // layer's trajectory. Keep the full excursion for numerical tolerance.
    const double span=length(minus(bounds.hi,bounds.lo));
    double unit=0;
    int offset=0;
    for(const auto& rec:links){
        check(rec["vertices"].isInt(),"missing sheet size");
        const int n=rec["vertices"].asInt();
        check(n>0 && n<=int(end.points.size())-offset,"invalid sheet size");
        Box first,last;
        for(int i=offset;i<offset+n;++i){
            first.extend(start.points[i]);
            last.extend(end.points[i]);
        }
        unit=std::max({unit,length(minus(first.hi,first.lo)),length(minus(last.hi,last.lo))});
        offset+=n;
    }
    check(unit>1.e-8 && std::isfinite(opt.clearance/unit),"invalid sweep scale");
    std::vector<Sheet> layers(links.size());
    std::set<std::string> ids;
    int v=0,f=0,k=0;
    for(const auto& rec:links){
        check(rec["id"].isString() && !rec["id"].asString().empty() &&
              ids.insert(rec["id"].asString()).second && !rec.isMember("joint") &&
              rec["first_vertex"]==v && rec["first_face"]==f &&
              rec["vertices"].isInt() && rec["faces"].isInt(),"invalid sheet layer");
        int n=rec["vertices"].asInt(),m=rec["faces"].asInt();
        check(n>0 && m>0 && n<=int(end.points.size())-v && m<=int(end.faces.size())-f,"invalid sheet range");
        auto& layer=layers[k++];
        for(int i=v;i<v+n;++i){
            layer.tree.rest.push_back(scaled(minus(start.points[i],bounds.lo),1/unit));
            layer.delta.push_back(scaled(minus(end.points[i],start.points[i]),1/unit));
            layer.speed=std::max(layer.speed,length(layer.delta.back()));
        }
        for(int i=f;i<f+m;++i){
            auto face=end.faces[i];
            for(int& x:face){check(x>=v && x<v+n,"cross-layer triangle");x-=v;}
            layer.tree.mesh.faces.push_back(face);
        }
        layer.tree.mesh.points=layer.tree.rest;
        layer.tree.init(true);
        v+=n;f+=m;
    }
    check(v==int(end.points.size()) && f==int(end.faces.size()),"incomplete sheet coverage");
    JsonV out;
    out["format"]="sheet-clearance-v1";
    out["motion"]="linear-vertices";
    out["scope"]="inter-layer-only";
    out["clearance"]=opt.clearance;
    out["tolerance"]=span*eps;
    out["pairs"]=JsonV(Json::arrayValue);
    Work work{opt};
    bool failed=false,unknown=false;
    try{
        for(unsigned i=0;i<links.size();++i)for(unsigned j=i+1;j<links.size();++j){
            auto& row=out["pairs"].append(JsonV(Json::objectValue));
            row["a"]=links[i]["id"];row["b"]=links[j]["id"];
            row["status"]="UNVERIFIED";
            Sweep sweep{layers[i],layers[j],work,row,opt.clearance/unit,unit,span*eps/unit};
            bool ok=sweep.probe(0,0,0);
            if(ok && layers[i].speed+layers[j].speed>0)
                ok=sweep.probe(1,0,0) && sweep.probe(.5,.5,0);
            row["certified_intervals"]=sweep.certified;
            if(!ok){failed=true;row["status"]="FAIL";}
            else if(row.isMember("unresolved_interval"))unknown=true;
            else row["status"]="PASS";
        }
    }catch(const std::length_error& e){unknown=true;out["incomplete"]=e.what();}
    out["status"]=failed?"FAIL":unknown?"UNVERIFIED":"PASS";
    out["probes"]=work.probes;
    out["triangle_tests"]=Json::Int64(work.tests);
    out["elapsed_ms"]=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
    return out;
}
}
