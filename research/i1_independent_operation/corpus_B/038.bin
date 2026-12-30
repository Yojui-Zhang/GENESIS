#include "models.hpp"
#include "images.hpp"
#include "drape.hpp"
#include <charconv>
#include <chrono>
#include <iostream>

namespace outfit {
namespace {
int number(const string& s,int low,int high){
    int value=0;
    auto [end,err]=std::from_chars(s.data(),s.data()+s.size(),value);
    check(err==std::errc{} && end==s.data()+s.size() && value>=low && value<=high,"invalid integer");
    return value;
}
double real(const string& s,double low,double high){
    size_t used=0;double v=std::stod(s,&used);
    check(used==s.size() && v>=low && v<=high,"invalid number");
    return v;
}
struct Args {
    fs::path model,dir,collider;
    Source design;
    Drape extraction;
    string kind,prompt;
    JsonV styles{Json::arrayValue};
    unsigned seed=17;
    int steps=20,threads=2,size=448;
    float guidance=1.5;
    bool raw=false,preview=true,strict=false,fit=false,hull=false;
};
Args arguments(int argc,char** argv){
    check(argc>=4,"genesis-drape MODEL NEW_DIR (--prompt TEXT|--kind CLASS [--style TAG]...|--front IMAGE.png [--side RIGHT.png --back BACK.png]|--sheet DESIGN.png) [--collider DIR [--fit]] [--strict] [--save-raw] [--no-preview]");
    Args a;
    a.model=argv[1];a.dir=argv[2];
    for(int i=3;i<argc;++i){
        string key=argv[i];
        if(key=="--save-raw"){a.raw=true;continue;}
        if(key=="--strict"){a.strict=true;continue;}
        if(key=="--fit"){a.fit=true;continue;}
        if(key=="--local"){a.extraction.local=true;continue;}
        if(key=="--hull"){a.hull=true;continue;}
        if(key=="--no-preview"){a.preview=false;continue;}
        check(++i<argc,"missing option value");string s=argv[i];
        if(key=="--prompt")a.prompt=s;
        else if(key=="--kind")a.kind=s;
        else if(key=="--style")a.styles.append(s);
        else if(key=="--front")a.design.front=s;
        else if(key=="--side")a.design.side=s;
        else if(key=="--back")a.design.back=s;
        else if(key=="--sheet")a.design.sheet=s;
        else if(key=="--palette")a.design.palette=s;
        else if(key=="--collider")a.collider=s;
        else if(key=="--iso")a.extraction.iso=float(real(s,.1,.93));
        else if(key=="--gap-mm")a.extraction.gap=real(s,0,120)/1000;
        else if(key=="--push-mm")a.extraction.push=real(s,0,200)/1000;
        else if(key=="--smooth")a.extraction.smooth=number(s,0,20);
        else if(key=="--refine")a.extraction.refinements=number(s,0,12);
        else if(key=="--regularize")a.extraction.regularize=real(s,0,.8);
        else if(key=="--min-faces")a.extraction.minFaces=number(s,0,1000000);
        else if(key=="--max-faces")a.extraction.maxFaces=number(s,4,2000000);
        else if(key=="--seed")a.seed=number(s,0,2147483647);
        else if(key=="--steps")a.steps=number(s,1,256);
        else if(key=="--guidance")a.guidance=float(real(s,0,5));
        else if(key=="--size")a.size=number(s,32,2048);
        else if(key=="--threads")a.threads=number(s,1,128);
        else throw std::invalid_argument("invalid drape option "+key);
    }
    check(int(a.design.present())+int(!a.prompt.empty())+int(!a.kind.empty())==1,"select exactly one design input");
    check(!a.fit || !a.collider.empty(),"--fit requires --collider");
    check(!a.extraction.local || a.extraction.refinements>0,"--local needs a refinement budget");
    check(!a.extraction.regularize || a.extraction.local,"--regularize needs --local");
    check(!a.hull || a.design.present(),"--hull is a design-only baseline");
    check(!a.kind.empty()||a.styles.empty(),"--style requires --kind");
    check(a.design.present() || (a.design.side.empty() && a.design.back.empty() && a.design.palette.empty()),
          "incomplete design arguments");
    return a;
}
} // namespace
} // namespace outfit

