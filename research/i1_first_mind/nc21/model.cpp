#include "model.hpp"
#include <openssl/sha.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <set>
#include <stdexcept>
#include <string_view>
#include <tuple>
#include <utility>

namespace nc21 {
namespace {
constexpr std::size_t weight_count=DIM*CLASSES;
constexpr std::array<fm17::Op,CLASSES> classes{{fm17::Op::STATUS,fm17::Op::RECALL,fm17::Op::EXPLAIN}};
constexpr unsigned training_steps=160;
constexpr double lr=0.5,penalty=0.005;
static_assert(sizeof(float)==4&&std::numeric_limits<float>::is_iec559,"requires binary32 parameters");
static_assert(PARAMETERS==weight_count+CLASSES&&sizeof(Model)==6156&&sizeof(Model)<=8192,"bounded model layout");
int class_index(fm17::Op op) noexcept {
    for(std::size_t i=0;i<classes.size();++i)if(classes[i]==op)return static_cast<int>(i);
    return -1;
}
bool whitespace(std::uint32_t cp) noexcept {
    return (cp>=0x09&&cp<=0x0d)||cp==0x20||cp==0x00a0||cp==0x1680||
           (cp>=0x2000&&cp<=0x200a)||cp==0x2028||cp==0x2029||cp==0x202f||
           cp==0x205f||cp==0x3000;
}
bool punctuation(std::uint32_t cp) noexcept {
    // Fixed basic ASCII punctuation and common Chinese typographical
    // marks. No word/keyword, class, teacher ID, or source-specific rule.
    return (cp>=0x21&&cp<=0x2f)||(cp>=0x3a&&cp<=0x40)||
           (cp>=0x5b&&cp<=0x60)||(cp>=0x7b&&cp<=0x7e)||
           (cp>=0x2010&&cp<=0x201f)||cp==0x2022||cp==0x2026||
           cp==0x3001||cp==0x3002||(cp>=0x3008&&cp<=0x3011)||
           (cp>=0x3014&&cp<=0x301f)||(cp>=0xff01&&cp<=0xff0f)||
           (cp>=0xff1a&&cp<=0xff20)||(cp>=0xff3b&&cp<=0xff40)||
           (cp>=0xff5b&&cp<=0xff65);
}
bool scalar_sequence(std::string_view text,std::vector<std::uint32_t>& scalars) {
    if(text.size()>256)return false;
    for(std::size_t i=0;i<text.size();) {
        const auto first=static_cast<unsigned char>(text[i++]);std::uint32_t cp=first,min=0;
        unsigned n=0;
        if(first<0x80){}
        else if(first>=0xc2&&first<=0xdf){cp=first&31;n=1;min=0x80;}
        else if(first>=0xe0&&first<=0xef){cp=first&15;n=2;min=0x800;}
        else if(first>=0xf0&&first<=0xf4){cp=first&7;n=3;min=0x10000;}
        else return false;
        if(n>text.size()-i)return false;
        for(unsigned j=0;j<n;++j) {
            const auto next=static_cast<unsigned char>(text[i++]);
            if((next&0xc0)!=0x80)return false;
            cp=(cp<<6)|(next&63);
        }
        if(cp<min||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff))return false;
        if(whitespace(cp)||punctuation(cp))continue;
        if(cp<32||(cp>=127&&cp<=159))return false;
        scalars.push_back(cp);
    }
    return true;
}
void utf8_append(std::string& result,std::uint32_t cp) {
    if(cp<=0x7f)result+=static_cast<char>(cp);
    else if(cp<=0x7ff) {
        result+=static_cast<char>(0xc0|(cp>>6));result+=static_cast<char>(0x80|(cp&63));
    }else if(cp<=0xffff) {
        result+=static_cast<char>(0xe0|(cp>>12));result+=static_cast<char>(0x80|((cp>>6)&63));
        result+=static_cast<char>(0x80|(cp&63));
    }else {
        result+=static_cast<char>(0xf0|(cp>>18));result+=static_cast<char>(0x80|((cp>>12)&63));
        result+=static_cast<char>(0x80|((cp>>6)&63));result+=static_cast<char>(0x80|(cp&63));
    }
}
std::uint32_t fnv(unsigned tag,std::uint32_t a,std::uint32_t b) noexcept {
    // FNV-1a 32-bit; feed tag, then LE four-byte scalar(s).
    std::uint32_t h=UINT32_C(2166136261);
    const auto byte=[&](unsigned v){h^=static_cast<std::uint32_t>(v&255u);h*=UINT32_C(16777619);};
    byte(tag);
    for(unsigned j=0;j<4;++j)byte(a>>(8*j));
    if(tag==2)for(unsigned j=0;j<4;++j)byte(b>>(8*j));
    return h;
}
Feature features(const std::vector<std::uint32_t>& scalars) {
    Feature f;
    if(scalars.empty())return f;
    std::set<std::tuple<unsigned,std::uint32_t,std::uint32_t>> unique;
    const auto add=[&](unsigned tag,std::uint32_t a,std::uint32_t b) {
        ++f.unigram_bigram_tokens;unique.emplace(tag,a,b);
        f.x[fnv(tag,a,b)%DIM]+=1.0f;
    };
    for(std::size_t i=0;i<scalars.size();++i) {
        add(1,scalars[i],0);
        if(i+1<scalars.size())add(2,scalars[i],scalars[i+1]);
    }
    f.distinct=static_cast<unsigned>(unique.size());double square=0;
    for(float x:f.x)if(x>0){++f.nonzero;square+=static_cast<double>(x)*x;}
    f.collisions=f.distinct-f.nonzero;
    const auto norm=std::sqrt(square);
    if(norm>0)for(auto& x:f.x)x=static_cast<float>(x/norm);
    return f;
}
struct EncodedSample {Feature feature;std::size_t label;};
std::vector<EncodedSample> checked_samples(const std::vector<Sample>& samples) {
    if(samples.size()>fm17::MAX_BINDINGS)throw std::invalid_argument("sample count exceeds private binding limit");
    std::set<std::string> exact,normalized;std::vector<EncodedSample> out;out.reserve(samples.size());
    for(const auto& s:samples) {
        const int k=class_index(s.op);
        const auto text=canonical(s.phrase);
        if(k<0||text.empty()||!exact.insert(s.phrase).second||!normalized.insert(text).second)
            throw std::invalid_argument("invalid passive sample or duplicate exact/canonical expression");
        auto f=encode(s.phrase);
        if(!f.nonzero)throw std::invalid_argument("sample has zero feature support");
        out.push_back({std::move(f),static_cast<std::size_t>(k)});
    }
    return out;
}
double cosine(const Feature& a,const Feature& b) {
    double dot=0;
    for(std::size_t j=0;j<DIM;++j)dot+=static_cast<double>(a.x[j])*b.x[j];
    // Both inputs are L2-normalized binary32 (roundoff may exceed 1).
    return std::clamp(dot,0.0,1.0);
}
std::array<double,CLASSES> logits(const Model& m,const Feature& f) {
    std::array<double,CLASSES> out{};
    for(std::size_t k=0;k<CLASSES;++k) {
        out[k]=m.w[weight_count+k];
        for(std::size_t j=0;j<DIM;++j)out[k]+=static_cast<double>(m.w[k*DIM+j])*f.x[j];
    }
    return out;
}
std::array<double,CLASSES> softmax(const std::array<double,CLASSES>& z) {
    const auto top=*std::max_element(z.begin(),z.end());
    std::array<double,CLASSES> p{};double total=0;
    for(std::size_t k=0;k<CLASSES;++k){p[k]=std::exp(z[k]-top);total+=p[k];}
    if(!(total>0)||!std::isfinite(total))throw std::runtime_error("nonfinite softmax normalization");
    for(auto& v:p)v/=total;
    return p;
}
double objective(const Model& m,const std::vector<EncodedSample>& samples) {
    if(samples.empty())return 0;
    double loss=0;
    for(const auto& s:samples) {
        const auto z=logits(m,s.feature);const auto top=*std::max_element(z.begin(),z.end());
        double total=0;for(const auto v:z)total+=std::exp(v-top);
        loss+=std::log(total)+top-z[s.label];
    }
    loss/=static_cast<double>(samples.size());
    double square=0;
    for(std::size_t j=0;j<weight_count;++j)square+=static_cast<double>(m.w[j])*m.w[j];
    return loss+penalty*square;
}
std::string weight_sha(const Model& m) {
    // Canonical binary32 little-endian bytes of the actual model, not
    // text formatting, an expected answer, pointer or object padding.
    std::array<unsigned char,PARAMETERS*4> bytes{};
    for(std::size_t i=0;i<PARAMETERS;++i) {
        std::uint32_t bits=0;std::memcpy(&bits,&m.w[i],sizeof(bits));
        for(unsigned j=0;j<4;++j)bytes[4*i+j]=static_cast<unsigned char>((bits>>(8*j))&255u);
    }
    std::array<unsigned char,SHA256_DIGEST_LENGTH> hash{};
    if(!SHA256(bytes.data(),bytes.size(),hash.data()))throw std::runtime_error("weight SHA256 failed");
    constexpr char hex[]="0123456789abcdef";std::string out;out.reserve(64);
    for(auto b:hash){out+=hex[b>>4];out+=hex[b&15];}
    return out;
}
std::size_t best_class(const std::array<double,CLASSES>& scores) {
    std::size_t best=0;
    for(std::size_t k=1;k<CLASSES;++k)if(scores[k]>scores[best])best=k;
    return best;
}
double score_margin(const std::array<double,CLASSES>& scores,std::size_t best) {
    double second=-std::numeric_limits<double>::infinity();
    for(std::size_t k=0;k<CLASSES;++k)if(k!=best)second=std::max(second,scores[k]);
    return scores[best]-second;
}
}
std::string canonical(const std::string& phrase) {
    std::vector<std::uint32_t> scalars;
    if(!scalar_sequence(phrase,scalars))return {};
    std::string result;result.reserve(phrase.size());
    for(auto cp:scalars)utf8_append(result,cp);
    return result;
}
Feature encode(const std::string& phrase) {
    std::vector<std::uint32_t> scalars;
    if(!scalar_sequence(phrase,scalars))return {};
    return features(scalars);
}
std::vector<Sample> effective_samples(const fm17::IndividualSession& individual) {
    if(!fm17::valid_identity(individual.identity)||individual.pending||
       individual.bindings.size()>fm17::MAX_BINDINGS||
       individual.logical_bytes()>fm17::PRIVATE_LIMIT-sizeof(Model))
        throw std::runtime_error("individual/model private state bound or identity invalid");
    std::vector<Sample> out;
    for(const auto& b:individual.bindings) {
        // No confirmed world/action histories, prior labels, private
        // autobiographic logs, future teacher hints or nonpassive classes.
        if(class_index(b.op)<0||canonical(b.phrase).empty())continue;
        out.push_back({b.phrase,b.op});
    }
    // Duplicate canonical inputs are not independent training evidence.
    // Fail this candidate model closed; the native exact binding remains.
    (void)checked_samples(out);
    return out;
}
Fit train(const std::vector<Sample>& samples) {
    const auto data=checked_samples(samples);Fit out{};
    out.before_sha=weight_sha(out.model);out.initial_loss=objective(out.model,data);
    if(!data.empty()) {
        for(unsigned step=0;step<training_steps;++step) {
            std::array<double,PARAMETERS> gradient{};
            for(const auto& s:data) {
                const auto p=softmax(logits(out.model,s.feature));
                for(std::size_t k=0;k<CLASSES;++k) {
                    const double error=p[k]-(k==s.label?1.0:0.0);
                    for(std::size_t j=0;j<DIM;++j)gradient[k*DIM+j]+=error*s.feature.x[j];
                    gradient[weight_count+k]+=error;
                }
            }
            // Full-batch mean CE + 0.005 * sum(W^2); biases exempt.
            // Deterministic double accumulation, actual binary32 updates.
            for(std::size_t j=0;j<PARAMETERS;++j) {
                const double g=gradient[j]/static_cast<double>(data.size())+
                    (j<weight_count?2.0*penalty*out.model.w[j]:0.0);
                out.model.w[j]=static_cast<float>(static_cast<double>(out.model.w[j])-lr*g);
                if(!std::isfinite(out.model.w[j]))throw std::runtime_error("nonfinite model update");
            }
            ++out.updates;
        }
    }
    out.final_loss=objective(out.model,data);out.after_sha=weight_sha(out.model);
    for(const auto w:out.model.w)out.nonzero_weights+=w!=0.0f;
    return out;
}
Prediction classify(unsigned method,const std::vector<Sample>& samples,const Model& model,const std::string& phrase) {
    if(method>4)throw std::invalid_argument("unknown model method");
    Prediction out{};const auto query=encode(phrase);
    if(!query.nonzero||samples.empty())return out;
    const auto data=checked_samples(samples);
    std::array<double,CLASSES> nearest{};
    for(const auto& s:data)nearest[s.label]=std::max(nearest[s.label],cosine(query,s.feature));
    out.overlap=*std::max_element(nearest.begin(),nearest.end()); // nearest hashed feature cosine
    if(method==0) {
        for(const auto& s:samples)if(s.phrase==phrase) {
            const auto label=static_cast<std::size_t>(class_index(s.op));
            out.scores[label]=1;out.margin=1;out.raw_op=fm17::op_name(s.op);
            out.candidate=out.raw_op;out.abstain=false;return out;
        }
        return out;
    }
    if(method==1) {
        for(const auto& s:data)out.scores[s.label]+=1.0/static_cast<double>(data.size());
    }else if(method==2)out.scores=nearest;
    else if(method==3) {
        std::array<std::array<double,DIM>,CLASSES> center{};
        for(const auto& s:data)for(std::size_t j=0;j<DIM;++j)center[s.label][j]+=s.feature.x[j];
        for(std::size_t k=0;k<CLASSES;++k) {
            double dot=0,square=0;
            for(std::size_t j=0;j<DIM;++j){dot+=center[k][j]*query.x[j];square+=center[k][j]*center[k][j];}
            if(square>0)out.scores[k]=std::clamp(dot/std::sqrt(square),0.0,1.0);
        }
    }else {
        for(const auto w:model.w)if(!std::isfinite(w))throw std::invalid_argument("nonfinite model weights");
        out.scores=softmax(logits(model,query));
    }
    const auto best=best_class(out.scores);out.raw_op=fm17::op_name(classes[best]);
    out.margin=score_margin(out.scores,best);
    const bool accept=method==1||
        ((method==2||method==3)&&out.scores[best]>=0.15&&out.margin>=0.05)||
        (method==4&&out.scores[best]>=0.50&&out.margin>=0.10&&out.overlap>=0.15);
    if(accept){out.candidate=out.raw_op;out.abstain=false;}
    return out;
}
double lexical_overlap(const std::string& phrase,const std::vector<Sample>& samples) {
    std::vector<std::uint32_t> scalars;
    if(!scalar_sequence(phrase,scalars)||scalars.empty())return 0;
    const std::set<std::uint32_t> query(scalars.begin(),scalars.end());double best=0;
    for(const auto& sample:samples) {
        std::vector<std::uint32_t> chars;
        if(!scalar_sequence(sample.phrase,chars)||chars.empty())continue;
        const std::set<std::uint32_t> own(chars.begin(),chars.end());
        std::size_t common=0;for(auto cp:query)common+=own.count(cp);
        const auto denom=query.size()+own.size()-common;
        if(denom)best=std::max(best,static_cast<double>(common)/static_cast<double>(denom));
    }
    return best;
}
} // namespace nc21
