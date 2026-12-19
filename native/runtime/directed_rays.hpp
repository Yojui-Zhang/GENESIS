#pragma once
#include "crossing_rays.hpp"
#include <memory>
#include <openssl/evp.h>

namespace crossings {
// GXD1 stores only active edge events. Edge = column*n + interval.
// Fraction is a midpoint in one of 65536 bins. Signed normals carry winding.
struct DirectedHit {
    uint32_t edge;
    uint16_t fraction;
    int16_t normal[3];
};
static_assert(sizeof(DirectedHit)==12);

inline int writeDirected(const Rays& rays,const fs::path& file){
    int adjusted=0;
    std::ofstream out(file,std::ios::binary);
    uint32_t header[]={uint32_t(rays.n),uint32_t(rays.events)};
    out.write("GXD1",4);
    out.write(reinterpret_cast<const char*>(header),sizeof(header));
    for(size_t col=0;col<rays.columns.size();++col){
        const auto& hits=rays.columns[col];
        int last=-1;
        size_t end=0;
        for(size_t i=0;i<hits.size();++i){
            const auto& h=hits[i];
            const int interval=int(h.t);
            if(i==end){
                while(end<hits.size() && int(hits[end].t)==interval) ++end;
                check(end-i<=96,"edge event budget exceeded");
                last=-1;
            }
            // Reserve one bin per remaining event on this edge. Reject larger
            // displacements rather than merging hits or crossing an endpoint.
            const int raw=int((h.t-interval)*65536.);
            const int bin=std::clamp(raw,last+1,65536-int(end-i));
            check(std::abs(raw-bin)<=1,"unresolved directed layers");
            adjusted+=bin!=raw;
            last=bin;
            DirectedHit hit{uint32_t(col*rays.n+interval),uint16_t(bin),{}};
            for(int d=0;d<3;++d){
                int q=int(std::round(h.normal[d]*32767));
                if(!q && d==int(col)/(rays.n*rays.n)) q=h.normal[d]<0?-1:1;
                hit.normal[d]=int16_t(q);
            }
            out.write(reinterpret_cast<const char*>(&hit),sizeof(hit));
        }
    }
    out.close();
    check(bool(out),"cannot write GXD1");
    return adjusted;
}

inline Rays loadDirected(const fs::path& file,size_t limit,unsigned char* digest=nullptr){
    std::ifstream in(file,std::ios::binary);
    char magic[4];
    uint32_t head[2];
    check(bool(in.read(magic,4)) && std::string(magic,4)=="GXD1" &&
          bool(in.read(reinterpret_cast<char*>(head),sizeof(head))),"invalid GXD1 header");
    check(head[0]>=4 && head[0]<=513 && head[1]>0 && head[1]<=limit &&
          fs::file_size(file)==12+sizeof(DirectedHit)*head[1],"invalid GXD1 size");
    // Bind constraints to exactly the bytes decoded, even if the path changes.
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> ctx(
        digest?EVP_MD_CTX_new():nullptr,EVP_MD_CTX_free);
    if(digest) check(ctx && EVP_DigestInit_ex(ctx.get(),EVP_sha256(),nullptr)==1 &&
                     EVP_DigestUpdate(ctx.get(),magic,sizeof(magic))==1 &&
                     EVP_DigestUpdate(ctx.get(),head,sizeof(head))==1,"GXD1 digest initialization");
    int n=int(head[0]);
    Rays rays(n);
    int64_t last=-1;
    for(unsigned i=0;i<head[1];++i){
        DirectedHit h;
        check(bool(in.read(reinterpret_cast<char*>(&h),sizeof(h))),"short GXD1");
        if(digest && EVP_DigestUpdate(ctx.get(),&h,sizeof(h))!=1) throw std::runtime_error("GXD1 digest update");
        int64_t key=(int64_t(h.edge)<<16)+h.fraction;
        check(key>last && h.edge<uint32_t(3*n*n*n) && h.edge%n!=unsigned(n-1),"invalid directed edge");
        last=key;
        int col=int(h.edge)/n;
        check(col%n>0 && col%n<n-1 && col/n%n>0 && col/n%n<n-1,"outer directed ray");
        Vec normal{};
        for(int d=0;d<3;++d) normal[d]=h.normal[d]/32767.;
        check(std::abs(dot(normal,normal)-1)<.00006 && normal[col/(n*n)]!=0,"invalid directed normal");
        rays.columns[col].push_back({h.edge%n+(h.fraction+.5)/65536.,normal});
        ++rays.events;
    }
    check(in.peek()==EOF,"trailing GXD1 data");
    if(digest) check(EVP_DigestFinal_ex(ctx.get(),digest,nullptr)==1,"GXD1 digest finalization");
    return rays;
}

inline void requireSolid(const Rays& rays){
    for(size_t i=0;i<rays.columns.size();++i){
        const auto& col=rays.columns[i];
        check(col.size()%2==0,"odd directed ray in solid");
        for(size_t k=0;k<col.size();++k)
            check((col[k].normal[i/(rays.n*rays.n)]<0)==(k%2==0),"directed winding conflict in solid");
    }
}
} // namespace crossings
