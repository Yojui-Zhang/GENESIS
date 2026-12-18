#pragma once
#include "crossing_rays.hpp"
#include "patch_separation.hpp"

namespace crossings {
// On a face, entering/leaving refers to a CCW walk around its perimeter.
// The two incident cells see the same polyline in opposite directions.
struct Event {
    int face;
    int index;
    double order;
    bool enter;
};
struct Arc {
    int cell, start, end, bend;
};
struct PatchBuilder {
    const Rays& rays;
    Mesh mesh;
    std::vector<Vec> normals;
    std::vector<Event> perimeter;
    std::vector<Arc> arcs;
    int patches=0, caps=0, crowded=0, multiCells=0, maxLoops=0, adjusted=0, separated=0;
    const int n;
    const size_t faceLimit;

    PatchBuilder(const Rays& data, size_t budget)
        :rays(data),n(data.n),faceLimit(budget) {}

    int key(Coord p) const { return (p[0]*n+p[1])*n+p[2]; }
    Coord point(int k) const { return {k/(n*n),(k/n)%n,k%n}; }
    void events() {
        mesh.points.reserve(rays.events);
        normals.reserve(rays.events);
        perimeter.reserve(4*rays.events);
        for(int d=0;d<3;++d) for(int i=1;i<n-1;++i) for(int j=1;j<n-1;++j){
            const auto& hits=rays.columns[rays.index(d,i,j)];
            size_t end=0;
            double previous=-1.;
            for(size_t k=0;k<hits.size();++k){
                const auto& hit=hits[k];
                int id=int(mesh.points.size());
                Coord p;
                p[d]=int(hit.t);p[(d+1)%3]=i;p[(d+2)%3]=j;
                Vec v={double(p[0]),double(p[1]),double(p[2])};
                // Bound sub-grid slivers without flipping order or merging layers.
                if(k==end){
                    while(end<hits.size() && int(hits[end].t)==p[d]) ++end;
                    check(end-k<=96,"edge event budget exceeded");
                    previous=p[d];
                }
                const double eps=std::max(.0003,n*2.e-6);
                v[d]=std::clamp(hit.t,previous+eps,p[d]+1-(end-k)*eps);
                if(v[d]!=hit.t) ++adjusted;
                previous=v[d];
                mesh.points.push_back(v);
                normals.push_back(hit.normal);
                double t=v[d]-p[d];
                for(int q=0;q<3;++q) if(q!=d){
                    int across=3-d-q;
                    for(int high=0;high<=1;++high) {
                        Coord f=p;
                        f[across]-=high;
                        bool horizontal=d==(q+1)%3;
                        bool forward=horizontal?!high:bool(high);
                        int side=horizontal?(high?2:0):(high?1:3);
                        perimeter.push_back({3*key(f)+q,id,side+(forward?t:1-t),forward==(hit.normal[d]<0)});
                    }
                }
            }
        }
        check(mesh.points.size()==rays.events,"ray on domain boundary");
        std::sort(perimeter.begin(),perimeter.end(),[](const Event& a,const Event& b){
            return a.face!=b.face ? a.face<b.face : a.order<b.order;
        });
    }
    double cost(const Event& a,const Event& b) const {
        Vec v=minus(mesh.points[a.index],mesh.points[b.index]);
        const auto& na=normals[a.index];
        const auto& nb=normals[b.index];
        // Tangency and normal agreement prevent cancelling opposite walls
        // simply because their endpoints happen to be very close.
        return .55*std::sqrt(dot(v,v)) + (1-dot(na,nb)) +
               .8*(std::abs(dot(v,na))+std::abs(dot(v,nb)));
    }
    void connect(Event a,Event b,double fraction=.24) {
        if(!a.enter) std::swap(a,b);
        check(a.enter && !b.enter,"face orientation conflict");
        int q=a.face%3;
        Coord f=point(a.face/3);
        int bend=-1;
        if(int(a.order)==int(b.order)){
            // A short return on one edge needs a point inside the face.
            // A direct chord would collapse the cap onto the edge.
            auto x=mesh.points[a.index],y=mesh.points[b.index];
            double r=std::abs(a.order-b.order)*fraction;
            int d=(q+(int(a.order)%2==0?2:1))%3;
            Vec v;
            for(int j=0;j<3;++j) v[j]=(x[j]+y[j])*.5;
            v[d]+=x[d]==f[d]?r:-r;
            bend=int(mesh.points.size());
            mesh.points.push_back(v);
            ++caps;
        }
        emitArc(a.face,a.index,b.index,bend);
    }
    void emitArc(int face,int entry,int exit,int bend){
        Coord f=point(face/3);
        arcs.push_back({key(f),exit,entry,bend});
        --f[face%3];
        arcs.push_back({key(f),entry,exit,bend});
    }
    using Pairs=std::vector<std::pair<Event,Event>>;
    void connectFace(const Pairs& pairs) {
        // Use one slope for nested returns to the same edge. A cap must stay
        // below every spanning chord at its peak. Straight sides then cannot
        // cross a chord, and caps from adjacent edges occupy disjoint wedges.
        double fraction[4]={.24,.24,.24,.24};
        for(const auto& [a,b]:pairs) {
            const int side=int(a.order);
            if(side!=int(b.order)) continue;
            const int q=a.face%3;
            const int d=(q+(side%2==0?2:1))%3,s=3-q-d;
            const auto& x=mesh.points[a.index];
            const auto& y=mesh.points[b.index];
            const double mid=.5*(x[s]+y[s]);
            const double span=std::abs(x[s]-y[s]);
            for(const auto& [u,v]:pairs){
                if(int(u.order)==int(v.order)) continue;
                const auto& lo=mesh.points[u.index];
                const auto& hi=mesh.points[v.index];
                if(mid<std::min(lo[s],hi[s]) || mid>std::max(lo[s],hi[s])) continue;
                if(lo[s]==hi[s]) continue;
                const double t=(mid-lo[s])/(hi[s]-lo[s]);
                const double room=std::abs(lo[d]+t*(hi[d]-lo[d])-x[d]);
                fraction[side]=std::min(fraction[side],.45*room/span);
            }
        }
        for(const auto& [a,b]:pairs) connect(a,b,fraction[int(a.order)]);
    }
    void match(const Event* e,int m){
        check(m<=96 && m%2==0,"face event budget or parity failure");
        for(int i=0;i<m;++i)
            check(e[i].enter!=e[(i+1)%m].enter,"inconsistent solid across rays");
        if(m==2) { connect(e[0],e[1]);return; }
        ++crowded;
        // Non-crossing minimum cost perfect matching in perimeter order.
        std::vector<double> best((m+1)*(m+1));
        std::vector<int> partner(best.size());
        auto id=[m](int a,int b){return a*(m+1)+b;};
        for(int span=2;span<=m;span+=2)
        for(int i=0;i+span<=m;++i){
            int end=i+span,idx=id(i,end);
            best[idx]=std::numeric_limits<double>::infinity();
            for(int j=i+1;j<end;j+=2){
                double score=best[id(i+1,j)]+best[id(j+1,end)]+cost(e[i],e[j]);
                if(score<best[idx]) {best[idx]=score;partner[idx]=j;}
            }
        }
        Pairs pairs;
        auto walk=[&](auto&& self,int a,int b)->void{
            if(a>=b) return;
            int mid=partner[id(a,b)];
            pairs.emplace_back(e[a],e[mid]);
            self(self,a+1,mid);
            self(self,mid+1,b);
        };
        walk(walk,0,m);
        connectFace(pairs);
    }
    void faces(){
        for(size_t a=0,b;a<perimeter.size();a=b){
            b=a+1;
            while(b<perimeter.size() && perimeter[b].face==perimeter[a].face) ++b;
            match(perimeter.data()+a,int(b-a));
        }
        std::vector<Event>().swap(perimeter);
        std::sort(arcs.begin(),arcs.end(),[](const Arc& a,const Arc& b){
            return a.cell!=b.cell ? a.cell<b.cell : a.start<b.start;
        });
    }
    void patch(const std::vector<int>& ring,const Coord& base){
        ++patches;
        check(ring.size()>=3,"collapsed surface cycle");
        if(ring.size()==3) {
            check(mesh.faces.size()<faceLimit,"face budget exceeded");
            mesh.faces.push_back({ring[0],ring[1],ring[2]});
            return;
        }
        check(mesh.faces.size()+ring.size()<=faceLimit,"face budget exceeded");
        Vec center{};
        for(int idx:ring) for(int d=0;d<3;++d) center[d]+=mesh.points[idx][d]/ring.size();
        for(int d=0;d<3;++d) center[d]=std::clamp(center[d],base[d]+1.e-6,base[d]+1.-1.e-6);
        int id=int(mesh.points.size());
        mesh.points.push_back(center);
        for(size_t k=0;k<ring.size();++k)
            mesh.faces.push_back({id,ring[k],ring[(k+1)%ring.size()]});
    }
    void cells() {
        std::vector<int> ring;
        std::vector<Patch> pieces;
        for(size_t a=0,b;a<arcs.size();a=b){
            b=a+1;
            while(b<arcs.size() && arcs[b].cell==arcs[a].cell) ++b;
            check(b-a<=288,"cell event budget exceeded");
            auto base=point(arcs[a].cell);
            pieces.clear();
            int count=0;
            for(size_t j=a;j<b;++j){
                if(arcs[j].end<0) continue;
                ++count;
                ring.clear();
                size_t current=j;
                do {
                    auto& arc=arcs[current];
                    check(arc.end>=0,"invalid loop");
                    ring.push_back(arc.start);
                    if(arc.bend>=0) ring.push_back(arc.bend);
                    auto next=std::lower_bound(arcs.begin()+a,arcs.begin()+b,arc.end,
                            [](const Arc& x,int id){return x.start<id;});
                    check(next!=arcs.begin()+b && next->start==arc.end,"unpaired endpoint");
                    current=size_t(next-arcs.begin());
                    arc.end=-1;
                } while(current!=j);
                const auto first=mesh.faces.size();
                const int center=ring.size()>3?int(mesh.points.size()):-1;
                patch(ring,base);
                pieces.push_back({first,mesh.faces.size(),center});
            }
            if(count>1) {
                ++multiCells;
                separated+=separatePatches(mesh,pieces,base);
            }
            maxLoops=std::max(maxLoops,count);
        }
        std::vector<Arc>().swap(arcs);
    }
    Mesh build(Json::Value& info) {
        events();faces();cells();
        for(auto& p:mesh.points) for(int d=0;d<3;++d) p[d]=rays.position(d,p[d]);
        info["adjusted_events"]=adjusted;
        info["separated_patches"]=separated;
        info["patches"]=patches;
        info["caps"]=caps;
        info["multi_event_faces"]=crowded;
        info["multiple_patch_cells"]=multiCells;
        info["max_patches_per_cell"]=maxLoops;
        validate(mesh);
        return std::move(mesh);
    }
};
} // namespace crossings
