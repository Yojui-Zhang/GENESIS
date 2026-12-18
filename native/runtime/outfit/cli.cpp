#include "components.hpp"
#include "studio.hpp"
#include <iostream>

namespace outfit {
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
    throw std::invalid_argument("genesis-outfit rig RIG.json NEW_DIR [POSE.json]");
}catch(const outfit::ClearanceError& e){
    std::cerr<<e.what()<<'\n';return e.code;
}catch(const std::exception& e){
    std::cerr<<e.what()<<'\n';return 1;
}
