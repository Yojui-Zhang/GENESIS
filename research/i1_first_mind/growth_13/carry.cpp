#include "carry.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>

namespace gnle11 {
namespace {
using Action=gnle::Action;
using View=gnle8::PublicObs;
constexpr int N=CarryOwn::N,K=CarryOwn::K,R=N/2,H=128;
constexpr int DX[4]={0,1,0,-1},DY[4]={-1,0,1,0};
void need(bool b,const char* m){if(!b)throw std::invalid_argument(m);}
bool token(int v){return v==1||v==2;}
bool same(Point a,Point b){return a.x==b.x&&a.y==b.y;}
bool inside(Point p){return p.x>=-R&&p.x<=R&&p.y>=-R&&p.y<=R;}
int ix(Point p){return inside(p)?(p.y+R)*N+p.x+R:-1;}
Point xy(int i){return {i%N-R,i/N-R};}
Point plus(Point p,int d){return {p.x+DX[d],p.y+DY[d]};}
Point offset(Point p,int d,int f,int r){return {p.x+f*DX[d]+r*DX[(d+1)%4],p.y+f*DY[d]+r*DY[(d+1)%4]};}
bool eqcell(gnle::Cell a,gnle::Cell b){return a.wall==b.wall&&a.station==b.station&&a.object==b.object;}
bool eqview(const View& a,const View& b){
    return a.dir==b.dir&&a.initial_dir==b.initial_dir&&a.holding==b.holding&&a.remaining==b.remaining&&
           a.reference==b.reference&&a.surface==b.surface&&std::equal(a.cells.begin(),a.cells.end(),b.cells.begin(),eqcell);
}
void valid_view(const View& v){
    need(v.dir>=0&&v.dir<4&&v.initial_dir>=0&&v.initial_dir<4&&v.remaining>=0&&v.remaining<=H&&
         v.holding>=0&&v.holding<=2&&token(v.reference)&&v.cells[12].wall==0,"invalid public Carry body");
    for(int i=0;i<25;++i){auto c=v.cells[i];
        need(c.wall>=-1&&c.wall<=1&&c.station>=0&&c.station<=2&&c.object>=0&&c.object<=2&&
             (c.wall==0?(v.surface[i]>=0&&v.surface[i]<=2):(!c.station&&!c.object&&v.surface[i]==-1)),
             "invalid public Carry sight");
    }
}
// Explicit whitelist. Native task, target, success, full map, and checksums never enter CarryOwn.
View project(const gnle3::TerrainObs& n,int ref){
    View v;v.cells=n.base.cells;v.surface=n.surface;v.dir=n.base.dir;v.initial_dir=n.base.initial_dir;
    v.holding=n.base.holding;v.remaining=n.base.remaining;v.reference=ref;valid_view(v);return v;
}
bool action(Action a){return a==Action::Forward||a==Action::Left||a==Action::Right||
    a==Action::Pick||a==Action::Drop||a==Action::Stop;}
bool eqnative(const gnle::Commit& a,const gnle::Commit& b){
    return a.owner==b.owner&&a.step==b.step&&a.action==b.action&&a.observation==b.observation;
}
bool eqspot(const Spot& a,const Spot& b){
    return a.wall==b.wall&&a.station==b.station&&a.object==b.object&&a.terrain==b.terrain;
}
Spot spot(gnle::Cell c,int surface){return {std::int8_t(c.wall),std::int8_t(c.station),std::int8_t(c.object),std::int8_t(surface)};}
void ingest(CarryOwn& a,const View& v){
    for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){
        int k=(f+2)*5+r+2;if(v.cells[k].wall<0)continue; // no writing censored cells
        int i=ix(offset(a.body,v.dir,f,r));need(i>=0,"visible cell outside own map");
        auto incoming=spot(v.cells[k],v.surface[k]);auto& prior=a.map[i];
        need(prior.wall==-1||eqspot(prior,incoming),"observed change without own transfer");
        prior=incoming;
    }
    a.view=v;
}
gnle8::OwnScene sight(const CarryOwn& a){
    gnle8::OwnScene s{};s.body=a.body;s.heading=a.view.dir;s.reference_station=a.view.reference;
    for(int i=0;i<K;++i){const auto& c=a.map[i];if(c.wall!=0)continue;
        if(c.object){need(token(c.object)&&c.object!=a.view.holding&&!s.object_seen[c.object-1],"duplicate/stale token sight");
            s.object_seen[c.object-1]=true;s.object[c.object-1]=xy(i);}
        if(c.station==a.view.reference){need(!s.station_seen,"duplicate reference sight");s.station_seen=true;s.station=xy(i);}
    }
    return s;
}
// Shortest known-open cell paths, deterministic N/E/S/W, no hidden frontier, goal, or cost law.
// Fixed O(K) scratch; turn and entry still take separate real actions and charge actual costs.
struct Routes {
    std::array<std::int16_t,K> dist{},queue{};
    std::array<std::int8_t,K> first{};
    explicit Routes(const CarryOwn& a){
        dist.fill(-1);first.fill(-1);int z=ix(a.body);need(z>=0&&a.map[z].wall==0,"body not on known floor");
        int head=0,tail=0;queue[tail++]=std::int16_t(z);dist[z]=0;
        while(head<tail){int j=queue[head++];for(int d=0;d<4;++d){
            int i=ix(plus(xy(j),d));if(i<0||dist[i]>=0||a.map[i].wall!=0)continue;
            dist[i]=std::int16_t(dist[j]+1);first[i]=std::int8_t(j==z?d:first[j]);queue[tail++]=std::int16_t(i);
        }}
    }
};
Action align(int from,int to,Action on_axis){
    return from==to?on_axis:((to-from+4)%4==3?Action::Left:Action::Right);
}
struct Approach {int at=-1,face=-1;};
Approach approach(const Routes& r,Point p){
    Approach best;
    for(int face=0;face<4;++face){int i=ix(plus(p,(face+2)%4));
        if(i<0||r.dist[i]<0)continue;
        if(best.at<0||r.dist[i]<r.dist[best.at]||(r.dist[i]==r.dist[best.at]&&i<best.at))best={i,face};
    }
    return best;
}
std::optional<Action> to_front(const CarryOwn& a,const Routes& r,Point p,Action terminal){
    auto q=approach(r,p);if(q.at<0)return {};
    if(r.dist[q.at]==0)return align(a.view.dir,q.face,terminal);
    return align(a.view.dir,r.first[q.at],Action::Forward);
}
std::optional<Action> frontier(const CarryOwn& a,const Routes& r){
    int best=-1;
    for(int i=0;i<K;++i){if(r.dist[i]<=0)continue;
        bool exposes=false;for(int d=0;d<4;++d){int j=ix(plus(xy(i),d));if(j>=0&&a.map[j].wall==-1)exposes=true;}
        if(exposes&&(best<0||r.dist[i]<r.dist[best]))best=i; // map index breaks ties
    }
    if(best<0)return {};
    return align(a.view.dir,r.first[best],Action::Forward);
}
bool ordinary_site(const CarryOwn& a,Point p){
    int i=ix(p);return i>=0&&a.has_origin&&token(a.view.holding)&&!same(p,a.origin)&&
        a.map[i].wall==0&&!a.map[i].station&&!a.map[i].object;
}
gnle3::TerrainWorld born(std::uint64_t seed,bool swap,gnle3::Law law,std::uint64_t owner,std::uint64_t world){
    need(owner&&world,"zero owner/world binding");
    auto t=gnle3::generate(gnle::Task::Carry,seed); // one pass; not the old Pick generator
    if(swap){
        for(auto& c:t.base.cells)if(c.object){need(token(c.object),"unexpected object ID");c.object=3-c.object;}
        need(token(t.base.target_object),"unexpected native target");t.base.target_object=3-t.base.target_object;
    }
    gnle3::TerrainWorld w(std::move(t),law,owner);w.bind_world_id(world);return w;
}
// Actor-only receipt check. It uses no native goal, success, layout, law, hashes or routing state.
void accept(CarryOwn& a,const Paid& e){
    auto& v=a.view;const auto& n=e.next;const auto act=e.commit.action;
    need(!a.halted&&v.remaining>0&&a.owner==e.commit.owner&&a.world==e.commit.world&&
         H-v.remaining==e.commit.step&&gnle8::public_hash(v)==e.commit.observation&&
         n.remaining==v.remaining-1&&v.initial_dir==n.initial_dir&&v.reference==n.reference&&
         n.dir==(v.dir+(act==Action::Right?1:act==Action::Left?3:0))%4&&
         e.cost>=1&&e.cost<=6&&e.total==a.total+e.cost,"public receipt clock/identity/charge disagreement");
    const auto f=v.cells[17];bool open=f.wall==0;
    const bool moved=act==Action::Forward&&open;
    const bool picked=act==Action::Pick&&open&&!v.holding&&token(f.object);
    const bool dropped=act==Action::Drop&&open&&token(v.holding)&&!f.object;
    const int hand=picked?f.object:(dropped?0:v.holding);
    need(e.moved==moved&&e.picked==picked&&e.dropped==dropped&&
         e.picked_id==(picked?f.object:0)&&e.dropped_id==(dropped?v.holding:0)&&
         n.holding==hand&&e.halted==(act==Action::Stop||n.remaining==0)&&
         (moved?(v.surface[17]==n.surface[12]):e.cost==1),"public receipt physical effect disagreement");
    Point target=plus(a.body,v.dir);
    if(picked||dropped){
        need(n.cells[17].wall==0&&n.cells[17].station==f.station&&n.cells[17].object==(dropped?v.holding:0)&&
             n.surface[17]==v.surface[17],"hand/front post-observation disagreement");
        const int i=ix(target);need(i>=0&&eqspot(a.map[i],spot(f,v.surface[17])),"transfer before public sight");
        if(picked){need(!a.has_origin,"double ownership");a.origin=target;a.has_origin=true;}
        else{need(ordinary_site(a,target),"unqualified drop");a.origin={};a.has_origin=false;}
        a.map[i].object=std::int8_t(n.cells[17].object);
    }
    if(moved)a.body=target;
    a.total=e.total;a.halted=e.halted;ingest(a,n);(void)sight(a);
}
} // anonymous

