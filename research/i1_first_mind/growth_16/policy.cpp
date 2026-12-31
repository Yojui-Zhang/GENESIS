#include "policy.hpp"
#include <array>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <stdexcept>

namespace gnle14 {
namespace {
bool same(Point a,Point b){return a.x==b.x&&a.y==b.y;}
bool label(const char* a,const char* b){return a&&std::strcmp(a,b)==0;}
bool token(int id){return id==1||id==2;}
int distance(Point a,Point b){return std::abs(a.x-b.x)+std::abs(a.y-b.y);}
bool same_opt(const std::optional<Point>& a,const std::optional<Point>& b){
    return bool(a)==bool(b)&&(!a||same(*a,*b));
}
struct Known {
    std::array<Point,2> at{},goal{};
    std::array<int,2> here{}; // OWN observed occupants at the two original goals
    Point body{};
};
bool read_known(const Carry& c,const Targets& original,Known& k){
    if(!original[0]||!original[1]||same(*original[0],*original[1]))return false;
    const auto scene=c.scene(); k.body=scene.body;
    for(int i=0;i<2;++i){
        if(!scene.object_seen[i]||c.item_at(scene.object[i])!=std::optional<int>(i+1))return false;
        k.at[i]=scene.object[i];k.goal[i]=*original[i];
        const auto seen=c.item_at(k.goal[i]);if(!seen||*seen<0||*seen>2)return false;
        k.here[i]=*seen;
        if(*seen&&(!scene.object_seen[*seen-1]||!same(scene.object[*seen-1],k.goal[i])))return false;
    }
    return !same(k.at[0],k.at[1]);
}
Decision stopped(Decision d,const char* status){d.status=status;return d;}
Decision propose(Decision d,const Known& k,int id,Point dest,int blocked,int n){
    d.status=blocked?"BUFFER":"DIRECT";d.id=id;d.from=k.at[id-1];d.to=dest;
    d.blocked_id=blocked;d.plan_len=n;
    if(blocked)d.blocked_target=k.goal[blocked-1];
    return d;
}
int nearest_first(const Known& k){return distance(k.body,k.at[1])<distance(k.body,k.at[0])?1:0;}

// B4 independently searches paid-transfer PRECONDITIONS, not native navigation.
// Up to 2 present sites + 2 original sites + 2 naturally available spare nominees;
// each state holds the distinct locations of TWO labeled objects. BFS has <=30 states.
struct Sites {
    std::array<Point,6> p{};int n=0;
    std::uint8_t add(Point q){
        for(int i=0;i<n;++i)if(same(p[i],q))return static_cast<std::uint8_t>(i);
        if(n>=int(p.size()))throw std::logic_error("GNLE14 more than six planning sites");
        p[n]=q;return static_cast<std::uint8_t>(n++);
    }
};
struct Node {std::uint8_t a=0,b=0,first_id=0,first_to=0,depth=0;};
struct Search {std::array<Node,30> q{};std::uint64_t seen=0;int head=0,tail=0;};
struct Path {int id=0,to=0,length=0;};
Path search(const Sites& sites,const std::array<std::uint8_t,2>& start,
            const std::array<std::uint8_t,2>& goal,int first){
    Search s;
    auto bit=[](int a,int b){return std::uint64_t{1}<<(6*a+b);};
    s.q[s.tail++]={start[0],start[1],0,0,0};s.seen=bit(start[0],start[1]);
    while(s.head<s.tail){
        const Node cur=s.q[s.head++];
        for(int order=0;order<2;++order){
            const int i=(first+order)%2;
            // Prefer this object's endpoint when macro depth ties, then site order.
            for(int j=-1;j<sites.n;++j){
                if(j==int(goal[i]))continue;
                const int dest=j<0?int(goal[i]):j;
                if(dest==cur.a||dest==cur.b)continue; // a paid changed move into an empty cell
                Node nx=cur;if(i==0)nx.a=static_cast<std::uint8_t>(dest);else nx.b=static_cast<std::uint8_t>(dest);
                if(s.seen&bit(nx.a,nx.b))continue;
                ++nx.depth;if(!cur.depth){nx.first_id=static_cast<std::uint8_t>(i+1);nx.first_to=static_cast<std::uint8_t>(dest);}
                if(nx.a==goal[0]&&nx.b==goal[1])return {nx.first_id,nx.first_to,nx.depth};
                s.seen|=bit(nx.a,nx.b);
                if(s.tail>=int(s.q.size()))throw std::logic_error("GNLE14 BFS bound violated");
                s.q[s.tail++]=nx;
            }
        }
    }
    return {};
}
Decision direct_search(const Carry& c,const Targets& original,const Known& k,const Decision& d,int remaining_events){
    Sites sites;std::array<std::uint8_t,2> start{},goal{};
    for(int i=0;i<2;++i)start[i]=sites.add(k.at[i]);
    for(int i=0;i<2;++i)goal[i]=sites.add(k.goal[i]);
    const int first=nearest_first(k);
    auto path=search(sites,start,goal,first);
    if(!path.id){
        // No access to the old staging location: neither commands nor sites from
        // the prefix are supplied. Nominees are independently obtained from own map.
        for(int j=0;j<2;++j){const int i=(first+j)%2;
            const auto spare=buffer_site(c,original,k.at[i]);if(spare)sites.add(*spare);
        }
        path=search(sites,start,goal,first);
    }
    if(!path.id)return stopped(d,"BLOCKED");
    if(path.length>remaining_events||2*path.length>c.view().remaining)return stopped(d,"INCOMPLETE");
    const auto dest=sites.p[path.to];const auto seen=c.item_at(dest);
    if(!seen)return stopped(d,"UNKNOWN");
    if(*seen||!known_empty_site(c,dest))return stopped(d,"BLOCKED");
    if(same(dest,k.goal[path.id-1]))return propose(d,k,path.id,dest,0,path.length);
    // Expose the independently found first temporary move and its current witness.
    // If no actual other original is occupied by that object, a temp is not qualified.
    for(int i=0;i<2;++i)if(i+1!=path.id&&k.here[i]==path.id&&same(k.goal[i],k.at[path.id-1])){
        if(k.here[0]==0||k.here[1]==0||same(dest,k.goal[0])||same(dest,k.goal[1]))break;
        return propose(d,k,path.id,dest,i+1,path.length);
    }
    return stopped(d,"BLOCKED");
}
Move reject(const char* why){Move m{};m.status=why;m.moved=false;return m;}
// Explicitly separate new bounded logical state from legacy Carry map, public codec,
// navigation and <=8 receipt memory. Include two proposals + forwarded proposal, local
// scene/projections, 625-bit streamed-map closure, nested scalar/copy allowance.
constexpr std::size_t shared_bound=3*sizeof(Decision)+sizeof(Known)+sizeof(gnle8::OwnScene)+
    sizeof(Move)+sizeof(Targets)+96+160;
constexpr std::size_t search_bound=shared_bound+sizeof(Sites)+sizeof(Search)+sizeof(Path)+24;
static_assert(shared_bound<=1024&&search_bound<=1024,"GNLE14 added logical workspace exceeds 1KiB");
}

bool Decision::actionable()const{return token(id)&&(label(status,"DIRECT")||label(status,"BUFFER"));}
std::size_t policy_workspace(int arm){return arm==3?shared_bound:arm==4?search_bound:0;}

Decision next_transfer(const Carry& c,const Targets& original,int arm,int remaining_events,bool active){
    Decision d;d.owner=c.owner();d.world=c.world();d.step=c.step();d.arm=arm;
    if(!active)return stopped(d,"NO_ACTIVE_GOAL");
    if(arm!=3&&arm!=4)return stopped(d,"UNKNOWN");
    if(c.pending()||c.view().holding)return stopped(d,"INCOMPLETE");
    Known k;if(!read_known(c,original,k))return stopped(d,"UNKNOWN");
    int unmet=0;for(int i=0;i<2;++i)unmet+=k.here[i]!=i+1;
    if(!unmet)return stopped(d,"COMPLETE"); // check endpoints even on the last legal step
    if(c.done()||remaining_events<unmet||remaining_events>8||c.view().remaining<2*unmet)
        return stopped(d,"INCOMPLETE");
    if(arm==4)return direct_search(c,original,k,d,remaining_events);

    // B3: pursue an unmet original with a satisfied empty-site prerequisite first.
    // Only if EVERY unmet endpoint is actually occupied do we derive a new subgoal.
    const int first=nearest_first(k);bool free_unreachable=false;
    for(int j=0;j<2;++j){const int i=(first+j)%2;
        if(k.here[i]!=0)continue;
        if(known_empty_site(c,k.goal[i]))return propose(d,k,i+1,k.goal[i],0,1);
        free_unreachable=true;
    }
    if(free_unreachable)return stopped(d,"BLOCKED");
    if(remaining_events<unmet+1||c.view().remaining<2*(unmet+1))return stopped(d,"INCOMPLETE");
    for(int i=0;i<2;++i){
        const int obstacle=k.here[i];if(obstacle==i+1||!token(obstacle))continue;
        if(!same(k.at[obstacle-1],k.goal[i]))return stopped(d,"UNKNOWN");
        const auto site=buffer_site(c,original,k.at[obstacle-1]);
        if(site)return propose(d,k,obstacle,*site,i+1,1);
    }
    return stopped(d,"BLOCKED");
}

Move apply_transfer(Carry& c,const Targets& original,const Decision& d,int remaining_events,
                    const Hooks& hooks,bool active){
    if(!active)return reject("NO_ACTIVE_GOAL");
    if(d.owner!=c.owner()||d.world!=c.world()||d.step!=c.step())return reject("STALE");
    if(!d.actionable()||!d.from||!d.to)return reject(d.actionable()?"UNKNOWN":d.status);
    if(c.pending()||c.view().holding||c.done()||remaining_events<=0||c.view().remaining<2)
        return reject("INCOMPLETE");
    const auto to=c.item_at(*d.to);if(!to)return reject("UNKNOWN");
    if(*to||!known_empty_site(c,*d.to))return reject("BLOCKED");
    const auto at=c.item_at(*d.from);if(!at)return reject("UNKNOWN");
    if(*at!=d.id)return reject("STALE");
    // Receipt controls may nominate an unknown/occupied buffer; the SAME guard above
    // refuses before Pick. Recompute the cheap proposal as well so a fabricated edit
    // to an apparently-empty spare, wrong original or stale dependency cannot dispatch.
    const Decision fresh=next_transfer(c,original,d.arm,remaining_events,active);
    if(!fresh.actionable())return reject(fresh.status);
    if(!label(fresh.status,d.status)||fresh.id!=d.id||fresh.blocked_id!=d.blocked_id||
       fresh.plan_len!=d.plan_len||!same_opt(fresh.from,d.from)||!same_opt(fresh.to,d.to)||
       !same_opt(fresh.blocked_target,d.blocked_target))return reject("STALE");
    Move r=perform_move(c,d.id,*d.to,hooks);
    if(r.moved&&(!same_opt(r.from,d.from)||!same_opt(r.to,d.to)||c.pending()||c.view().holding||
       c.item_at(*d.from)!=std::optional<int>(0)||c.item_at(*d.to)!=std::optional<int>(d.id)||
       c.step()<d.step+2))throw std::logic_error("GNLE14 completed relocation lacks physical endpoint evidence");
    return r;
}
} // namespace gnle14
