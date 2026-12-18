#pragma once
#include "crossing_mesh.hpp"

namespace crossings {
// An open surface can terminate inside a face. Find disjoint non-crossing
// arcs in perimeter order, allowing a hit to remain unmatched on that face.
struct SheetBuilder : PatchBuilder {
    using PatchBuilder::PatchBuilder;
    int ends=0,chains=0;
    void pairSheet(const Event* e,int m){
        check(m<=96,"sheet face event budget");
        auto id=[m](int a,int b){return a*(m+1)+b;};
        std::vector<double> best((m+1)*(m+1));
        std::vector<int> partner(best.size(),-1);
        for(int span=1;span<=m;++span) for(int i=0;i+span<=m;++i){
            int end=i+span,idx=id(i,end);
            best[idx]=2.+best[id(i+1,end)];
            for(int j=i+1;j<end;++j){
                if(e[i].enter==e[j].enter) continue;
                // Two opposing parallel sheets can end on the same edge.
                // With no evidence of a turn, never bridge their open rims.
                if(int(e[i].order)==int(e[j].order) &&
                   dot(normals[e[i].index],normals[e[j].index])<-.9) continue;
                double score=best[id(i+1,j)]+best[id(j+1,end)]+cost(e[i],e[j]);
                if(score<best[idx]){best[idx]=score;partner[idx]=j;}
            }
        }
        Pairs pairs;
        auto walk=[&](auto&& self,int a,int b)->void{
            if(a>=b) return;
            int mid=partner[id(a,b)];
            if(mid<0){++ends;self(self,a+1,b);return;}
            pairs.emplace_back(e[a],e[mid]);
            self(self,a+1,mid);
            self(self,mid+1,b);
        };
        walk(walk,0,m);
        connectFace(pairs);
    }
    // Labels are local ranks in ascending GXD1 hit order, or 255 for an
    // open end. No source vertices or triangle indices reach the decoder.
    void linkedFace(Event* e,int m,const uint8_t* links){
        check(m<=96,"sheet face event budget");
        std::sort(e,e+m,[](const Event& a,const Event& b){return a.index<b.index;});
        Pairs pairs;
        for(int i=0;i<m;++i){
            int j=links[i];
            if(j==255){++ends;continue;}
            check(j<m && j!=i && links[j]==i && e[i].enter!=e[j].enter,"invalid directed face links");
            if(i<j) pairs.emplace_back(e[i],e[j]);
        }
        connectFace(pairs);
    }
    void strip(const std::vector<int>& path,const Coord& cell){
        // Leave the final segment open. The same measured face arc is used
        // by both incident cells, with opposite winding.
        check(mesh.faces.size()+path.size()-1<=faceLimit,"sheet face budget exceeded");
        Vec center{};
        for(int i:path) for(int d=0;d<3;++d) center[d]+=mesh.points[i][d]/path.size();
        for(int d=0;d<3;++d){
            if(center[d]<=cell[d] || center[d]>=cell[d]+1)
                center[d]=std::clamp(center[d],cell[d]+.05,cell[d]+.95);
        }
        int id=int(mesh.points.size());
        mesh.points.push_back(center);
        for(size_t i=1;i<path.size();++i) mesh.faces.push_back({id,path[i-1],path[i]});
        ++chains;
    }
    Mesh sheet(Json::Value& info,const std::vector<uint8_t>& links){
        events();
        check(links.empty() || links.size()==perimeter.size(),"wrong face link count");
        info["explicit_links"]=!links.empty();
        for(size_t a=0,b;a<perimeter.size();a=b){
            b=a+1;
            while(b<perimeter.size() && perimeter[b].face==perimeter[a].face) ++b;
            if(links.empty()) pairSheet(perimeter.data()+a,int(b-a));
            else linkedFace(perimeter.data()+a,int(b-a),links.data()+a);
        }
        std::vector<Event>().swap(perimeter);
        std::sort(arcs.begin(),arcs.end(),[](const Arc& a,const Arc& b){
            return a.cell!=b.cell?a.cell<b.cell:a.start<b.start;
        });
        for(size_t a=0,b;a<arcs.size();a=b){
            b=a+1;
            while(b<arcs.size() && arcs[b].cell==arcs[a].cell) ++b;
            check(b-a<=288,"sheet cell budget");
            Coord base=point(arcs[a].cell);
            std::vector<Patch> pieces;
            std::unordered_map<int,size_t> next,prev;
            for(size_t i=a;i<b;++i){
                check(next.emplace(arcs[i].start,i).second && prev.emplace(arcs[i].end,i).second,
                      "ambiguous directed arc");
            }
            // Walk boundary chains from their unique source before loops.
            for(int pass=0;pass<2;++pass) for(size_t j=a;j<b;++j){
                int start=arcs[j].start;
                if(!next.count(start) || (!pass && prev.count(start))) continue;
                std::vector<int> path{start};
                while(next.count(path.back())){
                    auto arc=arcs[next.at(path.back())];
                    next.erase(path.back());
                    if(arc.bend>=0) path.push_back(arc.bend);
                    path.push_back(arc.end);
                }
                auto first=mesh.faces.size();
                int center=int(mesh.points.size());
                if(path.back()==start){
                    path.pop_back();
                    patch(path,base);
                } else strip(path,base);
                pieces.push_back({first,mesh.faces.size(),int(mesh.points.size())>center?center:-1});
            }
            if(pieces.size()>1) separated+=separatePatches(mesh,pieces,base);
        }
        // Isolated hits do not specify a surface extent. Count them explicitly.
        std::vector<int> remap(mesh.points.size(),-1);
        Mesh out;
        out.faces=std::move(mesh.faces);
        for(auto& f:out.faces) for(int& i:f){
            if(remap[i]<0){
                remap[i]=int(out.points.size());
                Vec p=mesh.points[i];
                for(int d=0;d<3;++d) p[d]=rays.position(d,p[d]);
                out.points.push_back(p);
            }
            i=remap[i];
        }
        info["sheet_candidate_only"]=true;
        info["unused_hits"]=int(std::count(remap.begin(),remap.begin()+rays.events,-1));
        info["unpaired_face_hits"]=ends;
        info["open_chains"]=chains;
        info["adjusted_events"]=adjusted;
        info["separated_patches"]=separated;
        info["boundary_edges"]=Json::UInt64(validate(out,true));
        return out;
    }
};
} // namespace crossings
