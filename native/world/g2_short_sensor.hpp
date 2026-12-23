#pragma once
#include "bore.hpp"
#include <algorithm>
#include <limits>
namespace short_sensor {
using sandbox::require;
enum class Status:int { hit=1,unknown=2,no_hit=3,deny=4 };
constexpr double range=.5,near=1.e-10,area=1.e-14,bary=1.e-10,merge=1.e-9;
struct Measure{Status status;double metres=0;int unique_distances=0;};
inline Vec diff(const Vec&a,const Vec&b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
inline bool box(const Vec&a,const Vec&b,const Vec&c,const Vec&o){
    for(int k=0;k<3;++k){double l=std::min({a[k],b[k],c[k]}),u=std::max({a[k],b[k],c[k]});
        if(o[k]>u+near||o[k]+(k==0?range:0)<l-near)return false;}return true;}
inline Measure first(const Mesh&surface,const Vec&o){
    const Vec dir{1,0,0};std::vector<double> hits;bool ambiguous=false;
    for(auto f:surface.faces){const auto&a=surface.points.at(f[0]);const auto&b=surface.points.at(f[1]);const auto&c=surface.points.at(f[2]);
        const Vec e=diff(b,a),s=diff(c,a),h=layer::cross(dir,s),v=diff(o,a);const double det=layer::dot(e,h);
        if(std::abs(det)<=area){auto normal=layer::cross(e,s);const double norm=std::sqrt(layer::dot(normal,normal));
            if(box(a,b,c,o)&&std::abs(layer::dot(normal,v))<=near*norm)ambiguous=true;
            continue;}
        double u=layer::dot(v,h)/det;const Vec q=layer::cross(v,e);double w=layer::dot(dir,q)/det;
        if(u< -bary||w< -bary||u+w>1+bary)continue;
        double t=layer::dot(s,q)/det;if(std::abs(t)<=near){ambiguous=true;continue;}
        if(t>near&&t<=range)hits.push_back(t);}
    if(ambiguous)return {Status::unknown};
    if(hits.empty())return {Status::no_hit};
    std::sort(hits.begin(),hits.end());int distinct=1;double last=hits[0];for(double t:hits)if(t-last>merge){++distinct;last=t;}
    return {Status::hit,hits.front(),distinct};}
inline int mm(const Measure&m){return m.status==Status::hit?int(std::floor(1000*m.metres+.5)):65535;}
inline QByteArray encode(const Measure&m){int v=mm(m);QByteArray r(3,char(0));r[0]=char(m.status);r[1]=char(v>>8);r[2]=char(v);return r;}
} // namespace short_sensor
