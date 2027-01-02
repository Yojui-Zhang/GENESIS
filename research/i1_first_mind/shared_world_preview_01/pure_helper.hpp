#pragma once
// Two deterministic mathematical fixtures. No SharedWorld birth, Port,
// native request, receipt, owner history or state file is created.
#include "../growth_31/b/orientation_bfs.hpp"
#include <array>
#include <iostream>
#include <queue>
#include <optional>
namespace gmshared {
namespace pure_detail {
using gnle26::Point;using gnle26::Obs;using gnle26::Action;using gnle26::U;
using Map=std::array<std::uint8_t,625>;
constexpr U token=1;
constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
inline int pos(Point p){return (p.y+12)*25+p.x+12;}
inline bool inside(Point p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
inline Point advance(Point p,int h){return {p.x+dx[h],p.y+dy[h]};}
inline void floor(Obs&o,Map&m,Point p,U object=0,bool peer=false){
    // Fixture heading east: f=x and lateral=y.
    m[pos(p)]=2;o.cells[(p.x+2)*5+(p.y+2)]={0,0,object,0,int(peer)};
}
inline Obs packet(Map&m,bool known_shortcut,bool peer){
    Obs o{};o.owner=7;o.world=9;o.dir=o.initial_dir=1;o.reserve=64;
    floor(o,m,{0,0});floor(o,m,{0,1});floor(o,m,{1,1});floor(o,m,{2,1});
    floor(o,m,{2,0},token);
    if(known_shortcut)floor(o,m,{1,0},0,peer);
    return o;
}
// Independent forward orientation graph, unit fees in these mathematical
// Law0 terrain-0 fixtures; final adjacent-facing Pick is counted once.
// No model of native LOS is asserted for fabricated fixture packets.
struct Independent{int steps=-1,first=-1;};
inline Independent bound(const Obs&o,const Map&m,Point q){
    struct Node{Point p;int h,steps,first;};std::queue<Node> queue;
    std::array<bool,2500> seen{};std::array<bool,625> peer{};
    for(int i=0;i<25;++i)if(o.cells[i].wall==0&&o.cells[i].peer)
        peer[pos({i/5-2,i%5-2})]=true;
    auto allowed=[&](Point p){return inside(p)&&m[pos(p)]>=2&&m[pos(p)]<=4&&!peer[pos(p)];};
    if(!allowed(o.local)||!allowed(q))return {};
    auto add=[&](Node n){int i=pos(n.p)*4+n.h;if(!seen[i]){seen[i]=true;queue.push(n);}};
    add({o.local,o.dir,0,-1});
    while(!queue.empty()){
        auto n=queue.front();queue.pop();
        if(advance(n.p,n.h)==q)return {n.steps+1,n.first<0?3:n.first};
        auto f=advance(n.p,n.h);
        if(allowed(f))add({f,n.h,n.steps+1,n.first<0?0:n.first});
        add({n.p,(n.h+3)%4,n.steps+1,n.first<0?1:n.first});
        add({n.p,(n.h+1)%4,n.steps+1,n.first<0?2:n.first});
    }return {};
}
inline int first(const gnle29::RoutePlan&p){return p.first?int(*p.first):-1;}
inline bool one(const char*name,bool known_shortcut,bool blocker){
    Map restricted{},comparison{};
    auto observed=packet(restricted,known_shortcut,blocker);
    auto counterfactual=packet(comparison,true,false);
    const Point target{2,0};
    auto a=gnle29::complete_route(observed,restricted,target,token,12);
    auto b=gnle29::complete_route(counterfactual,comparison,target,token,12);
    auto x=bound(observed,restricted,target),y=bound(counterfactual,comparison,target);
    const bool ok=a.candidate&&a.fits&&b.candidate&&b.fits&&!a.peer_at_target&&
        a.steps==x.steps&&a.fee==x.steps&&first(a)==x.first&&
        b.steps==y.steps&&b.fee==y.steps&&first(b)==y.first&&
        x.steps==7&&x.first==2&&y.steps==2&&y.first==0&&
        a.steps>b.steps;
    std::cout<<"@{\"type\":\"helper\",\"name\":\""<<name<<"\",\"synthetic_math_only\":true,\"native_worlds\":0,\"paid_actions\":0,\"restricted_steps\":"<<a.steps
             <<",\"restricted_fee\":"<<a.fee<<",\"restricted_first\":"<<first(a)<<",\"independent_steps\":"<<x.steps<<",\"independent_first\":"<<x.first
             <<",\"comparison_steps\":"<<b.steps<<",\"comparison_first\":"<<first(b)<<",\"comparison_independent_steps\":"<<y.steps<<",\"comparison_independent_first\":"<<y.first
             <<",\"unknown_shortcut\":"<<(!known_shortcut?"true":"false")<<",\"visible_peer_traversal\":"<<(blocker?"true":"false")
             <<",\"peer_at_target\":"<<(a.peer_at_target?"true":"false")<<",\"pass\":"<<(ok?"true":"false")<<"}"<<std::endl;
    return ok;
}
} // namespace pure_detail
inline int pure_helper_controls(){
    const bool u=pure_detail::one("U",false,false);
    const bool p=pure_detail::one("P",true,true);
    return u&&p?0:1;
}
} // namespace gmshared
