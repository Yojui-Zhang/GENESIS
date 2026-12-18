#include "contact_tree.hpp"
#include <chrono>
#include <map>
#include <set>

namespace contact {
namespace {
using namespace detail;
using JsonV=Json::Value;

struct Link {
    std::string id,role;
    int parent=-1;
    Tree tree;
    JsonV joint;
    double start=0,stop=0;
    Vec pivot{};
    Rigid pose;
    double last=1;
    std::vector<int> chain;
    // Per-ancestor maximum speed contribution in the ancestor's local frame.
    std::vector<double> speed;
};

struct Scale {
    double unit=1,meters=0;
    Vec origin{};
    Vec point(Vec x)const{return scaled(minus(x,origin),1./unit);}
    void depth(JsonV& rec,double d)const{
        rec["sample_depth_lower_bound"]=d*unit;
        rec["sample_depth_mm"]=meters>0?JsonV(d*unit*meters*1000):JsonV();
    }
};

void move(std::vector<Link>& links,int index,double t) {
    auto& link=links[index];
    if(t==link.last || (link.speed.empty() || link.speed.back()==0))return;
    Rigid pose;
    for(auto j:link.chain) {
        const auto& part=links[j];
        if(part.joint.isObject())
            pose=pose.times(hinge(part.joint,(1.-t)*part.start+t*part.stop));
    }
    auto& tree=link.tree;
    for(size_t i=0;i<tree.rest.size();++i)tree.mesh.points[i]=pose.apply(tree.rest[i]);
    tree.refit();
    link.last=t;
}

std::vector<Link> split(const Mesh& mesh,const JsonV& asset,const Options& opt,Scale& scale){
    check(!mesh.points.empty()&&!mesh.faces.empty(),"empty collision mesh");
    check(mesh.points.size()<=5000000 && mesh.faces.size()<=5000000,"mesh budget exceeded");
    Box box;
    for(auto p:mesh.points){
        for(auto v:p)check(std::abs(v)<=1.e6,"nonfinite mesh or position exceeds budget");
        box.extend(p);
    }
    scale.origin=scaled(plus(box.lo,box.hi),.5);
    scale.unit=length(minus(box.hi,box.lo));
    check(scale.unit>1.e-8,"empty mesh extent");
    if(asset.isMember("meters_per_unit")){
        scale.meters=scalar(asset["meters_per_unit"]);
        check(scale.meters>0,"invalid units");
    }
    JsonV entries=asset["links"],target=asset.get("pose",JsonV(Json::objectValue)),from=opt.start;
    if(!asset.isMember("links")){
        auto& rec=entries[0];
        rec["id"]="object";rec["first_vertex"]=0;rec["first_face"]=0;
        rec["vertices"]=int(mesh.points.size());rec["faces"]=int(mesh.faces.size());
    }
    check(entries.isArray() && !entries.empty() && entries.size()<=512 &&
          target.isObject() && from.isObject(),"invalid link count or joint controls");
    std::map<std::string,int> ids;
    std::vector<Link> links;
    links.reserve(entries.size());
    int a=0,b=0;
    for(const auto& rec:entries){
        const int i=int(links.size());
        links.emplace_back();
        auto& l=links.back();
        check(rec["id"].isString(),"expected link ID");
        l.id=rec["id"].asString();
        check(!l.id.empty() && l.id.size()<=128 && !ids.count(l.id),"duplicate or invalid link ID");
        l.role=rec.get("role","object").asString();
        if(rec.isMember("parent")){
            const auto name=rec["parent"].asString();
            check(ids.count(name),"unknown parent link");
            l.parent=ids.at(name);
            l.pose=links[l.parent].pose;
            l.chain=links[l.parent].chain;
        }
        if(rec.isMember("joint")){
            l.stop=scalar(target.get(l.id,0.));
            l.start=opt.sweep?scalar(from.get(l.id,0.)):l.stop;
            l.joint=rec["joint"];
            hinge(l.joint,l.start);hinge(l.joint,l.stop);
            l.pivot=scale.point(vector(l.joint["pivot"]));
            for(int k=0;k<3;++k)l.joint["pivot"][k]=l.pivot[k];
            l.pose=l.pose.times(hinge(l.joint,l.stop));
            l.chain.push_back(i);
            target.removeMember(l.id);from.removeMember(l.id);
        }
        ids.emplace(l.id,i);
        auto& tree=l.tree;
        check(rec["first_vertex"]==a && rec["first_face"]==b &&
              rec["vertices"].isInt() && rec["faces"].isInt(),"missing or non-contiguous ranges");
        int n=rec["vertices"].asInt(),m=rec["faces"].asInt();
        check(n>0 && m>0 && n<=int(mesh.points.size())-a && m<=int(mesh.faces.size())-b,"invalid link bounds");
        for(int k=0;k<n;++k){
            auto p=scale.point(mesh.points[a+k]);
            tree.mesh.points.push_back(p);
            if(opt.sweep)tree.rest.push_back(inverse(l.pose,p));
        }
        for(int k=0;k<m;++k){
            auto f=mesh.faces[b+k];
            for(int& x:f){check(x>=a && x<a+n,"cross-link triangle");x-=a;}
            tree.mesh.faces.push_back(f);
        }
        tree.init();
        a+=n;b+=m;
        if(opt.sweep && !l.chain.empty()){
            // Triangle inequality along the kinematic chain bounds each hinge's
            // lever arm for EVERY intermediate arrangement of the descendants.
            double radius=0;
            Vec last=links[l.chain.back()].pivot;
            for(auto p:tree.rest)radius=std::max(radius,length(minus(p,last)));
            l.speed.resize(l.chain.size());
            for(int k=int(l.chain.size())-1;k>=0;--k){
                auto& j=links[l.chain[k]];
                radius+=length(minus(last,j.pivot));last=j.pivot;
                l.speed[k]=radius*std::abs(j.stop-j.start);
            }
            std::partial_sum(l.speed.begin(),l.speed.end(),l.speed.begin());
        }
    }
    check(a==int(mesh.points.size()) && b==int(mesh.faces.size()),"incomplete link coverage");
    check(target.empty()&&from.empty(),"unknown joint");
    return links;
}

// Shared edges are valid only if the adjacent faces do not fold back over
// each other. At a common vertex, remove just the common point neighbourhood.
bool selfHit(const Tree& tree,int i,int j) {
    const auto& f=tree.mesh.faces[i]; const auto& g=tree.mesh.faces[j];
    int same=0,u=-1,v=-1;
    for(int a=0;a<3;++a)for(int b=0;b<3;++b)if(f[a]==g[b]){++same;u=a;v=b;}
    auto x=tree.tri(i),y=tree.tri(j);
    if(same==0)return overlap(x,y,eps);
    if(same==3)return true;
    const Vec p=normal(x),q=normal(y);
    if(same==2)return dot(p,q)<0 && length(cross(p,q))<=1.e-11*length(p)*length(q);
    // Two non-coplanar triangles sharing a vertex can only meet elsewhere
    // along the intersection of their planes.
    auto shorten=[](Tri& t,int k){
        auto to=minus(center(t),t[k]);
        const double amount=std::min(.001,std::max(1.e-6,eps*20/length(to)));
        t[k]=plus(t[k],scaled(to,amount));
    };
    shorten(x,u);shorten(y,v);
    return overlap(x,y,1.e-13);
}

struct Findings {
    long long contacts=0,crossings=0,coincident=0;
    double depth=0;
    bool near=false,ambiguous=false;
    int queried=0,inside=0;
    int left=-1,right=-1;
    bool bad()const{return crossings||coincident||inside;}
    bool surface()const{return contacts||crossings||coincident;}
    void sample(Vec p,const Tree& other,Work& work){
        ++queried;
        double d=other.depth(p,work);
        if(d>0){depth=std::max(depth,d);++inside;}
    }
    void describe(JsonV& out,const Scale& scale,double time)const{
        out["t"]=time;
        out["contact_triangle_pairs"]=Json::Int64(contacts);
        out["crossing_triangle_pairs"]=Json::Int64(crossings);
        out["overlapping_faces"]=Json::Int64(coincident);
        if(left>=0){out["face_a"]=left;out["face_b"]=right;}
        out["inside_samples"]=inside;
        out["tested_samples"]=queried;
        out["classification"]=bad()?(crossings?"penetration":coincident?"coincident":"inside"):
            ambiguous?"uncertain":surface()?"contact":"separated";
        scale.depth(out,depth);
    }
};

Findings probe(const Tree& a,const Tree& b,double margin,Work& work){
    Findings f;
    std::vector<std::array<int,2>> hits;
    auto visit=[&](int i,int j){
        const auto x=a.tri(i),y=b.tri(j);
        if(!overlap(x,y,eps))return false;
        f.near=true;
        bool first=!f.surface();
        if(crossing(x,y)){
            first|=!f.crossings;++f.crossings;
        } else if(coincidentInterior(x,y)){
            first|=!f.bad();++f.coincident;
        } else ++f.contacts;
        if(first){f.left=i;f.right=j;}
        if(int(hits.size())<work.opt.max_samples)hits.push_back({i,j});
        return false;
    };
    a.pairs(b,eps,visit,work);
    if(!f.near && margin>0){
        // Only the existence of a pair that might approach within the
        // interval matters. Do not enumerate the full Cartesian product
        // when a long motion covers both objects.
        auto possible=[&](int i,int j){return overlap(a.tri(i),b.tri(j),margin+eps);};
        f.near=a.pairs(b,margin+eps,possible,work);
    }
    // Without boundary intersections, solid membership is constant on each
    // connected component. One arbitrary vertex per component then suffices.
    for(int k:a.roots)f.sample(a.mesh.points[k],b,work);
    for(int k:b.roots)f.sample(b.mesh.points[k],a,work);
    std::set<int> seenA,seenB;
    auto inspect=[&](const Tree& x,const Tree& y,int i,std::set<int>& seen){
        if(!seen.insert(i).second)return;
        const auto tri=x.tri(i);
        f.sample(center(tri),y,work);
        for(int k=0;k<3;++k){
            f.sample(tri[k],y,work);
            f.sample(scaled(plus(tri[k],tri[(k+1)%3]),.5),y,work);
        }
    };
    for(auto p:hits){inspect(a,b,p[0],seenA);inspect(b,a,p[1],seenB);}
    // If contact classification needs more samples, do not report a pass.
    f.ambiguous=!f.bad() && f.contacts>work.opt.max_samples;
    return f;
}

double relativeSpeed(const Link& a,const Link& b) {
    size_t k=0;
    while(k<a.chain.size() && k<b.chain.size() && a.chain[k]==b.chain[k])++k;
    auto speed=[&](const Link& l){
        return l.speed.size()==k?0.:l.speed.back()-(k?l.speed[k-1]:0.);
    };
    return speed(a)+speed(b);
}

struct Interval {
    std::vector<Link>& links;
    Work& work;
    const Scale& scale;
    int i,j;
    double speed,clearance;
    JsonV& record;
    int verified=0;
    bool uncertain=false;
    void unresolved(double t,double half){
        if(!uncertain){
            record["unresolved_interval"].append(t-half);
            record["unresolved_interval"].append(t+half);
            uncertain=true;
        }
    }
    bool test(double t,double half,int level) {
        if(++work.probes>work.opt.max_probes)throw std::length_error("motion probe budget exhausted");
        move(links,i,t);move(links,j,t);
        auto f=probe(links[i].tree,links[j].tree,speed*half+clearance,work);
        if(f.bad()){
            f.describe(record["witness"],scale,t);return false;
        }
        if(f.surface() && !record.isMember("touch"))f.describe(record["touch"],scale,t);
        if(!f.near){++verified;return true;}
        if(half==0){
            if(f.ambiguous||clearance>0)unresolved(t,half);
            return true;
        }
        if(level>=work.opt.subdivisions){
            unresolved(t,half);return true;
        }
        return test(t-half*.5,half*.5,level+1)&&test(t+half*.5,half*.5,level+1);
    }
};
} // namespace

bool passed(const Json::Value& result){return result["status"]=="PASS";}
Json::Value audit(const Mesh& mesh,const Json::Value& asset,const Options& opt){
    const auto start=std::chrono::steady_clock::now();
    check(opt.max_tests>0 && opt.max_probes>0 && opt.max_samples>0 &&
          opt.subdivisions>=0 && opt.subdivisions<=24 && opt.clearance>=0 &&
          std::isfinite(opt.clearance),"collision budget or margin");
    JsonV out;
    out["format"]="contact-audit-v1";
    out["motion"]=opt.sweep?"linear-hinge-interval":"static";
    out["clearance"]=opt.clearance;
    out["max_depth"]=opt.subdivisions;
    out["max_probes"]=opt.max_probes;
    out["max_tests"]=Json::Int64(opt.max_tests);
    out["max_contact_samples"]=opt.max_samples;
    out["pairs"]=JsonV(Json::arrayValue);
    out["self"]=JsonV(Json::arrayValue);
    Work work{opt};
    int failed=0,unknown=0,self=0,verified=0;
    Scale scale;
    try{
        auto links=split(mesh,asset,opt,scale);
        out["meters_per_unit"]=scale.meters>0?JsonV(scale.meters):JsonV();
        out["tolerance"]=scale.unit*eps;
        out["pair_count"]=int(links.size()*(links.size()-1)/2);
        for(auto& l:links){
            auto& row=out["self"].append(JsonV(Json::objectValue));row["id"]=l.id;
            auto visit=[&](int i,int j){
                if(!selfHit(l.tree,i,j))return false;
                row["face_a"]=i;row["face_b"]=j;return true;
            };
            bool bad=l.tree.pairs(l.tree,eps,visit,work);
            if(bad)++self;
            row["status"]=bad?"FAIL":"PASS";
        }
        for(int i=0;i<int(links.size());++i)for(int j=i+1;j<int(links.size());++j){
            auto& a=links[i];auto& b=links[j];
            JsonV row;row["a"]=a.id;row["b"]=b.id;
            row["role_a"]=a.role;row["role_b"]=b.role;
            double speed=opt.sweep?relativeSpeed(a,b):0;
            int count=work.probes;
            Interval interval{links,work,scale,i,j,speed,opt.clearance/scale.unit,row};
            bool ok=interval.test(1.,0.,0);
            if(ok && speed>0)ok=interval.test(0.,0.,0)&&interval.test(.5,.5,0);
            row["probes"]=work.probes-count;
            row["certified_intervals"]=interval.verified;
            row["status"]=!ok?"FAIL":interval.uncertain?"UNVERIFIED":"PASS";
            if(!ok)++failed;
            else if(interval.uncertain)++unknown;
            else ++verified;
            if(!ok || interval.uncertain || row.isMember("touch") || links.size()<=8)
                out["pairs"].append(row);
        }
    }catch(const std::length_error& e){++unknown;out["incomplete"]=e.what();}
    out["self_intersecting_links"]=self;
    out["penetrating_pairs"]=failed;
    out["verified_pairs"]=verified;
    out["unverified"]=unknown;
    out["triangle_tests"]=Json::Int64(work.tests);
    out["probes"]=work.probes;
    out["status"]=self||failed?"FAIL":unknown?"UNVERIFIED":"PASS";
    out["elapsed_ms"]=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    return out;
}
} // namespace contact
