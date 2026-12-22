#pragma once
#include "section_gauge.hpp"

namespace sections {
inline double sampleXY(const Field& field,double x,double y,int z) {
    double u=std::clamp(x+Mid,0.,N-1.),v=std::clamp(y+Mid,0.,N-1.);
    int i=std::min(int(u),N-2),j=std::min(int(v),N-2),p=(i*N+j)*N+z;
    auto lerp=[](double a,double b,double t){return a+t*(b-a);};
    return lerp(lerp(field[p],field[p+N],v-j),lerp(field[p+XY],field[p+XY+N],v-j),u-i);
}

// Estimate the inward lookup distance needed at each point on the target ring.
// A direction is only a proposal. The final triangles are checked separately.
inline void depthSupport(Field& field,const Spec& spec,double minimum,double allowance,Json::Value& note){
    const auto source=field;
    std::array<double,XY> shifts{};
    for(int ray=0;ray<128;++ray){
        double angle=2*Pi*ray/128, dx=std::cos(angle), dy=std::sin(angle);
        double radius=1/std::hypot(dx/spec.axes[0],dy/spec.axes[1])+minimum+.125;
        double x=spec.center[0]+radius*dx, y=spec.center[1]+radius*dy;
        auto covered=[&](double shift){
            // At fixed XY the field is piecewise linear in Z.
            for(double z:{-spec.halfDepth,-.5,.5,spec.halfDepth}){
                if(std::abs(z)>spec.halfDepth) continue;
                double index=Mid+z;
                int k=int(index);
                auto value=[&](int h){return sampleXY(source,x-shift*dx,y-shift*dy,h);};
                if((1-(index-k))*value(k)+(index-k)*value(k+1)>=0) return false;
            }
            return true;
        };
        double shift=0;
        while(shift<allowance && !covered(shift)) shift=std::min(allowance,shift+.0625);
        if(!shift) continue;
        // Full weight at all corners of the ring's interpolation cell, then taper.
        for(int i=0;i<XY;++i){
            double d=std::max(std::abs(i/N-Mid-x),std::abs(i%N-Mid-y));
            shifts[i]=std::max(shifts[i],shift*std::clamp(2-d,0.,1.));
        }
    }
    int changed=0;
    double largest=0;
    for(int i=0;i<XY;++i){
        double x=i/N-Mid, y=i%N-Mid;
        double dx=spec.center[0]-x, dy=spec.center[1]-y;
        double distance=std::hypot(dx,dy), shift=std::min(shifts[i],distance);
        if(!shift) continue;
        bool any=false;
        for(int z=0;z<N;++z){
            double w=std::clamp(spec.halfDepth+2-std::abs(z-Mid),0.,1.);
            if(!w) continue;
            double t=w*shift/distance;
            float v=float(sampleXY(source,x+t*dx,y+t*dy,z));
            auto& dst=field[i*N+z];
            if(v<dst){dst=v;any=true;largest=std::max(largest,w*shift);}
        }
        if(any) ++changed;
    }
    note["columns"]=changed;
    note["max_shift"]=largest;
}

// Optional, explicitly bounded change to the *outer* solid before cutting the opening.
// No movement of the opening, its axis, or the requested test fixture is allowed here.
inline double support(Field& field,const Spec& spec,Json::Value& result) {
    const auto& wall=spec.wall;
    if(wall.isNull()) return 0;
    double minimum=bounded(wall["minimum"],.1,2);
    double allowance=bounded(wall["allowance"],0,1);
    auto& note=result["support"];
    note["columns"]=0;note["max_shift"]=0.;
    if(spec.halfDepth){
        if(wall["guide"].asBool() && allowance>0) depthSupport(field,spec,minimum,allowance,note);
        return minimum;
    }
    const auto& c=spec.center;
    const double offset=std::hypot(c[0],c[1]);
    if(!wall["guide"].asBool() || allowance==0 || offset<1.e-8) return minimum;
    const double dx=c[0]/offset,dy=c[1]/offset;
    double a=std::abs(dx)*spec.axes[0]+std::abs(dy)*spec.axes[1];
    double b=std::abs(dy)*spec.axes[0]+std::abs(dx)*spec.axes[1];
    double x=c[0]+dx*(a+minimum), y=c[1]+dy*(a+minimum);
    if(sampleXY(field,x,y,11)<0 && sampleXY(field,x,y,12)<0) return minimum;
    const auto source=field;
    double largest=0;
    int changed=0;
    for(int i=0;i<XY;++i){
        double px=i/N-Mid,py=i%N-Mid;
        double along=(px-c[0])*dx+(py-c[1])*dy;
        double side=std::abs((py-c[1])*dx-(px-c[0])*dy);
        auto unit=[](double v){return std::clamp(v,0.,1.);};
        double shift=allowance*unit(along/a)*unit(a+minimum+allowance+2-along)*unit(b+minimum+1-side);
        if(shift==0) continue;
        largest=std::max(shift,largest);
        bool any=false;
        for(int z=0;z<N;++z){
            float v=float(sampleXY(source,px-shift*dx,py-shift*dy,z));
            auto& dst=field[i*N+z];
            if(v<dst){dst=v;any=true;}
        }
        changed+=any;
    }
    note["columns"]=changed;note["max_shift"]=largest;
    return minimum;
}

// Half-open shared-edge convention, identical to the offline section measurement.
// The default remains z=0. Additional samples never replace the 3-D contact check.
inline bool measureSection(const Mesh& mesh,const Spec& spec,double minimum,Json::Value& result,double plane=0,int count=64) {
    if(spec.profile=="solid") return true;
    using Segment=std::array<Pair,2>;
    std::vector<Segment> lines;
    for(const auto& f:mesh.faces){
        Segment segment{};
        int n=0;
        for(int j=0;j<3;++j){
            const auto& a=mesh.points[f[j]];
            const auto& b=mesh.points[f[(j+1)%3]];
            if((a[2]>plane)==(b[2]>plane)) continue;
            const auto& lo=a[2]>plane?b:a;
            const auto& hi=a[2]>plane?a:b;
            for(int k=0;k<2;++k)
                segment[n][k]=(lo[k]*(hi[2]-plane)-hi[k]*(lo[2]-plane))/(hi[2]-lo[2])/Pitch-spec.center[k];
            ++n;
        }
        if(n==2) lines.push_back(segment);
    }
    auto& section=result["section"];
    double least=std::numeric_limits<double>::infinity();
    section["status"]="UNVERIFIED";
    for(int i=0;i<count;++i){
        double angle=2*Pi*i/count,x=std::cos(angle),y=std::sin(angle);
        std::vector<double> hits;
        for(const auto& s:lines){
            double a=x*s[0][1]-y*s[0][0],b=x*s[1][1]-y*s[1][0];
            if((a>0)==(b>0)) continue;
            double t=a/(a-b);
            double r=x*((1-t)*s[0][0]+t*s[1][0])+y*((1-t)*s[0][1]+t*s[1][1]);
            if(r>0) hits.push_back(r);
        }
        std::sort(hits.begin(),hits.end());
        if(hits.size()<2 || hits.size()%2 || hits[1]<=hits[0]){
            if(!minimum) return true;
            result["status"]="UNVERIFIED";result["reason"]="unpaired section hits";
            return false;
        }
        section["inner"].append(hits[0]);section["outer"].append(hits[1]);
        least=std::min(least,hits[1]-hits[0]);
    }
    section["min_wall"]=least;
    for(int i:{0,count/4})
        section["diameter"].append(section["inner"][i].asDouble()+section["inner"][i+count/2].asDouble());
    section["status"]=minimum && least<minimum?"FAIL":"PASS";
    if(minimum && least<minimum){
        result["status"]="FAIL";result["reason"]="insufficient sampled wall";return false;
    }
    return true;
}

inline bool measureDepth(const Mesh& mesh,const Spec& spec,double minimum,Json::Value& result){
    auto& audit=result["depth_check"];
    const int steps=int(std::ceil(8*spec.halfDepth));
    audit["planes"]=2*steps+1;
    audit["rays"]=128;
    double least=std::numeric_limits<double>::infinity();
    for(int i=-steps;i<=steps;++i){
        double z=spec.halfDepth*i/steps;
        Json::Value slice;
        if(!measureSection(mesh,spec,minimum,slice,z*Pitch,128)){
            result["status"]=slice["status"];
            result["reason"]=slice["reason"];
            audit["failed_z"]=z;
            if(slice["section"].isMember("min_wall"))
                audit["failed_wall"]=slice["section"]["min_wall"];
            return false;
        }
        least=std::min(least,slice["section"]["min_wall"].asDouble());
    }
    audit["min_wall"]=least;
    return true;
}
} // namespace sections
