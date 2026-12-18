#include "runtime.hpp"
#include <vtkImageData.h>
#include <vtkMarchingCubes.h>
#include <vtkFlyingEdges3D.h>
#include <vtkPolyData.h>
#include <vtkNew.h>
#include <png.h>
#include <algorithm>
#include <numeric>
#include <cmath>
#include <fstream>
#include <unordered_map>

namespace {
Vec sub(Vec a,Vec b){for(int i=0;i<3;i++)a[i]-=b[i];return a;}
double dot(Vec a,Vec b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
Vec cross(Vec a,Vec b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
Vec unit(Vec a){double r=std::max(1e-16,std::sqrt(dot(a,a)));for(auto& x:a)x/=r;return a;}
}

// For the closed triangulations validated by extract, 2E=3F, hence 2χ=2V-F.
std::vector<int> topology(const Mesh& mesh){
    std::vector<int> parent(mesh.points.size()), counts(parent.size());
    std::iota(parent.begin(),parent.end(),0);
    auto root=[&](int i){
        while(i!=parent[i]){parent[i]=parent[parent[i]];i=parent[i];}
        return i;
    };
    for(auto f:mesh.faces){
        parent[root(f[1])]=root(f[0]);
        parent[root(f[2])]=root(f[0]);
    }
    for(int i:parent) counts[root(i)]+=2;
    for(auto f:mesh.faces) --counts[root(f[0])];
    std::vector<int> result;
    for(size_t i=0;i<counts.size();++i) if(parent[i]==int(i)) result.push_back(counts[i]/2);
    std::sort(result.begin(),result.end());
    return result;
}

template<class Extractor>
static Mesh extractImpl(const Field& field,int n,int maxFaces=500000){
    if(n<2 || n>513 || field.size()!=size_t(n)*n*n || maxFaces<1 || maxFaces>5000000)
        throw std::invalid_argument("invalid field layout or face budget");
    vtkNew<vtkImageData> data;
    data->SetDimensions(n,n,n);
    data->SetOrigin(-1,-1,-1);
    double dx=2./(n-1);
    data->SetSpacing(dx,dx,dx);
    data->AllocateScalars(VTK_FLOAT,1);
    std::copy(field.begin(),field.end(),static_cast<float*>(data->GetScalarPointer()));
    vtkNew<Extractor> mc;
    mc->SetInputData(data.GetPointer());mc->SetValue(0,0);mc->ComputeNormalsOff();mc->ComputeScalarsOff();mc->Update();
    auto* poly=mc->GetOutput();
    if(!poly->GetNumberOfCells() || poly->GetNumberOfCells()>maxFaces)
        throw std::domain_error("empty mesh or face budget exceeded");
    Mesh mesh;
    for(int i=0;i<poly->GetNumberOfPoints();i++){
        Vec p;poly->GetPoint(i,p.data());std::swap(p[0],p[2]);mesh.points.push_back(p);
    }
    std::unordered_map<uint64_t,int> edges;
    double volume=0;
    for(int i=0;i<poly->GetNumberOfCells();i++){
        auto cell=poly->GetCell(i);
        int a=cell->GetPointId(0),b=cell->GetPointId(1),c=cell->GetPointId(2);
        Vec v=mesh.points[a],w=mesh.points[b],u=mesh.points[c];
        auto normal=cross(sub(w,v),sub(u,v));
        if(dot(normal,normal)<1e-24)throw std::domain_error("degenerate triangle");
        volume+=dot(v,normal);
        mesh.faces.push_back({a,b,c});
        for(int k=0;k<3;k++){
            int lo=std::min(a,b),hi=std::max(a,b);
            ++edges[(uint64_t(lo)<<32)|hi];
            std::swap(a,b);std::swap(b,c);
        }
    }
    for(auto e:edges)if(e.second!=2)throw std::domain_error("open or nonmanifold edge");
    if(volume<0)for(auto& f:mesh.faces)std::swap(f[1],f[2]);
    return mesh;
}

Mesh extract(const Field& field,int n){
    return extractImpl<vtkMarchingCubes>(field,n);
}

// Reuse the same vertex index on each grid edge at high resolution.
Mesh extractDepth(const Field& field,int n,int maxFaces){
    return extractImpl<vtkFlyingEdges3D>(field,n,maxFaces);
}

void render(const Mesh& mesh,const Scene& scene,const Request& req){
    const int n=req.size,w=scene.width;
    std::vector<Vec> normals(mesh.points.size()),screen(mesh.points.size());
    for(auto face:mesh.faces){
        auto a=mesh.points[face[0]],b=mesh.points[face[1]],c=mesh.points[face[2]];
        auto normal=cross(sub(b,a),sub(c,a));
        for(int v:face)for(int j=0;j<3;j++)normals[v][j]+=normal[j];
    }
    for(auto& v:normals)v=unit(v);
    if(w){
        std::ofstream out(req.out/"material.f32",std::ios::binary);
        out.write((char*)scene.maps.data(),scene.maps.size()*sizeof(float));
        if(!out)throw std::runtime_error("material write failed");
    }
    std::vector<unsigned char> image(n*n*3);
    std::vector<float> depth(n*n);
    bool animated=!scene.poses.empty();
    for(int frame=0;frame<(animated?int(scene.poses.size()):req.views);frame++){
        std::fill(depth.begin(),depth.end(),-1e9);
        std::fill(image.begin(),image.end(),235);
        double yaw=frame*6.283185307/req.views-.8,tilt=.42,dist=3.3;
        Vec offset{};
        if(animated){
            auto p=scene.poses[frame];
            offset={p[0],p[1],p[2]};yaw=p[3]-.8;tilt=p[4];dist=p[5];
        }
        Vec eye={cos(yaw)*cos(tilt),sin(yaw)*cos(tilt),sin(tilt)};
        Vec right={-sin(yaw),cos(yaw),0},up=cross(eye,right);
        for(size_t j=0;j<screen.size();j++){
            Vec p=mesh.points[j];
            for(int k=0;k<3;k++)p[k]+=offset[k];
            screen[j]={n*(.5+dot(p,right)*1.55/dist),n*(.5-dot(p,up)*1.55/dist),dot(p,eye)};
        }
        for(auto face:mesh.faces){
            auto a=screen[face[0]],b=screen[face[1]],c=screen[face[2]];
            auto ab=sub(b,a),ac=sub(c,a);
            double den=ab[0]*ac[1]-ab[1]*ac[0];
            if(std::abs(den)<1e-9)continue;
            int x0=std::max(0,int(std::min({a[0],b[0],c[0]}))),x1=std::min(n-1,int(std::max({a[0],b[0],c[0]})));
            int y0=std::max(0,int(std::min({a[1],b[1],c[1]}))),y1=std::min(n-1,int(std::max({a[1],b[1],c[1]})));
            for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
                double dx=x+.5-a[0],dy=y+.5-a[1];
                double u=(dx*ac[1]-dy*ac[0])/den,v=(dy*ab[0]-dx*ab[1])/den;
                if(u<0||v<0||u+v>1)continue;
                int idx=y*n+x;
                double z=a[2]+u*ab[2]+v*ac[2];
                if(z<=depth[idx])continue;
                depth[idx]=z;
                Vec normal{},pos{},bary={1-u-v,u,v};
                for(int j=0;j<3;j++)for(int k=0;k<3;k++){
                    normal[k]+=normals[face[j]][k]*bary[j];
                    pos[k]+=mesh.points[face[j]][k]*bary[j];
                }
                normal=unit(normal);
                int sample=0;
                if(w){
                    int s=std::clamp(int((.5+atan2(pos[1],pos[0])/6.283185307)*w),0,w-1);
                    int t=std::clamp(int((.5-.5*pos[2])*w),0,w-1);sample=t*w+s;
                }
                auto map=[&](int ch,double fallback){return w?double(scene.maps[ch*w*w+sample]):fallback;};
                auto light=unit({.4,-.7,1});
                double rough=map(3,.65),metal=map(4,0);
                auto h=unit({light[0]+eye[0],light[1]+eye[1],light[2]+eye[2]});
                double spec=pow(std::max(0.,dot(normal,h)),4+100*(1-rough));
                for(int k=0;k<3;k++){
                    double base=map(k,.54);
                    double value=base*(.20+.76*std::max(0.,dot(normal,light))*(1-.55*metal))
                                 +spec*(.06+metal*base)*(1-.5*rough);
                    image[idx*3+k]=(unsigned char)(255*pow(std::clamp(value,0.,1.),1/2.2));
                }
            }
        }
        png_image png{};png.version=PNG_IMAGE_VERSION;png.width=n;png.height=n;png.format=PNG_FORMAT_RGB;
        char name[40];snprintf(name,sizeof name,"%s_%04d.png",animated?"frame":"view",frame);
        if(!png_image_write_to_file(&png,(req.out/name).c_str(),0,image.data(),0,nullptr))
            throw std::runtime_error(png.message);
    }
}
