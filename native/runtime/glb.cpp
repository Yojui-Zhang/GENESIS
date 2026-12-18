// Binary glTF 2.0 export of local GENESIS assets. No external buffers or scripts.
#include "rigid.hpp"
#include "asset_mesh.hpp"
#include "verified_bytes.hpp"
#include <png.h>
#include <iostream>
#include <sstream>
#include <locale>
#include <map>

namespace {
using namespace layer;
using std::string;
using Float3=std::array<float,3>;
using array2=std::array<float,2>;
using JsonValue=Json::Value;

double linear(double v) {return v<=.04045 ? v/12.92 : std::pow((v+.055)/1.055,2.4);}
double srgb(double v) {return v<=.0031308 ? v*12.92 : 1.055*std::pow(v,1/2.4)-.055;}
Vec yup(Vec v) {return {v[0],v[2],-v[1]};}
Vec times(Vec v,double scale){for(auto& x:v)x*=scale;return v;}
JsonValue values(Vec v){JsonValue a(Json::arrayValue);for(auto x:v)a.append(x);return a;}
Vec normalized(Vec v) {
    const double norm=std::sqrt(dot(v,v));
    check(norm>0 && std::isfinite(norm),"degenerate vector");
    return times(v,1/norm);
}
Float3 convert(Vec v){return {float(v[0]),float(v[1]),float(v[2])};}

struct Writer {
    JsonValue doc;
    std::vector<uint8_t> buffer;
    Writer() {
        doc["asset"]["version"]="2.0";
        doc["asset"]["generator"]="GENESIS Lite";
        doc["scene"]=0;
        doc["scenes"][0]["name"]="GENESIS";
        doc["materials"][0]["name"]="Gray surface";
        auto& mat=doc["materials"][0]["pbrMetallicRoughness"];
        mat["metallicFactor"]=0.;
        mat["roughnessFactor"]=.65;
    }
    int view(const void* start,size_t bytes,int target=0) {
        check(bytes>0 && buffer.size()+bytes<=512*1024*1024,"GLB size budget exceeded");
        JsonValue v;
        v["buffer"]=0;v["byteLength"]=Json::UInt(bytes);
        v["byteOffset"]=Json::UInt(buffer.size());
        if(target)v["target"]=target;
        doc["bufferViews"].append(v);
        auto p=static_cast<const uint8_t*>(start);
        buffer.insert(buffer.end(),p,p+bytes);
        while(buffer.size()%4)buffer.push_back(0);
        return int(doc["bufferViews"].size())-1;
    }
    template<class T> int accessor(const std::vector<T>& data,const char* kind,bool indices=false) {
        JsonValue a;
        a["componentType"]=indices?5125:5126;
        a["type"]=kind;
        a["count"]=Json::UInt(data.size());
        a["bufferView"]=view(data.data(),data.size()*sizeof(T),indices?34963:34962);
        doc["accessors"].append(a);
        return int(doc["accessors"].size())-1;
    }
    int positions(const std::vector<Float3>& data) {
        auto key=accessor(data,"VEC3");
        Vec lo{1.e30,1.e30,1.e30},hi{-1.e30,-1.e30,-1.e30};
        for(auto p:data)for(int d=0;d<3;++d){
            lo[d]=std::min(lo[d],double(p[d]));hi[d]=std::max(hi[d],double(p[d]));
        }
        doc["accessors"][key]["min"]=values(lo);
        doc["accessors"][key]["max"]=values(hi);
        return key;
    }
    int texture(const std::vector<uint8_t>& pixels,int width,const char* name) {
        png_image png{};
        png.version=PNG_IMAGE_VERSION;
        png.width=width;png.height=width;png.format=PNG_FORMAT_RGB;
        png_alloc_size_t bytes=0;
        check(png_image_write_to_memory(&png,nullptr,&bytes,0,pixels.data(),0,nullptr),"PNG packing");
        std::vector<uint8_t> raw(bytes);
        check(png_image_write_to_memory(&png,raw.data(),&bytes,0,pixels.data(),0,nullptr),"PNG encoding");
        png_image_free(&png);
        int id=int(doc["images"].size());
        auto& image=doc["images"][id];
        image["bufferView"]=view(raw.data(),bytes);
        image["mimeType"]="image/png";
        image["name"]=name;
        doc["textures"][id]["source"]=id;
        doc["textures"][id]["sampler"]=0;
        return id;
    }
    void material(const fs::path& source,int w) {
        check(w>=16 && w<=512 && !fs::is_symlink(source),"material size");
        int area=w*w;
        auto maps=read<float>(source,8*area);
        auto channel=[&](int c,int i){
            double v=maps[c*area+i];
            check(v>=0 && v<=1,"invalid material value");
            return v;
        };
        auto byte=[](double x){return uint8_t(std::lround(255*std::clamp(x,0.,1.)));};
        std::vector<uint8_t> rgb(3*area),mr(3*area),normal(3*area);
        for(int i=0;i<area;++i) {
            for(int d=0;d<3;++d){
                rgb[3*i+d]=byte(srgb(channel(d,i)));
                normal[3*i+d]=byte(channel(d+5,i));
            }
            mr[3*i]=255;mr[3*i+1]=byte(channel(3,i));mr[3*i+2]=byte(channel(4,i));
        }
        auto& shader=doc["materials"][0];
        auto& pbr=shader["pbrMetallicRoughness"];
        shader["name"]="Generated PBR";
        pbr["metallicFactor"]=1.;pbr["roughnessFactor"]=1.;
        doc["samplers"][0]["wrapS"]=10497;
        doc["samplers"][0]["wrapT"]=33071;
        pbr["baseColorTexture"]["index"]=texture(rgb,w,"Base color");
        pbr["metallicRoughnessTexture"]["index"]=texture(mr,w,"Roughness and metal");
        shader["normalTexture"]["index"]=texture(normal,w,"Tangent normals");
        shader["extras"]["uv"]="cylindrical preview";
    }
    void write(const fs::path& path) {
        doc["buffers"][0]["byteLength"]=Json::UInt(buffer.size());
        Json::StreamWriterBuilder cfg;cfg["indentation"]="";
        string text=Json::writeString(cfg,doc);
        while(text.size()%4)text+=" ";
        uint32_t total=uint32_t(28+buffer.size()+text.size());
        uint32_t front[]={0x46546c67,2,total,uint32_t(text.size()),0x4e4f534a};
        uint32_t binary[]={uint32_t(buffer.size()),0x004e4942};
        std::ofstream output(path,std::ios::binary);
        output.write(reinterpret_cast<const char*>(front),sizeof(front));
        output.write(text.data(),text.size());
        output.write(reinterpret_cast<const char*>(binary),sizeof(binary));
        output.write(reinterpret_cast<const char*>(buffer.data()),buffer.size());
        output.close();
        check(bool(output),"GLB write failure");
    }
};

struct Part {
    int id=0;
    Vec origin{};
    Rigid pose;
};

void add(Writer& file,const Mesh& mesh,const JsonValue& link,const JsonValue& angles,
         std::map<string,Part>& nodes,double scale,const std::vector<Float3>& colors,bool uv) {
    auto& doc=file.doc;
    const auto name=link["id"].asString();
    check(!name.empty() && !nodes.count(name),"invalid link");
    Part current,parent;
    current.id=int(nodes.size());
    JsonValue node;
    node["name"]=name;node["mesh"]=current.id;
    for(auto key:{"role","kind","item_id","geometry_sha256","color_sha256"})
        if(link.isMember(key))node["extras"][key]=link[key];
    if(link.isMember("parent")) {
        const auto key=link["parent"].asString();
        check(nodes.count(key),"unresolved parent");
        parent=nodes.at(key);
        doc["nodes"][parent.id]["children"].append(current.id);
    } else doc["scenes"][0]["nodes"].append(current.id);
    current.pose=parent.pose;
    if(link.isMember("joint")) {
        const auto& joint=link["joint"];
        double a=angles.isMember(name)?scalar(angles[name]):0.;
        current.pose=parent.pose.times(hinge(joint,a));
        current.origin=layer::vector(joint["pivot"]);
        auto axis=yup(normalized(layer::vector(joint["axis"])));
        node["rotation"]=values(times(axis,std::sin(a/2)));
        node["rotation"].append(std::cos(a/2));
        node["extras"]["hinge_axis"]=values(axis);
        node["extras"]["angle_radians"]=a;
        node["extras"]["limits_radians"]=joint["limit"];
    }
    nodes.emplace(name,current);
    node["translation"]=values(times(yup(minus(current.origin,parent.origin)),scale));
    doc["nodes"].append(node);
    int start=link["first_vertex"].asInt(),n=link["vertices"].asInt();
    int offset=link["first_face"].asInt(),count=link["faces"].asInt();
    check(n>0 && start>=0 && start<=int(mesh.points.size())-n &&
          count>0 && offset>=0 && offset<=int(mesh.faces.size())-count,"mesh range");
    std::vector<Float3> points, normals;
    std::vector<array2> coords;
    std::vector<Vec> sums(n);
    std::vector<uint32_t> indices;
    std::unordered_map<int,int> seam;
    for(int i=0;i<n;++i) {
        Vec p=mesh.points[start+i], local{};
        auto q=minus(p,current.pose.translation);
        for(int r=0;r<3;++r)for(int d=0;d<3;++d)
            local[d]+=q[r]*current.pose.rows[r][d];
        points.push_back(convert(times(yup(minus(local,current.origin)),scale)));
        if(uv)coords.push_back({float(.5+std::atan2(p[1],p[0])/6.283185307179586),float(.5-.5*p[2])});
    }
    for(int i=0;i<count;++i) {
        auto f=mesh.faces[offset+i];
        for(int& j:f){j-=start;check(j>=0 && j<n,"face crosses links");}
        auto edge=[&](int a,int b) {
            Vec v{};
            for(int d=0;d<3;++d)v[d]=points[f[b]][d]-points[f[a]][d];
            return v;
        };
        auto normal=cross(edge(0,1),edge(0,2));
        check(dot(normal,normal)>0,"GLB precision collapses a triangle");
        float lo=1,hi=0;
        for(int j:f) {
            for(int d=0;d<3;++d)sums[j][d]+=normal[d];
            if(uv){lo=std::min(lo,coords[j][0]);hi=std::max(hi,coords[j][0]);}
        }
        for(int j:f) {
            if(uv && hi-lo>.5f && coords[j][0]<.5f) {
                auto [it,inserted]=seam.emplace(j,int(points.size()));
                if(inserted) {
                    points.push_back(points[j]);
                    coords.push_back({coords[j][0]+1,coords[j][1]});
                }
                j=it->second;
            }
            indices.push_back(j);
        }
    }
    for(auto s:sums)normals.push_back(convert(normalized(s)));
    normals.resize(points.size());
    for(auto [j,idx]:seam)normals[idx]=normals[j];
    JsonValue p;
    p["attributes"]["POSITION"]=file.positions(points);
    p["attributes"]["NORMAL"]=file.accessor(normals,"VEC3");
    if(!colors.empty()){
        check(colors.size()==mesh.points.size() && points.size()==size_t(n),"wrong color count");
        std::vector<Float3> partColors(colors.begin()+start,colors.begin()+start+n);
        p["attributes"]["COLOR_0"]=file.accessor(partColors,"VEC3");
    }
    if(uv)p["attributes"]["TEXCOORD_0"]=file.accessor(coords,"VEC2");
    p["indices"]=file.accessor(indices,"SCALAR",true);
    p["material"]=0;
    if(!colors.empty() && link.isMember("roughness")){
        double rough=scalar(link["roughness"]),metal=scalar(link["metallic"]);
        check(rough>=0 && rough<=1 && metal>=0 && metal<=1,"material outside range");
        auto& mat=doc["materials"][current.id];
        mat["name"]=name;
        mat["pbrMetallicRoughness"]["metallicFactor"]=metal;
        mat["pbrMetallicRoughness"]["roughnessFactor"]=rough;
        p["material"]=current.id;
    }
    doc["meshes"][current.id]["name"]=name;
    doc["meshes"][current.id]["primitives"].append(p);
}
} // namespace

