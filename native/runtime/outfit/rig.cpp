#include "components.hpp"
#include "../contact_tree.hpp"
#include <set>

namespace outfit {
namespace {
void visor(Part& p,const JsonV& options,const Palette& palette,int n,const Profile& rings){
    requireKeys(options,{"height","width","slot","eyes","glass"});
    double z=layer::scalar(options["height"]),w=bounded(options["width"],.01,.16);
    double slot=bounded(options["slot"],.001,.06);
    RGB glow=palette.at(options["eyes"].asUInt()),glass=palette.at(options["glass"].asUInt());
    for(size_t i=0;i<rings.size();++i)for(int j=0;j<n;++j){
        double t=6.283185307179586*j/n;
        double x=std::abs(std::cos(t))*rings[i].rx;
        if(std::sin(t)>-.22)continue;
        double d=std::abs(rings[i].h-z);
        if(d>.034 || x>w*1.76)continue;
        RGB& c=p.colors.at(i*n+j);
        c=glass;
        if(x>w*.29 && x<w && d<=slot)c=glow;
    }
}
} // namespace
Pieces readRig(const JsonV& rig){
    requireKeys(rig,{"format","units","id","palette","profiles","links","sockets"});
    identifier(rig["id"]);
    const auto& spec=rig["links"];
    const auto& profiles=rig["profiles"];
    check(rig["format"]=="outfit-rig-v1" && rig["units"]=="m" &&
          spec.isArray() && !spec.empty() && spec.size()<=64 && profiles.isObject() &&
          rig["sockets"].isObject(),"invalid rig header");
    Palette palette;
    for(const auto& value:rig["palette"])palette.push_back(paint(value.asString()));
    check(!palette.empty() && palette.size()<=64,"invalid paint table");
    Pieces parts;
    std::set<string> ids;
    size_t count=0;
    for(const auto& s:spec){
        requireKeys(s,{"id","parent","joint","origin","axis","reference","profile"});
        Part part;
        if(s.isMember("parent")){
            check(ids.count(identifier(s["parent"])),"unknown rig parent");
            part.link["parent"]=s["parent"];
        }
        check(ids.insert(identifier(s["id"])).second,"duplicate rig ID");
        if(s.isMember("joint")){
            requireKeys(s["joint"],{"type","limit","axis","pivot"});
            layer::hinge(s["joint"],0.);
            part.link["joint"]=s["joint"];
        }
        part.link["id"]=s["id"];part.link["role"]="body";
        auto key=identifier(s["profile"]);
        part.link["kind"]=key;
        const auto& profile=profiles[key];
        requireKeys(profile,{"rings","power","segments","visor","roughness","metallic"});
        check(profile["rings"].isArray(),"profile rings required");
        Profile rings;
        for(auto& row:profile["rings"]){
            check(row.isArray() && row.size()==6 && row[5].isUInt(),"expected h,rx,ry,cy,cx,paint");
            Ring r{bounded(row[0],-2,2),bounded(row[1],.0005,1),bounded(row[2],.0005,1),
                   bounded(row[3],-1,1),bounded(row[4],-1,1),row[5].asInt()};
            check(rings.empty() || rings.back().h<r.h,"rig height order");
            rings.push_back(r);
        }
        Axis frame(layer::vector(s["origin"]),layer::vector(s["axis"]),
                   s.isMember("reference")?layer::vector(s["reference"]):Vec{1,0,0});
        auto sectors=profile.get("segments",40);
        check(sectors.isInt(),"invalid sectors");
        loft(part,frame,rings,palette,sectors.asInt(),false,bounded(profile.get("power",1.),.2,1.7));
        part.link["metallic"]=bounded(profile.get("metallic",.28),0.,1.);
        part.link["roughness"]=bounded(profile.get("roughness",.48),.03,1.);
        if(profile.isMember("visor"))visor(part,profile["visor"],palette,sectors.asInt(),rings);
        count+=part.rest.faces.size();
        check(count<=500000,"rig face budget");
        finalize(part);
        parts.push_back(std::move(part));
    }
    for(const auto& key:rig["sockets"].getMemberNames()){
        const auto& socket=rig["sockets"][key];
        requireKeys(socket,{"parent","origin","axis","reference","color","span"});
        check(ids.count(identifier(socket["parent"])),"unknown socket parent");
        layer::vector(socket["origin"]);
        if(socket.isMember("axis"))layer::vector(socket["axis"]);
        if(socket.isMember("reference"))layer::vector(socket["reference"]);
        if(socket.isMember("color"))paint(socket["color"].asString());
        if(socket.isMember("span"))bounded(socket["span"],.01,1.92);
    }
    return parts;
}

// Narrow band distances are proposals only. All exported meshes are checked
// in continuous coordinates with their original indices and link boundaries.
void addObstacle(Field& field,const Mesh& part,int n,double slack){
    using namespace contact::detail;
    check(n>=64 && n<=384 && n%16==0 && slack>=0 && slack<=.03,"invalid obstacle grid");
    const double pitch=1.92/n,band=std::max(.05,pitch*3)+slack;
    const auto size=size_t(n)*n*n/2;
    if(field.empty())field.resize(size,float(band));
    check(field.size()==size,"incompatible obstacle grid");
    Box bounds;
    for(auto p:part.points)bounds.extend(p);
    Tree tree;
    tree.mesh=part;
    tree.init();
    contact::Options options;
    options.max_tests=180000000;
    Work work{options};
    auto outside=[&](int d,double x){return x<bounds.lo[d]-band || x>bounds.hi[d]+band;};
    for(int k=0;k<n/2;++k){
        double y=(k-(n/2-1)*.5)*pitch;
        if(outside(1,y))continue;
        for(int j=0;j<n;++j){
            double z=.86-(j-(n-1)*.5)*pitch;
            if(outside(2,z))continue;
            for(int i=0;i<n;++i){
                double x=(i-(n-1)*.5)*pitch;
                if(outside(0,x))continue;
                auto& d=field[(k*n+j)*n+i];
                if(d<=-band-slack)continue;
                d=std::min(d,float(tree.signedDistance({x,y,z},band,work)-slack));
            }
        }
    }
}
} // namespace outfit
