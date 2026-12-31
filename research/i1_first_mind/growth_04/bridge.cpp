#include "bridge.hpp"
#include <cstdlib>
#include <random>
#include <stdexcept>
#include <vector>

namespace gnle2 {
namespace {
using gnle::Cell;
using gnle::Obs;
using gnle::Task;
constexpr int dx[]={0,1,0,-1},dy[]={-1,0,1,0};
constexpr int front_slot=17;
const Cell& at(const Obs& o,int f,int r){return o.cells[(f+2)*5+r+2];}
bool same_cell(const Cell& a,const Cell& b){
    return a.wall==b.wall&&a.station==b.station&&a.object==b.object;
}
bool valid_cell(const Cell& c){
    if(c.wall==0) return c.station>=0&&c.object>=0; // a placed token can occupy a station
    return (c.wall==1||c.wall==-1)&&c.station==0&&c.object==0;
}
bool adjacent(const Obs& a,const Obs& b){
    return a.remaining>0&&a.remaining<=128&&b.remaining==a.remaining-1&&
        a.dir>=0&&a.dir<4&&b.dir>=0&&b.dir<4&&
        a.initial_dir>=0&&a.initial_dir<4&&a.initial_dir==b.initial_dir&&
        a.task==b.task&&a.target_object==b.target_object&&
        a.target_station==b.target_station&&a.holding>=0&&b.holding>=0;
}
bool goal_feature(const Cell& c,const Obs& o){
    if(c.wall!=0)return false;
    if(o.task==Task::Pick||(o.task==Task::Carry&&!o.holding))
        return o.target_object>0&&c.object==o.target_object;
    if(o.task==Task::Reach) return o.target_station>0&&c.station==o.target_station;
    return o.holding==o.target_object&&o.target_station>0&&
        c.station==o.target_station&&c.object==0;
}
} // namespace

Context context(const gnle::Obs& o){
    const auto& f=o.cells[front_slot];
    const bool known=(f.wall==0||f.wall==1)&&valid_cell(f);
    return {int(o.holding>0),int(known),int(known&&f.wall==1),int(known&&f.object>0)};
}

Effect classify(const gnle::Obs& a,const gnle::Obs& b){
    // Called only for genuine accepted, non-moving own interaction receipts.
    // Token/station identity is used solely to verify a witnessed transfer;
    // none is included in Context. We do not read mapping, action, or world.
    if(!adjacent(a,b)||a.dir!=b.dir)return Effect::Unknown;
    for(std::size_t i=0;i<a.cells.size();++i){
        if(!valid_cell(a.cells[i])||!valid_cell(b.cells[i]))return Effect::Unknown;
        if(i!=front_slot&&!same_cell(a.cells[i],b.cells[i]))return Effect::Unknown;
    }
    const auto& x=a.cells[front_slot];
    const auto& y=b.cells[front_slot];
    if(x.wall<0||x.wall!=y.wall||x.station!=y.station)return Effect::Unknown;
    if(x.object==y.object&&a.holding==b.holding)return Effect::NoChange;
    if(x.wall==0&&a.holding==0&&x.object>0&&b.holding==x.object&&y.object==0)
        return Effect::Acquire;
    if(x.wall==0&&a.holding>0&&x.object==0&&b.holding==0&&y.object==a.holding)
        return Effect::Place;
    return Effect::Unknown;
}

gnle::Action decode(int mapping,int handle){
    if((mapping!=0&&mapping!=1)||(handle!=0&&handle!=1))
        throw std::invalid_argument("unknown evaluator mapping or handle");
    return mapping==handle ? gnle::Action::Pick : gnle::Action::Drop;
}

gnle::Layout probe_layout(gnle::Task t,std::uint64_t seed){
    // Evaluator-only, fixed construction, independent of hidden handle mapping;
    // there is no generate/reject loop or oracle/episode-outcome selection.
    if(t!=Task::Reach&&t!=Task::Pick&&t!=Task::Carry)
        throw std::invalid_argument("unknown probe task");
    std::mt19937_64 rng(seed);
    const int n=7+2*static_cast<int>(rng()%3);
    const int x=2+static_cast<int>(rng()%(n-4));
    const int y=2+static_cast<int>(rng()%(n-4));
    const int d=static_cast<int>(rng()%4);
    const int token=1+static_cast<int>(rng()%2),station=1+static_cast<int>(rng()%2);
    gnle::Layout l{n,std::vector<gnle::Cell>(n*n),{x,y},d,t,
                   t==Task::Reach?0:token,t==Task::Pick?0:station};
    for(int j=0;j<n;++j)for(int i=0;i<n;++i)
        if(i==0||j==0||i==n-1||j==n-1)l.cells[j*n+i].wall=1;
    auto neighbor=[&](int k)->Cell&{
        const int q=(d+k)%4;return l.cells[(y+dy[q])*n+x+dx[q]];
    };
    neighbor(0).object=token;   // directly ahead
    neighbor(1).object=3-token; // directly right (different token)
    neighbor(2).wall=1;         // directly behind; directly left stays open, empty
    std::vector<int> eligible;
    for(int j=1;j<n-1;++j)for(int i=1;i<n-1;++i)
        if(std::abs(i-x)+std::abs(j-y)>1)eligible.push_back(j*n+i);
    const std::size_t p=rng()%eligible.size();
    const std::size_t q=(p+1+rng()%(eligible.size()-1))%eligible.size();
    l.cells[eligible[p]].station=station;
    l.cells[eligible[q]].station=3-station;
    return l;
}

Navigator::Navigator(){for(auto& c:map_)c.wall=-1;}
void Navigator::ingest(const gnle::Obs& o){
    const int d=o.dir,rdir=(d+1)%4;
    for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){
        const Cell& c=at(o,f,r);
        const int k=key(x_+dx[d]*f+dx[rdir]*r,y_+dy[d]*f+dy[rdir]*r);
        if(k>=0&&c.wall>=0)map_[k]=c;
    }
}
Intent Navigator::plan(const gnle::Obs& o){
    // Same relative BFS, costs, frontier, and F/L/R tie order as growth_03 B2.
    // Only the ready-to-interact return value changes: a handle is NOT chosen.
    constexpr std::uint8_t unseen=255,root=254;
    first_.fill(unseen);
    const int origin=key(x_,y_)*4+o.dir;
    int head=0,tail=0;
    queue_[tail++]=static_cast<std::uint16_t>(origin);first_[origin]=root;
    Intent frontier=Intent::Stop;
    while(head<tail){
        int p=queue_[head++],k=p/4,d=p%4,x=k%Side,y=k/Side;
        int front=key(x+dx[d],y+dy[d]);
        const auto first=first_[p];
        if(o.task==Task::Reach){
            if(k!=origin/4&&goal_feature(map_[k],o))
                return static_cast<Intent>(first);
        }else if(front>=0&&goal_feature(map_[front],o)){
            return first==root?Intent::Interact:static_cast<Intent>(first);
        }
        if(first!=root&&frontier==Intent::Stop&&k!=origin/4){
            for(int j=0;j<4;++j){
                int adj=key(x+dx[j],y+dy[j]);
                if(adj>=0&&map_[adj].wall==-1){
                    frontier=static_cast<Intent>(first);break;
                }
            }
        }
        auto push=[&](int q,Intent a){
            if(first_[q]!=unseen)return;
            first_[q]=first==root?static_cast<std::uint8_t>(a):first;
            queue_[tail++]=static_cast<std::uint16_t>(q);
        };
        if(front>=0&&map_[front].wall==0)push(front*4+d,Intent::Forward);
        push(k*4+(d+3)%4,Intent::Left);push(k*4+(d+1)%4,Intent::Right);
    }
    return frontier;
}
Intent Navigator::decide(const gnle::Obs& o){
    if(o.remaining<=0||o.dir<0||o.dir>3)throw std::logic_error("no live observation");
    ingest(o);return plan(o);
}
void Navigator::confirm(const gnle::Obs& before,const gnle::Obs& after,bool moved){
    if(!adjacent(before,after))throw std::logic_error("navigation observation gap");
    if(moved){
        if(before.dir!=after.dir||at(before,1,0).wall!=0)
            throw std::logic_error("invalid movement receipt");
        const int nx=x_+dx[before.dir],ny=y_+dy[before.dir];
        if(key(nx,ny)<0)throw std::logic_error("relative map capacity");
        x_=nx;y_=ny;
    }
}
} // namespace gnle2
