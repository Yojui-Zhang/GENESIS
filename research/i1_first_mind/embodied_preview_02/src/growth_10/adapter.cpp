#include "adapter.hpp"
#include <cstdlib>
#include <stdexcept>
#include <utility>

namespace gnle8 {
namespace {
using gnle::Action; using gnle::Cell; using gnle::Pos;
constexpr int H=128;
constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
bool same(Pos a,Pos b){return a.x==b.x&&a.y==b.y;}
bool before_xy(Pos a,Pos b){return a.x!=b.x?a.x<b.x:a.y<b.y;}
int md(Pos a,Pos b){return std::abs(a.x-b.x)+std::abs(a.y-b.y);}
bool token(int a){return a==1||a==2;}
bool allowed(Action a){return a==Action::Forward||a==Action::Right||a==Action::Left||
                              a==Action::Pick||a==Action::Stop;}
void invariant(bool test,const char* message){if(!test)throw std::logic_error(message);}
void valid_obs(const PublicObs& o){
    invariant(o.dir>=0&&o.dir<4&&o.initial_dir>=0&&o.initial_dir<4&&
              o.holding>=0&&o.holding<=2&&o.remaining>=0&&o.remaining<=H&&
              token(o.reference)&&o.cells[12].wall==0,"invalid public body view");
    for(std::size_t i=0;i<25;++i){
        const Cell& c=o.cells[i];const int s=o.surface[i];
        invariant(c.wall>=-1&&c.wall<=1&&c.station>=0&&c.station<=2&&c.object>=0&&c.object<=2&&
                  !(c.object&&c.station)&&(!c.wall||(!c.object&&!c.station))&&
                  (c.wall==0?(s>=0&&s<=2):s==-1),"invalid masked visible cell");
    }
}
PublicObs redact(const gnle3::TerrainObs& raw,int ref){
    PublicObs out;out.cells=raw.base.cells;out.surface=raw.surface;out.dir=raw.base.dir;
    out.initial_dir=raw.base.initial_dir;out.holding=raw.base.holding;
    out.remaining=raw.base.remaining;out.reference=ref;valid_obs(out);return out;
}
// This is an actor-side planner query, not an authority bearing native observation.
// These fields come ONLY from the selected personal intent, never the native goal.
gnle3::TerrainObs planner_query(const PublicObs& o,int own_target){
    gnle3::TerrainObs q{};q.base.cells=o.cells;q.surface=o.surface;q.base.dir=o.dir;
    q.base.initial_dir=o.initial_dir;q.base.holding=o.holding;q.base.remaining=o.remaining;
    q.base.task=gnle::Task::Pick;q.base.target_object=own_target;q.base.target_station=0;return q;
}
bool equal_commit(const gnle::Commit& a,const gnle::Commit& b){
    return a.owner==b.owner&&a.step==b.step&&a.observation==b.observation&&a.action==b.action;
}
bool equal_commit(const gnle3::TerrainCommit& a,const gnle3::TerrainCommit& b){
    return equal_commit(a.base,b.base)&&a.observation==b.observation;
}
bool equal_cell(const Cell& a,const Cell& b){
    return a.wall==b.wall&&a.station==b.station&&a.object==b.object;
}
bool equal_native(const gnle::Obs& a,const gnle::Obs& b){
    if(a.dir!=b.dir||a.initial_dir!=b.initial_dir||a.holding!=b.holding||
       a.remaining!=b.remaining||a.task!=b.task||a.target_object!=b.target_object||
       a.target_station!=b.target_station)return false;
    for(std::size_t i=0;i<25;++i)if(!equal_cell(a.cells[i],b.cells[i]))return false;
    return true;
}
void confirm_local(const PublicObs& old,const PublicReceipt& r,int old_total){
    const auto& n=r.next;const auto a=r.commit.action;valid_obs(old);valid_obs(n);
    invariant(r.accepted&&allowed(a)&&r.commit.step==H-old.remaining&&
              r.commit.observation==public_hash(old)&&r.commit.world!=0&&old.remaining>0&&
              n.remaining==old.remaining-1&&n.initial_dir==old.initial_dir&&n.reference==old.reference&&
              n.dir==(old.dir+(a==Action::Left?3:a==Action::Right?1:0))%4&&
              r.cost>=1&&r.cost<=6&&r.total==old_total+r.cost,"receipt does not bind public action");
    const bool moved=a==Action::Forward&&old.cells[17].wall==0;
    invariant(r.moved==moved&&(moved?(old.surface[17]==n.surface[12]):r.cost==1),
              "movement/charge does not match visible entry");
    const bool transfer=a==Action::Pick&&!old.holding&&old.cells[17].wall==0&&token(old.cells[17].object);
    invariant(r.picked==transfer&&r.picked_id==(transfer?old.cells[17].object:0)&&
              n.holding==(transfer?old.cells[17].object:old.holding)&&
              (!transfer||(old.dir==n.dir&&n.cells[17].wall==0&&n.cells[17].object==0))&&
              r.halted==(transfer||n.remaining==0||a==Action::Stop),
              "first hand transfer or outward stop inconsistent");
}
struct Markers {std::array<Pos,2> objects{},stations{};};
Markers markers(const gnle::Layout& l){
    Markers m{};std::array<int,2> oc{},sc{};
    for(int y=0;y<l.n;++y)for(int x=0;x<l.n;++x){
        const auto& c=l.cells.at(y*l.n+x);
        if(c.object){invariant(token(c.object),"generator object domain");++oc[c.object-1];m.objects[c.object-1]={x,y};}
        if(c.station){invariant(token(c.station),"generator station domain");++sc[c.station-1];m.stations[c.station-1]={x,y};}
    }
    invariant(oc[0]==1&&oc[1]==1&&sc[0]==1&&sc[1]==1,"native two-object/station inventory");return m;
}
bool force_equal(gnle::Layout& l,int ref){
    const Markers a=markers(l);const Pos s=a.stations[ref-1],u=a.objects[0],v=a.objects[1];
    if(md(s,u)==md(s,v))return true;
    auto cell=[&](Pos p)->Cell&{return l.cells.at(p.y*l.n+p.x);};
    auto free=[&](Pos p){const Cell& c=cell(p);return !c.wall&&!c.object&&!c.station&&!same(p,l.start);};
    // First, alter only the reference marker if at all possible. Canonical x,y
    // order, no actor/solver feedback and no seed redraw.
    for(int x=0;x<l.n;++x)for(int y=0;y<l.n;++y){
        Pos q{x,y};if(free(q)&&md(q,u)==md(q,v)){cell(s).station=0;cell(q).station=ref;return true;}
    }
    // If object parity precludes that, keep the reference fixed and relocate
    // the original two objects to the first pair of originally empty cells
    // at equal distance. Preserve their old spatial ordering, not token casing.
    for(int x=0;x<l.n;++x)for(int y=0;y<l.n;++y){
        Pos p{x,y};if(!free(p))continue;
        for(int a2=x;a2<l.n;++a2)for(int b2=0;b2<l.n;++b2){
            Pos q{a2,b2};if(!before_xy(p,q)||!free(q)||md(s,p)!=md(s,q))continue;
            cell(u).object=0;cell(v).object=0;const int first=before_xy(u,v)?1:2;
            cell(p).object=first;cell(q).object=3-first;return true;
        }
    }
    return false; // designated tie unavailable; no retries or replacement
}
gnle3::TerrainLayout rebind(const MapSpec& s,int target){
    if(!s.valid||!token(s.reference)||(!token(target)&&!(target==0&&s.tie)))
        throw std::invalid_argument("no admitted physics map or lawful evaluator binding");
    auto out=s.layout;out.base.task=gnle::Task::Pick;out.base.target_station=0;
    // Native Pick needs an actual ID. On an unresolved map there is NO
    // semantic ground truth; goal 0 gets an inert ID1 placeholder for scout.
    out.base.target_object=target?target:1;
    invariant(gnle3::legal(out),"rebound native candidate is illegal");return out;
}
} // namespace

std::uint64_t public_hash(const PublicObs& o){
    std::uint64_t h=14695981039346656037ULL;
    auto word=[&](int n){std::uint32_t u=static_cast<std::uint32_t>(n);
        for(int i=0;i<4;++i){h^=u&255u;h*=1099511628211ULL;u>>=8;}};
    word(0x384C4250);word(1); // separate public domain; never derived from a native checksum
    for(const auto& c:o.cells){word(c.wall);word(c.station);word(c.object);}
    for(int s:o.surface)word(s);
    word(o.dir);word(o.initial_dir);word(o.holding);word(o.remaining);word(o.reference);return h;
}
PublicCommit commit(std::uint64_t owner,std::uint64_t world,const PublicObs& o,Action a){
    valid_obs(o);
    if(!world||!allowed(a)||!o.remaining)throw std::invalid_argument("no live legal public action");
    return {owner,world,H-o.remaining,public_hash(o),a};
}
void Explorer::observe(const PublicObs& o){
    valid_obs(o);int step=H-o.remaining;auto hash=public_hash(o);
    invariant(seen_step_<0?(step==0&&o.holding==0):
              (step==seen_step_&&hash==seen_public_hash_&&o.reference==sight_.reference),
              "scout: missing own birth or confirmed action");
    seen_step_=step;seen_public_hash_=hash;
    sight_.reference=o.reference;sight_.heading=o.dir;sight_.body=nav_.relative_pos();
    auto retain=[](bool& seen,Pos& old,Pos p){
        invariant(!seen||same(old,p),"unqualified relocation of observed referent");
        seen=true;old=p;
    };
    const int right=(o.dir+1)%4;
    for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){
        const Cell& c=o.cells[(f+2)*5+(r+2)];if(c.wall!=0)continue;
        const Pos p{sight_.body.x+f*dx[o.dir]+r*dx[right],sight_.body.y+f*dy[o.dir]+r*dy[right]};
        if(token(c.object))retain(sight_.object_seen[c.object-1],sight_.objects[c.object-1],p);
        if(c.station==o.reference)retain(sight_.station_seen,sight_.station,p);
    }
}
Action Explorer::choose(const PublicObs& o,int own_target){
    observe(o);
    invariant(!halted_&&o.remaining>0&&!o.holding&&own_target>=0&&own_target<=2&&
              (!own_target||sight_.ready()),"unqualified scout/target or expired actor");
    if(pending_){invariant(pending_target_==own_target,"cannot switch unconfirmed intent");return pending_action_;}
    const Action a=nav_.decide(planner_query(o,own_target),unit_);
    invariant(allowed(a)&&(a!=Action::Pick||(own_target&&o.cells[17].object==own_target)),
              "planner requested action outside committed own target");
    pending_=true;pending_action_=a;pending_target_=own_target;return a;
}
void Explorer::confirm(const PublicObs& old,const PublicReceipt& r,int own_target){
    invariant(!halted_&&pending_&&pending_target_==own_target&&r.commit.action==pending_action_&&
              H-old.remaining==seen_step_&&public_hash(old)==seen_public_hash_&&
              (!transport_world_||(r.commit.world==transport_world_&&r.commit.owner==transport_owner_)),
              "receipt not from this scout and outstanding intent");
    confirm_local(old,r,total_);
    nav_.confirm(planner_query(old,own_target),planner_query(r.next,own_target),r.moved);
    transport_owner_=r.commit.owner;transport_world_=r.commit.world;total_=r.total;
    pending_=false;pending_target_=0;pending_action_=Action::Stop;halted_=r.halted;
    seen_step_=r.commit.step+1;seen_public_hash_=public_hash(r.next);observe(r.next);
}

