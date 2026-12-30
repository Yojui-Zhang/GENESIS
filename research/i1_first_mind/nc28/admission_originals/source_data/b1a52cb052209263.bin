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

inline bool blockedPair(const PatchBuilder& g,const Event& a,const Event& b,bool folds=false){
    if(int(a.order)!=int(b.order)) return false;
    const auto& u=g.normals[a.index];
    const auto& v=g.normals[b.index];
    if(!folds) return dot(u,v)<-.9;
    // Close to antiparallel the return is ambiguous even at high confidence.
    double sum=0;
    for(int d=0;d<3;++d) sum+=(u[d]+v[d])*(u[d]+v[d]);
    return sum<.05*.05;
}

// At each hit, summarize evidence from its four incident faces. No label
// information is available here. All costs are in local grid units.
struct LinkContext {
    bool folds=false;
    struct Stats { float unsupported=0, imbalance=0, cost=0, worst=0; float support[3]={}; };
    std::vector<Stats> hits;

    void prepare(const PatchBuilder& g){
        hits.resize(g.normals.size());
        const auto& e=g.perimeter;
        for(size_t a=0,b;a<e.size();a=b){
            b=a+1;
            while(b<e.size() && e[b].face==e[a].face) ++b;
            check(b-a<=96,"sheet face event budget");
            int balance=0;
            for(size_t i=a;i<b;++i) balance+=e[i].enter?1:-1;
            for(size_t i=a;i<b;++i){
                double best=4;
                for(size_t j=a;j<b;++j)
                    if(e[i].enter!=e[j].enter && !blockedPair(g,e[i],e[j]))
                        best=std::min(best,g.cost(e[i],e[j]));
                auto& h=hits[e[i].index];
                // Independent support from the perpendicular pair of faces.
                h.support[e[i].face%3]+=float(std::max(0.,1.-best*.5));
                h.unsupported+=best==4;
                h.imbalance+=balance*(e[i].enter?1:-1)>0;
                h.cost+=float(best)*.25f;
                h.worst=std::max(h.worst,float(best));
            }
        }
    }
    std::array<float,28> input(const PatchBuilder& g,const Event& a,const Event& b,int count,
                               bool includeTurn=false) const {
        std::array<float,28> out{};
        auto local=linkInput(g,a,b,count);
        std::copy(local.begin(),local.end(),out.begin());
        if(!hits.empty()){
            const auto& x=hits[a.index];
            const auto& y=hits[b.index];
            int k=16;
            for(auto attr:{&Stats::unsupported,&Stats::imbalance,&Stats::cost,&Stats::worst}){
                out[k++]=std::min(x.*attr,y.*attr);
                out[k++]=std::max(x.*attr,y.*attr);
            }
        }
        if(folds || includeTurn){
            const int q=a.face%3;
            auto support=[&](const Event& e){
                const auto& h=hits[e.index];
                return h.support[(q+1)%3]+h.support[(q+2)%3];
            };
            out[24]=std::min(support(a),support(b));
            out[25]=std::max(support(a),support(b));
            if(int(a.order)==int(b.order)){
                const int side=int(a.order);
                const int d=(q+(side%2?1:2))%3,s=3-q-d;
                const double sign=(side==0 || side==3)?1.:-1.;
                // Signed inward tangent component along the edge, positive
                // when approaching the other hit. Invariant to winding.
                auto toward=[&](const Event& u,const Event& v){
                    const auto& n=g.normals[u.index];
                    double direction=g.mesh.points[u.index][s]<g.mesh.points[v.index][s]?1.:-1.;
                    return float(-direction*sign*std::copysign(1.,n[s])*n[d]/std::hypot(n[d],n[s]));
                };
                float x=toward(a,b),y=toward(b,a);
                out[26]=std::min(x,y);
                out[27]=std::max(x,y);
            }
        }
        return out;
    }
};

struct LinkEnergy {
    // Linear(width,32), ReLU, Linear(32,1). Weight order follows PyTorch.
    int width;
    std::vector<float> weights;
    LinkEnergy(const fs::path& file,const std::string& sha,bool rim=false){
        auto raw=verifiedBytes(file,sha,4+961*sizeof(float));
        check(raw.size()>=4,"invalid link model");
        if(rim) width=!std::memcmp(raw.data(),"GRM1",4)?28:0;
        else width=!std::memcmp(raw.data(),"GLE1",4)?16:!std::memcmp(raw.data(),"GLE2",4)?24:!std::memcmp(raw.data(),"GLE3",4)?28:0;
        check(width && raw.size()==4+(width*32+65)*sizeof(float),"invalid link model");
        weights.resize(width*32+65);
        std::memcpy(weights.data(),raw.data()+4,weights.size()*sizeof(float));
        for(float v:weights) check(std::isfinite(v) && std::abs(v)<=100,"invalid link weight");
    }
    double operator()(const std::array<float,28>& x) const {
        double score=weights.back();
        for(int i=0;i<32;++i){
            double h=weights[width*32+i];
            for(int j=0;j<width;++j) h+=weights[width*i+j]*x[j];
            score+=weights[width*32+32+i]*std::max(0.,h);
        }
        return -score;
    }
};
} // namespace crossings
