#pragma once

#include "layer_io.hpp"

namespace crossings {
using namespace layer;
using Triangle = std::array<Vec,3>;

// All triangles of a fan lie inside one lattice cell. Different rings never
// share vertices, so even a tangential contact of the two is a defect.
inline bool separate(const Triangle& a,const Triangle& b,const Vec& axis) {
    if(dot(axis,axis)<1.e-30) return false;
    const auto u=dot(a[0],axis),v=dot(a[1],axis),w=dot(a[2],axis);
    const auto x=dot(b[0],axis),y=dot(b[1],axis),z=dot(b[2],axis);
    const double eps=1.e-9*std::sqrt(dot(axis,axis));
    return std::max({u,v,w})+eps<std::min({x,y,z}) || std::max({x,y,z})+eps<std::min({u,v,w});
}

inline bool intersects(const Triangle& a,const Triangle& b) {
    Triangle p{},q{};
    for(int d=0;d<3;++d) {
        if(std::max({a[0][d],a[1][d],a[2][d]})+1.e-9<std::min({b[0][d],b[1][d],b[2][d]}) ||
           std::max({b[0][d],b[1][d],b[2][d]})+1.e-9<std::min({a[0][d],a[1][d],a[2][d]}))
            return false;
        p[d]=minus(a[(d+1)%3],a[d]);
        q[d]=minus(b[(d+1)%3],b[d]);
    }
    const Vec n=cross(p[0],p[1]),m=cross(q[0],q[1]);
    if(separate(a,b,n) || separate(a,b,m)) return false;
    for(int i=0;i<3;++i) {
        // Edge normals also separate coplanar triangles.
        if(separate(a,b,cross(n,p[i])) || separate(a,b,cross(m,q[i]))) return false;
        for(const auto& e:q) if(separate(a,b,cross(p[i],e))) return false;
    }
    return true;
}

struct Patch {
    size_t first,last;
    int center;
};

inline bool overlap(const Mesh& mesh,const Patch& a,const Patch& b) {
    auto triangle=[&](size_t i){
        const auto& f=mesh.faces[i];
        return Triangle{mesh.points[f[0]],mesh.points[f[1]],mesh.points[f[2]]};
    };
    for(size_t i=a.first;i<a.last;++i)
        for(size_t j=b.first;j<b.last;++j)
            if(intersects(triangle(i),triangle(j))) return true;
    return false;
}

// Only interior fan centers are movable. Never displace a measured intersection
// or move a shared face arc, which would break the neighbouring cell.
inline int separatePatches(Mesh& mesh,const std::vector<Patch>& patches,const std::array<int,3>& base) {
    int changes=0;
    for(const auto& a:patches) for(const auto& b:patches) {
        if(a.first>=b.first || !overlap(mesh,a,b)) continue;
        bool found=false;
        for(double step:{.015625,.03125,.0625,.125,.25,.5,1.}) {
            for(const auto* piece:{&a,&b}) {
                if(piece->center<0) continue;
                auto& center=mesh.points[piece->center];
                const auto original=center;
                for(int d=-1;d<6;++d) {
                    for(int i=0;i<3;++i) {
                        double target=base[i]+.5;
                        if(d>=0) target=d/2==i?base[i]+(d%2?.999:.001):original[i];
                        center[i]=original[i]+step*(target-original[i]);
                    }
                    found=std::none_of(patches.begin(),patches.end(),[&](const Patch& other){
                        return other.first!=piece->first && overlap(mesh,*piece,other);
                    });
                    if(found) break;
                }
                if(found) break;
                center=original;
            }
            if(found) break;
        }
        check(found,"intersecting surface patches");
        ++changes;
    }
    return changes;
}
} // namespace crossings
