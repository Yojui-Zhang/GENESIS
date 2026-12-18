#pragma once
#include "runtime.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <limits>
#include <stdexcept>
#include <unordered_map>
#include <unistd.h>

namespace layer {
inline void check(bool ok, const std::string& message) {
    if (!ok) throw std::runtime_error(message);
}

// Output directories are published once, only after all artifact writes succeed.
class Stage {
    fs::path dest_;
    bool committed_ = false;
public:
    const fs::path path;
    explicit Stage(const fs::path& dest)
        : dest_(dest), path(dest.string()+".stage-"+std::to_string(getpid())) {
        check(!fs::exists(dest_) && fs::create_directory(path), "output exists or parent is missing");
    }
    Stage(const Stage&) = delete;
    Stage& operator=(const Stage&) = delete;
    ~Stage() {
        if (!committed_) {
            std::error_code ec;
            fs::remove_all(path,ec);
        }
    }
    void commit() {
        check(!fs::exists(dest_), "destination already exists");
        fs::rename(path, dest_);
        committed_ = true;
    }
};

template<class T>
std::vector<T> read(const fs::path& path, size_t n) {
    check(fs::is_regular_file(path) && fs::file_size(path)==n*sizeof(T), "invalid file size");
    std::vector<T> data(n);
    std::ifstream in(path, std::ios::binary);
    check(bool(in.read(reinterpret_cast<char*>(data.data()),n*sizeof(T))), "input read failed");
    return data;
}

inline void report(const fs::path& dir, Json::Value& info) {
    std::ifstream proc("/proc/self/status");
    for (std::string s; std::getline(proc,s);) {
        if(s.rfind("VmHWM:",0)==0) info["peak_kib"]=Json::Int64(std::stoll(s.substr(6)));
    }
    std::ofstream out(dir/"report.json");
    out << info;
    out.close();
    check(bool(out),"report write failed");
}

inline Vec minus(Vec a, const Vec& b) {
    for (int d=0;d<3;++d) a[d]-=b[d];
    return a;
}
inline Vec cross(const Vec& a,const Vec& b) {
    return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};
}
inline double dot(const Vec& a,const Vec& b) {
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
}

inline size_t validate(Mesh& mesh,bool sheet=false) {
    if (mesh.faces.empty()) throw std::domain_error("empty mesh");
    std::unordered_map<uint64_t,int> edges;
    double volume=0;
    for (auto f:mesh.faces) {
        const Vec& v=mesh.points[f[0]];
        auto n=cross(minus(mesh.points[f[1]],v),minus(mesh.points[f[2]],v));
        if (!(dot(n,n)>=1e-24)) throw std::domain_error("degenerate triangle");
        volume+=dot(v,n);
        for (int d=0;d<3;++d) {
            auto a=f[d], b=f[(d+1)%3];
            uint64_t key=(uint64_t(std::min(a,b))<<32)|std::max(a,b);
            int side=a<b ? 1:-1;
            auto [it,inserted]=edges.emplace(key,side);
            if(!inserted) {
                if(it->second!=-side) throw std::domain_error("non-manifold or inconsistent edge");
                it->second=0;
            }
        }
    }
    size_t boundary=0;
    for (auto [key,side]:edges) if(side) ++boundary;
    if(sheet) return boundary;
    if(boundary) throw std::domain_error("open boundary");
    if (!(std::abs(volume)>0)) throw std::domain_error("invalid volume");
    if (volume<0) for(auto& f:mesh.faces) std::swap(f[1],f[2]);
    return 0;
}

inline void writeMesh(const fs::path& dir,const Mesh& mesh,Json::Value& log,bool preview,int digits=12) {
    log["faces"]=Json::UInt64(mesh.faces.size());
    log["vertices"]=Json::UInt64(mesh.points.size());
    if(!log.isMember("boundary_edges")) for(int e:topology(mesh)) log["euler"].append(e);
    std::ofstream out(dir/"mesh.obj");
    out.precision(digits);
    for (auto v:mesh.points) out<<"v "<<v[0]<<" "<<v[1]<<" "<<v[2]<<'\n';
    for (auto f:mesh.faces) out<<"f "<<f[0]+1<<" "<<f[1]+1<<" "<<f[2]+1<<'\n';
    out.close();
    check(bool(out),"mesh write failed");
    if(preview) {
        Request req;
        req.size=448;
        req.out=dir;
        render(mesh,Scene{},req);
    }
}
} // namespace layer
