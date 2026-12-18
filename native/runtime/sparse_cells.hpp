#pragma once
#include "layer_io.hpp"
#include <vtkHexahedron.h>
#include <vtkMarchingCubesTriangleCases.h>

namespace layer {
constexpr int SIDE=24, CELLS=SIDE-1, FACTOR=6, W=FACTOR+1, WIDTH=W*W*W;
constexpr float DX=2.f/CELLS, BAND=1.25f;
using I3=std::array<int,3>;

inline int flat(const I3& p, int n) {return (p[0]*n+p[1])*n+p[2];}
inline I3 coord(int idx, int n) {return {idx/(n*n),(idx/n)%n,idx%n};}
inline I3 plus(I3 p,const I3& offset) {
    for(int i=0;i<3;++i) p[i]+=offset[i];
    return p;
}
inline I3 scaled(I3 p,int scale) {
    for(int& d:p) d*=scale;
    return p;
}
inline float at(const Field& v,I3 point,int side) {
    for(int& i:point) i=std::clamp(i,0,side-1);
    return v[flat(point,side)];
}
inline bool verifyPrior(const Field& data,int n,bool hidden) {
    check(data.size()==size_t(n*n*n),"invalid field size");
    bool inside=false;
    for(int i=0;i<int(data.size());++i){
        auto p=coord(i,n);
        float v=data[i];
        check(std::abs(v)<=4,"invalid prior distance");
        inside |= v<0;
        for(int d:p) check((d>0 && d<n-1) || v>0,"prior crosses domain boundary");
    }
    if(!inside)
        check(hidden && *std::min_element(data.begin(),data.end())<=std::sqrt(3.)/(n-1),
              "prior has no interior or nearby surface");
    return inside;
}

inline Field prior(const fs::path& path,int n,bool hidden=false) {
    auto data=read<float>(path,n*n*n);
    verifyPrior(data,n,hidden);
    return data;
}

// Sparse blocks store all their shared planes. Adjacent planes are averaged before
// extraction. Inactive neighbours have one sign and are outside the residual band.
struct Block {
    I3 cell;
    bool locked=false;
    std::array<float,WIDTH> values{};
};
struct Layout {
    int side, cells;
    float dx;
    explicit Layout(int n):side(n),cells(n-1),dx(2.f/(n-1)) {}
};
struct Grid: Layout {
    std::vector<Block> blocks;
    std::vector<int> index;
    Grid(const Field& v,const std::vector<uint8_t>& locks,int limit,int n)
        : Layout(n),index(cells*cells*cells,-1) {
        for(int j=0;j<int(index.size());++j) {
            auto p=coord(j,cells);
            float lo=4, hi=-4;
            bool locked=false;
            for(int k=0;k<8;++k){
                const auto id=flat(plus(p,coord(k,2)),side);
                lo=std::min(lo,v[id]);hi=std::max(hi,v[id]);
                locked |= locks[id]!=0;
            }
            if(lo>=dx*BAND || hi<=-dx*BAND) continue;
            check(int(blocks.size())<limit,"active cell budget exceeded");
            index[j]=int(blocks.size());
            blocks.push_back(Block{p,locked,{}});
        }
    }

    void merge() {
        for(int d=0;d<3;++d) for(auto& block:blocks) {
            I3 next=block.cell;
            if(++next[d]==cells) continue;
            int idx=index[flat(next,cells)];
            if(idx==-1) continue;
            auto& nb=blocks[idx];
            for(int i=0;i<W;++i) for(int j=0;j<W;++j) {
                I3 p{};
                p[(d+1)%3]=i;p[(d+2)%3]=j;
                auto& b=nb.values[flat(p,W)];
                p[d]=FACTOR;
                auto& a=block.values[flat(p,W)];
                float mean=(a+b)*.5f;
                a=mean;b=mean;
            }
        }
    }

