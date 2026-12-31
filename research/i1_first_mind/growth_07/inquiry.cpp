#include "inquiry.hpp"
#include <algorithm>
#include <array>
#include <cstdint>

namespace gnle5 {
namespace {
using gnle::Action;
constexpr int side=5, dirs=4, poses=side*side*dirs, center=12;
constexpr std::array<int,dirs> df{1,0,-1,0}, dr{0,1,0,-1};
constexpr std::array<Action,3> edges{Action::Forward,Action::Left,Action::Right};

struct Node { std::uint8_t pose,depth,path; }; // base-three path, length disambiguates leading F
struct Work {
    std::array<Node,poses> queue{};
    std::array<std::uint8_t,poses> seen{};
};
static_assert(poses<=256 && sizeof(Work)==400, "fixed BFS storage");
static_assert(sizeof(Work)+2*sizeof(InquiryPlan)+256<=InquiryWorkspaceBound,
              "BFS, caller/return plans and scalar allowance exceed estimate");
static_assert(InquiryWorkspaceBound<=2048, "inquiry exceeds additional-state allowance");
static_assert(sizeof(gnle3::Navigator)+sizeof(gnle4::Belief)+sizeof(gnle3::CostModel)
              +2048+InquiryWorkspaceBound<=65536, "base actor and inquiry exceed 64 KiB");

bool open(const gnle3::TerrainObs& now,int i) {
    return now.base.cells[i].wall==0 && now.surface[i]>=0 && now.surface[i]<=2;
}
InquiryPlan decode(int path,int depth) {
    InquiryPlan plan{};
    plan.length=depth;
    for (int i=depth;i-->0;) { plan.actions[i]=edges[path%3]; path/=3; }
    return plan;
}
} // namespace

InquiryPlan propose(const gnle3::TerrainObs& now,int surface,int hand,bool mismatch,
                    const gnle4::CellBelief& affected,Hint hint) {
    const auto& o=now.base;
    if (hint!=Hint::Recheck || !mismatch || surface<0 || surface>2 ||
        (hand!=0 && hand!=1) || o.holding<0 || int(o.holding!=0)!=hand ||
        o.dir<0 || o.dir>=dirs || o.remaining<=0 || o.remaining>128 ||
        !open(now,center) || now.surface[center]!=surface ||
        affected.confirmed_observations<2 || affected.candidate_support!=1 ||
        affected.candidate_value<1 || affected.candidate_value>6 ||
        !(affected.current_value>=1 && affected.current_value<=6) ||
        affected.current_value==affected.candidate_value)
        return {};

    const int limit=std::min(4,o.remaining);
    Work w{};
    int head=0,tail=1;
    // Observation slots are ALREADY oriented to the owner's current heading.
    constexpr auto start=static_cast<std::uint8_t>(dirs*center);
    w.queue[0]={start,0,0}; w.seen[start]=1;
    while (head<tail) {
        const Node n=w.queue[head++];
        const int idx=n.pose/dirs,dir=n.pose%dirs;
        const int f=idx/side,r=idx%side,depth=n.depth+1;
        for (int edge=0;edge<3;++edge) {
            int dest=idx,nextdir=dir;
            const int path=3*n.path+edge; // <=80 at depth four
            if (edge==0) {
                const int nf=f+df[dir],nr=r+dr[dir];
                if (nf<0 || nf>=side || nr<0 || nr>=side) continue;
                dest=nf*side+nr;
                if (!open(now,dest)) continue;
                // The goal is a distinct, paid entry edge, not a pose. Check it
                // before dedup so that a legitimate re-entry can complete a plan.
                if (now.surface[dest]==surface) return decode(path,depth);
                if (o.task==gnle::Task::Reach && o.cells[dest].station==o.target_station)
                    continue; // this task would already terminate on that entry
            } else {
                nextdir=(dir+(edge==1?3:1))%dirs;
            }
            if (depth>=limit) continue;
            const int next=dirs*dest+nextdir;
            if (w.seen[next]) continue;
            w.seen[next]=1;
            // Enqueue each of 100 poses at most once, including start.
            w.queue[tail++]={static_cast<std::uint8_t>(next),
                             static_cast<std::uint8_t>(depth),
                             static_cast<std::uint8_t>(path)};
        }
    }
    return {};
}

bool feasible(const gnle3::TerrainObs& now,int surface,int hand,bool mismatch,
              const gnle4::CellBelief& affected) {
    return propose(now,surface,hand,mismatch,affected,Hint::Recheck).length>0;
}
} // namespace gnle5
