// Posed asset replay. Each immutable field is sampled in its own rest frame.
#include "replay_cells.hpp"
#include "rigid.hpp"
#include "contact.hpp"
#include <chrono>
#include <charconv>
#include <iostream>
#include <unordered_map>

namespace {
using namespace layer;
int positive(const char* raw,int limit) {
    int x=0;
    std::string s(raw);
    auto [p,err]=std::from_chars(s.data(),s.data()+s.size(),x);
    check(err==std::errc{} && p==s.data()+s.size() && x>0 && x<=limit,"invalid budget");
    return x;
}

struct Options {
    fs::path source,dest,joints;
    int links=64,blocks=50000,faces=1000000;
    bool preview=true,strict=false;
    contact::Options contact;
};
Options parse(int argc,char** argv) {
    check(argc>=3,"genesis-assemble MANIFEST NEW_DIR [--joints ANGLES.json] [--sweep|--from START.json] [--strict] [--no-preview] [--max-links N] [--max-cells N] [--max-faces N]");
    Options o;o.source=argv[1];o.dest=argv[2];
    for(int i=3;i<argc;++i) {
        std::string key=argv[i];
        if(key=="--no-preview"){o.preview=false;continue;}
        if(key=="--strict"){o.strict=true;continue;}
        if(key=="--sweep"){o.contact.sweep=true;continue;}
        check(++i<argc,"expected option value");
        if(key=="--joints") o.joints=argv[i];
        else if(key=="--from"){o.contact.start=loadJson(argv[i]);o.contact.sweep=true;}
        else if(key=="--max-probes")o.contact.max_probes=positive(argv[i],1000000);
        else if(key=="--max-tests")o.contact.max_tests=positive(argv[i],2000000000);
        else if(key=="--max-links") o.links=positive(argv[i],10000);
        else if(key=="--max-cells") o.blocks=positive(argv[i],100000);
        else if(key=="--max-faces") o.faces=positive(argv[i],5000000);
        else throw std::invalid_argument("unexpected option");
    }
    return o;
}
bool identifier(const std::string& s){
    return !s.empty() && s.size()<=128 && std::all_of(s.begin(),s.end(),[](char ch){
        return (ch>='a' && ch<='z') || (ch>='A' && ch<='Z') ||
               (ch>='0' && ch<='9') || ch=='-' || ch=='_';
    });
}
Mesh assemble(const Options& opts, Json::Value& log) {
    const auto data=loadJson(opts.source);
    auto pose=opts.joints.empty()?Json::Value(Json::objectValue):loadJson(opts.joints);
    const auto& links=data["links"];
    check(data["format"]=="assembly-fields-v1" && links.isArray() && !links.empty() &&
          links.size()<=unsigned(opts.links),"invalid assembly or link budget");
    const auto root=fs::canonical(opts.source).parent_path();
    log["format"]=data["format"];
    log["pose"]=pose;
    log["units"]=data["units"];
    if(data.isMember("meters_per_unit")) {
        auto meters=scalar(data["meters_per_unit"]);
        check(meters>0,"positive meters per unit required");
        log["meters_per_unit"]=meters;
    }
    std::unordered_map<std::string,Rigid> transforms;
    Mesh result;
    int budget=opts.blocks;
    for(const auto& link:links) {
        const auto id=link["id"].asString();
        check(identifier(id) && !transforms.count(id),"invalid or duplicate link");
        const auto dir=root/id,file=dir/"cells.bin";
        check(!fs::is_symlink(dir) && !fs::is_symlink(file) && fs::canonical(file)==file,
              "asset must be local to assembly");
        Rigid transform;
        if(link.isMember("parent")){
            const auto parent=link["parent"].asString();
            check(transforms.count(parent),"parent must precede child");
            transform=transforms.at(parent);
        }
        if(link.isMember("joint")){
            double value=pose.isMember(id)?scalar(pose[id]):0.;
            transform=transform.times(hinge(link["joint"],value));
            pose.removeMember(id);
        }
        transforms[id]=transform;
        auto scale=scalar(link["scale"]);
        check(scale>0,"positive rest scale required");
        auto center=vector(link["center"]);
        const auto grid=replayCells(file,link["sha256"].asString(),budget);
        budget-=int(grid.blocks.size());
        const int stride=link.get("stride",1).asInt();
        check(stride>=1 && stride<=3,"invalid cell stride");
        auto local=surface(grid,stride,opts.faces-int(result.faces.size()));
        Json::Value record=link;
        record["first_vertex"]=int(result.points.size());
        record["first_face"]=int(result.faces.size());
        record["faces"]=int(local.faces.size());
        record["vertices"]=int(local.points.size());
        record["side"]=grid.side;
        for(int chi:topology(local)) record["euler"].append(chi);
        log["links"].append(record);
        const int offset=int(result.points.size());
        for(auto p:local.points) {
            for(int k=0;k<3;++k) p[k]=p[k]*scale+center[k];
            result.points.push_back(transform.apply(p));
        }
        for(auto f:local.faces) {
            for(auto& index:f) index+=offset;
            result.faces.push_back(f);
        }
    }
    check(pose.empty(),"unknown or fixed joint");
    log["blocks"]=opts.blocks-budget;
    validate(result);
    return result;
}
} // namespace

int main(int argc,char** argv) try {
    using Clock=std::chrono::steady_clock;
    const auto start=Clock::now();
    auto opts=parse(argc,argv);
    layer::Stage stage(opts.dest);
    Json::Value log;
    Mesh mesh=assemble(opts,log);
    log["collision"]=contact::audit(mesh,log,opts.contact);
    log["inter_link_collision_checked"]=log["collision"]["unverified"]==0;
    log["diagnostic_only"]=!contact::passed(log["collision"]);
    if(opts.strict&&log["diagnostic_only"].asBool()){
        std::cerr<<log["collision"]<<'\n';
        return log["collision"]["status"]=="FAIL"?2:3;
    }
    layer::writeMesh(stage.path,mesh,log,false);
    if(opts.preview) {
        Vec lo=mesh.points.front(),hi=lo;
        for(auto p:mesh.points) for(int d=0;d<3;++d) {
            lo[d]=std::min(lo[d],p[d]);hi[d]=std::max(hi[d],p[d]);
        }
        double radius=0;
        for(auto& p:mesh.points) {
            for(int d=0;d<3;++d) p[d]-=.5*(lo[d]+hi[d]);
            radius=std::max(radius,std::sqrt(layer::dot(p,p)));
        }
        layer::check(radius>0,"empty assembly extent");
        for(auto& p:mesh.points) for(auto& d:p) d*=.96/radius;
        log["preview_radius"]=radius;
        Request view;view.size=448;view.out=stage.path;
        render(mesh,Scene{},view);
    }
    log["ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    layer::report(stage.path,log);
    stage.commit();
    return 0;
} catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}