    void save(const fs::path& path,const Field& v) const {
        std::ofstream out(path,std::ios::binary);
        const uint32_t header[]={uint32_t(side),FACTOR,uint32_t(blocks.size())};
        out.write(side==SIDE?"GCL1":"GCL2",4);
        out.write(reinterpret_cast<const char*>(header),sizeof(header));
        out.write(reinterpret_cast<const char*>(v.data()),v.size()*sizeof(float));
        for(const auto& b:blocks) {
            uint32_t id=flat(b.cell,cells);
            out.write(reinterpret_cast<const char*>(&id),sizeof(id));
            out.write(reinterpret_cast<const char*>(b.values.data()),WIDTH*sizeof(float));
        }
        out.close();
        check(bool(out),"cell write failed");
    }
};

inline float trilinear(const Field& v,int n,const I3& node,int stride=FACTOR) {
    I3 low{};
    double pos[3];
    for(int d=0;d<3;++d){
        low[d]=std::min(n-2,node[d]/stride);
        pos[d]=double(node[d]-low[d]*stride)/stride;
    }
    double value=0.;
    for(int i=0;i<8;++i) {
        auto delta=coord(i,2);
        double weight=1;
        for(int d=0;d<3;++d) weight*=delta[d]?pos[d]:(1-pos[d]);
        value+=weight*v[flat(plus(low,delta),n)];
    }
    return float(value);
}

// If a block contains a locked corner its entire interpolated patch (including
// any adjacent copy of its boundary) must be identical to the original prior.
inline size_t constrain(Grid& grid,const Field& coarse,bool anyLocked) {
    size_t protectedNodes=0;
    const int n=grid.cells*FACTOR+1;
    for(auto& b:grid.blocks) for(int i=0;i<WIDTH;++i){
        I3 local=coord(i,W), node=plus(scaled(b.cell,FACTOR),local);
        if(local[0]%FACTOR==0 && local[1]%FACTOR==0 && local[2]%FACTOR==0) {
            b.values[i]=coarse[flat({node[0]/FACTOR,node[1]/FACTOR,node[2]/FACTOR},grid.side)];
            continue;
        }
        bool freeze=b.locked;
        if(anyLocked && !freeze){
            const int lo[3]={std::max(0,(node[0]-1)/FACTOR),std::max(0,(node[1]-1)/FACTOR),std::max(0,(node[2]-1)/FACTOR)};
            for(int x=lo[0];x<=std::min(grid.cells-1,node[0]/FACTOR);++x)
            for(int y=lo[1];y<=std::min(grid.cells-1,node[1]/FACTOR);++y)
            for(int z=lo[2];z<=std::min(grid.cells-1,node[2]/FACTOR);++z) {
                int idx=grid.index[flat({x,y,z},grid.cells)];
                if(idx>=0 && grid.blocks[idx].locked) freeze=true;
            }
        }
        if(freeze || std::any_of(node.begin(),node.end(),[n](int q){return q==0 || q==n-1;})){
            b.values[i]=trilinear(coarse,grid.side,node);
            if(freeze) ++protectedNodes;
        }
    }
    return protectedNodes;
}

inline Mesh surface(const Grid& grid,int stride,int faceBudget) {
    static constexpr I3 corner[8]={
        {0,0,0},{1,0,0},{1,1,0},{0,1,0},{0,0,1},{1,0,1},{1,1,1},{0,1,1}};
    const int n=grid.cells*FACTOR+1;
    auto* cases=vtkMarchingCubesTriangleCases::GetCases();
    std::unordered_map<int,int> points;
    Mesh mesh;
    int off[8];
    for(int i=0;i<8;++i) off[i]=flat(scaled(corner[i],stride),W);
    for(const auto& b:grid.blocks){
        for(int x=0;x<FACTOR;x+=stride)
        for(int y=0;y<FACTOR;y+=stride)
        for(int z=0;z<FACTOR;z+=stride){
            const I3 local{x,y,z};
            auto* data=b.values.data()+flat(local,W);
            unsigned code=0;
            for(int i=0;i<8;++i) code |= unsigned(data[off[i]]<0)<<i;
            if(code==0 || code==255) continue;
            I3 base=plus(scaled(b.cell,FACTOR),local);
            auto vertex=[&](int edge){
                const auto* ends=vtkHexahedron::GetEdgeArray(edge);
                int a=ends[0],c=ends[1];
                if(off[a]>off[c]) std::swap(a,c);
                int axis=corner[c][0]!=corner[a][0]?0:(corner[c][1]!=corner[a][1]?1:2);
                I3 lower=plus(base,scaled(corner[a],stride));
                const int id=flat(lower,n)*3+axis;
                auto [it,fresh]=points.emplace(id,int(mesh.points.size()));
                if(fresh){
                    double m=std::abs(data[off[a]]),k=std::abs(data[off[c]]);
                    double t=std::clamp(m/(m+k),.00025,.99975);
                    Vec v{};
                    for(int d=0;d<3;++d)
                        v[d]=2*(lower[d]+(d==axis?stride*t:0.))/(n-1)-1;
                    mesh.points.push_back(v);
                }
                return it->second;
            };
            const auto* e=cases[code].edges;
            for(;*e!=-1;e+=3){
                check(int(mesh.faces.size())<faceBudget,"face budget exceeded");
                mesh.faces.push_back({vertex(e[0]),vertex(e[1]),vertex(e[2])});
            }
        }
    }
    validate(mesh);
    return mesh;
}
} // namespace layer
