#include "model.hpp"
#include <charconv>
#include <iostream>
#include <torch/cuda.h>
#ifdef GENESIS_CUDA_STATS
#include <c10/cuda/CUDACachingAllocator.h>
#endif

namespace teacher {
namespace {
int integer(const string& s,int lo,int hi) {
    int n=0;
    const auto* end=s.data()+s.size();
    auto [ptr,ec]=std::from_chars(s.data(),end,n);
    check(ec==std::errc{} && ptr==end && n>=lo && n<=hi, "integer outside range");
    return n;
}
double scalar(const string& s,double lo,double hi) {
    size_t used=0;
    double v=std::stod(s,&used);
    check(used==s.size() && v>=lo && v<=hi, "scalar outside range");
    return v;
}
Options parse(int argc,char** argv) {
    check(argc>=4,"genesis-tripo MODEL_DIR INPUT.png|DIRECTORY NEW_DIR [--device cuda|cpu] [--key GRAY] "
          "[--side 65|129|257] [--ratio FRACTION] [--chunk N] [--threshold DENSITY] [--threads N] "
          "[--limit N] [--max-faces N] [--dense] [--diagnostic] [--gray]");
    Options opts;
    opts.model=argv[1];opts.input=argv[2];opts.out=argv[3];
    for(int i=4;i<argc;++i) {
        string k=argv[i];
        if(k=="--diagnostic"){opts.diagnostic=true;continue;}
        if(k=="--dense"){opts.dense=true;continue;}
        if(k=="--gray"){opts.gray=true;continue;}
        check(++i<argc,"missing option value");
        string value=argv[i];
        if(k=="--side") opts.side=integer(value,65,257);
        else if(k=="--key") opts.key=integer(value,0,255);
        else if(k=="--chunk") opts.chunk=integer(value,256,262144);
        else if(k=="--threads") opts.threads=integer(value,1,64);
        else if(k=="--limit") opts.limit=integer(value,1,2048);
        else if(k=="--max-faces") opts.maxFaces=integer(value,1,5000000);
        else if(k=="--device") opts.device=value;
        else if(k=="--threshold") opts.threshold=scalar(value,.01,100.);
        else if(k=="--ratio") opts.ratio=scalar(value,.4,1.);
        else throw std::invalid_argument("unknown argument "+k);
    }
    check(opts.side==65 || opts.side==129 || opts.side==257,"unsupported field side");
    check(opts.device=="cuda" || opts.device=="cpu","device must be cuda or cpu");
    return opts;
}
double ms(Clock::time_point start) {
    return std::chrono::duration<double,std::milli>(Clock::now()-start).count();
}
using Point=std::array<float,3>;
int index(int x,int y,int z,int n){return (x*n+y)*n+z;}

Field sample(const ImageTeacher& model,const Options& opts,int side,Json::Value& report) {
    Field low;
    if(!opts.dense && side>65) low=sample(model,opts,(side+1)/2,report);
    int count=0;
    vector<Point> points;
    vector<int> indices;
    Field values(side*side*side);
    auto flush=[&]{
        if(indices.empty()) return;
        auto inputs=at::from_blob(points.data(),{int64_t(points.size()),3},at::kFloat);
        auto data=model.query(inputs.to(model.device)).select(1,0).to(at::kCPU,at::kFloat).contiguous();
        auto ptr=data.data_ptr<float>();
        for(size_t i=0;i<indices.size();++i) {
            check(std::isfinite(ptr[i]),"non-finite implicit field");
            values[indices[i]]=ptr[i];
        }
        count+=int(indices.size());
        indices.clear();points.clear();
    };
    for(int i=0;i<int(values.size());++i) {
        const int x=i/(side*side),y=i/side%side,z=i%side;
        if(!low.empty()) {
            // Reuse measured grid nodes. Interpolate only far from sign changes.
            const int m=(side+1)/2;
            if(!((x|y|z)&1)) {
                values[i]=low[index(x/2,y/2,z/2,m)];
                continue;
            }
            const int u=std::min(x/2,m-2),v=std::min(y/2,m-2),w=std::min(z/2,m-2);
            float lo=1.e30f,hi=-1.e30f,interp=0;
            for(int a=0;a<2;++a) for(int b=0;b<2;++b) for(int c=0;c<2;++c){
                float t=low[index(u+a,v+b,w+c,m)];
                lo=std::min(lo,t); hi=std::max(hi,t);
                const int weight=(2-std::abs(x-2*(u+a)))*(2-std::abs(y-2*(v+b)))*(2-std::abs(z-2*(w+c)));
                interp+=t*(weight*.125f);
            }
            if(lo>1.75f || hi< -1.75f) {values[i]=interp;continue;}
        }
        points.push_back({2.f*x/(side-1)-1,2.f*y/(side-1)-1,2.f*z/(side-1)-1});
        indices.push_back(i);
        if(int(indices.size())==opts.chunk)flush();
    }
    flush();
    Json::Value level;
    level["side"]=side;level["queries"]=count;
    report["levels"].append(level);
    return values;
}

void colors(const ImageTeacher& model,const Mesh& mesh,const Options& opts,const fs::path& out) {
    std::ofstream stream(out/"color.f32",std::ios::binary);
    for(size_t i=0;i<mesh.points.size();i+=opts.chunk) {
        int64_t n=std::min(mesh.points.size()-i, size_t(opts.chunk));
        auto p=at::from_blob(const_cast<Vec*>(&mesh.points[i]),{n,3},at::kDouble);
        auto rgb=model.query(p.to(model.device,at::kFloat)).narrow(1,1,3).to(at::kCPU,at::kFloat).contiguous();
        check(at::isfinite(rgb).all().item<bool>(),"non-finite display color");
        stream.write(static_cast<const char*>(rgb.data_ptr()),n*3*sizeof(float));
    }
    stream.close();
    check(bool(stream),"display color write failure");
}

Json::Value generate(ImageTeacher& model,const Options& opts,const fs::path& file,const fs::path& target,
                     const Json::Value& base) {
    layer::Stage stage(target);
    auto log=base;
    check(fs::is_regular_file(file) && fs::file_size(file)<=64*1024*1024,"image size");
    log["input_sha256"]=sha256(file);
    const auto start=Clock::now();
    model.encode(file,stage.path,log);
    synchronize(model.device);
    log["encode_ms"]=ms(start);
    const auto decode=Clock::now();
    auto field=sample(model,opts,opts.side,log);
    log["query_ms"]=ms(decode);
    if(opts.diagnostic) dump(stage.path/"implicit.f32",at::from_blob(field.data(),{int64_t(field.size())},at::kFloat));
    const auto extractStart=Clock::now();
    // Force a minimum *fraction* of each bracketed grid edge. A global absolute
    // epsilon has different effects for log density, narrow SDFs and saturated cells.
    const int n=opts.side;
    int changes=0;
    for(int i=0;i<int(field.size());++i) {
        auto& v=field[i];
        float minAbs=1.e-8f;
        auto consider=[&](int step) {
            const float other=field[i+step];
            if((other<0)!=(v<0)) minAbs=std::max(minAbs,.0005f*std::abs(other));
        };
        int stride=1;
        for(int d=0;d<3;++d,stride*=n) {
            int q=i/stride%n;
            if(q)consider(-stride);
            if(q+1<n)consider(stride);
        }
        if(std::abs(v)<minAbs) {v=v<0 ? -minAbs : minAbs;++changes;}
    }
    log["adjusted"]=changes;
    log["min_edge_ratio"]=.0005;
    log["max_faces"]=opts.maxFaces;
    auto mesh=extractDepth(field,n,opts.maxFaces);
    layer::validate(mesh);
    log["extraction_ms"]=ms(extractStart);
    if(model.color() && !opts.gray) {
        colors(model,mesh,opts,stage.path);
        log["display_color"]="estimated RGB, includes lighting";
    }
    log["compute_ms"]=ms(start);
    layer::writeMesh(stage.path,mesh,log,true);
    log["total_ms"]=ms(start);
#ifdef GENESIS_CUDA_STATS
    if(model.device.is_cuda()){
        auto stats=c10::cuda::CUDACachingAllocator::getDeviceStats(0);
        log["peak_cuda_allocated"]=Json::Int64(stats.allocated_bytes[0].peak);
        log["peak_cuda_reserved"]=Json::Int64(stats.reserved_bytes[0].peak);
    }
#endif
    layer::report(stage.path,log);
    stage.commit();
    std::cout<<file.filename()<<" "<<log["faces"]<<" faces "<<log["compute_ms"]<<" ms\n"<<std::flush;
    return log;
}
} // namespace
} // namespace teacher

