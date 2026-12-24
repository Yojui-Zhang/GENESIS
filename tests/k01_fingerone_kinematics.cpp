// Finite named 3R frame probe, no mesh, World, physics or hardware interface.
// Reuses the existing native Rigid and hinge implementation unchanged.
#include "../native/runtime/rigid.hpp"
#include <iostream>
#include <memory>
#include <sstream>
#include <string>

namespace {
using layer::Rigid;
using layer::check;
Rigid offset(const Json::Value& xyz) {
    Rigid f; f.translation=layer::vector(xyz); return f;
}
Json::Value record(const std::string& id,const Rigid& f) {
    Json::Value r(Json::objectValue);r["id"]=id;
    for(double v:f.translation) r["position_m"].append(v);
    for(const Vec& v:f.rows) {
        Json::Value row(Json::arrayValue);for(double x:v)row.append(x);
        r["rotation"].append(row);
    }
    return r;
}
Json::Value forward(const Json::Value& in) {
    // Trusted source authority is checked by the outer research custodian.
    check(in.isObject() && in["unit"]=="rad","wrong angle unit");
    const auto& chain=in["chain"]; const auto& names=chain["frames"];
    const auto& joints=chain["joints"];const auto& q=in["q_rad"];
    check(names.isArray()&&names.size()==6&&joints.isArray()&&joints.size()==3&&q.isArray()&&q.size()==3,"finite three-joint shape");
    std::array<std::string,6> ids;
    for(Json::ArrayIndex i=0;i<6;++i) {
        check(names[i].isString()&&!names[i].asString().empty(),"frame id");ids[i]=names[i].asString();
        for(Json::ArrayIndex j=0;j<i;++j)check(ids[j]!=ids[i],"duplicate frame id");
    }
    Json::Value frames(Json::arrayValue);Rigid parent;
    frames.append(record(ids[0],parent));parent=parent.times(offset(chain["base_origin"]));frames.append(record(ids[1],parent));
    for(Json::ArrayIndex i=0;i<3;++i) {
        const auto& j=joints[i];check(j["parent"].asString()==ids[i+1]&&j["child"].asString()==ids[i+2],"parent order");
        check(layer::vector(j["origin_rpy"])==Vec{0,0,0},"nominal zero joint RPY only");
        Json::Value h=j;h["pivot"]=Json::Value(Json::arrayValue);for(int d=0;d<3;++d)h["pivot"].append(0.0);
        // Crucial frame convention: translate to LOCAL joint origin, then
        // rotate about its zero pivot. Never substitute p-Rp for frame origin.
        parent=parent.times(offset(j["origin"])).times(layer::hinge(h,layer::scalar(q[i])));
        frames.append(record(ids[i+2],parent));
    }
    parent=parent.times(offset(chain["tip_origin"]));frames.append(record(ids[5],parent));
    Json::Value out(Json::objectValue);out["frames"]=frames;return out;
}
}
int main() try {
    std::string in;char c;
    while(std::cin.get(c)){check(in.size()<16384,"request cap");in.push_back(c);}
    check(!in.empty(),"empty request");Json::CharReaderBuilder b;b["rejectDupKeys"]=true;b["failIfExtra"]=true;b["stackLimit"]=64;
    std::unique_ptr<Json::CharReader> reader(b.newCharReader());Json::Value request;std::string errs;
    check(reader->parse(in.data(),in.data()+in.size(),&request,&errs),"request JSON");
    const auto result=forward(request); // emit only after all three hinges accepted
    Json::StreamWriterBuilder w;w["indentation"]="";w["precision"]=17;
    std::cout<<Json::writeString(w,result)<<'\n';check(bool(std::cout),"output write");return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
