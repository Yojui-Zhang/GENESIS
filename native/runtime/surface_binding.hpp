#pragma once
#include "execution.hpp"
#include "layer_io.hpp"

namespace binding {
struct Owner {
    unsigned part, layer;
    bool locked;
};
struct Anchor {
    std::string asset, revision;
    unsigned part, layer;
    size_t face;
    Vec bary;
};
struct Rest {
    Vec point, normal;
    int texel;
};

// One immutable snapshot per request. Only face centres enter the shared buffer.
class Snapshot {
    const std::string asset, revision;
    const Mesh mesh;
    const std::vector<Owner> owners;
    std::vector<Rest> centres;
    size_t calls = 0;

    Rest evaluate(size_t face, Vec bary) {
        ++calls;
        const auto f = mesh.faces.at(face);
        auto& v = mesh.points;
        Vec p{};
        for(int i=0;i<3;++i)
            for(int d=0;d<3;++d) p[d] += bary[i]*v[f[i]][d];
        auto n = layer::cross(layer::minus(v[f[1]],v[f[0]]),layer::minus(v[f[2]],v[f[0]]));
        const double length = std::sqrt(layer::dot(n,n));
        for(auto& x:n) x /= length;
        // Same cylindrical sample as surface.cpp, fixed 32 x 32 map.
        const int s = std::clamp(int((.5+std::atan2(p[1],p[0])/6.283185307)*32),0,31);
        const int t = std::clamp(int((.5-.5*p[2])*32),0,31);
        return {p,n,t*32+s};
    }
public:
    static constexpr Vec centre{1./3,1./3,1./3};
    // Input geometry must already have passed layer::parseMesh.
    Snapshot(std::string id, std::string version, Mesh geometry, std::vector<Owner> table,
             execution::Resources& resources)
        : asset(std::move(id)), revision(std::move(version)), mesh(std::move(geometry)),
          owners(std::move(table)) {
        layer::check(!asset.empty() && !revision.empty() && owners.size()==mesh.faces.size(),
                     "invalid snapshot");
        for(auto owner:owners) layer::check(owner.part && owner.layer,"unknown owner");
        if(resources.reserve(owners.size()*sizeof(Rest))) {
            centres.reserve(owners.size());
            for(size_t i=0;i<owners.size();++i) centres.push_back(evaluate(i,centre));
        }
    }
    Snapshot(const Snapshot&) = delete;
    size_t evaluations() const { return calls; }

    bool accepts(const Anchor& a, bool edit) const {
        if(a.asset!=asset || a.revision!=revision || a.face>=owners.size()) return false;
        const auto o = owners[a.face];
        if(a.part!=o.part || a.layer!=o.layer || (edit && o.locked)) return false;
        double sum=0;
        for(double b:a.bary) {
            if(!(b>=0 && b<=1)) return false;
            sum+=b;
        }
        return std::abs(sum-1)<=1e-12;
    }
    Rest resolve(const Anchor& a) {
        layer::check(accepts(a,false),"invalid surface");
        if(!centres.empty() && a.bary==centre) return centres[a.face];
        return evaluate(a.face,a.bary);
    }
    // Single-face overlay. A denied operation never mutates the caller's colour.
    bool paint(const Anchor& target, const Anchor& sample, Vec colour, Vec& base) const {
        if(!accepts(target,true) || !accepts(sample,false) || sample.face!=target.face)
            return false;
        base=colour;
        return true;
    }
};
} // namespace binding
