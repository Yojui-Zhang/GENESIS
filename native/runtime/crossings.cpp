#include "sheet_rescan.hpp"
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
    check(argc>=4,"genesis-crossings scan|encode|decode|examples|structured|folds INPUT NEW_DIR [--side N] [--max-events N] [--max-faces N] [--no-preview] [--directed [--sheet [--trace-links] [--fan-guard] [--rim-tips] [--rescan] [--boundary FILE --boundary-sha HEX] [--links FILE | --link-model FILE --link-sha HEX]]]");
    std::string mode=argv[1];
    bool examples=mode=="examples" || mode=="structured" || mode=="folds";
    bool decode=mode=="decode" || examples;
    check(mode=="scan" || mode=="encode" || decode,"invalid mode");
    bool trace=false,fan=false,rims=false,rescan=false;
    bool preview=true,directed=false,sheet=false;
    fs::path links,model,boundary;
    std::string boundarySha;
    std::string sha;
    int n=70,limit=1000000,faces=1000000;
    for(int i=4;i<argc;++i) {
        std::string key=argv[i];
        if(key=="--rescan"){rescan=true;continue;}
        if(key=="--rim-tips"){rims=true;continue;}
        if(key=="--fan-guard"){fan=trace=true;continue;}
        if(key=="--trace-links"){trace=true;continue;}
        if(key=="--sheet"){sheet=true;continue;}
        if(key=="--directed"){directed=true;continue;}
        if(key=="--no-preview"){preview=false;continue;}
        check(++i<argc,"missing value");
        if(key=="--links" && links.empty()){
            links=argv[i];
            check(!links.empty(),"empty links path");
        }
        else if(key=="--boundary" && boundary.empty()){
            boundary=argv[i];
            check(!boundary.empty(),"empty boundary path");
        }
        else if(key=="--boundary-sha" && boundarySha.empty()){
            boundarySha=argv[i];
            check(!boundarySha.empty(),"empty boundary digest");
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
    check(boundary.empty()==boundarySha.empty() &&
          (boundary.empty() || (sheet && mode=="decode" && links.empty())),
          "invalid boundary flags");
    check(!rescan || (mode=="encode" && fan && rims),"rescan requires guarded encode with rim tips");
    check(!trace || (sheet && (mode=="decode" || rescan) && links.empty()),"trace requires inferred sheet links");
    check(!fan || (!model.empty() && boundary.empty()),"fan guard requires inferred boundary and model");
    check(!rims || ((mode=="decode" || rescan) && (fan || !links.empty())),"rim tips require guarded decode or link replay");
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
        std::vector<uint8_t> labels,bits,predicted;
        unsigned char hash[SHA256_DIGEST_LENGTH];
        if(trace) predicted.assign(4*rays.events,255);
        if((trace && !rescan) || !links.empty() || !boundary.empty()){
            auto payload=read<uint8_t>(argv[2],12+sizeof(DirectedHit)*rays.events);
            SHA256(payload.data(),payload.size(),hash);
        }
        if(!boundary.empty()){
            const size_t size=36+(4*rays.events+7)/8;
            auto raw=verifiedBytes(boundary,boundarySha,size);
            check(raw.size()==size && !std::memcmp(raw.data(),"GXB1",4) &&
                  std::equal(hash,hash+sizeof(hash),raw.begin()+4),"invalid GXB1 binding");
            bits.assign(raw.begin()+36,raw.end());
            log["boundary_sha256"]=boundarySha;
        }
        if(!links.empty()){
            auto raw=read<uint8_t>(links,36+4*rays.events);
            check(std::string(raw.begin(),raw.begin()+4)=="GXL1" &&
                  std::equal(hash,hash+sizeof(hash),raw.begin()+4),"face link digest mismatch");
            labels.assign(raw.begin()+36,raw.end());
        }
        SheetBuilder builder(rays,faces);
        builder.rimTips=rims;
        builder.trackParts=rescan;
        if(examples){
            builder.context.folds=mode=="folds";
            builder.examples(labels,stage.path/"pairs.f32",log,mode!="examples");
        }
        else {
            std::optional<LinkEnergy> energy;
            if(!model.empty()){
                energy.emplace(model,sha);
                check(!fan || energy->width>=24,"fan guard needs structured energy");
                check(energy->width!=28 || fan,"GLE3 requires fan guard");
                builder.fanGuard=fan;
                builder.energy=&*energy;
                log["link_model_sha256"]=sha;
            }
            auto mesh=sheet?builder.sheet(log,labels,bits,predicted):builder.build(log);
            if(rescan){
                rescanSheet(argv[2],stage.path,builder,limit,mesh,predicted,log);
                auto payload=read<uint8_t>(file,12+sizeof(DirectedHit)*(predicted.size()/4));
                SHA256(payload.data(),payload.size(),hash);
            }
            if(!predicted.empty()){
                std::ofstream out(stage.path/"predicted.gxl",std::ios::binary);
                out.write("GXL1",4);
                out.write(reinterpret_cast<const char*>(hash),sizeof(hash));
                out.write(reinterpret_cast<const char*>(predicted.data()),predicted.size());
                out.close();
                check(bool(out),"cannot write predicted links");
            }
            writeMesh(stage.path,mesh,log,preview);
        }
    }
    log["encode_or_read_ms"]=std::chrono::duration<double,std::milli>(encoded-start).count();
    log["ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    report(stage.path,log);
    stage.commit();
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
