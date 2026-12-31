#include "actor.hpp"
#include <stdexcept>
#include <cstdlib>

namespace gnle {
namespace {
constexpr int dx[]={0,1,0,-1}, dy[]={-1,0,1,0};
const Cell& at(const Obs& o,int f,int r){return o.cells[(f+2)*5+r+2];}
bool same(const Commit& a,const Commit& b){
    return a.owner==b.owner && a.step==b.step &&
           a.observation==b.observation && a.action==b.action;
}
bool get_phase(const Obs& o){
    return o.task==Task::Pick || (o.task==Task::Carry&&!o.holding);
}
bool goal_feature(const Cell& c,const Obs& o){
    if(c.wall!=0) return false;
    if(get_phase(o)) return o.target_object>0 && c.object==o.target_object;
    if(o.task==Task::Reach) return o.target_station>0 && c.station==o.target_station;
    return o.holding==o.target_object && o.target_station>0 &&
           c.station==o.target_station && c.object==0;
}
Action use_feature(const Obs& o){
    return o.task==Task::Reach ? Action::Forward :
           get_phase(o) ? Action::Pick : Action::Drop;
}
// Counter-based reproducible pseudo-random policy: fixed policy constant,
// only public remaining budget as counter, not owner ID/seed/map history.
std::uint32_t sample(int remaining){
    std::uint32_t x=0x06a09e67U + static_cast<std::uint32_t>(remaining)*0x9e3779b9U;
    x ^= x>>16; x *= 0x85ebca6bU; x ^= x>>13; x *= 0xc2b2ae35U; return x^(x>>16);
}
Action random_act(const Obs& o){
    Action menu[5]={Action::Left,Action::Right};
    unsigned n=2;
    const Cell& c=at(o,1,0);
    if(c.wall==0) {
        menu[n++]=Action::Forward;
        if(!o.holding && c.object>0) menu[n++]=Action::Pick;
        if(o.holding && !c.object) menu[n++]=Action::Drop;
    }
    // Non-early-stopping random control; do not cripple it by choosing Stop
    // with a fixed probability every step. Multiply-high maps the 32-bit draw.
    return menu[(static_cast<std::uint64_t>(sample(o.remaining))*n)>>32];
}
Action reactive(const Obs& o){
    // Direct public feature-seeking reflex. No stored location, map or history.
    // If a requested feature is not in view, continue along a free heading,
    // else turn toward an open side (remaining-budget draw resolves ties).
    const Cell& front=at(o,1,0);
    if(goal_feature(front,o)) return use_feature(o);
    int best=100, bf=0, br=0;
    for(int f=-2;f<=2;++f) for(int r=-2;r<=2;++r) {
        if(!goal_feature(at(o,f,r),o)) continue;
        int dist=std::abs(f)+std::abs(r);
        if(dist<best || (dist==best && f>bf)) {best=dist;bf=f;br=r;}
    }
    if(best!=100) {
        if(bf>0 && front.wall==0) return Action::Forward;
        if(br!=0) return br>0?Action::Right:Action::Left;
        if(bf<0) return Action::Right;
        // underfoot / obstructed: take one locally feasible displacement.
    }
    if(front.wall==0) return Action::Forward;
    bool l=at(o,0,-1).wall==0, r=at(o,0,1).wall==0;
    if(l!=r) return r?Action::Right:Action::Left;
    return sample(o.remaining)&1U ? Action::Right:Action::Left;
}
} // namespace

Actor::Actor(int baseline,std::uint64_t owner):baseline_(baseline),owner_(owner) {
    if(baseline<0||baseline>2) throw std::invalid_argument("baseline");
    if(baseline_==2) for(auto& c:map_) c.wall=-1;
}
void Actor::ingest(const Obs& o){
    int d=o.dir, rdir=(d+1)%4;
    for(int f=-2; f<=2; ++f) for(int r=-2; r<=2; ++r) {
        const Cell& c=at(o,f,r);
        int k=key(x_+dx[d]*f+dx[rdir]*r,y_+dy[d]*f+dy[rdir]*r);
        if(k>=0 && c.wall>=0) map_[k]=c; // do not erase memory for occlusion
    }
}
Action Actor::plan(const Obs& o){
    // BFS in known *relative* (cell, heading) states, with unit-cost turns
    // and forward moves. Interaction targets require facing adjacency. Search
    // for a known goal before falling back to nearest reachable frontier.
    constexpr std::uint8_t unseen=255, root=254;
    first_.fill(unseen);
    const int origin=key(x_,y_)*4+o.dir;
    int head=0, tail=0;
    queue_[tail++]=static_cast<std::uint16_t>(origin); first_[origin]=root;
    Action frontier=Action::Stop;
    while(head<tail){
        int p=queue_[head++], k=p/4,d=p%4,x=k%Side,y=k/Side;
        int front=key(x+dx[d],y+dy[d]);
        auto first=first_[p];
        // Reach only succeeds by *entering* a matching location. For pick
        // or carry, return the interaction itself for an already-ready pose.
        if(o.task==Task::Reach){
            if(k!=origin/4 && goal_feature(map_[k],o))
                return static_cast<Action>(first);
        }else if(front>=0 && goal_feature(map_[front],o)){
            return first==root ? use_feature(o):static_cast<Action>(first);
        }
        if(first!=root && frontier==Action::Stop && k!=origin/4){
            for(int j=0;j<4;++j){
                int adj=key(x+dx[j],y+dy[j]);
                if(adj>=0 && map_[adj].wall==-1){
                    frontier=static_cast<Action>(first);
                    break;
                }
            }
        }
        auto push=[&](int q,Action a){
            if(first_[q]!=unseen)return;
            first_[q]=first==root ? static_cast<std::uint8_t>(a):first;
            queue_[tail++]=static_cast<std::uint16_t>(q);
        };
        if(front>=0 && map_[front].wall==0) push(front*4+d,Action::Forward);
        push(k*4+(d+3)%4,Action::Left); push(k*4+(d+1)%4,Action::Right);
    }
    return frontier;
}
Commit Actor::decide(const Obs& o){
    const auto oh=obs_hash(o);
    if(waiting_){
        if(oh!=pending_.observation) throw std::logic_error("outstanding commit");
        return pending_; // repeated inspection creates no second action
    }
    if(ended_||o.remaining<=0||o.dir<0||o.dir>3)
        throw std::logic_error("no live observation");
    if(count_ && oh!=last_.after) throw std::logic_error("receipt/observation gap");
    Action act;
    if(baseline_==0) act=random_act(o);
    else if(baseline_==1) act=reactive(o);
    else {ingest(o);act=plan(o);}
    previous_dir_=o.dir; previous_remaining_=o.remaining;
    pending_=Commit{owner_,count_,oh,act}; waiting_=true;
    return pending_;
}
bool Actor::confirm(const Receipt& r){
    if(!waiting_||!r.accepted||!same(r.commit,pending_)) return false;
    if(r.next.remaining!=previous_remaining_-1 || r.next.remaining<0 ||
       (r.moved && pending_.action!=Action::Forward) ||
       ((r.next.remaining==0||r.success||pending_.action==Action::Stop)&&!r.terminal))
        return false;
    const int expected=(previous_dir_+(pending_.action==Action::Left?3:
                                        pending_.action==Action::Right?1:0))%4;
    if(r.next.dir!=expected) return false;
    // Blind to absolute position: update only on legal own displacement.
    if(baseline_==2 && r.moved){
        const int nx=x_+dx[previous_dir_],ny=y_+dy[previous_dir_];
        if(key(nx,ny)<0)return false;
        x_=nx;y_=ny;
    }
    last_=ConfirmedExperience{pending_,obs_hash(r.next),r.moved,r.success,r.terminal};
    ++count_; ended_=r.terminal; waiting_=false;
    return true;
}
} // namespace gnle
