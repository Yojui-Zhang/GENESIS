#pragma once
#include "bore.hpp"
#include <map>
#include <numeric>
#include <set>

// Frozen E4b marching-cubes surfaces only. All coordinates stay in asset units.
namespace sandbox::solid {
using Face=std::array<int,3>;
using Tet=std::array<int,4>;
using Edge=std::pair<int,int>;
struct Volume {
    std::vector<Vec> points;
    std::vector<Tet> cells;
};
inline Vec normal(const std::vector<Vec>& p,Face f){
    return layer::cross(layer::minus(p[f[1]],p[f[0]]),layer::minus(p[f[2]],p[f[0]]));
}
inline Face oriented(Face f){
    std::rotate(f.begin(),std::min_element(f.begin(),f.end()),f.end());
    return f;
}
inline Face opposite(Face f){std::swap(f[1],f[2]);return f;}

// A grid face is traversed in positive axis order from either incident cube.
// Cut vertices already have global material IDs in the original mesh.
class Builder {
    static constexpr int N=70,step[3]={N*N,N,1};
    std::map<Edge,int> cut;
    std::set<Edge> trace;
    std::map<int,std::vector<Face>> surface;
    std::vector<int> inside;
    Volume v;
    static int index(int x,int y,int z){return x*step[0]+y*N+z;}
    static Edge key(int a,int b){return {std::min(a,b),std::max(a,b)};}
    static Vec grid(int id){
        return {2.*(id/step[0])/69-1,2.*(id/N%N)/69-1,2.*(id%N)/69-1};
    }
    void recover(const Mesh& mesh){
        v.points=mesh.points;
        for(int i=0;i<int(mesh.points.size());i++){
            int base=0,axis=-1;
            for(int d=0;d<3;d++){
                double q=(mesh.points[i][d]+1)*34.5;
                require(q>0 && q<69,"outside grid");
                if(std::abs(q-std::round(q))<1e-9)base+=int(std::round(q))*step[d];
                else{
                    require(axis<0,"not a grid edge");
                    axis=d;base+=int(q)*step[d];
                }
            }
            require(axis>=0 && cut.emplace(Edge{base,base+step[axis]},i).second,"invalid crossing");
        }
        for(auto f:mesh.faces){
            int base=0;
            for(int d=0;d<3;d++){
                double q=0;
                for(int i:f)q+=(mesh.points.at(i)[d]+1)*11.5;
                require(q>=0 && q<69 && std::abs(q-std::round(q))>1e-9,"ambiguous cell");
                base+=int(q)*step[d];
            }
            surface[base].push_back(f);
            for(int i=0;i<3;i++)trace.insert(key(f[i],f[(i+1)%3]));
        }
        // Parity from the exterior, then independently check the two other axes.
        for(int i=0;i<N*N*N;i+=N){
            bool in=false;
            for(int z=1;z<N;z++){
                in^=cut.count({i+z-1,i+z})!=0;
                if(in){inside[i+z]=int(v.points.size());v.points.push_back(grid(i+z));}
            }
            require(!in,"unclosed column");
        }
        for(auto& item:cut){
            auto [a,b]=item.first;
            require((inside[a]>=0)!=(inside[b]>=0),"crossing parity");
        }
    }
    void square(int base,int d,bool high,std::vector<Face>& shell) const {
        int x=step[(d+1)%3],y=step[(d+2)%3];
        int c[]={base,base+x,base+x+y,base+y};
        int edge[4],count=0;
        for(int i=0;i<4;i++){
            int a=c[i],b=c[(i+1)%4];
            edge[i]=-1;
            if((inside[a]>=0)!=(inside[b]>=0)){
                auto hit=cut.find(key(a,b));
                require(hit!=cut.end(),"missing edge");
                edge[i]=hit->second;count++;
            }
        }
        auto add=[&](int a,int b,int c){shell.push_back(high?Face{a,b,c}:Face{a,c,b});};
        if(count==4){
            int first=inside[c[0]]>=0?0:1;
            if(trace.count(key(edge[first],edge[(first+3)%4]))){
                for(int i=first;i<4;i+=2)add(inside[c[i]],edge[i],edge[(i+3)%4]);
                return;
            }
        }
        int polygon[8],size=0;
        for(int i=0;i<4;i++){
            if(inside[c[i]]>=0)polygon[size++]=inside[c[i]];
            if(edge[i]>=0)polygon[size++]=edge[i];
        }
        for(int i=2;i<size;i++)add(polygon[0],polygon[i-1],polygon[i]);
    }
    void fill(int base){
        auto shell=surface[base];
        for(int d=0;d<3;d++){
            square(base,d,false,shell);square(base+step[d],d,true,shell);
        }
        require(!shell.empty(),"empty cell");
        // One cut cell may contain multiple disconnected solid fragments.
        while(!shell.empty()){
            std::vector<Face> part{shell.back()};
            shell.pop_back();
            for(size_t i=0;i<part.size();++i){
                for(size_t j=0;j<shell.size();){
                    int shared=0;
                    for(int a:part[i])for(int b:shell[j])shared+=a==b;
                    if(shared<2){j++;continue;}
                    part.push_back(shell[j]);
                    shell[j]=shell.back();
                    shell.pop_back();
                }
            }
            cone(part);
        }
    }
    void cone(const std::vector<Face>& shell){
        Vec p{};
        std::set<int> ids;
        for(auto f:shell)ids.insert(f.begin(),f.end());
        for(int i:ids)for(int d=0;d<3;d++)p[d]+=v.points[i][d]/ids.size();
        // Find an interior point in the intersection of oriented face halfspaces.
        for(int attempt=0;attempt<128;attempt++){
            bool valid=true;
            for(auto f:shell){
                auto n=normal(v.points,f);
                double length=std::sqrt(layer::dot(n,n));
                require(length>0,"degenerate shell");
                double distance=layer::dot(n,layer::minus(v.points[f[0]],p))/length;
                if(distance<1e-10){
                    for(int d=0;d<3;d++)p[d]+=(distance-1e-8)*n[d]/length;
                    valid=false;
                }
            }
            if(valid){
                int center=int(v.points.size());
                v.points.push_back(p);
                for(auto f:shell)v.cells.push_back({center,f[0],f[1],f[2]});
                return;
            }
        }
        // A thin wedge can converge too slowly under alternating projections.
        // Enumerate vertices of the inset kernel, accepting only strict interiors.
        std::vector<Vec> planes;
        std::vector<double> offsets;
        for(auto f:shell){
            auto n=normal(v.points,f);
            double norm=std::sqrt(layer::dot(n,n));
            for(auto& x:n)x/=norm;
            planes.push_back(n);
            offsets.push_back(layer::dot(n,v.points[f[0]])-1e-9);
        }
        Vec sum{};
        int count=0;
        for(size_t i=0;i<planes.size();i++)for(size_t j=0;j<i;j++)for(size_t k=0;k<j;k++){
            auto a=layer::cross(planes[j],planes[k]),b=layer::cross(planes[k],planes[i]),
                 c=layer::cross(planes[i],planes[j]);
            double det=layer::dot(a,planes[i]);
            if(std::abs(det)<1e-12)continue;
            for(int d=0;d<3;d++)p[d]=(a[d]*offsets[i]+b[d]*offsets[j]+c[d]*offsets[k])/det;
            bool valid=true;
            for(size_t t=0;t<planes.size();t++)
                if(!(layer::dot(p,planes[t])<offsets[t]+1e-10))valid=false;
            if(valid){
                for(int d=0;d<3;d++)sum[d]+=p[d];
                ++count;
            }
        }
        require(count>0,"no verified star center");
        for(auto& x:sum)x/=count;
        int center=int(v.points.size());
        v.points.push_back(sum);
        for(auto f:shell)v.cells.push_back({center,f[0],f[1],f[2]});
    }
public:
    Builder():inside(N*N*N,-1){}
    Volume build(const Mesh& mesh){
        require(v.points.empty() && !mesh.faces.empty(),"invalid input");
        recover(mesh);
        for(int i=0;i<N-1;i++)for(int j=0;j<N-1;j++)for(int k=0;k<N-1;k++){
            int base=index(i,j,k);
            if(inside[base]>=0 || surface.count(base))fill(base);
        }
        return std::move(v);
    }
};

struct Audit {
    double volume=0,minQuality=1;
    Vec center{};
    std::vector<int> thin;
    size_t thinBoundary=0;
    Mesh skin;
};
inline Audit audit(const Volume& v,const Mesh& mesh){
    require(v.points.size()>=mesh.points.size() && !v.cells.empty() &&
            std::equal(mesh.points.begin(),mesh.points.end(),v.points.begin()),"material ID drift");
    struct Side {Face key;int cell;bool reversed;};
    std::vector<Side> sides;
    sides.reserve(4*v.cells.size());
    std::vector<int> parent(v.cells.size());
    std::iota(parent.begin(),parent.end(),0);
    auto root=[&](int i){
        while(parent[i]!=i){parent[i]=parent[parent[i]];i=parent[i];}
        return i;
    };
    Audit a;
    std::set<Face> exterior;
    for(auto f:mesh.faces)exterior.insert(oriented(f));
    for(int i=0;i<int(v.cells.size());i++){
        auto t=v.cells[i];
        auto f=Face{t[1],t[2],t[3]};
        for(int j:t)require(j>=0 && size_t(j)<v.points.size(),"invalid vertex index");
        double vol=layer::dot(normal(v.points,f),layer::minus(v.points[t[1]],v.points[t[0]]))/6;
        require(vol>0 && std::isfinite(vol),"nonpositive element");
        a.volume+=vol;
        double length2=0;
        for(int j=0;j<4;j++){
            for(int d=0;d<3;d++)a.center[d]+=vol*.25*v.points[t[j]][d];
            for(int k=0;k<j;k++){
                auto e=layer::minus(v.points[t[j]],v.points[t[k]]);
                length2+=layer::dot(e,e);
            }
            auto side=oriented({t[(j+1)%4],t[(j+2)%4],t[(j+3)%4]});
            bool reverse=side[1]>side[2];
            sides.push_back({reverse?opposite(side):side,i,bool(reverse^(j%2))});
        }
        double q=12*std::pow(3*vol,2./3)/length2;
        a.minQuality=std::min(q,a.minQuality);
        if(q<.01){
            a.thin.push_back(i);
            if(exterior.count(oriented(f)))++a.thinBoundary;
        }
    }
    for(auto& x:a.center)x/=a.volume;
    std::sort(sides.begin(),sides.end(),[](auto& x,auto& y){return x.key<y.key;});
    a.skin.points=mesh.points;
    for(size_t i=0;i<sides.size();){
        auto s=sides[i++];
        if(i<sides.size() && sides[i].key==s.key){
            auto other=sides[i++];
            require(other.reversed!=s.reversed && (i==sides.size() || sides[i].key!=s.key),"interior incidence");
            parent[root(s.cell)]=root(other.cell);
        }else a.skin.faces.push_back(s.reversed?opposite(s.key):s.key);
    }
    for(int i=1;i<int(parent.size());i++)require(root(i)==root(0),"disconnected volume");
    require(exterior.size()==mesh.faces.size(),"duplicate exterior");
    std::sort(a.skin.faces.begin(),a.skin.faces.end());
    require(std::equal(a.skin.faces.begin(),a.skin.faces.end(),exterior.begin(),exterior.end()),"exterior face drift");
    return a;
}
}
