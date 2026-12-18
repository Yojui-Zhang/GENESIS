#include "studio.hpp"
#include "../asset_mesh.hpp"
#include <set>

namespace outfit {
namespace {
using layer::minus;
using layer::dot;
using layer::cross;
constexpr double turn=6.283185307179586;
constexpr float sky=-1.e10f;
Vec add(Vec a,const Vec& b){for(int i=0;i<3;++i)a[i]+=b[i];return a;}
Vec scale(Vec a,double s){for(double& v:a)v*=s;return a;}
Vec mul(Vec a,Vec b){for(int i=0;i<3;++i)a[i]*=b[i];return a;}
Vec unit(Vec a){return scale(a,1/std::sqrt(std::max(1.e-30,dot(a,a))));}
double sat(double v){return std::clamp(v,0.,1.);}
double linear(double x){return x<.04045?x/12.92:std::pow((x+.055)/1.055,2.4);}
unsigned char srgb(double x){
    x=sat(x);
    return uint8_t(std::round(255*(x<=.0031308?12.92*x:1.055*std::pow(x,1/2.4)-.055)));
}
struct Camera {
    Vec origin,right,up,dir;
    int n;
    double rate;
    Camera(double yaw,double pitch,double span,double height,int size):origin{0,0,height},n(size),rate(size/span){
        double a=yaw*turn/360,b=pitch*turn/360;
        dir={std::sin(a)*std::cos(b),-std::cos(a)*std::cos(b),std::sin(b)};
        right={std::cos(a),std::sin(a),0.};
        up=cross(dir,right);
    }
    Vec project(Vec p)const{
        auto v=minus(p,origin);
        return {dot(v,right)*rate+(n-1)*.5,(n-1)*.5-dot(v,up)*rate,dot(v,dir)};
    }
    Vec surface(double x,double y,double z)const{
        return add(origin,add(add(scale(right,(x-(n-1)*.5)/rate),scale(up,((n-1)*.5-y)/rate)),scale(dir,z)));
    }
};
struct Hit {int face=-1;float u=0,v=0;};
struct Raster {
    Camera camera;
    std::vector<float> depth;
    std::vector<Hit> hits;
    Raster(const Mesh& mesh,Camera view,bool color):camera(view),depth(view.n*view.n,sky){
        const int n=view.n;
        if(color)hits.resize(n*n);
        std::vector<Vec> projected;
        projected.reserve(mesh.points.size());
        for(auto p:mesh.points)projected.push_back(view.project(p));
        for(int i=0;i<int(mesh.faces.size());++i){
            auto f=mesh.faces[i];
            Vec a=projected[f[0]],b=projected[f[1]],c=projected[f[2]];
            auto e=minus(b,a),t=minus(c,a);
            double det=e[0]*t[1]-t[0]*e[1];
            if(std::abs(det)<1.e-10)continue;
            int x0=std::max(0,int(std::ceil(std::min({a[0],b[0],c[0]}))));
            int y0=std::max(0,int(std::ceil(std::min({a[1],b[1],c[1]}))));
            int x1=std::min(n-1,int(std::floor(std::max({a[0],b[0],c[0]}))));
            int y1=std::min(n-1,int(std::floor(std::max({a[1],b[1],c[1]}))));
            for(int y=y0;y<=y1;++y)for(int x=x0;x<=x1;++x){
                double u=((x-a[0])*t[1]-(y-a[1])*t[0])/det;
                double v=((y-a[1])*e[0]-(x-a[0])*e[1])/det;
                if(u<-1.e-9 || v<-1.e-9 || u+v>1.000000001)continue;
                float z=float(a[2]+e[2]*u+t[2]*v);
                int j=y*n+x;
                if(z>depth[j]){
                    depth[j]=z;
                    if(color)hits[j]={i,float(u),float(v)};
                }
            }
        }
    }
    double visibility(Vec p,Vec normal,double cosine)const{
        const auto q=camera.project(p);
        int x0=int(q[0]+.5),y0=int(q[1]+.5),n=camera.n;
        if(x0<3 || y0<3 || x0>=n-3 || y0>=n-3)return 1.;
        double total=0;
        double bias=(.77+1.8*(1.-cosine))/camera.rate;
        // Compare each tap with the local tangent plane at that tap. Using
        // the same depth across the kernel creates stripes on sloped surfaces.
        double ix=-dot(normal,camera.right)/(camera.rate*std::max(.1,cosine));
        double iy=dot(normal,camera.up)/(camera.rate*std::max(.1,cosine));
        for(int y=-2;y<=2;++y)for(int x=-2;x<=2;++x){
            auto h=depth[(y0+y)*n+x0+x];
            double plane=q[2]+(x0+x-q[0])*ix+(y0+y-q[1])*iy;
            if(h<=plane+bias)total+=(3-std::abs(x))*(3-std::abs(y));
        }
        return total/81.;
    }
    double occlusion(int x,int y,Vec normal,double z)const{
        double amount=0;
        Vec local={dot(normal,camera.right),-dot(normal,camera.up),dot(normal,camera.dir)};
        static const auto pattern=[]{
            std::array<Vec,24> out{};
            for(int i=0;i<int(out.size());++i){
                double a=i*2.3999632,r=.002+.095*std::pow((i+.5)/out.size(),2);
                out[i]={r*std::cos(a),r*std::sin(a),0.};
            }
            return out;
        }();
        for(auto d:pattern){
            int u=int(std::round(d[0]*camera.rate)),v=int(std::round(d[1]*camera.rate));
            if(x+u<0 || y+v<0 || x+u>=camera.n || y+v>=camera.n)continue;
            double dz=depth[(y+v)*camera.n+x+u]-z;
            if(std::abs(dz)>.15)continue;
            Vec delta={u/camera.rate,v/camera.rate,dz};
            double d2=dot(delta,delta);
            amount+=sat(dot(local,delta)/std::sqrt(d2+1.e-7)-.07)*sat(1.-d2/.0225);
        }
        return std::max(.29,1.-amount*2.5/pattern.size());
    }
};
struct Finish {double metal=.1,rough=.6;};
struct StudioScene {
    Mesh mesh;
    std::vector<Vec> normals,colors;
    std::vector<Finish> surface;
    StudioScene(const fs::path& dir,bool gray){
        auto report=layer::loadJson(dir/"report.json");
        check(report["format"]=="outfit-asset-v1" && contact::passed(report["collision"]),"unverified studio asset");
        for(auto key:{"mesh.obj","color.f32"})check(fileDigest(dir/key)==report["files"][key].asString(),"changed studio asset");
        mesh=layer::loadMesh(dir/"mesh.obj");
        for(auto p:mesh.points)for(double d:p)check(std::abs(d)<10,"position budget");
        const auto count=mesh.points.size();
        auto input=layer::read<RGB>(dir/"color.f32",count);
        normals.resize(count);
        for(auto c:input){
            for(float v:c)check(v>=0 && v<=1,"invalid color channel");
            colors.push_back(gray?Vec{.45,.45,.45}:Vec{linear(c[0]),linear(c[1]),linear(c[2])});
        }
        for(auto f:mesh.faces){
            const auto& p=mesh.points;
            auto n=cross(minus(p[f[1]],p[f[0]]),minus(p[f[2]],p[f[0]]));
            for(int k:f)normals[k]=add(normals[k],n);
        }
        for(auto& n:normals)n=unit(n);
        for(auto& link:report["links"]){
            auto n=link["faces"].asUInt();
            check(link["first_face"].asUInt()==surface.size() && n<=mesh.faces.size()-surface.size(),"invalid link range");
            Finish mat{bounded(link["metallic"],0.,1.),bounded(link["roughness"],.03,1.)};
            surface.insert(surface.end(),n,gray?Finish{}:mat);
        }
        check(surface.size()==mesh.faces.size(),"incomplete material table");
    }
};
Vec shade(const StudioScene& scene,const Raster& view,const Raster& key,int x,int y,const Studio& options){
    const auto& cam=view.camera;
    int i=y*cam.n+x;
    auto hit=view.hits[i];
    if(hit.face<0){
        double a=(double(x)/cam.n-.42),b=(double(y)/cam.n-.36);
        double spot=std::exp(-2*(a*a+b*b));
        double foot=(.5+options.height/options.span*cam.up[2])*cam.n;
        double fx=(x-.5*cam.n)/cam.rate,fy=(y-foot)/cam.rate;
        double grounding=std::exp(-9*fx*fx-570*fy*fy);
        double near=0;
        for(double side:{-.106,.106}){
            auto footPos=cam.project({side,-.01,0});
            double dx=(x-footPos[0])/cam.rate,dy=(y-footPos[1])/cam.rate;
            near+=std::exp(-140*dx*dx-2200*dy*dy);
        }
        Vec base=options.dark?add(Vec{.011,.018,.035},scale({.047,.068,.101},spot)):
                              add(Vec{.54,.603,.68},scale({.358,.33,.304},spot));
        return scale(base,std::max(.23,1.-.24*grounding-.48*near));
    }
    auto f=scene.mesh.faces[hit.face];
    auto sample=[&](const std::vector<Vec>& v){
        return add(scale(v[f[0]],1.-hit.u-hit.v),add(scale(v[f[1]],hit.u),scale(v[f[2]],hit.v)));
    };
    Vec p=cam.surface(x,y,view.depth[i]),n=unit(sample(scene.normals));
    const Vec base=sample(scene.colors);
    Finish mat=scene.surface[hit.face];
    double ao=view.occlusion(x,y,n,view.depth[i]);
    double ndv=sat(dot(n,cam.dir)),skyLight=.5+.5*n[2];
    double l=sat(dot(n,key.camera.dir)),lit=l>0?key.visibility(p,n,l):0.;
    Vec half=unit(add(cam.dir,key.camera.dir));
    Vec lamp={1.02,.964,.885};
    double rim=sat(dot(n,unit({.68,.61,.35})));
    double fill=sat(dot(n,unit({.65,-.78,.24})));
    double wrap=.64+.36*ao;
    Vec ambient=add(scale({.97,.92,.91},.15+.05*(1.-skyLight)),scale({.69,.83,1.},.37*skyLight));
    Vec diffuse=add(scale(ambient,ao),scale(add(scale(lamp,l*lit*1.30),
                    add(scale({.68,.84,1.},.44*fill),scale({.8,.91,1.},.48*rim))),wrap));
    Vec color=scale(mul(base,diffuse),1.-mat.metal*.31);
    double power=7+std::pow(1.-mat.rough,3)*163;
    double strength=(.25+.95*mat.metal)*(.17+.83*std::pow(1.-mat.rough,2));
    double spec=std::pow(sat(dot(half,n)),power)*strength*lit*std::sqrt(l);
    Vec reflect=add(scale(base,mat.metal),scale({1.,1.,1.},1.-mat.metal));
    double edge=std::pow(1.-ndv,3)*(.064+.32*rim);
    color=add(color,scale(mul(reflect,lamp),spec*ao));
    color=add(color,scale({.62,.83,1.},(edge+.08*std::pow(rim,5))*ao));
    // Shoulder only, so low albedos and occlusion stay anchored at black.
    for(auto& v:color){
        v*=options.exposure;
        if(v>.62)v=.62+.38*(1-std::exp(-2.63*(v-.62)));
    }
    return color;
}
} // namespace

void renderStudio(const fs::path& asset,const fs::path& target,const Studio& opts){
    check(target.extension()==".png" && !fs::exists(target),"new PNG required");
    int s=opts.size,k=opts.aa,n=s*k;
    check(k>=1 && k<=3 && s>=64 && s<=3072 && n<=4096 && opts.span>=.1 && opts.span<=6 &&
          std::abs(opts.height)<=4 && opts.exposure>0 && opts.exposure<=8,"camera or raster budget");
    StudioScene scene(asset,opts.gray);
    Raster view(scene.mesh,Camera(opts.yaw,opts.pitch,opts.span,opts.height,n),true);
    Raster key(scene.mesh,Camera(opts.lightYaw,opts.lightPitch,2.45,.89,std::clamp(n,1152,3072)),false);
    int channels=opts.alpha?4:3;
    std::vector<unsigned char> pixels(size_t(s)*s*channels);
    for(int y=0;y<s;++y)for(int x=0;x<s;++x){
        Vec sum{};
        int count=0;
        for(int a=0;a<k;++a)for(int b=0;b<k;++b){
            int u=x*k+a,v=y*k+b;
            if(opts.alpha && view.hits[v*n+u].face<0)continue;
            sum=add(sum,shade(scene,view,key,u,v,opts));++count;
        }
        int off=(y*s+x)*channels;
        for(int d=0;d<3;++d)pixels[off+d]=srgb(sum[d]/std::max(1,count));
        if(opts.alpha)pixels[off+3]=uint8_t(std::round(255.*count/(k*k)));
    }
    layer::Stage stage(target.string()+".export");
    writePng(stage.path/"view.png",pixels,s,s,opts.alpha);
    fs::create_hard_link(stage.path/"view.png",target);
}

int renderCommand(int argc,char** argv){
    check(argc>=4,"genesis-outfit render ASSET NEW.png [--yaw DEG] [--pitch DEG] [--size PIXELS] [--gray]");
    Studio opts;
    std::set<string> seen;
    for(int i=4;i<argc;++i){
        string key=argv[i];
        check(seen.insert(key).second,"duplicate render option");
        if(key=="--dark"){opts.dark=true;continue;}
        if(key=="--gray"){opts.gray=true;continue;}
        if(key=="--alpha"){opts.alpha=true;continue;}
        check(++i<argc,"missing numeric option");
        string val=argv[i];size_t used=0;double x=std::stod(val,&used);
        check(used==val.size() && std::abs(x)<=10000,"invalid numeric option");
        if(key=="--yaw")opts.yaw=x;
        else if(key=="--pitch")opts.pitch=x;
        else if(key=="--span")opts.span=x;
        else if(key=="--height")opts.height=x;
        else if(key=="--light-yaw")opts.lightYaw=x;
        else if(key=="--light-pitch")opts.lightPitch=x;
        else if(key=="--exposure")opts.exposure=x;
        else if(key=="--size" && int(x)==x)opts.size=int(x);
        else if(key=="--aa" && int(x)==x)opts.aa=int(x);
        else throw std::invalid_argument("invalid studio argument "+key);
    }
    renderStudio(argv[2],argv[3],opts);
    return 0;
}
} // namespace outfit
