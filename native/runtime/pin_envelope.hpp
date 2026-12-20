#pragma once
#include "contact.hpp"
#include "layer_io.hpp"

namespace sections {
constexpr int Sides=48;
constexpr double Pi=3.14159265358979323846;

inline double outerRadius(double required,int sides){
    layer::check(sides>=3 && sides<=192 && required>0 && std::isfinite(required),"invalid gauge");
    return required/std::cos(Pi/sides);
}

inline Mesh pinEnvelope(const std::array<double,2>& center,double pitch,double outer,
                        int sides,bool halfStep){
    layer::check(sides>=3 && sides<=192 && pitch>0 && outer>0 &&
                 std::isfinite(pitch*outer),"invalid envelope");
    Mesh pin;
    for(double z:{-1.1,1.1}){
        for(int i=0;i<sides;++i){
            const double a=(2*i+int(halfStep))*Pi/sides;
            pin.points.push_back({(center[0]+outer*std::cos(a))*pitch,
                                  (center[1]+outer*std::sin(a))*pitch,z});
        }
    }
    pin.points.push_back({center[0]*pitch,center[1]*pitch,-1.1});
    pin.points.push_back({center[0]*pitch,center[1]*pitch,1.1});
    for(int i=0;i<sides;++i){
        int j=(i+1)%sides;
        pin.faces.push_back({i,j,j+sides});
        pin.faces.push_back({i,j+sides,i+sides});
        pin.faces.push_back({2*sides,j,i});
        pin.faces.push_back({2*sides+1,i+sides,j+sides});
    }
    layer::validate(pin);
    return pin;
}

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
