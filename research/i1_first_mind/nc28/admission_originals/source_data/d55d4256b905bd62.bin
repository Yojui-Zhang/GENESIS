#pragma once
#include "layer_io.hpp"

namespace layer {
using Rotation=std::array<Vec,3>;
struct Rigid {
    Rotation rows{{{1,0,0},{0,1,0},{0,0,1}}};
    Vec translation{};
    Vec rotate(const Vec& x) const {
        return {dot(rows[0],x),dot(rows[1],x),dot(rows[2],x)};
    }
    Vec apply(const Vec& x) const {
        auto out=rotate(x);
        for(int i=0;i<3;++i) out[i]+=translation[i];
        return out;
    }
    Rigid times(const Rigid& local) const {
        Rigid out;
        out.translation=apply(local.translation);
        for(int i=0;i<3;++i) for(int j=0;j<3;++j) {
            const Vec col={local.rows[0][j],local.rows[1][j],local.rows[2][j]};
            out.rows[i][j]=dot(rows[i],col);
        }
        return out;
    }
};

inline double scalar(const Json::Value& v) {
    check(v.isNumeric() && std::abs(v.asDouble())<=1.e4,"invalid numeric parameter");
    return v.asDouble();
}
inline Vec vector(const Json::Value& a) {
    check(a.isArray() && a.size()==3,"expected a vector");
    return {scalar(a[0]),scalar(a[1]),scalar(a[2])};
}
inline Rigid hinge(const Json::Value& joint,double angle) {
    const auto& limit=joint["limit"];
    check(joint["type"]=="revolute" && limit.isArray() && limit.size()==2 &&
          scalar(limit[0])<=angle && angle<=scalar(limit[1]),"invalid hinge or joint limit");
    const auto pivot=vector(joint["pivot"]);
    Vec a=vector(joint["axis"]);
    const double norm=std::sqrt(dot(a,a));
    check(std::abs(norm-1.)<1.e-5,"expected unit axis");
    for(auto& c:a) c/=norm;
    const double s=std::sin(angle),c=std::cos(angle);
    Rigid out;
    for(int i=0;i<3;++i) {
        Vec e{};e[i]=1;
        auto r=cross(a,e);
        for(int j=0;j<3;++j)
            out.rows[j][i]=c*e[j]+s*r[j]+(1-c)*a[i]*a[j];
    }
    out.translation=minus(pivot,out.rotate(pivot));
    return out;
}

inline Json::Value loadJson(const fs::path& p) {
    check(fs::is_regular_file(p) && fs::file_size(p)<=1024*1024,"manifest size");
    std::ifstream in(p);
    Json::CharReaderBuilder opt;
    opt["rejectDupKeys"]=true;
    opt["failIfExtra"]=true;
    opt["stackLimit"]=64;
    Json::Value value;
    std::string error;
    check(Json::parseFromStream(opt,in,&value,&error) && value.isObject(),"invalid assembly JSON");
    return value;
}
} // namespace layer
