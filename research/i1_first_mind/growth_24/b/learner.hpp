#pragma once
#include <array>
#include <cstdint>
#include <initializer_list>
#include <stdexcept>

namespace gnle22b {
// Owner's paid ambiguous Forward outcomes only. A single shared residual (B3)
// and a predeclared two-code alternative (B4) in 19 canonical bytes. No seeds,
// maps, generator, identifiers, external labels, or hypothetical outcomes.
struct Fraction {int numerator=0,denominator=0;};
class Predictor {
    struct Bucket{std::uint16_t count=0,a=0,b=0;};
    std::array<Bucket,3> data_{}; // shared, no unresolved ray gate, unresolved ray gate
    static void need(bool b,const char*c){if(!b)throw std::runtime_error(c);}
    static bool valid(const Bucket& z){
        return z.count<=128&&z.a<=z.b&&z.b>=z.count&&z.b<=25*z.count;
    }
    void check()const{
        for(const auto& z:data_)need(valid(z),"invalid own residual bucket");
        need(data_[0].count==data_[1].count+data_[2].count&&
             data_[0].a==data_[1].a+data_[2].a&&data_[0].b==data_[1].b+data_[2].b,
             "residual class/shared totals disagree");
    }
    static Fraction from(const Bucket& z,int lower,int upper){
        need(lower>=0&&lower<=upper&&upper<=25,"invalid public forecast interval");
        return {lower*(int(z.b)+2)+(upper-lower)*(int(z.a)+1),int(z.b)+2};
    }
public:
    static constexpr unsigned WireSize=19;
    static constexpr unsigned MinClassSamples=2;
    using Bytes=std::array<std::uint8_t,WireSize>;
    int count()const{return data_[0].count;}
    int a()const{return data_[0].a;}
    int b()const{return data_[0].b;}
    int class_count(bool unknown_blockers)const{return data_[unknown_blockers?2:1].count;}
    Fraction predict(int lower,int upper)const{return from(data_[0],lower,upper);}
    Fraction conditional(int lower,int upper,bool unknown_blockers)const{
        const auto& z=data_[unknown_blockers?2:1];
        return from(z.count>=MinClassSamples?z:data_[0],lower,upper);
    }
    Fraction predict(int lower,int upper,bool use_conditional,bool unknown_blockers)const{
        return use_conditional?conditional(lower,upper,unknown_blockers):predict(lower,upper);
    }
    // Caller must supply a valid immutable *pre* bound AND witnessed actual
    // paid moving Forward outcome, all same owner/world. No-op exact interval
    // contributes no evidence about the ambiguous residual probability.
    void observe(int lower,int upper,int actual,bool unknown_blockers){
        need(lower>=0&&lower<=actual&&actual<=upper&&upper<=25,"actual gain outside frozen public bound");
        if(upper==lower)return;
        need(data_[0].count<128,"own sample horizon");
        for(unsigned i:{0u,unknown_blockers?2u:1u}){
            auto& z=data_[i];++z.count;z.a+=actual-lower;z.b+=upper-lower;
        }
        check();
    }
    Bytes save()const{
        check();Bytes out{};out[0]=1;
        unsigned j=1;
        for(const auto& z:data_)for(auto v:{z.count,z.a,z.b}){
            out[j++]=std::uint8_t(v&255);out[j++]=std::uint8_t(v>>8);
        }
        return out;
    }
    static Predictor restore(const Bytes& bytes){
        need(bytes[0]==1,"unrecognized own predictor version");
        Predictor p;unsigned i=1;
        auto get=[&](){auto n=std::uint16_t(unsigned(bytes[i])|(unsigned(bytes[i+1])<<8));i+=2;return n;};
        for(auto& z:p.data_){z.count=get();z.a=get();z.b=get();}
        p.check();need(p.save()==bytes,"noncanonical predictor");
        return p;
    }
};
static_assert(Predictor::WireSize*2<=48,"frozen scout and full private learner budget");
static_assert(sizeof(Predictor)*2<=48,"in-memory learner budget");
} // namespace gnle22b
