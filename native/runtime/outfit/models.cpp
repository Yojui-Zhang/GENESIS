#include "models.hpp"
#include "../network.hpp"
#include "../latent_rng.hpp"
#include <map>
#include <set>

namespace outfit {
namespace {
using std::vector;
struct Winner {int index;double confidence;};
Winner classify(const float* z,int n){
    int k=int(std::max_element(z,z+n)-z);
    double sum=0.;
    for(int i=0;i<n;++i)sum+=std::exp(double(z[i])-z[k]);
    return {k,1./sum};
}
double sigmoid(double x){return 1./(1.+std::exp(-std::clamp(x,-80.,80.)));}

vector<int> codepoints(const string& text) {
    check(text.size()<=32768,"text input too long");
    auto s=icu::UnicodeString::fromUTF8(text);
    string back;
    s.toUTF8String(back);
    check(text==back,"invalid UTF-8");
    s.foldCase();
    vector<int> out;
    for(int i=0;i<s.length();i=s.moveIndex32(i,1))out.push_back(s.char32At(i));
    return out;
}

void checkLabels(const JsonV& a){
    std::set<string> seen;
    check(a.isArray() && !a.empty() && a.size()<=256,"invalid tag list");
    for(const auto& s:a){
        check(s.isString() && !s.asString().empty() && s.asString().size()<=80 &&
              seen.insert(s.asString()).second,"invalid or duplicate model label");
    }
}
} // namespace

int lookup(const JsonV& labels,const string& key){
    for(int i=0;i<int(labels.size());++i)if(labels[i]==key)return i;
    return -1;
}

struct Models::Impl {
    fs::path dir;
    JsonV info;
    Ort::Env env{ORT_LOGGING_LEVEL_ERROR,"genesis-outfit"};
    Ort::SessionOptions opt;
    std::map<string,std::unique_ptr<Network>> models;
    Impl(const fs::path& root,int threads):dir(root),info(layer::loadJson(root/"manifest.json")){
        check(threads>=1 && threads<=128,"invalid inference thread budget");
        opt.SetIntraOpNumThreads(threads);
        opt.SetInterOpNumThreads(1);
        opt.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
        auto& text=info["text"];
        int n=info["side"].asInt(),dim=info["dim"].asInt();
        check(info["format"]=="outfit-native-v1" && n>=64 && n<=384 && n%16==0 &&
              dim>=16 && dim<=512 && info["band"]==2.5 && text["format"]=="outfit-tagger-v1" &&
              text["length"].asInt()>0 && text["length"].asInt()<=4096,"unsupported outfit model");
        for(auto key:{"categories","tags"})checkLabels(info[key]);
        for(auto key:{"items","colors","attrs"})checkLabels(text[key]);
        int nc=int(info["categories"].size());
        check(info["tags"].size()==nc+text["attrs"].size(),"incompatible visual and phrase heads");
        for(int i=0;i<int(info["tags"].size());++i){
            auto tag=info["tags"][i];
            check(i<nc?(tag==info["categories"][i]&&tag==text["items"][i]):tag==text["attrs"][i-nc],
                  "misaligned condition labels");
        }
    }
    Network& graph(const string& key){
        auto& net=models[key];
        if(!net){
            fs::path p=dir/(key+".onnx");
            check(!fs::is_symlink(p),"untrusted model path");
            net=std::make_unique<Network>(env,opt,p,info["files"]);
        }
        return *net;
    }
};
Models::Models(const fs::path& root,int threads):impl(std::make_unique<Impl>(root,threads)){}
Models::~Models()=default;
int Models::side()const{return impl->info["side"].asInt();}
const JsonV& Models::manifest()const{return impl->info;}

JsonV Models::text(const string& prompt,JsonV& trace,Field* raw){
    const auto& cfg=manifest()["text"];
    auto chars=codepoints(prompt);
    int size=cfg["length"].asInt();
    check(!chars.empty() && int(chars.size())<=size,"empty or oversized outfit prompt");
    std::map<int,int> index;
    int id=2;
    for(auto c:codepoints(cfg["chars"].asString()))check(index.emplace(c,id++).second,"duplicate character");
    Field input(size);
    int unknown=0;
    for(int i=0;i<int(chars.size());++i){
        int ch=chars[i];
        if(index.count(ch))input[i]=float(index.at(ch));
        else{input[i]=1.;++unknown;}
    }
    int ni=int(cfg["items"].size())+1,nc=int(cfg["colors"].size())+1,ns=int(cfg["attrs"].size());
    int width=ni+nc+1+ns;
    Field out(size*width);
    impl->graph("outfit_text").run({{"chars",&input}},{{"tags",&out}});
    if(raw)*raw=out;
    trace["unknown_codepoints"]=unknown;
    trace["characters"]=int(chars.size());
    trace["spans"]=JsonV(Json::arrayValue);
    JsonV planned(Json::arrayValue);
    vector<Winner> winners;
    for(int j=0;j<int(chars.size());++j)winners.push_back(classify(out.data()+j*width,ni));
    std::set<string> seen;
    for(int i=0;i<int(winners.size());){
        int j=i+1;
        auto label=winners[i].index;
        if(!label){++i;continue;}
        while(j<int(winners.size()) && winners[j].index==label)++j;
        double prob=0.;
        Field mean(width);
        for(int k=i;k<j;++k){
            prob+=winners[k].confidence/(j-i);
            for(int a=ni;a<width;++a)mean[a]+=out[k*width+a]/float(j-i);
        }
        const string kind=cfg["items"][label-1].asString();
        const auto color=classify(mean.data()+ni,nc);
        double exclude=sigmoid(mean[ni+nc]);
        JsonV span;
        span["first"]=i;span["last_exclusive"]=j;span["kind"]=kind;
        span["confidence"]=prob;span["exclude_probability"]=exclude;
        span["color_confidence"]=color.confidence;
        // A partial or uncertain span is retained in diagnostics, never forced.
        bool reliable=prob>=.72 && (j-i>=2 || chars[i]>=0x3400) && (exclude<.35 || exclude>.65);
        span["status"]=!reliable?"uncertain":exclude>.65?"excluded":"requested";
        if(reliable){
            JsonV item;
            item["kind"]=kind;item["id"]=kind;
            if(color.index && color.confidence>=.55)item["color"]=cfg["colors"][color.index-1];
            item["styles"]=JsonV(Json::arrayValue);
            if(lookup(manifest()["categories"],kind)>=0){
                for(int a=0;a<ns;++a)if(sigmoid(mean[ni+nc+1+a])>=.5)
                    item["styles"].append(cfg["attrs"][a]);
            }
            span["item"]=item;
            check(seen.insert(kind).second,"conflicting item mentions require explicit item IDs");
            if(exclude<.35)planned.append(item);
        }
        trace["spans"].append(span);
        i=j;
    }
    return planned;
}

Field Models::draw(const string& kind,const JsonV& styles,unsigned seed,int steps,float guidance,JsonV& trace){
    check(steps>=1 && steps<=256 && guidance>=0 && guidance<=5,"outline sampler budget");
    const auto& tags=manifest()["tags"];
    const int dim=manifest()["dim"].asInt(),nc=int(manifest()["categories"].size());
    Field label(tags.size()),empty(tags.size());
    int category=lookup(manifest()["categories"],kind);
    check(category>=0,"unknown garment type");
    label[category]=1;
    check(styles.isArray(),"styles must be an array");
    for(auto& s:styles){
        int idx=lookup(tags,s.asString());
        check(idx>=nc && label[idx]==0,"invalid or duplicate style tag");
        label[idx]=1;
    }
    Field z=noise(dim,seed),v(dim),base(dim),time(1);
    auto& flow=impl->graph("outline_flow");
    for(int k=0;k<steps;++k){
        time[0]=float(k)/steps;
        flow.run({{"z",&z},{"t",&time},{"labels",&label}},{{"velocity",&v}});
        if(guidance!=1)flow.run({{"z",&z},{"t",&time},{"labels",&empty}},{{"velocity",&base}});
        for(int j=0;j<dim;++j){
            z[j]+=(guidance==1?v[j]:base[j]+guidance*(v[j]-base[j]))/steps;
            check(std::abs(z[j])<200,"unstable outline integration");
        }
    }
    Field result(3*side()*side());
    impl->graph("outline_decode").run({{"z",&z}},{{"views",&result}});
    trace["seed"]=seed;trace["steps"]=steps;trace["guidance"]=guidance;
    return result;
}

FieldResult Models::garment(Field& images){
    const int n=side();
    check(int(images.size())==3*n*n,"view shape");
    for(int i=0;i<3*n*n;++i)check(images[i]>=0 && images[i]<=1,"invalid image pixel");
    check(std::count_if(images.begin(),images.begin()+n*n,[](float v){return v>.05f;})>=8,
          "empty front view");
    const auto& labels=manifest()["tags"];
    Field tags(labels.size()),values(n*n*(n/2));
    impl->graph("wear").run({{"views",&images}},{{"field",&values},{"tags",&tags}});
    auto nc=int(manifest()["categories"].size());
    auto top=classify(tags.data(),nc);
    JsonV result;
    result["kind"]=labels[top.index];
    result["confidence"]=top.confidence;
    result["styles"]=JsonV(Json::arrayValue);
    for(int i=nc;i<int(tags.size());++i){
        double p=sigmoid(tags[i]);
        result["attributes"][labels[i].asString()]=p;
        if(p>=.5)result["styles"].append(labels[i]);
    }
    return {std::move(values),result};
}
} // namespace outfit