int main(int argc,char** argv) try {
    using namespace teacher;
    c10::InferenceMode guard;
    auto opts=parse(argc,argv);
    check(!fs::exists(opts.out),"output exists");
    auto meta=readJson(opts.model/"native.json");
    check(meta["format"]=="image-teacher-v1" && meta["name"]=="TripoSR","unsupported image teacher");
    check(opts.device=="cpu" || torch::cuda::is_available(),"CUDA not available");
    at::set_num_threads(opts.threads);
    const bool batch=fs::is_directory(opts.input);
    vector<fs::path> files;
    if(batch) {
        for(const auto& entry:fs::directory_iterator(opts.input)){
            auto path=entry.path();
            if(path.extension()!=".png" || !entry.is_regular_file() || entry.is_symlink()) continue;
            auto name=path.stem().string();
            check(!name.empty() && name!="." && name!=".." && files.size()<size_t(opts.limit),"image budget or name");
            files.push_back(path);
        }
        check(!files.empty(),"empty input directory");
        std::sort(files.begin(),files.end());
    } else files.push_back(opts.input);
    const auto start=Clock::now();
    auto model=makeSR(opts,meta);
    synchronize(model->device);
    Json::Value log;
    log["format"]="offline-image-reconstruction-v1";
    log["name"]=meta["name"];log["revision"]=meta["revision"];
    log["native_manifest_sha256"]=sha256(opts.model/"native.json");
    log["load_ms"]=ms(start);log["device"]=opts.device;log["dense"]=opts.dense;
    log["chunk"]=opts.chunk;log["side"]=opts.side;
    if(!batch) generate(*model,opts,files[0],opts.out,log);
    else {
        layer::Stage batchStage(opts.out);
        for(auto& file:files) {
            try {
                generate(*model,opts,file,batchStage.path/file.stem(),log);
                log["generated"].append(file.stem().string());
            } catch(const std::domain_error& error) {
                log["rejected"][file.stem().string()]=error.what();
            }
        }
        layer::report(batchStage.path,log);
        batchStage.commit();
        if(log.isMember("rejected"))return 2;
    }
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
