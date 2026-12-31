#include "opportunity.hpp"
#include <algorithm>
#include <array>
#include <cstdint>

namespace gnle6 {
namespace {
using gnle::Action;
using gnle::Task;
using gnle3::TerrainObs;
constexpr int center=12, side=5;
constexpr std::array<int,4> df{{1,0,-1,0}},dr{{0,1,0,-1}};
constexpr std::array<Action,3> motion{{Action::Forward,Action::Left,Action::Right}};

int adjacent(int index,int direction) {
    const int f=index/side+df[direction],r=index%side+dr[direction];
    return f<0||f>=side||r<0||r>=side ? -1 : f*side+r;
}
bool open_cell(const TerrainObs& o,int i) {
    return i>=0&&i<25&&o.base.cells[i].wall==0&&o.surface[i]>=0&&o.surface[i]<3;
}
bool valid(const TerrainObs& o,int surface,int hand) {
    return surface>=0&&surface<3&&(hand==0||hand==1)&&o.base.holding>=0&&
        int(o.base.holding!=0)==hand&&o.base.dir>=0&&o.base.dir<4&&
        o.base.remaining>0&&o.base.remaining<=128&&open_cell(o,center)&&o.surface[center]==surface;
}
bool next_entry(const TerrainObs& o,Action ordinary,int s) {
    return ordinary==Action::Forward&&open_cell(o,17)&&o.surface[17]==s;
}
bool can_interact(const TerrainObs& o,int i,int d) {
    const int face=adjacent(i,d);
    if(!open_cell(o,face))return false;
    const auto& b=o.base;
    const auto& c=b.cells[face];
    if(b.holding==0&&(b.task==Task::Pick||b.task==Task::Carry))
        return b.target_object>0&&c.object==b.target_object;
    return b.task==Task::Carry&&b.holding!=0&&b.holding==b.target_object&&
        b.target_station>0&&c.station==b.target_station&&c.object==0;
}
}

Opportunity opportunity(const TerrainObs& o,Action ordinary,int surface,int hand) {
    Opportunity x{};
    x.forward=ordinary==Action::Forward;
    x.holding=o.base.holding>0;
    x.operation=ordinary==Action::Pick||ordinary==Action::Drop;
    if(!valid(o,surface,hand))return x;
    x.same_next=next_entry(o,ordinary,surface);
    std::array<std::uint8_t,25> queue{},seen{};
    static_assert(sizeof(queue)+sizeof(seen)+sizeof(Opportunity)+128<=OpportunityWorkspaceBound,
                  "fixed opportunity workspace");
    int head=0,tail=1;
    seen[center]=1;queue[0]=center;
    while(head<tail){
        const int i=queue[head++];
        if(o.surface[i]==surface)++x.reachable;
        for(int d=0;d<4;++d){
            const int j=adjacent(i,d);
            if(!open_cell(o,j)||seen[j])continue;
            seen[j]=1;queue[tail++]=static_cast<std::uint8_t>(j);
        }
    }
    return x;
}

bool local_fast(const TerrainObs& o,Action ordinary,int surface,int hand) {
    if(!valid(o,surface,hand))return false;
    if(next_entry(o,ordinary,surface))return true;
    if(ordinary!=Action::Forward&&ordinary!=Action::Left&&ordinary!=Action::Right)return false;
    // Enumerate <=40 purely geometric motion strings, length 1..4, with the
    // actor's CURRENT normal next action forced at index 0. Unknown is not open.
    // A visible hand operation finishes the local task phase; never move objects.
    const int horizon=std::min(4,o.base.remaining);
    int best=horizon+1;bool every=false;
    auto finish=[&](int count,bool crossed){
        if(count<best){best=count;every=crossed;}
        else if(count==best){every=every&&crossed;}
    };
    for(int n=1,ncodes=1;n<=horizon&&n<=best;++n,ncodes*=3){
        for(int code=0;code<ncodes;++code){
            int index=center,dir=0,digits=code;
            bool crossed=false,aborted=false;
            for(int k=0;k<n;++k){
                Action a=ordinary;
                if(k){a=motion[digits%3];digits/=3;}
                if(a==Action::Forward){
                    const int j=adjacent(index,dir);
                    if(!open_cell(o,j)){aborted=true;break;}
                    index=j;crossed=crossed||o.surface[j]==surface;
                    if(o.base.task==Task::Reach&&o.base.target_station>0&&
                       o.base.cells[j].station==o.base.target_station){
                        if(k+1==n)finish(n,crossed);
                        aborted=true;break; // no path past completion
                    }
                }else dir=(dir+(a==Action::Left?3:1))%4;
            }
            if(!aborted&&n<horizon&&n+1<=best&&can_interact(o,index,dir))
                finish(n+1,crossed); // the actual decisive operation would cost one slot
        }
    }
    return best<=horizon&&every;
}
}
