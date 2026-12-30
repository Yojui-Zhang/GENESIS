#pragma once
#include "layer_io.hpp"
#include <numeric>

namespace crossings {
using namespace layer;
using Coord=std::array<int,3>;

// A small shared lattice translation avoids rays exactly aligned with mesh edges.
// Offsets are in lattice units, identical for every object and every axis.
constexpr Vec shift{0.00001713,0.00002933,0.00004377};
constexpr double coincidence=1.e-6;

struct Hit {
    double t; // axial lattice coordinate
    Vec normal;
};

struct Rays {
    int n;
    std::vector<std::vector<Hit>> columns;
    size_t events=0;
    size_t collapsed=0;
    size_t flipped=0;
    explicit Rays(int side):n(side),columns(size_t(3)*side*side) {}

    int index(int d,int i,int j) const { return (d*n+i)*n+j; }
    double position(int d,double x) const { return (x+shift[d])*2/(n-1)-1; }

    void finish(bool directed=false){
        for(size_t i=0;i<columns.size();++i){
            auto& hits=columns[i];
            if(hits.empty()) continue;
            int d=int(i)/(n*n);
            std::sort(hits.begin(),hits.end(),[](const Hit& a,const Hit& b){return a.t<b.t;});
            size_t w=0;
            for(size_t a=0,b;a<hits.size();a=b){
                b=a+1;
                while(b<hits.size() && hits[b].t-hits[a].t<=coincidence) ++b;
                if(directed){
                    check(b==a+1,"ambiguous coincident directed events");
                    hits[w++]=hits[a];
                    continue;
                }
                if((b-a)%2==0) continue;
                auto h=hits[a];
                if((h.normal[d]<0) != (w%2==0)){
                    ++flipped;
                    for(auto& x:h.normal) x=-x;
                }
                hits[w++]=h;
            }
            check(directed || w%2==0,"odd ray parity: open or ambiguous source");
            collapsed+=hits.size()-w;
            hits.resize(w);
            events+=w;
        }
        check(events>0,"no surface intersections");
    }

    void statistics(Json::Value& log) const {
        size_t many=0,multi=0,peak=0,maxLayer=0;
        for(auto& col:columns){
            peak=std::max(peak,col.size());
            if(col.size()>2) ++many;
            for(size_t a=0,b;a<col.size();a=b){
                b=a+1;
                while(b<col.size() && int(col[b].t)==int(col[a].t)) ++b;
                maxLayer=std::max(maxLayer,b-a);
                if(b>a+1) ++multi;
            }
        }
        log["events"]=Json::UInt64(events);
        log["multi_interval_columns"]=Json::UInt64(many);
        log["multi_crossing_edges"]=Json::UInt64(multi);
        log["max_events_per_edge"]=int(maxLayer);
        log["max_events_per_column"]=int(peak);
        log["coincident_removed"]=Json::UInt64(collapsed);
        log["orientation_reconciled"]=Json::UInt64(flipped);
        log["side"]=n;
    }

