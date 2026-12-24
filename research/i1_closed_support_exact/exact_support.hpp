#pragma once
// Research-only certificate for a declared integer observation domain.
// Not a replacement for the real-valued Studio / AxialInverse API.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <numeric>
#include <optional>

namespace cse01 {
class ExactSupport {
public:
    using I=std::int64_t;
    struct Rational { I num,den; }; // canonical; exact, never rounded to double
    struct Range { Rational low,high; };
    enum class Result {Accepted,ConfirmedIncompatible,NumericUnknown};
    static constexpr int max_reads=3,max_lines=10,max_pairs=45;
private:
    struct Line { I a,b,c; }; // a*u+b*v <= c
    struct Vertex { I u,v,d; }; // denominator strictly positive
    std::array<Line,max_lines> lines{{{-1,0,-25},{1,0,100},{180,-1,0},{-310,1,0}}};
    int used=4,read_count=0;
    static constexpr std::array<I,9> pool{200,225,240,250,260,275,290,305,317};
    static bool integer(double x,double lo,double hi){
        return std::isfinite(x)&&x>=lo&&x<=hi&&std::trunc(x)==x;
    }
    static Rational ratio(I n,I d){ // internal bounds guarantee d>0
        const I g=std::gcd(n,d);return {n/g,d/g};
    }
    // Internal operands only: the largest cross-product is below 2.42e11.
    static bool less(Rational a,Rational b){return a.num*b.den<b.num*a.den;}
    template<class F> void vertices(F f)const{
        for(int i=0;i<used;++i)for(int j=i+1;j<used;++j){
            const auto x=lines[i],y=lines[j];
            I d=x.a*y.b-y.a*x.b;
            if(d==0)continue;
            I u=x.c*y.b-y.c*x.b,v=x.a*y.c-y.a*x.c;
            if(d<0){d=-d;u=-u;v=-v;}
            bool ok=true;
            for(int k=0;k<used;++k){const auto l=lines[k];if(l.a*u+l.b*v>l.c*d){ok=false;break;}}
            // Bounded prior implies u>=25*d>0. Only feasible vertices
            // enter downstream fractions; no empty/interior-area assumption.
            if(ok)f(Vertex{u,v,d});
        }
    }
    template<class F> std::optional<Range> extrema(F value) const {
        std::optional<Range> out;
        vertices([&](Vertex p){
            auto r=value(p);
            if(!out){out=Range{r,r};return;}
            if(less(r,out->low))out->low=r;
            if(less(out->high,r))out->high=r;
        });
        return out;
    }
public:
    int accepted() const noexcept {return read_count;}
    // Inputs must have externally established integer-scale meaning. This
    // syntax/domain gate prevents silent casts; it is not source authorization.
    Result observe(double load,double reading,double error){
        if(read_count>=max_reads || !integer(load,1,317) || !integer(reading,-50,13750) ||
           !(error==10.||error==50.))return Result::NumericUnknown;
        const I l=static_cast<I>(load),y=static_cast<I>(reading),e=static_cast<I>(error);
        if(std::find(pool.begin(),pool.end(),l)==pool.end())return Result::NumericUnknown;
        const I lo=y-e,hi=y+e;
        if(hi<0)return Result::ConfirmedIncompatible; // observed interval is strictly negative
        auto next=*this;
        const int add=lo>0?2:1;
        if(next.used+add>max_lines)return Result::NumericUnknown;
        next.lines[next.used++]={l,-1,hi};
        if(lo>0)next.lines[next.used++]={-l,1,-lo};
        bool possible=false;
        next.vertices([&](Vertex){possible=true;});
        if(!possible)return Result::ConfirmedIncompatible;
        ++next.read_count;*this=next;return Result::Accepted;
    }
    std::optional<Range> latentU()const{return extrema([](Vertex p){return ratio(p.u,p.d);});}
    std::optional<Range> latentV()const{return extrema([](Vertex p){return ratio(p.v,p.d);});}
    std::optional<Range> yieldMPa()const{return extrema([](Vertex p){return ratio(p.v,p.u);});}
    std::optional<Range> hardeningGPa()const{return extrema([](Vertex p){return ratio(1000*p.d,p.u);});}
    std::optional<Range> predictUm(double load)const{
        if(!integer(load,1,317))return std::nullopt;
        const I l=static_cast<I>(load);
        return extrema([=](Vertex p){return ratio(std::max<I>(0,l*p.u-p.v),p.d);});
    }
};
} // namespace cse01
