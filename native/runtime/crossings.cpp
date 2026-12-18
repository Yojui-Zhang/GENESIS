#include "crossing_mesh.hpp"
#include <chrono>
#include <charconv>
#include <iostream>

namespace {
using namespace crossings;
int number(const std::string& str,int max){
    int k=0;
    auto [p,err]=std::from_chars(str.data(),str.data()+str.size(),k);
    check(err==std::errc{} && p==str.data()+str.size() && k>0 && k<=max,"invalid budget");
    return k;
}
}
int main(int argc,char** argv) try {
    using Clock=std::chrono::steady_clock;
    auto start=Clock::now();
    check(argc>=4,"genesis-crossings scan|encode|decode INPUT NEW_DIR [--side N] [--max-events N] [--max-faces N] [--no-preview]");
    std::string mode=argv[1];
    check(mode=="scan" || mode=="encode" || mode=="decode","invalid mode");
    bool preview=true;
    int n=70,limit=1000000,faces=1000000;
    for(int i=4;i<argc;++i) {
        std::string key=argv[i];
        if(key=="--no-preview"){preview=false;continue;}
        check(++i<argc,"missing value");
        if(key=="--side" && mode!="decode") n=number(argv[i],513);
        else if(key=="--max-events") limit=number(argv[i],3000000);
        else if(key=="--max-faces") faces=number(argv[i],5000000);
        else throw std::invalid_argument("invalid option");
    }
    check(n>=4,"resolution too low");
    Stage stage(argv[3]);
    Json::Value log;
    log["format"]="GXR1";
    log["mode"]=mode;
    auto rays=mode=="decode"?load(argv[2],limit):scan(argv[2],n,limit);
    rays.statistics(log);
    if(mode!="decode") rays.write(stage.path/"crossings.bin");
    auto encoded=Clock::now();
    if(mode!="scan"){
        auto mesh=PatchBuilder(rays,faces).build(log);
        writeMesh(stage.path,mesh,log,preview);
    }
    log["encode_or_read_ms"]=std::chrono::duration<double,std::milli>(encoded-start).count();
    log["ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    report(stage.path,log);
    stage.commit();
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
