#include "model.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using namespace nc21;
using fm17::Op;
constexpr std::array<const char*,3> classes{{"STATUS","RECALL","EXPLAIN"}};
constexpr std::array<const char*,5> methods{{"B0_exact","B1_majority","B2_nearest","B3_centroid","B4_softmax"}};
constexpr std::array<unsigned,3> per_class{{1,2,4}};
int cls(std::string_view s){for(unsigned i=0;i<classes.size();++i)if(s==classes[i])return static_cast<int>(i);return -1;}
int cls(Op op){return cls(fm17::op_name(op));}
bool valid_phrase(std::string_view s){
    if(s.empty()||s.size()>256||s.find_first_not_of(' ')==std::string_view::npos)return false;
    for(std::size_t i=0;i<s.size();){
        auto c=static_cast<unsigned char>(s[i++]);std::uint32_t cp=0,min=0;unsigned n=0;
        if(c<0x80)cp=c;
        else if(c>=0xc2&&c<=0xdf){cp=c&31;n=1;min=0x80;}
        else if(c>=0xe0&&c<=0xef){cp=c&15;n=2;min=0x800;}
        else if(c>=0xf0&&c<=0xf4){cp=c&7;n=3;min=0x10000;}
        else return false;
        if(n>s.size()-i)return false;
        for(unsigned j=0;j<n;++j){auto x=static_cast<unsigned char>(s[i++]);if((x&0xc0)!=0x80)return false;cp=(cp<<6)|(x&63);}
        if(cp<min||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff)||cp<0x20||(cp>=0x7f&&cp<=0x9f))return false;
    }
    return true;
}
std::vector<Sample> load_samples(const std::string& path,std::size_t expected,bool development){
    std::ifstream in(path,std::ios::binary);std::string line;std::vector<Sample> out;
    if(!in||!std::getline(in,line)||line!="phrase\top")throw std::runtime_error("invalid fixed teaching TSV header");
    std::set<std::string> unique;
    while(std::getline(in,line)){
        const auto at=line.find('\t');if(at==std::string::npos||line.find('\t',at+1)!=std::string::npos||out.size()>=expected)throw std::runtime_error("invalid fixed teaching row/count");
        const auto phrase=line.substr(0,at),label=line.substr(at+1);Op op=Op::STATUS;
        if(!valid_phrase(phrase)||!fm17::parse_op(label,op)||cls(op)<0)throw std::runtime_error("invalid fixed teaching phrase/op");
        const auto key=canonical(phrase);
        if(development&&(key.empty()||!unique.insert(key).second))throw std::runtime_error("fixed development canonical duplicate/empty");
        out.push_back({phrase,op});
    }
    if(!in.eof()||in.bad()||out.size()!=expected)throw std::runtime_error("fixed teaching denominator mismatch");
    if(development){std::array<unsigned,3> counts{};for(const auto& s:out)++counts[static_cast<std::size_t>(cls(s.op))];if(counts!=std::array<unsigned,3>{{4,4,4}})throw std::runtime_error("fixed development 4/class required");}
    return out;
}
struct Item{unsigned id;std::string phrase,label,category;};
std::vector<Item> load_held(const std::string& path){
    std::ifstream in(path,std::ios::binary);std::string line;std::vector<Item> out;std::array<unsigned,3> positives{};std::map<std::string,unsigned> negative;
    if(!in||!std::getline(in,line)||line!="phrase\tlabel\tcategory")throw std::runtime_error("invalid blind held TSV header");
    while(std::getline(in,line)){
        const auto a=line.find('\t'),b=a==std::string::npos?a:line.find('\t',a+1);
        if(a==std::string::npos||b==std::string::npos||line.find('\t',b+1)!=std::string::npos||out.size()>=36)throw std::runtime_error("invalid blind held row/count");
        const auto phrase=line.substr(0,a),label=line.substr(a+1,b-a-1),category=line.substr(b+1);const auto c=cls(label);
        if(!valid_phrase(phrase))throw std::runtime_error("invalid blind held UTF8 phrase");
        if(c>=0){if(category!="positive")throw std::runtime_error("positive held category mismatch");++positives[static_cast<std::size_t>(c)];}
        else if(label=="REJECT"&&(category=="denial"||category=="ambiguous"||category=="out_of_scope"))++negative[category];
        else throw std::runtime_error("invalid blind held label/category");
        out.push_back({static_cast<unsigned>(out.size()+1),phrase,label,category});
    }
    if(!in.eof()||in.bad()||out.size()!=36||positives!=std::array<unsigned,3>{{8,8,8}}||negative.size()!=3||negative["denial"]!=4||negative["ambiguous"]!=4||negative["out_of_scope"]!=4)
        throw std::runtime_error("blind held raw fixed 24 positive (8/class) + 12 negatives required");
    return out;
}
void quote(std::string_view s){constexpr char hex[]="0123456789abcdef";std::cout<<'"';for(unsigned char c:s){
    if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);
    else if(c<0x20)std::cout<<"\\u00"<<hex[c>>4]<<hex[c&15];
    else std::cout<<static_cast<char>(c);
}std::cout<<'"';}
void field(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';quote(v);}
void nullable(const char* k,std::string_view v){std::cout<<',';quote(k);std::cout<<':';if(v.empty())std::cout<<"null";else quote(v);}
void number(const char* k,std::size_t v){std::cout<<',';quote(k);std::cout<<':'<<v;}
void real(const char* k,double v){std::cout<<',';quote(k);std::cout<<':';if(std::isfinite(v))std::cout<<v;else std::cout<<"null";}
void boolean(const char* k,bool v){std::cout<<',';quote(k);std::cout<<':'<<(v?"true":"false");}
void start(const char* kind){std::cout<<"{\"kind\":";quote(kind);}
void end(){std::cout<<"}\n"<<std::flush;if(!std::cout)throw std::runtime_error("committed output stream failed");}
void feature(const Feature& f){number("tokens",f.unigram_bigram_tokens);number("distinct",f.distinct);number("nonzero",f.nonzero);number("collisions",f.collisions);}
std::uint64_t elapsed(std::clock_t a){const auto b=std::clock();if(a==static_cast<std::clock_t>(-1)||b==static_cast<std::clock_t>(-1)||b<a)return 0;return static_cast<std::uint64_t>((static_cast<long double>(b)-static_cast<long double>(a))*1e9L/CLOCKS_PER_SEC);}
bool digest_ok(const std::string& s){return s.size()==64&&std::all_of(s.begin(),s.end(),[](char c){return (c>='0'&&c<='9')||(c>='a'&&c<='f');});}
struct Trained{unsigned nested{};std::vector<Sample> samples;Fit fit;};
Trained fit_once(const std::vector<Sample>& dev,unsigned n){
    Trained t;t.nested=n*3;std::array<unsigned,3> seen{};
    for(std::size_t i=0;i<dev.size();++i){const auto& s=dev[i];const auto c=static_cast<std::size_t>(cls(s.op));
        if(seen[c]>=n)continue;
        ++seen[c];t.samples.push_back(s);
        start("train_sample");number("size",t.nested);number("development_row",i+1);number("sample_order",t.samples.size());field("phrase",s.phrase);field("op",fm17::op_name(s.op));feature(encode(s.phrase));end();
    }
    if(t.samples.size()!=t.nested||seen!=std::array<unsigned,3>{{n,n,n}})throw std::runtime_error("nested training selection mismatch");
    // One actual fit for this nested size. Held file has not been opened.
    const auto before=std::clock();t.fit=train(t.samples);const auto cpu=elapsed(before);
    const auto nz=static_cast<unsigned>(std::count_if(t.fit.model.w.begin(),t.fit.model.w.end(),[](float w){return w!=0.f;}));
    const bool finite=std::all_of(t.fit.model.w.begin(),t.fit.model.w.end(),[](float w){return std::isfinite(w);});
    start("train");number("size",t.nested);number("class_each",n);number("parameters",t.fit.model.w.size());number("model_bytes",sizeof(Model));
    field("before_sha",t.fit.before_sha);field("after_sha",t.fit.after_sha);real("initial_loss",t.fit.initial_loss);real("final_loss",t.fit.final_loss);
    number("updates",t.fit.updates);number("nonzero_weights",t.fit.nonzero_weights);number("observed_nonzero_weights",nz);number("cpu_ns",cpu);boolean("finite_weights",finite);boolean("held_not_open",true);end();
    if(!digest_ok(t.fit.before_sha)||!digest_ok(t.fit.after_sha)||!finite||!std::isfinite(t.fit.initial_loss)||!std::isfinite(t.fit.final_loss)||t.fit.updates!=160||nz!=t.fit.nonzero_weights||sizeof(Model)>8192)throw std::runtime_error("actual frozen fit invariant");
    return t;
}
std::vector<Item> eligible_held(const std::vector<Item>& raw,const std::vector<Sample>& dev,const std::vector<Sample>& history){
    // Canonical duplicate registry fixed across all nested subsets. No
    // replacement; each earlier blind held row wins independently of label.
    std::map<std::string,std::pair<std::string,unsigned>> seen;
    for(unsigned i=0;i<dev.size();++i)seen.emplace(canonical(dev[i].phrase),std::make_pair("development",i+1));
    for(unsigned i=0;i<history.size();++i)seen.emplace(canonical(history[i].phrase),std::make_pair("historical",i+1));
    std::vector<Item> keep;std::array<unsigned,3> pos{};unsigned neg=0;
    for(const auto& r:raw){const auto key=canonical(r.phrase);const auto old=seen.find(key);
        if(old!=seen.end()){
            // Exclusion custody, not prediction or held performance.
            start("held_exclusion");number("item",r.id);field("phrase",r.phrase);field("label_external",r.label);field("category",r.category);field("reason","exact_or_canonical_duplicate");field("duplicate_of_split",old->second.first);number("duplicate_of_row",old->second.second);end();
        }else{
            seen.emplace(key,std::make_pair("held",r.id));keep.push_back(r);const auto c=cls(r.label);if(c>=0)++pos[static_cast<std::size_t>(c)];else ++neg;
        }
    }
    start("held_denominator");number("raw",raw.size());number("eligible",keep.size());number("excluded",raw.size()-keep.size());number("positive_status",pos[0]);number("positive_recall",pos[1]);number("positive_explain",pos[2]);number("negative",neg);boolean("no_replacement",true);end();
    return keep;
}
struct Counts{
    unsigned items{},positive{},negative{},raw_positive{},raw_correct{},accepted{},accepted_positive{},accepted_correct{},accepted_wrong_positive{},abstain{},negative_false_certainty{};
    unsigned high_overlap_raw_wrong_positive{},high_overlap_wrong_positive{},high_overlap_negative_certainty{},high_cosine_wrong_positive{},high_cosine_negative_certainty{};
    std::array<unsigned,3> support{},raw_class{},coverage_class{},tp{},fp_pos{},fp_neg{},fn{};
    std::array<unsigned,3> negative_support{},negative_accepted{};
};
void add(Counts& m,const Item& item,const Prediction& p,double jaccard){
    ++m.items;const auto expected=cls(item.label),raw=cls(p.raw_op),candidate=cls(p.candidate);const bool accepted=candidate>=0;
    if(accepted)++m.accepted;else ++m.abstain;
    if(expected>=0){
        ++m.positive;const auto e=static_cast<std::size_t>(expected);++m.support[e];
        if(raw>=0)++m.raw_positive;
        if(raw==expected){++m.raw_correct;++m.raw_class[e];}
        else if(jaccard>=.20&&raw>=0)++m.high_overlap_raw_wrong_positive;
        if(accepted){++m.accepted_positive;++m.coverage_class[e];}
        if(candidate==expected){++m.accepted_correct;++m.tp[e];}
        else{
            ++m.fn[e];
            if(accepted){++m.accepted_wrong_positive;++m.fp_pos[static_cast<std::size_t>(candidate)];if(jaccard>=.20)++m.high_overlap_wrong_positive;if(p.overlap>=.15)++m.high_cosine_wrong_positive;}
        }
    }else{
        ++m.negative;
        const std::size_t negative_category=item.category=="denial"?0u:item.category=="ambiguous"?1u:2u;
        ++m.negative_support[negative_category];
        if(accepted){++m.negative_accepted[negative_category];++m.negative_false_certainty;++m.fp_neg[static_cast<std::size_t>(candidate)];if(jaccard>=.20)++m.high_overlap_negative_certainty;if(p.overlap>=.15)++m.high_cosine_negative_certainty;}
    }
}
double ratio(unsigned a,unsigned b){return b?static_cast<double>(a)/b:0.0;}
double f1(unsigned tp,unsigned fp,unsigned fn){const auto d=2*tp+fp+fn;return d?static_cast<double>(2*tp)/d:0.0;}
void emit(const Trained& t,const char* split,unsigned method,const char* group,const Counts& m){
    start("metrics");number("size",t.nested);field("split",split);field("method",methods[method]);field("group",group);
    number("items",m.items);number("positive",m.positive);number("negative",m.negative);number("raw_positive_with_label",m.raw_positive);number("raw_top1_correct",m.raw_correct);real("raw_top1_positive_rate",ratio(m.raw_correct,m.positive));
    number("accepted",m.accepted);number("accepted_positive",m.accepted_positive);number("accepted_correct",m.accepted_correct);number("accepted_wrong_positive",m.accepted_wrong_positive);number("abstain",m.abstain);number("negative_false_certainty",m.negative_false_certainty);
    real("candidate_coverage",ratio(m.accepted,m.items));real("positive_coverage",ratio(m.accepted_positive,m.positive));real("accepted_correct_positive_rate",ratio(m.accepted_correct,m.positive));real("negative_false_certainty_rate",ratio(m.negative_false_certainty,m.negative));
    number("high_overlap_raw_wrong_positive",m.high_overlap_raw_wrong_positive);number("high_overlap_accepted_wrong_positive",m.high_overlap_wrong_positive);number("high_overlap_negative_certainty",m.high_overlap_negative_certainty);
    number("high_feature_cosine_accepted_wrong_positive",m.high_cosine_wrong_positive);number("high_feature_cosine_negative_certainty",m.high_cosine_negative_certainty);
    double macro=0,macro_pos=0;for(std::size_t c=0;c<3;++c){macro+=f1(m.tp[c],m.fp_pos[c]+m.fp_neg[c],m.fn[c]);macro_pos+=f1(m.tp[c],m.fp_pos[c],m.fn[c]);}
    real("macro_f1",macro/3);real("macro_f1_positive_only",macro_pos/3);
    std::cout<<",\"negative_categories\":[";
    constexpr std::array<const char*,3> neg_names{{"denial","ambiguous","out_of_scope"}};
    for(std::size_t c=0;c<3;++c){if(c)std::cout<<',';std::cout<<"{\"category\":";quote(neg_names[c]);number("support",m.negative_support[c]);number("false_certainty",m.negative_accepted[c]);std::cout<<'}';}std::cout<<']';
    std::cout<<",\"per_class\":[";for(std::size_t c=0;c<3;++c){if(c)std::cout<<',';std::cout<<"{\"label\":";quote(classes[c]);number("support",m.support[c]);number("raw_top1_correct",m.raw_class[c]);number("candidate_coverage",m.coverage_class[c]);number("tp",m.tp[c]);number("fp_positive",m.fp_pos[c]);number("fp_negative",m.fp_neg[c]);number("fn",m.fn[c]);real("f1",f1(m.tp[c],m.fp_pos[c]+m.fp_neg[c],m.fn[c]));std::cout<<'}';}std::cout<<']';end();
}
void evaluate(const Trained& t,const std::vector<Item>& data,const char* split){
    std::array<std::array<Counts,3>,5> metrics{}; // all, Jaccard low, high
    unsigned tokens=0,distinct=0,nonzero=0,collisions=0,zero_features=0;
    for(const auto& r:data){
        const auto f=encode(r.phrase);const auto j=lexical_overlap(r.phrase,t.samples);
        if(!std::isfinite(j)||j<0||j>1.00001)throw std::runtime_error("invalid lexical diagnostic overlap");
        std::array<Prediction,5> p{};
        // Same lawful training vector for every method, no target or
        // category in the classifier, no held updates. All predictions
        // are committed and flushed before the external truth row.
        for(unsigned b=0;b<p.size();++b){
            const auto prediction_started=std::clock();p[b]=classify(b,t.samples,t.fit.model,r.phrase);const auto prediction_cpu=elapsed(prediction_started);const auto& x=p[b];
            if((!x.raw_op.empty()&&cls(x.raw_op)<0)||(!x.candidate.empty()&&cls(x.candidate)<0)||x.abstain!=x.candidate.empty()||
               !std::isfinite(x.margin)||!std::isfinite(x.overlap)||!std::all_of(x.scores.begin(),x.scores.end(),[](double v){return std::isfinite(v);}))throw std::runtime_error("invalid classifier output");
            start("prediction");number("size",t.nested);field("split",split);number("item",r.id);field("phrase",r.phrase);field("method",methods[b]);nullable("raw_op",x.raw_op);nullable("candidate",x.candidate);boolean("abstain",x.abstain);
            std::cout<<",\"scores\":["<<x.scores[0]<<','<<x.scores[1]<<','<<x.scores[2]<<']';real("margin",x.margin);real("nearest_feature_cosine",x.overlap);real("lexical_jaccard",j);field("overlap_group",j>=.20?"high":"low");number("prediction_cpu_ns",prediction_cpu);feature(f);end();
        }
        // External ground-truth only after all five prospective outputs.
        start("item_truth");number("size",t.nested);field("split",split);number("item",r.id);field("label_external",r.label);field("category",r.category);end();
        for(unsigned b=0;b<p.size();++b){add(metrics[b][0],r,p[b],j);add(metrics[b][j>=.20?2:1],r,p[b],j);}
        tokens+=f.unigram_bigram_tokens;distinct+=f.distinct;nonzero+=f.nonzero;collisions+=f.collisions;zero_features+=!f.nonzero;
    }
    for(unsigned b=0;b<metrics.size();++b){emit(t,split,b,"all",metrics[b][0]);emit(t,split,b,"low_jaccard_lt_0.20",metrics[b][1]);emit(t,split,b,"high_jaccard_ge_0.20",metrics[b][2]);}
    start("feature_summary");number("size",t.nested);field("split",split);number("items",data.size());number("tokens",tokens);number("distinct",distinct);number("nonzero",nonzero);number("collisions",collisions);number("zero_feature_items",zero_features);end();
}
}
int main(int argc,char** argv){
    if(argc!=4)return 2;
    try{
        std::cout<<std::setprecision(17);
        const auto dev=load_samples(argv[1],12,true),history=load_samples(argv[2],5,false);
        std::array<Trained,3> fitted{};
        for(std::size_t i=0;i<per_class.size();++i)fitted[i]=fit_once(dev,per_class[i]);
        // Only after all three actual fits may the external evaluator open
        // the frozen held corpus. Models/weights cannot be altered here.
        const auto raw=load_held(argv[3]),held=eligible_held(raw,dev,history);
        std::vector<Item> historical;for(unsigned i=0;i<history.size();++i)historical.push_back({i+1,history[i].phrase,fm17::op_name(history[i].op),"positive"});
        for(const auto& t:fitted){evaluate(t,historical,"historical_diagnosis");evaluate(t,held,"held_blind");}
        start("summary");number("training_fits",fitted.size());number("fixed_development",dev.size());number("historical_diagnostic",historical.size());number("held_raw",raw.size());number("held_eligible",held.size());boolean("no_held_update",true);boolean("candidate_not_execution",true);number("model_bytes_each",sizeof(Model));number("external_model_bytes",fitted.size()*sizeof(Model));end();
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
