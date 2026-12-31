#include "terrain.hpp"
#include <algorithm>
#include <functional>
#include <limits>
#include <queue>
#include <random>
#include <stdexcept>
#include <tuple>
#include <unordered_map>
#include <utility>

namespace gnle3 {
namespace {
constexpr int HORIZON=128, INF=std::numeric_limits<int>::max()/4;
constexpr int DX[4]={0,1,0,-1}, DY[4]={-1,0,1,0};
constexpr std::uint64_t GATE_DOMAIN=0x14c7db9e6f31a258ULL;
constexpr std::uint64_t PATCH_DOMAIN=0xad58b2316ce4970fULL;
bool valid_law(const Law& k){
    for(const auto& row:k)for(int v:row)if(v<1||v>6)return false;
    return true;
}
int neighbor(const gnle::Layout& l,int p,int d){
    if(p<0||p>=l.n*l.n)return -1;
    int x=p%l.n+DX[d],y=p/l.n+DY[d];
    if(x<0||x>=l.n||y<0||y>=l.n||l.cells[y*l.n+x].wall)return -1;
    return y*l.n+x;
}
} // namespace

Law law(int life){
    static constexpr Law values[4]={
        {{{1,3,6},{6,2,4}}}, {{{5,1,3},{2,6,3}}},
        {{{3,6,1},{3,1,6}}}, {{{2,2,5},{5,1,1}}}
    };
    if(life<0||life>=4)throw std::out_of_range("unknown terrain lifetime");
    return values[life];
}
bool legal(const TerrainLayout& l){
    if(!gnle::legal(l.base)||l.surface.size()!=l.base.cells.size())return false;
    for(std::size_t i=0;i<l.surface.size();++i){
        int v=l.surface[i];
        if(l.base.cells[i].wall ? v!=-1 : (v<0||v>2))return false;
    }
    return true;
}
TerrainLayout generate(gnle::Task task,std::uint64_t seed){
    TerrainLayout l{gnle::generate(task,seed),{}};
    int n=l.base.n;
    // The original board has one straight interior fence, exactly one gap.
    // All its walled cells are originally empty. Draw exactly one extra gate.
    std::vector<int> fence;
    int matches=0;
    for(int orient=0;orient<2;++orient)for(int a=2;a<=n-3;++a){
        std::vector<int> w;
        for(int b=1;b<n-1;++b){
            int p=orient?a*n+b:b*n+a;
            if(l.base.cells[p].wall)w.push_back(p);
        }
        if(static_cast<int>(w.size())==n-3){++matches;fence=std::move(w);}
    }
    if(matches!=1||fence.empty())throw std::logic_error("base fence contract changed");
    std::mt19937_64 gate(seed^GATE_DOMAIN);
    l.base.cells[fence[gate()%fence.size()]].wall=0;
    std::vector<int> free;std::queue<int> q;
    l.surface.assign(n*n,-1);
    for(int i=0;i<n*n;++i)if(!l.base.cells[i].wall)free.push_back(i);
    if(free.size()<3)throw std::logic_error("three different centers required");
    // Uniform-index modulo draw, fixed three swaps without retry; the tiny
    // modulo bias of uint64 range is not claimed to be perfectly uniform.
    std::mt19937_64 patch(seed^PATCH_DOMAIN);
    for(unsigned i=0;i<3;++i){
        std::size_t j=i+patch()%(free.size()-i);
        std::swap(free[i],free[j]);int p=free[i];l.surface[p]=static_cast<int>(i);q.push(p);
    }
    while(!q.empty()){
        int p=q.front();q.pop();
        for(int d=0;d<4;++d){
            int r=neighbor(l.base,p,d);
            if(r>=0&&l.surface[r]==-1){l.surface[r]=l.surface[p];q.push(r);}
        }
    }
    if(!legal(l))throw std::logic_error("bad generated terrain; no redraw");
    return l;
}
std::uint64_t obs_hash(const TerrainObs& o){
    std::uint64_t h=gnle::obs_hash(o.base);
    for(int s:o.surface){
        std::uint32_t w=static_cast<std::uint32_t>(s);
        for(int j=0;j<4;++j){h^=w&255U;h*=1099511628211ULL;w>>=8;}
    }
    return h;
}
TerrainWorld::TerrainWorld(TerrainLayout l,Law k,std::uint64_t id):
    layout_(std::move(l)),law_(k),world_(layout_.base,id){
    if(!legal(layout_)||!valid_law(law_))throw std::invalid_argument("invalid terrain or movement law");
}
TerrainObs TerrainWorld::project(const gnle::Obs& b,gnle::Pos pos)const{
    TerrainObs o{b,{}};o.surface.fill(-1);
    int fd=b.dir,rd=(fd+1)%4,n=layout_.base.n;
    for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){
        int i=(f+2)*5+r+2;
        if(b.cells[i].wall!=0)continue;
        int x=pos.x+f*DX[fd]+r*DX[rd],y=pos.y+f*DY[fd]+r*DY[rd];
        if(x<0||x>=n||y<0||y>=n)throw std::logic_error("visible floor outside board");
        o.surface[i]=layout_.surface.at(y*n+x);
    }
    return o;
}
TerrainObs TerrainWorld::observe()const{return project(world_.observe(),world_.state().pos);}
gnle::State TerrainWorld::state()const{return world_.state();}
int TerrainWorld::total_cost()const{return total_;}
std::uint64_t TerrainWorld::owner()const{return world_.owner();}
TerrainReceipt TerrainWorld::apply(const TerrainCommit& c){
    if(c.base.owner!=world_.owner()){
        auto r=world_.apply(c.base);TerrainObs n{r.next,{}};n.surface.fill(-1);
        return {c,r,n,0,0}; // original also redacts flags/Obs; no owner expense exposed
    }
    auto old=world_.state();
    TerrainObs prior=project(world_.observe(),old.pos);
    if(c.observation!=obs_hash(prior)){
        gnle::Receipt r{c.base,false,old.success,old.terminal,prior.base,false};
        return {c,r,prior,0,total_};
    }
    auto r=world_.apply(c.base); // checks original owner/operation/step/base checksum/terminal
    if(!r.accepted)return {c,r,prior,0,total_};
    const auto pos=world_.state().pos;
    TerrainObs next=project(r.next,pos);
    int cost=1;
    if(r.moved){
        if(c.base.action!=gnle::Action::Forward||prior.surface[17]!=next.surface[12])
            throw std::logic_error("native motion disagrees with observed entry");
        const int hand=old.holding!=0,t=next.surface[12];
        cost=law_.at(hand).at(t);++entries_.at(hand).at(t);
    }else ++nonmoves_;
    total_+=cost;
    return {c,r,next,cost,total_};
}
bool TerrainWorld::invariant()const{
    int charged=nonmoves_,actions=nonmoves_;
    for(int h=0;h<2;++h)for(int t=0;t<3;++t){
        actions+=entries_[h][t];charged+=law_[h][t]*entries_[h][t];
    }
    return world_.invariant()&&actions==world_.step()&&charged==total_&&
           total_>=actions&&total_<=6*actions;
}