Carry Carry::birth(std::uint64_t seed,int ref,bool swap,gnle3::Law law,std::uint64_t owner,std::uint64_t world){
    need(token(ref),"reference not 1/2");Carry c(born(seed,swap,law,owner,world));auto& a=c.own_;a.owner=owner;a.world=world;
    auto v=project(c.authority_.observe(),ref);need(v.remaining==H&&!v.holding&&c.authority_.invariant(),"bad fresh Carry");
    ingest(a,v);(void)sight(a);return c;
}
gnle8::OwnScene Carry::scene()const{return sight(own_);}
bool Carry::ready()const{return gnle8::complete(scene());}
std::optional<Point> Carry::held_origin()const{return own_.has_origin?std::optional<Point>(own_.origin):std::nullopt;}
std::optional<int> Carry::item_at(Point p)const{
    int i=ix(p);if(i<0||own_.map[i].wall<0)return {};
    return int(own_.map[i].object);
}
std::optional<Action> Carry::scout()const{
    if(pending()||done()||ready()||view().holding)return {};
    return frontier(own_,Routes(own_));
}
std::optional<Action> Carry::pursue(int id)const{
    if(pending()||done()||view().holding||!token(id))return {};
    auto s=scene();if(!s.object_seen[id-1])return {};
    const Routes route(own_);if(auto act=to_front(own_,route,s.object[id-1],Action::Pick))return act;
    return frontier(own_,route);
}
std::optional<Action> Carry::place(Point p)const{
    if(pending()||done()||!ordinary_site(own_,p))return {};
    return to_front(own_,Routes(own_),p,Action::Drop);
}
std::vector<Point> Carry::drop_sites()const{
    std::vector<Point> out;if(pending()||done()||!own_.has_origin||!view().holding)return out;
    const Routes route(own_);out.reserve(K);
    for(int i=0;i<K;++i){Point p=xy(i);if(ordinary_site(own_,p)&&approach(route,p).at>=0)out.push_back(p);}
    return out;
}
std::optional<Point> Carry::choose_drop(std::uint64_t frozen_draw)const{
    const auto sites=drop_sites();if(sites.empty())return {};return sites[frozen_draw%sites.size()];
}
void Carry::require_settled()const{need(!has_pending_,"pending Carry action: no settled checkpoint");}
gnle8::PublicCommit Carry::begin(Action a){
    require_settled();need(!done()&&view().remaining>0&&action(a),"expired or invalid Carry commitment");
    // Do not allow a successful native station delivery or return to the origin in this protocol.
    // A physically blocked Drop, or one attempted with an empty hand, remains payable (control).
    auto front=view().cells[17];if(a==Action::Drop&&view().holding&&front.wall==0&&!front.object)
        need(ordinary_site(own_,plus(own_.body,view().dir)),"out-of-scope destination");
    pending_commit_={owner(),world(),step(),gnle8::public_hash(view()),a};has_pending_=true;return pending_commit_;
}
gnle3::TerrainCommit Carry::native_commit_for_recorder()const{
    need(has_pending_&&authority_.owner()==owner()&&authority_.world_id()==world()&&
         authority_.total_cost()==cost(),"missing/bad physical binding before apply");
    const auto raw=authority_.observe();
    need(eqview(project(raw,view().reference),view())&&pending_commit_.owner==owner()&&
         pending_commit_.world==world()&&pending_commit_.step==step()&&
         pending_commit_.observation==gnle8::public_hash(view()),"commit/public view disagrees with authority");
    return {{owner(),step(),gnle::obs_hash(raw.base),pending_commit_.action},gnle3::obs_hash(raw)};
}
Paid Carry::finish(){
    const auto n=native_commit_for_recorder();const auto r=authority_.apply(n);
    need(r.base.accepted&&eqnative(n.base,r.base.commit)&&eqnative(n.base,r.commit.base)&&
         n.observation==r.commit.observation&&r.total==authority_.total_cost()&&authority_.invariant(),
         "native receipt/accounting rejected: stop, never retry");
    Paid e{};e.commit=pending_commit_;e.next=project(r.next,view().reference);e.moved=r.base.moved;
    const auto pre=view().holding,post=e.next.holding;
    e.picked=e.commit.action==Action::Pick&&pre==0&&token(post);e.picked_id=e.picked?post:0;
    e.dropped=e.commit.action==Action::Drop&&token(pre)&&!post;e.dropped_id=e.dropped?pre:0;
    e.halted=r.base.terminal;e.cost=r.cost;e.total=r.total;
    // Unreachable in this admitted protocol: no station delivery; never mask a real stop.
    need(!r.base.success&&eqview(e.next,project(authority_.observe(),view().reference)),"unexpected native goal or view divergence");
    accept(own_,e);has_pending_=false;pending_commit_={};return e;
}

