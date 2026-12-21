// R2c: offline, pinned, single-atlas GLB extraction only.
#include "asset_mesh.hpp"
#include "normal_atlas.hpp"
#include "surface_binding.hpp"
#include "verified_bytes.hpp"
#include <cstring>
#include <iostream>
#include <set>

using namespace binding;
using layer::check;
using std::string;

static auto read(const fs::path& dir, const string& file, const string& sha, size_t limit) {
    const auto path=dir/file;
    check(!fs::is_symlink(path),"symlink");
    return verifiedBytes(path,sha,limit);
}

static double linear(unsigned char code) {
    double v=code/255.;
    return v<=.04045 ? v/12.92 : std::pow((v+.055)/1.055,2.4);
}

int main(int argc,char** argv) try {
    const bool partial=argc==5 && string(argv[4])=="--partial-normals";
    const bool normals=partial || (argc==5 && string(argv[4])=="--normals");
    check(argc==4 || normals,"directory manifest-sha output [--normals|--partial-normals]");
    fs::path root=argv[1];
    check(!fs::is_symlink(root),"input directory");
    const auto manifest=read(root,"parts.txt",argv[2],4096);
    std::istringstream in(string(manifest.begin(),manifest.end()));
    string asset,source,geometry,coords,texture;
    unsigned parts;
    check(bool(in>>asset>>source>>geometry>>coords>>texture>>parts) &&
          source.size()==64 && parts>0 && parts<=16,"invalid manifest");
    auto bytes=read(root,"mesh.obj",geometry,4<<20);
    std::istringstream obj(string(bytes.begin(),bytes.end()));
    Mesh mesh=layer::parseMesh(obj,true);
    const size_t count=mesh.faces.size();
    check(count<=50000,"too many faces");
    std::vector<Owner> owners;
    std::vector<string> labels;
    std::vector<size_t> offsets;
    std::set<string> seen;
    for(unsigned i=1;i<=parts;++i) {
        size_t n;
        string label;
        check(bool(in>>label>>n) && seen.insert(label).second &&
              n>0 && n<=count-owners.size(),"bad part");
        labels.push_back(label);
        offsets.push_back(owners.size());
        owners.insert(owners.end(),n,Owner{i,1,true});
    }
    NormalAtlas atlas;
    if(normals) {
        string basis,map;
        check(bool(in>>basis>>map>>atlas.sx>>atlas.sy>>atlas.angle>>atlas.dx>>atlas.dy),
              "missing normal inputs");
        auto data=read(root,"frames.f64",basis,8<<20);
        check(data.size()==mesh.points.size()*sizeof(NormalAtlas::Frame),"frame count");
        atlas.frames.resize(mesh.points.size());
        std::memcpy(atlas.frames.data(),data.data(),data.size());
        atlas.validateFrames();
        atlas.pixels=read(root,"normal.u8",map,2048*2048*3);
        check(atlas.pixels.size()==2048*2048*3,"normal size");
    }
    string extra;
    check(!(in>>extra) && owners.size()==count,"incomplete mapping");
    using UV=std::array<double,2>;
    std::vector<UV> uv(mesh.points.size());
    auto raw=read(root,"uv.f64",coords,2<<20);
    check(raw.size()==uv.size()*sizeof(UV),"UV size");
    std::memcpy(uv.data(),raw.data(),raw.size());
    for(auto v:uv) for(auto x:v) check(x>=0 && x<=1,"UV range");
    constexpr size_t width=2048, size=width*width*5;
    const auto pixels=read(root,"atlas.u8",texture,size);
    check(pixels.size()==size,"texture size");

    execution::Resources resources("pbr");
    const string revision=source+"/"+argv[2];
    const auto faces=mesh.faces;
    Snapshot snap(asset,revision,std::move(mesh),std::move(owners),resources);
    auto address=[&](const string& label,size_t face) {
        auto it=std::find(labels.begin(),labels.end(),label);
        unsigned id=it==labels.end() ? 0 : unsigned(it-labels.begin()+1);
        return Anchor{asset,revision,id,1,face,Snapshot::centre};
    };
    Json::Value log;
    for(size_t i=0;i<parts;++i) {
        auto a=address(labels[i],offsets[i]);
        check(snap.accepts(a,false),"missing match");
        auto bad=a; bad.asset+="x"; check(!snap.accepts(bad,false),"asset");
        bad=a; bad.revision+="old"; check(!snap.accepts(bad,false),"revision");
        check(!snap.accepts(address("",a.face),false),"missing label");
        auto other=parts==1 ? "unknown" : labels[(i+1)%parts];
        check(!snap.accepts(address(other,a.face),false),"wrong label");
        log["checked"].append(labels[i]);
    }

    using Sample=std::array<double,7>;
    size_t samples=0;
    std::vector<Sample> cache;
    std::vector<Direction> directions;
    if(resources.reserve(count*(sizeof(Sample)+(normals?sizeof(Direction):0)))) {
        cache.resize(count);
        if(normals) directions.resize(count);
    }
    auto sample=[&](size_t i) {
        ++samples;
        auto f=faces[i];
        auto coord=[&](int d) {
            return (uv[f[0]][d]+uv[f[1]][d]+uv[f[2]][d])/3.;
        };
        double u=coord(0),v=coord(1);
        auto index=[](double x){ return size_t(x*width)%width; };
        auto pixel=&pixels[5*(index(v)*width+index(u))];
        double r=linear(pixel[0]),g=linear(pixel[1]),b=linear(pixel[2]);
        return Sample{u,v,r,g,b,pixel[3]/255.,pixel[4]/255.};
    };
    // This mask is part of the result, independent of the optional cache.
    std::vector<unsigned char> valid;
    if(partial) {
        valid.reserve(count);
        for(const auto& f:faces) valid.push_back(atlas.coherent(f));
    }
    size_t decodes=0;
    layer::Stage stage(argv[3]);
    std::ofstream out(stage.path/"samples.f64",std::ios::binary);
    for(int pass=0;pass<3;++pass) {
        size_t part=0;
        for(size_t i=0;i<count;++i) {
            if(part+1<parts && i==offsets[part+1]) ++part;
            auto a=address(labels[part],i);
            auto rest=snap.resolve(a);
            auto& p=rest.point;
            auto& n=rest.normal;
            if(!cache.empty() && !pass) cache[i]=sample(i);
            auto [u,v,r,g,b,rough,metal]=cache.empty()?sample(i):cache[i];
            Direction normal{};
            const bool unknown=partial && !valid[i];
            if(unknown) {
                normal.tangent.fill(std::numeric_limits<double>::quiet_NaN());
                normal.scene=normal.tangent;
            } else if(normals) {
                if(directions.empty() || !pass) ++decodes;
                if(directions.empty()) normal=atlas.decode(faces[i],u,v);
                else {
                    if(!pass) directions[i]=atlas.decode(faces[i],u,v);
                    normal=directions[i];
                }
            }
            double nx=normals ? normal.scene[0] : n[0];
            double light=unknown ? std::numeric_limits<double>::quiet_NaN() : .2+.8*std::max(0.,pass==2 ? -nx:nx);
            double row[]={double(a.part),p[0],p[1],p[2],n[0],n[1],n[2],u,v,
                          r,g,b,rough,metal,pass==1?p[0]:p[1],p[2],
                          light*r,light*g,light*b};
            out.write(reinterpret_cast<const char*>(row),sizeof row);
            if(normals) {
                out.write(reinterpret_cast<const char*>(normal.tangent.data()),3*sizeof(double));
                out.write(reinterpret_cast<const char*>(normal.scene.data()),3*sizeof(double));
            }
        }
    }
    out.close();
    check(bool(out),"write");
    if(partial) {
        std::ofstream mask(stage.path/"normal_valid.u8",std::ios::binary);
        mask.write(reinterpret_cast<const char*>(valid.data()),valid.size());
        mask.close();
        check(bool(mask),"mask write");
        log["unknown"]=Json::UInt64(std::count(valid.begin(),valid.end(),0));
        log["normal_decodes"]=Json::UInt64(decodes);
    }
    log["samples"]=Json::UInt64(samples);
    log["calls"]=Json::UInt64(snap.evaluations());
    log["bytes"]=Json::UInt64(resources.retained());
    layer::report(stage.path,log);
    stage.commit();
    return 0;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
