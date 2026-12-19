#pragma once
#include "contact.hpp"
#include "section_model.hpp"

namespace sections {
constexpr int Sides=48;
constexpr double Pi=3.14159265358979323846;

// A conservative envelope of the requested pin plus its radial clearance.
// The guide may change the opening only within explicit design freedom.
struct Gauge {
    bool enabled=false;
    double outer=0;
    Gauge(Spec& spec,const Json::Value& req,Json::Value& result) {
        if(!req.isMember("pin")) return;
        const auto& p=req["pin"];
        check(spec.profile=="scaled" && p.isObject() && p.size()==4 && p["guide"].isBool(),
              "expected pin radius, gap, growth and guide on a scaled section");
        double radius=bounded(p["radius"],.1,3), gap=bounded(p["gap"],0,.5);
        double growth=bounded(p["growth"],0,.5);
        outer=(radius+gap)/std::cos(Pi/Sides);
        enabled=true;
        if(p["guide"].asBool()) for(auto& a:spec.axes)
            a=std::min({3.,a+growth,std::max(a,outer+.10)});
        result["gauge_radius"]=outer;
        result["gauge_sides"]=Sides;
    }
    Mesh envelope(const Pair& center) const {
        Mesh pin;
        for(double z:{-1.1,1.1}){
            for(int i=0;i<Sides;++i){
                const double a=i*2*Pi/Sides;
                pin.points.push_back({(center[0]+outer*std::cos(a))*Pitch,
                                      (center[1]+outer*std::sin(a))*Pitch,z});
            }
        }
        pin.points.push_back({center[0]*Pitch,center[1]*Pitch,-1.1});
        pin.points.push_back({center[0]*Pitch,center[1]*Pitch,1.1});
        for(int i=0;i<Sides;++i){
            int j=(i+1)%Sides;
            pin.faces.push_back({i,j,j+Sides});
            pin.faces.push_back({i,j+Sides,i+Sides});
            pin.faces.push_back({2*Sides,j,i});
            pin.faces.push_back({2*Sides+1,i+Sides,j+Sides});
        }
        layer::validate(pin);
        return pin;
    }
};

inline Json::Value testGauge(const Mesh& body,const Mesh& pin,contact::Options& opt) {
    Mesh pair;
    Json::Value asset;
    auto add=[&](const Mesh& part,const char* id){
        auto& link=asset["links"].append(Json::Value(Json::objectValue));
        link["id"]=id;
        int base=int(pair.points.size());
        link["first_vertex"]=base;link["first_face"]=int(pair.faces.size());
        link["vertices"]=int(part.points.size());link["faces"]=int(part.faces.size());
        pair.points.insert(pair.points.end(),part.points.begin(),part.points.end());
        for(auto face:part.faces){
            for(int& i:face) i+=base;
            pair.faces.push_back(face);
        }
    };
    add(body,"body");
    add(pin,"clearance");
    auto audit=contact::audit(pair,asset,opt);
    opt.max_tests-=audit["triangle_tests"].asInt64();
    return audit;
}
} // namespace sections
