#include "network.hpp"
#include "layer_io.hpp"
#include <chrono>
#include <iostream>
#include <memory>
#include <unistd.h>

namespace {
constexpr int N=139, P=N*N, B=8192, D=10;
constexpr float step=1.f/69;
Field readField(const fs::path& p,size_t n){
    Field v(n);
    std::ifstream in(p,std::ios::binary);
    require(fs::file_size(p)==n*sizeof(float) && bool(in.read((char*)v.data(),n*sizeof(float))),"wrong input size");
    for(float x:v) require(std::isfinite(x) && std::abs(x)<=2,"invalid value");
    return v;
}
void save(const fs::path& p,const Field& x){
    std::ofstream out(p,std::ios::binary);
    out.write((const char*)x.data(),x.size()*sizeof(float));
    out.close();
    require(bool(out),"write failed");
}
float interpolate(const Field& v,int i,int j,int k){
    float s=0;
    for(int a=i/2;a<=(i+1)/2;++a)
    for(int b=j/2;b<=(j+1)/2;++b)
    for(int c=k/2;c<=(k+1)/2;++c) s+=v[(a*70+b)*70+c];
    return s/(1<<((i%2)+(j%2)+(k%2)));
}
float offset(const Field& depth,int q,float z){
    return std::max(depth[q]-z,depth[q+P]+z);
}
// Sorted axis triples keep axis permutations equivalent.
using Triple=std::array<float,3>;
Triple ray(const Field& depth,int q,float z){
    float center=offset(depth,q,z), low=center;
    for(int delta:{-1,1,-N,N}) low=std::min(low,offset(depth,q+delta,z));
    return {std::clamp(center/step,-5.f,5.f),std::clamp(low/step,-5.f,5.f),
            std::clamp((-depth[q]-depth[q+P])/step,0.f,10.f)};
}
// A wall thinner than one lattice interval may have both samples outside.
// Propose the closest node only when all cameras agree to within half a cell.
int supportWall(Field& field,const Field& depth){
    std::vector<int> change;
    for(int d=0;d<3;++d) for(int side=0;side<2;++side){
        for(int a=1;a<N-1;++a) for(int b=1;b<N-1;++b){
            float hit=depth[(2*d+side)*P+a*N+b];
            if(hit==2) continue;
            int c=int(std::round((1+(side?-hit:hit))/step));
            int dir=side?-1:1;
            if(c<=1 || c>=N-2) continue;
            int p[3];p[d]=c;p[(d+1)%3]=a;p[(d+2)%3]=b;
            int idx=p[0]*P+p[1]*N+p[2];
            if(field[idx]<0 || field[idx+dir*(d==0?P:d==1?N:1)]<0) continue;
            bool supported=true;
            for(int axis=0;axis<3;++axis){
                int q=2*axis*P+p[(axis+1)%3]*N+p[(axis+2)%3];
                if(offset(depth,q,p[axis]*step-1)>.5f*step) supported=false;
            }
            if(supported) change.push_back(idx);
        }
    }
    std::sort(change.begin(),change.end());
    change.erase(std::unique(change.begin(),change.end()),change.end());
    for(auto i:change) field[i]=-.25f*step;
    return int(change.size());
}

// An observed first/last hit can determine a vertex's axial coordinate exactly.
// Only use hits bracketed by the same sign change on the same lattice edge.
// Interior intersections and the cell connectivity remain untouched.
void alignHits(Mesh& mesh,const Field& field,const Field& depth,Json::Value& log) {
    int aligned=0,limited=0;
    double moved=0;
    for(auto& v:mesh.points) {
        int p[3],axis=0;
        double distance=0;
        for(int d=0;d<3;++d) {
            double q=(v[d]+1.)*69;
            p[d]=int(std::round(q));
            double fraction=std::abs(q-p[d]);
            if(fraction>distance){distance=fraction;axis=d;}
        }
        // VTK stores vertices in single precision, so almost integral positions
        // do not identify an edge reliably enough to move them.
        if(distance<1.e-5) continue;
        p[axis]=int(std::floor((v[axis]+1.)*69));
        int idx=p[0]*P+p[1]*N+p[2];
        int diff=axis==0?P:(axis==1?N:1);
        if((field[idx]<0)==(field[idx+diff]<0)) continue;
        bool leaving=field[idx]<0;
        int k=(2*axis+leaving)*P+p[(axis+1)%3]*N+p[(axis+2)%3];
        if(depth[k]==2) continue;
        double coord=leaving?-depth[k]:depth[k];
        double t=(coord+1.)*69-p[axis];
        if(t<0 || t>1) continue;
        double bounded=std::clamp(t,.001,.999);
        if(bounded!=t) ++limited;
        double next=(p[axis]+bounded)/69.-1.;
        moved+=std::abs(next-v[axis]);
        v[axis]=next;
        ++aligned;
    }
    layer::validate(mesh);
    log["aligned_hits"]=aligned;
    log["limited_hits"]=limited;
    log["mean_displacement"]=moved/std::max(1,aligned);
    log["mesh_source"]="depth field plus bracketed measured hits";
}
struct Stage {
    fs::path dir;
    ~Stage(){std::error_code ec;fs::remove_all(dir,ec);}
};
}
int main(int argc,char** argv) try {
    const auto start=std::chrono::steady_clock::now();
    require(argc>=5,"genesis-depth PRIOR70 DEPTH139 features|hull|MODEL_DIR NEW_DIR [MAX_ACTIVE] [--wall-support|--keep-hull] [--snap-hits] [--no-preview] [--no-field]");
    const fs::path dest=argv[4], temp=dest.string()+".tmp-"+std::to_string(getpid());
    const std::string mode=argv[3];
    bool walls=false,keep=false,snap=false,previewImages=true,dump=true;
    size_t budget=1000000;
    for(int i=5;i<argc;++i){
        std::string key=argv[i];
        if(key=="--wall-support") walls=true;
        else if(key=="--keep-hull") keep=true;
        else if(key=="--snap-hits") snap=true;
        else if(key=="--no-preview") previewImages=false;
        else if(key=="--no-field") dump=false;
        else if(i==5 && !key.empty() && key.front()>='0' && key.front()<='9'){
            size_t used=0;
            budget=std::stoul(key,&used);
            require(used==key.size(),"invalid budget");
        } else throw std::invalid_argument("invalid policy");
    }
    require(!(walls && keep) && (!(walls || keep) || (mode!="features" && mode!="hull"))
            && !(snap && mode=="features"),"invalid policy");
    require(budget>0 && budget<=N*P,"invalid budget");
    auto prior=readField(argv[1],70*70*70), depth=readField(argv[2],6*P);
    for(int d=0;d<3;++d){
        int hits=0;
        for(int i=0;i<P;++i){
            float a=depth[2*d*P+i], b=depth[(2*d+1)*P+i];
            if(a==2 && b==2) continue;
            require(std::abs(a)<1 && std::abs(b)<1 && a+b<=0 && i%N>0 && i%N<N-1 && i/N>0 && i/N<N-1,"invalid depth pair");
            ++hits;
        }
        require(hits>0,"empty depth plane");
    }
    require(!fs::exists(dest) && fs::create_directory(temp),"output exists or inaccessible");
    Stage stage{temp};
    Json::Value log;
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING,"depth");
    Ort::SessionOptions opts;
    opts.SetIntraOpNumThreads(2);
    std::unique_ptr<Network> net;
    if(mode!="features" && mode!="hull"){
        const fs::path root=mode;
        Json::Value m;
        std::ifstream in(root/"manifest.json");
        require(bool(in>>m) && m["format"]=="depth-v1","invalid model");
        net=std::make_unique<Network>(env,opts,root/"depth.onnx",m["files"]);
        log["model"]=m;
    }
    Field field(N*P),x(B*D),y(B),rows;
    std::vector<int> ids;
    size_t active=0,restored=0;
    auto flush=[&](){
        if(ids.empty()) return;
        if(net) net->run({{"features",&x}},{{"distance",&y}});
        for(size_t r=0;r<ids.size();++r){
            auto idx=ids[r];
            if(mode=="features"){
                rows.push_back(float(idx));
                rows.insert(rows.end(),x.begin()+D*r,x.begin()+D*(r+1));
            } else {
                float v=net?y[r]:x[r*D+7];
                // Keep the measured hull's sign pattern, including apertures.
                float reference=x[r*D+7];
                if(keep && ((reference<0)!=(v<0))){
                    v=reference<0 ? -.01f : .01f;
                    ++restored;
                }
                field[idx]=std::clamp(v,-5.f,5.f)*step;
            }
        }
        ids.clear();
    };
    for(int i=0;i<N;++i) for(int j=0;j<N;++j) for(int k=0;k<N;++k){
        int pos=i*P+j*N+k;
        float base=field[pos]=interpolate(prior,i,j,k);
        if(!i || !j || !k || i==N-1 || j==N-1 || k==N-1){
            require(base>0,"surface crosses boundary");
            continue;
        }
        const int a=j*N+k,b=2*P+k*N+i,c=4*P+i*N+j;
        float u=i*step-1,v=j*step-1,w=k*step-1;
        float hull=std::max({offset(depth,a,u),offset(depth,b,v),offset(depth,c,w)});
        if(std::abs(base)>5*step && std::abs(hull)>2*step && base*hull>0) continue;
        require(++active<=budget,"active sample budget exceeded");
        std::array<Triple,3> t={ray(depth,a,u),ray(depth,b,v),ray(depth,c,w)};
        std::sort(t.begin(),t.end());
        size_t p=ids.size()*D;
        x[p++]=std::clamp(base/step,-5.f,5.f);
        for(auto item:t) for(float f:item) x[p++]=f;
        ids.push_back(pos);
        if(ids.size()==B) flush();
    }
    flush();
    require(active>0,"no active nodes");
    if(mode=="features") save(temp/"features.f32",rows);
    else {
        if(keep) log["sign_restored"]=int(restored);
        if(walls) log["wall_changes"]=supportWall(field,depth);
        if(dump) save(temp/"field.f32",field);
        // Diagnostic fields survive failed meshing, but no invalid asset is exported.
        try {
            auto adjusted=field;
            int changed=0;
            for(auto& v:adjusted) if(std::abs(v)<1e-5f){v=v<0?-1e-5f:1e-5f;++changed;}
            log["mesh_adjusted"]=changed;
            auto mesh=extractDepth(adjusted,N);
            if(snap) alignHits(mesh,adjusted,depth,log);
            for(int chi:topology(mesh)) log["euler"].append(chi);
            std::ofstream obj(temp/"mesh.obj");
            obj.precision(9);
            for(auto p:mesh.points) obj<<"v "<<p[0]<<" "<<p[1]<<" "<<p[2]<<"\n";
            for(auto f:mesh.faces) obj<<"f "<<f[0]+1<<" "<<f[1]+1<<" "<<f[2]+1<<"\n";
            obj.close();
            require(bool(obj),"mesh write failed");
            Request preview;
            preview.out=temp;
            preview.size=448;
            if(previewImages) render(mesh,Scene{},preview);
        } catch(const std::domain_error& e){log["mesh_rejected"]=e.what();}
    }
    log["mode"]=mode;log["active"]=int(active);log["resolution"]=N;
    log["ms"]=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    std::ifstream status("/proc/self/status");
    for(std::string line;std::getline(status,line);)
        if(line.rfind("VmHWM:",0)==0) log["peak_kib"]=std::stoi(line.substr(6));
    std::ofstream out(temp/"report.json");out<<log;out.close();
    require(bool(out),"report write failed");
    fs::rename(temp,dest);
    return log.isMember("mesh_rejected")?2:0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
