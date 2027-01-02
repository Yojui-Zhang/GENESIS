#pragma once
// GNLE26B isolated, bounded two-body authority. No old decoder/native source
// changes and no DB/IPC. A Port exposes only its own local projection/receipt.
#include "../../growth_09/world.hpp"
#include <array>
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <stdexcept>
#include <utility>

namespace gnle26 {
using U=std::uint64_t;
using Bytes=gnle7::Bytes;
using Action=gnle::Action;
inline constexpr int N=11,K=N*N,StepCap=128;
inline constexpr std::size_t SaveLimit=64u*1024u,SharedLimit=64u*1024u;
struct Point { int x=0,y=0; };
inline bool operator==(Point a,Point b){return a.x==b.x&&a.y==b.y;}
inline bool operator!=(Point a,Point b){return !(a==b);}
struct Cell { int wall=-1,station=0;U object=0;int terrain=-1,peer=0; };
inline bool operator==(Cell a,Cell b){return a.wall==b.wall&&a.station==b.station&&a.object==b.object&&a.terrain==b.terrain&&a.peer==b.peer;}
inline bool operator!=(Cell a,Cell b){return !(a==b);}
struct Layout {
    int n=N;
    std::array<Cell,K> cells{};
    std::array<Point,2> start{};
    std::array<int,2> heading{};
    std::array<U,2> object_ids{};
};
struct Obs {
    U owner=0,world=0;
    int dir=0,initial_dir=0;
    U hand=0;
    int step=0,reserve=0;
    bool stopped=false,refused=false;
    Point local{}; // birth-relative own pose only
    std::array<Cell,25> cells{};
};
using Observation=Obs;
struct Request {
    U owner=0,world=0,id=0,observation=0;
    int step=0;
    Action action=Action::Stop;
};
using Proposal=Request;
enum class Code:std::uint8_t {Paid,Stale,Foreign,Conflict,Resource,Stopped,Budget,Illegal};
struct Receipt {
    Request request{};
    Code code=Code::Illegal;
    bool accepted=false,moved=false,picked=false,dropped=false;
    U picked_id=0,dropped_id=0;
    int fee=0;
    Obs next{};
};
struct BodyRow {
    U owner=0,hand=0;
    Point start{},pos{};
    int initial_dir=0,dir=0,step=0,reserve=64;
    bool stopped=false,refused=false;
};
struct Audit { // evaluator only; never delivered to Port or Mind
    U world=0;
    int n=N,paid=0,stock=64,dissipated=0;
    std::array<Cell,K> cells{};
    std::array<BodyRow,2> bodies{};
    std::array<U,2> object_ids{};
};
namespace shared_detail {
inline void ck(bool x,const char*s){if(!x)throw std::invalid_argument(s);}
inline constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
inline constexpr int tariff[2][3]={{1,3,6},{6,2,4}}; // growth_09/terrain.cpp law(0)
inline constexpr Point Held{-1,-1};
inline bool inside(Point p){return p.x>=0&&p.x<N&&p.y>=0&&p.y<N;}
inline int index(Point p){return p.y*N+p.x;}
inline Point ahead(Point p,int d){return {p.x+dx[d],p.y+dy[d]};}
inline bool direction(int d){return d>=0&&d<4;}
inline bool action(Action a){return int(a)>=int(Action::Forward)&&int(a)<=int(Action::Stop);}
inline void point(gnle7::Writer&w,Point p){w.i32(p.x);w.i32(p.y);}
inline Point point(gnle7::Reader&r){return {r.i32(),r.i32()};}
inline void request(gnle7::Writer&w,const Request&r){w.u64(r.owner);w.u64(r.world);w.u64(r.id);w.u64(r.observation);w.i32(r.step);w.i32(int(r.action));}
inline Request request(gnle7::Reader&r){Request q;q.owner=r.u64();q.world=r.u64();q.id=r.u64();q.observation=r.u64();q.step=r.i32();q.action=Action(r.i32());return q;}
inline bool same(const Request&a,const Request&b){return a.owner==b.owner&&a.world==b.world&&a.id==b.id&&a.observation==b.observation&&a.step==b.step&&a.action==b.action;}
inline void observation(gnle7::Writer&w,const Obs&o){
    w.u64(o.owner);w.u64(o.world);w.i32(o.dir);w.i32(o.initial_dir);w.u64(o.hand);w.i32(o.step);w.i32(o.reserve);
    w.boolean(o.stopped);w.boolean(o.refused);point(w,o.local);
    for(const auto& c:o.cells){w.i32(c.wall);w.i32(c.station);w.u64(c.object);w.i32(c.terrain);w.i32(c.peer);}
}
inline bool walkable(const Layout&l,Point p){return inside(p)&&l.cells[index(p)].wall==0;}
// Same exact integer wall sight lines and corner rule as growth_09/world.cpp.
// Bodies are occupancy, not new opaque walls; no peer reported through wall.
inline bool visible(const Layout&l,Point p,Point q){
    if(!inside(q))return false;
    const int ax=std::abs(q.x-p.x),ay=std::abs(q.y-p.y),sx=(q.x>p.x)-(q.x<p.x),sy=(q.y>p.y)-(q.y<p.y);
    int ix=0,iy=0;
    while(ix<ax||iy<ay){
        const int cmp=(2*ix+1)*ay-(2*iy+1)*ax;
        if(cmp==0){
            if(!walkable(l,{p.x+sx,p.y})||!walkable(l,{p.x,p.y+sy}))return false;
            p.x+=sx;p.y+=sy;++ix;++iy;
        }else if(cmp<0){p.x+=sx;++ix;}
        else{p.y+=sy;++iy;}
        if((ix<ax||iy<ay)&&!walkable(l,p))return false;
    }
    return true;
}
inline bool local_cell(const Cell&c){
    if(c.wall==-1||c.wall==1)return !c.station&&!c.object&&c.terrain==-1&&!c.peer;
    return c.wall==0&&c.station>=0&&c.station<=2&&c.terrain>=0&&c.terrain<=2&&(c.peer==0||c.peer==1);
}
}
inline U obs_digest(const Obs&o){gnle7::Writer w;w.u32(0x314f3653);shared_detail::observation(w,o);return gnle7::checksum(w.bytes);}
inline Bytes observation_bytes(const Obs&o){gnle7::Writer w;shared_detail::observation(w,o);return w.bytes;}
inline Bytes receipt_bytes(const Receipt&r){
    gnle7::Writer w;shared_detail::request(w,r.request);w.u8(unsigned(r.code));
    for(bool x:{r.accepted,r.moved,r.picked,r.dropped})w.boolean(x);
    w.u64(r.picked_id);w.u64(r.dropped_id);w.i32(r.fee);shared_detail::observation(w,r.next);return w.bytes;
}
inline bool legal_layout(const Layout&l){
    using namespace shared_detail;
    if(l.n!=N||!l.object_ids[0]||!l.object_ids[1]||l.object_ids[0]==l.object_ids[1]||l.start[0]==l.start[1])return false;
    int count[2]={0,0};
    for(int y=0;y<N;++y)for(int x=0;x<N;++x){
        const auto& c=l.cells[index({x,y})];
        if(c.wall<0||!local_cell(c)||c.peer||((x==0||y==0||x==N-1||y==N-1)&&c.wall!=1))return false;
        if(c.object){if(c.station)return false;int t=c.object==l.object_ids[0]?0:c.object==l.object_ids[1]?1:-1;if(t<0)return false;++count[t];}
    }
    for(unsigned k=0;k<2;++k){
        if(!walkable(l,l.start[k])||!direction(l.heading[k]))return false;
        const auto& c=l.cells[index(l.start[k])];if(c.object||c.station)return false;
    }
    return count[0]==1&&count[1]==1;
}
class SharedWorld {
    // No copy/move can yield an extra live writable authority. Pure restore
    // validation below uses an unexposed State candidate, not a second port.
    static constexpr std::uint32_t Magic=0x31575347; // GSW1
    static constexpr unsigned LogCap=256, ObsPackBytes=58;
    using PackedObs=std::array<std::uint8_t,ObsPackBytes>;
    struct State {
        std::array<BodyRow,2> bodies{};
        std::array<Point,2> ground{};
        int paid=0,stock=64,dissipated=0;
    };
    struct Row {
        Request request{};
        std::uint8_t code=0,flags=0,fee=0,pick=0,drop=0;
        PackedObs next{};
    };
    Layout initial_{}; // immutable terrain, starts, initial token locations only
    U world_=0;
    std::array<U,2> owners_{};
    State live_{};
    std::array<Row,LogCap> log_{};
    unsigned used_=0;
    static void ck(bool x,const char*s){shared_detail::ck(x,s);}
    int owner_slot(U id)const{return id==owners_[0]?0:id==owners_[1]?1:-1;}
    unsigned token_code(U id)const{
        if(!id)return 0;
        ck(id==initial_.object_ids[0]||id==initial_.object_ids[1],"foreign opaque object");
        return id==initial_.object_ids[0]?1u:2u;
    }
    U token(unsigned t)const{ck(t<=2,"bad opaque object code");return t?initial_.object_ids[t-1]:0;}
    void identity()const{
        ck(world_&&owners_[0]&&owners_[1]&&owners_[0]!=owners_[1]&&legal_layout(initial_),"invalid isolated two-body birth/layout");
        std::array<U,5> ids={world_,owners_[0],owners_[1],initial_.object_ids[0],initial_.object_ids[1]};
        std::sort(ids.begin(),ids.end());ck(std::adjacent_find(ids.begin(),ids.end())==ids.end(),"duplicate opaque identity domains");
    }
    State born()const{
        State s;
        for(unsigned k=0;k<2;++k){
            auto& b=s.bodies[k];b.owner=owners_[k];b.start=b.pos=initial_.start[k];b.initial_dir=b.dir=initial_.heading[k];
            for(int i=0;i<K;++i)if(initial_.cells[i].object==initial_.object_ids[k])s.ground[k]={i%N,i/N};
        }
        return s;
    }
    bool invariant(const State&s)const{
        using namespace shared_detail;
        if(s.stock!=64||s.paid<0||s.paid>StepCap||s.dissipated<0||s.dissipated>128||s.bodies[0].pos==s.bodies[1].pos)return false;
        int steps=0,reserve=0;
        for(unsigned k=0;k<2;++k){
            const auto& b=s.bodies[k];
            if(b.owner!=owners_[k]||b.start!=initial_.start[k]||b.initial_dir!=initial_.heading[k]||
               !walkable(initial_,b.pos)||!direction(b.dir)||b.step<0||b.step>StepCap||b.reserve<0||b.reserve>64||
               (b.hand&&b.hand!=initial_.object_ids[0]&&b.hand!=initial_.object_ids[1])||
               (b.stopped&&b.refused))return false;
            steps+=b.step;reserve+=b.reserve;
        }
        for(unsigned k=0;k<2;++k){
            const auto id=initial_.object_ids[k];const auto p=s.ground[k];
            int holdings=int(s.bodies[0].hand==id)+int(s.bodies[1].hand==id);
            if(p==Held){if(holdings!=1)return false;}
            else if(!walkable(initial_,p)||holdings!=0)return false;
        }
        if(s.ground[0]!=Held&&s.ground[0]==s.ground[1])return false;
        return steps==s.paid&&reserve+s.stock+s.dissipated==192;
    }
    Cell truth(const State&s,Point p,int viewer=-1)const{
        using namespace shared_detail;
        if(!inside(p))return {};
        auto c=initial_.cells[index(p)];c.object=0;c.peer=0;
        for(unsigned k=0;k<2;++k)if(s.ground[k]==p)c.object=initial_.object_ids[k];
        if(viewer>=0&&s.bodies[unsigned(1-viewer)].pos==p)c.peer=1;
        return c;
    }
    Obs observe_state(const State&s,unsigned k)const{
        using namespace shared_detail;const auto& b=s.bodies[k];
        Obs o;o.owner=b.owner;o.world=world_;o.dir=b.dir;o.initial_dir=b.initial_dir;o.hand=b.hand;o.step=b.step;
        o.reserve=b.reserve;o.stopped=b.stopped;o.refused=b.refused;o.local={b.pos.x-b.start.x,b.pos.y-b.start.y};
        const int h=b.dir,g=(h+1)%4;
        for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){
            Point p{b.pos.x+f*dx[h]+r*dx[g],b.pos.y+f*dy[h]+r*dy[g]};
            if(visible(initial_,b.pos,p))o.cells[(f+2)*5+r+2]=truth(s,p,int(k));
        }
        return o;
    }
    // This is a pure candidate transition over the exact current own
    // observation plus one authoritative physical state. It never exposes
    // the global paid count/other reserve/other status to an owner.
    Receipt process(State&s,unsigned k,const Request&r)const{
        using namespace shared_detail;Receipt z;z.request=r;z.next=observe_state(s,k);
        auto& b=s.bodies[k];
        if(!r.id||!shared_detail::action(r.action)){z.code=Code::Illegal;return z;}
        if(r.step!=b.step||r.observation!=obs_digest(z.next)){z.code=Code::Stale;return z;}
        if(b.stopped||b.refused){z.code=Code::Stopped;return z;}
        if(s.paid>=StepCap||b.step>=StepCap){z.code=Code::Budget;return z;}
        const auto p=ahead(b.pos,b.dir);const auto f=truth(s,p,int(k));
        bool open=f.wall==0;
        const bool move=r.action==Action::Forward&&open&&!f.peer;
        const int fee=move?tariff[b.hand?1:0][f.terrain]:1;
        if(b.reserve<fee){b.refused=true;z.code=Code::Resource;z.next=observe_state(s,k);return z;}
        z.code=Code::Paid;z.accepted=true;z.fee=fee;
        switch(r.action){
        case Action::Forward:if(move){b.pos=p;z.moved=true;}break;
        case Action::Left:b.dir=(b.dir+3)%4;break;
        case Action::Right:b.dir=(b.dir+1)%4;break;
        case Action::Pick:
            if(open&&!b.hand&&f.object){b.hand=f.object;s.ground[token_code(b.hand)-1]=Held;z.picked=true;z.picked_id=b.hand;}
            break;
        case Action::Drop:
            if(open&&b.hand&&!f.object){s.ground[token_code(b.hand)-1]=p;z.dropped=true;z.dropped_id=b.hand;b.hand=0;}
            break;
        case Action::Stop:b.stopped=true;break;
        default:throw std::logic_error("unreachable validated motor");
        }
        ++b.step;b.reserve-=fee;++s.paid;s.dissipated+=fee;
        z.next=observe_state(s,k);return z;
    }
    PackedObs pack_obs(const Obs&o)const{
        using namespace shared_detail;
        ck(owner_slot(o.owner)>=0&&o.world==world_&&direction(o.dir)&&direction(o.initial_dir)&&o.step>=0&&o.step<=128&&o.reserve>=0&&o.reserve<=64&&
           o.local.x>=-10&&o.local.x<=10&&o.local.y>=-10&&o.local.y<=10,"invalid own projected receipt");
        PackedObs v{};v[0]=std::uint8_t(o.dir);v[1]=std::uint8_t(o.initial_dir);v[2]=std::uint8_t(token_code(o.hand));
        v[3]=std::uint8_t(o.step);v[4]=std::uint8_t(o.reserve);v[5]=std::uint8_t(o.stopped|(o.refused<<1));
        v[6]=std::uint8_t(o.local.x+16);v[7]=std::uint8_t(o.local.y+16);
        for(unsigned i=0;i<25;++i){const auto& c=o.cells[i];ck(local_cell(c),"invalid visible cell receipt");
            unsigned x=unsigned(c.wall+1)|(unsigned(c.station)<<2)|(token_code(c.object)<<4)|(unsigned(c.terrain+1)<<6)|(unsigned(c.peer)<<8);
            v[8+2*i]=std::uint8_t(x);v[9+2*i]=std::uint8_t(x>>8);
        }return v;
    }
    Obs unpack_obs(const PackedObs&v,U owner)const{
        using namespace shared_detail;Obs o;o.owner=owner;o.world=world_;o.dir=v[0];o.initial_dir=v[1];o.hand=token(v[2]);o.step=v[3];o.reserve=v[4];
        ck(v[5]<=3,"noncanonical own flags");o.stopped=bool(v[5]&1);o.refused=bool(v[5]&2);o.local={int(v[6])-16,int(v[7])-16};
        for(unsigned i=0;i<25;++i){
            unsigned x=unsigned(v[8+2*i])|(unsigned(v[9+2*i])<<8);
            ck(x<512,"noncanonical local cell bits");
            o.cells[i]={int(x&3)-1,int((x>>2)&3),token((x>>4)&3),int((x>>6)&3)-1,int((x>>8)&1)};
        }
        ck(pack_obs(o)==v,"noncanonical owner projection");return o;
    }
    Row pack_receipt(const Receipt&r)const{
        ck(unsigned(r.code)<=unsigned(Code::Illegal)&&r.fee>=0&&r.fee<=6,"bad receipt result");
        return {r.request,std::uint8_t(r.code),std::uint8_t(r.accepted|(r.moved<<1)|(r.picked<<2)|(r.dropped<<3)),
            std::uint8_t(r.fee),std::uint8_t(token_code(r.picked_id)),std::uint8_t(token_code(r.dropped_id)),pack_obs(r.next)};
    }
    Receipt unpack_receipt(const Row&r)const{
        ck(r.code<=unsigned(Code::Illegal)&&r.flags<16&&r.fee<=6,"bad compact receipt");
        Receipt z;z.request=r.request;z.code=Code(r.code);z.accepted=bool(r.flags&1);z.moved=bool(r.flags&2);z.picked=bool(r.flags&4);z.dropped=bool(r.flags&8);
        z.fee=r.fee;z.picked_id=token(r.pick);z.dropped_id=token(r.drop);z.next=unpack_obs(r.next,r.request.owner);return z;
    }
    static bool row_equal(const Row&a,const Row&b){
        return shared_detail::same(a.request,b.request)&&a.code==b.code&&a.flags==b.flags&&a.fee==b.fee&&a.pick==b.pick&&a.drop==b.drop&&a.next==b.next;
    }
    Receipt submit_bound(unsigned k,const Request&r){
        Receipt z;z.request=r;
        if(r.owner!=owners_[k]||r.world!=world_){z.code=Code::Foreign;return z;} // redacted, no other state
        z.next=observe_state(live_,k);
        if(!r.id){z.code=Code::Illegal;return z;}
        for(unsigned i=0;i<used_;++i)if(log_[i].request.owner==r.owner&&log_[i].request.id==r.id){
            if(shared_detail::same(log_[i].request,r))return unpack_receipt(log_[i]);
            z.code=Code::Conflict;return z;
        }
        if(used_==LogCap){z.code=Code::Budget;return z;}
        // Both accepted physical transitions and real local refusal latches
        // settle once; prevalidation/rejection never increments physical time.
        State candidate=live_;z=process(candidate,k,r);
        ck(invariant(candidate),"candidate violates one shared physical authority");
        Row row=pack_receipt(z);
        live_=candidate;log_[used_++]=row;return z;
    }
    void wire_layout(gnle7::Writer&w)const{
        w.u8(initial_.n);
        for(auto c:initial_.cells){w.u8(c.wall);w.u8(c.station);w.u8(c.terrain+1);w.u8(token_code(c.object));}
        for(unsigned k=0;k<2;++k){shared_detail::point(w,initial_.start[k]);w.u8(initial_.heading[k]);}
    }
    void read_layout(gnle7::Reader&r){
        initial_.n=r.u8();
        for(auto&c:initial_.cells){c.wall=r.u8();c.station=r.u8();c.terrain=int(r.u8())-1;c.object=token(r.u8());c.peer=0;}
        for(unsigned k=0;k<2;++k){initial_.start[k]=shared_detail::point(r);initial_.heading[k]=r.u8();}
    }
    static void wire_state(gnle7::Writer&w,const State&s){
        w.i32(s.paid);w.i32(s.stock);w.i32(s.dissipated);
        for(auto p:s.ground)shared_detail::point(w,p);
        for(const auto&b:s.bodies){w.u64(b.owner);w.u64(b.hand);shared_detail::point(w,b.start);shared_detail::point(w,b.pos);
            for(int x:{b.initial_dir,b.dir,b.step,b.reserve})w.i32(x);
            w.boolean(b.stopped);w.boolean(b.refused);}
    }
    static State read_state(gnle7::Reader&r){
        State s;s.paid=r.i32();s.stock=r.i32();s.dissipated=r.i32();
        for(auto&p:s.ground)p=shared_detail::point(r);
        for(auto&b:s.bodies){b.owner=r.u64();b.hand=r.u64();b.start=shared_detail::point(r);b.pos=shared_detail::point(r);
            b.initial_dir=r.i32();b.dir=r.i32();b.step=r.i32();b.reserve=r.i32();b.stopped=r.boolean();b.refused=r.boolean();}
        return s;
    }
    static Bytes state_bytes(const State&s){gnle7::Writer w;wire_state(w,s);return w.bytes;}
    static void wire_row(gnle7::Writer&w,const Row&r){
        shared_detail::request(w,r.request);for(auto x:{r.code,r.flags,r.fee,r.pick,r.drop})w.u8(x);for(auto x:r.next)w.u8(x);
    }
    static Row read_row(gnle7::Reader&r){Row v;v.request=shared_detail::request(r);v.code=r.u8();v.flags=r.u8();v.fee=r.u8();v.pick=r.u8();v.drop=r.u8();for(auto&x:v.next)x=r.u8();return v;}
    explicit SharedWorld(Layout l,U id,std::array<U,2> owners):initial_(std::move(l)),world_(id),owners_(owners){
        identity();live_=born();ck(invariant(live_),"invalid initial authority");
    }
    struct RestoreTag{};
    SharedWorld(RestoreTag,const Bytes&bytes,U world,std::array<U,2> owners,std::array<U,2> objects){
        ck(bytes.size()>=8&&bytes.size()<=SaveLimit,"shared save byte cap");gnle7::Reader r(bytes);
        ck(r.u32()==Magic&&r.u8()==1,"unknown shared world version");world_=r.u64();for(auto&x:owners_)x=r.u64();for(auto&x:initial_.object_ids)x=r.u64();
        ck(world_==world&&owners_==owners&&initial_.object_ids==objects,"foreign world/body/object envelope");
        read_layout(r);identity();live_=read_state(r);ck(invariant(live_),"invalid saved shared body/custody/conservation");
        used_=r.u32();ck(used_<=LogCap,"shared request ledger cap");
        State replay=born();
        for(unsigned i=0;i<used_;++i){
            auto row=read_row(r);const auto&q=row.request;int k=owner_slot(q.owner);
            ck(k>=0&&q.world==world_&&q.id,"foreign saved request");
            for(unsigned j=0;j<i;++j)ck(!(log_[j].request.owner==q.owner&&log_[j].request.id==q.id),"duplicate saved request ID");
            // Semantic validation from immutable initial conditions. Pure
            // candidate replay is not a new active world/owner/motor receipt.
            const auto expected=pack_receipt(process(replay,unsigned(k),q));
            ck(row_equal(row,expected)&&invariant(replay),"saved request/receipt contradicts native semantics");
            log_[i]=row;
        }
        ck(state_bytes(live_)==state_bytes(replay),"saved final state differs from authenticated-by-content receipt lineage");
        ck(r.u64()==gnle7::checksum(Bytes(bytes.begin(),bytes.end()-8)),"shared save checksum");r.end();
        ck(save()==bytes,"noncanonical shared world save");
    }
public:
    static constexpr std::size_t SharedBudget=SharedLimit,WireLimit=SaveLimit;
    static constexpr unsigned RequestCap=LogCap;
    class Port {
        SharedWorld* w_;unsigned slot_;
        Port(SharedWorld&w,unsigned k):w_(&w),slot_(k){}
        friend class SharedWorld;
    public:
        Obs observe()const{return w_->observe_state(w_->live_,slot_);}
        Receipt submit(const Request&r){return w_->submit_bound(slot_,r);}
    };
    SharedWorld(const SharedWorld&)=delete;SharedWorld&operator=(const SharedWorld&)=delete;
    SharedWorld(SharedWorld&&)=delete;SharedWorld&operator=(SharedWorld&&)=delete;
    static SharedWorld birth(Layout l,U world,std::array<U,2> owners){return SharedWorld(std::move(l),world,owners);}
    static SharedWorld restore(const Bytes&b,U world,std::array<U,2> owners,std::array<U,2> objects){return SharedWorld(RestoreTag{},b,world,owners,objects);}
    Port port(U owner){int k=owner_slot(owner);ck(k>=0,"unknown owner port");return Port(*this,unsigned(k));}
    Audit audit()const{
        Audit a;a.world=world_;a.n=initial_.n;a.paid=live_.paid;a.stock=live_.stock;a.dissipated=live_.dissipated;a.bodies=live_.bodies;a.object_ids=initial_.object_ids;
        for(int i=0;i<K;++i)a.cells[i]=truth(live_,{i%N,i/N});
        return a;
    }
    unsigned ledger_count()const{return used_;} // evaluator only
    bool invariant()const{return invariant(live_);}
    std::size_t shared_bytes()const{return sizeof(SharedWorld);}
    Bytes save()const{
        ck(invariant(live_)&&used_<=LogCap,"unsettled shared state");gnle7::Writer w;
        w.u32(Magic);w.u8(1);w.u64(world_);for(auto x:owners_)w.u64(x);for(auto x:initial_.object_ids)w.u64(x);
        wire_layout(w);wire_state(w,live_);w.u32(used_);for(unsigned i=0;i<used_;++i)wire_row(w,log_[i]);
        w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()<=SaveLimit,"shared save cap");return w.bytes;
    }
};
static_assert(sizeof(SharedWorld)<=SharedLimit,"shared authority plus compact idempotence receipts exceeds 64KiB");
} // namespace gnle26
