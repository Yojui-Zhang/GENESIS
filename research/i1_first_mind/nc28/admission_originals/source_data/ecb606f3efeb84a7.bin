#pragma once
#include "pin_envelope.hpp"
#include "section_model.hpp"

namespace sections {

// A conservative envelope of the requested pin plus its radial clearance.
// The guide may change the opening only within explicit design freedom.
struct Gauge {
    bool enabled=false;
    double outer=0,required=0;
    Gauge(Spec& spec,const Json::Value& req) {
        if(!req.isMember("pin")) return;
        const auto& p=req["pin"];
        check(spec.profile=="scaled" && p.isObject() && p.size()==4 && p["guide"].isBool(),
              "expected pin radius, gap, growth and guide on a scaled section");
        double radius=bounded(p["radius"],.1,3), gap=bounded(p["gap"],0,.5);
        double growth=bounded(p["growth"],0,.5);
        required=radius+gap;
        outer=outerRadius(required,Sides);
        enabled=true;
        if(p["guide"].asBool()) for(auto& a:spec.axes)
            a=std::min({3.,a+growth,std::max(a,outer+.10)});
    }
};
} // namespace sections
