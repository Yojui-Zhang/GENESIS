#include "wardrobe.hpp"
#include "../asset_mesh.hpp"
#include <chrono>
#include <iomanip>
#include <iostream>
#include <set>
#include <sstream>
#include <fcntl.h>
#include <sys/file.h>

namespace outfit {
namespace {
using Clock=std::chrono::steady_clock;
string name(int revision){
    check(revision>=0 && revision<=999999,"revision budget");
    std::ostringstream s;
    s<<'r'<<std::setw(6)<<std::setfill('0')<<revision;
    return s.str();
}
void bytes(const fs::path& path,const void* data,size_t n){
    std::ofstream stream(path,std::ios::binary);
    stream.write(static_cast<const char*>(data),n);
    stream.close();
    check(bool(stream),"asset write failed");
}
void writeRevision(const fs::path& dir,Outfit& world,const contact::Options& options,Clock::time_point start){
    auto& state=world.state;
    auto sample=pose(world.pieces,state["pose"]);
    auto& report=sample.info;
    report["revision"]=state["revision"];
    report["owner"]=state["owner"];
    report["event"]=state["event"];
    report["rig"]=state["rig"]["id"];
    report["rig_sha256"]=digest(state["rig"]);
    report["weights"]=state["weights"];
    if(state.isMember("parent_sha256"))report["parent_sha256"]=state["parent_sha256"];
    checkPose(sample,options);
    std::vector<Vec> rest;
    rest.reserve(sample.mesh.points.size());
    for(auto& part:world.pieces)rest.insert(rest.end(),part.rest.points.begin(),part.rest.points.end());
    bytes(dir/"rest.f64",rest.data(),rest.size()*sizeof(Vec));
    Json::StreamWriterBuilder cfg;
    cfg["indentation"]="  ";
    auto data=Json::writeString(cfg,state);
    check(data.size()<=1024*1024,"state size budget");
    bytes(dir/"state.json",data.data(),data.size());
    for(string key:{"rest.f64","state.json","observation.png"})
        if(fs::exists(dir/key))report["files"][key]=fileDigest(dir/key);
    report["generation_and_check_ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    saveSample(dir,sample);
    string hash=fileDigest(dir/"report.json");
    bytes(dir/"revision.sha256",hash.data(),hash.size());
}
} // namespace

void create(const Create& req){
    auto start=Clock::now();
    layer::Stage stage(req.world);
    auto dir=stage.path/name(0);
    check(fs::create_directory(dir),"cannot stage world");
    Models net(req.model,req.threads);
    auto world=generate(net,req,dir);
    world.state["event"]["op"]="create";
    world.state["event"]["actor"]=world.state["owner"];
    world.state["event"]["event_id"]="create";
    writeRevision(dir,world,{},start);
    stage.commit();
    std::cout<<(req.world/name(0))<<" "<<world.state["items"].size()<<" items, PASS\n";
}
} // namespace outfit
