#include "latent_rng.hpp"
#include "network.hpp"
#ifdef GENESIS_SHARING_PROBE
#include "conditioning_probe.hpp"
#endif
extern "C" int crypto_generichash_blake2b(unsigned char*, size_t, const unsigned char*,
                                         unsigned long long, const unsigned char*, size_t);
namespace {
Field features(const std::string& prompt, int dim) {
    auto s = icu::UnicodeString::fromUTF8(" "+prompt+" ");
    require(s.countChar32()<=4098,"prompt too long");
    s.foldCase();
    Field c(dim);
    auto add = [&](int i,int j) {
        std::string utf;
        s.tempSubStringBetween(i,j).toUTF8String(utf);
        unsigned char hash[8];
        require(!crypto_generichash_blake2b(hash,8,(const unsigned char*)utf.data(),utf.size(),nullptr,0),"hash failed");
        uint64_t value=0;
        for(int k=7;k>=0;--k) value=(value<<8)|hash[k];
        ++c[value%dim];
    };
    int start=-1, words=0;
    for(int i=0;i<s.length();i=s.moveIndex32(i,1)){
        UChar32 ch=s.char32At(i);
        if(u_isUWhiteSpace(ch)||(ch>=28 && ch<=31)){
            if(start>=0){add(start,i);start=-1;++words;}
        } else if(start<0) start=i;
        int j=s.moveIndex32(i,2);
        if(j<s.length()) add(i,s.moveIndex32(j,1));
    }
    require(words>0,"empty prompt");
    float norm=0;
    for(float v:c) norm+=v*v;
    for(float& v:c) v/=std::sqrt(norm);
    return c;
}

// Keep the four quality terms and weights aligned with gre/ranking.py.
float quality(const Field& x,const Field& y,int n,float t,Json::Value& parts){
    size_t both=0,either=0,band=0,near=0;
    double err=0,normal=0;
    std::vector<unsigned char> masks(3*n*n);
    for(int i=0;i<int(x.size());++i){
        int a=i/(n*n),b=i/n%n,c=i%n;
        unsigned char flags=(x[i]<0)|((y[i]<0)<<1);
        both+=flags==3; either+=flags!=0;
        masks[b*n+c]|=flags;
        masks[n*n+a*n+c]|=flags;
        masks[2*n*n+a*n+b]|=flags;
        if(std::min(std::abs(x[i]),std::abs(y[i]))<t/2){
            ++band;
            err+=std::abs(std::clamp(x[i],-t,t)-std::clamp(y[i],-t,t));
        }
        if(std::abs(y[i])<t/2){
            double xx=0,yy=0,xy=0;
            int stride=1;
            for(int pos:{c,b,a}){
                int lo=pos==0?i:i-stride,hi=pos==n-1?i:i+stride;
                double k=(lo==i || hi==i)?1:.5;
                double dx=(x[hi]-x[lo])*k,dy=(y[hi]-y[lo])*k;
                xx+=dx*dx; yy+=dy*dy; xy+=dx*dy;stride*=n;
            }
            normal+=(1+xy/(std::max(1e-8,std::sqrt(xx))*std::max(1e-8,std::sqrt(yy))))/2;
            ++near;
        }
    }
    double sil=0;
    for(int axis=0;axis<3;axis++){
        int m=0,u=0;
        for(int i=axis*n*n;i<(axis+1)*n*n;i++){m+=masks[i]==3;u+=masks[i]!=0;}
        sil+=double(m)/std::max(1,u)/3;
    }
    double iou=double(both)/std::max<size_t>(1,either);
    double fit=1-err/(2*t*std::max<size_t>(1,band));
    normal/=std::max<size_t>(1,near);
    parts=Json::arrayValue;
    for(double z:{iou,fit,sil,normal}) parts.append(z);
    return .45*iou+.30*fit+.15*sil+.10*normal;
}

#ifdef GENESIS_REFINE_PROBE
// Extract observations only. Candidate selection never reads these measurements.
Json::Value observeField(const Field& field,int n){
    Json::Value result;
    try{
        auto mesh=extract(field,n);
        Vec lo=mesh.points.front(),hi=lo;
        for(auto& point:mesh.points)for(int i=0;i<3;++i){
            lo[i]=std::min(lo[i],point[i]);
            hi[i]=std::max(hi[i],point[i]);
        }
        for(int i=0;i<3;++i)result["xyz"].append(hi[i]-lo[i]);
        for(int e:topology(mesh))result["euler"].append(e);
    }catch(const std::domain_error& e){result["rejected"]=e.what();}
    return result;
}
#endif

Field refine(Field best,const Field& coarse,const Field& fine,const Field& critic,
             const Request& req,int n,float t,float margin,Json::Value& trace){
    std::vector<unsigned char> locked(best.size());
    if(!req.lock.empty()){
        std::ifstream mask(req.lock,std::ios::binary);
        require(fs::file_size(req.lock)==best.size() && bool(mask.read((char*)locked.data(),locked.size())),
                "lock must contain one byte per voxel");
    }
    std::vector<int> editable;
    for(int i=0;i<int(best.size());i++){
        int x=i/(n*n),y=i/n%n,z=i%n;
        if(std::min({x,y,z})==0 || std::max({x,y,z})==n-1) best[i]=t;
        else if(!locked[i]) editable.push_back(i);
    }
    Json::Value state;
    float score=quality(best,critic,n,t,state["components"]);
    state["utility"]=score; state["iteration"]=0; trace.append(state);
    const float dx=2.f/(n-1);
    for(int k=0;k<req.iterations;k++){
#ifdef GENESIS_REFINE_PROBE
        if(k==0 && req.probe=="skip")continue;
#endif
        Field delta(best.size());
        for(int i:editable){
            if(k==0){delta[i]=std::clamp(coarse[i]-best[i],-2*dx,2*dx);continue;}
            bool band=false;
            for(int a=-1;a<=1 && !band;a++) for(int b=-1;b<=1;b++) for(int c=-1;c<=1;c++)
                band|=(best[i]<0)!=(best[i+a*n*n+b*n+c]<0);
            if(band) delta[i]=std::clamp(fine[i]-best[i],-dx,dx);
        }
        Field winner;
        float high=score;
        Json::Value row;
        row["iteration"]=k+1;
        for(int j=0;j<3;j++){
            Field v=best;
            for(int i:editable){
                float factor=k==0 ? (j==0?.25f:j==1?.5f:1.f)
                                  : (j==0?.5f:j==1?1.f:float(std::abs(fine[i]-best[i])>dx/2));
#ifdef GENESIS_REFINE_PROBE
                if(k>0 && req.probe=="half")factor*=.5f;
#endif
                v[i]+=delta[i]*factor;
            }
            Json::Value stats;
#ifdef GENESIS_REFINE_PROBE
            stats["surface"]=observeField(v,n);
#endif
            if(v==best) stats["status"]="unchanged";
            else {
                float q=quality(v,critic,n,t,stats["components"]);
                stats["utility"]=q;
                if(q>high+1e-7f && q>score+margin){
                    try{
                        extract(v,n);
                        winner=std::move(v); high=q; row["selected"]=j;
                    }catch(const std::domain_error&){stats["status"]="topology_rejected";}
                }
            }
            row["candidates"].append(stats);
#ifdef GENESIS_REFINE_PROBE
            if(req.probe=="first" && !winner.empty())break;
#endif
        }
        row["utility"]=high;row["accepted"]=!winner.empty();trace.append(row);
        if(winner.empty()) break;
        best.swap(winner);score=high;
    }
    return best;
}
} // namespace

