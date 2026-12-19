// Isolated G2 Studio diagnostics. No world writer, no implicit fallback.
#include "section_detail.hpp"
#include "section_wall.hpp"
#include <chrono>
#include <iostream>

namespace sections {
using JsonV=Json::Value;
using Clock=std::chrono::steady_clock;
std::string sha(const void* ptr,size_t bytes) {
    unsigned char raw[32];
    SHA256(static_cast<const unsigned char*>(ptr),bytes,raw);
    std::ostringstream out;
    for(auto v:raw) out<<std::hex<<std::setfill('0')<<std::setw(2)<<int(v);
    return out.str();
}
std::string hashMesh(const fs::path& path) {
    auto bytes=layer::read<unsigned char>(path,fs::file_size(path));
    return sha(bytes.data(),bytes.size());
}
void saveField(const fs::path& dir,const Field& field,JsonV& info) {
    std::ofstream out(dir/"coarse.f32",std::ios::binary);
    size_t bytes=field.size()*sizeof(float);
    out.write(reinterpret_cast<const char*>(field.data()),bytes);
    out.close();
    check(bool(out),"field write failed");
    info["field_sha256"]=sha(field.data(),bytes);
}
Mesh extractCoarse(Field field) {
    for(float& d:field){
        check(std::isfinite(d),"nonfinite coarse field");
        if(std::abs(d)<1.e-5f) d=d<0?-1.e-5f:1.e-5f;
    }
    return extractDepth(field,N);
}
void measure(const Mesh& mesh,JsonV& result) {
    Vec lo=mesh.points.front(),hi=lo;
    for(const auto& p:mesh.points) for(int d=0;d<3;++d){
        lo[d]=std::min(lo[d],p[d]);hi[d]=std::max(hi[d],p[d]);
    }
    for(int d=0;d<3;++d) result["span"].append((hi[d]-lo[d])/Pitch);
}
bool validate(const Mesh& mesh,const Spec& spec,contact::Options& opt,JsonV& result) {
    measure(mesh,result);
    auto counts=topology(mesh);
    const bool shape=counts==std::vector<int>{spec.profile=="solid"?2:0};
    for(int n:counts) result["components"].append(n);
    result["topology"]=shape;
    if(opt.max_tests<=0){
        result["status"]="UNVERIFIED";result["reason"]="contact budget exhausted";return false;
    }
    auto& audit=result["static"]=contact::audit(mesh,JsonV(Json::objectValue),opt);
    opt.max_tests-=audit["triangle_tests"].asInt64();
    if(!shape){
        result["status"]="FAIL";result["reason"]="unexpected topology";return false;
    }
    if(!contact::passed(audit)){
        result["status"]=audit["status"];
        result["reason"]=audit.get("incomplete","self intersection");
        return false;
    }
    result["status"]="PASS";
    return true;
}
void evaluate(Models& model,const Spec& spec,const Gauge& gauge,const fs::path& dir,JsonV& result) {
    auto solid=model.solid(spec);
    const double minimum=support(solid,spec,result);
    auto field=model.edit(spec,solid);
    saveField(dir,field,result);
    result["coarse_queries"]=spec.profile=="solid"?0:XY;
    result["detail_queries"]=0;
    result["samples_per_axis"]=N;
    contact::Options opt;
    opt.max_tests=spec.tests;
    Mesh mesh;
    try{
        mesh=extractCoarse(field);
        layer::validate(mesh);
        JsonV coarse;
        if(!validate(mesh,spec,opt,coarse) || spec.detail=="coarse"){
            for(const auto& k:coarse.getMemberNames()) result[k]=std::move(coarse[k]);
            if(result["status"]!="PASS") return;
        }else{
            result["coarse_check"]=std::move(coarse);
            mesh=detail(model,spec,solid,field,result);
            if(!validate(mesh,spec,opt,result)) return;
        }
    }catch(const std::domain_error& e){
        result["status"]="FAIL";result["reason"]=e.what();return;
    }
    if(!measureSection(mesh,spec,minimum,result)) return;
    if(gauge.enabled){
        if(opt.max_tests<=0){
            result["status"]="UNVERIFIED";result["reason"]="contact budget exhausted";return;
        }
        auto pin=gauge.envelope(spec.center);
        auto& checkPin=result["pin_check"]=testGauge(mesh,pin,opt);
        if(!contact::passed(checkPin)){
            result["status"]=checkPin["status"];
            result["reason"]=checkPin.get("incomplete","pin clearance conflict");
            return;
        }
        auto folder=dir/"gauge";
        check(fs::create_directory(folder),"cannot create gauge folder");
        JsonV meta;
        layer::writeMesh(folder,pin,meta,false,17);
        result["gauge_sha256"]=hashMesh(folder/"mesh.obj");
    }
    layer::writeMesh(dir,mesh,result,false,17);
    result["mesh_sha256"]=hashMesh(dir/"mesh.obj");
}
} // namespace sections

int main(int argc,char** argv) try {
    using namespace sections;
    check(argc==5,"genesis-sections MODEL_DIR MANIFEST_SHA256 REQUEST.json NEW_DIRECTORY");
    const auto start=Clock::now();
    auto meta=manifest(argv[1],argv[2]);
    const auto req=layer::loadJson(argv[3]);
    Spec spec(req);
    JsonV result;
    Gauge gauge(spec,req,result);
    if(spec.profile!="solid") for(double a:spec.axes) result["effective_axes"].append(a);
    check(!fs::is_symlink(argv[4]),"invalid output path");
    layer::Stage stage(argv[4]);
    Ort::Env env(ORT_LOGGING_LEVEL_ERROR,"genesis-sections");
    Models model(env,argv[1],meta,spec);
    result["format"]="section-diagnostic-v1";result["request"]=req;
    result["manifest_sha256"]=argv[2];
    result["backend"]="onnxruntime-cpu-f32";result["threads"]=2;
    result["scope"]="isolated static geometry";result["world_commit"]=false;
    result["meters_per_unit"]=JsonV();result["grid_pitch"]=Pitch;
    evaluate(model,spec,gauge,stage.path,result);
    result["elapsed_ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    layer::report(stage.path,result);
    stage.commit();
    std::cout<<result["status"].asString()<<'\n';
    return result["status"]=="PASS"?0:result["status"]=="FAIL"?2:3;
}catch(const std::exception& e){
    std::cerr<<e.what()<<'\n';return 1;
}
