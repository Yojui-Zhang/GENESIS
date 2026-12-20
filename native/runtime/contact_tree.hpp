#pragma once

#include "rigid.hpp"
#include "contact.hpp"
#include <numeric>

// Internal narrow phase for closed orientable triangle meshes. All numerical
// tolerances are absolute in the asset frame after the normalization in audit().
namespace contact::detail {
using namespace layer;
using Tri = std::array<Vec,3>;
constexpr double eps = 2.e-10;

inline Vec scaled(Vec a,double s) { for(double& c:a)c*=s; return a; }
inline Vec plus(Vec a,const Vec& b) { for(int d=0;d<3;++d)a[d]+=b[d]; return a; }
inline double length(Vec a) { return std::sqrt(dot(a,a)); }
inline Vec normal(const Tri& t) { return cross(minus(t[1],t[0]),minus(t[2],t[0])); }
inline Vec center(const Tri& t) { return scaled(plus(plus(t[0],t[1]),t[2]),1./3); }
inline Vec inverse(const Rigid& transform,const Vec& p) {
    Vec out{},q=minus(p,transform.translation);
    for(int i=0;i<3;++i)for(int d=0;d<3;++d)out[d]+=transform.rows[i][d]*q[i];
    return out;
}
struct Work {
    const Options& opt;
    long long tests=0;
    int probes=0;
    void tick() {
        if(tests>=opt.max_tests)throw std::length_error("collision test budget exhausted");
        ++tests;
    }
};
struct Box {
    Vec lo{1.e100,1.e100,1.e100},hi{-1.e100,-1.e100,-1.e100};
    void extend(const Vec& p) {
        for(int d=0;d<3;++d){lo[d]=std::min(lo[d],p[d]);hi[d]=std::max(hi[d],p[d]);}
    }
    bool apart(const Box& b,double margin) const {
        for(int d=0;d<3;++d)if(lo[d]>b.hi[d]+margin || hi[d]<b.lo[d]-margin)return true;
        return false;
    }
    double squared(const Vec& p) const {
        double out=0;
        for(int d=0;d<3;++d){
            double q=std::max({0.,lo[d]-p[d],p[d]-hi[d]});
            out+=q*q;
        }
        return out;
    }
    bool ray(const Vec& p,const Vec& inv) const {
        double a=0,b=1.e100;
        for(int d=0;d<3;++d){
            double u=(lo[d]-eps-p[d])*inv[d],v=(hi[d]+eps-p[d])*inv[d];
            a=std::max(a,std::min(u,v)); b=std::min(b,std::max(u,v));
        }
        return a<=b;
    }
};
inline bool gap(const Tri& a,const Tri& b,const Vec& axis,double margin) {
    const double m2=dot(axis,axis);
    if(m2<1.e-44)return false;
    double x=dot(a[0],axis),y=dot(a[1],axis),z=dot(a[2],axis);
    double u=dot(b[0],axis),v=dot(b[1],axis),w=dot(b[2],axis);
    double g=std::max(std::min({x,y,z})-std::max({u,v,w}),std::min({u,v,w})-std::max({x,y,z}));
    return g>margin*std::sqrt(m2);
}
// A separating projection with gap > travel is a conservative bound.
// Failure to find one is not by itself proof of penetration.
inline bool overlap(const Tri& a,const Tri& b,double margin) {
    Tri e{},f{};
    for(int i=0;i<3;++i) {
        if(std::min({a[0][i],a[1][i],a[2][i]})>std::max({b[0][i],b[1][i],b[2][i]})+margin ||
           std::min({b[0][i],b[1][i],b[2][i]})>std::max({a[0][i],a[1][i],a[2][i]})+margin)return false;
        e[i]=minus(a[(i+1)%3],a[i]); f[i]=minus(b[(i+1)%3],b[i]);
    }
    const auto n=cross(e[0],e[1]),m=cross(f[0],f[1]);
    if(gap(a,b,n,margin) || gap(a,b,m,margin))return false;
    for(int i=0;i<3;++i) {
        if(gap(a,b,cross(n,e[i]),margin) || gap(a,b,cross(m,f[i]),margin))return false;
        for(auto edge:f)if(gap(a,b,cross(e[i],edge),margin))return false;
    }
    return true;
}
inline bool straddles(const Tri& a,const Tri& b) {
    auto n=normal(b);
    double h=eps*length(n);
    bool up=false,down=false;
    for(auto p:a){
        double q=dot(minus(p,b[0]),n);
        up|=q>h;down|=q< -h;
    }
    return up && down;
}
inline bool sliceInterior(const Tri& a,const Tri& b,const Vec& axis,double& lo,double& hi) {
    // Intersection of the open face a with b's plane, projected onto their line.
    const Vec n=normal(b);
    double t[3];
    for(int i=0;i<3;++i)t[i]=dot(n,minus(a[i],b[0]));
    double l=1.e100,h=-1.e100;
    for(int i=0;i<3;++i){
        int j=(i+1)%3;
        if((t[i]<=0 && t[j]>=0) || (t[i]>=0 && t[j]<=0)){
            double w=t[i]==t[j]?0.:t[i]/(t[i]-t[j]);
            double s=dot(plus(a[i],scaled(minus(a[j],a[i]),w)),axis);
            l=std::min(l,s);h=std::max(h,s);
        }
    }
    lo=std::max(lo,l);hi=std::min(hi,h);
    return hi>lo+eps;
}
inline bool crossing(const Tri& a,const Tri& b) {
    if(!straddles(a,b)||!straddles(b,a))return false;
    auto d=cross(normal(a),normal(b));
    double n=length(d);
    if(n==0)return false;
    d=scaled(d,1./n);
    double lo=-1.e100,hi=1.e100;
    return sliceInterior(a,b,d,lo,hi)&&sliceInterior(b,a,d,lo,hi);
}
inline bool coincidentInterior(const Tri& a,const Tri& b) {
    Vec x=normal(a),y=normal(b);
    double n=length(x),m=length(y);
    if(dot(x,y)<=0 || length(cross(x,y))>1.e-9*n*m)return false;
    for(auto v:b)if(std::abs(dot(x,minus(v,a[0])))>eps*n)return false;
    for(int i=0;i<3;i++){
        if(gap(a,b,cross(x,minus(a[(i+1)%3],a[i])),-eps) ||
           gap(a,b,cross(y,minus(b[(i+1)%3],b[i])),-eps))return false;
    }
    return true;
}
inline double distance2(const Vec& p,const Tri& t) {
    const Vec n=normal(t),r=minus(p,t[0]);
    bool inner=true;
    double best=1.e100;
    for(int i=0;i<3;++i){
        Vec a=minus(p,t[i]),b=minus(t[(i+1)%3],t[i]);
        inner&=dot(cross(b,a),n)>=0;
        Vec v=minus(a,scaled(b,std::clamp(dot(a,b)/dot(b,b),0.,1.)));
        best=std::min(best,dot(v,v));
    }
    return inner ? dot(r,n)*dot(r,n)/dot(n,n) : best;
}

class Tree {
    struct Node {
        Box box;
        int first=0,last=0,left=-1,right=-1;
        int size()const {return last-first;}
    };
    std::vector<Node> nodes;
    std::vector<int> indices;
    int build(int first,int last) {
        int id=int(nodes.size());
        nodes.emplace_back();
        nodes[id].first=first;nodes[id].last=last;
        if(last-first>6){
            Box bounds;
            for(int i=first;i<last;++i)bounds.extend(center(tri(indices[i])));
            Vec sizes=minus(bounds.hi,bounds.lo);
            int d=int(std::max_element(sizes.begin(),sizes.end())-sizes.begin());
            int mid=first+(last-first)/2;
            std::nth_element(indices.begin()+first,indices.begin()+mid,indices.begin()+last,[&](int a,int b){
                const auto& u=mesh.faces[a];const auto& v=mesh.faces[b];const auto& p=mesh.points;
                auto x=p[u[0]][d]+p[u[1]][d]+p[u[2]][d],y=p[v[0]][d]+p[v[1]][d]+p[v[2]][d];
                return x!=y?x<y:a<b;
            });
            int l=build(first,mid),r=build(mid,last);
            nodes[id].left=l;nodes[id].right=r;
        }
        return id;
    }
    void closest(int i,Vec p,double& best,Work& work) const {
        const Node& n=nodes[i];
        if(n.box.squared(p)>=best)return;
        if(n.left<0) {
            for(int k=n.first;k<n.last;++k){
                work.tick();
                best=std::min(best,distance2(p,tri(indices[k])));
            }
        } else {
            int l=n.left,r=n.right;
            if(nodes[l].box.squared(p)>nodes[r].box.squared(p))std::swap(l,r);
            closest(l,p,best,work);closest(r,p,best,work);
        }
    }
    // An exact hit on an edge/vertex is retried along another ray instead of
    // counting both adjacent triangles. No even/odd inference from a grazed edge.
    int ray(int i,Vec p,Vec d,Vec inv,Work& work) const {
        const Node& n=nodes[i];
        if(!n.box.ray(p,inv))return 0;
        if(n.left>=0){
            int a=ray(n.left,p,d,inv,work);
            if(a<0)return -1;
            int b=ray(n.right,p,d,inv,work);
            return b<0?-1:a+b;
        }
        int count=0;
        for(int k=n.first;k<n.last;++k) {
            work.tick();
            auto t=tri(indices[k]);
            Vec e=minus(t[1],t[0]),f=minus(t[2],t[0]),h=cross(d,f),s=minus(p,t[0]);
            double det=dot(h,e);
            if(std::abs(det)<1.e-13*length(cross(e,f))) {
                if(std::abs(dot(cross(e,f),s))<eps*length(cross(e,f)))return -1;
                continue;
            }
            double u=dot(s,h)/det;
            if(u< -eps||u>1+eps)continue;
            auto q=cross(s,e);
            double v=dot(d,q)/det;
            if(v< -eps||u+v>1+eps)continue;
            double z=dot(f,q)/det;
            if(z<=0)continue;
            if(u<=eps || v<=eps || u+v>=1-eps)return -1;
            ++count;
        }
        return count;
    }
public:
    Mesh mesh;
    std::vector<Vec> rest;
    std::vector<int> roots;
    Tree()=default;
    // Approximate available thickness near a surface point. Restrict the
    // search to faces oriented against the local outward normal. This limits
    // a proposed step, never replaces a subsequent full intersection query.
    double oppositeSquared(const Vec& p,const Vec& outward,double limit,Work& work,int i=0)const{
        const auto& node=nodes[i];
        if(node.box.squared(p)>=limit)return limit;
        if(node.left>=0){
            limit=oppositeSquared(p,outward,limit,work,node.left);
            return oppositeSquared(p,outward,limit,work,node.right);
        }
        for(int k=node.first;k<node.last;++k){
            work.tick();
            Tri t=tri(indices[k]);
            Vec n=normal(t);
            if(dot(n,outward)<-.32*length(n))
                limit=std::min(limit,distance2(p,t));
        }
        return limit;
    }
    void vertexFans(bool sheet) const {
        // An edge-manifold mesh can still have two disjoint vertex fans
        // sharing a single index. Such a pinched solid has no valid local side.
        std::vector<int> first(mesh.points.size(),-1),degree(mesh.points.size());
        std::unordered_map<uint64_t,int> next;
        next.reserve(3*mesh.faces.size());
        auto key=[](int a,int b){return (uint64_t(a)<<32)|uint32_t(b);};
        for(auto f:mesh.faces)for(int j=0;j<3;++j){
            int a=f[j],b=f[(j+1)%3];
            ++degree[a];first[a]=b;
            next.emplace(key(a,b),f[(j+2)%3]);
        }
        // For a boundary vertex start at the unique outgoing unpaired edge.
        // Walking the entire chain also rules out a second fan sharing the vertex.
        std::vector<bool> open(first.size());
        if(sheet)for(auto f:mesh.faces)for(int j=0;j<3;++j){
            int a=f[j],b=f[(j+1)%3];
            if(!next.count(key(b,a))){
                check(!open[a],"multiple open fans");
                first[a]=b;open[a]=true;
            }
        }
        for(int i=0;i<int(first.size());++i){
            int n=0,k=first[i];
            check(k>=0,"orphan vertex");
            do {
                k=next.at(key(i,k));
                ++n;
            }while(k!=first[i] && n<degree[i]);
            check(n==degree[i] && (open[i]?!next.count(key(i,k)):k==first[i]),"non-manifold vertex");
        }
    }
    void init(bool sheet=false){
        check(!mesh.points.empty()&&!mesh.faces.empty(),"empty collision link");
        auto boundary=validate(mesh,sheet);
        check(!sheet || boundary>0,"expected open sheet link");
        vertexFans(sheet);
        std::vector<int> parents(mesh.points.size());
        std::iota(parents.begin(),parents.end(),0);
        auto root=[&](int i){
            while(parents[i]!=i){parents[i]=parents[parents[i]];i=parents[i];}
            return i;
        };
        for(auto f:mesh.faces) {
            parents[root(f[1])]=root(f[0]);parents[root(f[2])]=root(f[0]);
        }
        for(int i=0;i<int(parents.size());++i){
            if(root(i)==i)roots.push_back(i);
        }
        indices.resize(mesh.faces.size());
        std::iota(indices.begin(),indices.end(),0);
        nodes.reserve(indices.size()/2+1);
        build(0,int(indices.size()));refit();
    }
    void refit() {
        for(auto it=nodes.rbegin();it!=nodes.rend();++it){
            Node& n=*it;n.box=Box{};
            if(n.left<0) {
                for(int k=n.first;k<n.last;++k)
                    for(auto j:mesh.faces[indices[k]])n.box.extend(mesh.points[j]);
            }else{
                n.box=nodes[n.left].box;n.box.extend(nodes[n.right].box.lo);n.box.extend(nodes[n.right].box.hi);
            }
        }
    }
    Tri tri(int f)const{
        const auto& v=mesh.faces[f];
        return {mesh.points[v[0]],mesh.points[v[1]],mesh.points[v[2]]};
    }
    double signedDistance(Vec p,double maximum,Work& work)const{
        double best=maximum*maximum;closest(0,p,best,work);
        if(best<=eps*eps)return 0.;
        if(nodes[0].box.squared(p)>eps*eps)return std::sqrt(best);
        for(Vec d:{Vec{1.,.3145349261,.7932473612},Vec{-.87903172,1.,.3620363},
                   Vec{.634762361,-.1337153,1.},Vec{-.416175,-.827621,-1.}}) {
            Vec inv{1./d[0],1./d[1],1./d[2]};
            auto count=ray(0,p,d,inv,work);
            if(count>=0)return (count%2?-1.:1.)*std::sqrt(best);
        }
        throw std::length_error("ambiguous solid membership");
    }
    double depth(Vec p,Work& work)const{
        if(nodes[0].box.squared(p)>eps*eps)return 0.;
        return std::max(0.,-signedDistance(p,1.e50,work));
    }
    template<class Visit>
    bool pairs(const Tree& other,double margin,Visit& visit,Work& work,int i=0,int j=0)const{
        auto& a=nodes[i];auto& b=other.nodes[j];
        if(a.box.apart(b.box,margin))return false;
        bool self=this==&other;
        if(self && i==j && a.left>=0){
            return pairs(other,margin,visit,work,a.left,a.left)||
                   pairs(other,margin,visit,work,a.right,a.right)||
                   pairs(other,margin,visit,work,a.left,a.right);
        }
        if(a.left>=0 && (b.left<0 || a.size()>=b.size()))
            return pairs(other,margin,visit,work,a.left,j)||pairs(other,margin,visit,work,a.right,j);
        if(b.left>=0)
            return pairs(other,margin,visit,work,i,b.left)||pairs(other,margin,visit,work,i,b.right);
        for(int l=a.first;l<a.last;++l)for(int r=(self&&i==j?l+1:b.first);r<b.last;++r) {
            work.tick();
            if(visit(indices[l],other.indices[r]))return true;
        }
        return false;
    }
};
} // namespace contact::detail
