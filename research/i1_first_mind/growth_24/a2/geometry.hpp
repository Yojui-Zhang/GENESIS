#pragma once
#include "../../growth_21/pursuit_policy.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>
#include <vector>

// Stage A2 read-only candidate projection. This module receives only the
// actor's actual settled public Body and OWN prior Evidence; no world/seed,
// hidden geometry, native admission oracle, chosen future action or outcome.
// Nothing here chooses a motor, learns a model or modifies the body/map.
namespace gnle22 {
struct GainBound {
    int lower=0,upper=0,known_blocked=0,unknown_blockers=0,unknown_domain=0,considered=0;
    bool valid=false;
};
struct Candidate {
    gnle8::Point at{};
    int hops=0,turns=0,cost_lo=0,cost_hi=0,steps=0;
    bool affordable=false,possible=false,frontier=false;
    GainBound gain{};
};
struct Geometry {
    std::vector<Candidate> candidates;
    GainBound forward; // conditional on the very next Forward actually moving
    int adjacent_legal=0,frontier_count=0,ambiguous_count=0;
    int possible_frontier_unknown=0,possible_adjacent_unknown=0;
    bool potential_difference=false,strict_dominance=false,unresolved=false;
};
namespace geometry_detail {
using E=gnle19::Evidence;using B=gnle18::Body;using P=gnle8::Point;
using gnle19::policy_detail::ck;using gnle19::policy_detail::N;using gnle19::policy_detail::K;
using gnle19::policy_detail::dx;using gnle19::policy_detail::dy;
using gnle19::policy_detail::index;using gnle19::policy_detail::neighbor;
using gnle19::policy_detail::turns;
inline P xy(int i){return {i%N-N/2,i/N-N/2};}
inline int ix(P p){return index(p.x,p.y);}
struct Domain {
    int xmin=13,xmax=-13,ymin=13,ymax=-13;
    void add(P p){xmin=std::min(xmin,p.x);xmax=std::max(xmax,p.x);
                  ymin=std::min(ymin,p.y);ymax=std::max(ymax,p.y);}
    bool proven(P p)const{return p.x>=xmin&&p.x<=xmax&&p.y>=ymin&&p.y<=ymax;}
};
// A ray's prerequisites are assessed on already observed static floor/wall.
// The endpoint itself is NOT a prerequisite: a valid wall endpoint is visible
// when preceding gates are clear. Unknown middle cells are NOT presumed open.
struct Ray {
    bool blocked=false,uncertain=false;
};
inline Ray ray(const E& e,P p,P q){
    Ray out;const int sx=(q.x>p.x)-(q.x<p.x),sy=(q.y>p.y)-(q.y<p.y);
    const int ax=std::abs(q.x-p.x),ay=std::abs(q.y-p.y);int nx=0,ny=0;
    auto gate=[&](P z){
        int i=ix(z);int c=i<0?0:e.cell(i);
        if(c==1)out.blocked=true;
        else if(c==0)out.uncertain=true;
    };
    // Exactly the existing center-to-center integer LOS geometry, but
    // only querying the owner's retained map. At an exact corner BOTH
    // orthogonal side cells are required to be open.
    while(nx<ax||ny<ay){
        const int cmp=(2*nx+1)*ay-(2*ny+1)*ax;
        if(cmp==0){gate({p.x+sx,p.y});gate({p.x,p.y+sy});p.x+=sx;p.y+=sy;++nx;++ny;}
        else if(cmp<0){p.x+=sx;++nx;}
        else{p.y+=sy;++ny;}
        if(nx<ax||ny<ay)gate(p);
    }
    return out;
}
inline GainBound forecast(const E&e,P c,const Domain& domain){
    GainBound g;int ci=ix(c);if(ci<0||e.cell(ci)<2)return g;
    g.valid=true;
    for(int u=-2;u<=2;++u)for(int v=-2;v<=2;++v){
        P q{c.x+u,c.y+v};int i=ix(q);
        if(i<0||e.cell(i)!=0)continue; // observed coordinates cannot be first-new
        ++g.considered;
        auto a=ray(e,c,q);
        if(a.blocked){++g.known_blocked;continue;}
        ++g.upper;
        if(a.uncertain)++g.unknown_blockers;
        // Only known valid coordinates establish a conservative in-domain
        // rectangle. The old physical domain is rectangular, but its actual
        // extent is NOT supplied; outside this witnessed rectangle is
        // ambiguous, even if this candidate's known ray has no blocker.
        bool inside=domain.proven(q);
        if(!inside)++g.unknown_domain;
        if(inside&&!a.uncertain)++g.lower;
    }
    ck(g.lower<=g.upper&&g.upper+g.known_blocked==g.considered&&
       g.unknown_blockers<=g.upper&&g.unknown_domain<=g.upper,"invalid local geometry interval");
    return g;
}
struct Route {
    int16_t hops=-1,turns=0,lo=0,hi=0;
    int8_t heading=-1;
};
}
// Fixed known-floor paths in deterministic N/E/S/W breadth-first order.
// All fields are descriptive: path is a possible lawful known route in
// the static observed graph, NOT a recommendation, hypothetical paid probe,
// or promise about an adaptive path after new observations.
inline Geometry analyze_geometry(const gnle18::Body& body,const gnle19::Evidence& e){
    using namespace geometry_detail;Geometry out;e.match(body);
    const auto local=body.scene().body;const int initial=body.view().dir,start=ix(local);
    ck(start>=0&&e.cell(start)>=2&&initial>=0&&initial<4,"own body not on legal observed floor");
    Domain domain;unsigned floors=0;
    for(int i=0;i<K;++i){int c=e.cell(i);if(c)domain.add(xy(i));if(c>=2)++floors;}
    ck(domain.proven(local),"invalid own domain evidence");
    if(body.done()||body.view().remaining<=0)return out;
    std::array<Route,K> paths{};
    std::array<int16_t,K> queue{};
    auto& root=paths[start];root.hops=0;root.heading=int8_t(initial);
    int head=0,tail=0;queue[tail++]=int16_t(start);
    const bool holding=body.view().holding!=0;
    while(head<tail){
        int i=queue[head++];const auto from=paths[i];
        for(int h=0;h<4;++h){
            int j=neighbor(i,h);if(j<0||paths[j].hops>=0||e.cell(j)<2)continue;
            const int c=e.cell(j),t=turns(from.heading,h);
            // Existing Evidence retains only paid UNLADEN terrain rates;
            // no inference about the held fee law, even when floor is known.
            const int lo=holding?1:e.low_fee(c),hi=holding?6:e.high_fee(c);
            auto& r=paths[j];r.hops=int16_t(from.hops+1);r.turns=int16_t(from.turns+t);
            r.lo=int16_t(from.lo+t+lo);r.hi=int16_t(from.hi+t+hi);r.heading=int8_t(h);
            ck(tail<K&&lo>=1&&hi<=6&&lo<=hi,"own route bound");
            queue[tail++]=int16_t(j);
        }
    }
    ck(tail<=int(floors),"known route count inconsistency");
    const int next=neighbor(start,initial);
    if(next>=0&&e.cell(next)>=2)out.forward=forecast(e,xy(next),domain);
    const int remain=body.view().remaining,reserve=body.reserve();
    // Compact canonical y-major/index order. Unknown frontier = a plausible
    // as-yet-unseen LOS endpoint at this known reachable center, even if not
    // cardinally adjacent. Include every immediate known neighbor too, so
    // the genuine next Forward may have a valid zero-gain forecast.
    out.candidates.reserve(std::size_t(tail));
    for(int i=0;i<K;++i){
        const auto& r=paths[i];if(r.hops<=0)continue;
        auto g=forecast(e,xy(i),domain);ck(g.valid,"candidate without known floor");
        bool frontier=g.upper>0;if(!frontier&&r.hops!=1)continue;
        Candidate c; c.at=xy(i);c.hops=r.hops;c.turns=r.turns;c.steps=r.hops+r.turns;c.cost_lo=r.lo;c.cost_hi=r.hi;
        c.possible=c.steps<=remain&&c.cost_lo<=reserve;
        c.affordable=c.possible&&c.cost_hi<=reserve;
        c.frontier=frontier;c.gain=g;out.candidates.push_back(c);
        if(c.affordable){
            if(r.hops==1)++out.adjacent_legal;
            if(frontier){++out.frontier_count;if(g.upper>g.lower)++out.ambiguous_count;}
        }else if(c.possible){
            if(frontier)++out.possible_frontier_unknown;
            if(r.hops==1)++out.possible_adjacent_unknown;
        }
    }
    // Opportunity descriptions only; no ratio, policy score or ranking.
    // Gate comparisons are exclusively among definitely affordable useful
    // (U>0) frontiers. Unknown-cost possible alternatives stay separate.
    // Dominance is strictly disjoint intervals in endpoint info potential,
    // never a claim that an unexecuted candidate truly returned more data
    // or that a higher-gain path is worth its greater cost.
    for(std::size_t i=0;i<out.candidates.size();++i){
        const auto& a=out.candidates[i];if(!a.affordable||!a.frontier)continue;
        for(std::size_t j=i+1;j<out.candidates.size();++j){
            const auto& b=out.candidates[j];if(!b.affordable||!b.frontier)continue;
            const auto& x=a.gain;const auto& y=b.gain;
            if(x.lower!=y.lower||x.upper!=y.upper)out.potential_difference=true;
            if(x.lower>y.upper||y.lower>x.upper)out.strict_dominance=true;
            else if(x.lower!=x.upper||y.lower!=y.upper)out.unresolved=true;
        }
    }
    return out;
}
} // namespace gnle22
