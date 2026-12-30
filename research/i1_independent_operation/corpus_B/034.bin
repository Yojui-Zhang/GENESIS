#pragma once
#include "section_model.hpp"
#include "sparse_cells.hpp"

namespace sections {
// The two arms differ only in where the very same XY queries land.
// Duplicate block borders sample identical integer nodes, including their normal direction.
inline Mesh detail(Models& model,const Spec& spec,const Field& solid,const Field& coarse,Json::Value& info) {
    constexpr int stride=2;
    static_assert(layer::SIDE==N && layer::FACTOR%stride==0);
    const bool focus=spec.detail=="adaptive";
    Pair bounds{spec.axes[0]+1,spec.axes[1]+1};
    Pair half=focus?bounds:Pair{11,11};
    Pair center=focus?spec.center:Pair{};
    auto values=model.section(spec,half,center);
    const double length=std::min(spec.axes[0],spec.axes[1])*Pitch;
    auto predict=[&](const layer::I3& node){
        const double x=double(node[0])/layer::FACTOR-Mid, y=double(node[1])/layer::FACTOR-Mid;
        const float base=layer::trilinear(solid,N,node);
        if(std::abs(x-spec.center[0])>bounds[0] || std::abs(y-spec.center[1])>bounds[1])
            return base;
        const double u=std::clamp(Mid*(1+(x-center[0])/half[0]),0.,N-1.);
        const double v=std::clamp(Mid*(1+(y-center[1])/half[1]),0.,N-1.);
        const int a=std::min(N-2,int(u)),b=std::min(N-2,int(v));
        const int p=a*N+b;
        auto linear=[](double x,double y,double t){return x+t*(y-x);};
        const double d=linear(linear(values[p],values[p+1],v-b),
                              linear(values[p+N],values[p+N+1],v-b),u-a);
        return std::max(base,float(d*length));
    };
    layer::Grid grid(coarse,std::vector<uint8_t>(XYZ),7000,N);
    for(auto& block:grid.blocks){
        const auto origin=layer::scaled(block.cell,layer::FACTOR);
        for(int i=0;i<=layer::FACTOR;i+=stride)
        for(int j=0;j<=layer::FACTOR;j+=stride)
        for(int k=0;k<=layer::FACTOR;k+=stride){
            layer::I3 p{i,j,k};
            block.values[layer::flat(p,layer::W)]=predict(layer::plus(origin,p));
        }
    }
    grid.merge();
    layer::constrain(grid,coarse,false);
    info["blocks"]=Json::UInt64(grid.blocks.size());
    info["samples_per_axis"]=(N-1)*(layer::FACTOR/stride)+1;
    info["detail_queries"]=XY;
    return layer::surface(grid,stride,100000);
}
} // namespace sections
