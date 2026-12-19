#pragma once
#include "crossing_mesh.hpp"

namespace crossings {
// Offline proposals only. The original mesh and its retry decisions stay intact.
struct PatchQef {
    struct Move { int center; Coord cell; Vec target; double gain; };
    std::vector<Move> moves;
    int eligible=0;

    void consider(const PatchBuilder& builder,const Patch& patch,const Coord& cell) {
        const auto& mesh=builder.mesh;
        const int id=patch.center;
        if(id<0 || patch.last-patch.first<4) return;
        const auto& x=mesh.points[id];
        // Require a closed fan with an entirely measured ring.
        for(size_t i=patch.first;i<patch.last;++i){
            const auto& face=mesh.faces[i];
            const auto& next=mesh.faces[i+1==patch.last?patch.first:i+1];
            if(face[0]!=id || face[2]!=next[1] || size_t(face[1])>=builder.normals.size()) return;
        }
        ++eligible;
        const double weight=1./(patch.last-patch.first);
        double a[3][4]{};
        for(int d=0;d<3;++d) a[d][d]=.01;
        for(size_t i=patch.first;i<patch.last;++i){
            int v=mesh.faces[i][1];
            const auto& n=builder.normals[v];
            const double norm2=dot(n,n);
            if(!(norm2>1.e-12)) return;
            const double offset=dot(n,minus(mesh.points[v],x));
            for(int d=0;d<3;++d){
                double w=weight*n[d]/norm2;
                for(int k=0;k<3;++k) a[d][k]+=w*n[k];
                a[d][3]+=w*offset;
            }
        }
        // Regularization bounds the SPD pivots away from zero.
        const Vec rhs{a[0][3],a[1][3],a[2][3]};
        for(int d=0;d<3;++d){
            if(!(a[d][d]>.009)) return;
            for(int k=d+1;k<3;++k){
                double factor=a[k][d]/a[d][d];
                for(int j=d+1;j<4;++j) a[k][j]-=factor*a[d][j];
            }
        }
        Vec delta{},target{};
        for(int d=2;d>=0;--d){
            double b=a[d][3];
            for(int k=d+1;k<3;++k) b-=a[d][k]*delta[k];
            delta[d]=b/a[d][d];
            target[d]=x[d]+delta[d];
            double t=target[d]-cell[d];
            if(!(t>=1.e-6 && t<=1.-1.e-6)) return;
        }
        double sq=dot(delta,delta),gain=dot(rhs,delta);
        if(!(sq>1.e-12 && sq<=.0625 && gain>0 && std::isfinite(gain))) return;
        for(size_t i=patch.first;i<patch.last;++i){
            const auto& face=mesh.faces[i];
            auto normal=[&](const Vec& p){
                return cross(minus(mesh.points[face[1]],p),minus(mesh.points[face[2]],p));
            };
            auto u=normal(x),v=normal(target);
            double scale=std::sqrt(dot(u,u)*dot(v,v));
            if(!(scale>0 && dot(u,v)>=.8*scale)) return;
        }
        moves.push_back({id,cell,target,gain});
    }

    void record(const Rays& rays,const std::vector<int>& remap,Json::Value& info) const {
        info["qef_eligible"]=eligible;
        Json::Value rows(Json::arrayValue);
        for(const auto& move:moves){
            Json::Value row;
            row["vertex"]=remap.at(move.center);
            row["gain"]=move.gain;
            for(int d=0;d<3;++d){
                row["cell"].append(move.cell[d]);
                row["target"].append(rays.position(d,move.target[d]));
            }
            rows.append(std::move(row));
        }
        info["qef_proposals"]=std::move(rows);
    }
};
}
