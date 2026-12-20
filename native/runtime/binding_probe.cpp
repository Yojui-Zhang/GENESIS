#include "asset_mesh.hpp"
#include "surface_binding.hpp"
#include "verified_bytes.hpp"
#include <cstring>
#include <iostream>

using namespace binding;
using layer::check;

static void refusals(const Snapshot& snap, Anchor a, Anchor locked, size_t count, Json::Value& log) {
    auto reject=[&](const char* name, Anchor target) {
        Vec base{};
        check(!snap.paint(target,target,{1,0,0},base) && base==Vec{},name);
        if(target.face!=locked.face) {
            check(!snap.accepts(target,false) && !snap.paint(a,target,{1,0,0},base)
                  && !snap.paint(target,a,{1,0,0},base) && base==Vec{},name);
        }
        log["denied"].append(name);
    };
    reject("locked",locked);
    auto b=a; b.asset+="x"; reject("asset",b);
    b=a; b.revision+="old"; reject("revision",b);
    b=a; ++b.part; reject("part",b);
    b=a; ++b.layer; reject("layer",b);
    b=a; b.face=count; reject("range",b);
    b=a; b.bary={-.1,.6,.5}; reject("negative",b);
    b.bary={.2,.2,.2}; reject("sum",b);
    b.bary={NAN,0,1}; reject("nan",b);
}

int main(int argc,char** argv) try {
    check(argc==8,"profile asset obj sha map sha dest");
    const std::string profile=argv[1], asset=argv[2];
    check(profile=="whole" || profile=="layers" || profile=="parts","unknown profile");
    check(!fs::is_symlink(argv[3]) && !fs::is_symlink(argv[5]),"symlink");
    auto bytes=verifiedBytes(argv[3],argv[4],2<<20);
    std::istringstream obj(std::string(bytes.begin(),bytes.end()));
    auto mesh=layer::parseMesh(obj,true); // preserve source winding and face order
    const size_t count=mesh.faces.size();
    check(count>=2 && count<=32768 && (profile=="whole" || count==4),"fixture size");
    auto maps=verifiedBytes(argv[5],argv[6],8192*sizeof(float));
    Field field(8192);
    check(maps.size()==field.size()*sizeof(float),"map size");
    std::memcpy(field.data(),maps.data(),maps.size());
    for(auto x:field) check(std::isfinite(x),"invalid map");

    execution::Resources resources("binding");
    const std::string revision=std::string(argv[4])+"-"+profile+"-v1";
    auto owner=[&](size_t i) {
        return Owner{profile=="parts" && i>=2 ? 2u:1u,
                     profile!="whole" && i>=2 ? 2u:1u,i!=0};
    };
    std::vector<Owner> table;
    for(size_t i=0;i<count;++i)
        table.push_back(owner(i));
    Snapshot snap(asset,revision,std::move(mesh),std::move(table),resources);
    auto anchor=[&](size_t i) {
        auto o=owner(i);
        return Anchor{asset,revision,o.part,o.layer,i,Snapshot::centre};
    };
    Json::Value log;
    const auto target=anchor(0);
    layer::Stage stage(argv[7]);
    std::ofstream out(stage.path/"samples.f64",std::ios::binary);
    for(int pass=0;pass<4;++pass) {
        for(size_t i=0;i<count;++i) {
            auto a=anchor(i);
            auto [p,n,k]=snap.resolve(a);
            Vec rgb{field[k],field[k+1024],field[k+2048]};
            if(pass==3) check(snap.paint(target,a,{1,0,0},rgb)==(i==0),"edit isolation");
            double light=.2+.8*std::max(0.,pass==2 ? -n[0]:n[0]);
            double row[]={p[0],p[1],p[2],n[0],n[1],n[2],double(k),
                          pass==1 ? p[0]:p[1],p[2],rgb[0],rgb[1],rgb[2],
                          light*rgb[0],light*rgb[1],light*rgb[2]};
            out.write(reinterpret_cast<const char*>(row),sizeof row);
        }
    }
    out.close();
    check(bool(out),"sample write");
    refusals(snap,target,anchor(1),count,log);
    for(size_t i=1;i<count;++i)
        check(!snap.accepts(anchor(i),true),"unlocked neighbour");
    log["locked"]=Json::UInt64(count-1);
    log["calls"]=Json::UInt64(snap.evaluations());
    log["bytes"]=Json::UInt64(resources.retained());
    log["revision"]=revision;
    layer::report(stage.path,log);
    stage.commit();
    return 0;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