gnle7::Bytes Explorer::checkpoint()const{
    invariant(!pending_&&seen_step_>=0,"only a witnessed between-action scout can pause");
    auto nav=nav_.export_state();invariant(nav.size()==2503,"unexpected native map checkpoint shape");
    gnle7::Writer w;w.bytes.reserve(2585);w.u8(8);w.u8(1);w.i32(seen_step_);w.u64(seen_public_hash_);
    w.i32(total_);w.u64(transport_owner_);w.u64(transport_world_);w.boolean(halted_);
    auto pos=[&](Pos v){w.i32(v.x);w.i32(v.y);};
    for(Pos p:sight_.objects)pos(p);
    pos(sight_.station);pos(sight_.body);for(bool b:sight_.object_seen)w.boolean(b);
    w.boolean(sight_.station_seen);w.i32(sight_.heading);w.i32(sight_.reference);w.u32(2503);w.blob(nav);
    invariant(w.bytes.size()==2585&&w.bytes.capacity()<=CheckpointLimit,"scout pause resident bound");return std::move(w.bytes);
}
void Explorer::resume(const gnle7::Bytes& b){
    invariant(!pending_&&seen_step_==-1&&!transport_world_&&b.size()==2585,"pause cursor not fresh or wrong size");
    gnle7::Reader r(b);invariant(r.u8()==8&&r.u8()==1,"scout pause schema");
    const int step=r.i32();const auto hash=r.u64();const int spent=r.i32();
    const auto owner=r.u64(),world=r.u64();const bool halted=r.boolean();Sight s{};
    auto pos=[&](){Pos v{r.i32(),r.i32()};invariant(v.x>=-12&&v.x<=12&&v.y>=-12&&v.y<=12,"illegal relative position");return v;};
    for(auto& p:s.objects)p=pos();
    s.station=pos();s.body=pos();for(auto& a:s.object_seen)a=r.boolean();
    s.station_seen=r.boolean();s.heading=r.i32();s.reference=r.i32();
    invariant(step>=0&&step<=H&&spent>=step&&spent<=step*6&&token(s.reference)&&
              s.heading>=0&&s.heading<4&&(step==0?(!world&&!owner&&!halted):bool(world))&&
              (step!=H||halted)&&r.u32()==2503,"scout pause fields");
    auto nav=r.blob(2503);r.end();nav_.import_state(nav);
    invariant(same(s.body,nav_.relative_pos()),"pause body disagrees with own nav cursor");
    sight_=s;seen_step_=step;seen_public_hash_=hash;transport_owner_=owner;
    transport_world_=world;total_=spent;halted_=halted;
}

