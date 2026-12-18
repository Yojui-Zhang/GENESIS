#include "cell_runtime.hpp"
#include "feedback.hpp"
#include "tangent.hpp"
#include <chrono>

namespace layer {
namespace {
using Clock=std::chrono::steady_clock;
struct Symmetry {
    I3 axes;
    int flips;
    int map(int i,int side) const {
        I3 p=coord(i,side),q{};
        for(int d=0;d<3;++d) q[axes[d]]=(flips&(4>>d))?side-1-p[d]:p[d];
        return flat(q,side);
    }
};

void predict(Grid& grid,const Field& v,Network& net,const Options& opts) {
    Field x(BATCH*64),y(BATCH*WIDTH);
    I3 axes{0,1,2};
    int count=0;
    do {
        for(int flip=0;flip<8;++flip) {
            Symmetry transform{axes,flip};
            I3 delta[64];int place[WIDTH];
            for(int i=0;i<64;++i) delta[i]=plus(coord(transform.map(i,4),4),{-1,-1,-1});
            for(int i=0;i<WIDTH;++i) place[i]=transform.map(i,W);
            for(size_t j=0;j<grid.blocks.size();j+=BATCH) {
                size_t len=std::min(size_t(BATCH),grid.blocks.size()-j);
                for(size_t row=0;row<len;++row) {
                    auto p=grid.blocks[j+row].cell;
                    for(int k=0;k<64;++k) x[64*row+k]=at(v,plus(p,delta[k]),grid.side)/grid.dx;
                }
                net.run({{"patches",&x}},{{"distances",&y}});
                for(size_t row=0;row<len;++row) {
                    auto& b=grid.blocks[j+row];
                    for(int i=0;i<WIDTH;++i) b.values[place[i]]+=y[WIDTH*row+i]*(grid.dx/opts.orientations);
                }
            }
            if(++count==opts.orientations) return;
        }
    } while(std::next_permutation(axes.begin(),axes.end()));
}

void generate(Grid& grid,const Field& v, const Options& opts,Field& base,Json::Value& log) {
    if(opts.model!="linear"){
        Json::Value m;
        std::ifstream in(opts.model/"manifest.json");
        check(bool(in>>m),"invalid model manifest");
        if(m.isMember("cell_detail")){
            auto part=m["cell_detail"];
            for(const auto& key:part["files"].getMemberNames())
                check(m["files"][key]==part["files"][key],"conflicting cell digest");
            m=part;
        }
        Ort::Env env(ORT_LOGGING_LEVEL_WARNING,"cells");
        Ort::SessionOptions so;
        so.SetIntraOpNumThreads(opts.threads);
        so.DisableCpuMemArena();
        log["model"]=m;
        if(m["format"]=="cell-distance-v1"){
            check(m["factor"]==FACTOR && m["block"]==BATCH && m["side"]==SIDE && m["band"].asFloat()==BAND,
                  "unsupported cell contract");
            Network net(env,so,opts.model/"cells.onnx",m["files"]);
            predict(grid,v,net,opts);
            if(opts.iterations){
                check(m["feedback"]=="cell-feedback-v1","missing feedback model");
                Network refine(env,so,opts.model/"feedback.onnx",m["files"]);
                refineCells(grid,v,refine,opts.iterations,opts.gate,log);
            }
            grid.merge();
            return;
        }
        check(grid.side==SIDE && !opts.iterations && opts.orientations==1 && m["surface_resolution"]==70 && m["config"]["resolution"]==24,
              "unsupported prior model");
        // Legacy ONNX prior as a matched 70/139 extraction control.
        Field coarse=v;
        base.resize(70*70*70);
        Network net(env,so,opts.model/"surface.onnx",m["files"]);
        net.run({{"coarse",&coarse}},{{"fine",&base}});
    }
    for(auto& block:grid.blocks) for(int k=0;k<WIDTH;++k){
        auto p=plus(scaled(block.cell,FACTOR),coord(k,W));
        block.values[k]=base.empty()?trilinear(v,grid.side,p):trilinear(base,70,p,2);
    }
}

Field downsample70(const Grid& grid, const Field& v) {
    Field result(70*70*70);
    for(int i=0;i<int(result.size());++i)
        result[i]=trilinear(v,SIDE,scaled(coord(i,70),2));
    for(const auto& block:grid.blocks) for(int i=0;i<64;++i){
        I3 p=coord(i,4);
        result[flat(plus(scaled(block.cell,3),p),70)]=block.values[flat(scaled(p,2),W)];
    }
    return result;
}

Field restoreSamples(const Field& raw,const std::vector<uint8_t>& locks,
                     const Options& opts,Json::Value& log) {
    check(opts.fit==0,"metric constraints require measured samples");
    std::ifstream src(opts.restore/"manifest.json");
    Json::Value m;
    check(bool(src>>m),"missing restorer manifest");
    if(m.isMember("distance_restore")){
        auto part=m["distance_restore"];
        check(m["files"]["restore.onnx"]==part["files"]["restore.onnx"],"conflicting restorer digest");
        m=part;
    }
    check(m["format"]=="occupancy-distance-v1" && m["side"]==SIDE,"unsupported restorer");
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING,"restore");
    Ort::SessionOptions so;
    so.SetIntraOpNumThreads(opts.threads);
    so.DisableCpuMemArena();
    Field input=raw, calibrated(raw.size());
    Network net(env,so,opts.restore/"restore.onnx",m["files"]);
    net.run({{"sampled",&input}},{{"restored",&calibrated}});
    // A locked corner protects every incident block, including all other
    // corners of each such block. Unlocked blocks may still share its faces.
    std::vector<uint8_t> frozen=locks;
    for(int i=0;i<int(raw.size());++i) if(locks[i]){
        for(int j=0;j<27;++j){
            auto p=plus(coord(i,SIDE),plus(coord(j,3),{-1,-1,-1}));
            for(auto& axis:p) axis=std::clamp(axis,0,SIDE-1);
            frozen[flat(p,SIDE)]=1;
        }
    }
    int changes=0;
    double delta=0;
    for(int i=0;i<int(raw.size());++i){
        auto p=coord(i,SIDE);
        if(frozen[i] || std::any_of(p.begin(),p.end(),[](int k){return k==0 || k==SIDE-1;}))
            calibrated[i]=raw[i];
        const double diff=std::abs(raw[i]-calibrated[i]);
        check(diff<=DX+1.e-6,"restorer exceeds displacement budget");
        changes+=(raw[i]<0)!=(calibrated[i]<0);
        delta+=diff;
    }
    log["restorer"]=m;
    log["restored_sign_changes"]=changes;
    log["restored_mean_delta"]=delta/raw.size();
    return calibrated;
}

Mesh guardedSurface(Grid& grid, const Field& coarse, const Options& opts, const Mesh& original,
                    Json::Value& log) {
    const auto topologyKey=topology(original);
    for(float scale: {1.f,.75f,.5f,.25f,.125f}) {
        Json::Value trial;
        trial["residual_scale"]=scale;
        try {
            Grid proposal=grid;
            if(scale<1) {
                for(auto& b:proposal.blocks) for(int i=0;i<WIDTH;++i) {
                    const auto p=plus(scaled(b.cell,FACTOR),coord(i,W));
                    const float base=trilinear(coarse,grid.side,p);
                    b.values[i]=base+scale*(b.values[i]-base);
                }
            }
            auto next=surface(proposal,opts.stride,opts.maxFaces);
            auto key=topology(next);
            for(int chi:key) trial["euler"].append(chi);
            if(key!=topologyKey) throw std::domain_error("topology change");
            trial["accepted"]=true;
            log["topology_trials"].append(trial);
            grid=std::move(proposal);
            return next;
        } catch(const std::domain_error& error) {
            trial["accepted"]=false;
            trial["reason"]=error.what();
            log["topology_trials"].append(trial);
        }
    }
    throw std::domain_error("no candidate preserves component Euler list");
}
} // namespace

