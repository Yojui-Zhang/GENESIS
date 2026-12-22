// Isolated G2 Studio diagnostics. No world writer, no implicit fallback.
#include "section_detail.hpp"
#include "section_wall.hpp"
#include "axial_channel.hpp"
#include <chrono>
#include <iostream>
#include <utility>
#ifdef GENESIS_DEPTH_STUDY
#include "section_repair.hpp"
#endif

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
void evaluate(Models& model,Field solid,const Spec& spec,const Gauge& gauge,const fs::path& dir,JsonV& result,
              contact::Options& opt,bool adaptive) {
    if(spec.profile!="solid") for(double a:spec.axes) result["effective_axes"].append(a);
    if(gauge.enabled){
        result["gauge_radius"]=gauge.outer;
        result["gauge_sides"]=Sides;
    }
    const double minimum=support(solid,spec,result);
    auto field=model.edit(spec,solid);
    saveField(dir,field,result);
    result["coarse_queries"]=spec.profile=="solid"?0:XY;
    result["detail_queries"]=0;
    result["samples_per_axis"]=N;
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
        int sides=Sides;
        bool blocked=false;
        if(adaptive){
            const double free=layer::channel(mesh,spec.center[0]*Pitch,spec.center[1]*Pitch);
            result["channel_radius"]=free;
            result["channel_faces"]=Json::UInt64(mesh.faces.size());
            blocked=free-gauge.required*Pitch<=1e-10;
            if(!blocked && free-gauge.outer*Pitch<=1e-10){
                sides=96;
                result["gauge_sides"]=sides;
                result["gauge_radius"]=outerRadius(gauge.required,sides);
                if(free-result["gauge_radius"].asDouble()*Pitch<=1e-10){
                    result["status"]="UNVERIFIED";
                    result["reason"]="insufficient gauge resolution";
                    return;
                }
            }
        }
        auto pin=pinEnvelope(spec.center,Pitch,result["gauge_radius"].asDouble(),sides,false);
        auto& checkPin=result["pin_check"]=testGauge(mesh,pin,opt);
        if(!contact::passed(checkPin)){
            result["status"]=checkPin["status"];
            result["reason"]=checkPin.get("incomplete","pin clearance conflict");
            if(adaptive && blocked && checkPin["penetrating_pairs"].asInt()==1 &&
               checkPin["self_intersecting_links"].asInt()==0 && checkPin["unverified"].asInt()==0)
                result["confirmed_conflict"]=true;
            return;
        }
        if(blocked){
            result["status"]="UNVERIFIED";
            result["reason"]="inconsistent axial clearance";
            return;
        }
        if(spec.halfDepth && !measureDepth(mesh,spec,minimum,result)) return;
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
#ifdef GENESIS_DEPTH_STUDY
    if(argc>1 && std::string(argv[1])=="--repair") return repair(argc,argv);
#endif
    const bool seal=argc==6 && std::string(argv[5])=="--receipt";
    check(argc==5 || seal,"genesis-sections MODEL_DIR MANIFEST_SHA256 REQUEST.json NEW_DIRECTORY [--receipt]");
    const auto start=Clock::now();
    auto meta=manifest(argv[1],argv[2]);
    const auto req=layer::loadJson(argv[3]);
    Spec spec(req);
    JsonV result;
    const bool adaptive=req.isMember("original_first");
    Spec guided=spec;
    Gauge gauge(guided,req);
    check(!fs::is_symlink(argv[4]),"invalid output path");
    layer::Stage stage(argv[4]);
    execution::Resources resources("genesis-sections");
    Models model(resources,argv[1],meta,spec);
    result["format"]="section-diagnostic-v1";result["request"]=req;
    result["manifest_sha256"]=argv[2];
    result["backend"]="onnxruntime-cpu-f32";result["threads"]=resources.threads;
    result["scope"]="isolated static geometry";result["world_commit"]=false;
    result["meters_per_unit"]=JsonV();result["grid_pitch"]=Pitch;
    contact::Options budget;
    budget.max_tests=spec.tests;
    JsonV attempt;
    // The prior depends on the frozen model, seed and height only. Gauge
    // guidance changes axes; support() later mutates the private working copy.
    int priorRuns=0;
    auto generate=[&](){++priorRuns;return model.solid(spec);};
    const bool retain=adaptive && (spec.selective || guided.axes!=spec.axes) && resources.reserve(XYZ*sizeof(float));
    const Field original=retain?generate():Field{};
    int evaluations=0;
    auto run=[&](const Spec& edit){
        ++evaluations;
        check(edit.seed==spec.seed && edit.flat==spec.flat && edit.height==spec.height,
              "inconsistent prior input");
        evaluate(model,retain?original:generate(),edit,gauge,stage.path,attempt,budget,adaptive);
    };
    auto apply=[&](const Spec& edit){
        if(!edit.selective){run(edit);return;}
        Spec probe=edit;
        probe.wall["guide"]=false;
        run(probe);
        // Only a measured thickness violation authorizes another pass.
        // In particular, missing pairs, pin conflicts and budget exhaustion do not.
        if(attempt["status"]!="FAIL" || edit.wall["allowance"].asDouble()==0) return;
        const auto& evidence=std::as_const(attempt);
        const auto& wall=evidence["section"]["status"]=="FAIL" ?
            evidence["section"]["min_wall"] : evidence["depth_check"]["failed_wall"];
        if(!wall.isNumeric() || !(wall.asDouble()<edit.wall["minimum"].asDouble())) return;
        if(budget.max_tests<=0){
            attempt["status"]="UNVERIFIED";
            attempt["reason"]="contact budget exhausted before support";
            return;
        }
        JsonV prior=std::move(attempt);
        attempt=JsonV();
        run(edit);
        attempt["before_support"]=std::move(prior);
    };
    apply(adaptive?spec:guided);
    if(adaptive){
        if(attempt.get("confirmed_conflict",false).asBool() && guided.axes!=spec.axes){
            if(budget.max_tests>0){
                result["original_attempt"]=std::move(attempt);
                attempt=JsonV();
                apply(guided);
            }else{
                attempt["status"]="UNVERIFIED";
                attempt["reason"]="contact budget exhausted before refit";
            }
        }
        result["total_triangle_tests"]=Json::Int64(spec.tests-budget.max_tests);
    }
    for(const auto& k:attempt.getMemberNames())result[k]=std::move(attempt[k]);
    auto& usage=result["execution"];
    usage["ort_pool"]="process";
    usage["shared_limit_bytes"]=resources.limit;
    usage["retained_bytes"]=Json::UInt64(resources.retained());
    usage["prior_runs"]=priorRuns;
    usage["prior_reuses"]=evaluations-priorRuns;
    result["elapsed_ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    layer::report(stage.path,result);
    const auto receipt=seal?hashMesh(stage.path/"report.json"):std::string{};
    stage.commit();
    if(seal)std::cout<<receipt<<' ';
    std::cout<<result["status"].asString()<<'\n';
    return result["status"]=="PASS"?0:result["status"]=="FAIL"?2:3;
}catch(const std::exception& e){
    std::cerr<<e.what()<<'\n';return 1;
}
