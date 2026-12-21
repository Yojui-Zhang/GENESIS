// R2c–f: offline, pinned surface replay only.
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

static auto readAtlas(const fs::path& root,const string& file,const string& sha,size_t size,bool multi) {
    if(!multi) return read(root,file,sha,size);
    check(sha.size()==64 && sha.find_first_not_of("0123456789abcdef")==string::npos,"atlas key");
    return read(root.parent_path(),sha+".u8",sha,size);
}

struct Node {
    string label,material,manifest,colour,normal,source;
    size_t width=2048;
    unsigned id=0;
    int transmission=0;
};

// Only immutable source bytes move to the next node. Never retain geometry,
// UVs, authorizations, transformed normals or samples across node boundaries.
struct AtlasBytes {
    std::vector<unsigned char> colour,normal;
};

struct Usage {
    size_t loads=0,loaded=0,peak=0;
};

static void renderNode(const fs::path& root,const fs::path& dest,const Node& node,
                         bool normals,bool partial,execution::Resources& resources,Usage& usage,
                         AtlasBytes* incoming=nullptr,AtlasBytes* outgoing=nullptr) {
    execution::Resources::Scope scope(resources);
    const size_t width=node.width;
    check(!fs::is_symlink(root),"input directory");
    const auto manifest=read(root,"parts.txt",node.manifest,4096);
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
    if(node.id)
        check(parts==1 && labels.front()==node.label && asset=="FlightHelmet" &&
              source==node.source && texture==node.colour,"node binding");
    if(node.id) {
        string material;
        unsigned part;
        size_t resolution;
        int transmission;
        check(bool(in>>part>>material>>resolution>>transmission) && part==node.id &&
              material==node.material && resolution==width && transmission==node.transmission,
              "material binding");
    }
    NormalAtlas atlas;
    atlas.width=width;
    if(normals) {
        string basis,map;
        check(bool(in>>basis>>map>>atlas.sx>>atlas.sy>>atlas.angle>>atlas.dx>>atlas.dy),
              "missing normal inputs");
        auto data=read(root,"frames.f64",basis,8<<20);
        check(data.size()==mesh.points.size()*sizeof(NormalAtlas::Frame),"frame count");
        atlas.frames.resize(mesh.points.size());
        std::memcpy(atlas.frames.data(),data.data(),data.size());
        atlas.validateFrames();
        if(node.id) check(map==node.normal,"normal binding");
        if(incoming) atlas.pixels=std::move(incoming->normal);
        else atlas.pixels=readAtlas(root,"normal.u8",map,width*width*3,node.id);
        check(atlas.pixels.size()==width*width*3,"normal size");
    }
    string extra;
    check(!(in>>extra) && owners.size()==count,"incomplete mapping");
    using UV=std::array<double,2>;
    std::vector<UV> uv(mesh.points.size());
    auto raw=read(root,"uv.f64",coords,2<<20);
    check(raw.size()==uv.size()*sizeof(UV),"UV size");
    std::memcpy(uv.data(),raw.data(),raw.size());
    for(auto v:uv) for(auto x:v) check(x>=0 && x<=1,"UV range");
    const size_t size=width*width*5;
    auto pixels=incoming ? std::move(incoming->colour) : readAtlas(root,"atlas.u8",texture,size,node.id);
    check(pixels.size()==size,"texture size");

    if(!incoming) {
        ++usage.loads;
        usage.loaded+=pixels.size()+atlas.pixels.size();
    }
    const string revision=source+"/"+node.manifest;
    if(node.id) for(auto& owner:owners) owner.part=node.id;
    const auto faces=mesh.faces;
    Snapshot snap(asset,revision,std::move(mesh),std::move(owners),resources);
    auto address=[&](const string& label,size_t face) {
        auto it=std::find(labels.begin(),labels.end(),label);
        unsigned id=it==labels.end() ? 0 : unsigned(it-labels.begin()+1);
        if(node.id && id) id=node.id;
        return Anchor{asset,revision,id,1,face,Snapshot::centre};
    };
    Json::Value log;
    for(size_t i=0;i<parts;++i) {
        auto a=address(labels[i],offsets[i]);
        check(snap.accepts(a,false),"missing match");
        if(node.id) {
            auto swapped=a;
            swapped.part=node.id==1 ? 2 : 1;
            check(!snap.accepts(swapped,false),"part swap");
        }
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
        auto index=[width](double x){ return size_t(x*width)%width; };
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
    layer::Stage stage(dest);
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
    if(node.id) {
        log["material"]=node.material;
        log["part"]=node.id;
        log["width"]=Json::UInt64(width);
        log["transmission"]=node.transmission ? "unknown" : "absent";
        log["atlas_reused"]=bool(incoming);
    }
    layer::report(stage.path,log);
    stage.commit();
    if(outgoing) {
        outgoing->colour=std::move(pixels);
        outgoing->normal=std::move(atlas.pixels);
    }
    usage.peak=std::max(usage.peak,resources.retained());
}

static void stream(const fs::path& root,const string& sha,const fs::path& dest,
                   execution::Resources& resources) {
    auto raw=read(root,"scene.txt",sha,8192);
    std::istringstream text(string(raw.begin(),raw.end()));
    std::array<Node,6> nodes;
    std::set<string> labels;
    string source;
    check(bool(text>>source) && source.size()==64,"missing revision");
    unsigned id=0;
    for(auto& n:nodes) {
        n.source=source;
        n.id=++id;
        check(bool(text>>n.label>>n.material>>n.width>>n.transmission>>n.manifest>>n.colour>>n.normal)
              && labels.insert(n.label).second && (n.width==1024 || n.width==2048)
              && (n.transmission==0 || n.transmission==1),"bad node descriptor");
    }
    string extra;
    check(!(text>>extra),"extra nodes");
    layer::Stage stage(dest);
    Usage usage;
    for(size_t i=0;i<nodes.size();) {
        execution::Resources::Scope pair(resources);
        auto& n=nodes[i];
        const auto bytes=n.width*n.width*8;
        const bool reuse=i+1<nodes.size() && n.width==nodes[i+1].width &&
                         n.colour==nodes[i+1].colour && n.normal==nodes[i+1].normal &&
                         resources.reserve(bytes);
        AtlasBytes shared;
        for(unsigned j=0;j<(reuse?2u:1u);++j,++i) {
            string dir=std::to_string(i);
            renderNode(root/dir,stage.path/dir,nodes[i],true,true,resources,usage,
                       j ? &shared : nullptr, reuse && !j ? &shared : nullptr);
        }
    }
    check(resources.retained()==0,"reservation leak");
    Json::Value log;
    log["loads"]=Json::UInt64(usage.loads);
    log["atlas_bytes"]=Json::UInt64(usage.loaded);
    log["peak_reserved"]=Json::UInt64(usage.peak);
    log["scene"]=sha;
    layer::report(stage.path,log);
    stage.commit();
}

int main(int argc,char** argv) try {
    const bool partial=argc==5 && string(argv[4])=="--partial-normals";
    const bool normals=partial || (argc==5 && string(argv[4])=="--normals");
    const bool multi=argc==5 && string(argv[4])=="--stream";
    check(argc==4 || normals || multi,"directory manifest-sha output [--normals|--partial-normals|--stream]");
    fs::path root=argv[1];
    check(!fs::is_symlink(root),"input directory");
    execution::Resources resources("pbr");
    if(multi) stream(root,argv[2],argv[3],resources);
    else {
        Node node;
        node.manifest=argv[2];
        Usage usage;
        renderNode(root,argv[3],node,normals,partial,resources,usage);
    }
    return 0;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
