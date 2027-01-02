#pragma once
#include "../a2/geometry.hpp"
#include "learner.hpp"
#include "../../growth_23/paid_body.hpp"
#include <array>
#include <functional>
#include <optional>
#include <string>
#include <cstdint>

// GNLE22 B: one common survey navigator. No body or native authority here;
// these typed proposals must pass the caller's once-used survey lease.
namespace gnle22b {
struct SurveyChoice {
    bool selected=false;
    gnle8::Point destination{};
    std::optional<gnle::Action> action;
    int candidates=0,hops=0,turns=0,steps=0,cost_lo=0,cost_hi=0,lower=0,upper=0;
    bool unknown_blockers=false;
    Fraction prediction{0,1};
    const char* reason="NO_SAFE_CANDIDATE";
};
using SurveyDecisionSink=std::function<void(const SurveyChoice&,const gnle21::PaidBody&,unsigned)>;
struct SurveyOutcome {
    bool used=false;
    int arm=-1,start_step=0,end_step=0,start_cost=0,end_cost=0,start_r=0,end_r=0,start_known=0,end_known=0;
    std::optional<gnle8::Point> first;
    std::string reason;
    int steps()const{return end_step-start_step;}
    int cost()const{return end_cost-start_cost;}
    int gain()const{return end_known-start_known;}
};
namespace survey_detail {
using B=gnle21::PaidBody;using P=gnle8::Point;using A=gnle::Action;
using gnle19::policy_detail::K;using gnle19::policy_detail::N;
using gnle19::policy_detail::index;using gnle19::policy_detail::neighbor;
inline void ck(bool ok,const char*why){if(!ok)throw std::logic_error(why);}
inline unsigned known_count(const B&b){unsigned n=0;for(int i=0;i<K;++i)n+=b.evidence().cell(i)!=0;return n;}
inline bool nav(A a){return a==A::Forward||a==A::Left||a==A::Right;}
inline int ix(P p){return index(p.x,p.y);}
inline bool point(P p){return ix(p)>=0;}
inline bool same(P a,P b){return a.x==b.x&&a.y==b.y;}
// Identical deterministic shortest known-floor N/E/S/W path tie as A2 and
// the existing Carry navigator. Only first direction is retained; no hidden
// route or predicted native state is simulated, all other motion is paid.
inline A first_step(const B& b,const gnle22::Candidate& c){
    const auto& e=b.evidence();int start=ix(b.body().scene().body),goal=ix(c.at),h=b.body().view().dir;
    ck(start>=0&&goal>=0&&e.cell(start)>=2&&e.cell(goal)>=2&&start!=goal&&h>=0&&h<4,"unknown survey endpoint");
    std::array<std::int16_t,K> dist,queue;std::array<std::int8_t,K> first;
    dist.fill(-1);first.fill(-1);int head=0,tail=0;dist[start]=0;queue[tail++]=std::int16_t(start);
    while(head<tail&&dist[goal]<0){
        int i=queue[head++];for(int d=0;d<4;++d){
            int j=neighbor(i,d);if(j<0||dist[j]>=0||e.cell(j)<2)continue;
            dist[j]=std::int16_t(dist[i]+1);first[j]=std::int8_t(i==start?d:first[i]);
            ck(tail<K,"survey route queue bound");queue[tail++]=std::int16_t(j);
        }
    }
    const int want=first[goal];ck(dist[goal]==c.hops&&want>=0&&want<4,"survey route disagrees with predeclared geometry path");
    return h==want?A::Forward:((want-h+4)%4==3?A::Left:A::Right);
}
inline Fraction prediction(const Predictor&p,int arm,const gnle22::GainBound&g){
    switch(arm){
    case 1:return {g.upper,1}; // logged possible potential, NOT B1 ranking key
    case 2:return {g.lower,1};
    case 3:return {g.lower+g.upper,2};
    case 4:return p.predict(g.lower,g.upper);
    case 5:return p.conditional(g.lower,g.upper,g.unknown_blockers>0);
    default:throw std::logic_error("unknown survey prediction arm");
    }
}
// Exact rational comparison of expected gain / conservative route cost.
// Native bounds <=128 steps and bounded finite observations keep all cross
// products within signed 64-bit. Equal ratio uses row-major candidate order.
inline bool better(Fraction a,int cost_a,Fraction b,int cost_b){
    ck(a.denominator>0&&b.denominator>0&&a.numerator>=0&&b.numerator>=0&&cost_a>0&&cost_b>0,"invalid survey prediction ratio");
    return std::int64_t(a.numerator)*b.denominator*cost_b>
           std::int64_t(b.numerator)*a.denominator*cost_a;
}
}
inline SurveyChoice choose_survey(const gnle21::PaidBody&b,const Predictor&p,int arm,unsigned left){
    using namespace survey_detail;SurveyChoice out;
    ck(arm>=0&&arm<=5&&left<=6,"invalid one-window survey input");
    if(arm==0){out.reason="B0_STAY";return out;}
    if(left==0){out.reason="STEP_CAP";return out;}
    if(!b.named_work_ready()||b.body().view().holding||b.blocked()){out.reason="BODY_NOT_AVAILABLE";return out;}
    const auto g=gnle22::analyze_geometry(b.body(),b.evidence());
    const gnle22::Candidate* selected=nullptr;Fraction best{0,1};
    for(const auto& c:g.candidates){
        // Same A2 own-known feasible frontier, conservative upper affordability
        // and native lifetime, plus this finite survey window's remaining ticks.
        if(!c.affordable||!c.frontier||!c.gain.valid||c.gain.upper<=0||c.steps>int(left))continue;
        ++out.candidates;const auto q=prediction(p,arm,c.gain);
        if(!selected||(arm==1?c.steps<selected->steps:better(q,c.cost_hi,best,selected->cost_hi))){
            selected=&c;best=q;
        }
    }
    if(!selected){out.reason="NO_SAFE_CANDIDATE";return out;}
    const auto& c=*selected;out.selected=true;out.destination=c.at;out.hops=c.hops;out.turns=c.turns;
    out.steps=c.steps;out.cost_lo=c.cost_lo;out.cost_hi=c.cost_hi;out.lower=c.gain.lower;out.upper=c.gain.upper;
    out.unknown_blockers=c.gain.unknown_blockers>0;out.prediction=best;out.action=first_step(b,c);out.reason="SELECTED";
    ck(out.action&&nav(*out.action)&&out.cost_hi<=b.body().reserve()&&out.steps<=int(left),"unsafe survey proposal");
    return out;
}
} // namespace gnle22b
