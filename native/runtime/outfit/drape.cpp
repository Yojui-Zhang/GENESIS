#include "drape.hpp"
#include "../verified_bytes.hpp"
#include "../contact_tree.hpp"
#include <numeric>
#include <cstring>
#include <map>

namespace outfit {
namespace {
template<class T>
std::vector<T> array(const fs::path& dir,const JsonV& info,const string& key,size_t size) {
    auto path=dir/key;
    check(!fs::is_symlink(path),"symlink in collision template");
    auto data=verifiedBytes(path,info["files"][key].asString(),size*sizeof(T));
    check(data.size()==size*sizeof(T),"wrong template array size");
    std::vector<T> out(size);
    std::memcpy(out.data(),data.data(),data.size());
    return out;
}
void cleanup(Mesh& mesh,int minFaces,JsonV& trace){
    const int size=int(mesh.points.size());
    std::vector<int> parent(size),count(size),map(size,-1);
    std::iota(parent.begin(),parent.end(),0);
    auto root=[&](int k){
        while(parent[k]!=k){parent[k]=parent[parent[k]];k=parent[k];}
        return k;
    };
    for(auto f:mesh.faces){parent[root(f[1])]=root(f[0]);parent[root(f[2])]=root(f[0]);}
    for(auto f:mesh.faces)++count[root(f[0])];
    int removed=0,kept=0;
    Mesh result;
    for(int i=0;i<size;++i){
        int j=root(i);
        if(count[j]<minFaces){if(j==i)++removed;continue;}
        if(j==i)++kept;
        map[i]=int(result.points.size());
        result.points.push_back(mesh.points[i]);
    }
    for(auto f:mesh.faces)if(map[f[0]]>=0)result.faces.push_back({map[f[0]],map[f[1]],map[f[2]]});
    trace["input_faces"]=int(mesh.faces.size());
    trace["discarded_faces"]=int(mesh.faces.size()-result.faces.size());
    trace["discarded_components"]=removed;
    trace["kept_components"]=kept;
    check(!result.faces.empty(),"no garment component met the face threshold");
    mesh=std::move(result);
}
void smooth(Mesh& mesh,int iterations){
    std::vector<int> degree(mesh.points.size());
    for(auto f:mesh.faces)for(int i:f)degree[i]+=2;
    std::vector<Vec> sum(degree.size());
    for(int i=0;i<iterations;++i)for(double amount:{.48,-.5}){
        std::fill(sum.begin(),sum.end(),Vec{});
        for(auto f:mesh.faces)for(int k=0;k<3;++k){
            int a=f[k],b=f[(k+1)%3];
            for(int d=0;d<3;++d){
                double delta=mesh.points[b][d]-mesh.points[a][d];
                sum[a][d]+=delta;sum[b][d]-=delta;
            }
        }
        for(size_t j=0;j<sum.size();++j)for(int d=0;d<3;++d)
            mesh.points[j][d]+=amount*sum[j][d]/degree[j];
    }
}
float interp(const Field& x,int n,double a,double b,double c) {
    a=std::clamp(a,0.,n-1.001);b=std::clamp(b,0.,n-1.001);c=std::clamp(c,0.,n/2-1.001);
    int i=int(a),j=int(b),k=int(c);
    a-=i;b-=j;c-=k;
    double v=0;
    for(int z=0;z<2;++z)for(int y=0;y<2;++y){
        int off=((k+z)*n+j+y)*n+i;
        v+=((1-a)*x[off]+a*x[off+1])*(y?b:1-b)*(z?c:1-c);
    }
    return float(v);
}
} // namespace

void saveRaw(const fs::path& path,const Field& values){
    std::ofstream s(path,std::ios::binary);
    s.write(reinterpret_cast<const char*>(values.data()),values.size()*sizeof(float));
    s.close();
    check(bool(s),"field file write error");
}

Collider readCollider(const fs::path& dir,int n){
    const auto info=layer::loadJson(dir/"manifest.json");
    int nv=info["vertices"].asInt(),nf=info["faces"].asInt();
    check(info["format"]=="outfit-collider-v1" && info["side"]==n && info["units"]=="m" &&
          layer::vector(info["extent"])==Vec{1.92,.96,1.92} && layer::vector(info["center"])==Vec{0,0,.86} &&
          nv>0 && nv<=1000000 && nf>0 && nf<=1500000,"invalid collision template");
    Collider body;
    body.source=info["digest"].asString();
    body.sdf=array<float>(dir,info,"distance.f32",size_t(n)*n*n/2);
    body.mesh.points=array<Vec>(dir,info,"body.f64",nv);
    body.mesh.faces=array<std::array<int,3>>(dir,info,"triangles.i32",nf);
    for(float d:body.sdf)check(std::abs(d)<5,"invalid collision distances");
    for(auto p:body.mesh.points)for(double x:p)check(std::abs(x)<5,"invalid template vertices");
    for(auto f:body.mesh.faces)for(int j:f)check(j>=0 && j<nv,"invalid template triangle");
    layer::validate(body.mesh);
    return body;
}

Field visualHull(const Field& views,int n) {
    check(n>=64 && n<=384 && int(views.size())==3*n*n,"invalid hull images");
    Field volume(size_t(n)*n*n/2);
    const int pixels=n*n;
    check(std::any_of(views.begin()+pixels,views.begin()+2*pixels,[](float x){return x>.05f;}),
          "three views required for silhouette hull");
    for(int y=0;y<n/2;++y)for(int row=0;row<n;++row)for(int x=0;x<n;++x){
        bool front=views[row*n+x]>.05f;
        bool rear=views[pixels*2+row*n+n-1-x]>.05f;
        bool side=views[pixels+row*n+y+n/4]>.05f;
        volume[(y*n+row)*n+x]=front&&rear&&side?1.f:0.f;
    }
    return volume;
}

Mesh extractDrape(const Field& prediction,int n,const Drape& cfg,const Field& obstacle,JsonV& trace){
    check(n>=64 && n<=384 && n%16==0 && prediction.size()==size_t(n)*n*n/2,"wrong garment volume");
    check(cfg.iso>=.1 && cfg.iso<=.93 && cfg.gap>=0 && cfg.gap<=.12 && cfg.push>=0 && cfg.push<=.2 &&
          cfg.smooth>=0 && cfg.smooth<=20 && cfg.minFaces>=0 && cfg.maxFaces>=4 &&
          cfg.maxFaces<=2000000,"invalid extraction settings");
    check(obstacle.empty() || obstacle.size()==prediction.size(),"incompatible collision volume");
    const int area=n*n;
    const double step=1.92/n;
    Field lattice(size_t(n)*area,.6f);
    trace["iso"]=cfg.iso;trace["pitch_m"]=step;trace["smooth"]=cfg.smooth;trace["min_faces"]=cfg.minFaces;
    int blocked=0,moved=0;
    for(int k=1;k<n/2-1;++k)for(int j=1;j<n-1;++j)for(int i=1;i<n-1;++i){
        int at=(k*n+j)*n+i;
        float d=prediction[at];
        check(d>=0 && d<=1,"invalid garment likelihood");
        // Move support outwards along the obstacle gradient only in its
        // neighbourhood. Then subtract its interior including the requested gap.
        float field=cfg.iso-d;
        if(!obstacle.empty()){
            double s=obstacle[at];
            if(s<=cfg.gap && field<0)++blocked;
            if(cfg.push>0 && s>cfg.gap && s<cfg.gap+cfg.push+step*2){
                Vec g={obstacle[at+1]-obstacle[at-1],obstacle[at+n]-obstacle[at-n],
                       obstacle[at+area]-obstacle[at-area]};
                double norm=std::sqrt(layer::dot(g,g));
                if(norm>step*.2){
                    double dist=std::min(cfg.push,s-cfg.gap+step*.55)/step/norm;
                    float warped=interp(prediction,n,i-dist*g[0],j-dist*g[1],k-dist*g[2]);
                    float extension=cfg.iso-.98f*warped;
                    if(extension<0 && field>=0)++moved;
                    field=std::min(field,extension);
                }
            }
            field=std::max(field,float((cfg.gap-s)/step));
        }
        // Keep crossings away from lattice vertices where floating point
        // extraction can collapse triangles.
        if(std::abs(field)<.0015f)field=field<0?-.0015f:.0015f;
        lattice[(i*n+k+n/4)*n+n-1-j]=std::clamp(field,-.8f,.8f);
    }
    trace["excluded_samples"]=blocked;
    trace["extended_samples"]=moved;
    trace["fit"]=!obstacle.empty();
    if(!obstacle.empty()){trace["gap_m"]=cfg.gap;trace["push_m"]=cfg.push;}
    auto mesh=extractDepth(lattice,n,cfg.maxFaces);
    cleanup(mesh,cfg.minFaces,trace);
    for(auto& p:mesh.points){
        for(auto& v:p)v*=.96*(n-1)/n;
        p[2]+=.86;
    }
    smooth(mesh,cfg.smooth);
    layer::validate(mesh);
    return mesh;
}

// The predicted field has a maximum at the garment surface. A robust low
// contour produces two offset sheets, often thicker than the source. Move
// them toward local maxima in bounded steps, retaining all vertex IDs.
Mesh refineDrape(Mesh candidate,const Field& prediction,int n,const Drape& cfg,
                 const Collider& body,JsonV& trace){
    using namespace layer;
    check(cfg.refinements>=0 && cfg.refinements<=12,"invalid garment refinement budget");
    check(cfg.regularize>=0 && cfg.regularize<=.8 && (!cfg.regularize || cfg.local),"invalid regularization");
    trace["regularize"]=cfg.regularize;
    trace["iterations"]=cfg.refinements;
    trace["mode"]=cfg.local?"local-gap":"global-step";
    trace["history"]=JsonV(Json::arrayValue);
    if(!cfg.refinements)return candidate;
    const double pitch=1.92/n;
    const bool fit=!body.sdf.empty();
    auto sample=[&](const Field& data,const Vec& p){
        return interp(data,n,p[0]/pitch+(n-1)*.5,(.86-p[2])/pitch+(n-1)*.5,p[1]/pitch+(n/2-1)*.5);
    };
    auto score=[&](const Mesh& m){
        double sum=0;
        for(const auto& p:m.points)sum+=sample(prediction,p);
        return sum/m.points.size();
    };
    double previous=score(candidate);
    trace["initial_mean_score"]=previous;
    const auto size=candidate.points.size();
    contact::detail::Tree shell;
    if(cfg.local){
        shell.mesh=candidate;
        shell.init();
    }
    std::vector<Vec> normal(size),shift(size),avg(size);
    std::vector<double> stability(size);
    std::vector<int> degree(size);
    for(auto f:candidate.faces)for(int i:f)degree[i]+=2;
    auto normalize=[](Vec& v){
        double len=std::max(1.e-20,std::sqrt(dot(v,v)));
        for(double& q:v)q/=len;
    };
    auto mix=[&](std::vector<Vec>& values,double self){
        std::fill(avg.begin(),avg.end(),Vec{});
        for(auto f:candidate.faces)for(int k=0;k<3;++k){
            int a=f[k],b=f[(k+1)%3];
            for(int d=0;d<3;++d){avg[a][d]+=values[b][d];avg[b][d]+=values[a][d];}
        }
        for(size_t i=0;i<size;++i)for(int d=0;d<3;++d)
            values[i][d]=self*values[i][d]+(1-self)*avg[i][d]/degree[i];
    };
    for(int step=0;step<cfg.refinements;++step){
        std::fill(normal.begin(),normal.end(),Vec{});
        for(auto f:candidate.faces){
            auto& p=candidate.points;
            Vec v=cross(minus(p[f[1]],p[f[0]]),minus(p[f[2]],p[f[0]]));
            for(int j:f)for(int d=0;d<3;++d)normal[j][d]+=v[d];
        }
        for(auto& v:normal)normalize(v);
        mix(normal,.4);
        for(size_t i=0;i<size;++i){
            auto& p=candidate.points[i];auto& v=normal[i];
            double stable=std::clamp((dot(v,v)-.6)*2.5,0.,1.);
            stability[i]=stable;
            normalize(v);
            double orig=sample(prediction,p);
            // A clipped internal face need not point towards a density peak.
            // A flat profile or incoherent normals is a reason not to move.
            double cap=std::clamp((.86-orig)*1.2,0.,.34)*pitch*stable;
            double travel=0,best=orig;
            for(int a=1;a<=4;++a){
                Vec q=p;
                for(int d=0;d<3;++d)q[d]-=v[d]*cap*a*.25;
                if(fit && sample(body.sdf,q)<cfg.gap+.002)break;
                double value=sample(prediction,q);
                if(value>best+.00025){travel=cap*a*.25;best=value;}
            }
            for(int d=0;d<3;++d)shift[i][d]=-v[d]*travel;
        }
        mix(shift,.3);mix(shift,.4);
        if(cfg.regularize>0){
            // Dampen changes of curvature within coherent patches. On folded
            // hems smoothing both sheets together would erase the boundary.
            auto next=candidate.points;
            for(size_t i=0;i<size;++i)for(int d=0;d<3;++d)next[i][d]+=shift[i][d];
            mix(next,0.);
            for(size_t i=0;i<size;++i){
                Vec diff=minus(minus(next[i],candidate.points[i]),shift[i]);
                double along=dot(diff,normal[i]);
                for(int d=0;d<3;++d)
                    shift[i][d]+=cfg.regularize*stability[i]*(.2*diff[d]+.8*along*normal[i][d]);
                double scale=std::max(1.,std::sqrt(dot(shift[i],shift[i]))/(.34*pitch));
                for(double& v:shift[i])v/=scale;
            }
        }
        JsonV trial;
        if(cfg.local){
            shell.mesh.points=candidate.points;
            shell.refit();
            contact::Options opt;
            contact::detail::Work work{opt};
            int limited=0;
            for(size_t i=0;i<size;++i){
                double move=std::sqrt(dot(shift[i],shift[i]));
                const auto& p=candidate.points[i];
                if(move<=1.e-10)continue;
                double search=.001+move/.38;
                double gap=std::sqrt(shell.oppositeSquared(p,normal[i],search*search,work));
                double safe=std::max(0.,.38*(gap-.001));
                if(fit)safe=std::min(safe,std::max(0.,sample(body.sdf,p)-cfg.gap-.0015));
                if(safe<move-1.e-10){
                    for(double& d:shift[i])d*=safe/move;
                    ++limited;
                }
            }
            trial["limited_vertices"]=limited;
        }
        trial["accepted"]=false;
        for(double alpha:{1.,.5,.25,.125}){
            Mesh proposed=candidate;
            std::vector<double> factor(size,alpha);
            for(size_t i=0;i<size;++i){
                if(fit && sample(body.sdf,candidate.points[i])<cfg.gap+.0015)factor[i]=0;
            }
            const auto& a=candidate.points;
            auto& b=proposed.points;
            bool flip=false;
            int throttles=0;
            double maxMove=0.;
            for(int attempt=0;attempt<(cfg.local?8:1);++attempt){
                flip=false;maxMove=0;
                for(size_t i=0;i<size;++i){
                    for(int d=0;d<3;++d)b[i][d]=a[i][d]+factor[i]*shift[i][d];
                    maxMove=std::max(maxMove,factor[i]*std::sqrt(dot(shift[i],shift[i])));
                }
                for(auto f:candidate.faces){
                    Vec x=cross(minus(a[f[1]],a[f[0]]),minus(a[f[2]],a[f[0]]));
                    Vec y=cross(minus(b[f[1]],b[f[0]]),minus(b[f[2]],b[f[0]]));
                    if(dot(x,y)<(cfg.local?.25:.05)*dot(x,x)){
                        flip=true;
                        if(!cfg.local)break;
                        ++throttles;
                        for(int j:f)factor[j]*=.4;
                    }
                }
                if(!flip)break;
            }
            if(flip){trial["rejected"].append("fold");continue;}
            double next=score(proposed);
            if(next<=previous+1.e-5 || maxMove<1.e-6)break;
            JsonV verification;
            try{verification=auditDrape(proposed,body);}
            catch(const std::domain_error&){trial["rejected"].append("degenerate");continue;}
            if(!contact::passed(verification)){
                if(cfg.local)for(const auto& row:verification["self"]){
                    if(row["status"]!="FAIL" || row["id"]=="collider")continue;
                    for(auto key:{"face_a","face_b"})
                        for(int j:candidate.faces.at(row[key].asInt()))shift[j]=Vec{};
                }
                trial["rejected"].append(verification["status"]);continue;
            }
            if(cfg.local)trial["fold_limits"]=throttles;
            trial["accepted"]=true;trial["max_mm"]=maxMove*1000;
            trial["step_scale"]=alpha;trial["mean_score"]=next;
            candidate=std::move(proposed);previous=next;
            break;
        }
        trace["history"].append(trial);
        if(!trial["accepted"].asBool())break;
    }
    trace["best_mean_score"]=previous;
    return candidate;
}

void append(Mesh& all,const Mesh& part,JsonV data,JsonV& links){
    int offset=int(all.points.size());
    check(all.points.size()+part.points.size()<=5000000 && all.faces.size()+part.faces.size()<=5000000,
          "composite mesh budget");
    data["first_face"]=int(all.faces.size());data["first_vertex"]=offset;
    data["faces"]=int(part.faces.size());data["vertices"]=int(part.points.size());
    links.append(data);
    all.points.insert(all.points.end(),part.points.begin(),part.points.end());
    for(auto f:part.faces)all.faces.push_back({f[0]+offset,f[1]+offset,f[2]+offset});
}

JsonV auditDrape(const Mesh& mesh,const Collider& body){
    JsonV info,base,cloth;
    info["meters_per_unit"]=1.;
    if(body.mesh.points.empty())return contact::audit(mesh,info);
    base["role"]="body";base["id"]="collider";
    cloth["role"]="clothing";cloth["id"]="garment";
    Mesh pair;
    append(pair,body.mesh,base,info["links"]);
    append(pair,mesh,cloth,info["links"]);
    return contact::audit(pair,info);
}
} // namespace outfit
