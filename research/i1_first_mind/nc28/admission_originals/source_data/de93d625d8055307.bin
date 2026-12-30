#pragma once
#include "solid.hpp"
#include <queue>

// Displacements live on material-connected copies of regular grid corners.
// The audited solid cones supply integration domains, never displacement DOFs.
namespace sandbox::background {
using Index=std::array<int,3>;
using Vector=std::vector<Vec>;
using Matrix=std::array<Vec,3>;
constexpr double h=.2/69,mu=200e9/2.6,lambda=mu*1.5;
inline void add(Vec& a,const Vec& b,double w){
    for(int d=0;d<3;d++)a[d]+=w*b[d];
}
inline Vec position(Index p){
    return {p[0]*h-.1,p[1]*h-.1,p[2]*h-.1};
}
inline Index corner(Index p,int i){
    for(int d=0;d<3;d++)p[d]+=(i>>d)&1;
    return p;
}
inline double shape(Vec local,int i,Vec* gradient=nullptr){
    for(int d=0;d<3;d++)if(!(i&(1<<d)))local[d]=1-local[d];
    if(gradient)for(int d=0;d<3;d++)
        (*gradient)[d]=((i&(1<<d))?1:-1)*local[(d+1)%3]*local[(d+2)%3]/h;
    return local[0]*local[1]*local[2];
}
struct Piece {
    Index base{};
    double fraction=0;
    std::array<int,8> nodes{};
    std::set<int> adjacent;
};
struct Grid {
    std::vector<Piece> pieces;
    std::vector<int> owner;
    std::vector<Index> nodes;
    std::vector<std::vector<std::pair<int,double>>> weights;
    int constrained=0,maxDepth=0;

