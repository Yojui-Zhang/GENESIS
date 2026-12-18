#pragma once
#include "directed_sheet.hpp"
#include "directed_rays.hpp"

namespace crossings {
// A fragment is a request for more observations, never permission to
// discard a component. Only retry one main surface with two-hit islands.
inline bool needsRescan(const std::vector<int>& parts){
    std::vector<int> size(parts.size());
    for(int p:parts) ++size[p];
    return std::count(size.begin(),size.end(),2)>0 &&
           std::count_if(size.begin(),size.end(),[](int n){return n>2;})==1;
}

// Grid pitch halves. Corresponding rays retain a small known translation
// in grid units. Require unique, oriented, ordered matches on island rays.
inline bool retainsIslands(const Rays& coarse,const Rays& fine,const std::vector<int>& parts){
    std::vector<int> size(parts.size());
    for(int p:parts) ++size[p];
    size_t id=0;
    for(int d=0;d<3;++d) for(int i=0;i<coarse.n;++i) for(int j=0;j<coarse.n;++j){
        const auto& candidates=fine.columns[fine.index(d,2*i,2*j)];
        int last=-1;
        for(const auto& hit:coarse.columns[coarse.index(d,i,j)]){
            if(size[parts[id++]]!=2) continue;
            const double t=2*hit.t+shift[d];
            int match=-1;
            for(size_t k=0;k<candidates.size();++k){
                if(std::abs(candidates[k].t-t)>.002 || dot(hit.normal,candidates[k].normal)<.99) continue;
                if(match!=-1) return false;
                match=int(k);
            }
            if(match<=last) return false;
            last=match;
        }
    }
    return true;
}

inline void rescanSheet(const fs::path& source,const fs::path& dir,const SheetBuilder& coarse,
                        size_t limit,Mesh& mesh,std::vector<uint8_t>& predicted,Json::Value& log){
    log["rescan"]="not_needed";
    if(!needsRescan(coarse.hitParts)) return;
    const auto path=dir/"fine.bin";
    const int side=2*coarse.n-1;
    Json::Value candidate=log;
    Mesh result;
    std::vector<uint8_t> links;
    try {
        check(side<=513,"rescan side budget");
        candidate["shifted_bins"]=writeDirected(scan(source,side,limit,true),path);
        auto fine=loadDirected(path,limit);
        check(retainsIslands(coarse.rays,fine,coarse.hitParts),"missing or ambiguous island hit");
        fine.statistics(candidate);
        SheetBuilder builder(fine,coarse.faceLimit);
        builder.energy=coarse.energy;
        builder.fanGuard=builder.rimTips=builder.trackParts=true;
        links.assign(4*fine.events,255);
        result=builder.sheet(candidate,{},{},links);
        check(!candidate["rim_unresolved"].asInt() && !candidate["unused_hits"].asInt(),
              "unresolved fine hits");
        check(std::all_of(builder.hitParts.begin(),builder.hitParts.end(),
                          [](int root){return root==0;}),"disconnected fine graph");
    } catch(const std::runtime_error& ex){
        log["rescan"]="fallback";
        log["rescan_reason"]=ex.what();
        fs::remove(path);
        return;
    }
    fs::rename(dir/"crossings.bin",dir/"coarse.bin");
    fs::rename(path,dir/"crossings.bin");
    candidate["rescan"]="selected";
    candidate["coarse_events"]=log["events"];
    candidate["coarse_side"]=coarse.n;
    log.swap(candidate);
    mesh=std::move(result);
    predicted.swap(links);
}
} // namespace crossings
