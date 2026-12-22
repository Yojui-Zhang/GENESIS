#pragma once
#include <iostream>
#include "asset_mesh.hpp"
#include "section_wall.hpp"
#include "axial_channel.hpp"

namespace sections {
bool validate(const Mesh&,const Spec&,contact::Options&,Json::Value&);

// Receipts must come from a trusted local generator. Read each asset once, and
// parse only the buffer whose digest was bound to that receipt.
inline std::string sealedText(const fs::path& file,const std::string& seal,size_t limit){
    check(!fs::is_symlink(file),"unexpected asset link");
    auto bytes=verifiedBytes(file,seal,limit);
    return {bytes.begin(),bytes.end()};
}

inline Json::Value receipt(const fs::path& dir,const std::string& seal,const std::string& manifestHash){
    check(!fs::is_symlink(dir) && !fs::is_symlink(dir/"gauge"),"unexpected directory link");
    auto raw=sealedText(dir/"report.json",seal,1024*1024);
    Json::CharReaderBuilder reader;
    reader["rejectDupKeys"]=true;
    reader["failIfExtra"]=true;
    reader["stackLimit"]=32;
    Json::Value r;
    std::string errors;
    std::istringstream input(raw);
    check(Json::parseFromStream(reader,input,&r,&errors) && r["format"]=="section-diagnostic-v1" &&
          r["status"]=="PASS" && r["manifest_sha256"]==manifestHash && r["grid_pitch"]==Pitch &&
          r["world_commit"]==false && r["request"]["original_first"]==true,"invalid section receipt");
    check(sealedText(dir/"coarse.f32",r["field_sha256"].asString(),XYZ*sizeof(float)).size()==XYZ*sizeof(float),
          "field size mismatch");
    sealedText(dir/"gauge/mesh.obj",r["gauge_sha256"].asString(),256*1024);
    return r;
}

inline bool inspectAsset(const fs::path& dir,const Json::Value& r,double depth,contact::Options& opt,
                         Json::Value& audit){
    const auto& req=r["request"];
    Spec original(req),guided=original;
    Gauge gauge(guided,req);
    Spec spec=original;
    spec.axes=pair(r["effective_axes"],1,3);
    check(gauge.enabled && (spec.axes==original.axes ||
          (spec.axes==guided.axes && r["original_attempt"]["confirmed_conflict"]==true)),"invalid effective axes");
    spec.halfDepth=depth;
    double minimum=bounded(spec.wall["minimum"],.1,2);
    std::istringstream input(sealedText(dir/"mesh.obj",r["mesh_sha256"].asString(),8*1024*1024));
    auto mesh=layer::parseMesh(input);
    if(!validate(mesh,spec,opt,audit)) return false;
    const int sides=r["gauge_sides"].asInt();
    check(sides==48 || sides==96,"invalid pin envelope");
    const double outer=outerRadius(gauge.required,sides);
    double free=layer::channel(mesh,spec.center[0]*Pitch,spec.center[1]*Pitch);
    check(free-outer*Pitch>1e-10,"insufficient envelope clearance");
    auto pin=pinEnvelope(spec.center,Pitch,outer,sides,false);
    if(opt.max_tests<=0){audit["status"]="UNVERIFIED";return false;}
    auto contactCheck=testGauge(mesh,pin,opt);
    if(!contact::passed(contactCheck)){audit["status"]=contactCheck["status"];return false;}
    if(!measureSection(mesh,spec,minimum,audit)) return false;
    double volume=0, error=0;
    for(const auto& f:mesh.faces)
        volume+=layer::dot(mesh.points[f[0]],layer::cross(mesh.points[f[1]],mesh.points[f[2]]));
    check(std::abs(volume)>1e-12,"empty volume");
    for(int i=0;i<64;++i){
        double a=i*2*Pi/64;
        double ideal=1/std::hypot(std::cos(a)/spec.axes[0],std::sin(a)/spec.axes[1]);
        error+=std::abs(audit["section"]["inner"][i].asDouble()-ideal);
    }
    audit["volume"]=std::abs(volume)/6;
    audit["mae_mm"]=error*Pitch*1000/64;
    return measureDepth(mesh,spec,minimum,audit);
}

inline bool withinRepairLimits(double change,double errorIncrease){
    return std::abs(change)<=.05 && errorIncrease<=.10;
}

inline void selectRepair(int argc,char** argv,contact::Options& budget,Json::Value& result){
    size_t pos=0;
    const double depth=std::stod(argv[3],&pos);
    check(pos==std::string(argv[3]).size() && depth>=.125 && depth<=1.5,"invalid depth");
    auto source=receipt(argv[5],argv[6],argv[2]);
    check(!source["request"]["wall"].isMember("half_depth"),"expected original section");
    result["source"]=argv[6];
    result["half_depth"]=depth;
    auto& a=result["original"];
    if(inspectAsset(argv[5],source,depth,budget,a)){
        result["decision"]="KEEP";
        result["selected"]=argv[6];
        return;
    }
    result["decision"]="UNVERIFIED";
    if(a["status"]!="FAIL" || !a["depth_check"]["failed_wall"].isNumeric()) return;
    if(argc==7){result["decision"]="NEEDS_REPAIR";return;}
    auto candidate=receipt(argv[7],argv[8],argv[2]);
    auto expected=source["request"];
    const auto& requested=candidate["request"]["wall"]["half_depth"];
    check(requested.isNumeric() && requested.asDouble()==depth,"repair depth mismatch");
    expected["wall"]["half_depth"]=requested;
    expected["wall"]["measure_first"]=true;
    check(candidate["request"]==expected && source["effective_axes"]==candidate["effective_axes"],
          "repair condition mismatch");
    auto& b=result["candidate"];
    if(!inspectAsset(argv[7],candidate,depth,budget,b)) return;
    double delta=b["volume"].asDouble()/a["volume"].asDouble()-1;
    double error=b["mae_mm"].asDouble()-a["mae_mm"].asDouble();
    result["volume_delta"]=delta;
    result["error_delta_mm"]=error;
    if(!withinRepairLimits(delta,error)){result["decision"]="REJECT";return;}
    result["decision"]="REPLACE";
    result["selected"]=argv[8];
}

// --repair MANIFEST_SHA256 DEPTH TESTS ORIGINAL SEAL [CANDIDATE SEAL]
inline int repair(int argc,char** argv){
    check(argc==7 || argc==9,"invalid repair arguments");
    contact::Options budget;
    size_t pos=0;
    auto limit=std::stoll(argv[4],&pos);
    check(pos==std::string(argv[4]).size() && limit>=1 && limit<=80000000,"invalid repair budget");
    budget.max_tests=limit;
    Json::Value result;
    result["world_commit"]=false;
    selectRepair(argc,argv,budget,result);
    result["triangle_tests"]=Json::Int64(limit-budget.max_tests);
    Json::StreamWriterBuilder writer;
    writer["indentation"]="";
    std::cout<<Json::writeString(writer,result)<<'\n';
    return result.isMember("selected")?0:3;
}
}