    void write(const fs::path& file) const {
        std::ofstream stream(file,std::ios::binary);
        uint32_t head[]={uint32_t(n),uint32_t(events)};
        stream.write("GXR1",4);
        stream.write(reinterpret_cast<const char*>(head),sizeof(head));
        for(auto& col:columns){
            uint32_t count=uint32_t(col.size());
            stream.write(reinterpret_cast<const char*>(&count),sizeof(count));
            for(auto h:col){
                stream.write(reinterpret_cast<const char*>(&h.t),sizeof(h.t));
                const float a[]={float(h.normal[0]),float(h.normal[1]),float(h.normal[2])};
                stream.write(reinterpret_cast<const char*>(a),sizeof(a));
            }
        }
        stream.close();
        check(bool(stream),"cannot write GXR1");
    }
};

inline Rays load(const fs::path& path,size_t limit){
    std::ifstream in(path,std::ios::binary);
    char magic[4];uint32_t head[2];
    check(bool(in.read(magic,4)) && std::string(magic,4)=="GXR1" &&
          bool(in.read(reinterpret_cast<char*>(head),sizeof(head))),"invalid GXR1 header");
    const int n=int(head[0]);
    check(n>=4 && n<=513 && head[1]>0 && head[1]<=limit,"invalid GXR1 budget");
    check(fs::file_size(path)==12+12ULL*n*n+20ULL*head[1],"invalid GXR1 length");
    Rays result(n);
    for(size_t i=0;i<result.columns.size();++i){
        auto& col=result.columns[i];
        uint32_t count;
        check(bool(in.read(reinterpret_cast<char*>(&count),sizeof(count))) &&
              count%2==0 && result.events+count<=head[1],"invalid ray count");
        if(!count) continue;
        int d=int(i)/(n*n);
        check(i%n!=0 && i%n!=size_t(n-1) && (i/n)%n!=0 && (i/n)%n!=size_t(n-1),
              "events on outer boundary");
        double last=0;
        for(uint32_t j=0;j<count;++j){
            double t;float a[3];
            check(bool(in.read(reinterpret_cast<char*>(&t),sizeof(t))) &&
                  bool(in.read(reinterpret_cast<char*>(a),sizeof(a))),"incomplete GXR1");
            Vec normal{a[0],a[1],a[2]};
            check(t>last && (!j || t-last>coincidence) && t<n-1 && std::abs(dot(normal,normal)-1)<1e-4 &&
                  normal[d]!=0 && (normal[d]<0)==(j%2==0),"inconsistent ray event");
            col.push_back({t,normal});
            last=t;
        }
        result.events+=count;
    }
    check(result.events==head[1],"wrong GXR1 event count");
    return result;
}

// Sample in the parent lattice. Half-step rays keep the same physical
// translation as the original rays, even on odd rows and columns.
template<int Step, class Include>
inline void project(const float (&raw)[3][3], int n, Rays& result, size_t& events,
                    size_t limit, Include include){
    static_assert(Step==1 || Step==2);
    Vec p[3];
    for(int v=0;v<3;++v) for(int d=0;d<3;++d){
        p[v][d]=(double(raw[v][d])+1)*(n-1)*.5-shift[d];
        check(p[v][d]>0 && p[v][d]<n-1,"triangle outside sample domain");
    }
    Vec e=minus(p[1],p[0]),f=minus(p[2],p[0]),normal=cross(e,f);
    double length=std::sqrt(dot(normal,normal));
    if(length<=1e-15) return;
    for(auto& x:normal) x=double(float(x/length));
    for(int d=0;d<3;++d){
        int a=(d+1)%3,b=(d+2)%3;
        double det=e[a]*f[b]-f[a]*e[b];
        if(std::abs(det)<1e-15) continue;
        int minA=int(std::ceil(Step*std::min({p[0][a],p[1][a],p[2][a]})));
        int maxA=int(Step*std::max({p[0][a],p[1][a],p[2][a]}));
        int minB=int(std::ceil(Step*std::min({p[0][b],p[1][b],p[2][b]})));
        int maxB=int(Step*std::max({p[0][b],p[1][b],p[2][b]}));
        for(int j=minA;j<=maxA;++j) for(int k=minB;k<=maxB;++k){
            if(!include(result.index(d,j,k))) continue;
            double x=double(j)/Step-p[0][a],y=double(k)/Step-p[0][b];
            double u=(x*f[b]-y*f[a])/det;
            double v=(y*e[a]-x*e[b])/det;
            if(u<0 || v<0 || u+v>1) continue;
            check(++events<=limit,"ray event budget exceeded");
            double t=p[0][d]+u*e[d]+v*f[d];
            result.columns[result.index(d,j,k)].push_back({t,normal});
        }
    }
}

// Offline only. Project the mesh, retaining every ordered crossing, not just extrema.
inline Rays scan(const fs::path& path,int n,size_t limit,bool directed=false){
    const auto bytes=fs::file_size(path);
    check(bytes>0 && bytes%36==0 && bytes/36<=2000000,"invalid triangle count");
    std::ifstream in(path,std::ios::binary);
    Rays result(n);
    size_t events=0;
    for(size_t i=0;i<bytes/36;++i){
        float raw[3][3];
        check(bool(in.read(reinterpret_cast<char*>(raw),sizeof(raw))),"short triangle input");
        project<1>(raw,n,result,events,limit,[](int){return true;});
    }
    result.finish(directed);
    return result;
}
} // namespace crossings
