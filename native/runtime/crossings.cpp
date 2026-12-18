#include "directed_sheet.hpp"
#include "directed_rays.hpp"
#include <openssl/sha.h>
#include <chrono>
#include <charconv>
#include <iostream>
#include <optional>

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
    check(argc>=4,"genesis-crossings scan|encode|decode|examples INPUT NEW_DIR [--side N] [--max-events N] [--max-faces N] [--no-preview] [--directed [--sheet [--links FILE | --link-model FILE --link-sha HEX]]]");
    std::string mode=argv[1];
    bool examples=mode=="examples";
    bool decode=mode=="decode" || examples;
    check(mode=="scan" || mode=="encode" || decode,"invalid mode");
    bool preview=true,directed=false,sheet=false;
    fs::path links,model;
    std::string sha;
    int n=70,limit=1000000,faces=1000000;
    for(int i=4;i<argc;++i) {
        std::string key=argv[i];
        if(key=="--sheet"){sheet=true;continue;}
        if(key=="--directed"){directed=true;continue;}
        if(key=="--no-preview"){preview=false;continue;}
        check(++i<argc,"missing value");
        if(key=="--links" && links.empty()){
            links=argv[i];
            check(!links.empty(),"empty links path");
        }
        else if(key=="--link-model") model=argv[i];
        else if(key=="--link-sha") sha=argv[i];
        else if(key=="--side" && !decode) n=number(argv[i],513);
        else if(key=="--max-events") limit=number(argv[i],3000000);
        else if(key=="--max-faces") faces=number(argv[i],5000000);
        else throw std::invalid_argument("invalid option");
    }
    check(n>=4,"resolution too low");
    check(!sheet || (directed && mode!="scan"),"--sheet needs directed mesh output");
    check(links.empty() || (sheet && decode),"--links needs sheet decode");
    check(!examples || !links.empty(),"examples require face labels");
    check(model.empty()==sha.empty() && (model.empty() || (sheet && links.empty())),"invalid link model flags");
    Stage stage(argv[3]);
    Json::Value log;
    log["format"]=directed?"GXD1":"GXR1";
    log["mode"]=mode;
    const auto file=stage.path/"crossings.bin";
    auto rays=[&](){
        if(decode) return directed?loadDirected(argv[2],limit):load(argv[2],limit);
        auto raw=scan(argv[2],n,limit,directed);
        if(directed){
            log["shifted_bins"]=writeDirected(raw,file);
            if(mode=="encode") return loadDirected(file,limit);
        } else raw.write(file);
        return raw;
    }();
    rays.statistics(log);
    auto encoded=Clock::now();
    if(mode!="scan"){
        if(directed && !sheet) requireSolid(rays);
        std::vector<uint8_t> labels;
        if(!links.empty()){
            auto raw=read<uint8_t>(links,36+4*rays.events);
            auto payload=read<uint8_t>(argv[2],12+sizeof(DirectedHit)*rays.events);
            unsigned char hash[SHA256_DIGEST_LENGTH];
            SHA256(payload.data(),payload.size(),hash);
            check(std::string(raw.begin(),raw.begin()+4)=="GXL1" &&
                  std::equal(hash,hash+sizeof(hash),raw.begin()+4),"face link digest mismatch");
            labels.assign(raw.begin()+36,raw.end());
        }
        SheetBuilder builder(rays,faces);
        if(examples) builder.examples(labels,stage.path/"pairs.f32",log);
        else {
            std::optional<LinkEnergy> energy;
            if(!model.empty()){
                energy.emplace(model,sha);
                builder.energy=&*energy;
                log["link_model_sha256"]=sha;
            }
            auto mesh=sheet?builder.sheet(log,labels):builder.build(log);
            writeMesh(stage.path,mesh,log,preview);
        }
    }
    log["encode_or_read_ms"]=std::chrono::duration<double,std::milli>(encoded-start).count();
    log["ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    report(stage.path,log);
    stage.commit();
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
