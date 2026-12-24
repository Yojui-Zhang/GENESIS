// Standalone pure native support-set check; no DB, physics solver or IPC.
#include "axial_inverse.hpp"
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>

using sandbox::AxialInverse;
using Range=AxialInverse::Range;
using View=std::array<Range,7>;
constexpr std::array<double,5> loads{235,260,275,290,317};
constexpr double diagnostic=1e-6;
// Independent integer identities for the exact closed-interval proof.
static_assert(5*317+9*275==14*290);
static_assert(5*2500+9*1100==14*1600);
static_assert(5*3350+9*1250==14*2000);
static_assert(14*1599<5*2500+9*1100);

struct Obs {double load,reading;};
using Sequence=std::array<Obs,3>;
struct Case {
    const char* name;Sequence obs;bool compatible;
    std::array<double,7> oracle;
};
constexpr std::array<double,7> frac{242,30,0,600,1100,1600,2500};
constexpr std::array<double,7> binary{250,20,0,500,1250,2000,3350};
constexpr Case cases[]{
    {"F-A",{{{317,2510},{275,1110},{290,1590}}},true,frac},
    {"F-B",{{{317,2510},{290,1590},{275,1110}}},true,frac},
    {"P",{{{317,3360},{275,1260},{290,1990}}},true,binary},
    {"N",{{{317,2510},{275,1110},{290,1589}}},false,frac},
};
View get(const AxialInverse& m){
    View r{};r[0]=m.yieldMPa();r[1]=m.hardeningGPa();
    for(std::size_t i=0;i<loads.size();++i)r[i+2]=m.predictUm(loads[i]);
    return r;
}
bool equal(const View& a,const View& b){
    for(std::size_t i=0;i<a.size();++i)if(a[i].low!=b[i].low||a[i].high!=b[i].high)return false;
    return true;
}
void print(const View& a){for(auto x:a)std::cout<<'\t'<<x.low<<':'<<x.high;}
double pointError(const View& a,const std::array<double,7>& expected){
    double err=0;
    for(std::size_t i=0;i<a.size();++i){
        if(!std::isfinite(a[i].low)||!std::isfinite(a[i].high)||a[i].low>a[i].high)
            return INFINITY;
        err=std::max({err,std::abs(a[i].low-expected[i]),std::abs(a[i].high-expected[i])});
    }
    return err;
}
struct Result {View final{};int accepted=0,attempted=0;bool pass=false;};
Result run(const Case& c){
    AxialInverse m;Result r;bool stopped=false,negative_ok=false;
    for(std::size_t k=0;k<c.obs.size();++k){
        const auto o=c.obs[k];
        if(stopped){std::cout<<"SKIP\t"<<c.name<<'\t'<<k+1<<'\t'<<o.load<<'\t'<<o.reading<<"\tprior_refusal\n";continue;}
        auto before=get(m);std::string status="accepted",reason="-";bool domain=false;
        ++r.attempted;
        try{m.observe(o.load,o.reading,10);++r.accepted;}
        catch(const std::domain_error& e){status="domain_error";reason=e.what();domain=true;stopped=true;}
        catch(const std::exception& e){status="other_error";reason=e.what();stopped=true;}
        auto after=get(m);const bool unchanged=equal(before,after);
        std::cout<<"STEP\t"<<c.name<<'\t'<<k+1<<'\t'<<o.load<<'\t'<<o.reading<<'\t'<<status<<'\t'<<reason<<'\t'<<unchanged;
        print(before);print(after);std::cout<<'\n';
        if(!c.compatible&&k==2)negative_ok=domain&&unchanged&&r.accepted==2;
    }
    r.final=get(m);const bool complete=r.attempted==3&&r.accepted==3;
    const double e=complete&&c.compatible?pointError(r.final,c.oracle):INFINITY;
    r.pass=c.compatible?(complete&&e<=diagnostic):negative_ok;
    std::cout<<"FINAL\t"<<c.name<<'\t'<<r.attempted<<'\t'<<r.accepted<<'\t'<<r.pass<<"\t";
    if(complete&&c.compatible)std::cout<<e;else std::cout<<"NA";
    print(r.final);std::cout<<'\n';
    return r;
}
int main(){
    std::cout<<std::setprecision(17);
    std::cout<<"BOUND_ORDER\tY_MPa\tH_GPa\tr235_um\tr260_um\tr275_um\tr290_um\tr317_um\n";
    std::cout<<"STEP_FIELDS\tcase\tstep\tload_MPa\treading_um_error10\tstatus\treason\texact_same_public_bounds\tbefore7\tafter7\n";
    std::array<Result,4> res{};int attempts=0,accepts=0,pass=0;
    for(std::size_t i=0;i<4;++i){res[i]=run(cases[i]);attempts+=res[i].attempted;accepts+=res[i].accepted;pass+=res[i].pass;}
    if(res[0].accepted==3&&res[1].accepted==3){double maxdelta=0;
        for(std::size_t j=0;j<7;++j)maxdelta=std::max({maxdelta,std::abs(res[0].final[j].low-res[1].final[j].low),std::abs(res[0].final[j].high-res[1].final[j].high)});
        std::cout<<"ORDER\tmax_endpoint_delta\t"<<maxdelta<<'\n';
    }else std::cout<<"ORDER\tmax_endpoint_delta\tNA_incomplete\n";
    std::cout<<"SUMMARY\tinitial_states=4\tplanned=12\tattempted="<<attempts<<"\taccepted="<<accepts
             <<"\trefused="<<attempts-accepts<<"\tskipped="<<12-attempts<<"\tcase_pass="<<pass<<"/4\n";
    // Exit 2 is a scientifically informative contract violation, not a harness retry.
    return pass==4?0:2;
}
