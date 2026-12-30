#pragma once
#include "layer_io.hpp"

namespace layer {
// The swept volume of a circular pin translated along its axis is bounded by
// the infinite cylinder. Check every projected triangle, including collapsed edges.
inline double channel(const Mesh& body,double x,double y){
    double best=INFINITY;
    for(auto f:body.faces){
        int winding=0;
        for(int i=0;i<3;i++){
            auto a=body.points[f[i]],b=body.points[f[(i+1)%3]];
            double dx=b[0]-a[0],dy=b[1]-a[1],n=dx*dx+dy*dy;
            double u=x-a[0],v=y-a[1],side=dx*v-dy*u;
            winding+=(side>0)-(side<0);
            double t=n?std::clamp((u*dx+v*dy)/n,0.,1.):0;
            best=std::min(best,std::hypot(u-t*dx,v-t*dy));
        }
        if(std::abs(winding)==3)return 0;
    }
    return best;
}

} // namespace layer
