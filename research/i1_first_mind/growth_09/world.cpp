#include "world.hpp"
#include <algorithm>
#include <cstdlib>
#include <queue>
#include <random>
#include <stdexcept>
#include <utility>

namespace gnle {
namespace {
constexpr int limit=128;
constexpr Pos axes[]={{0,-1},{1,0},{0,1},{-1,0}};
bool inside(const Layout& l,Pos p){return p.x>=0&&p.x<l.n&&p.y>=0&&p.y<l.n;}
int index(const Layout& l,Pos p){return p.y*l.n+p.x;}
bool walkable(const Layout& l,Pos p){return inside(l,p)&&l.cells[index(l,p)].wall==0;}
Pos ahead(Pos p,int d){return {p.x+axes[d].x,p.y+axes[d].y};}
bool known(Task t){return t==Task::Reach||t==Task::Pick||t==Task::Carry;}
bool known(Action a){return a==Action::Forward||a==Action::Left||a==Action::Right||a==Action::Pick||a==Action::Drop||a==Action::Stop;}

// Integer center-to-center ray. A wall itself is observable if no earlier
// cell blocks it. At an exact corner BOTH orthogonal side cells must be open.
// Out-of-bounds, occluded floor, and occluded wall have the same sentinel.
bool visible(const Layout& l,Pos p,Pos q){
    if(!inside(l,q)) return false;
    const int dx=std::abs(q.x-p.x),dy=std::abs(q.y-p.y);
    const int sx=(q.x>p.x)-(q.x<p.x),sy=(q.y>p.y)-(q.y<p.y);
    int ix=0,iy=0;
    while(ix<dx||iy<dy){
        const int cmp=(2*ix+1)*dy-(2*iy+1)*dx;
        if(cmp==0){
            if(!walkable(l,{p.x+sx,p.y})||!walkable(l,{p.x,p.y+sy}))return false;
            p.x+=sx;p.y+=sy;++ix;++iy;
        }else if(cmp<0){p.x+=sx;++ix;}
        else{p.y+=sy;++iy;}
        if((ix<dx||iy<dy)&&!walkable(l,p))return false;
    }
    return true;
}
Obs redacted(){Obs o{};o.cells.fill(Cell{-1,0,0});return o;}
std::vector<int> inventory(const Layout& l,int hand){
    std::vector<int> objects;
    for(const auto& c:l.cells) if(c.object) objects.push_back(c.object);
    if(hand) objects.push_back(hand);
    std::sort(objects.begin(),objects.end());
    return objects;
}
} // namespace

bool legal(const Layout& l){
    if((l.n!=7&&l.n!=9&&l.n!=11)||l.cells.size()!=static_cast<std::size_t>(l.n*l.n)
       ||!known(l.task)||!inside(l,l.start)||l.dir<0||l.dir>=4||l.target_object<0||l.target_station<0)return false;
    bool has_object=false,has_station=false;
    for(int y=0;y<l.n;++y)for(int x=0;x<l.n;++x){
        const auto& c=l.cells[index(l,{x,y})];
        if((c.wall!=0&&c.wall!=1)||c.object<0||c.station<0)return false;
        if((x==0||y==0||x==l.n-1||y==l.n-1)&&c.wall!=1)return false;
        if((c.wall&&(c.object||c.station))||(c.object&&c.station))return false;
        if(c.object>0&&c.object==l.target_object)has_object=true;
        if(c.station>0&&c.station==l.target_station)has_station=true;
    }
    const auto& s=l.cells[index(l,l.start)];
    if(s.wall||s.object||s.station)return false;
    return (l.task==Task::Reach||has_object)&&(l.task==Task::Pick||has_station);
}

Layout generate(Task t,std::uint64_t seed){
    if(!known(t))throw std::invalid_argument("unknown task");
    // One pass, no retries/rejection or solver-based selection. Two open work
    // areas meet at a single gate. Features are drawn without replacement on
    // either side. These are development layouts, not a natural-world sample.
    std::mt19937_64 r(seed);
    const int n=7+2*static_cast<int>(r()%3);
    Layout l{n,std::vector<Cell>(n*n),{0,0},0,t,0,0};
    const bool horizontal=(r()%2)!=0,start_low=(r()%2)!=0;
    const int fence=2+static_cast<int>(r()%(n-4));
    const int gate=1+static_cast<int>(r()%(n-2));
    std::vector<Pos> a,b;
    for(int y=0;y<n;++y)for(int x=0;x<n;++x){
        const int side=horizontal?y:x,along=horizontal?x:y;
        auto& c=l.cells[index(l,{x,y})];
        if(x==0||y==0||x==n-1||y==n-1||(side==fence&&along!=gate)){c.wall=1;continue;}
        if(side!=fence)(((side<fence)==start_low)?a:b).push_back({x,y});
    }
    auto shuffle=[&r](std::vector<Pos>& v){for(auto i=v.size();i>1;--i)std::swap(v[i-1],v[r()%i]);};
    shuffle(a);shuffle(b);
    auto take=[](std::vector<Pos>& v){const Pos p=v.back();v.pop_back();return p;};
    l.start=take(a);l.dir=static_cast<int>(r()%4);
    const int token=1+static_cast<int>(r()%2),station=1+static_cast<int>(r()%2);
    l.target_object=t==Task::Reach?0:token;
    l.target_station=t==Task::Pick?0:station;
    l.cells[index(l,take(b))].object=token;
    l.cells[index(l,take(a))].object=3-token;
    l.cells[index(l,take(t==Task::Carry?a:b))].station=station;
    l.cells[index(l,take(a))].station=3-station;
    return l;
}

std::uint64_t obs_hash(const Obs& o){
    std::uint64_t h=14695981039346656037ULL;
    auto word=[&h](int value){
        std::uint32_t w=static_cast<std::uint32_t>(value);
        for(int i=0;i<4;++i){h^=w&255u;h*=1099511628211ULL;w>>=8;}
    };
    for(const Cell& c:o.cells){word(c.wall);word(c.station);word(c.object);}
    word(o.dir);word(o.initial_dir);word(o.holding);word(o.remaining);
    word(static_cast<int>(o.task));word(o.target_object);word(o.target_station);
    return h;
}

World::World(Layout l,std::uint64_t who):owner_(who){
    if(!legal(l))throw std::invalid_argument("invalid initial layout");
    initial_=l.cells;inventory_=inventory(l,0);
    st_.pos=l.start;st_.dir=l.dir;st_.layout=std::move(l);
}
std::uint64_t World::owner()const{return owner_;}
int World::step()const{return st_.steps;}
State World::state()const{return st_;}

Obs World::observe()const{
    Obs o=redacted();const Layout& l=st_.layout;
    o.dir=st_.dir;o.initial_dir=l.dir;o.holding=st_.holding;o.remaining=limit-st_.steps;
    o.task=l.task;o.target_object=l.target_object;o.target_station=l.target_station;
    const Pos f=axes[o.dir],r=axes[(o.dir+1)%4];
    for(int u=-2;u<=2;++u)for(int v=-2;v<=2;++v){
        Pos p{st_.pos.x+u*f.x+v*r.x,st_.pos.y+u*f.y+v*r.y};
        if(visible(l,st_.pos,p))o.cells[(u+2)*5+(v+2)]=l.cells[index(l,p)];
    }
    return o;
}

Receipt World::apply(const Commit& c){
    if(c.owner!=owner_)return {c,false,false,false,redacted(),false};
    const Obs old=observe();
    if(st_.terminal||c.step!=st_.steps||!known(c.action)||c.observation!=obs_hash(old))
        return {c,false,st_.success,st_.terminal,old,false};
    auto& l=st_.layout;const Pos p=ahead(st_.pos,st_.dir);const bool open=walkable(l,p);
    bool moved=false;
    switch(c.action){
    case Action::Left: st_.dir=(st_.dir+3)%4;break;
    case Action::Right: st_.dir=(st_.dir+1)%4;break;
    case Action::Forward:
        if(open){st_.pos=p;moved=true;if(l.task==Task::Reach&&l.cells[index(l,p)].station==l.target_station)st_.success=true;}
        break;
    case Action::Pick:
        if(open&&!st_.holding){auto& x=l.cells[index(l,p)].object;if(x){st_.holding=x;x=0;if(l.task==Task::Pick&&st_.holding==l.target_object)st_.success=true;}}
        break;
    case Action::Drop:
        if(open&&st_.holding){auto& dest=l.cells[index(l,p)];if(!dest.object){dest.object=st_.holding;st_.holding=0;if(l.task==Task::Carry&&dest.object==l.target_object&&dest.station==l.target_station)st_.success=true;}}
        break;
    case Action::Stop: stopped_=true;break;
    }
    ++st_.steps;st_.terminal=st_.success||stopped_||st_.steps==limit;
    return {c,true,st_.success,st_.terminal,observe(),moved};
}

bool World::invariant()const{
    const auto& l=st_.layout;
    if(l.cells.size()!=initial_.size()||!walkable(l,st_.pos)||st_.holding<0||st_.dir<0||st_.dir>=4||st_.steps<0||st_.steps>limit)return false;
    bool delivered=false;
    for(std::size_t i=0;i<l.cells.size();++i){const auto& c=l.cells[i];
        if(c.wall!=initial_[i].wall||c.station!=initial_[i].station||c.object<0||(c.wall&&c.object))return false;
        if(l.task==Task::Carry&&c.station==l.target_station&&c.object==l.target_object)delivered=true;
    }
    const bool achieved=l.task==Task::Reach?l.cells[index(l,st_.pos)].station==l.target_station:
                        l.task==Task::Pick?st_.holding==l.target_object:delivered;
    return inventory(l,st_.holding)==inventory_&&st_.success==achieved&&st_.terminal==(st_.success||stopped_||st_.steps==limit);
}

int oracle(const Layout& l){
    if(!legal(l))return -1;
    // Exact BFS on the evaluator-only quotient (cell,orientation,holds target).
    // Tokens do not obstruct travel and every station starts token-free. An
    // optimal carry path never benefits from a distractor operation: after
    // the first target pickup it can retain that token for the same remaining
    // movements/turns up to its successful drop. Removing other manipulations
    // or blocked actions preserves legality and cannot increase cost.
    auto key=[&](Pos p,int d,bool hand){return (index(l,p)*4+d)*2+int(hand);};
    struct Node{Pos p;int d;bool hand;};
    std::queue<Node> q;std::vector<int> dist(l.n*l.n*8,-1);
    auto add=[&](Pos p,int d,bool hand,int n){int k=key(p,d,hand);if(dist[k]<0){dist[k]=n;q.push({p,d,hand});}};
    add(l.start,l.dir,false,0);
    while(!q.empty()){
        const auto n=q.front();q.pop();const int cost=dist[key(n.p,n.d,n.hand)]+1;if(cost>limit)continue;
        add(n.p,(n.d+3)%4,n.hand,cost);add(n.p,(n.d+1)%4,n.hand,cost);
        const Pos f=ahead(n.p,n.d);if(!walkable(l,f))continue;
        const Cell& c=l.cells[index(l,f)];
        if(l.task==Task::Reach&&c.station==l.target_station)return cost;
        if(l.task==Task::Pick&&c.object==l.target_object)return cost;
        if(l.task==Task::Carry){
            if(n.hand&&c.station==l.target_station)return cost;
            if(!n.hand&&c.object==l.target_object)add(n.p,n.d,true,cost);
        }
        add(f,n.d,n.hand,cost);
    }
    return -1;
}

// GNLE-07 — direct snapshot of mutable native continuations, no actions replayed.
namespace {
bool same_cell(const Cell& a,const Cell& b){
    return a.wall==b.wall&&a.object==b.object&&a.station==b.station;
}
bool same_goal_layout(const Layout& a,const Layout& b){
    return a.n==b.n&&a.start.x==b.start.x&&a.start.y==b.start.y&&a.dir==b.dir&&
           a.task==b.task&&a.target_object==b.target_object&&a.target_station==b.target_station;
}
bool possible_continuation(const State& st,const Layout& birth,bool stopped){
    if(stopped&&(st.steps==0||st.success))return false;
    if(st.steps==0){
        if(st.terminal||st.success||st.holding!=0||st.pos.x!=birth.start.x||
           st.pos.y!=birth.start.y||st.dir!=birth.dir)return false;
        for(std::size_t i=0;i<birth.cells.size();++i)
            if(st.layout.cells[i].object!=birth.cells[i].object)return false;
    }
    return true;
}
}
void World::write_continuation(gnle7::Writer& out,const Layout& birth)const{
    if(!legal(birth)||!same_goal_layout(st_.layout,birth)||
       initial_.size()!=birth.cells.size()||
       !std::equal(initial_.begin(),initial_.end(),birth.cells.begin(),same_cell)||
       inventory(birth,0)!=inventory_||!invariant()||!possible_continuation(st_,birth,stopped_))
        throw std::invalid_argument("invalid world conservation baseline or continuation");
    out.i32(st_.pos.x);out.i32(st_.pos.y);out.i32(st_.dir);out.i32(st_.holding);out.i32(st_.steps);
    out.boolean(st_.success);out.boolean(st_.terminal);out.boolean(stopped_);
    for(const auto& c:st_.layout.cells){
        if(c.object<0||c.object>2)throw std::invalid_argument("unsupported current object");
        out.u8(static_cast<std::uint8_t>(c.object));
    }
}
World World::read_continuation(gnle7::Reader& in,const Layout& birth,std::uint64_t owner){
    // Validated birth is the immutable source for walls, stations, target and
    // original inventory. A legal subsequent drop may put a token on a station.
    World w(birth,owner);
    auto& s=w.st_;
    s.pos.x=in.i32();s.pos.y=in.i32();s.dir=in.i32();s.holding=in.i32();s.steps=in.i32();
    s.success=in.boolean();s.terminal=in.boolean();w.stopped_=in.boolean();
    for(auto& c:s.layout.cells){
        c.object=in.u8();
        if(c.object>2)throw std::invalid_argument("invalid current object id");
    }
    if(s.holding<0||s.holding>2||!w.invariant()||!possible_continuation(s,birth,w.stopped_))
        throw std::invalid_argument("invalid native pose, held/current inventory or terminal state");
    return w;
}
} // namespace gnle