MapSpec prepare_map(std::uint64_t seed,int ref,int perm,bool force_tie){
    if(!token(ref)||(perm!=0&&perm!=1))throw std::invalid_argument("invalid frozen map factor");
    MapSpec s;s.reference=ref;s.layout=gnle3::generate(gnle::Task::Pick,seed); // exactly one draw
    auto& l=s.layout.base;l.target_object=1;l.target_station=0; // discard original goal, canonical neutral birth copy
    if(force_tie&&!force_equal(l,ref))return s;
    if(perm)for(auto& c:l.cells)if(c.object)c.object=3-c.object;
    if(!gnle3::legal(s.layout))return s;
    auto m=markers(l);s.objects=m.objects;s.station=m.stations[ref-1];
    for(int i=0;i<2;++i){s.distance[i]=md(s.station,s.objects[i]);
        auto alternate=l;alternate.target_object=i+1;
        s.minimum_steps[i]=gnle::oracle(alternate); // evaluator only; not actor exploration
    }
    s.tie=s.distance[0]==s.distance[1];
    if(!s.tie){s.near_id=s.distance[0]<s.distance[1]?1:2;s.far_id=3-s.near_id;}
    s.valid=(!force_tie||s.tie)&&s.minimum_steps[0]>0&&s.minimum_steps[0]<=H&&
            s.minimum_steps[1]>0&&s.minimum_steps[1]<=H;
    return s;
}
BoundWorld::BoundWorld(const MapSpec& s,int target,const gnle3::Law& law,std::uint64_t owner,std::uint64_t wid):
    world_(rebind(s,target),law,owner),ref_(s.reference){
    world_.bind_world_id(wid);invariant(world_.invariant(),"native birth invariant");
}
PublicObs BoundWorld::view()const{return redact(world_.observe(),ref_);}
gnle3::TerrainCommit BoundWorld::translate(const PublicCommit& c)const{
    const auto raw=world_.observe();const auto o=redact(raw,ref_);
    if(halted_||o.remaining<=0||c.world!=world_.world_id()||c.owner!=world_.owner()||
       c.step!=H-o.remaining||c.observation!=public_hash(o)||!allowed(c.action))
        throw std::invalid_argument("stale, foreign or invalid public action");
    // Equality of owner, step and action by construction; neither target nor
    // choice is taken from a language cue or reference geometry here.
    return {{c.owner,c.step,gnle::obs_hash(raw.base),c.action},gnle3::obs_hash(raw)};
}
Effects BoundWorld::apply(const PublicCommit& c,const gnle3::TerrainCommit& n){
    const auto expected=translate(c);
    if(!equal_commit(n,expected))throw std::invalid_argument("native commit differs from bound public action");
    const auto old=view();const int total=world_.total_cost();
    auto r=world_.apply(n); // the sole action-bearing native call
    const auto current=world_.observe();
    invariant(r.base.accepted&&equal_commit(r.commit,n)&&equal_commit(r.base.commit,n.base)&&
              equal_native(r.base.next,r.next.base)&&equal_native(current.base,r.next.base)&&
              current.surface==r.next.surface&&r.total==world_.total_cost()&&world_.invariant(),
              "native action/receipt/inventory/energy mismatch");
    PublicReceipt local;local.commit=c;local.next=redact(r.next,ref_);local.accepted=r.base.accepted;
    local.moved=r.base.moved;local.cost=r.cost;local.total=r.total;
    local.picked=c.action==Action::Pick&&!old.holding&&token(local.next.holding);
    local.picked_id=local.picked?local.next.holding:0;
    local.halted=local.picked||local.next.remaining==0||c.action==Action::Stop;
    confirm_local(old,local,total);
    invariant(!r.base.terminal||local.halted,"unexpected hidden native terminal before public stop");
    halted_=local.halted;return {local,std::move(r)};
}
static_assert(sizeof(Explorer)<65536,"GNLE08 navigator exceeds owner limit");
} // namespace gnle8
