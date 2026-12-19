// Offline only. Sample additional columns on a dyadic subgrid without
// requantizing inherited GXD1 observations or assigning surface connectivity.
#include "directed_rays.hpp"
#include "verified_bytes.hpp"
#include <charconv>
#include <chrono>
#include <cstring>
#include <iostream>

using namespace crossings;

namespace {
template<class T>
void put(std::ostream& out,const T& value){
    out.write(reinterpret_cast<const char*>(&value),sizeof(value));
}

std::string sha256(const fs::path& path){
    std::ifstream in(path,std::ios::binary);
    check(bool(in),"missing observation");
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> ctx(EVP_MD_CTX_new(),EVP_MD_CTX_free);
    check(ctx && EVP_DigestInit_ex(ctx.get(),EVP_sha256(),nullptr)==1,"digest init");
    char buf[65536];
    while(in.read(buf,sizeof(buf)) || in.gcount())
        check(EVP_DigestUpdate(ctx.get(),buf,in.gcount())==1,"digest update");
    unsigned char hash[32];
    check(in.eof() && EVP_DigestFinal_ex(ctx.get(),hash,nullptr)==1,"digest finish");
    std::ostringstream text;
    for(auto b:hash) text<<std::hex<<std::setfill('0')<<std::setw(2)<<int(b);
    return text.str();
}
}

int main(int argc,char** argv) try {
    using Clock=std::chrono::steady_clock;
    auto start=Clock::now();
    check(argc==9,"genesis-ray-detail TRIANGLES SHA PARENT SHA MASK SHA NEW_DIR MAX_EVENTS");
    size_t limit=0;
    const auto end=argv[8]+std::strlen(argv[8]);
    auto parsed=std::from_chars(argv[8],end,limit);
    check(parsed.ec==std::errc{} && parsed.ptr==end && limit && limit<=3000000,"event budget");
    auto raw=verifiedBytes(argv[1],argv[2],36ULL*2000000);
    check(raw.size()%36==0,"invalid triangles");
    auto original=verifiedBytes(argv[3],argv[4],12+12*limit);
    check(original.size()>=12,"short parent");
    uint32_t n;
    std::memcpy(&n,original.data()+4,4);
    check(n>=4 && n<=257,"invalid parent side");
    const uint32_t fine=2*n-1;
    std::vector<uint8_t> active(3*fine*fine);
    auto mask=verifiedBytes(argv[5],argv[6],4*active.size());
    check(mask.size()%4==0,"invalid mask length");
    uint32_t last=0;
    for(size_t i=0;i<mask.size();i+=4){
        uint32_t id;
        std::memcpy(&id,mask.data()+i,4);
        uint32_t j=id/fine%fine,k=id%fine;
        check(id>last && id<active.size() && j && k && j+1<fine && k+1<fine &&
              ((j|k)&1),"unordered, inherited or invalid ray");
        active[id]=1;
        last=id;
    }
    Stage stage(argv[7]);
    Rays base(n),extra(fine);
    size_t events=0;
    for(size_t i=0;i<raw.size();i+=36){
        float tri[3][3];
        std::memcpy(tri,raw.data()+i,36);
        project<1>(tri,n,base,events,limit,[](int){return true;});
        project<2>(tri,n,extra,events,limit,[&](int c){return active[c];});
    }
    base.finish(true);
    auto replay=stage.path/"parent.bin";
    writeDirected(base,replay);
    check(sha256(replay)==argv[4],"source does not reproduce parent");
    if(events>base.events) extra.finish(true);

    // GXS1: side, column count, event count, followed by sparse runs.
    // The report binds parent, mask, triangles and payload by SHA-256.
    auto path=stage.path/"supplement.bin";
    std::ofstream out(path,std::ios::binary);
    out.write("GXS1",4);
    put(out,n);
    put(out,uint32_t(mask.size()/4));
    put(out,uint32_t(extra.events));
    size_t occupied=0;
    for(uint32_t c=0;c<active.size();++c) if(active[c]){
        auto& hits=extra.columns[c];
        occupied+=!hits.empty();
        put(out,c);
        put(out,uint32_t(hits.size()));
        for(auto& h:hits){
            check(h.t>0 && h.t<n-1 && h.normal[c/(fine*fine)]!=0,"invalid added hit");
            put(out,h.t);
            for(double x:h.normal) put(out,float(x));
        }
    }
    out.close();
    check(bool(out),"supplement write failed");
    Json::Value log;
    log["format"]="GXS1";
    log["parent_side"]=n;
    log["parent_sha256"]=argv[4];
    log["source_sha256"]=argv[2];
    log["mask_sha256"]=argv[6];
    log["supplement_sha256"]=sha256(path);
    log["columns"]=Json::UInt64(mask.size()/4);
    log["occupied"]=Json::UInt64(occupied);
    log["parent_hits"]=Json::UInt64(base.events);
    log["added_hits"]=Json::UInt64(extra.events);
    log["ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    report(stage.path,log);
    stage.commit();
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