namespace {
// The geometric minimum is independent of expense. On a shortest-step path
// no distractor/parking action can occur: delete it while keeping the same
// movements/turns, target pickup and final delivery. Tokens never block motion.
int best_geometric_cost(const TerrainLayout& t,const Law& k,int steps){
    const auto& l=t.base;const int N=l.n*l.n;
    auto key=[](int p,int d,int h){return (p*4+d)*2+h;};
    std::vector<int> a(N*8,INF),b(N*8,INF);int best=INF;
    a[key(l.start.y*l.n+l.start.x,l.dir,0)]=0;
    for(int s=1;s<=steps;++s){
        std::fill(b.begin(),b.end(),INF);
        auto relax=[&](int p,int d,int h,int v){int& old=b[key(p,d,h)];if(v<old)old=v;};
        auto goal=[&](int v){if(s!=steps)throw std::logic_error("geometric oracle mismatch");best=std::min(best,v);};
        for(int p=0;p<N;++p)for(int d=0;d<4;++d)for(int h=0;h<2;++h){
            int c=a[key(p,d,h)];if(c==INF)continue;
            relax(p,(d+1)%4,h,c+1);relax(p,(d+3)%4,h,c+1);
            int q=neighbor(l,p,d);if(q<0)continue;
            const auto& cell=l.cells[q];int moved=c+k[h][t.surface[q]];
            if(l.task==gnle::Task::Reach&&cell.station==l.target_station)goal(moved);
            else relax(q,d,h,moved);
            if(l.task==gnle::Task::Pick&&cell.object==l.target_object)goal(c+1);
            if(l.task==gnle::Task::Carry){
                if(h&&cell.station==l.target_station)goal(c+1);
                if(!h&&cell.object==l.target_object)relax(p,d,1,c+1);
            }
        }
        a.swap(b);
    }
    return best;
}

// Optimistic distance on (cell,facing): a relaxation may use the cheaper of
// the two hand contexts on EACH movement. Turning and mandatory manipulation
// are still charged. This affects queue order and admissible pruning only.
struct Lower {
    const TerrainLayout& t;const Law& k;int ncell,station;
    std::vector<int> finish;
    std::vector<std::vector<int>> fetch;
    Lower(const TerrainLayout& t_,const Law& k_,int s):t(t_),k(k_),ncell(t_.base.n*t_.base.n),station(s),fetch(ncell){
        if(t.base.task==gnle::Task::Pick)return;
        finish.assign(4*ncell,INF);
        for(int p=0;p<ncell;++p)if(!t.base.cells[p].wall)for(int d=0;d<4;++d){
            if(t.base.task==gnle::Task::Reach&&p==station)finish[4*p+d]=0;
            if(t.base.task==gnle::Task::Carry&&neighbor(t.base,p,d)==station)finish[4*p+d]=1;
        }
        reverse_search(finish);
    }
    void reverse_search(std::vector<int>& v)const{
        using Pair=std::pair<int,int>;
        std::priority_queue<Pair,std::vector<Pair>,std::greater<Pair>> pq;
        for(int i=0;i<static_cast<int>(v.size());++i)if(v[i]<INF)pq.push({v[i],i});
        auto relax=[&](int i,int c){if(c<v[i]){v[i]=c;pq.push({c,i});}};
        while(!pq.empty()){
            auto top=pq.top();pq.pop();const int c=top.first,u=top.second;
            if(c!=v[u])continue;
            const int p=u/4,d=u%4;
            relax(4*p+(d+1)%4,c+1);relax(4*p+(d+3)%4,c+1);
            const int prev=neighbor(t.base,p,(d+2)%4);
            if(prev>=0){int s=t.surface[p];relax(4*prev+d,c+std::min(k[0][s],k[1][s]));}
        }
    }
    int get(int u,int target,bool held_other){
        if(t.base.task==gnle::Task::Reach||target==ncell)return finish[u];
        auto& v=fetch[target];
        if(v.empty()){
            v.assign(4*ncell,INF);
            for(int p=0;p<ncell;++p)if(!t.base.cells[p].wall)for(int d=0;d<4;++d){
                if(neighbor(t.base,p,d)==target){
                    const int tail=t.base.task==gnle::Task::Pick?0:finish[4*p+d];
                    if(tail<INF)v[4*p+d]=1+tail;
                }
            }
            reverse_search(v);
        }
        // A different held token must actually be put down before receiving target.
        return v[u]==INF?INF:v[u]+int(held_other);
    }
};

// Actual unconstrained goal cost, certified only if some minimizing path also
// obeys the original 128-action horizon. One label per complete physical state
// in lexicographic (cost,steps) order suffices for this question. The geometric
// path is an initial lawful upper bound and already has a horizon witness.
int weighted(const TerrainLayout& t,const Law& k,int geom_steps,int geom_cost,
             std::array<int,2> objects,int station){
    const auto& l=t.base;const int N=l.n*l.n,held=N;
    const int ti=l.target_object==2?1:0;
    Lower lb(t,k,station);
    using Label=std::pair<int,int>; // actual (cost,steps)
    Label best{geom_cost,geom_steps};
    // (cost+lower_bound, elapsed steps, cost, pose, object1,object2).
    using Item=std::tuple<int,int,int,int,int,int>;
    std::priority_queue<Item,std::vector<Item>,std::greater<Item>> pq;
    std::unordered_map<int,Label> known;
    auto key=[&](int u,int a,int b){return (u*(N+1)+a)*(N+1)+b;};
    constexpr int PUSH_LIMIT=250000;
    int pushes=0;bool exhausted=false;
    auto useful=[&](int f,int elapsed){
        // With a known <=128 witness equal-cost alternatives cannot change
        // min_cost. Otherwise equal-cost labels could still certify a shorter
        // minimizer, so retain every one capable of improving best.second.
        return f<best.first||(f==best.first&&best.second>HORIZON&&elapsed<best.second);
    };
    auto add=[&](int u,int a,int b,int c,int steps){
        if(exhausted||c>=best.first)return; // nonterminal; at least one positive action remains
        int kk=key(u,a,b);
        Label val{c,steps};auto old=known.find(kk);
        if(old!=known.end()&&old->second<=val)return;
        int target=ti?b:a,other=ti?a:b;
        int h=lb.get(u,target,other==held);
        if(h==INF||!useful(c+h,steps))return;
        if(pushes==PUSH_LIMIT){exhausted=true;return;}
        ++pushes;known[kk]=val;pq.emplace(c+h,steps,c,u,a,b);
    };
    add(4*(l.start.y*l.n+l.start.x)+l.dir,objects[0],objects[1],0,0);
    while(!pq.empty()&&!exhausted){
        auto [f,s,c,u,a,b]=pq.top();pq.pop();
        if(!useful(f,s))break; // future keys have >= f and >= s within that f
        auto it=known.find(key(u,a,b));if(it==known.end()||it->second!=Label{c,s})continue;
        int p=u/4,d=u%4;
        add(4*p+(d+1)%4,a,b,c+1,s+1);add(4*p+(d+3)%4,a,b,c+1,s+1);
        int q=neighbor(l,p,d);if(q<0)continue;
        bool holding=(a==held||b==held);
        auto winner=[&](int nc){best=std::min(best,Label{nc,s+1});};
        int moved=c+k[holding?1:0][t.surface[q]];
        if(l.task==gnle::Task::Reach&&q==station)winner(moved);
        else add(4*q+d,a,b,moved,s+1);
        if(!holding&&(q==a||q==b)){
            int which=q==a?0:1;
            if(l.task==gnle::Task::Pick&&which==ti)winner(c+1);
            else add(u,which==0?held:a,which==1?held:b,c+1,s+1);
        }
        if(holding&&q!=a&&q!=b){
            int which=a==held?0:1;
            if(l.task==gnle::Task::Carry&&which==ti&&q==station)winner(c+1);
            else add(u,which==0?q:a,which==1?q:b,c+1,s+1);
        }
        // Illegal/blocked actions, idle-like no-op and voluntary Stop cannot
        // improve any success path: they cost >0, change no pose/token, or end it.
    }
    return !exhausted&&best.second<=HORIZON?best.first:-1;
}
} // namespace