    // Builder emits a unique interior apex per connected fragment. A matched
    // opposite face, not coincident corner coordinates, certifies adjacency.
    explicit Grid(const solid::Volume& v,bool extend=true,double threshold=.1){
        require(threshold>0 && threshold<=1,"invalid support threshold");
        std::map<int,int> apices;
        std::map<solid::Face,int> faces;
        for(auto t:v.cells){
            auto [it,fresh]=apices.emplace(t[0],int(pieces.size()));
            int id=it->second;
            if(fresh){
                Piece p;
                for(int d=0;d<3;d++)p.base[d]=int(std::floor((v.points.at(t[0])[d]+1)*34.5));
                pieces.push_back(p);
            }
            auto& p=pieces[id];
            owner.push_back(id);
            for(int j:t)for(int d=0;d<3;d++){
                double x=(v.points.at(j)[d]+1)*34.5-p.base[d];
                require(x>=-1e-10 && x<=1+1e-10,"tet crosses background cell");
            }
            solid::Face f{t[1],t[2],t[3]};
            double det=layer::dot(solid::normal(v.points,f),layer::minus(v.points[t[1]],v.points[t[0]]));
            require(det>0,"nonpositive integration domain");
            p.fraction+=det*(34.5*34.5*34.5/6);
            std::sort(f.begin(),f.end());
            auto [hit,first]=faces.emplace(f,id);
            if(!first){
                int other=hit->second;
                require(other>=0 && other!=id,"invalid material face");
                p.adjacent.insert(other);pieces[other].adjacent.insert(id);
                hit->second=-1;
            }
        }
        require(!pieces.empty(),"empty background");
        std::vector<int> parent(8*pieces.size());
        std::iota(parent.begin(),parent.end(),0);
        auto root=[&](int i){
            while(i!=parent[i]){parent[i]=parent[parent[i]];i=parent[i];}
            return i;
        };
        for(int i=0;i<int(pieces.size());i++)for(int j:pieces[i].adjacent)if(j<i){
            int shared=0;
            for(int a=0;a<8;a++)for(int b=0;b<8;b++)
                if(corner(pieces[i].base,a)==corner(pieces[j].base,b)){
                    parent[root(8*i+a)]=root(8*j+b);shared++;
                }
            require(shared==4,"invalid grid adjacency");
        }
        std::vector<int> nodeId(parent.size(),-1);
        for(int i=0;i<int(parent.size());i++){
            int& id=nodeId[root(i)];
            if(id<0){id=int(nodes.size());nodes.push_back(corner(pieces[i/8].base,i%8));}
            pieces[i/8].nodes[i%8]=id;
        }
        // Multi-source flood through material faces. An unsupported node takes
        // a single trace from its nearest well-filled host (also at interfaces).
        std::queue<int> queue;
        std::vector<int> host(pieces.size(),-1),depth(pieces.size()),support(nodes.size(),-1);
        for(int i=0;i<int(pieces.size());i++){
            require(pieces[i].fraction<=1+1e-9,"overfilled fragment");
            if(!extend || pieces[i].fraction>=threshold){queue.push(i);host[i]=i;}
        }
        while(!queue.empty()){
            int i=queue.front();queue.pop();
            for(int k:pieces[i].nodes)if(support[k]<0)support[k]=host[i];
            for(int j:pieces[i].adjacent)if(host[j]<0){
                host[j]=host[i];depth[j]=depth[i]+1;
                maxDepth=std::max(maxDepth,depth[j]);queue.push(j);
            }
        }
        weights.resize(nodes.size());
        for(int i=0;i<int(nodes.size());i++){
            require(support[i]>=0,"no material support");
            auto& p=pieces[support[i]];
            Vec local;
            for(int d=0;d<3;d++)local[d]=nodes[i][d]-p.base[d];
            for(int k=0;k<8;k++){
                double w=shape(local,k);
                if(w)weights[i].push_back({p.nodes[k],w});
            }
            constrained+=weights[i].size()>1;
        }
    }
    Vector prolong(const Vector& x) const {
        Vector result(nodes.size());
        for(size_t i=0;i<nodes.size();i++)for(auto [j,w]:weights[i])add(result[i],x.at(j),w);
        return result;
    }
    Vector restrictForce(const Vector& f) const {
        Vector result(nodes.size());
        for(size_t i=0;i<nodes.size();i++)for(auto [j,w]:weights[i])add(result[j],f.at(i),w);
        return result;
    }
};

inline Matrix stress(const Piece& p,const Vector& u,Vec local){
    Matrix g{},s{};
    for(int i=0;i<8;i++){
        Vec grad;
        shape(local,i,&grad);
        for(int d=0;d<3;d++)add(g[d],grad,u[p.nodes[i]][d]);
    }
    double tr=g[0][0]+g[1][1]+g[2][2];
    for(int i=0;i<3;i++)for(int j=0;j<3;j++)
        s[i][j]=mu*(g[i][j]+g[j][i])+(i==j?lambda*tr:0);
    return s;
}
inline constexpr double gauss[]={.1127016653792583,.5,.8872983346207417};
inline constexpr double weight[]={5./18,4./9,5./18};
// Exact through total degree three (affine stress times quadratic gradients).
// General Q1 stiffness products can be quartic and require a higher rule.
inline Vector patchForce(const solid::Volume& v,const Grid& grid,const Vector& master){
    auto u=grid.prolong(master);
    Vector f(grid.nodes.size());
    for(size_t m=0;m<v.cells.size();m++){
        auto& p=grid.pieces[grid.owner[m]];
        auto t=v.cells[m];
        Vec a=v.points[t[0]],b=layer::minus(v.points[t[1]],a),
            c=layer::minus(v.points[t[2]],a),d=layer::minus(v.points[t[3]],a);
        double jac=.001*layer::dot(b,layer::cross(c,d));
        for(int j=0;j<3;j++)a[j]=(a[j]+1)*34.5-p.base[j];
        for(int i=0;i<3;i++)for(int j=0;j<3;j++)for(int k=0;k<3;k++){
            double r=gauss[i],s=gauss[j],z=gauss[k];
            double w=jac*weight[i]*weight[j]*weight[k]*(1-r)*(1-r)*(1-s);
            Vec local=a;
            add(local,b,34.5*r);add(local,c,34.5*(1-r)*s);add(local,d,34.5*(1-r)*(1-s)*z);
            auto sigma=stress(p,u,local);
            for(int l=0;l<8;l++){
                Vec grad;
                shape(local,l,&grad);
                for(int axis=0;axis<3;axis++)f[p.nodes[l]][axis]+=w*layer::dot(sigma[axis],grad);
            }
        }
    }
    return grid.restrictForce(f);
}
}
