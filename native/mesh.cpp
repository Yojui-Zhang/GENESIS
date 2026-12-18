#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <array>
using V = std::array<double,3>;
static V sub(const V&a,const V&b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
static V cross(const V&a,const V&b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
static double dot(const V&a,const V&b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
static V read(const double*p){return {p[0],p[1],p[2]};}
#if defined(_WIN32)
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif
extern "C" EXPORT int genesis_mesh_hit(const double* vertices,std::size_t nv,const std::int64_t* faces,std::size_t nf,const double* uv,const double* origins,const double* directions,std::size_t nr,double* distances,double* normals,double* coords) noexcept {
    if(!vertices || !faces || !origins || !directions || !distances || !normals || !coords)return 1;
    for(std::size_t i=0;i<nf*3;++i) if(faces[i]<0 || static_cast<std::uint64_t>(faces[i])>=nv)return 2;
    for(std::size_t r=0;r<nr;++r){
        const V o=read(origins+3*r),d=read(directions+3*r);
        double best=std::numeric_limits<double>::infinity();V norm{};double tu=0,tv=0;
        for(std::size_t i=0;i<nf;++i){
            const auto ia=faces[i*3],ib=faces[i*3+1],ic=faces[i*3+2];
            const V a=read(vertices+3*ia),e1=sub(read(vertices+3*ib),a),e2=sub(read(vertices+3*ic),a);
            const V h=cross(d,e2);const double det=dot(e1,h);if(std::abs(det)<=1e-10)continue;
            const V s=sub(o,a);const double u=dot(s,h)/det;if(u<0||u>1)continue;
            const V q=cross(s,e1);const double v=dot(d,q)/det;if(v<0||u+v>1)continue;
            const double t=dot(e2,q)/det;if(t<=1e-5||t>=best)continue;
            V n=cross(e1,e2);const double length=std::sqrt(dot(n,n));if(length<=1e-12)continue;
            const double sign=dot(n,d)>0?-1.:1.;for(auto &x:n)x*=sign/length;
            norm=n;best=t;tu=u;tv=v;
            if(uv){tu=(1-u-v)*uv[2*ia]+u*uv[2*ib]+v*uv[2*ic];tv=(1-u-v)*uv[2*ia+1]+u*uv[2*ib+1]+v*uv[2*ic+1];}
        }
        distances[r]=best;for(std::size_t k=0;k<3;++k)normals[3*r+k]=norm[k];coords[2*r]=tu;coords[2*r+1]=tv;
    }
    return 0;
}
