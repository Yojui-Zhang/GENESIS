#pragma once
#include "sparse_cells.hpp"
#include "verified_bytes.hpp"
#include <cstring>

namespace layer {
inline Grid replayCells(const fs::path& path,const std::string& digest,int budget) {
    const auto data=verifiedBytes(path,digest,16+sizeof(float)*96*96*96+size_t(budget)*(4+WIDTH*4));
    size_t cursor=0;
    auto read=[&](void* ptr,size_t bytes){
        check(bytes<=data.size()-cursor,"truncated cell data");
        std::memcpy(ptr,data.data()+cursor,bytes);
        cursor+=bytes;
    };
    char magic[4];
    uint32_t head[3];
    read(magic,4);
    read(head,sizeof(head));
    const auto n=head[0];
    check(n>=8 && n<=96 && std::string(magic,4)==(n==SIDE?"GCL1":"GCL2") && head[1]==FACTOR &&
          head[2]>0 && head[2]<=uint32_t(budget),"invalid cell header or budget");
    Field v(n*n*n);
    read(v.data(),sizeof(float)*v.size());
    verifyPrior(v,n,true);
    Grid grid(v,std::vector<uint8_t>(v.size()),budget,int(n));
    check(grid.blocks.size()==head[2],"unmatched active cell count");
    for(auto& block:grid.blocks) {
        uint32_t id;
        read(&id,sizeof(id));
        check(id==uint32_t(flat(block.cell,grid.cells)),"noncanonical cell index");
        read(block.values.data(),WIDTH*sizeof(float));
        for(float x:block.values) check(std::abs(x)<=5,"nonfinite or unbounded cell value");
        for(int k=0;k<8;++k) {
            auto q=coord(k,2);
            check(block.values[flat(scaled(q,FACTOR),W)]==v[flat(plus(block.cell,q),n)],"anchor mismatch");
        }
        for(int d=0;d<3;++d) if(block.cell[d]>0){
            auto other=block.cell;
            --other[d];
            int idx=grid.index[flat(other,grid.cells)];
            if(idx<0) continue;
            const auto& neighbor=grid.blocks[idx];
            for(int i=0;i<W;++i) for(int j=0;j<W;++j){
                I3 p{};
                p[(d+1)%3]=i;p[(d+2)%3]=j;
                float value=block.values[flat(p,W)];
                p[d]=FACTOR;
                check(neighbor.values[flat(p,W)]==value,"shared face mismatch");
            }
        }
    }
    check(cursor==data.size(),"trailing cell data");
    return grid;
}
} // namespace layer
