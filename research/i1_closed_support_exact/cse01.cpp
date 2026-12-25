// Pure fixed-domain candidate only; CS01 original native is not rerun.
#include "exact_support.hpp"
#include <iostream>
#include <stdexcept>

using M=cse01::ExactSupport;
using R=M::Rational;
using B=M::Range;
using S=M::Result;
using View=std::array<B,9>;
constexpr std::array<double,5> queries{235,260,275,290,317};
constexpr std::array<R,9> frac{{{100,3},{24200,3},{242,1},{30,1},{0,1},{600,1},{1100,1},{1600,1},{2500,1}}};
constexpr std::array<R,9> binary{{{50,1},{12500,1},{250,1},{20,1},{0,1},{500,1},{1250,1},{2000,1},{3350,1}}};
static_assert(5*317+9*275==14*290);
static_assert(5*2500+9*1100==14*1600);
static_assert(5*3350+9*1250==14*2000);
static_assert(2LL*317*13800==8749200);
static_assert(2LL*8749200*634<12000000000LL);
static_assert(8749200LL*27600<242000000000LL);

int attempts=0,accepted=0,incompatible=0,unknown=0;
void need(bool v,const char* why){if(!v)throw std::runtime_error(why);}
bool eq(R a,R b){return a.num==b.num&&a.den==b.den;}
bool eq(B a,B b){return eq(a.low,b.low)&&eq(a.high,b.high);}
bool eq(const View& a,const View& b){for(std::size_t i=0;i<9;++i)if(!eq(a[i],b[i]))return false;return true;}
B certain(const std::optional<B>& r){need(bool(r),"unavailable supported query");return *r;}
View get(const M& m){View out{};out[0]=certain(m.latentU());out[1]=certain(m.latentV());out[2]=certain(m.yieldMPa());out[3]=certain(m.hardeningGPa());for(std::size_t i=0;i<5;++i)out[4+i]=certain(m.predictUm(queries[i]));return out;}
void print(R a){std::cout<<a.num<<'/'<<a.den;}
void print(B b){print(b.low);std::cout<<':';print(b.high);}
void print(const View& v){for(auto a:v){std::cout<<'\t';print(a);}}
const char* name(S s){switch(s){case S::Accepted:return "Accepted";case S::ConfirmedIncompatible:return "ConfirmedIncompatible";case S::NumericUnknown:return "NumericUnknown";}throw std::runtime_error("status");}
void observe(M& m,const char* seq,double load,double reading,double error,S expected){
    const auto before=get(m);int count=m.accepted();++attempts;
    const auto status=m.observe(load,reading,error);
    if(status==S::Accepted)++accepted;else if(status==S::ConfirmedIncompatible)++incompatible;else ++unknown;
    const auto after=get(m);bool same=eq(before,after)&&count==m.accepted();
    std::cout<<"OBS\t"<<seq<<'\t'<<load<<'\t'<<reading<<'\t'<<error<<'\t'<<name(status)<<'\t'<<m.accepted()<<'\t'<<same;
    print(before);print(after);std::cout<<std::endl;
    need(status==expected,"status mismatch");
    if(status==S::Accepted)need(m.accepted()==count+1,"accepted count");else need(same,"failed attempt changed support");
}
void point(const M& m,const char* seq,const std::array<R,9>& target){
    const auto r=get(m);for(std::size_t i=0;i<9;++i)need(eq(r[i].low,target[i])&&eq(r[i].high,target[i]),"exact point mismatch");
    std::cout<<"POINT\t"<<seq;print(r);std::cout<<std::endl;
}
int main() try {
    std::cout<<"ORDER\tu\tv\tY_MPa\tH_GPa\tr235\tr260\tr275\tr290\tr317\n";
    std::cout<<"OBS_FIELDS\tseq\tload\treading\terror\tstatus\tacceptedCount\texactSameViewAndCount\tbefore9\tafter9\n";
    M a,b,p,n,g,e50;
    observe(a,"F-A",317,2510,10,S::Accepted);observe(a,"F-A",275,1110,10,S::Accepted);observe(a,"F-A",290,1590,10,S::Accepted);point(a,"F-A",frac);
    observe(b,"F-B",317,2510,10,S::Accepted);observe(b,"F-B",290,1590,10,S::Accepted);observe(b,"F-B",275,1110,10,S::Accepted);point(b,"F-B",frac);
    need(eq(get(a),get(b)),"order equality");std::cout<<"ORDER_EQUAL\tF-A/F-B\t1\n";
    observe(p,"P",317,3360,10,S::Accepted);observe(p,"P",275,1260,10,S::Accepted);observe(p,"P",290,1990,10,S::Accepted);point(p,"P",binary);
    observe(n,"N",317,2510,10,S::Accepted);observe(n,"N",275,1110,10,S::Accepted);observe(n,"N",290,1589,10,S::ConfirmedIncompatible);
    observe(g,"GQ",317,3425,10,S::Accepted);
    auto r200=certain(g.predictUm(200)),r317=certain(g.predictUm(317));
    need(eq(r200,{{0,1},{68700,137}})&&eq(r317,{{3415,1},{3435,1}}),"nondegenerate rational bound");
    std::cout<<"GQ_RANGE\t200\t";print(r200);std::cout<<"\t317\t";print(r317);std::cout<<std::endl;
    observe(e50,"E50",317,2550,50,S::Accepted);observe(e50,"E50",275,1150,50,S::Accepted);observe(e50,"E50",290,1550,50,S::Accepted);point(e50,"E50",frac);
    observe(a,"fourth",250,267,10,S::NumericUnknown);
    M fractional,outside,negative;
    observe(fractional,"fractional",317,2510.5,10,S::NumericUnknown);
    observe(outside,"out_of_domain",317,13751,10,S::NumericUnknown);
    observe(negative,"negative_hi",317,-50,10,S::ConfirmedIncompatible);
    const auto before=get(fractional);need(!fractional.predictUm(200.5)&&eq(before,get(fractional))&&fractional.accepted()==0,"fractional query gate");
    std::cout<<"QUERY\tfractional_200.5\tNumericUnknown\tunchanged=1\n";
    need(attempts==20&&accepted==15&&incompatible==2&&unknown==3,"denominator");
    std::cout<<"SUMMARY\tobs_attempts="<<attempts<<"\taccepted="<<accepted<<"\tincompatible="<<incompatible<<"\tunknown="<<unknown
             <<"\tstate_bytes="<<sizeof(M)<<"\tmax_lines="<<M::max_lines<<"\tmax_pairs="<<M::max_pairs<<"\tpass=1\n";
    return 0;
} catch(const std::exception& e){
    std::cerr<<"FAIL\t"<<e.what()<<"\tattempted="<<attempts<<"\taccepted="<<accepted<<"\tincompatible="<<incompatible<<"\tunknown="<<unknown<<'\n';return 2;
}