int main(int argc,char** argv) try {
    check(argc>=3,"genesis-glb ASSET_DIR NEW_FILE.glb [--gray] [--meters-per-unit VALUE] [--diagnostic]");
    fs::path dir=argv[1],target=argv[2];
    check(target.extension()==".glb" && !fs::exists(target),"new .glb file required");
    bool gray=false,diagnostic=false;
    double scale=0;
    for(int i=3;i<argc;++i) {
        string key=argv[i];
        if(key=="--gray") gray=true;
        else if(key=="--diagnostic") diagnostic=true;
        else if(key=="--meters-per-unit" && ++i<argc){
            string val=argv[i];
            size_t used=0;
            scale=std::stod(val,&used);
            check(used==val.size() && scale>1.e-9 && scale<=1.e4,"invalid meters per unit");
        } else throw std::invalid_argument("invalid GLB option");
    }
    const auto meta=loadJson(dir/"report.json");
    check(!meta.isMember("rejected") && !fs::exists(dir/"REJECTED.json"),"rejected asset");
    check(diagnostic || !meta.get("diagnostic_only",false).asBool(),"collision gate did not pass; diagnostic export only");
    const bool outfit=meta["format"]=="outfit-asset-v1";
    if(outfit){
        check(meta["collision"]["status"]=="PASS","uncleared outfit");
        for(auto name:{"mesh.obj","color.f32"}){
            check(!fs::is_symlink(dir/name),"invalid outfit asset");
            verifiedBytes(dir/name,meta["files"][name].asString(),256ull<<20);
        }
    }
    const auto mesh=loadMesh(dir/"mesh.obj");
    Writer file;
    std::map<string,Part> nodes;
    auto& extra=file.doc["asset"]["extras"];
    extra["diagnostic_only"]=meta.get("diagnostic_only",false);
    extra["collision_status"]=meta["collision"].get("status","UNVERIFIED");
    extra["unit_source"]=scale!=0?"user":meta.isMember("meters_per_unit")?"recorded":"normalized";
    if(!scale)scale=scalar(meta.get("meters_per_unit",1.));
    check(scale>1.e-9,"invalid scale factor");
    extra["meters_per_unit"]=scale;
    for(auto k:{"name","revision","seed","prompt","input_sha256","mesh_source"})
        if(meta.isMember(k))extra[k]=meta[k];
    std::vector<Float3> colors;
    auto color=dir/"color.f32",material=dir/"material.f32";
    if(!gray && fs::exists(color)){
        check(!fs::is_symlink(color),"invalid color source");
        colors=read<Float3>(color,mesh.points.size());
        for(auto& c:colors)for(float& x:c){
            check(x>=0 && x<=1,"display color range");x=float(linear(x));
        }
    }
    if(meta["format"]=="assembly-fields-v1" || outfit) {
        check(meta["links"].isArray() && meta["links"].size()>0 && meta["links"].size()<=10000,"invalid link count");
        int faces=0,vertices=0;
        for(const auto& link:meta["links"]) {
            check(link["first_face"]==faces && link["first_vertex"]==vertices,"non-contiguous links");
            add(file,mesh,link,meta["pose"],nodes,scale,colors,false);
            faces+=link["faces"].asInt();vertices+=link["vertices"].asInt();
        }
        check(faces==int(mesh.faces.size()) && vertices==int(mesh.points.size()),"incomplete links");
    } else {
        bool uv=false;
        if(!colors.empty()){
            auto& mat=file.doc["materials"][0];
            mat["name"]="Inferred vertex color";
            mat["extras"]["source"]="display-color estimate with lighting";
        } else if(!gray && fs::exists(material)) {
            file.material(material,meta["model"]["material"]["size"].asInt());uv=true;
        }
        JsonValue link;
        link["id"]="GENESIS";
        link["vertices"]=int(mesh.points.size());link["faces"]=int(mesh.faces.size());
        link["first_vertex"]=0;link["first_face"]=0;
        add(file,mesh,link,JsonValue(),nodes,scale,colors,uv);
    }
    auto staging=fs::path(target.string()+".stage-"+std::to_string(getpid()));
    Stage stage(staging);
    auto tmp=stage.path/"asset.glb";
    file.write(tmp);
    fs::create_hard_link(tmp,target);
    std::cout<<target<<" "<<nodes.size()<<" node(s) "<<mesh.faces.size()<<" triangles\n";
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
