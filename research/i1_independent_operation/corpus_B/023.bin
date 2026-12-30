// Offline supervision. The target distances never enter the observable PNGs.
#include "contact_tree.hpp"
#include <charconv>
#include <iostream>

namespace {
using namespace contact::detail;
using Face=std::array<int32_t,3>;

// The first channel faces -Y, right profile faces +X, and the back +Y.
// The PNG origin is at the top left. Coordinates are in metres.
struct Camera {
    Vec right,eye;
};
constexpr Camera cameras[]={{{1,0,0},{0,-1,0}},{{0,1,0},{1,0,0}},{{-1,0,0},{0,1,0}}};
struct Pixel {
    double depth=-1.e9;
    double value=0;
};
Vec unit(Vec v){return scaled(v,1./std::max(1.e-18,length(v)));}
int low(double x,int n){return std::clamp(int(std::ceil(x)),0,n);}
int high(double x,int n){return std::clamp(int(std::floor(x))+1,0,n);}

std::vector<uint8_t> shade(const Mesh& mesh,Camera cam,int side,const std::vector<Vec>& normals){
    const int n=side*2;
    const double scale=n/1.92;
    std::vector<Pixel> canvas(n*n);
    std::vector<Vec> screen;
    for(auto p:mesh.points)
        screen.push_back({dot(cam.right,p)*scale+(n-1)*.5,(.86-p[2])*scale+(n-1)*.5,dot(p,cam.eye)});
    const Vec light=unit(plus(plus(scaled(cam.right,-.53),scaled(cam.eye,.72)),{0,0,.74}));
    for(auto f:mesh.faces){
        auto p=screen[f[0]],q=screen[f[1]],r=screen[f[2]];
        auto a=minus(q,p),b=minus(r,p);
        double det=a[0]*b[1]-a[1]*b[0];
        if(std::abs(det)<1.e-12)continue;
        int x0=low(std::min({p[0],q[0],r[0]}),n),x1=high(std::max({p[0],q[0],r[0]}),n);
        int y0=low(std::min({p[1],q[1],r[1]}),n),y1=high(std::max({p[1],q[1],r[1]}),n);
        for(int y=y0;y<y1;++y)for(int x=x0;x<x1;++x){
            double u=((x-p[0])*b[1]-(y-p[1])*b[0])/det,v=(a[0]*(y-p[1])-a[1]*(x-p[0]))/det;
            if(u< -1.e-9 || v< -1.e-9 || u+v>1+1.e-9)continue;
            double z=p[2]+a[2]*u+b[2]*v;
            auto& px=canvas[y*n+x];
            if(z<=px.depth)continue;
            auto m=unit(plus(scaled(normals[f[0]],1-u-v),plus(scaled(normals[f[1]],u),scaled(normals[f[2]],v))));
            if(dot(m,cam.eye)<0)m=scaled(m,-1);
            px.depth=z;
            px.value=.32+.54*std::max(0.,dot(light,m))+.1*std::max(0.,m[2]);
        }
    }
    std::vector<uint8_t> img(side*side);
    for(int y=0;y<side;++y)for(int x=0;x<side;++x){
        int k=y*2*n+x*2;
        double sum=canvas[k].value+canvas[k+1].value+canvas[k+n].value+canvas[k+n+1].value;
        img[y*side+x]=uint8_t(std::lround(255*.25*sum));
    }
    return img;
}

// Cropped Y extent. Memory order (Y, top-to-bottom Z, X) matches the 2D
// decoder's channel layout. Exact point-to-face distance inside the band.
std::vector<uint8_t> distances(const Mesh& mesh,int n){
    const int d=n/2;
    const double band=2.5;
    const size_t count=size_t(n)*n*d;
    std::vector<float> result(count,float(band*band));
    std::vector<Vec> voxels;
    const auto step=1.92/n;
    for(auto p:mesh.points)
        voxels.push_back({p[0]/step+(n-1)*.5,(.86-p[2])/step+(n-1)*.5,p[1]/step+(d-1)*.5});
    int64_t budget=400000000;
    for(auto f:mesh.faces){
        Tri t={voxels[f[0]],voxels[f[1]],voxels[f[2]]};
        Box box;
        for(auto p:t)box.extend(p);
        int i0=low(box.lo[0]-band,n),i1=high(box.hi[0]+band,n);
        int j0=low(box.lo[1]-band,n),j1=high(box.hi[1]+band,n);
        int k0=low(box.lo[2]-band,d),k1=high(box.hi[2]+band,d);
        budget-=int64_t(i1-i0)*(j1-j0)*(k1-k0);
        check(budget>=0,"distance evaluation budget exceeded");
        auto norm=normal(t);
        double square=dot(norm,norm);
        check(square>0,"degenerate pattern");
        norm=unit(norm);
        for(int k=k0;k<k1;++k)for(int j=j0;j<j1;++j)for(int i=i0;i<i1;++i){
            auto& best=result[(k*n+j)*n+i];
            Vec p{double(i),double(j),double(k)};
            if(box.squared(p)>=best)continue;
            double h=dot(norm,minus(p,t[0]));
            if(h*h<best)best=std::min(best,float(distance2(p,t)));
        }
    }
    std::vector<uint8_t> raw(count);
    for(size_t i=0;i<count;++i)raw[i]=uint8_t(std::lround(255.*std::sqrt(result[i])/band));
    return raw;
}
}