Mesh candidate(const Field& raw,const Options& opts,const fs::path& stage,Json::Value& log,
               const Mesh* original) {
    const auto start=Clock::now();
    check(opts.side>=8 && opts.side<=96 && raw.size()==size_t(opts.side*opts.side*opts.side),
          "cell grid size mismatch");
    check(opts.side==SIDE || (opts.restore.empty() && !opts.prior70),
          "restoration and legacy priors require a 24-cubed grid");
    check(!opts.gate || opts.iterations>0,"gate requires feedback");
    check(!opts.hidden || (!opts.preserve && opts.restore.empty() && opts.model!="linear"),
          "hidden surfaces require an unconstrained learned candidate");
    const bool sampled=verifyPrior(raw,opts.side,opts.hidden);
    log["interior_sampled"]=sampled;
    if(!sampled)
        check(maxSlope(raw,Layout(opts.side))<=1.08,"hidden surface requires metric support");
    check(!opts.fitPreserve || opts.fit>0,"fit topology guard requires metric steps");
    auto locks=opts.lock.empty()?std::vector<uint8_t>(raw.size()):read<uint8_t>(opts.lock,raw.size());
    check(std::all_of(locks.begin(),locks.end(),[](uint8_t m){return m<2;}),"binary mask required");
    const Field adjusted=opts.restore.empty()?Field{}:restoreSamples(raw,locks,opts,log);
    const Field& v=adjusted.empty()?raw:adjusted;
    log["anchor_source"]=adjusted.empty()?"input":"restored";
    Grid grid(v,locks,opts.maxCells,opts.side);
    log["format"]=opts.side==SIDE?"GCL1":"GCL2";
    log["side"]=opts.side;
    log["cell_spacing"]=grid.dx;
    log["blocks"]=int(grid.blocks.size());
    log["stride"]=opts.stride;
    log["orientations"]=opts.orientations;
    log["preserve"]=opts.preserve;
    log["iterations"]=opts.iterations;
    log["gate"]=opts.gate;
    Field legacy;
    generate(grid,v,opts,legacy,log);
    log["frozen_copies"]=Json::UInt64(constrain(grid,v,!opts.lock.empty()));
    const auto generated=Clock::now();
    Mesh mesh;
    try {
        if(!adjusted.empty() && std::none_of(v.begin(),v.end(),[](float s){return s<0;}))
            throw std::domain_error("empty restored surface");
        if(opts.preserve) {
            if(original) mesh=guardedSurface(grid,v,opts,*original,log);
            else mesh=guardedSurface(grid,v,opts,extractDepth(raw,opts.side),log);
        } else mesh=surface(grid,opts.stride,opts.maxFaces);
        if(opts.fit)
            fitAnchors(grid,mesh,v,opts.fit,opts.stride,opts.maxFaces,opts.preserve || opts.fitPreserve,!opts.lock.empty(),log);
        if(opts.dump) grid.save(stage/"cells.bin",v);
        if(opts.prior70) {
            if(legacy.empty() || !opts.lock.empty()) legacy=downsample70(grid,v);
            std::ofstream out(stage/"prior.f32",std::ios::binary);
            out.write(reinterpret_cast<const char*>(legacy.data()),legacy.size()*sizeof(float));
            out.close();
            check(bool(out),"prior write failed");
        }
    } catch (const std::domain_error& e) {
        log["rejected"]=e.what();
        if(opts.preserve) {
            mesh=original?*original:extractDepth(raw,opts.side);
            check(int(mesh.faces.size())<=opts.maxFaces,"fallback exceeds face budget");
            log["fallback"]="original"+std::to_string(opts.side);
        }
    }
    const auto extracted=Clock::now();
    log["predict_ms"]=std::chrono::duration<double,std::milli>(generated-start).count();
    log["extract_ms"]=std::chrono::duration<double,std::milli>(extracted-generated).count();
    log["compute_ms"]=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
    return mesh;
}
} // namespace layer