Field infer(const Request& req,Json::Value& report,Mesh& mesh){
    std::ifstream file(req.model/"manifest.json");
    Json::Value manifest;
    require(bool(file>>manifest),"invalid model manifest");
    const bool global=manifest["version"]==2 && manifest["field_generator"]=="shape-flow-v1";
    const bool patches=manifest["version"]==2 && manifest["field_generator"]=="patch-flow-v1";
    const bool metric=global || patches || (manifest["version"]==2 && manifest["field_generator"]=="metric-latent-flow-v1");
    require(metric || manifest["version"]==1,"unsupported model manifest");
    require(metric || req.guidance==1.f,"guidance requires a metric flow model");
    require(req.isoOffset==0.f || (metric && req.lock.empty()),"iso offset requires unlocked metric generation");
    require(!req.slopeOffset || (patches && req.lock.empty() && req.isoOffset==0.f),
            "slope offset requires unlocked patch flow without a uniform offset");
    auto& cfg=manifest["config"];
    int n=cfg["resolution"].asInt(),d=cfg["text_dim"].asInt(),l=cfg["latent"].asInt();
    float t=cfg["truncation"].asFloat(), margin=metric?0.f:manifest["margin"].asFloat();
    if(metric) require((global ? n==64 && l==192 : n==(patches?64:32) && l==12) && d==512 &&
                       manifest.isMember("cell_detail"),"metric model dimensions");
    require(n>=16 && n<=128 && n%4==0 && d>=32 && d<=4096 && l>=2 && (global || l<=64) &&
            t>0 && t<=1 && margin>=0 && margin<=1,"invalid model configuration");
    report["model"]=manifest;
#ifdef GENESIS_SHARING_PROBE
    execution::Resources resources("conditioning");
    require(patches && req.threads==1 && resources.threads==1 && req.guidance==1.5f,
            "fixed P5 probe settings required");
    auto& env=resources.env;
#else
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING,"genesis");
#endif
    Ort::SessionOptions opts;
    opts.SetIntraOpNumThreads(req.threads);
    opts.DisableCpuMemArena();
