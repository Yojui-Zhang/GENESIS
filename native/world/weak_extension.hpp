// WF3b-6a opt-in. Linear, quasistatic, synthetic solid. Never modifies the production grid.
#pragma once
#include "elastic3.hpp"
#include <limits>
#include <tuple>

namespace sandbox::weak6 {
using namespace background;
using elastic3::Block;
using elastic3::inner;
using Row=std::vector<std::pair<int,double>>;
using Face=solid::Face;
using Tet=solid::Tet;

struct Domain {
    solid::Volume v;                     // original asset-unit vertices, original ordered material IDs
    std::vector<int> mat,outer;          // per original tet; -1 iff its base is internal
    int surfaceCount=0,objVertices=0;
};

inline int side(Index v){return v[1]<=22?-1:v[1]>=47?1:0;}
inline bool span(const Piece& p){return p.base[1]>=22&&p.base[1]<=46;}
inline bool self(const Row& r,int i){return r.size()==1&&r.front().first==i&&r.front().second==1.;}
inline double norm(const Vec& v){return std::sqrt(layer::dot(v,v));}
inline bool finite(const Vec& v){return std::isfinite(v[0])&&std::isfinite(v[1])&&std::isfinite(v[2]);}

// Certify orientation and incidence on original material vertex IDs, not coordinates.
// A boundary ID is an independent original OBJ face ID when supplied; synthetic
// outer faces receive consecutive IDs in original tet order. Never read a displacement.
inline void certify(Domain& d,const std::map<Face,int>* original=nullptr){
    const auto& v=d.v;
    require(d.mat.size()==v.cells.size()&&!v.cells.empty()&&v.cells.size()<=200000&&v.points.size()<=200000,
            "invalid geometry size");
    for(auto p:v.points)require(finite(p),"nonfinite point");
    struct Inc {int first=-1,count=0;Face oriented{};};
    std::map<std::pair<int,Face>,Inc> graph;
    d.outer.assign(v.cells.size(),-1);d.surfaceCount=0;
    for(size_t i=0;i<v.cells.size();i++){
        auto t=v.cells[i];auto ids=t;std::sort(ids.begin(),ids.end());
        require(ids[0]>=0&&size_t(ids[3])<v.points.size()&&std::adjacent_find(ids.begin(),ids.end())==ids.end()
                &&d.mat[i]>=0,"invalid original ids");
        Face f={t[1],t[2],t[3]};
        auto a=layer::minus(v.points[t[1]],v.points[t[0]]);
        double det=layer::dot(a,solid::normal(v.points,f));
        require(std::isfinite(det)&&det>0.,"nonpositive tetrahedron");
        Face key=f;std::sort(key.begin(),key.end());
        auto& hit=graph[{d.mat[i],key}];auto ori=solid::oriented(f);
        if(hit.count++==0){hit.first=int(i);hit.oriented=ori;}
        else require(hit.count==2&&solid::opposite(hit.oriented)==ori&&v.cells[hit.first][0]!=t[0],
                     "nonmanifold or same-directed material face");
    }
    for(auto& x:graph)if(x.second.count==1)d.outer[x.second.first]=-2;
    std::set<int> used;
    for(size_t i=0;i<v.cells.size();i++)if(d.outer[i]==-2){
        int id=d.surfaceCount++;
        if(original){
            auto t=v.cells[i];auto f=solid::oriented({t[1],t[2],t[3]});
            auto where=original->find(f);require(where!=original->end(),"source boundary changed");id=where->second;
        }
        require(used.insert(id).second,"duplicate external face");d.outer[i]=id;
    }
    require(!original||used.size()==original->size(),"lost original face");
}

// The old Grid knows vertex-ID faces but not material classes. Disjoint ID
// namespaces per material preserve all genuine neighbors without welding an interface.
inline solid::Volume separated(const Domain& d){
    solid::Volume out;
    std::map<std::pair<int,int>,int> ids;
    for(size_t k=0;k<d.v.cells.size();k++){
        Tet t=d.v.cells[k];
        for(auto& i:t){
            auto [it,newID]=ids.emplace(std::make_pair(d.mat[k],i),int(out.points.size()));
            if(newID)out.points.push_back(d.v.points.at(i));
            i=it->second;
        }
        out.cells.push_back(t);
    }
    return out;
}

struct MapInfo {
    std::vector<int> apex,material,nodeMat,host,depth;
    std::vector<bool> healthy,gripped;
    std::vector<std::vector<int>> incidence;
    int changed=0,protectedWeak=0,fullFree=0,masterFree=0,maxDepth=0;
};

inline MapInfo info(const Domain& d,const Grid& g){
    MapInfo m;
    size_t n=g.nodes.size(),s=g.pieces.size();
    m.apex.assign(s,-1);m.material.assign(s,-1);m.nodeMat.assign(n,-1);
    m.host.assign(n,-1);m.depth.assign(n,-1);m.healthy.assign(n,false);
    m.gripped.resize(n);m.incidence.resize(n);
    for(size_t k=0;k<d.v.cells.size();k++){
        int p=g.owner.at(k);
        if(m.apex[p]<0){m.apex[p]=d.v.cells[k][0];m.material[p]=d.mat[k];}
        require(m.apex[p]==d.v.cells[k][0]&&m.material[p]==d.mat[k],"mixed material fragment");
    }
    for(size_t p=0;p<s;p++)for(int i:g.pieces[p].nodes){
        require(m.nodeMat[i]==-1||m.nodeMat[i]==m.material[p],"material node alias");
        m.nodeMat[i]=m.material[p];m.incidence[i].push_back(int(p));
        if(g.pieces[p].fraction>=.10)m.healthy[i]=true;
    }
    for(size_t i=0;i<n;i++){
        m.gripped[i]=side(g.nodes[i])!=0;
        if(!m.gripped[i])m.fullFree+=3;
        if(m.gripped[i]&&!m.healthy[i])m.protectedWeak++;
    }
    return m;
}

inline Row trace(const Grid& g,int node,int host){
    auto& p=g.pieces[host];Vec q{};
    for(int d=0;d<3;d++)q[d]=g.nodes[node][d]-p.base[d];
    Row r;
    for(int a=0;a<8;a++){double w=shape(q,a);if(w)r.push_back({p.nodes[a],w});}
    return r;
}

inline void validate(const Grid& g,const MapInfo& m){
    for(size_t i=0;i<g.nodes.size();i++){
        auto& row=g.weights[i];require(!row.empty(),"missing parent");std::set<int> seen;
        bool identity=self(row,int(i));Vec affine{};double sum=0;
        if(m.gripped[i]||m.healthy[i])require(identity,"modified protected master");
        for(auto [j,w]:row){
            require(j>=0&&size_t(j)<g.nodes.size()&&std::isfinite(w)&&w!=0&&seen.insert(j).second,
                    "invalid or repeated parent");
            require(m.nodeMat[j]==m.nodeMat[i]&&self(g.weights[j],j),"foreign or cyclic parent");
            if(!identity)require(m.healthy[j]&&!m.gripped[j],"unhealthy or gripped donor");
            sum+=w;
            for(int d=0;d<3;d++)affine[d]+=w*g.nodes[j][d];
        }
        require(std::abs(sum-1)<=1e-12,"partition of unity");
        for(int d=0;d<3;d++)require(std::abs(affine[d]-g.nodes[i][d])<=1e-10,"affine reproduction");
    }
}

inline MapInfo project(const Domain& d,Grid& g,bool enabled){
    auto m=info(d,g);
    // A is the full original independent lattice. B replaces only selected rows.
    for(size_t i=0;i<g.nodes.size();i++)g.weights[i]={{int(i),1.}};
    std::vector<int> mark(g.pieces.size(),-1);
    if(enabled)for(size_t i=0;i<g.nodes.size();i++){
        if(m.healthy[i]||m.gripped[i])continue;
        std::vector<int> frontier;
        for(int p:m.incidence[i])if(span(g.pieces[p])){frontier.push_back(p);mark[p]=int(i);}
        for(int depth=0;!frontier.empty()&&m.host[i]<0;depth++){
            std::sort(frontier.begin(),frontier.end());
            for(int p:frontier){
                auto& b=g.pieces[p];
                if(b.fraction<.10)continue;
                Row r=trace(g,int(i),p);
                if(std::all_of(r.begin(),r.end(),[&](auto j){return m.healthy[j.first]&&!m.gripped[j.first]&&
                        m.nodeMat[j.first]==m.nodeMat[i];})){
                    require(!self(r,int(i)),"weak row was already a healthy master");
                    g.weights[i]=r;m.host[i]=p;m.depth[i]=depth;m.changed++;
                    m.maxDepth=std::max(m.maxDepth,depth);break;
                }
            }
            if(m.host[i]<0){
                std::vector<int> next;
                for(int p:frontier)for(int q:g.pieces[p].adjacent){
                    if(mark[q]==int(i)||!span(g.pieces[q])||m.material[q]!=m.nodeMat[i])continue;
                    mark[q]=int(i);next.push_back(q);
                }
                frontier.swap(next);
            }
        }
        require(m.host[i]>=0,"no legal strong host");
    }
    m.masterFree=m.fullFree-3*m.changed;g.constrained=m.changed;g.maxDepth=m.maxDepth;
    validate(g,m);return m;
}

inline Vector fullInternal(const Grid& g,const std::vector<Block>& k,const Vector& u){
    Vector f(u.size());
    for(size_t e=0;e<k.size();e++){
        const auto& nn=g.pieces[e].nodes;double local[24];
        for(int j=0;j<24;j++)local[j]=u[nn[j/3]][j%3];
        for(int i=0;i<24;i++){
            double t=0;for(int j=0;j<24;j++)t+=k[e][i][j]*local[j];
            f[nn[i/3]][i%3]+=t;
        }
    }
    return f;
}

struct Sol {
    Vector u,internal,external; // reconstructed all-node values, not the reduced coefficients
    double residual=0,direct=0,energy=0,reaction=0,balance=0,workError=0;int steps=0;
};

inline Sol solve(const Grid& g,const MapInfo& m,const std::vector<Block>& k,const Vector& external,double amp){
    size_t n=g.nodes.size();
    require(k.size()==g.pieces.size()&&external.size()==n,"invalid force or matrix shape");
    Vector coeff(n),diag(n),z(n),p(n);
    auto free=[&](Vector& x){for(size_t i=0;i<n;i++)if(m.gripped[i]||!self(g.weights[i],int(i)))x[i]={};};
    auto act=[&](const Vector& x){return g.restrictForce(fullInternal(g,k,g.prolong(x)));};
    for(size_t e=0;e<k.size();e++)for(int j=0;j<24;j++)
        for(auto [c,w]:g.weights[g.pieces[e].nodes[j/3]])diag[c][j%3]+=w*w*k[e][j][j];
    for(size_t i=0;i<n;i++)if(m.nodeMat[i]==0&&m.gripped[i])coeff[i][1]=side(g.nodes[i])*amp;
    auto f=g.restrictForce(external),r=act(coeff);
    for(size_t i=0;i<n;i++)add(r[i],f[i],-1);
    free(r);const double init=inner(r,r);double prev=0;Sol s;
    require(std::isfinite(init),"nonfinite initial residual");
    while(inner(r,r)>init*1e-22){
        require(s.steps++<2500,"iteration limit");
        for(size_t i=0;i<n;i++)for(int j=0;j<3;j++)
            z[i][j]=diag[i][j]>0?r[i][j]/diag[i][j]:0;
        double rz=inner(r,z);require(std::isfinite(rz)&&rz>0,"invalid preconditioned norm");
        for(size_t i=0;i<n;i++)for(int j=0;j<3;j++)p[i][j]=z[i][j]+(prev?rz/prev:0)*p[i][j];
        auto q=act(p);free(q);double den=inner(p,q);require(den>0&&std::isfinite(den),"nonpositive direction");
        double step=rz/den;
        for(size_t i=0;i<n;i++){add(coeff[i],p[i],-step);add(r[i],q[i],-step);}
        prev=rz;
    }
    s.u=g.prolong(coeff);s.internal=fullInternal(g,k,s.u);s.external=external;
    Vector raw=s.internal;for(size_t i=0;i<n;i++)add(raw[i],external[i],-1);
    auto constrained=g.restrictForce(raw);
    Vec sum{};double clampWork=0;
    for(size_t i=0;i<n;i++){
        require(finite(s.u[i])&&finite(s.internal[i])&&finite(external[i]),"nonfinite solution");
        add(sum,external[i],1.);
        if(m.gripped[i]){
            Vec target{0.,m.nodeMat[i]==0?side(g.nodes[i])*amp:0.,0.};
            require(s.u[i]==target,"fixed material node drift");
            clampWork+=layer::dot(coeff[i],constrained[i]);add(sum,constrained[i],1.);
            if(side(g.nodes[i])>0&&m.nodeMat[i]==0)s.reaction+=constrained[i][1];
            raw[i]={};
        }
    }
    free(constrained);
    s.residual=std::sqrt(inner(constrained,constrained)/(init?init:1.));
    s.direct=std::sqrt(inner(raw,raw)/(init?init:1.));
    s.energy=.5*inner(s.u,s.internal);
    s.workError=std::abs(s.energy-.5*(clampWork+inner(s.u,external)))/(s.energy?s.energy:1.);
    s.balance=norm(sum)/(std::abs(s.reaction)>0?std::abs(s.reaction):1.);
    for(double v:{s.residual,s.direct,s.energy,s.reaction,s.workError,s.balance})require(std::isfinite(v),"nonfinite metric");
    require(s.residual<=1e-8&&s.energy>=0&&s.workError<=1e-6&&s.balance<=1e-6,"equilibrium failed");
    return s;
}

// Integrate prescribed constant stress on true, outward SIDE faces of the central
// material interval, not on clamp layers or hole surfaces. No K or manufactured u enters.
inline Vector traction(const Domain& d,const Grid& g,bool manufactured,double eps){
    Vector f(g.nodes.size());if(!manufactured)return f;
    for(size_t j=0;j<d.v.cells.size();j++){
        if(d.outer[j]<0||d.mat[j]!=0)continue;
        const auto& b=g.pieces[g.owner[j]];if(!span(b))continue;
        auto t=d.v.cells[j];Face face={t[1],t[2],t[3]};auto n=solid::normal(d.v.points,face);
        if(std::abs(n[1])>1e-12*norm(n))continue;
        Vec tx{n[0]*lambda*eps,0.,n[2]*lambda*eps};
        for(int k=0;k<3;k++){
            Vec point{};
            for(int l=0;l<3;l++)add(point,d.v.points[face[l]],l==k?2./3:1./6);
            Vec q{};for(int axis=0;axis<3;axis++)q[axis]=(point[axis]+1)*34.5-b.base[axis];
            for(int a=0;a<8;a++)add(f[b.nodes[a]],tx,(.01/6.)*shape(q,a));
        }
    }
    return f;
}
} // namespace sandbox::weak6
