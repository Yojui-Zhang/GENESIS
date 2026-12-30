#pragma once
#include "link_energy.hpp"

namespace crossings {
// Each hit belongs to four grid faces. Two paired incidences on the same
// axis and none on the other axis split its one-ring into disconnected fans.
struct Fan {
    std::array<int8_t,3> count{};
    int degree() const {return count[0]+count[1]+count[2];}
    bool split() const {return degree()==2 && *std::max_element(count.begin(),count.end())==2;}
};

// Connectivity is defined by the original hit graph, independent of vertex
// renumbering in the extracted mesh. Keep stable, minimum-ID representatives.
inline std::vector<int> components(const std::vector<Event>& e,const std::vector<uint8_t>& links,
                                   size_t size){
    std::vector<int> parent(size);
    for(size_t i=0;i<size;++i) parent[i]=int(i);
    auto root=[&](int i){
        while(parent[i]!=i){
            parent[i]=parent[parent[i]];
            i=parent[i];
        }
        return i;
    };
    size_t a=0;
    for(size_t i=0;i<e.size();++i){
        if(e[i].face!=e[a].face) a=i;
        if(links[i]==255 || a+links[i]<i) continue;
        int x=root(e[i].index),y=root(e[a+links[i]].index);
        parent[std::max(x,y)]=std::min(x,y);
    }
    for(size_t i=0;i<size;++i) parent[i]=root(int(i));
    return parent;
}

// GLE3 may propose near-opposing returns. Remove all of them together
// before checking connectivity, so adjacent false bridges cannot certify
// one another. Input faces have already been sorted by hit ID.
inline void requireFoldSupport(const PatchBuilder& g,std::vector<uint8_t>& links,Json::Value& info){
    const auto& e=g.perimeter;
    auto conservative=links;
    auto visit=[&](auto&& fn){
        size_t base=0;
        for(size_t i=0;i<e.size();++i){
            if(e[i].face!=e[base].face) base=i;
            if(links[i]==255 || base+links[i]<i) continue;
            size_t j=base+links[i];
            if(blockedPair(g,e[i],e[j])) fn(i,j);
        }
    };
    int proposed=0,removed=0;
    visit([&](size_t i,size_t j){
        conservative[i]=conservative[j]=255;
        ++proposed;
    });
    if(proposed){
        auto parts=components(e,conservative,g.normals.size());
        visit([&](size_t i,size_t j){
            if(parts[e[i].index]==parts[e[j].index]) return;
            links[i]=links[j]=255;
            ++removed;
        });
    }
    info["fold_proposed"]=proposed;
    info["fold_unsupported"]=removed;
}

inline void constrainFans(PatchBuilder& g,const LinkContext& context,const LinkEnergy& model,
                          std::vector<uint8_t>& links,Json::Value& info){
    auto& e=g.perimeter;
    std::vector<Fan> fans(g.normals.size());
    for(size_t a=0,b;a<e.size();a=b){
        b=a+1;
        while(b<e.size() && e[b].face==e[a].face) ++b;
        std::sort(e.begin()+a,e.begin()+b,[](const Event& x,const Event& y){return x.index<y.index;});
        for(size_t i=a;i<b;++i)
            if(links[i]!=255) ++fans[e[i].index].count[e[i].face%3];
    }
    auto splits=[&](){
        return int(std::count_if(fans.begin(),fans.end(),[](Fan f){return f.split();}));
    };
    int initial=splits();
    auto original=links;
    auto parts=components(e,links,fans.size());
    struct Edit { double cost; size_t i,j,base; bool add; };
    std::vector<Edit> edits;
    // Only proposals incident to an existing split are considered. A prior
    // edit can change feasibility, so recheck both ends and arc crossings.
    for(size_t a=0,b;a<e.size();a=b){
        b=a+1;
        while(b<e.size() && e[b].face==e[a].face) ++b;
        for(size_t i=a;i<b;++i){
            if(!fans[e[i].index].split()) continue;
            bool add=links[i]==255;
            for(size_t j=a;j<b;++j){
                if(add ? links[j]!=255 : j-a!=links[i]) continue;
                if(parts[e[i].index]!=parts[e[j].index]) continue;
                if(e[i].enter==e[j].enter || blockedPair(g,e[i],e[j],context.folds)) continue;
                size_t u=i,v=j;
                if(e[u].order>e[v].order) std::swap(u,v);
                double cost=model(context.input(g,e[u],e[v],int(b-a)));
                check(edits.size()<1000000,"fan edit budget");
                edits.push_back({add?cost:-cost,i,j,a,add});
            }
        }
    }
    std::stable_sort(edits.begin(),edits.end(),[](const Edit& x,const Edit& y){return x.cost<y.cost;});
    int added=0,removed=0;
    for(auto [cost,i,j,a,add]:edits){
        auto& x=fans[e[i].index];
        auto& y=fans[e[j].index];
        if(!x.split()) continue;
        const int axis=e[i].face%3;
        Fan next=y;
        next.count[axis]+=add?1:-1;
        if(next.split() || !next.degree()) continue;
        if(add){
            if(links[i]!=255 || links[j]!=255) continue;
            auto inside=[&](double t){return (e[i].order<t)!=(e[j].order<t);};
            bool crossing=false;
            for(size_t k=a;k<e.size() && e[k].face==e[i].face;++k)
                if(links[k]!=255 && inside(e[k].order)!=inside(e[a+links[k]].order)) crossing=true;
            if(crossing) continue;
            links[i]=uint8_t(j-a);
            links[j]=uint8_t(i-a);
            ++added;
        } else {
            if(links[i]!=j-a) continue;
            links[i]=links[j]=255;
            ++removed;
        }
        x.count[axis]+=add?1:-1;
        y=next;
    }
    bool rollback=removed && components(e,links,fans.size())!=parts;
    if(rollback){
        links.swap(original);
        added=removed=0;
    }
    info["fan_rollback"]=rollback;
    info["fan_added"]=added;
    info["fan_removed"]=removed;
    info["fan_unresolved"]=rollback?initial:splits();
    if(context.folds){
        requireFoldSupport(g,links,info);
        if(info["fold_unsupported"].asInt()){
            std::fill(fans.begin(),fans.end(),Fan{});
            for(size_t i=0;i<e.size();++i)
                if(links[i]!=255) ++fans[e[i].index].count[e[i].face%3];
            info["fan_unresolved"]=splits();
        }
    }
}
} // namespace crossings
