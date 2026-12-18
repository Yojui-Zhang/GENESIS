#include "components.hpp"
#include "studio.hpp"
#include "wardrobe.hpp"
#include <set>
#include <iostream>

namespace outfit {
int wardrobeCommand(int argc,char** argv){
    check(argc>=6,"genesis-outfit create MODEL NEW_WORLD (--prompt TEXT|--spec PLAN.json|--sheet DESIGN.png|--front FRONT.png [--side RIGHT.png --back BACK.png])");
    Create a;
    a.model=argv[2];a.world=argv[3];
    std::set<string> seen;
    for(int i=4;i<argc;++i){
        string key=argv[i];
        check(seen.insert(key).second && ++i<argc,"duplicate or incomplete outfit option");
        string val=argv[i];
        check(!val.empty(),"empty value");
        if(key=="--prompt")a.prompt=val;
        else if(key=="--owner")a.owner=val;
        else if(key=="--spec")a.spec=val;
        else if(key=="--rig")a.rig=val;
        else if(key=="--front")a.design.front=val;
        else if(key=="--side")a.design.side=val;
        else if(key=="--back")a.design.back=val;
        else if(key=="--sheet")a.design.sheet=val;
        else if(key=="--palette")a.design.palette=val;
        else{
            size_t used=0;
            double x=std::stod(val,&used);
            check(used==val.size() && x>=0 && x<=2147483647,"numeric option out of range");
            if(key=="--guidance" && x<=5){a.guidance=float(x);continue;}
            check(int(x)==x,"expected integer");
            if(key=="--seed")a.seed=int(x);
            else if(key=="--threads" && x>=1 && x<=64)a.threads=int(x);
            else if(key=="--steps" && x>=1 && x<=256)a.steps=int(x);
            else if(key=="--refine" && x<=12)a.refine=int(x);
            else throw std::invalid_argument("unknown option or budget "+key);
        }
    }
    check(int(!a.prompt.empty())+int(!a.spec.empty())+int(a.design.present())==1,"expected one outfit condition");
    check(a.design.present() || (a.design.side.empty() && a.design.back.empty() && a.design.palette.empty()),
          "incomplete design input");
    create(a);
    return 0;
}
int rigCheck(int argc,char** argv){
    check(argc==4 || argc==5,"genesis-outfit rig RIG.json NEW_DIR [POSE.json]");
    auto rig=layer::loadJson(argv[2]);
    auto parts=readRig(rig);
    auto controls=argc==5?layer::loadJson(argv[4]):JsonV(Json::objectValue);
    auto sample=pose(parts,controls);
    sample.info["rig"]=rig["id"];
    sample.info["rig_sha256"]=digest(rig);
    contact::Options opt;
    opt.sweep=argc==5;
    checkPose(sample,opt);
    layer::Stage stage(argv[3]);
    saveSample(stage.path,sample);
    stage.commit();
    std::cout<<parts.size()<<" links, "<<sample.mesh.faces.size()<<" triangles, PASS\n";
    return 0;
}
} // namespace outfit

int main(int argc,char** argv)try{
    using namespace outfit;
    if(argc>=2 && string(argv[1])=="rig")return rigCheck(argc,argv);
    if(argc>=2 && string(argv[1])=="render")return renderCommand(argc,argv);
    if(argc>=2 && string(argv[1])=="create")return wardrobeCommand(argc,argv);
    if(argc==5 && string(argv[1])=="apply"){outfit::apply(argv[2],argv[3],argv[4]);return 0;}
    if(argc==3 && string(argv[1])=="verify"){verifyHistory(argv[2]);return 0;}
    throw std::invalid_argument("genesis-outfit create|rig|render|apply MODEL WORLD INTENT.json|verify WORLD");
}catch(const outfit::ClearanceError& e){
    std::cerr<<e.what()<<'\n';return e.code;
}catch(const std::exception& e){
    std::cerr<<e.what()<<'\n';return 1;
}
