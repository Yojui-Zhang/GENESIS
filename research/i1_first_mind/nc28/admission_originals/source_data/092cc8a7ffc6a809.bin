#pragma once
#include "network.hpp"
#include "execution.hpp"
#include "rigid.hpp"
#include <memory>

// A structured local edit of a frozen solid. Coordinates are in coarse grid pitches.
namespace sections {
using layer::check;
using Pair = std::array<double,2>;
constexpr int N=24, XY=N*N, XYZ=XY*N;
constexpr double Mid=(N-1)/2., Pitch=1./Mid;

inline double bounded(const Json::Value& v,double lo,double hi) {
    check(v.isNumeric() && v.asDouble()>=lo && v.asDouble()<=hi,"number outside supported range");
    return v.asDouble();
}
inline Pair pair(const Json::Value& v,double lo,double hi) {
    check(v.isArray() && v.size()==2,"expected XY pair");
    return {bounded(v[0],lo,hi),bounded(v[1],lo,hi)};
}
struct Spec {
    int seed, tests=80000000;
    std::string profile, detail="coarse";
    double height=0, halfDepth=0;
    bool flat=false, selective=false;
    Pair axes{}, center{};
    Json::Value wall;
    explicit Spec(const Json::Value& req) {
        for(const auto& k:req.getMemberNames())
            check(k=="format" || k=="seed" || k=="height" || k=="profile" || k=="axes" ||
                  k=="center" || k=="original_first" || k=="max_tests" || k=="detail" || k=="pin" || k=="wall",
                  "unknown section attribute");
        check(req["format"]=="section-request-v1","unsupported section request");
        check(req["seed"].isInt(),"expected seed");
        seed=req["seed"].asInt();
        check(seed==17 || seed==29 || seed==43,"unknown section seed");
        if(req.isMember("max_tests")){
            check(req["max_tests"].isInt(),"integer budget required");
            tests=int(bounded(req["max_tests"],1,80000000));
        }
        const auto& h=req["height"];
        if(h.isString()){
            check(h=="flat" || h=="tall","unknown height class");
            flat=h=="flat";
        }else height=bounded(h,6,18);
        check(req["profile"].isString(),"section profile required");
        profile=req["profile"].asString();
        if(profile=="solid"){
            check(!req.isMember("axes") && !req.isMember("center"),"solid has no opening");
        }else{
            check(profile=="fixed" || profile=="scaled" || profile=="analytic","unknown section profile");
            center=pair(req["center"],-1,1);
            if(profile=="fixed"){
                check(!req.isMember("axes"),"fixed editor has no size control");
                axes={1.6,1.6};
            }else axes=pair(req["axes"],1.,3.);
        }
        if(req.isMember("detail")){
            check(req["detail"].isString(),"expected detail policy");
            detail=req["detail"].asString();
        }
        check(detail=="coarse" || ((profile=="scaled" || profile=="analytic") && (detail=="uniform" || detail=="adaptive")),
              "invalid detail policy for profile");
        if(req.isMember("original_first"))
            check(req["original_first"].isBool() && req["original_first"].asBool() &&
                  req.isMember("pin") && req.isMember("wall") && detail=="adaptive",
                  "original_first requires adaptive pin and wall checks");
        if(req.isMember("wall")){
            wall=req["wall"];
#ifdef GENESIS_DEPTH_STUDY
            if(wall.isObject() && wall.isMember("half_depth")){
                check(req.isMember("original_first"),"depth requires adaptive pin checks");
                halfDepth=bounded(wall["half_depth"],.125,1.5);
                if(wall.isMember("measure_first")){
                    check(wall["measure_first"].isBool() && wall["measure_first"].asBool() &&
                          wall["guide"].isBool() && wall["guide"].asBool(),"expected guided measure_first");
                    selective=true;
                }
            }
#endif
            check(profile=="scaled" && wall.isObject() && wall.size()==(selective?5u:halfDepth?4u:3u) &&
                  wall.isMember("minimum") && wall.isMember("allowance") && wall["guide"].isBool(),
                  "expected wall minimum, allowance and guide on a scaled section");
        }
    }
};

inline Json::Value manifest(const fs::path& dir,const std::string& sha) {
    auto file=dir/"manifest.json";
    check(!fs::is_symlink(dir) && !fs::is_symlink(file),"unexpected bundle symlink");
    auto bytes=verifiedBytes(file,sha,16384);
    Json::CharReaderBuilder opt;
    opt["rejectDupKeys"]=true;opt["failIfExtra"]=true;opt["stackLimit"]=16;
    std::unique_ptr<Json::CharReader> reader(opt.newCharReader());
    Json::Value value;
    std::string error;
    const char* data=reinterpret_cast<const char*>(bytes.data());
    check(reader->parse(data,data+bytes.size(),&value,&error) && value.isObject() &&
          value["format"]=="section-bundle-v1" && value["opset"]==17 &&
          value["files"].isObject() && value["files"].size()==9,"invalid section bundle");
    return value;
}

// Preserve the two central planes exactly, as in the offline E2k/E2m controls.
inline double span(const Field& field) {
    std::array<double,N> line;
    line.fill(std::numeric_limits<double>::infinity());
    for(int i=0;i<XYZ;++i) line[i%N]=std::min(line[i%N],double(field[i]));
    int a=0,b=N-1;
    while(a<N && line[a]>=0) ++a;
    while(b>=0 && line[b]>=0) --b;
    check(a>0 && b<N-1 && a<b,"empty or unbounded solid");
    return b-a+line[a]/(line[a]-line[a-1])+line[b]/(line[b]-line[b+1]);
}
inline Field compress(const Field& source,double scale) {
    check(scale>0 && scale<=1,"invalid height ratio");
    Field field(XYZ);
    for(int z=0;z<N;++z){
        const double s=std::clamp(Mid+std::copysign(.5+(std::abs(z-Mid)-.5)/scale,z-Mid),0.,N-1.);
        const int lo=int(s),hi=std::min(N-1,lo+1);
        const double t=s-lo;
        for(int p=0;p<XYZ;p+=N)
            field[p+z]=float((1-t)*source[p+lo]+t*source[p+hi]);
    }
    return field;
}
namespace {
struct Models {
    std::unique_ptr<Network> prior, editor;
    double flatScale;
    Models(execution::Resources& resources,const fs::path& dir,const Json::Value& meta,const Spec& req) {
        flatScale=bounded(meta["flat_scale"],.01,1);
        Ort::SessionOptions options;
        options.DisablePerSessionThreads();
        auto load=[&](const std::string& name){
            const auto file=dir/(name+"-"+std::to_string(req.seed)+".onnx");
            check(!fs::is_symlink(file) && fs::is_regular_file(file) && fs::file_size(file)<=2*1024*1024,
                  "bad section model file");
            return std::make_unique<Network>(resources.env,options,file,meta["files"]);
        };
        prior=load("prior");
        if(req.profile!="solid" && req.profile!="analytic") editor=load(req.profile);
    }
    Field solid(const Spec& req) {
        Field features(128), field(XYZ);
        for(int i=0;i<128;++i){
            const int h=req.flat?-1:1;
            features[i]=float(h*(i%2?-1:1)-(i%4>=2?-1:1))/16;
        }
        prior->run({{"features",&features}},{{"prediction",&field}});
        if(req.flat) return compress(field,flatScale);
        if(req.height>0) return compress(field,(req.height-1)/(span(field)-1));
        return field;
    }
    Field section(const Spec& req,const Pair& extent,const Pair& offset) {
        const bool fixed=req.profile=="fixed";
        Field features(2*XY),values(fixed?2*XY:XY);
        for(int i=0;i<XY;++i) for(int j=0;j<2;++j){
            double x=((j==0?i/N:i%N)-Mid)*(extent[j]/Mid)+offset[j]-req.center[j];
            features[2*i+j]=fixed?float(x):float(x)/float(req.axes[j]);
        }
        if(req.profile=="analytic"){
            // Elliptic radial field in normalized coordinates, not Euclidean distance.
            for(int i=0;i<XY;++i) values[i]=1.f-std::hypot(features[2*i],features[2*i+1]);
            return values;
        }
        editor->run({{"features",&features}},{{"prediction",&values}});
        return values;
    }
    Field edit(const Spec& req,const Field& solid) {
        if(req.profile=="solid") return solid;
        Field out=solid;
        const auto values=section(req,{Mid,Mid},{0,0});
        const bool fixed=req.profile=="fixed";
        const float scale=float(std::min(req.axes[0],req.axes[1])*Pitch);
        for(int i=0;i<XY;++i){
            if(fixed ? values[2*i]<=0 :
               std::abs(i/N-Mid-req.center[0])>req.axes[0]+1 ||
               std::abs(i%N-Mid-req.center[1])>req.axes[1]+1) continue;
            for(int p=i*N;p<(i+1)*N;++p){
                if(solid[p]>=0) continue;
                if(fixed) out[p]+=values[2*i+1]*float(Pitch)-solid[p];
                else out[p]=std::max(solid[p],values[i]*scale);
            }
        }
        return out;
    }
};
} // namespace
} // namespace sections
