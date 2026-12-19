#include "asset_mesh.hpp"
#include "contact.hpp"
#include "rigid.hpp"
#include <iostream>
#include <charconv>

namespace {
int number(const std::string& value,int limit) {
    int n=0;
    auto [p,e]=std::from_chars(value.data(),value.data()+value.size(),n);
    layer::check(e==std::errc{} && p==value.data()+value.size() && n>=0 && n<=limit,"invalid budget");
    return n;
}
}

int main(int argc,char** argv)try{
    using namespace layer;
    check(argc>=2,"genesis-check ASSET_DIR [--sweep|--from START.json|--sheet-from START.obj [--sheet-self]] [--max-depth N] [--max-probes N] [--max-tests N] [--clearance DISTANCE] [--max-contact-samples N]");
    const fs::path dir=argv[1];
    contact::Options opt;
    fs::path startSheet;
    for(int i=2;i<argc;++i){
        std::string key=argv[i];
        if(key=="--sheet-self"){opt.sheetSelf=true;continue;}
        if(key=="--sweep"){opt.sweep=true;continue;}
        check(++i<argc,"missing option value");
        std::string value=argv[i];
        if(key=="--sheet-from" && startSheet.empty() && !value.empty())startSheet=value;
        else if(key=="--from"){opt.sweep=true;opt.start=loadJson(value);}
        else if(key=="--max-depth")opt.subdivisions=number(value,24);
        else if(key=="--max-probes")opt.max_probes=number(value,1000000);
        else if(key=="--max-tests")opt.max_tests=number(value,2000000000);
        else if(key=="--max-contact-samples")opt.max_samples=number(value,200000);
        else if(key=="--clearance"){
            size_t n=0;opt.clearance=std::stod(value,&n);
            check(n==value.size(),"invalid distance");
        }else throw std::invalid_argument("unexpected option");
    }
    auto meta=loadJson(dir/"report.json");
    check(!meta.isMember("rejected") && !fs::exists(dir/"REJECTED.json"),"rejected asset");
    check(!opt.sheetSelf || !startSheet.empty(),"--sheet-self requires --sheet-from");
    check(startSheet.empty() || !opt.sweep,"conflicting motion modes");
    auto result=startSheet.empty()?contact::audit(loadMesh(dir/"mesh.obj"),meta,opt):
        contact::sheetAudit(loadMesh(startSheet,true),loadMesh(dir/"mesh.obj",true),meta,opt);
    std::cout<<result<<'\n';
    return contact::passed(result)?0:result["status"]=="FAIL"?2:3;
}catch(const std::exception& err){std::cerr<<err.what()<<'\n';return 1;}
