#include "components.hpp"
#include "../contact_tree.hpp"
#include <openssl/sha.h>
#include <openssl/evp.h>
#include <iomanip>
#include <set>
#include <sstream>

namespace outfit {
using layer::dot;
using layer::minus;
using layer::cross;
namespace {
constexpr double pi=3.141592653589793;
Vec unit(Vec v){
    double len=std::sqrt(dot(v,v));
    check(len>1.e-8 && std::isfinite(len),"axis must be nonzero");
    for(double& x:v)x/=len;
    return v;
}
double powered(double v,double p){return std::copysign(std::pow(std::abs(v),p),v);}
} // namespace
Axis::Axis(Vec center,Vec direction,Vec reference):origin(center),w(unit(direction)){
    v=unit(cross(w,reference));
    u=cross(v,w);
}
Vec Axis::point(double x,double y,double z)const{
    auto p=origin;
    for(int i=0;i<3;++i)p[i]+=x*u[i]+y*v[i]+z*w[i];
    return p;
}
RGB paint(const string& color){
    auto c=rgb(color);
    return {c[0]/255.f,c[1]/255.f,c[2]/255.f};
}
RGB tint(RGB c,float amount){
    for(auto& v:c)v=std::clamp(v*amount,0.f,1.f);
    return c;
}
RGB blend(RGB a,RGB b,double t){
    for(int i=0;i<3;++i)a[i]=float(a[i]+(b[i]-a[i])*std::clamp(t,0.,1.));
    return a;
}

void loft(Part& part,const Axis& axis,const Profile& profile,const Palette& palette,int sectors,bool hollow,double power){
    check(profile.size()>=(hollow?3:2) && profile.size()<=128 && sectors>=3 && sectors<=256 &&
          power>=.2 && power<=1.7 && !palette.empty(),"invalid loft dimensions");
    Mesh& mesh=part.rest;
    int begin=int(mesh.points.size());
    check(begin+sectors*profile.size()+2<=500000,"loft budget exceeded");
    for(const auto& ring:profile){
        check(ring.rx>0 && ring.ry>0 && size_t(ring.paint)<palette.size(),"invalid profile ring");
        for(int j=0;j<sectors;++j){
            double t=2*pi*j/sectors;
            double x=ring.cx+ring.rx*powered(std::cos(t),power);
            double y=ring.cy+ring.ry*powered(std::sin(t),power);
            mesh.points.push_back(axis.point(x,y,ring.h));
            part.colors.push_back(palette.at(ring.paint));
        }
    }
    for(int i=0;i<int(profile.size())-(!hollow);++i){
        int a=begin+sectors*i,b=begin+sectors*((i+1)%int(profile.size()));
        for(int j=0;j<sectors;++j){
            int k=(j+1)%sectors;
            mesh.faces.push_back({a+j,a+k,b+k});
            mesh.faces.push_back({a+j,b+k,b+j});
        }
    }
    if(hollow)return;
    for(int end:{0,1}){
        auto& ring=end?profile.back():profile.front();
        int a=begin+end*sectors*(int(profile.size())-1),b=int(mesh.points.size());
        mesh.points.push_back(axis.point(ring.cx,ring.cy,ring.h));
        part.colors.push_back(palette.at(ring.paint));
        for(int j=0;j<sectors;++j){
            int k=(j+1)%sectors;
            mesh.faces.push_back({b,a+(end?j:k),a+(end?k:j)});
        }
    }
}
void gem(Part& part,const Axis& axis,Vec radii,RGB color,int sectors){
    Profile profile;
    for(int i=0;i<=12;++i){
        double a=1.51*(i-6)/6;
        profile.push_back({std::sin(a)*radii[2],std::cos(a)*radii[0],std::cos(a)*radii[1]});
    }
    loft(part,axis,profile,{color},sectors);
}

void requireKeys(const JsonV& value,std::initializer_list<string> allowed){
    check(value.isObject(),"expected object");
    for(const auto& k:value.getMemberNames())
        check(std::find(allowed.begin(),allowed.end(),k)!=allowed.end(),"unexpected key "+k.substr(0,48));
}
string identifier(const JsonV& id){
    check(id.isString(),"expected ID");
    auto name=id.asString();
    check(!name.empty() && name.size()<=64,"ID length");
    for(unsigned char c:name)
        check((c>='A' && c<='Z') || (c>='a' && c<='z') || (c>='0' && c<='9') || c=='_' || c=='-',
              "ID must consist of letters, digits, underscores or hyphens");
    return name;
}
double bounded(const JsonV& value,double lo,double hi){
    double x=layer::scalar(value);
    check(x>=lo && x<=hi,"parameter outside allowed range");
    return x;
}
string digest(const void* data,size_t bytes){
    unsigned char hash[SHA256_DIGEST_LENGTH];
    SHA256(static_cast<const unsigned char*>(data),bytes,hash);
    std::ostringstream out;
    for(auto b:hash)out<<std::hex<<std::setw(2)<<std::setfill('0')<<int(b);
    return out.str();
}
string digest(const JsonV& data){
    Json::StreamWriterBuilder cfg;
    cfg["indentation"]="";
    const string text=Json::writeString(cfg,data);
    return digest(text.data(),text.size());
}
string shapeDigest(const Mesh& mesh){
    string hashes=digest(mesh.points.data(),sizeof(Vec)*mesh.points.size())+
                  digest(mesh.faces.data(),sizeof(std::array<int,3>)*mesh.faces.size());
    return digest(hashes.data(),hashes.size());
}
void finalize(Part& p){
    check(p.rest.points.size()==p.colors.size() && !p.colors.empty(),"attribute count mismatch");
    for(auto x:p.rest.points)for(auto v:x)check(std::abs(v)<10,"invalid coordinates");
    for(auto c:p.colors)for(auto v:c)check(v>=0 && v<=1,"invalid paint");
    layer::validate(p.rest);
    p.link["geometry_sha256"]=shapeDigest(p.rest);
    p.link["color_sha256"]=digest(p.colors.data(),sizeof(RGB)*p.colors.size());
}

Sample pose(const Pieces& parts,const JsonV& controls){
    check(controls.isObject() && parts.size()<=128,"invalid pose or part count");
    std::map<string,layer::Rigid> transforms;
    JsonV unclaimed=controls;
    Sample out;
    out.info["format"]="outfit-asset-v1";
    out.info["meters_per_unit"]=1.;
    out.info["pose"]=controls;
    for(const auto& p:parts){
        const auto& link=p.link;
        string id=identifier(link["id"]);
        layer::Rigid frame;
        if(link.isMember("parent")){
            string parent=identifier(link["parent"]);
            check(transforms.count(parent),"parent must precede child");
            frame=transforms.at(parent);
        }
        if(link.isMember("joint")){
            frame=frame.times(layer::hinge(link["joint"],layer::scalar(controls.get(id,0.))));
            unclaimed.removeMember(id);
        }
        check(transforms.emplace(id,frame).second,"duplicate link ID");
        auto first=out.mesh.points.size();
        append(out.mesh,p.rest,link,out.info["links"]);
        for(size_t i=first;i<out.mesh.points.size();++i)out.mesh.points[i]=frame.apply(out.mesh.points[i]);
        out.colors.insert(out.colors.end(),p.colors.begin(),p.colors.end());
    }
    check(unclaimed.empty(),"unknown or fixed joint");
    return out;
}
string fileDigest(const fs::path& path,size_t limit){
    check(!fs::is_symlink(path) && fs::is_regular_file(path) && fs::file_size(path)<=limit,"invalid asset path or size");
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> ctx(EVP_MD_CTX_new(),EVP_MD_CTX_free);
    check(ctx && EVP_DigestInit_ex(ctx.get(),EVP_sha256(),nullptr)==1,"SHA-256 unavailable");
    std::ifstream stream(path,std::ios::binary);
    char buf[65536];
    size_t total=0;
    while(stream){
        stream.read(buf,sizeof(buf));
        auto bytes=stream.gcount();
        total+=bytes;
        check(total<=limit && EVP_DigestUpdate(ctx.get(),buf,bytes)==1,"hash read failed");
    }
    unsigned char hash[32];unsigned int length=0;
    check(stream.eof() && total==fs::file_size(path) && EVP_DigestFinal_ex(ctx.get(),hash,&length)==1
          && length==32,"file changed while hashing");
    std::ostringstream out;
    for(auto b:hash)out<<std::hex<<std::setw(2)<<std::setfill('0')<<int(b);
    return out.str();
}
ClearanceError::ClearanceError(const JsonV& report)
    :std::runtime_error(report.toStyledString()),code(report["status"]=="FAIL"?2:3){}
void checkPose(Sample& s,const contact::Options& opt){
    s.info["collision"]=contact::audit(s.mesh,s.info,opt);
    if(!contact::passed(s.info["collision"]))throw ClearanceError(s.info["collision"]);
}
void saveSample(const fs::path& dir,Sample& s){
    check(contact::passed(s.info["collision"]) && s.colors.size()==s.mesh.points.size(),"unchecked outfit");
    layer::writeMesh(dir,s.mesh,s.info,false,17);
    std::ofstream out(dir/"color.f32",std::ios::binary);
    out.write(reinterpret_cast<const char*>(s.colors.data()),sizeof(RGB)*s.colors.size());
    out.close();
    check(bool(out),"color write failed");
    s.info["albedo"]="sRGB";
    s.info["diagnostic_only"]=false;
    s.info["files"]["mesh.obj"]=fileDigest(dir/"mesh.obj");
    s.info["files"]["color.f32"]=fileDigest(dir/"color.f32");
    layer::report(dir,s.info);
    check(fs::file_size(dir/"report.json")<=1024*1024,"report exceeds reader budget");
}
} // namespace outfit
