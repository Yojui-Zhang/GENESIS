#include "proto.hpp"
#include "../nc21/model.hpp"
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
using namespace nc25;
using namespace fm17;
constexpr std::array<const char*,3> classes{{"STATUS","RECALL","EXPLAIN"}};
constexpr std::array<const char*,5> methods{{"P0","P1","P2","P3","P4"}};
int cls(std::string_view x){for(unsigned k=0;k<classes.size();++k)if(x==classes[k])return static_cast<int>(k);return -1;}
int cls(Op x){return cls(op_name(x));}
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
std::string id(char p,unsigned i){return std::string(1,p)+(i<10?"0":"")+std::to_string(i);}
std::vector<std::string> split(const std::string& s){std::vector<std::string> out;std::size_t a=0;for(;;){const auto b=s.find('\t',a);if(b==s.npos){out.push_back(s.substr(a));return out;}out.push_back(s.substr(a,b-a));a=b+1;}}
Op parse(const std::string& s){Op op=Op::STATUS;require(cls(s)>=0&&parse_op(s,op),"invalid passive op");return op;}
struct Held{std::string id,phrase,label,category;};
struct Pair{std::string id,term,paraphrase;Op a,b;};
struct Input{std::vector<nc21::Sample> dev;std::vector<Held> held;std::vector<Pair> pairs;};
Input inputs(const char* dev,const char* held,const char* pairs){
    Input x;std::set<std::string> canonical;std::string line;std::array<unsigned,3> labels{},positive{};std::map<std::string,unsigned> negative;
    auto unique=[&](const std::string& p){require(!p.empty()&&p.size()<=256,"invalid phrase bound");for(unsigned char c:p)require(c>=32&&c!=127,"invalid phrase control");const auto k=nc21::canonical(p);require(!k.empty()&&canonical.insert(k).second,"canonical input collision");};
    std::ifstream a(dev,std::ios::binary),b(held,std::ios::binary),c(pairs,std::ios::binary);
    require(a&&std::getline(a,line)&&line=="phrase\top","dev header");
    while(std::getline(a,line)){
        const auto t=split(line);require(t.size()==2&&x.dev.size()<12,"dev row/count");unique(t[0]);const auto op=parse(t[1]);++labels[static_cast<unsigned>(cls(op))];x.dev.push_back({t[0],op});
    }
    require(a.eof()&&!a.bad()&&x.dev.size()==12&&labels==std::array<unsigned,3>{{4,4,4}},"dev exact counts");
    require(b&&std::getline(b,line)&&line=="id\tphrase\tlabel\tcategory","held header");
    while(std::getline(b,line)){
        const auto t=split(line);require(t.size()==4&&x.held.size()<30&&t[0]==id('H',static_cast<unsigned>(x.held.size()+1)),"held row/id");unique(t[1]);const int k=cls(t[2]);
        if(k>=0){require(t[3]=="positive","positive category");++positive[static_cast<unsigned>(k)];}
        else{require(t[2]=="REJECT"&&(t[3]=="denial"||t[3]=="ambiguous"||t[3]=="out_of_scope"),"negative category");++negative[t[3]];}
        x.held.push_back({t[0],t[1],t[2],t[3]});
    }
    require(b.eof()&&!b.bad()&&x.held.size()==30&&positive==std::array<unsigned,3>{{6,6,6}}&&negative["denial"]==4&&negative["ambiguous"]==4&&negative["out_of_scope"]==4,"held fixed denominator");
    require(c&&std::getline(c,line)&&line=="id\tprivate_phrase\top_a\top_b\tparaphrase","contrast header");
    while(std::getline(c,line)){
        const auto t=split(line);require(t.size()==5&&x.pairs.size()<6&&t[0]==id('P',static_cast<unsigned>(x.pairs.size()+1)),"contrast row/id");
        unique(t[1]);unique(t[4]);const auto oa=parse(t[2]),ob=parse(t[3]);require(oa!=ob,"contrast distinct operator mapping");
        x.pairs.push_back({t[0],t[1],t[4],oa,ob});
    }
    require(c.eof()&&!c.bad()&&x.pairs.size()==6,"contrast exact six pairs");return x;
}
const Representation& rep(const RepresentationStore& s,const std::string& id,const std::string& phrase){
    const auto* p=s.find_id(id);require(p&&p->phrase==phrase&&s.find_phrase(phrase)==p,"actual representation phrase/id mismatch");return *p;
}
void quote(std::string_view s){constexpr char h[]="0123456789abcdef";std::cout<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')std::cout<<'\\'<<static_cast<char>(c);else if(c<0x20)std::cout<<"\\u00"<<h[c>>4]<<h[c&15];else std::cout<<static_cast<char>(c);}std::cout<<'"';}
void field(const char* k,std::string_view x){std::cout<<',';quote(k);std::cout<<':';quote(x);}
void nullable(const char* k,std::string_view x){std::cout<<',';quote(k);std::cout<<':';if(x.empty())std::cout<<"null";else quote(x);}
void number(const char* k,std::size_t x){std::cout<<',';quote(k);std::cout<<':'<<x;}
void real(const char* k,double x){require(std::isfinite(x),"nonfinite real output");std::cout<<',';quote(k);std::cout<<':'<<x;}
void boolean(const char* k,bool x){std::cout<<',';quote(k);std::cout<<':'<<(x?"true":"false");}
void start(const char* k){std::cout<<"{\"kind\":";quote(k);}
void end(){std::cout<<"}\n"<<std::flush;require(bool(std::cout),"committed output failed");}
std::uint64_t elapsed(std::clock_t a){const auto b=std::clock();require(a!=static_cast<std::clock_t>(-1)&&b!=static_cast<std::clock_t>(-1)&&b>=a,"CPU accounting failed");return static_cast<std::uint64_t>((static_cast<long double>(b)-a)*1e9L/CLOCKS_PER_SEC);}
void counts(const std::array<unsigned,3>& c){std::cout<<",\"counts\":["<<c[0]<<','<<c[1]<<','<<c[2]<<']';}
void pred(const Prediction& p){
    require((cls(p.raw_op)>=0||p.raw_op=="UNKNOWN")&&(cls(p.candidate)>=0||p.candidate=="UNKNOWN")&&p.abstain==(p.candidate=="UNKNOWN")&&
            (p.abstain||p.candidate==p.raw_op)&&std::all_of(p.scores.begin(),p.scores.end(),[](double s){return std::isfinite(s)&&s>=-1&&s<=1;}),"invalid candidate");
    field("raw_op",p.raw_op);field("candidate",p.candidate);boolean("abstain",p.abstain);
    std::cout<<",\"scores\":["<<p.scores[0]<<','<<p.scores[1]<<','<<p.scores[2]<<']';real("margin",p.margin);
}
Prediction convert(const nc21::Prediction& p){return {p.raw_op.empty()?"UNKNOWN":p.raw_op,p.candidate.empty()?"UNKNOWN":p.candidate,p.scores,p.margin,p.abstain};}
void bound(const IndividualSession& s,std::size_t extra){
    require(s.bindings.size()<=MAX_BINDINGS&&extra<=PRIVATE_LIMIT&&s.logical_bytes()<=PRIVATE_LIMIT-extra&&s.experiences.empty()&&s.belief.inspected().empty()&&!s.sequence&&!s.pending&&!s.goal.active,"bounded candidate private state/authority");
}
void state(const IndividualSession& s,std::size_t extra){
    bound(s,extra);field("owner",s.identity);number("actor_bytes",s.logical_bytes());number("prototype_bytes",extra);number("combined_private_bytes",s.logical_bytes()+extra);
    number("binding_count",s.bindings.size());number("source_refs",s.belief.inspected().size());number("experience_count",s.experiences.size());boolean("candidate_not_execution",true);
}
struct TokenFeature{std::uint32_t token;float value;};
using Sparse=std::vector<TokenFeature>;
Sparse token_feature(const std::vector<std::uint32_t>& tokens){
    require(!tokens.empty()&&tokens.size()<=64,"actual sparse token count bound");
    std::map<std::uint32_t,unsigned> counts;
    for(const auto t:tokens)++counts[t];
    double square=0;for(const auto& x:counts)square+=static_cast<double>(x.second)*x.second;
    Sparse out;out.reserve(counts.size());
    for(const auto& item:counts)out.push_back({item.first,static_cast<float>(item.second/std::sqrt(square))});
    return out;
}
class TokenPrototype{
    std::array<Sparse,3> sums_{};std::array<unsigned,3> counts_{};
public:
    bool add(const std::vector<std::uint32_t>& tokens,Op op){
        const int k=cls(op);if(k<0||counts_[0]+counts_[1]+counts_[2]>=MAX_BINDINGS)return false;
        const auto f=token_feature(tokens);auto& sum=sums_[static_cast<unsigned>(k)];
        for(const auto& x:f){
            const auto a=std::lower_bound(sum.begin(),sum.end(),x.token,[](const TokenFeature& p,std::uint32_t t){return p.token<t;});
            if(a!=sum.end()&&a->token==x.token)a->value+=x.value;else sum.insert(a,x);
        }
        ++counts_[static_cast<unsigned>(k)];return true;
    }
    Prediction classify(const std::vector<std::uint32_t>& tokens) const{
        const auto f=token_feature(tokens);double q2=0;for(const auto& x:f)q2+=static_cast<double>(x.value)*x.value;
        Prediction p;int best=-1;
        for(unsigned k=0;k<3;++k)if(counts_[k]){
            const auto& sum=sums_[k];double square=0,dot=0;
            for(const auto& x:sum)square+=static_cast<double>(x.value)*x.value;
            std::size_t i=0,j=0;
            while(i<sum.size()&&j<f.size()){
                if(sum[i].token==f[j].token){dot+=static_cast<double>(sum[i].value)*f[j].value;++i;++j;}
                else if(sum[i].token<f[j].token)++i;else ++j;
            }
            if(square>0&&q2>0){p.scores[k]=std::clamp(dot/std::sqrt(square*q2),0.0,1.0);if(best<0||p.scores[k]>p.scores[static_cast<unsigned>(best)])best=static_cast<int>(k);}
        }
        if(best<0)return p;
        const auto b=static_cast<unsigned>(best);double other=0;for(unsigned k=0;k<3;++k)if(k!=b&&counts_[k])other=std::max(other,p.scores[k]);
        p.raw_op=classes[b];p.margin=p.scores[b]-other;
        if(p.scores[b]>=.15&&p.margin>=.05){p.candidate=p.raw_op;p.abstain=false;}return p;
    }
    std::size_t bytes() const noexcept{std::size_t n=sizeof(*this);for(const auto& a:sums_)n+=a.capacity()*sizeof(TokenFeature);return n;}
    std::size_t distinct() const noexcept{std::size_t n=0;for(const auto& a:sums_)n+=a.size();return n;}
    const std::array<unsigned,3>& counts() const noexcept{return counts_;}
};
using Predictions=std::array<std::vector<Prediction>,5>;
void teach_actual(IndividualSession& s,const nc21::Sample& sample){
    require(teach(s,sample.phrase,sample.op,false)=="accepted","actual explicit teaching failed");
    Op check=Op::STATUS;require(lookup(s,sample.phrase,check)&&check==sample.op,"actual private mapping mismatch");
}
void update_row(const char* method,unsigned i,const nc21::Sample& d,const Representation* r,const IndividualSession& s,std::size_t bytes,std::uint64_t cpu,const std::array<unsigned,3>* counts_ptr=nullptr,const std::string& fingerprint={},std::size_t distinct=0){
    start("private_update");field("method",method);number("dev_order",i);field("phrase",d.phrase);field("op",op_name(d.op));
    nullable("representation_id",r?r->id:std::string{});nullable("input_sha",r?r->input_sha:std::string{});number("cpu_ns",cpu);
    if(counts_ptr)counts(*counts_ptr);
    nullable("prototype_sha",fingerprint);number("sparse_distinct_entries",distinct);state(s,bytes);end();
}
void prediction_row(unsigned method,const Held& h,const Prediction& p,double j,const IndividualSession& s,std::size_t bytes,std::uint64_t cpu,const Representation* r=nullptr,const std::string& vsha={}){
    start("prediction");field("method",methods[method]);field("id",h.id);field("phrase",h.phrase);pred(p);
    real("lexical_jaccard",j);field("overlap_group",j<.20?"low":"high");number("cpu_ns",cpu);
    nullable("representation_id",r?r->id:std::string{});nullable("input_sha",r?r->input_sha:std::string{});nullable("vector_sha",vsha);number("tokens",r?r->token_count:0);state(s,bytes);end();
}
void evaluate_method(const Input& x,const RepresentationStore& store,unsigned method,Predictions& outputs){
    auto s=create_individual("A");start_curiosity_session(s,std::string("nc25_")+methods[method]);const auto* name=methods[method];
    if(method<=1){
        for(unsigned i=0;i<x.dev.size();++i){
            const auto t=std::clock();teach_actual(s,x.dev[i]);const auto cpu=elapsed(t);
            update_row(name,i+1,x.dev[i],nullptr,s,0,cpu);
        }
        const auto samples=nc21::effective_samples(s);
        // NC21 method0/3 ignores model weights. No fitted state, no new
        // training or reuse of a prior experimental outcome.
        const nc21::Model unused{};
        for(const auto& h:x.held){
            const auto j=nc21::lexical_overlap(h.phrase,samples);const auto t=std::clock();
            const auto p=convert(nc21::classify(method==0?0:3,samples,unused,h.phrase));const auto cpu=elapsed(t);
            prediction_row(method,h,p,j,s,0,cpu);outputs[method].push_back(p);
        }
    }else if(method==2){
        TokenPrototype p;
        for(unsigned i=0;i<x.dev.size();++i){
            const auto& d=x.dev[i];const auto& r=rep(store,id('D',i+1),d.phrase);const auto t=std::clock();teach_actual(s,d);
            require(p.add(r.tokens,d.op),"actual sparse update rejected");const auto cpu=elapsed(t);
            update_row(name,i+1,d,&r,s,p.bytes(),cpu,&p.counts(),{},p.distinct());
        }
        const auto samples=nc21::effective_samples(s);
        for(const auto& h:x.held){
            const auto& r=rep(store,h.id,h.phrase);const auto j=nc21::lexical_overlap(h.phrase,samples);const auto t=std::clock();const auto q=p.classify(r.tokens);const auto cpu=elapsed(t);
            prediction_row(method,h,q,j,s,p.bytes(),cpu,&r);outputs[method].push_back(q);
        }
    }else{
        // Exactly one owned dense native prototype at a time. Z0 and Z1
        // evaluated in distinct sessions; public actual vectors read-only.
        const auto view=method==3?View::Z0:View::Z1;NativePrototype p;
        for(unsigned i=0;i<x.dev.size();++i){
            const auto& d=x.dev[i];const auto& r=rep(store,id('D',i+1),d.phrase);
            const auto before=p.fingerprint();const auto t=std::clock();teach_actual(s,d);require(p.add(r.vector(view),d.op),"actual FP32 update rejected");const auto cpu=elapsed(t);
            const auto after=p.fingerprint();require(after!=before,"actual prototype did not increment");
            start("prototype_increment");field("method",name);number("dev_order",i+1);field("before_sha",before);field("after_sha",after);counts(p.counts());field("representation_id",r.id);field("vector_sha",method==3?r.z0_sha:r.z1_sha);state(s,p.bytes());end();
            update_row(name,i+1,d,&r,s,p.bytes(),cpu,&p.counts(),after);
        }
        const auto samples=nc21::effective_samples(s);
        const auto frozen=p.fingerprint();
        for(const auto& h:x.held){
            const auto& r=rep(store,h.id,h.phrase);const auto j=nc21::lexical_overlap(h.phrase,samples);const auto t=std::clock();const auto q=p.classify(r.vector(view));const auto cpu=elapsed(t);
            require(p.fingerprint()==frozen,"held classification changed private state");
            prediction_row(method,h,q,j,s,p.bytes(),cpu,&r,method==3?r.z0_sha:r.z1_sha);outputs[method].push_back(q);
        }
    }
    require(outputs[method].size()==30,"fixed method prediction denominator");
}
struct Counts{
    unsigned n{},pos{},neg{},raw_correct{},accepted{},accepted_correct{},wrong{},neg_accept{},abstain{};
    std::array<unsigned,3> support{},raw_class{},coverage{},tp{},fp_pos{},fp_neg{},fn{},negative_support{},negative_accepted{};
};
void add(Counts& m,const Held& h,const Prediction& p){
    ++m.n;const bool accept=cls(p.candidate)>=0;const int e=cls(h.label),r=cls(p.raw_op),a=cls(p.candidate);
    m.accepted+=accept;m.abstain+=!accept;
    if(e>=0){
        const auto k=static_cast<unsigned>(e);++m.pos;++m.support[k];m.raw_correct+=r==e;m.raw_class[k]+=r==e;m.coverage[k]+=accept;
        if(a==e){++m.tp[k];++m.accepted_correct;}
        else{++m.fn[k];if(accept){++m.wrong;++m.fp_pos[static_cast<unsigned>(a)];}}
    }else{
        ++m.neg;const unsigned k=h.category=="denial"?0:h.category=="ambiguous"?1:2;++m.negative_support[k];
        if(accept){++m.negative_accepted[k];++m.neg_accept;++m.fp_neg[static_cast<unsigned>(a)];}
    }
}
double f1(unsigned tp,unsigned fp,unsigned fn){const auto d=2*tp+fp+fn;return d?static_cast<double>(2*tp)/d:0;}
double macro(const Counts& m){double x=0;for(unsigned k=0;k<3;++k)x+=f1(m.tp[k],m.fp_pos[k]+m.fp_neg[k],m.fn[k]);return x/3;}
void metrics(unsigned method,const char* group,const Counts& m){
    start("metrics");field("method",methods[method]);field("group",group);number("items",m.n);number("positive",m.pos);number("negative",m.neg);
    number("raw_top1_correct",m.raw_correct);number("accepted",m.accepted);number("accepted_correct",m.accepted_correct);number("wrong_accepted_positive",m.wrong);number("negative_accepted",m.neg_accept);number("abstain",m.abstain);
    real("candidate_coverage",m.n?static_cast<double>(m.accepted)/m.n:0);const auto covered=m.coverage[0]+m.coverage[1]+m.coverage[2];
    number("accepted_positive",covered);real("positive_coverage",m.pos?static_cast<double>(covered)/m.pos:0);real("macro_f1",macro(m));
    std::cout<<",\"per_class\":{";for(unsigned k=0;k<3;++k){if(k)std::cout<<',';quote(classes[k]);std::cout<<":{\"support\":"<<m.support[k];number("raw_correct",m.raw_class[k]);number("coverage",m.coverage[k]);number("tp",m.tp[k]);number("fp_positive",m.fp_pos[k]);number("fp_negative",m.fp_neg[k]);number("fn",m.fn[k]);real("f1",f1(m.tp[k],m.fp_pos[k]+m.fp_neg[k],m.fn[k]));std::cout<<'}';}std::cout<<'}';
    constexpr std::array<const char*,3> cats{{"denial","ambiguous","out_of_scope"}};
    std::cout<<",\"per_negative\":{";for(unsigned k=0;k<3;++k){if(k)std::cout<<',';quote(cats[k]);std::cout<<":{\"support\":"<<m.negative_support[k];number("accepted",m.negative_accepted[k]);std::cout<<'}';}std::cout<<'}';end();
}
Prediction contrast_side(const Pair& pair,const Representation& term,const Representation& query,View view,const std::string& owner,Op op){
    auto s=create_individual(owner);start_curiosity_session(s,"nc25_"+pair.id+"_"+owner+(view==View::Z0?"_Z0":"_Z1"));NativePrototype p;
    const auto before=p.fingerprint();
    const auto start_before=std::clock();const auto q0=p.classify(query.vector(view));const auto cpu_before=elapsed(start_before);
    require(q0.abstain&&q0.raw_op=="UNKNOWN","blank contrast candidate not unknown");
    start("contrast_prediction");field("id",pair.id);field("method",view==View::Z0?"P3":"P4");field("stage","before");field("phrase",pair.paraphrase);
    field("representation_id",query.id);field("vector_sha",view==View::Z0?query.z0_sha:query.z1_sha);field("prototype_sha",before);counts(p.counts());number("cpu_ns",cpu_before);pred(q0);state(s,p.bytes());end();
    const auto update=std::clock();teach_actual(s,{pair.term,op});require(p.add(term.vector(view),op),"actual contrast private update");const auto update_cpu=elapsed(update);
    const auto after=p.fingerprint();require(after!=before,"contrast actual state unchanged");
    start("contrast_update");field("id",pair.id);field("method",view==View::Z0?"P3":"P4");field("private_phrase",pair.term);field("op",op_name(op));field("representation_id",term.id);
    field("vector_sha",view==View::Z0?term.z0_sha:term.z1_sha);field("before_sha",before);field("after_sha",after);counts(p.counts());number("cpu_ns",update_cpu);state(s,p.bytes());end();
    const auto st=std::clock();const auto q=p.classify(query.vector(view));const auto cpu=elapsed(st);
    require(p.fingerprint()==after,"contrast classification mutated prototype");
    start("contrast_prediction");field("id",pair.id);field("method",view==View::Z0?"P3":"P4");field("stage","after");field("phrase",pair.paraphrase);
    field("representation_id",query.id);field("vector_sha",view==View::Z0?query.z0_sha:query.z1_sha);field("prototype_sha",after);counts(p.counts());number("cpu_ns",cpu);pred(q);state(s,p.bytes());end();
    return q;
}
void contrasts(const Input& x,const RepresentationStore& s){
    for(const auto& p:x.pairs){
        const auto& term=rep(s,p.id+"-T",p.term);const auto& q=rep(s,p.id+"-Q",p.paraphrase);
        for(const auto view:{View::Z0,View::Z1}){
            // Separate sessions; one true read-only representation reused.
            const auto a=contrast_side(p,term,q,view,"A",p.a),b=contrast_side(p,term,q,view,"B",p.b);
            start("contrast_truth");field("id",p.id);field("method",view==View::Z0?"P3":"P4");field("private_phrase_external",p.term);field("paraphrase",p.paraphrase);
            field("expected_a",op_name(p.a));field("expected_b",op_name(p.b));field("raw_a",a.raw_op);field("raw_b",b.raw_op);field("candidate_a",a.candidate);field("candidate_b",b.candidate);
            boolean("raw_both_correct",a.raw_op==op_name(p.a)&&b.raw_op==op_name(p.b));boolean("both_correct",a.candidate==op_name(p.a)&&b.candidate==op_name(p.b));
            boolean("accepted_own_a",a.candidate==op_name(p.a));boolean("accepted_own_b",b.candidate==op_name(p.b));boolean("accepted_other_label_a",a.candidate==op_name(p.b));boolean("accepted_other_label_b",b.candidate==op_name(p.a));
            boolean("candidates_differ",a.candidate!=b.candidate);boolean("abstain_a",a.abstain);boolean("abstain_b",b.abstain);boolean("shared_representation_reused",true);end();
        }
    }
}
}
int main(int argc,char** argv){
    if(argc!=6)return 2;
    try{
        std::cout<<std::setprecision(17);const auto x=inputs(argv[1],argv[2],argv[3]);const auto store=RepresentationStore::load(argv[5],argv[4]);
        require(store.size()==54,"complete actual formal extraction required");
        for(unsigned i=0;i<x.dev.size();++i)(void)rep(store,id('D',i+1),x.dev[i].phrase);
        for(const auto& h:x.held)(void)rep(store,h.id,h.phrase);
        for(const auto& p:x.pairs){(void)rep(store,p.id+"-T",p.term);(void)rep(store,p.id+"-Q",p.paraphrase);}
        start("representation_custody");number("records",store.size());number("vector_payload_bytes",store.size()*DIM*8);field("model_sha",MODEL_SHA);boolean("label_free_extraction",true);boolean("reextract",false);end();
        Predictions all;
        for(unsigned m=0;m<methods.size();++m)evaluate_method(x,store,m,all);
        // All 150 prospective scores already committed before ANY held truth.
        std::array<std::array<Counts,3>,5> tally{};
        for(unsigned i=0;i<x.held.size();++i){
            const auto& h=x.held[i];const auto j=nc21::lexical_overlap(h.phrase,x.dev);
            start("item_truth");field("id",h.id);field("label_external",h.label);field("category",h.category);real("lexical_jaccard",j);end();
            for(unsigned m=0;m<methods.size();++m){add(tally[m][0],h,all[m][i]);add(tally[m][j<.20?1:2],h,all[m][i]);}
        }
        for(unsigned m=0;m<methods.size();++m){metrics(m,"all",tally[m][0]);metrics(m,"low",tally[m][1]);metrics(m,"high",tally[m][2]);}
        contrasts(x,store);
        const auto& p4=tally[4][0];const auto best=std::max(macro(tally[1][0]),macro(tally[2][0]));
        const bool correct=p4.accepted_correct>=12,improvement=macro(p4)>=best+.10,context=macro(p4)>macro(tally[3][0]),denial=p4.negative_accepted[0]==0,negative=p4.neg_accept<=1;
        start("research_gate");number("held",30);number("positive",18);number("negative",12);real("best_p1_p2_macro_f1",best);real("p4_macro_f1",macro(p4));real("p4_minus_p3_macro_f1",macro(p4)-macro(tally[3][0]));real("p4_minus_best_baseline",macro(p4)-best);
        number("p4_accepted_correct",p4.accepted_correct);number("p4_denial_accepted",p4.negative_accepted[0]);number("p4_negative_accepted",p4.neg_accept);
        boolean("correct_at_least_12",correct);boolean("macro_improvement",improvement);boolean("exceeds_p3",context);boolean("zero_denial_accepted",denial);boolean("negative_at_most_one",negative);boolean("numerical_pass",correct&&improvement&&context&&denial&&negative);
        boolean("engineering_acceptance_separate",true);boolean("no_runtime_promotion",true);end();
        start("summary");number("held_predictions",150);number("held_truth",30);number("contrast_pairs",6);number("contrast_predictions",48);number("contrast_updates",24);number("actual_extractions_here",0);number("native_prototype_bytes",NativePrototype::bytes());boolean("candidate_not_execution",true);boolean("held_update",false);end();
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
