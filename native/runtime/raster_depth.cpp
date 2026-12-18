// Offline data preparation only. Orthographic first intersections, in world coordinates.
#include <algorithm>
#include <array>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <vector>
namespace fs = std::filesystem;
constexpr int N=139, plane=N*N;
using Face=std::array<std::array<float,3>,3>;

int main(int argc,char** argv) try {
    if(argc!=3 || fs::exists(argv[2])) throw std::runtime_error("usage: genesis-raster triangles.f32 new-depth.f32");
    auto bytes=fs::file_size(argv[1]);
    if(!bytes || bytes%sizeof(Face) || bytes/sizeof(Face)>500000) throw std::runtime_error("triangle budget");
    std::ifstream input(argv[1],std::ios::binary);
    std::vector<float> out(6*plane,2.f);
    for(size_t t=0;t<bytes/sizeof(Face);++t){
        Face face;
        if(!input.read(reinterpret_cast<char*>(&face),sizeof(face))) throw std::runtime_error("short triangle input");
        for(auto p:face) for(float x:p) if(!(std::abs(x)<1)) throw std::runtime_error("outside cube");
        for(int d=0;d<3;++d){
            auto coord=[&](int i,int j){return (face[i][(d+j)%3]+1.)*69;};
            double x=coord(0,1), y=coord(0,2), a=coord(1,1)-x, b=coord(1,2)-y;
            double c=coord(2,1)-x, e=coord(2,2)-y, det=a*e-b*c;
            if(std::abs(det)<1e-12) continue;
            for(int i=int(std::ceil(std::min({x,x+a,x+c})));i<=std::max({x,x+a,x+c});++i)
            for(int j=int(std::ceil(std::min({y,y+b,y+e})));j<=std::max({y,y+b,y+e});++j){
                double u=((i-x)*e-(j-y)*c)/det,v=((j-y)*a-(i-x)*b)/det;
                if(u< -1e-9 || v< -1e-9 || u+v>1+1e-9) continue;
                float z=float((1-u-v)*face[0][d]+u*face[1][d]+v*face[2][d]);
                int k=2*d*plane+i*N+j;
                out[k]=std::min(out[k],z);
                out[k+plane]=std::min(out[k+plane],-z);
            }
        }
    }
    std::ofstream stream(argv[2],std::ios::binary);
    stream.write(reinterpret_cast<char*>(out.data()),out.size()*sizeof(float));
    stream.close();
    if(!stream) throw std::runtime_error("failed depth output");
} catch(const std::exception& e){std::cerr<<e.what()<<'\n'; return 1;}
