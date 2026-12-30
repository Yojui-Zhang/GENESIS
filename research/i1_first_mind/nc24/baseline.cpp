#include "../nc21/model.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using fm17::Op;
using namespace nc21;
constexpr std::array<unsigned,3> methods{{0,3,4}};
constexpr std::array<const char*,3> names{{"B0","B1","B2"}};
constexpr std::array<const char*,3> classes{{"STATUS","RECALL","EXPLAIN"}};
int cls(std::string_view x){for(unsigned i=0;i<classes.size();++i)if(x==classes[i])return static_cast<int>(i);return -1;}
std::string id(unsigned n){return std::string("H")+(n<10?"0":"")+std::to_string(n);}
bool phrase_ok(const std::string& p){
    if(p.empty()||p.size()>256||canonical(p).empty())return false;
    for(unsigned char c:p)if(c<32||c==127)return false;
    return true;
}
std::vector<Sample> load_dev(const std::string& path){
    std::ifstream f(path,std::ios::binary);std::string line;std::vector<Sample> s;std::set<std::string> unique;std::array<unsigned,3> counts{};
    if(!f||!std::getline(f,line)||line!="phrase\top")throw std::runtime_error("invalid frozen dev header");
    while(std::getline(f,line)){
        const auto pos=line.find('\t');if(pos==line.npos||line.find('\t',pos+1)!=line.npos||s.size()>=12)throw std::runtime_error("invalid dev row/count");
        const auto p=line.substr(0,pos),label=line.substr(pos+1);Op op=Op::STATUS;const int k=cls(label);
        if(k<0||!fm17::parse_op(label,op)||!phrase_ok(p)||!unique.insert(canonical(p)).second)throw std::runtime_error("invalid frozen dev sample");
        ++counts[static_cast<std::size_t>(k)];s.push_back({p,op});
    }
    if(!f.eof()||f.bad()||s.size()!=12||counts!=std::array<unsigned,3>{{4,4,4}})throw std::runtime_error("frozen twelve samples, four per class required");
    return s;
}
struct Query{std::string id,phrase;};
std::vector<Query> load_queries(const std::string& path,const std::vector<Sample>& dev){
    std::ifstream f(path,std::ios::binary);std::string line;std::vector<Query> rows;std::set<std::string> known;
    for(const auto& s:dev)known.insert(canonical(s.phrase));
    if(!f||!std::getline(f,line)||line!="id\tphrase")throw std::runtime_error("invalid fixed prospective query header");
    while(std::getline(f,line)){
        const auto a=line.find('\t');if(a==line.npos||line.find('\t',a+1)!=line.npos||rows.size()>=38)throw std::runtime_error("invalid query row");
        const auto key=line.substr(0,a),p=line.substr(a+1);
        if(key!=id(static_cast<unsigned>(rows.size()+1))||!phrase_ok(p)||!known.insert(canonical(p)).second)throw std::runtime_error("query order or exact/canonical independence gate");
        rows.push_back({key,p});
    }
    if(!f.eof()||f.bad()||rows.size()!=38)throw std::runtime_error("38 prospective query IDs required");
    return rows;
}
void quote(std::string_view s){constexpr char h[]="0123456789abcdef";std::cout<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);else if(c<0x20)std::cout<<"\\u00"<<h[c>>4]<<h[c&15];else std::cout<<static_cast<char>(c);}std::cout<<'"';}
void field(const char* k,std::string_view s){std::cout<<',';quote(k);std::cout<<':';quote(s);}
void number(const char* k,std::size_t n){std::cout<<',';quote(k);std::cout<<':'<<n;}
void real(const char* k,double n){if(!std::isfinite(n))throw std::runtime_error("nonfinite baseline result");std::cout<<',';quote(k);std::cout<<':'<<n;}
void boolean(const char* k,bool n){std::cout<<',';quote(k);std::cout<<':'<<(n?"true":"false");}
void start(const char* kind){std::cout<<"{\"kind\":";quote(kind);}
void end(){std::cout<<"}\n"<<std::flush;if(!std::cout)throw std::runtime_error("committed baseline output failed");}
std::uint64_t elapsed(std::clock_t a){
    const auto b=std::clock();if(a==static_cast<std::clock_t>(-1)||b==static_cast<std::clock_t>(-1)||b<a)throw std::runtime_error("CPU accounting failed");
    return static_cast<std::uint64_t>((static_cast<long double>(b)-a)*1e9L/CLOCKS_PER_SEC);
}
void feature(const Feature& f){number("feature_tokens",f.unigram_bigram_tokens);number("distinct",f.distinct);number("nonzero",f.nonzero);number("collisions",f.collisions);}
}
int main(int argc,char** argv){
    if(argc!=3)return 2;
    try{
        std::cout<<std::setprecision(17);
        const auto dev=load_dev(argv[1]);
        for(std::size_t i=0;i<dev.size();++i){start("train_sample");number("sample_order",i+1);field("phrase",dev[i].phrase);field("op",fm17::op_name(dev[i].op));feature(encode(dev[i].phrase));end();}
        // Exactly one actual bounded frozen NC21 softmax training, before
        // opening even the phrase-only query file. No held truth input exists
        // in this executable, no model tuning, no held update.
        const auto begin=std::clock();const auto fit=train(dev);const auto train_cpu=elapsed(begin);
        const bool finite=std::all_of(fit.model.w.begin(),fit.model.w.end(),[](float w){return std::isfinite(w);});
        if(!finite||fit.updates!=160||fit.before_sha.size()!=64||fit.after_sha.size()!=64||sizeof(Model)!=6156)throw std::runtime_error("native fit invariant");
        start("train");number("samples",dev.size());number("parameters",fit.model.w.size());number("model_bytes",sizeof(Model));
        field("before_sha",fit.before_sha);field("after_sha",fit.after_sha);real("initial_loss",fit.initial_loss);real("final_loss",fit.final_loss);
        number("updates",fit.updates);number("nonzero_weights",fit.nonzero_weights);number("cpu_ns",train_cpu);boolean("finite_weights",finite);boolean("queries_not_open",true);end();
        const auto queries=load_queries(argv[2],dev);
        for(const auto& q:queries){
            const auto f=encode(q.phrase);const auto j=lexical_overlap(q.phrase,dev);
            for(std::size_t i=0;i<methods.size();++i){
                const auto t=std::clock();const auto p=classify(methods[i],dev,fit.model,q.phrase);const auto cpu=elapsed(t);
                if((!p.raw_op.empty()&&cls(p.raw_op)<0)||(!p.candidate.empty()&&cls(p.candidate)<0)||p.abstain!=p.candidate.empty()||
                   !std::all_of(p.scores.begin(),p.scores.end(),[](double s){return std::isfinite(s)&&s>=0&&s<=1;})||!std::isfinite(j)||j<0||j>1)
                    throw std::runtime_error("invalid baseline output");
                start("prediction");field("id",q.id);field("phrase",q.phrase);field("method",names[i]);number("nc21_method",methods[i]);
                field("raw_op",p.raw_op.empty()?"UNKNOWN":p.raw_op);field("candidate",p.candidate.empty()?"UNKNOWN":p.candidate);
                boolean("abstain",p.abstain);std::cout<<",\"scores\":["<<p.scores[0]<<','<<p.scores[1]<<','<<p.scores[2]<<']';
                real("margin",p.margin);real("nearest_feature_cosine",p.overlap);real("lexical_jaccard",j);field("overlap_group",j<.20?"low":"high");number("cpu_ns",cpu);feature(f);end();
            }
        }
        start("summary");number("training_fits",1);number("fixed_development",12);number("held_queries",queries.size());number("predictions",queries.size()*methods.size());
        boolean("candidate_not_execution",true);boolean("no_held_truth_input",true);boolean("no_held_update",true);end();
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