Structural structural(const TerrainLayout& t,const Law& k){
    if(!legal(t)||!valid_law(k))return {-1,-1,-1};
    const auto& l=t.base;std::array<int,2> objects{{-1,-1}},stations{{-1,-1}};
    for(int i=0;i<static_cast<int>(l.cells.size());++i){
        int o=l.cells[i].object,s=l.cells[i].station;
        if(o){if(o<1||o>2||objects[o-1]!=-1)return {-1,-1,-1};objects[o-1]=i;}
        if(s){if(s<1||s>2||stations[s-1]!=-1)return {-1,-1,-1};stations[s-1]=i;}
    }
    if(objects[0]<0||objects[1]<0||stations[0]<0||stations[1]<0||
       l.target_station>2||l.target_object>2)return {-1,-1,-1};
    int steps=gnle::oracle(l);
    if(steps<1||steps>HORIZON)return {-1,-1,-1};
    int cost=best_geometric_cost(t,k,steps);
    if(cost==INF)return {steps,-1,-1};
    int station=l.target_station?stations[l.target_station-1]:-1;
    return {steps,cost,weighted(t,k,steps,cost,objects,station)};
}

// GNLE-07 canonical LE research schema. No seed, oracle, history replay, or actor data.
namespace {
constexpr std::uint32_t persistent_world_version=1;
bool snapshot_birth(const TerrainLayout& l,const Law& k){
    if(!legal(l))return false;
    bool stable=false;for(int i=0;i<4;++i)if(law(i)==k)stable=true;
    if(!stable)return false;
    const auto& b=l.base;
    std::array<int,3> tokens{},stations{};
    for(const auto& c:b.cells){
        if(c.object<0||c.object>2||c.station<0||c.station>2)return false;
        ++tokens[c.object];++stations[c.station];
    }
    if(tokens[1]!=1||tokens[2]!=1||stations[1]!=1||stations[2]!=1)return false;
    const bool token=b.target_object>=1&&b.target_object<=2;
    const bool station=b.target_station>=1&&b.target_station<=2;
    if(b.task==gnle::Task::Reach)return b.target_object==0&&station;
    if(b.task==gnle::Task::Pick)return token&&b.target_station==0;
    return b.task==gnle::Task::Carry&&token&&station;
}
bool snapshot_counts(int total,int nonmoves,const Law& entries){
    if(total<0||total>6*HORIZON||nonmoves<0||nonmoves>HORIZON)return false;
    for(const auto& row:entries)for(int v:row)if(v<0||v>HORIZON)return false;
    return true;
}
}
void TerrainWorld::bind_world_id(std::uint64_t id){
    if(!id||world_id_!=0||world_.step()!=0)
        throw std::invalid_argument("world identity must bind once at birth");
    world_id_=id;
}
gnle7::Bytes TerrainWorld::export_state(std::uint64_t world_id)const{
    if(!world_id_||world_id!=world_id_)
        throw std::invalid_argument("expected world identity disagrees with physical binding");
    if(!snapshot_birth(layout_,law_)||!snapshot_counts(total_,nonmoves_,entries_)||!invariant())
        throw std::invalid_argument("invalid terrain world to save");
    const auto& b=layout_.base;gnle7::Writer out;
    out.u32(persistent_world_version);out.u64(world_id_);out.u64(world_.owner());
    out.i32(total_);out.i32(nonmoves_);
    for(const auto& row:entries_)for(int v:row)out.i32(v);
    for(const auto& row:law_)for(int v:row)out.i32(v);
    out.i32(b.n);out.i32(b.start.x);out.i32(b.start.y);out.i32(b.dir);
    out.i32(static_cast<int>(b.task));out.i32(b.target_object);out.i32(b.target_station);
    for(std::size_t i=0;i<b.cells.size();++i){
        const auto& c=b.cells[i];out.u8(static_cast<std::uint8_t>(c.wall));
        out.u8(static_cast<std::uint8_t>(c.station));out.u8(static_cast<std::uint8_t>(c.object));
        out.u8(static_cast<std::uint8_t>(layout_.surface[i]+1));
    }
    world_.write_continuation(out,b);
    return std::move(out.bytes);
}
TerrainWorld TerrainWorld::restore_state(const gnle7::Bytes& bytes,std::uint64_t expected_world_id,
                                         std::uint64_t expected_owner){
    gnle7::Reader r(bytes);
    if(r.u32()!=persistent_world_version||r.u64()!=expected_world_id||r.u64()!=expected_owner)
        throw std::invalid_argument("world version or binding mismatch");
    int total=r.i32();int nonmoves=r.i32();Law entries{},k{};
    for(auto& row:entries)for(int& v:row)v=r.i32();
    for(auto& row:k)for(int& v:row)v=r.i32();
    if(!snapshot_counts(total,nonmoves,entries))throw std::invalid_argument("invalid cost counters");
    TerrainLayout l{};auto& b=l.base;b.n=r.i32();
    if(b.n!=7&&b.n!=9&&b.n!=11)throw std::invalid_argument("invalid board dimension");
    const auto cells=static_cast<std::size_t>(b.n*b.n);
    if(bytes.size()!=127+5*cells)throw std::invalid_argument("invalid world payload length");
    b.start.x=r.i32();b.start.y=r.i32();b.dir=r.i32();int task=r.i32();
    if(task<0||task>2)throw std::invalid_argument("invalid task");
    b.task=static_cast<gnle::Task>(task);b.target_object=r.i32();b.target_station=r.i32();
    b.cells.resize(cells);l.surface.resize(cells);
    for(std::size_t i=0;i<cells;++i){
        auto& c=b.cells[i];c.wall=r.u8();c.station=r.u8();c.object=r.u8();l.surface[i]=int(r.u8())-1;
    }
    if(!snapshot_birth(l,k))throw std::invalid_argument("invalid birth inventory, terrain or stable law");
    TerrainWorld result(std::move(l),k,expected_owner);
    result.bind_world_id(expected_world_id);
    result.world_=gnle::World::read_continuation(r,result.layout_.base,expected_owner);
    r.end();
    result.total_=total;result.nonmoves_=nonmoves;result.entries_=entries;
    if(!result.invariant())throw std::invalid_argument("step, entry count or movement charge contradiction");
    return result;
}
} // namespace gnle3
