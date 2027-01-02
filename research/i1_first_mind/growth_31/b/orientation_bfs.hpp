#pragma once
// GNLE29B: a temporary, own-observation-only complete acquisition bound.
// No physical request, world pointer, hidden map, future peer prediction,
// resource mutation, persistent learning state, or additional budget.
#include "../../growth_28/b/shared_world.hpp"
#include <array>
#include <cstdint>
#include <optional>

namespace gnle29 {
struct RoutePlan {
    bool candidate=false,fits=false,original_shortest=false;
    int steps=-1,fee=-1;
    std::optional<gnle26::Action> first;
    int original_shortest_fee=-1;
    int original_steps=-1,original_fee=-1; // shortest static completion conditioned on original motor
    bool peer_at_target=false;
};
namespace orientation_detail {
using gnle26::Point;
using gnle26::Action;
constexpr int N=25,R=12,Cells=N*N,States=Cells*4;
constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
constexpr int empty_fee[3]={1,3,6}; // pinned existing Law0 empty-hand Forward
constexpr std::uint16_t None=65535;
constexpr bool inside(Point p){return p.x>=-R&&p.x<=R&&p.y>=-R&&p.y<=R;}
constexpr int index(Point p){return (p.y+R)*N+p.x+R;}
constexpr Point pos(int i){return {i%N-R,i/N-R};}
constexpr Point plus(Point p,int d){return {p.x+dx[d],p.y+dy[d]};}
constexpr int state(Point p,int d){return index(p)*4+d;}
struct Workspace {
    std::array<std::uint16_t,States> distance{},fee{},queue{};
    std::array<bool,Cells> peer{};
};
static_assert(sizeof(Workspace)<=32u*1024u,"temporary own orientation workspace cap");
static_assert(States*6+1<None,"bounded shortest path and fees fit compact words");
}
inline constexpr std::size_t OrientationWorkspaceBytes=sizeof(orientation_detail::Workspace);
inline RoutePlan complete_route(const gnle26::Obs&obs,
        const std::array<std::uint8_t,625>& known_map,
        gnle26::Point target,gnle26::U token,int remaining_search,
        std::optional<gnle26::Action> original={}) {
    using namespace orientation_detail;
    RoutePlan out;
    if(!token||obs.hand||obs.stopped||obs.refused||obs.dir<0||obs.dir>3||
       obs.step<0||obs.step>=128||obs.reserve<0||remaining_search<0||
       remaining_search>12||!inside(obs.local)||!inside(target))return out;
    Workspace w;w.distance.fill(None);w.fee.fill(None);
    unsigned target_sight=0;
    for(int i=0;i<25;++i){
        const auto& c=obs.cells[i];const int f=i/5-2,r=i%5-2,h=obs.dir,g=(h+1)%4;
        const Point p{obs.local.x+f*dx[h]+r*dx[g],obs.local.y+f*dy[h]+r*dy[g]};
        if(c.wall!=0)continue;
        if(!inside(p))return out;
        if(c.terrain<0||c.terrain>2||known_map[index(p)]!=c.terrain+2)return out;
        if(c.peer)w.peer[index(p)]=true;
        if(c.object==token){if(p!=target)return out;++target_sight;}
    }
    if(target_sight!=1)return out;
    out.peer_at_target=w.peer[index(target)];
    // Existing private policy waits rather than Pick under visible peer.
    // Native physics can permit this Pick; do not grant a new policy bypass.
    if(out.peer_at_target)return out;
    auto passable=[&](Point p){
        if(!inside(p))return false;
        const int i=index(p);return known_map[i]>=2&&known_map[i]<=4&&!w.peer[i];
    };
    if(!passable(obs.local)||!passable(target))return out;
    const int start=state(obs.local,obs.dir);
    const auto within=[&](unsigned steps,unsigned fee){return steps<=unsigned(remaining_search)&&
        steps<=unsigned(128-obs.step)&&fee<=unsigned(obs.reserve);};
    // Direct confirmed forward target makes Pick one paid action. Never
    // install an extra turn or an alternative motor at this exact stance.
    if(plus(obs.local,obs.dir)==target){
        out.candidate=true;out.steps=out.fee=1;
        out.original_shortest=original&&*original==Action::Pick;
        if(out.original_shortest)out.original_shortest_fee=out.original_steps=out.original_fee=1;
        out.fits=within(1,1);if(out.fits)out.first=Action::Pick;return out;
    }
    // Reverse multi-source BFS over fixed orientation states. Seeds are
    // known passable adjacent stances facing the actual visible target; the
    // seed cost is the final Pick (one paid operation and one reserve unit).
    int head=0,tail=0;
    for(int d=0;d<4;++d){
        const Point p=plus(target,(d+2)%4);if(!passable(p))continue;
        const int s=state(p,d);w.distance[s]=1;w.fee[s]=1;w.queue[tail++]=std::uint16_t(s);
    }
    auto visit=[&](int from,int to,unsigned fee){
        const auto d=std::uint16_t(w.distance[from]+1),f=std::uint16_t(w.fee[from]+fee);
        if(w.distance[to]==None){w.distance[to]=d;w.fee[to]=f;w.queue[tail++]=std::uint16_t(to);}
        else if(w.distance[to]==d&&f<w.fee[to])w.fee[to]=f;
    };
    // FIFO visits every shorter layer before the next. Equal-distance
    // improvements therefore complete before a state propagates its fee.
    while(head<tail){
        const int s=w.queue[head++],d=s%4;const Point p=pos(s/4);
        visit(s,state(p,(d+1)%4),1);visit(s,state(p,(d+3)%4),1);
        const Point prev=plus(p,(d+2)%4);
        if(passable(prev))visit(s,state(prev,d),empty_fee[known_map[index(p)]-2]);
    }
    if(w.distance[start]==None)return out;
    out.candidate=true;out.steps=w.distance[start];out.fee=w.fee[start];
    // Original first motor wins an affordable shortest complete branch.
    // Otherwise fixed, identical F/L/R order (no owner identity tie break).
    // No longer path, hidden geometry, or extra action budget is substituted.
    struct Edge{Action action;int to;unsigned fee;};
    const Point ahead=plus(obs.local,obs.dir);
    const std::array<Edge,3> edges{{
        {Action::Forward,passable(ahead)?state(ahead,obs.dir):-1,
            passable(ahead)?unsigned(empty_fee[known_map[index(ahead)]-2]):0u},
        {Action::Left,state(obs.local,(obs.dir+3)%4),1},
        {Action::Right,state(obs.local,(obs.dir+1)%4),1}
    }};
    std::optional<Action> affordable_first;unsigned affordable_fee=0;
    for(const auto& e:edges){
        if(e.to<0||w.distance[e.to]==None)continue;
        const unsigned n=unsigned(w.distance[e.to])+1u,f=e.fee+w.fee[e.to];
        if(original&&e.action==*original){out.original_steps=int(n);out.original_fee=int(f);}
        if(n!=unsigned(out.steps))continue;
        if(original&&e.action==*original){out.original_shortest=true;out.original_shortest_fee=int(f);}
        if(!within(unsigned(out.steps),f))continue;
        if(!affordable_first){affordable_first=e.action;affordable_fee=f;}
        if(original&&e.action==*original){out.fits=true;out.first=e.action;out.fee=int(f);return out;}
    }
    if(affordable_first){out.fits=true;out.first=affordable_first;out.fee=int(affordable_fee);}
    return out;
}
} // namespace gnle29
