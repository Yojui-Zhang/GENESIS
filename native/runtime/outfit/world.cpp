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
// All participating writers lock the directory inode, including on the
// first edit. The commit point is a single rename of a complete revision.
class Authority {
    int fd=-1;
public:
    explicit Authority(const fs::path& path){
        fd=::open(path.c_str(),O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        check(fd>=0,"world must be a directory");
        if(::flock(fd,LOCK_EX)!=0){
            ::close(fd);
            throw std::runtime_error("failed to lock world");
        }
    }
    Authority(const Authority&)=delete;
    Authority& operator=(const Authority&)=delete;
    ~Authority(){if(fd>=0)::close(fd);}
};
struct Head {
    int revision=-1;
    string hash;
    JsonV report;
    std::set<string> ids;
};
void verifyFiles(const fs::path& dir,const JsonV& report){
    const auto& files=report["files"];
    requireKeys(files,{"mesh.obj","rest.f64","color.f32","state.json","observation.png"});
    for(const string& f:{"mesh.obj","rest.f64","color.f32","state.json"})
        check(files.isMember(f),"missing committed file");
    for(const auto& f:files.getMemberNames())
        check(fileDigest(dir/f)==files[f].asString(),"changed asset "+f);
}
Head history(const fs::path& path,bool thorough){
    Head head;
    size_t count=0;
    for(auto& e:fs::directory_iterator(path)){
        auto key=e.path().filename().string();
        if(key.size()!=7 || key[0]!='r' || key.find_first_not_of("0123456789",1)!=string::npos)continue;
        check(!e.is_symlink() && e.is_directory(),"invalid world revision");
        ++count;
    }
    check(count>0 && count<=1000000,"empty or oversized world");
    string owner;
    for(int i=0;i<int(count);++i){
        auto dir=path/name(i);
        check(!fs::is_symlink(dir) && !fs::is_symlink(dir/"revision.sha256"),"symlinked history");
        auto stamp=layer::read<char>(dir/"revision.sha256",64);
        auto sha=fileDigest(dir/"report.json",1024*1024);
        check(string(stamp.begin(),stamp.end())==sha,"corrupt revision");
        auto info=layer::loadJson(dir/"report.json");
        const auto& event=info["event"];
        if(!i)owner=identifier(info["owner"]);
        check(info["format"]=="outfit-asset-v1" && info["owner"]==owner && event["actor"]==owner &&
              info["revision"]==i && info.get("parent_sha256","").asString()==head.hash &&
              contact::passed(info["collision"]) && head.ids.insert(identifier(event["event_id"])).second,
              "invalid world chain or repeated event");
        if(thorough || i+1==int(count))verifyFiles(dir,info);
        head.revision=i;
        head.hash=sha;
        head.report=std::move(info);
    }
    return head;
}
Outfit reopen(const fs::path& dir,const JsonV& report,Models& net){
    Outfit out;
    auto& state=out.state;
    state=layer::loadJson(dir/"state.json");
    check(state["format"]=="outfit-state-v1" && state["revision"]==report["revision"] &&
          state["owner"]==report["owner"] && state["event"]==report["event"] &&
          state["pose"]==report["pose"] && digest(state["rig"])==report["rig_sha256"].asString() &&
          digest(net.manifest())==state["model_sha256"].asString() && state["weights"]==net.manifest()["source"],
          "wrong model, rig or version");
    const auto& links=report["links"];
    check(links.isArray() && links.size()<=128,"invalid stored link count");
    Mesh mesh=layer::loadMesh(dir/"mesh.obj");
    auto rest=layer::read<Vec>(dir/"rest.f64",mesh.points.size());
    auto colors=layer::read<RGB>(dir/"color.f32",mesh.points.size());
    size_t first=0,face=0;
    std::set<string> itemIds;
    for(auto& link:links){
        check(link["first_vertex"].asUInt()==first && link["first_face"].asUInt()==face,"stored link offsets");
        const size_t n=link["vertices"].asUInt(),m=link["faces"].asUInt();
        check(n && n<=rest.size()-first && m && m<=mesh.faces.size()-face,"stored link range");
        Part p;
        p.link=link;
        if(link.isMember("item_id"))itemIds.insert(identifier(link["item_id"]));
        p.rest.points.assign(rest.begin()+first,rest.begin()+first+n);
        p.colors.assign(colors.begin()+first,colors.begin()+first+n);
        for(size_t j=face;j<face+m;++j){
            auto tri=mesh.faces[j];
            for(auto& k:tri){
                check(k>=int(first) && k<int(first+n),"stored face crosses links");
                k-=int(first);
            }
            p.rest.faces.push_back(tri);
        }
        finalize(p);
        check(p.link==link,"changed rest geometry or color");
        out.pieces.push_back(std::move(p));
        first+=n;face+=m;
    }
    check(first==rest.size() && face==mesh.faces.size() && state["items"].isObject() &&
          state["items"].size()==itemIds.size(),"incomplete world");
    for(auto& id:itemIds)check(state["items"].isMember(id) && state["items"][id]["id"]==id,"item missing");
    auto previous=pose(out.pieces,state["pose"]);
    check(previous.mesh.points==mesh.points,"stored pose mismatch");
    return out;
}
void adjust(Outfit& world,const JsonV& event,Models& net){
    string id=identifier(event["id"]);
    auto& items=world.state["items"];
    check(items.isMember(id),"adjust unknown item");
    const auto& changes=event["changes"];
    requireKeys(changes,{"color","pattern","trim","offset_mm","scale"});
    check(!changes.empty(),"empty adjustment");
    JsonV updated=items[id];
    for(const auto& key:changes.getMemberNames())updated[key]=changes[key];
    const auto& rig=world.state["rig"];
    updated=validateItem(updated,rig,net.manifest());
    check(updated!=items[id],"unchanged item");
    const auto& previous=items[id];
    auto offset=[](const JsonV& spec){
        Vec v{};
        if(spec.isMember("offset_mm")){
            v=layer::vector(spec["offset_mm"]);
            for(double& d:v)d*=.001;
        }
        return v;
    };
    Vec delta=layer::minus(offset(updated),offset(previous));
    double ratio=updated.get("scale",1.).asDouble()/previous.get("scale",1.).asDouble();
    auto& trace=world.state["generation"][id];
    for(auto& part:world.pieces){
        if(part.link.get("item_id","")!=id)continue;
        if(part.link["role"]=="clothing"){
            textile(part,updated,updated["color"].asString());
        }else{
            string socket=identifier(part.link["socket"]);
            auto& placement=trace[socket];
            Vec center=layer::vector(placement["center_m"]);
            if(ratio!=1. || delta!=Vec{}){
                for(auto& v:part.rest.points)for(int d=0;d<3;++d)
                    v[d]=center[d]+delta[d]+(v[d]-center[d])*ratio;
                for(int d=0;d<3;++d)placement["center_m"][d]=center[d]+delta[d];
                placement["scale"]=updated.get("scale",1.);
            }
            if(changes.isMember("color")){
                // Recreate paint in template vertex order only. Re-running
                // placement here would move a fitted buckle after an edit.
                JsonV ignored;
                auto painted=accessory(rig,{},updated,ignored);
                auto match=std::find_if(painted.begin(),painted.end(),[&](const Part& p){
                    return p.link["id"]==part.link["id"];
                });
                check(match!=painted.end() && match->colors.size()==part.colors.size(),"paint topology changed");
                part.colors=std::move(match->colors);
            }
        }
        auto prior=part.link["geometry_sha256"];
        finalize(part);
        if(ratio==1. && delta==Vec{})check(part.link["geometry_sha256"]==prior,"color changed geometry");
    }
    items[id]=updated;
}
contact::Options transition(Outfit& world,const JsonV& event,Models& net){
    auto& state=world.state;
    string op=identifier(event["op"]);
    contact::Options opt;
    if(op=="pose"){
        requireKeys(event,{"format","expected_revision","actor","op","event_id","angles"});
        const auto& angles=event["angles"];
        check(angles.isObject() && !angles.empty(),"missing joint angles");
        opt.start=state["pose"];opt.sweep=true;
        for(const auto& id:angles.getMemberNames())state["pose"][id]=layer::scalar(angles[id]);
        check(opt.start!=state["pose"],"unchanged pose");
    }else if(op=="adjust"){
        requireKeys(event,{"format","expected_revision","actor","op","event_id","id","changes"});
        adjust(world,event,net);
    }else{
        check(op=="equip" || op=="unequip" || op=="replace","unknown wardrobe intent");
        if(op=="unequip")requireKeys(event,{"format","expected_revision","actor","op","event_id","id"});
        else requireKeys(event,{"format","expected_revision","actor","op","event_id","item"});
        if(op!="equip"){
            string id=identifier(op=="unequip"?event["id"]:event["item"]["id"]);
            check(state["items"].isMember(id),"missing item");
            auto& parts=world.pieces;
            parts.erase(std::remove_if(parts.begin(),parts.end(),[&](const Part& p){
                return p.link.get("item_id","")==id;
            }),parts.end());
            state["items"].removeMember(id);state["generation"].removeMember(id);
        }
        if(op!="unequip")equip(world,net,event["item"]);
    }
    return opt;
}
} // namespace

void apply(const fs::path& model,const fs::path& path,const fs::path& input){
    auto start=Clock::now();
    auto event=layer::loadJson(input);
    check(event["format"]=="outfit-intent-v1" && event["expected_revision"].isInt(),"invalid wardrobe intent");
    auto id=identifier(event["event_id"]);
    Authority authority(path);
    Head head=history(path,false);
    check(head.report["owner"]==identifier(event["actor"]),"wrong actor");
    check(!head.ids.count(id),"event replay");
    check(event["expected_revision"]==head.revision,"stale revision");
    Models net(model,2);
    auto world=reopen(path/name(head.revision),head.report,net);
    auto options=transition(world,event,net);
    world.state["parent_sha256"]=head.hash;
    world.state["event"]=event;
    world.state["revision"]=head.revision+1;
    auto next=path/name(head.revision+1);
    layer::Stage stage(next);
    writeRevision(stage.path,world,options,start);
    stage.commit();
    std::cout<<next<<" "<<id<<" PASS\n";
}
void verifyHistory(const fs::path& path){
    Authority lock(path);
    Head head=history(path,true);
    std::cout<<(head.revision+1)<<" revisions, "<<head.hash<<" PASS\n";
}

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