int main(int argc,char** argv)try{
    using namespace outfit;
    const auto start=std::chrono::steady_clock::now();
    if(argc==4 && string(argv[2])=="--parse"){
        Models net(argv[1],1);
        JsonV report;
        report["items"]=net.text(argv[3],report["parser"]);
        std::cout<<report<<'\n';return 0;
    }
    auto a=arguments(argc,argv);
    layer::Stage stage(a.dir);
    Models net(a.model,a.threads);
    const auto& model=net.manifest();
    const int n=net.side();
    JsonV log;
    log["format"]="garment-candidate-v1";
    log["meters_per_unit"]=1.;
    log["weights"]=model["source"];
    log["side"]=n;
    Field images;
    if(a.design.present()){
        log["condition"]="aligned-design";
        auto d=readDesign(a.design,n,log["design"]);
        check(d.pieces.empty(),"multi-piece designs require the outfit coordinator");
        images=std::move(d.views);
    }else{
        log["condition"]=a.prompt.empty()?"labels":"text";
        if(!a.prompt.empty()){
            log["prompt"]=a.prompt;
            auto items=net.text(a.prompt,log["parser"]);
            check(items.size()==1 && lookup(model["categories"],items[0]["kind"].asString())>=0,
                  "this diagnostic route needs a single garment; use the outfit coordinator for accessories");
            a.kind=items[0]["kind"].asString();a.styles=items[0]["styles"];
            log["requested"]=items[0];
        }
        log["kind"]=a.kind;log["styles"]=a.styles;
        images=net.draw(a.kind,a.styles,a.seed,a.steps,a.guidance,log["flow"]);
    }
    auto g=a.hull?FieldResult{visualHull(images,n),JsonV()}:net.garment(images);
    log["representation"]=a.hull?"mask-intersection":"predicted-distance-band";
    log["inferred"]=g.inferred;
    log["network_ms"]=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    if(a.raw){
        saveRaw(stage.path/"views.f32",images);
        saveRaw(stage.path/"scores.f32",g.values);
    }
    writeViews(stage.path/"input.png",images,n);
    Collider body;
    if(!a.collider.empty()){
        body=readCollider(a.collider,n);
        log["collider_sha256"]=body.source;
    }
    auto mesh=extractDrape(g.values,n,a.extraction,a.fit?body.sdf:Field{},log["extraction"]);
    mesh=refineDrape(std::move(mesh),g.values,n,a.extraction,body,log["refinement"]);
    log["collision"]=auditDrape(mesh,body);
    log["body_checked"]=!body.mesh.points.empty();
    log["diagnostic_only"]=!contact::passed(log["collision"]);
    if(a.strict && log["diagnostic_only"].asBool()){
        std::cerr<<log["collision"]<<'\n';
        return log["collision"]["status"]=="FAIL"?2:3;
    }
    layer::writeMesh(stage.path,mesh,log,false);
    if(a.preview){
        Vec lo=mesh.points.front(),hi=lo;
        for(auto p:mesh.points)for(int i=0;i<3;++i){lo[i]=std::min(lo[i],p[i]);hi[i]=std::max(hi[i],p[i]);}
        double radius=0;
        for(auto& p:mesh.points){
            for(int i=0;i<3;++i)p[i]-=(lo[i]+hi[i])*.5;
            radius=std::max(radius,std::sqrt(layer::dot(p,p)));
        }
        check(radius>0,"invalid garment extent");
        for(auto& p:mesh.points)for(auto& v:p)v*=.95/radius;
        Request request;request.out=stage.path;request.size=a.size;
        render(mesh,Scene{},request);
    }
    log["ms"]=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    layer::report(stage.path,log);
    stage.commit();
    std::cout<<a.dir<<" "<<log["collision"]["status"].asString()<<" "<<log["ms"]<<" ms\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