#ifdef GENESIS_SHARING_PROBE
    opts.DisablePerSessionThreads();
#endif
    const int latentSide=metric ? 8 : n/4;
    Field c=features(req.prompt,d),z=noise(global ? l : l*latentSide*latentSide*latentSide,req.seed);
    Field anchor(z.size()),coarse(n*n*n),fine(coarse.size()),critic(coarse.size()),field(coarse.size());
    auto network=[&](const char* name){return Network(env,opts,req.model/name,manifest["files"]);};
    if(!metric) {
        network("conditions.onnx").run({{"c",&c}},{{"anchor",&anchor},{"coarse",&coarse},{"fine",&fine},{"critic",&critic}});
        for(float& v:z) v*=.25f;
    } else report["guidance"]=req.guidance;
    {
#ifdef GENESIS_SHARING_PROBE
        ConditioningProbe shared(resources,opts,req.model,manifest["files"],c,report["conditioning"]);
#else
        auto velocity=network("velocity.onnx");
#endif
        Field time(1),v(z.size()),pred(z.size()),u(z.size());
        Field empty(d),unconditional(z.size());
        auto step=[&](Field& x,Field& y){
#ifdef GENESIS_SHARING_PROBE
            shared.run(x,time,c,std::getenv("GENESIS_PROBE_SWAP")!=nullptr,y);
            shared.run(x,time,empty,true,unconditional);
            for(size_t i=0;i<y.size();++i) y[i]=unconditional[i]+req.guidance*(y[i]-unconditional[i]);
#else
            if(!metric) {
                velocity.run({{"z",&x},{"t",&time},{"c",&c},{"anchor",&anchor}},{{"v",&y}});
                return;
            }
            if(req.guidance!=0.f)
                velocity.run({{"z",&x},{"t",&time},{"c",&c}},{{"v",&y}});
            if(req.guidance!=1.f) {
                velocity.run({{"z",&x},{"t",&time},{"c",&empty}},{{"v",&unconditional}});
                for(size_t i=0;i<y.size();++i) y[i]=unconditional[i]+req.guidance*(y[i]-unconditional[i]);
            }
#endif
        };
        for(int k=0;k<req.steps;++k){
            time[0]=float(k)/req.steps;step(z,v);
            if(req.heun){
                time[0]+=1.f/req.steps;
                for(size_t i=0;i<z.size();i++) pred[i]=z[i]+v[i]/req.steps;
                step(pred,u);
                for(size_t i=0;i<z.size();i++) v[i]=(v[i]+u[i])*.5f;
            }
            for(size_t i=0;i<z.size();i++) z[i]+=v[i]/req.steps;
        }
    }
    for(size_t i=0;i<z.size();i++) z[i]+=anchor[i];
    network("decode.onnx").run({{"z",&z}},{{"field",&field}});
    if(metric) {
        // Explicit isosurface ablation, measured in sample spacings. Never apply it to observations.
        report["iso_offset_cells"]=req.isoOffset;
        report["iso_offset_units"]=req.isoOffset*2.f/(n-1);
        for(float& s:field) s-=req.isoOffset*2.f/(n-1);
        Field adjusted=field;
        if(req.slopeOffset){
            // Derive all shifts from the unmodified samples. Leave the domain boundary sealed.
            const float dx=2.f/(n-1);
            for(int x=1;x<n-1;++x) for(int y=1;y<n-1;++y) for(int z0=1;z0<n-1;++z0){
                int i=(x*n+y)*n+z0;
                float norm2=0;
                for(int stride:{1,n,n*n}){
                    float d=(field[i+stride]-field[i-stride])*.5f;
                    norm2+=d*d;
                }
                adjusted[i]-=.35f*dx*std::clamp((.95f-std::sqrt(norm2)/dx)/.6f,0.f,1.f);
            }
            field=adjusted;
            report["slope_offset"]="patch-slope-v1";
        }
        int changes=0;
        for(int i=0;i<int(field.size());++i) {
            int a=i/(n*n),b=i/n%n,c0=i%n;
            if(std::min({a,b,c0})==0 || std::max({a,b,c0})==n-1) adjusted[i]=field[i]=t;
            if(std::abs(adjusted[i])<1.e-5f) {
                adjusted[i]=adjusted[i]<0?-1.e-5f:1.e-5f;
                ++changes;
            }
        }
        report["field_resolution"]=n;
        report["extraction_adjusted_samples"]=changes;
        mesh=extractDepth(adjusted,n);
        return field;
    }
