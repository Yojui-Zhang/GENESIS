#pragma once
#include "rim_relations.hpp"
#include "patch_qef.hpp"

namespace crossings {
// An open surface can terminate inside a face. Find disjoint non-crossing
// arcs in perimeter order, allowing a hit to remain unmatched on that face.
struct SheetBuilder : PatchBuilder {
    using PatchBuilder::PatchBuilder;
    const LinkEnergy* energy=nullptr;
    const RimRelations* relations=nullptr;
    LinkContext context;
    const std::vector<Coord>* qefLocks=nullptr; // null disables the probe
    PatchQef::Budget qefBudget;
    bool fanGuard=false,rimTips=false,trackParts=false,clearance=false,contour=false;
    int firstContour=-1,contourEdges=0;
    std::vector<int> hitParts;
    int ends=0,chains=0;
    // Opposing parallel sheets may end on the same edge. Do not bridge rims.
    bool blocked(const Event& a,const Event& b) const {
        return blockedPair(*this,a,b,context.folds);
    }
    Pairs pairSheet(const Event* e,int m,bool complete=false){
        check(m<=96,"sheet face event budget");
        auto id=[m](int a,int b){return a*(m+1)+b;};
        std::vector<double> best((m+1)*(m+1));
        std::vector<int> partner(best.size(),-1);
        for(int span=1;span<=m;++span) for(int i=0;i+span<=m;++i){
            int end=i+span,idx=id(i,end);
            best[idx]=complete?std::numeric_limits<double>::infinity():(energy?0.:2.)+best[id(i+1,end)];
            for(int j=i+1;j<end;++j){
                if(e[i].enter==e[j].enter) continue;
                if(!complete && blocked(e[i],e[j])) continue;
                double local=energy?(*energy)(context.input(*this,e[i],e[j],m)):cost(e[i],e[j]);
                double score=best[id(i+1,j)]+best[id(j+1,end)]+local;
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
        check(std::isfinite(best[id(0,m)]),"infeasible boundary mask");
        walk(walk,0,m);
        return pairs;
    }
    // Empty bits predict open ends jointly with links. GXB1 instead fixes
    // every open end. Preserve all original ranks for GXL1 replay.
    void boundaryFace(const Event* e,int m,size_t offset,const std::vector<uint8_t>& bits,
                      uint8_t* output){
        check(m<=96,"sheet face event budget");
        std::array<int,96> ids;
        for(int i=0;i<m;++i) ids[i]=e[i].index;
        std::sort(ids.begin(),ids.begin()+m);
        auto rank=[&](const Event& hit){
            return std::lower_bound(ids.begin(),ids.begin()+m,hit.index)-ids.begin();
        };
        std::array<Event,96> interior;
        int count=0;
        for(int i=0;i<m;++i){
            size_t bit=offset+rank(e[i]);
            if(!bits.empty() && (bits[bit/8]&(1u<<(bit%8)))) ++ends;
            else interior[count++]=e[i];
        }
        auto pairs=pairSheet(interior.data(),count,!bits.empty());
        for(const auto& [u,v]:pairs){
            output[rank(u)]=uint8_t(rank(v));
            output[rank(v)]=uint8_t(rank(u));
        }
        if(!fanGuard) connectFace(pairs);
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
    struct Opening { int index=-1,firstArc=0; };
    // Bound an open tip by the distance to every other hit and to the
    // actual chord or bent cap in this face. Two simultaneous tips consume
    // at most half of their initial separation, irrespective of tangent.
    double tipRadius(Opening opening,const std::vector<uint8_t>& labels) const {
        const auto& e=perimeter[opening.index];
        const auto& p=mesh.points[e.index];
        double squared=.25;
        auto segment=[&](int u,int v){
            auto d=minus(mesh.points[v],mesh.points[u]),r=minus(p,mesh.points[u]);
            double length=dot(d,d);
            if(length>0){
                double t=std::clamp(dot(r,d)/length,0.,1.);
                for(int k=0;k<3;++k) r[k]-=d[k]*t;
            }
            squared=std::min(squared,dot(r,r));
        };
        int start=opening.index;
        while(start && perimeter[start-1].face==e.face) --start;
        int arc=opening.firstArc;
        for(int i=start;i<int(perimeter.size()) && perimeter[i].face==e.face;++i){
            const int hit=perimeter[i].index;
            if(hit==e.index) continue;
            if(labels[i]==255) segment(hit,hit);
            else if(i<start+labels[i]){
                // linkedFace emitted one pair of opposite cell arcs for
                // each matched pair, in ascending first-hit order.
                const auto& a=arcs.at(arc);
                arc+=2;
                if(a.bend<0) segment(a.start,a.end);
                else {segment(a.start,a.bend); segment(a.bend,a.end);}
            }
        }
        return .25*std::sqrt(squared);
    }
    void addTip(const Event& e,double radius){
        const int side=int(e.order),q=e.face%3;
        const int d=(q+(side%2?1:2))%3,s=3-d-q;
        const auto& normal=normals[e.index];
        // Project the measured tangent onto the face, stopping at most
        // halfway to the next edge. The ray-axis normal is nonzero.
        const double sign=(side==0 || side==3)?1.:-1.;
        const double slope=-normal[d]/normal[s];
        Vec tip=mesh.points[e.index];
        const double u=tip[s]-point(e.face/3)[s];
        double step=radius/std::hypot(1.,slope);
        if(slope!=0.) step=std::min(step,.5*(sign*slope>0?1-u:u)/std::abs(slope));
        tip[d]+=sign*step;
        tip[s]+=sign*step*slope;
        const int id=int(mesh.points.size());
        mesh.points.push_back(tip);
        emitArc(e.face,e.enter?e.index:id,e.enter?id:e.index,-1);
    }
    // Complete both sides of a split one-ring without joining different hits.
    void completeRims(const std::vector<uint8_t>& labels,Json::Value& info){
        struct Rim { Fan fan; Opening first,second; };
        std::vector<Rim> rims(normals.size());
        // linkedFace has already sorted each face into GXL1 rank order.
        int arc=0,firstArc=0;
        for(size_t i=0;i<perimeter.size();++i){
            const auto& e=perimeter[i];
            auto& r=rims[e.index];
            bool first=!i || perimeter[i-1].face!=e.face;
            if(first) firstArc=arc;
            if(labels[i]!=255){
                ++arc;
                ++r.fan.count[e.face%3];
            } else if(clearance || (first && (i+1==perimeter.size() || perimeter[i+1].face!=e.face))){
                auto& slot=r.first.index<0?r.first:r.second;
                slot={int(i),firstArc};
            }
        }
        check(size_t(arc)==arcs.size(),"rim arc count");
        int completed=0,unresolved=0;
        for(const auto& r:rims){
            if(!r.fan.split()) continue;
            if(r.second.index<0){++unresolved;continue;}
            const double ra=clearance?tipRadius(r.first,labels):.125;
            const double rb=clearance?tipRadius(r.second,labels):.125;
            if(std::min(ra,rb)<1.e-6){++unresolved;continue;}
            addTip(perimeter[r.first.index],ra);
            addTip(perimeter[r.second.index],rb);
            ++completed;
        }
        info["rim_completed"]=completed;
        info["rim_unresolved"]=unresolved;
        if(contour){
            firstContour=int(mesh.points.size());
            for(size_t i=0;i<perimeter.size();++i){
                const auto& e=perimeter[i];
                const Fan fan=rims[e.index].fan;
                if(labels[i]!=255 || fan.degree()<2 || fan.split()) continue;
                if((i && perimeter[i-1].face==e.face) ||
                   (i+1<perimeter.size() && perimeter[i+1].face==e.face)) continue;
                addTip(e,.25);
            }
            info["rim_contour_tips"]=int(mesh.points.size())-firstContour;
        }
    }
    // The conservative mesh is already valid under the normal decode checks.
    // Replay its exact GXL1 ranks. Neither learned costs nor reference slices
    // participate in this second extraction.
    void retryRims(const std::vector<uint8_t>& labels,Mesh& current,Json::Value& info,bool detail){
        const int before=info["rim_unresolved"].asInt();
        const std::string key=detail?"rim_contour":"rim_clearance";
        info[key]="not_needed";
        if(!detail) info["rim_clearance_before"]=before;
        if(detail && before){info[key]="unresolved";return;}
        if(!detail && !before) return;
        // Release the old extraction workspace before allocating another one.
        std::vector<Arc>().swap(arcs);
        std::vector<Vec>().swap(mesh.points);
        std::vector<Vec>().swap(normals);
        context=LinkContext{};
        Json::Value candidate=info;
        SheetBuilder retry(rays,faceLimit);
        retry.qefLocks=qefLocks;
        retry.relations=relations;
        retry.rimTips=retry.clearance=true;
        retry.contour=detail;
        std::vector<uint8_t> unused;
        auto fallback=[&](const char* reason){
            info[key]="fallback";
            info[key+"_reason"]=reason;
        };
        Mesh result;
        try {
            result=retry.sheet(candidate,labels,{},unused);
        } catch(const std::domain_error& e){return fallback(e.what());}
          catch(const std::runtime_error& e){return fallback(e.what());}
        check(candidate["unused_hits"]==info["unused_hits"] &&
              candidate["unpaired_face_hits"]==info["unpaired_face_hits"],"changed rim incidence");
        if(detail){
            if(!candidate["rim_contour_tips"].asInt()) return;
            check(!candidate["rim_unresolved"].asInt(),"contour split");
        } else if(candidate["rim_unresolved"].asInt()>=before) return fallback("no clear tip pair");
        candidate["explicit_links"]=info["explicit_links"];
        candidate[key]="selected";
        info.swap(candidate);
        current=std::move(result);
    }
    void examples(const std::vector<uint8_t>& links,const fs::path& file,Json::Value& info,bool structured){
        events();
        check(links.size()==perimeter.size(),"missing face labels");
        if(structured) context.prepare(*this);
        std::ofstream out(file,std::ios::binary);
        size_t rows=0,conflicts=0;
        int count=0,open=0,orientation=0,rims=0,crossing=0;
        for(size_t a=0,b;a<perimeter.size();a=b){
            b=a+1;
            while(b<perimeter.size() && perimeter[b].face==perimeter[a].face) ++b;
            check(b-a<=96,"sheet face event budget");
            std::sort(perimeter.begin()+a,perimeter.begin()+b,
                      [](const Event& x,const Event& y){return x.index<y.index;});
            ++count;
            bool reversed=false,blockedPair=false,interleaved=false;
            // Label ranks follow hit IDs. Crossing tests use perimeter order.
            for(size_t i=a;i<b;++i){
                if(links[i]==255){++open;continue;}
                size_t j=a+links[i];
                check(j<b && j!=i && links[j]==i-a,"invalid training link");
                if(i>j) continue;
                const auto& u=perimeter[i];
                const auto& v=perimeter[j];
                reversed |= u.enter==v.enter;
                blockedPair |= blocked(u,v);
                auto inside=[&](double t){return (u.order<t)!=(v.order<t);};
                for(size_t k=a;k<i;++k){
                    if(links[k]==255 || a+links[k]<k) continue;
                    interleaved |= inside(perimeter[k].order)!=inside(perimeter[a+links[k]].order);
                }
            }
            orientation+=reversed;
            rims+=blockedPair;
            crossing+=interleaved;
            if(reversed || blockedPair || interleaved){++conflicts;continue;}
            // The supervision file uses ID order, but the partition function
            // needs cyclic order. Emit ranks in both directions consistently.
            std::array<int,96> rank{};
            if(structured) for(size_t i=a;i<b;++i) for(size_t j=a;j<b;++j)
                rank[i-a]+=perimeter[j].order<perimeter[i].order;
            for(size_t i=a;i<b;++i) for(size_t j=i+1;j<b;++j){
                if(perimeter[i].enter==perimeter[j].enter || blocked(perimeter[i],perimeter[j])) continue;
                check(++rows<=5000000,"training pair budget");
                auto u=i,v=j;
                if(structured && rank[i-a]>rank[j-a]) std::swap(u,v);
                auto x=context.input(*this,perimeter[u],perimeter[v],int(b-a));
                float y=links[i]==j-a;
                out.write(reinterpret_cast<const char*>(x.data()),(context.folds?28:structured?24:16)*sizeof(float));
                out.write(reinterpret_cast<const char*>(&y),sizeof(y));
                if(structured){
                    float meta[]={float(count),float(b-a),float(rank[u-a]),float(rank[v-a])};
                    out.write(reinterpret_cast<const char*>(meta),sizeof(meta));
                }
            }
        }
        out.close();
        check(bool(out) && rows,"empty or unwritable training pairs");
        info["grid_faces"]=count;
        info["open_ends"]=open;
        info["orientation_faces"]=orientation;
        info["blocked_faces"]=rims;
        info["crossing_faces"]=crossing;
        info["pairs"]=Json::UInt64(rows);
        info["conflicting_faces"]=Json::UInt64(conflicts);
    }
    void strip(const std::vector<int>& path,const Coord& cell){
        // Two inferred endpoints of one short chain can share a boundary
        // segment in this cell. It has one incident triangle and remains open.
        if(contour && path.size()>=3 && path.size()<=5 &&
           path.front()>=firstContour && path.back()>=firstContour){
            auto delta=minus(mesh.points[path.front()],mesh.points[path.back()]);
            if(dot(delta,delta)<=2.25){
                patch(path,cell);
                ++contourEdges;
                ++chains;
                return;
            }
        }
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
    Mesh sheet(Json::Value& info,const std::vector<uint8_t>& links,
               const std::vector<uint8_t>& boundary,std::vector<uint8_t>& predicted){
        events();
        check(links.empty() || links.size()==perimeter.size(),"wrong face link count");
        if(energy && energy->width>=24){
            context.folds=energy->width==28;
            context.prepare(*this);
        }
        info["explicit_boundary"]=!boundary.empty();
        if(!boundary.empty()){
            check(links.empty() && boundary.size()==(perimeter.size()+7)/8,"wrong boundary length");
            if(perimeter.size()%8) check(!(boundary.back()>>(perimeter.size()%8)),"boundary padding");
            predicted.assign(perimeter.size(),255);
        }
        info["explicit_links"]=!links.empty();
        for(size_t a=0,b;a<perimeter.size();a=b){
            b=a+1;
            while(b<perimeter.size() && perimeter[b].face==perimeter[a].face) ++b;
            if(!predicted.empty()) boundaryFace(perimeter.data()+a,int(b-a),a,boundary,predicted.data()+a);
            else if(links.empty()) connectFace(pairSheet(perimeter.data()+a,int(b-a)));
            else linkedFace(perimeter.data()+a,int(b-a),links.data()+a);
        }
        if(fanGuard){
            constrainFans(*this,context,*energy,predicted,info);
            if(relations) relations->apply(*this,context,predicted,info);
            if(trackParts) hitParts=components(perimeter,predicted,normals.size());
            ends=0;
            for(size_t a=0,b;a<perimeter.size();a=b){
                b=a+1;
                while(b<perimeter.size() && perimeter[b].face==perimeter[a].face) ++b;
                linkedFace(perimeter.data()+a,int(b-a),predicted.data()+a);
            }
        }
        if(rimTips) completeRims(links.empty()?predicted:links,info);
        PatchQef qef(qefBudget);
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
            else if(qefLocks && pieces.size()==1 && !std::binary_search(qefLocks->begin(),qefLocks->end(),base))
                qef.consider(*this,pieces.front(),base);
        }
        qef.allocate(*this,info);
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
        if(qefLocks) qef.record(rays,remap,info);
        info["sheet_candidate_only"]=true;
        if(relations) relations->bind(remap,info);
        info["unused_hits"]=int(std::count(remap.begin(),remap.begin()+rays.events,-1));
        info["unpaired_face_hits"]=ends;
        info["open_chains"]=chains;
        if(contour) info["rim_contour_edges"]=contourEdges;
        info["adjusted_events"]=adjusted;
        info["separated_patches"]=separated;
        info["boundary_edges"]=Json::UInt64(validate(out,true));
        return out;
    }
};
} // namespace crossings