namespace {
constexpr std::uint32_t OwnMagic=0x31414347u; // "GCA1", independent of old actor formats
void write_point(gnle7::Writer& w,Point p){w.i32(p.x);w.i32(p.y);}
Point read_point(gnle7::Reader& r){Point p{};p.x=r.i32();p.y=r.i32();return p;}
std::array<std::int8_t,121> saved_surfaces(const gnle7::Bytes& b,int dimension){
    // Restore-time rejection only. Native v1 export_state is validated FIRST by its own decoder.
    // Read its terrain column to reject a changed historical own surface, never supply it to a planner.
    gnle7::Reader r(b);need(r.u32()==1,"terrain codec changed");(void)r.u64();(void)r.u64();
    for(int i=0;i<14;++i)(void)r.i32(); // total, nonmoves, entry counts (6), native law (6)
    need(r.i32()==dimension,"world dimension inconsistent");
    for(int i=0;i<6;++i)(void)r.i32(); // start xy, initial dir, task, target object/station
    std::array<std::int8_t,121> out{};
    for(int i=0;i<dimension*dimension;++i){
        (void)r.u8();(void)r.u8();(void)r.u8();out[i]=std::int8_t(int(r.u8())-1);
    }
    return out;
}
void validate_loaded(const CarryOwn& a,const gnle3::TerrainWorld& w,const gnle7::Bytes& packed){
    const auto st=w.state();const int n=st.layout.n;const auto surfaces=saved_surfaces(packed,n);
    need(w.invariant()&&w.owner()==a.owner&&w.world_id()==a.world&&w.total_cost()==a.total&&
         st.layout.task==gnle::Task::Carry&&!st.success&&st.terminal==a.halted&&
         st.steps==H-a.view.remaining&&st.dir==a.view.dir&&st.holding==a.view.holding&&
         st.layout.dir==a.view.initial_dir&&same(a.body,{st.pos.x-st.layout.start.x,st.pos.y-st.layout.start.y}),
         "settled owner/world/time/pose/hand/cost mismatch");
    std::array<int,3> stations{},objects{};
    for(int i=0;i<K;++i){const Spot s=a.map[i];const Point p=xy(i);
        if(s.wall==-1){need(!s.station&&!s.object&&s.terrain==-1,"noncanonical unobserved cell");continue;}
        need((s.wall==0||s.wall==1)&&s.station>=0&&s.station<=2&&s.object>=0&&s.object<=2&&
             (s.wall?(!s.station&&!s.object&&s.terrain==-1):s.terrain>=0&&s.terrain<=2)&&
             !(s.object&&s.station),"invalid remembered marker");
        int x=p.x+st.layout.start.x,y=p.y+st.layout.start.y;
        need(x>=0&&x<n&&y>=0&&y<n,"remembered cell outside real world");
        int z=y*n+x;need(eqspot(s,spot(st.layout.cells[z],surfaces[z])),
              "remembered cell not current after actual transfer");
        if(s.station)need(++stations[s.station]==1,"repeated station");
        if(s.object)need(s.object!=st.holding&&++objects[s.object]==1,"repeated/held grid token");
    }
    need(a.has_origin==bool(st.holding),"missing or surplus own Pick origin");
    if(a.has_origin){int i=ix(a.origin);need(i>=0&&a.map[i].wall==0&&!a.map[i].station&&!a.map[i].object,
            "held origin is not an observed vacated cell");}
    else need(same(a.origin,{}),"inactive origin not canonical");
    for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){int j=(f+2)*5+r+2;if(a.view.cells[j].wall<0)continue;
        int z=ix(offset(a.body,a.view.dir,f,r));need(z>=0&&eqspot(a.map[z],spot(a.view.cells[j],a.view.surface[j])),
            "settled map omits or contradicts current view");}
    (void)sight(a);
}
} // anonymous
Carry::Bytes Carry::world_bytes()const{
    require_settled();auto b=authority_.export_state(world());need(b.size()<=WorldWireLimit,"world checkpoint cap");return b;
}
Carry::Bytes Carry::actor_bytes()const{
    require_settled();const auto& a=own_;gnle7::Writer w;w.bytes.reserve(ActorWireLimit);
    w.u32(OwnMagic);w.u32(1);w.u64(owner());w.u64(world());w.u8(std::uint8_t(view().reference));
    write_point(w,a.body);w.boolean(a.has_origin);write_point(w,a.origin);w.boolean(a.halted);
    w.i32(a.total);w.i32(step());w.u8(std::uint8_t(view().dir));w.u8(std::uint8_t(view().initial_dir));
    w.u8(std::uint8_t(view().holding));w.u64(gnle8::public_hash(view()));
    for(const auto s:a.map){w.u8(std::uint8_t(s.wall+1));w.u8(std::uint8_t(s.station));
        w.u8(std::uint8_t(s.object));w.u8(std::uint8_t(s.terrain+1));}
    need(w.bytes.size()<=ActorWireLimit,"actor checkpoint cap");return std::move(w.bytes);
}
Carry Carry::restore(const Bytes& wb,const Bytes& ab,std::uint64_t owner,std::uint64_t world){
    need(owner&&world&&wb.size()<=WorldWireLimit&&ab.size()<=ActorWireLimit,"checkpoint/identity out of budget");
    Carry c(gnle3::TerrainWorld::restore_state(wb,world,owner));gnle7::Reader r(ab);
    need(r.u32()==OwnMagic&&r.u32()==1&&r.u64()==owner&&r.u64()==world,"actor codec/version/identity");
    auto& a=c.own_;a.owner=owner;a.world=world;int ref=r.u8();need(token(ref),"bad reference");
    a.body=read_point(r);a.has_origin=r.boolean();a.origin=read_point(r);a.halted=r.boolean();
    need(inside(a.body)&&inside(a.origin),"stored relative coordinates out of range");
    a.total=r.i32();int step=r.i32(),d=r.u8(),initial=r.u8(),hand=r.u8();auto pub=r.u64();
    for(auto& s:a.map){int wall=int(r.u8())-1,station=r.u8(),object=r.u8(),terrain=int(r.u8())-1;
        need(wall>=-1&&wall<=1&&station<=2&&object<=2&&terrain>=-1&&terrain<=2,"packed marker out of range");
        s=Spot{std::int8_t(wall),std::int8_t(station),std::int8_t(object),std::int8_t(terrain)};}
    r.end();a.view=project(c.authority_.observe(),ref);need(c.step()==step&&a.view.dir==d&&a.view.initial_dir==initial&&
         a.view.holding==hand&&gnle8::public_hash(a.view)==pub,"settled public view changed");
    validate_loaded(a,c.authority_,wb);return c;
}
static_assert(sizeof(Spot)==4,"fixed actor map unexpectedly widened");
static_assert(sizeof(CarryOwn)+sizeof(Routes)+CarryOwn::K*sizeof(Point)+2*sizeof(View)+
              2*Carry::ActorWireLimit+1024<=Carry::ActorBudget,"actor routing/checkpoint budget");
} // namespace gnle11