int main(int argc,char** argv)try{
    using namespace layer;
    check(argc==3,"genesis-wear-samples SIDE --views-only|--target < indexed.f64_i32 > sample.u8");
    int n=0;
    std::string arg=argv[1],mode=argv[2];
    auto [p,e]=std::from_chars(arg.data(),arg.data()+arg.size(),n);
    check(e==std::errc{} && p==arg.data()+arg.size() && n>=64 && n<=384 && n%16==0,"invalid sampling side");
    check(mode=="--views-only" || mode=="--target","invalid sample mode");
    std::ios_base::sync_with_stdio(false);
    std::array<int32_t,2> sizes{};
    check(bool(std::cin.read(reinterpret_cast<char*>(sizes.data()),sizeof(sizes))),"missing input size");
    const auto nv=sizes[0],nf=sizes[1];
    check(nv>0 && nv<=200000 && nf>0 && nf<=400000,"invalid pattern size");
    Mesh mesh;mesh.points.resize(nv);mesh.faces.resize(nf);
    static_assert(sizeof(Vec)==24 && sizeof(Face)==12);
    check(bool(std::cin.read(reinterpret_cast<char*>(mesh.points.data()),nv*24)) &&
          bool(std::cin.read(reinterpret_cast<char*>(mesh.faces.data()),nf*12)) && std::cin.peek()==EOF,"invalid input length");
    std::vector<Vec> norms(nv);
    for(auto v:mesh.points)for(double x:v)check(std::abs(x)<=5,"invalid vertex");
    for(auto f:mesh.faces){
        for(int i:f)check(i>=0 && i<nv,"invalid index");
        Vec m=normal({mesh.points[f[0]],mesh.points[f[1]],mesh.points[f[2]]});
        for(int i:f)norms[i]=plus(norms[i],m);
    }
    for(auto& m:norms)m=unit(m);
    auto write=[](const auto& raw){
        std::cout.write(reinterpret_cast<const char*>(raw.data()),raw.size());
        check(bool(std::cout),"sample write failed");
    };
    for(auto cam:cameras)write(shade(mesh,cam,n,norms));
    if(mode=="--target")write(distances(mesh,n));
    std::cout.flush();check(bool(std::cout),"sample output error");
    return 0;
}catch(const std::exception& err){std::cerr<<err.what()<<'\n';return 1;}
