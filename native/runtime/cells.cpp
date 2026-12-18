#include "cell_runtime.hpp"
#include "sparse_cells.hpp"
#include <charconv>
#include <chrono>
#include <iostream>

namespace {
using namespace layer;
using Clock=std::chrono::steady_clock;
struct Command: Options {
    fs::path input, dest;
    bool preview=true;
};

int positive(const std::string& s, int maximum) {
    int result=0;
    auto [end,ec]=std::from_chars(s.data(),s.data()+s.size(),result);
    check(ec==std::errc{} && end==s.data()+s.size() && result>0 && result<=maximum,"invalid numeric option");
    return result;
}

Command parse(int argc, char** argv) {
    check(argc>=4,"genesis-cells FIELD linear|MODEL_DIR NEW_DIR [--side 8..96] [--symmetry 1|8|48] [--lock MASK24] "
                  "[--iterations N] [--gate] [--metric-steps N] [--fit-preserve] [--restore MODEL_DIR] [--prior70] [--allow-topology] [--allow-hidden] [--max-cells N] [--max-faces N] [--stride 1|2] [--no-preview] [--no-field]");
    Command o;
    o.input=argv[1];o.model=argv[2];o.dest=argv[3];
    for(int i=4;i<argc;++i) {
        std::string key=argv[i];
        if(key=="--prior70") {o.prior70=true;continue;}
        if(key=="--fit-preserve") {o.fitPreserve=true;continue;}
        if(key=="--gate") {o.gate=true;continue;}
        if(key=="--allow-topology") {o.preserve=false;continue;}
        if(key=="--allow-hidden") {o.hidden=true;continue;}
        if(key=="--no-preview") {o.preview=false;continue;}
        if(key=="--no-field") {o.dump=false;continue;}
        check(++i<argc,"option value missing");
        if(key=="--side") o.side=positive(argv[i],96);
        else if(key=="--symmetry") o.orientations=positive(argv[i],48);
        else if(key=="--iterations") o.iterations=std::string(argv[i])=="0"?0:positive(argv[i],32);
        else if(key=="--metric-steps") o.fit=std::string(argv[i])=="0"?0:positive(argv[i],32);
        else if(key=="--lock") o.lock=argv[i];
        else if(key=="--restore") o.restore=argv[i];
        else if(key=="--max-cells") o.maxCells=positive(argv[i],100000);
        else if(key=="--max-faces") o.maxFaces=positive(argv[i],5000000);
        else if(key=="--stride") o.stride=positive(argv[i],2);
        else if(key=="--threads") o.threads=positive(argv[i],64);
        else throw std::invalid_argument("unknown option: "+key);
    }
    check(o.orientations==1 || o.orientations==8 || o.orientations==48,"invalid symmetry count");
    check(!o.gate || o.iterations>0,"gate requires refinement");
    check(o.model!="linear" || !o.iterations,"linear mode has no refinement");
    return o;
}

} // namespace

int main(int argc,char** argv) try {
    const auto start=Clock::now();
    auto opts=parse(argc,argv);
    check(opts.side>=8,"grid too small");
    auto v=prior(opts.input,opts.side,opts.hidden);
    Stage stage(opts.dest);
    Json::Value log;
    Mesh mesh=candidate(v,opts,stage.path,log);
    if(!log.isMember("rejected") || opts.preserve) writeMesh(stage.path,mesh,log,opts.preview);
    log["ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    report(stage.path,log);
    stage.commit();
    return log.isMember("rejected") && !opts.preserve ? 2 : 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
