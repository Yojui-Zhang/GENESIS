#pragma once
#include "crossing_mesh.hpp"
#include "verified_bytes.hpp"
#include <cstring>

namespace crossings {
// Local compatibility term shared by every oriented grid face. Both the
// supervision writer and native inference use exactly this feature map.
using LinkInput=std::array<float,16>;
inline LinkInput linkInput(const PatchBuilder& g,const Event& a,const Event& b,int count){
    const Vec& x=g.normals[a.index];
    const Vec& y=g.normals[b.index];
    const Vec v=minus(g.mesh.points[b.index],g.mesh.points[a.index]);
    const int q=a.face%3;
    const double length=std::sqrt(dot(v,v));
    auto tangent=[&](const Vec& normal,const Vec& direction){
        return (a.enter?1:-1)*cross(normal,direction)[q];
    };
    const double u=dot(x,v),w=dot(y,v);
    const double p=tangent(x,v)/length,r=tangent(y,v)/length;
    const double c=dot(x,y);
    int side=std::abs(int(a.order)-int(b.order));
    // Distinguish which side of a folded edge the local tangent points into.
    const int k=(q+(int(a.order)%2==0?2:1))%3;
    const double inward=int(a.order)==0 || int(a.order)==3?1:-1;
    Vec axis{};
    axis[k]=inward;
    const double turn=side?0:tangent(x,axis)-tangent(y,axis);
    return {float(length),float(c),float(std::abs(u)+std::abs(w)),float(std::abs(u+w)),
            float(std::abs(u-w)),float(p+r),float(std::abs(p-r)),float(c-x[q]*y[q]),
            float(std::abs(x[q])+std::abs(y[q])),float(std::abs(x[q]-y[q])),
            float(side==0),float(side==2),float(turn),float(std::min(count,8))*.25f,
            float(std::abs(u+w)/length),float(std::abs(u-w)/length)};
}

struct LinkEnergy {
    // Linear(16,32), ReLU, Linear(32,1). Weight order follows PyTorch.
    std::array<float,577> weights;
    LinkEnergy(const fs::path& file,const std::string& sha){
        auto raw=verifiedBytes(file,sha,4+sizeof(weights));
        check(raw.size()==4+sizeof(weights) && std::memcmp(raw.data(),"GLE1",4)==0,"invalid link model");
        std::memcpy(weights.data(),raw.data()+4,sizeof(weights));
        for(float v:weights) check(std::isfinite(v) && std::abs(v)<=100,"invalid link weight");
    }
    double operator()(const LinkInput& x) const {
        double score=weights[576];
        for(int i=0;i<32;++i){
            double h=weights[512+i];
            for(int j=0;j<16;++j) h+=weights[16*i+j]*x[j];
            score+=weights[544+i]*std::max(0.,h);
        }
        return -score;
    }
};
} // namespace crossings
