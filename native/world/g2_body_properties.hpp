#pragma once
#include "bore.hpp"
#include <queue>
#include <map>
#include <optional>
namespace g2_mass {
using B=QByteArray;using sandbox::require;using P=sandbox::Properties;
using M=std::array<Vec,3>;
inline B canon(const Mesh&mesh){B d("GENESIS.g2.triangular-body.shape.v1");QDataStream out(&d,QIODevice::Append);out<<qint64(mesh.points.size())<<qint64(mesh.faces.size());
    for(const auto&v:mesh.points){for(double x:v){require(std::isfinite(x),"nonfinite vertex");out<<(x==0.?0.:x);}}
    for(auto f:mesh.faces){for(int i:f)out<<qint32(i);}return sandbox::hash(d);}
struct Topology{int vertices,faces,edges,components;};
inline Topology closure(const Mesh&m){
    std::map<std::pair<int,int>,std::vector<std::pair<int,int>>> edges;
    for(size_t i=0;i<m.faces.size();++i){auto f=m.faces[i];auto e=layer::minus(m.points.at(f[1]),m.points.at(f[0])),g=layer::minus(m.points.at(f[2]),m.points.at(f[0]));
        auto s=layer::cross(e,g);require(layer::dot(s,s)>=1e-24,"degenerate body surface");for(int k=0;k<3;k++){int a=f[k],b=f[(k+1)%3];edges[{std::min(a,b),std::max(a,b)}].push_back({int(i),a<b?1:-1});}}
    std::vector<std::vector<int>> adj(m.faces.size());for(const auto&it:edges){auto&v=it.second;require(v.size()==2&&v[0].second==-v[1].second,"open or inconsistent body edge");
        adj[v[0].first].push_back(v[1].first);adj[v[1].first].push_back(v[0].first);}
    std::vector<bool> seen(m.faces.size());int groups=0;for(size_t i=0;i<m.faces.size();++i)if(!seen[i]){
        std::queue<int> q;q.push(int(i));seen[i]=true;++groups;while(!q.empty()){int x=q.front();q.pop();for(int j:adj[x])if(!seen[j]){seen[j]=true;q.push(j);}}}
    return {int(m.points.size()),int(m.faces.size()),int(edges.size()),groups};}
struct Part{B role,raw,transform,shape,report,scale_source;double scale=1;};
inline B packed(std::initializer_list<B>a){B d;for(const auto&s:a){B len;QDataStream out(&len,QIODevice::WriteOnly);out<<quint32(s.size());d+=len;d+=s;}return d;}
inline B tag(const Part&p){return sandbox::hash(packed({p.role,p.raw,p.transform,p.shape,p.report,p.scale_source,B::number(p.scale,'g',17)}));}
inline B geometry(const Part&registered,const Part&claim){
    if(registered.role!=claim.role)return "DENY_ROLE";
    if(registered.raw!=claim.raw||registered.report!=claim.report)return "DENY_SOURCE";
    if(registered.transform!=claim.transform||registered.shape!=claim.shape)return "DENY_SHAPE_TRANSFORM";
    if(registered.scale_source.isEmpty()||registered.scale_source!=claim.scale_source||registered.scale!=claim.scale||!std::isfinite(claim.scale)||claim.scale<=0)return "DENY_SCALE";
    return "GEOMETRY_ONLY";}
struct Material{B bound_part,source;double uniform_density;};
struct Eligibility{B response;std::optional<double> conditional_mass;};
// A material authority is independent of appearance/geometry and is absent for the frozen pin.
inline Eligibility eligibility(const Part&registered,const Part&claim,double volume,const std::optional<Material>&authority,const B&asserted_source={}){
    auto a=geometry(registered,claim);if(a!="GEOMETRY_ONLY")return {a,{}};
    if(!authority)return {asserted_source.isEmpty()?"UNKNOWN_MASS_DENY_IMPULSE":"DENY_UNTRUSTED_MATERIAL",{}};
    auto m=*authority;if(m.source.isEmpty()||m.source!=asserted_source||m.bound_part!=tag(registered)||!std::isfinite(m.uniform_density)||m.uniform_density<=0||
        !(volume>0)||!std::isfinite(volume))return {"DENY_MATERIAL_OR_BINDING",{}};
    require(volume>0&&std::isfinite(volume*m.uniform_density),"invalid conditional mass");return {"CONDITIONAL_UNIFORM_PARAMETER_ONLY",volume*m.uniform_density};}
} // namespace g2_mass
