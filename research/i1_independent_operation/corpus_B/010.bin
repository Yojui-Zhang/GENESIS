#pragma once
#include "layer_io.hpp"

namespace binding {
struct Direction {
    Vec tangent, scene;
};

struct NormalAtlas {
    using Frame = std::array<double,7>; // scene N, T, handedness
    std::vector<Frame> frames;
    std::vector<unsigned char> pixels;
    size_t width=2048;
    // KHR_texture_transform, UV0, REPEAT only.
    double sx=1,sy=1,angle=0,dx=0,dy=0;

    static Vec unit(Vec v) {
        const double len=std::sqrt(layer::dot(v,v));
        layer::check(std::isfinite(len) && len>1e-12,"degenerate normal frame");
        for(auto& x:v) x/=len;
        return v;
    }

    // Only a disagreement between otherwise valid corners can be isolated.
    void validateFrames() const {
        for(const auto& f:frames) {
            layer::check(std::abs(f[6])==1,"invalid handedness");
            const Vec n=unit({f[0],f[1],f[2]});
            const Vec t=unit({f[3],f[4],f[5]});
            unit(layer::cross(n,t));
        }
    }

    bool coherent(const std::array<int,3>& face) const {
        return frames.at(face[0])[6]==frames.at(face[1])[6] &&
               frames.at(face[0])[6]==frames.at(face[2])[6];
    }

    Direction decode(const std::array<int,3>& face,double u,double v) const {
        Vec n{},t{},b{};
        for(auto vertex:face) {
            const auto& f=frames.at(vertex);
            layer::check(std::abs(f[6])==1 && f[6]==frames[face[0]][6],"invalid handedness");
            Vec normal{f[0],f[1],f[2]}, tangent{f[3],f[4],f[5]};
            auto bitangent=layer::cross(normal,tangent);
            for(int i=0;i<3;++i) {
                n[i]+=normal[i];
                t[i]+=tangent[i];
                b[i]+=bitangent[i]*f[6];
            }
        }
        n=unit(n); t=unit(t); b=unit(b);
        const double c=std::cos(angle),s=std::sin(angle);
        auto index=[this](double x) {
            layer::check(std::isfinite(x),"invalid UV transform");
            return size_t((x-std::floor(x))*width)%width;
        };
        const auto x=index(c*sx*u-s*sy*v+dx),y=index(s*sx*u+c*sy*v+dy);
        Vec local{},world{};
        for(int i=0;i<3;++i) local[i]=pixels.at(3*(y*width+x)+i)/127.5-1;
        local=unit(local);
        for(int i=0;i<3;++i) world[i]=local[0]*t[i]+local[1]*b[i]+local[2]*n[i];
        return {local,unit(world)};
    }
};
}