#ifdef GENESIS_REFINE_PROBE
    report["targets"]["coarse"]=observeField(coarse,n);
    report["targets"]["fine"]=observeField(fine,n);
    report["targets"]["critic"]=observeField(critic,n);
#endif
    Field result=refine(std::move(field),coarse,fine,critic,req,n,t,margin,report["history"]);
    mesh=extract(result,n);
    report["field_resolution"]=n;
    if(!manifest.isMember("surface_resolution")) return result;
    require(n==24 && manifest["surface_resolution"].asInt()==70,"unsupported detail resolution");
    require(req.lock.empty(),"surface model does not support region locks");
    Field surface(70*70*70);
    network("surface.onnx").run({{"coarse",&result}},{{"fine",&surface}});
    try {
        Mesh candidate;
        try {
            candidate=extract(surface,70);
        } catch(const std::domain_error& error) {
            if(std::string(error.what())!="degenerate triangle") throw;
            // Avoid grid-corner slivers without changing signs or the stored SDF.
            auto adjusted=surface;
            constexpr float epsilon=1e-5f;
            int changed=0;
            for(auto& v:adjusted) if(v>-epsilon && v<epsilon){
                v=v<0 ? -epsilon : epsilon;
                ++changed;
            }
            candidate=extract(adjusted,70);
            report["extraction_min_abs_sdf"]=epsilon;
            report["extraction_adjusted_samples"]=changed;
        }
        if(topology(candidate)!=topology(mesh)) throw std::domain_error("component or Euler change");
        mesh=std::move(candidate);
    } catch(const std::domain_error& error) {
        report["surface_rejected"]=error.what();
        return result;
    }
    report["field_resolution"]=70;
    return surface;
}

