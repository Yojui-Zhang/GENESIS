#pragma once
#include "axial.hpp"
#include "axial_inverse.hpp"

namespace sandbox {
struct DesignGoal {
    double forceKN, limitUm, maxKg;
    bool locked=false;
};
inline constexpr DesignGoal goals[]={{3000,500,100},{2000,500,100},{2500,100,78},{3000,500,85}};

struct Section {
    int mm;
    double stressMPa, massKg;
    AxialInverse::Range residualUm;
};

inline Section squareSection(const AxialInverse& material,double forceKN,int mm){
    require(mm>=90 && mm<=120,"unsupported section");
    const double area=mm*mm;
    const double stress=1000*forceKN/area;
    return {mm,stress,area*7800/1e6,material.predictUm(stress)};
}

enum class Decision { accepted, uncertain, infeasible, unsupported };
struct Design {
    Decision status;
    std::optional<Section> candidate;
};

inline Design redesign(const AxialInverse& material,DesignGoal goal){
    require(std::isfinite(goal.forceKN) && goal.forceKN>0 &&
            std::isfinite(goal.limitUm) && goal.limitUm>=0 &&
            std::isfinite(goal.maxKg) && goal.maxKg>0,"invalid design goal");
    bool possible=false, supported=false;
    for(int d=90;d<=120;++d){
        if(goal.locked && d!=100)continue;
        if(goal.forceKN*1000>317*d*d)continue;
        supported=true;
        auto s=squareSection(material,goal.forceKN,d);
        if(s.massKg>goal.maxKg)continue;
        if(s.residualUm.high<=goal.limitUm)return {Decision::accepted,s};
        if(s.residualUm.low<=goal.limitUm)possible=true;
    }
    if(!supported)return {Decision::unsupported,{}};
    return {possible?Decision::uncertain:Decision::infeasible,{}};
}

// Map the validated strain response to a uniform square section. Do not
// reinterpret the reference element's absolute work or mass as the new bar's.
struct SectionCheck {
    Mesh unloaded;
    double residualUm, massKg;
};
inline SectionCheck checkSection(const Section& s){
    require(s.mm>=90 && s.mm<=120 && s.stressMPa>0 && s.stressMPa<=317,"invalid check");
    Axial unit;
    unit.hz=120;
    unit.peak=s.stressMPa*1e6;
    auto end=unit.at(2*unit.hz);
    Mesh unloaded=Axial::surface(end.strain());
    for(auto& v:unloaded.points){
        v[1]*=s.mm/100.;
        v[2]*=s.mm/100.;
    }
    double mass=integrate(unloaded,1,end.density()).mass;
    double residual=end.strain()*1e6;
    require(std::abs(mass-s.massKg)<=1e-8,"section mass mismatch");
    require(residual>=s.residualUm.low-1e-6 && residual<=s.residualUm.high+1e-6,
            "section outside inferred bounds");
    return {std::move(unloaded),residual,mass};
}
}
