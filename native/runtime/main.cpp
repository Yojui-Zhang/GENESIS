#include "runtime.hpp"
#include "cell_runtime.hpp"
#include "layer_io.hpp"
#include "contact.hpp"
#include <chrono>
#include <fstream>
#include <iostream>
#include <charconv>
#include <sys/resource.h>
#include <cmath>

static int number(const std::string& text,int min,int max){
    int value;
    auto end=text.data()+text.size();
    auto parsed=std::from_chars(text.data(),end,value);
    if(parsed.ec!=std::errc{} || parsed.ptr!=end || value<min || value>max)
        throw std::invalid_argument("invalid numeric option: "+text);
    return value;
}

int main(int argc,char** argv){
    using Clock=std::chrono::steady_clock;
    const auto start=Clock::now();
    try{
        if(argc<4){
            std::cerr<<"genesis-run MODEL_DIR PROMPT NEW_DIR [--steps N] [--iterations N] [--seed N] [--size N] [--views N] [--threads N] [--heun] [--lock MASK.u8] [--material TEXT] [--action TEXT --frames N | --story FILE] [--cell-iterations N] [--cell-gate] [--allow-cell-topology] [--max-cells N] [--restore] [--guidance S] [--coarse-only] [--gray] [--iso-offset CELLS | --slope-offset] [--max-faces N] [--cell-stride 1|2|3] [--strict]\n";
            return 2;
        }
        Request req;
        layer::Options cells;
        bool cellFlag=false,coarseOnly=false,cellIterations=false,iterations=false;
        bool cellLimit=false,strideSet=false,strict=false;
        req.model=argv[1];req.prompt=argv[2];req.out=argv[3];
        for(int i=4;i<argc;i++){
            std::string key=argv[i];
            if(key=="--heun"){req.heun=true;continue;}
            if(key=="--strict"){strict=true;continue;}
            if(key=="--gray"){req.gray=true;continue;}
            if(key=="--slope-offset"){req.slopeOffset=true;continue;}
            if(key=="--coarse-only"){coarseOnly=true;continue;}
            if(key=="--cell-gate"){cells.gate=true;cellFlag=true;continue;}
            if(key=="--restore"){cells.restore=req.model;cellFlag=true;continue;}
            if(key=="--allow-cell-topology"){cells.preserve=false;cellFlag=true;continue;}
            if(++i>=argc)throw std::invalid_argument("missing value");
            std::string val=argv[i];
            if(key=="--steps")req.steps=number(val,1,512);
#ifdef GENESIS_REFINE_PROBE
            else if(key=="--probe"){
                if(val!="baseline" && val!="skip" && val!="half" && val!="first")
                    throw std::invalid_argument("unknown probe");
                req.probe=val;
            }
#endif
            else if(key=="--iterations"){req.iterations=number(val,0,128);iterations=true;}
            else if(key=="--cell-iterations"){cells.iterations=number(val,0,32);cellFlag=cellIterations=true;}
            else if(key=="--max-cells"){cells.maxCells=number(val,1,100000);cellFlag=cellLimit=true;}
            else if(key=="--max-faces"){cells.maxFaces=number(val,1,5000000);cellFlag=true;}
            else if(key=="--cell-stride"){cells.stride=number(val,1,3);cellFlag=strideSet=true;}
            else if(key=="--guidance" || key=="--iso-offset"){
                size_t used=0;
                float scalar=std::stof(val,&used);
                if(used!=val.size() || !std::isfinite(scalar))
                    throw std::invalid_argument("invalid scalar option");
                if(key=="--iso-offset") {
                    if(scalar<-.5f || scalar>1.5f) throw std::invalid_argument("iso offset must be in [-0.5,1.5]");
                    req.isoOffset=scalar;
                } else if(scalar>=0 && scalar<=8) req.guidance=scalar;
                else
                    throw std::invalid_argument("guidance must be in [0,8]");
            }
            else if(key=="--seed")req.seed=number(val,0,2147483647);
            else if(key=="--size")req.size=number(val,32,4096);
            else if(key=="--views")req.views=number(val,1,64);
            else if(key=="--threads")req.threads=number(val,1,128);
            else if(key=="--material")req.material=val;
            else if(key=="--story")req.storyboard=val;
            else if(key=="--action")req.action=val;
            else if(key=="--frames")req.frames=number(val,1,4096);
            else if(key=="--lock")req.lock=val;
            else throw std::invalid_argument("unknown argument "+key);
        }
        if(!req.storyboard.empty() && (!req.action.empty() || req.frames!=1))
            throw std::invalid_argument("--story supplies its own actions and durations");
        if(req.action.empty() && req.frames>1)throw std::invalid_argument("frames require --action");
        if(fs::exists(req.out))throw std::invalid_argument("output already exists");
        Json::Value report;
#ifdef GENESIS_REFINE_PROBE
        if(!strict)throw std::invalid_argument("probe requires --strict");
        report["probe"]=req.probe;
#endif
        report["prompt"]=req.prompt;report["seed"]=req.seed;report["steps"]=req.steps;
        report["iterations"]=req.iterations;report["integrator"]=req.heun?"heun":"euler";
        report["material_prompt"]=req.material;report["action"]=req.action;
        report["gray"]=req.gray;
        Mesh mesh;
        if(coarseOnly && cellFlag) throw std::invalid_argument("coarse-only conflicts with cell settings");
        auto field=infer(req,report,mesh);
        const bool metric=report["model"]["version"].asInt()==2;
        if(metric) {
            if((iterations && cellIterations) || (!cellIterations && req.iterations>32) ||
               (coarseOnly && (iterations || !req.lock.empty())))
                throw std::invalid_argument("use one refinement budget up to 32, or coarse-only");
            if(!cellIterations) cells.iterations=req.iterations;
            report["iterations"]=coarseOnly?0:cells.iterations;
            int n=report["field_resolution"].asInt();
            report["mesh_source"]="coarse"+std::to_string(n);
            if(!cellLimit) cells.maxCells=std::min(100000,(n-1)*(n-1)*(n-1));
            if(!strideSet && n==64) cells.stride=3;
        }
        if(!req.out.parent_path().empty()) fs::create_directories(req.out.parent_path());
        layer::Stage stage(req.out);
        if(report["model"].isMember("cell_detail") && !coarseOnly){
            if(report["model"].isMember("surface_resolution"))
                throw std::invalid_argument("only one detail decoder is allowed");
            cells.model=req.model;cells.lock=req.lock;cells.threads=req.threads;
            cells.side=report["field_resolution"].asInt();
            auto& log=report["cells"];
            mesh=layer::candidate(field,cells,stage.path,log,&mesh);
            if(log.isMember("rejected") && !cells.preserve)
                throw std::domain_error(log["rejected"].asString());
            report["mesh_source"]=log.isMember("fallback")?log["fallback"]:log["format"];
        } else if(cellFlag) throw std::invalid_argument("deployment has no cell model");
        report["collision"]=contact::audit(mesh,report);
        report["diagnostic_only"]=!contact::passed(report["collision"]);
        if(strict && report["diagnostic_only"].asBool()){
            std::cerr<<report["collision"]<<'\n';
            return report["collision"]["status"]=="FAIL"?2:3;
        }
#if defined(GENESIS_REFINE_PROBE) || defined(GENESIS_SHARING_PROBE)
        report["diagnostic_only"]=true;
#endif
        const auto finalPath=req.out;
        req.out=stage.path;
        auto scene=plan(mesh,req,report);
        auto ready=Clock::now();
        std::ofstream raw(req.out/"field.f32",std::ios::binary),obj(req.out/"mesh.obj");
        raw.write((char*)field.data(),field.size()*sizeof(float));
        obj.precision(report.isMember("cells")?12:9);
        for(auto p:mesh.points)obj<<"v "<<p[0]<<' '<<p[1]<<' '<<p[2]<<'\n';
        for(auto f:mesh.faces)obj<<"f "<<f[0]+1<<' '<<f[1]+1<<' '<<f[2]+1<<'\n';
        raw.close();obj.close();
        if(!raw || !obj)throw std::runtime_error("asset write failed");
        render(mesh,scene,req);
        report["faces"]=int(mesh.faces.size());report["vertices"]=int(mesh.points.size());
        report["inference_ms"]=std::chrono::duration<double,std::milli>(ready-start).count();
        report["total_ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
        struct rusage rss{};getrusage(RUSAGE_SELF,&rss);report["peak_rss_kib"]=Json::Int64(rss.ru_maxrss);
        // Linux ru_maxrss can include the parent high-water mark before exec.
        std::ifstream status("/proc/self/status");
        std::string line;
        while(std::getline(status,line))
            if(line.rfind("VmHWM:",0)==0) report["peak_rss_kib"]=Json::Int64(std::stoll(line.substr(6)));
        std::ofstream log(req.out/"report.json");log<<report;log.close();
        if(!log)throw std::runtime_error("report write failed");
        stage.commit();
        std::cout<<finalPath<<" "<<report["total_ms"]<<" ms "<<report["peak_rss_kib"]<<" KiB\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