Scene plan(const Mesh& mesh,const Request& req,Json::Value& report){
    Scene scene;
    auto& manifest=report["model"];
    if(!manifest.isMember("material")){
        require(req.action.empty() && req.storyboard.empty(),"timeline requires a production checkpoint");
        return scene;
    }
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING,"scene");
    Ort::SessionOptions opts;
    opts.SetIntraOpNumThreads(req.threads);
    if(!req.gray) {
        int w=manifest["material"]["size"].asInt(),l=manifest["material"]["latent"].asInt();
        require(w>=16 && w<=512 && w%4==0 && l>=4 && l<=64,"invalid texture dimensions");
        require(req.material.size()<=128 && !req.material.empty(),"material must be 1..128 UTF-8 bytes");
        scene.width=w;scene.maps.resize(8*w*w);
        Field tokens(128),geo(10),rgb={.48f,.42f,.35f},z=noise(l*w*w/16,req.seed);
        for(size_t i=0;i<req.material.size();i++) tokens[i]=1+(unsigned char)req.material[i];
        for(int a=0;a<3;a++){
            double lo=1,hi=-1,mean=0;
            for(auto v:mesh.points){lo=std::min(lo,v[a]);hi=std::max(hi,v[a]);mean+=v[a];}
            geo[a]=std::log1p(hi-lo);geo[a+3]=std::asinh((hi+lo)/2);
            geo[a+6]=std::asinh(mean/mesh.points.size());
        }
        Network(env,opts,req.model/"appearance.onnx",manifest["files"]).run(
            {{"tokens",&tokens},{"geometry",&geo},{"rgb",&rgb},{"noise",&z}},{{"maps",&scene.maps}});
    }
    Json::Value shots(Json::arrayValue);
    if(!req.storyboard.empty()){
        std::ifstream in(req.storyboard);
        require(fs::file_size(req.storyboard)<1024*1024 && bool(in>>shots) &&
                shots.isArray() && !shots.empty(),"expected a nonempty shot array");
    } else if(!req.action.empty()){
        Json::Value shot;
        shot["prompt"]=req.action;
        shot["frames"]=req.frames;
        shots.append(shot);
    } else return scene;
    Network timeline(env,opts,req.model/"timeline.onnx",manifest["files"]);
    Field phase(1),m(3),camera(3);
    Vec origin{};
    for(const auto& shot:shots){
        require(shot["frames"].isInt() && shot["prompt"].isString(),"invalid shot");
        int frames=shot["frames"].asInt();
        require(frames>=1 && frames<=4096 && scene.poses.size()+frames<=4096,"timeline exceeds frame budget");
        auto c=features(shot["prompt"].asString(),128);
        Vec start{};
        for(int i=0;i<frames;i++){
            phase[0]=float(i)/std::max(1,frames-1);
            timeline.run({{"text",&c},{"phase",&phase}},{{"motion",&m},{"camera",&camera}});
            require(camera[2]>.5 && camera[2]<100,"invalid predicted camera distance");
            // A camera cut must not teleport the actor back to its original position.
            if(i==0)start={m[0],m[1],m[2]};
            if(!report["shots"].empty())
                for(int j=0;j<3;j++)m[j]+=origin[j]-start[j];
            scene.poses.push_back({m[0],m[1],m[2],camera[0],camera[1],camera[2]});
            Json::Value pose(Json::arrayValue);
            for(auto v:scene.poses.back())pose.append(v);
            report["poses"].append(pose);
        }
        origin={m[0],m[1],m[2]};
        report["shots"].append(shot);
    }
    return scene;
}
