#pragma once
#include "network.hpp"
#include "sparse_cells.hpp"

namespace layer {
constexpr int BATCH=512;
constexpr int FEATURES=12;
using Token=std::array<float,FEATURES>;

inline Token message(const Block& block,float dx){
    Token result{};
    int k=0;
    for(int x:{1,5}) for(int y:{1,5}) for(int z:{1,5})
        result[k++]=block.values[flat({x,y,z},W)]/dx;
    auto [lo,hi]=std::minmax_element(block.values.begin(),block.values.end());
    result[8]=block.values[WIDTH/2]/dx;
    result[9]=*lo/dx;result[10]=*hi/dx;result[11]=1;
    return result;
}

// All proposals see an immutable previous step. Committing a cell must not
// change the messages observed later in the same sweep.
inline void refineCells(Grid& grid, const Field& coarse, Network& op,
                        int iterations,bool gate,Json::Value& log){
    const auto& blocks=grid.blocks;
    size_t n=blocks.size();
    const auto initial=blocks;
    std::vector<std::array<int,27>> neighbours(n);
    std::vector<Token> tokens(n+1);
    std::vector<Block> next=initial;
    Field x(BATCH*64),orig(BATCH*WIDTH),current(BATCH*WIDTH),context(BATCH*27*FEATURES);
    Field candidate(BATCH*WIDTH),quality(BATCH*2);
    for(size_t j=0;j<n;++j) for(int i=0;i<27;++i){
        auto p=plus(blocks[j].cell,plus(coord(i,3),{-1,-1,-1}));
        int index=-1;
        if(std::all_of(p.begin(),p.end(),[&](int d){return d>=0 && d<grid.cells;}))
            index=grid.index[flat(p,grid.cells)];
        neighbours[j][i]=index+1;
    }
    for(int step=0;step<iterations;++step){
        for(size_t j=0;j<n;++j) tokens[j+1]=message(blocks[j],grid.dx);
        int accepted=0,frozen=0;
        double change=0,defect=0,gain=0;
        for(size_t j=0;j<n;j+=BATCH){
            size_t count=std::min(size_t(BATCH),n-j);
            for(size_t r=0;r<count;++r){
                const auto& block=blocks[j+r];
                for(int i=0;i<64;++i)
                    x[r*64+i]=at(coarse,plus(block.cell,plus(coord(i,4),{-1,-1,-1})),grid.side)/grid.dx;
                for(int i=0;i<WIDTH;++i){
                    orig[r*WIDTH+i]=initial[j+r].values[i]/grid.dx;
                    current[r*WIDTH+i]=block.values[i]/grid.dx;
                }
                for(int i=0;i<27;++i){
                    const auto& token=tokens[neighbours[j+r][i]];
                    std::copy(token.begin(),token.end(),context.begin()+(r*27+i)*FEATURES);
                }
            }
            op.run({{"patches",&x},{"initial",&orig},{"field",&current},{"context",&context}},
                   {{"proposal",&candidate},{"quality",&quality}});
            for(size_t r=0;r<count;++r){
                const auto& block=blocks[j+r];
                auto& target=next[j+r];
                defect+=quality[2*r];
                gain+=quality[2*r+1];
                if(block.locked || (gate && quality[2*r+1]<=0)){
                    if(block.locked) ++frozen;
                    target=block;
                    continue;
                }
                ++accepted;
                for(int i=0;i<WIDTH;++i){
                    float v=candidate[r*WIDTH+i]*grid.dx;
                    change+=std::abs(v-block.values[i]);
                    target.values[i]=v;
                }
            }
        }
        grid.blocks.swap(next);
        Json::Value entry;
        entry["iteration"]=step+1;
        entry["accepted"]=accepted;
        entry["frozen"]=frozen;
        entry["mean_abs_change"]=change/(WIDTH*n);
        entry["mean_error_signal"]=defect/n;
        entry["mean_gain_signal"]=gain/n;
        log["history"].append(entry);
        if(!accepted || change==0) break;
    }
}
} // namespace layer
