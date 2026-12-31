#include "memory.hpp"
#include <algorithm>
#include <stdexcept>

namespace gnle12 {
namespace {
using W=gnle7::Writer;
using R=gnle7::Reader;
using A=gnle::Action;
constexpr int Horizon=128;
const Bytes Magic{'G','M','R','E','S','T','1'};
void need(bool v,const char* msg){if(!v)throw std::invalid_argument(msg);}
bool id(int v){return v==1||v==2;}
bool same(Point a,Point b){return a.x==b.x&&a.y==b.y;}
bool inside(Point p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
Point front(Point b,int dir){
    static constexpr int dx[]={0,1,0,-1},dy[]={-1,0,1,0};
    need(dir>=0&&dir<4&&inside(b),"invalid egocentric body frame");
    return {b.x+dx[dir],b.y+dy[dir]};
}
bool viewsame(const gnle8::PublicObs&a,const gnle8::PublicObs&b){
    return a.dir==b.dir&&a.initial_dir==b.initial_dir&&a.holding==b.holding&&
        a.remaining==b.remaining&&a.reference==b.reference&&a.surface==b.surface&&
        std::equal(a.cells.begin(),a.cells.end(),b.cells.begin(),[](const auto&x,const auto&y){
            return x.wall==y.wall&&x.station==y.station&&x.object==y.object;
        });
}
void time_ok(int s,int c){need(s>=0&&s<=Horizon&&c>=s&&c<=6*s,"invalid clock or charge");}
void later(int s,int c,int t,int d){
    time_ok(s,c);time_ok(t,d);need(t>=s&&d-c>=t-s&&d-c<=6*(t-s),"nonmonotone paid event");
}
void coords(W&w,Point p){need(inside(p),"bad body-relative point");w.u8(std::uint8_t(p.x+12));w.u8(std::uint8_t(p.y+12));}
Point coords(R&r){Point p{int(r.u8())-12,int(r.u8())-12};need(inside(p),"bad stored point");return p;}
int read_cost(R&r){auto v=r.u32();need(v<=6*Horizon,"stored charge exceeds budget");return int(v);}
void wstep(W&w,int t){need(t>=-1&&t<=Horizon,"bad stored tick");w.u8(std::uint8_t(t<0?255:t));}
int rstep(R&r){int t=r.u8();need(t==255||t<=Horizon,"bad stored tick");return t==255?-1:t;}
void wevent(W&w,const MoveEvent&e){
    w.u8(std::uint8_t(e.seq));w.u8(std::uint8_t(e.id));w.u8(std::uint8_t(e.activity));w.boolean(e.result);
    coords(w,e.from);coords(w,e.to);wstep(w,e.pick_step);wstep(w,e.drop_step);
    w.u32(std::uint32_t(e.pick_total));w.u32(std::uint32_t(e.drop_total));
    w.u64(e.pick_pre);w.u64(e.pick_post);w.u64(e.drop_pre);w.u64(e.drop_post);
}
MoveEvent revent(R&r){
    MoveEvent e;e.seq=r.u8();e.id=r.u8();e.activity=r.u8();e.result=r.boolean();e.from=coords(r);e.to=coords(r);
    e.pick_step=rstep(r);e.drop_step=rstep(r);e.pick_total=read_cost(r);e.drop_total=read_cost(r);
    e.pick_pre=r.u64();e.pick_post=r.u64();e.drop_pre=r.u64();e.drop_post=r.u64();
    return e;
}
using Dest=std::array<std::optional<Point>,2>;
bool destsame(const Dest&a,const Dest&b){
    for(int i=0;i<2;i++)if(bool(a[i])!=bool(b[i])||(a[i]&&!same(*a[i],*b[i])))return false;
    return true;
}
bool both(const Dest&d){return bool(d[0])&&bool(d[1])&&!same(*d[0],*d[1]);}
Dest first_read(const Memory&m,int n){
    Dest d{};for(int i=0;i<n;i++){const auto&e=m.event(i);if(!d[e.id-1])d[e.id-1]=e.from;}return d;
}
Dest latest_read(const Memory&m,int n){
    Dest d{};for(int i=0;i<n;i++){const auto&e=m.event(i);d[e.id-1]=e.from;}return d;
}
Dest rewind_history(const Memory&m,int n){
    // Unwind observed changed transfers by id, without a map seed or cached destination.
    Dest d{};for(int i=n;i-->0;){const auto&e=m.event(i);auto& p=d[e.id-1];
        if(p)need(same(*p,e.to),"inconsistent personal causal chain");
        p=e.from;
    }return d;
}
void blob(W&w,const Bytes&b){w.u32(std::uint32_t(b.size()));w.blob(b);}
Bytes blob(R&r,std::size_t max){const auto n=r.u32();need(n<=max,"oversize checkpoint section");return r.blob(n);}
}

Memory::Memory(std::uint64_t owner,std::uint64_t world):owner_(owner),world_(world){
    need(owner&&world,"zero personal identity or world");
}
Memory Memory::birth(std::uint64_t owner,std::uint64_t world){return Memory(owner,world);}
const MoveEvent& Memory::event(int i) const{
    need(i>=0&&i<n_,"missing movement event");return moves_[std::size_t(i)];
}
void Memory::grant(const Carry&c){
    settled_with(c);
    const auto seen=c.scene().object_seen;
    need(!granted()&&!finished()&&!c.done()&&seen[0]&&seen[1],"activity already issued or prerequisites absent");
    grant_step_=step_;grant_cost_=cost_; // identity of ONE generic request only, no target data
}
void Memory::paid(const gnle8::PublicObs&pre,Point pre_body,const gnle11::Paid&p,const Carry&post){
    need(!finished()&&!post.pending()&&post.owner()==owner_&&post.world()==world_&&
         p.commit.owner==owner_&&p.commit.world==world_&&p.commit.step==step_&&
         p.commit.observation==gnle8::public_hash(pre)&&pre.remaining==Horizon-step_&&
         pre.remaining>0&&p.next.remaining==pre.remaining-1&&post.step()==step_+1&&
         p.cost>=1&&p.cost<=6&&p.total==cost_+p.cost&&post.cost()==p.total&&
         p.halted==post.done()&&viewsame(p.next,post.view())&&pre.holding==hand_id_,
         "foreign, missing, duplicate or unbound paid receipt");
    const Point site=front(pre_body,pre.dir);
    need(same(post.scene().body,p.moved?site:pre_body),"receipt not in actor's observed frame");
    const auto a=p.commit.action;
    need((a==A::Forward||!p.moved)&&!(p.picked&&p.dropped),"incompatible physical effects");
    const auto& before=pre.cells[17];const auto& after=p.next.cells[17];
    if(p.picked){
        need(a==A::Pick&&granted()&&!pending_move()&&n_<MaxEvents&&inside(site)&&
             !pre.holding&&id(before.object)&&!before.wall&&!before.station&&
             p.picked_id==before.object&&p.next.holding==p.picked_id&&
             !after.wall&&!after.object&&!after.station&&pre.dir==p.next.dir&&
             post.held_origin()&&same(*post.held_origin(),site)&&
             p.cost==1&&!p.moved&&!p.dropped_id&&post.item_at(site)==std::optional<int>(0),
             "Pick lacks paid hand transfer and witnessed origin");
        for(int i=n_;i-->0;)if(moves_[i].id==p.picked_id){
            need(same(moves_[i].to,site),"same object observed at inconsistent source");break;
        }
        hand_id_=p.picked_id;hand_step_=step_;hand_cost_=p.total;
        hand_from_=site;hand_pre_=p.commit.observation;hand_post_=gnle8::public_hash(p.next);
    }else if(p.dropped){
        need(a==A::Drop&&granted()&&pending_move()&&p.dropped_id==hand_id_&&
             pre.holding==hand_id_&&!p.next.holding&&inside(site)&&!same(hand_from_,site)&&
             !before.wall&&!before.station&&!before.object&&!after.wall&&!after.station&&
             after.object==hand_id_&&pre.dir==p.next.dir&&!post.held_origin()&&
             p.cost==1&&!p.moved&&!p.picked_id&&post.item_at(site)==std::optional<int>(hand_id_)&&
             n_<MaxEvents,"Drop lacks matching paid Pick, legal change or observed result");
        MoveEvent e;e.seq=n_+1;e.id=hand_id_;e.activity=1;e.from=hand_from_;e.to=site;
        e.pick_step=hand_step_;e.drop_step=step_;e.pick_total=hand_cost_;e.drop_total=p.total;
        e.result=true;e.pick_pre=hand_pre_;e.pick_post=hand_post_;e.drop_pre=p.commit.observation;e.drop_post=gnle8::public_hash(p.next);
        moves_[n_++]=e;hand_id_=0;hand_step_=0;hand_cost_=0;hand_from_={};hand_pre_=hand_post_=0;
    }else{
        need(!p.picked_id&&!p.dropped_id&&pre.holding==p.next.holding&&int(post.view().holding)==hand_id_,
             "unreported hand transfer");
    }
    step_=post.step();cost_=post.cost();
}
void Memory::validate() const{
    need(owner_&&world_&&n_>=0&&n_<=MaxEvents&&!pending_move(),"unsettled or invalid memory");
    time_ok(step_,cost_);
    need(grant_step_>=-1&&close_step_>=-1&&(!finished()||granted()),"bad activity state");
    if(!granted())need(!n_&&!grant_cost_&&!finished(),"experience without an authorized activity");
    if(!finished())need(close_cost_==0,"unexpected closure charge");
    int t=granted()?grant_step_:0,c=granted()?grant_cost_:0;
    later(t,c,step_,cost_);Dest first{},last{};
    for(int i=0;i<n_;i++){
        const auto&e=moves_[i];
        need(e.seq==i+1&&id(e.id)&&e.activity==1&&e.result&&inside(e.from)&&inside(e.to)&&
             !same(e.from,e.to)&&e.pick_step>=0&&e.pick_step<e.drop_step&&e.drop_step<Horizon,
             "invalid bounded work event");
        later(t,c,e.pick_step,e.pick_total-1);
        later(e.pick_step+1,e.pick_total,e.drop_step,e.drop_total-1);
        t=e.drop_step+1;c=e.drop_total;
        const int k=e.id-1,other=1-k;
        if(last[k])need(same(*last[k],e.from),"relocation starts at inconsistent position");
        if(last[other])need(!same(*last[other],e.from)&&!same(*last[other],e.to),"physical object overlap");
        if(!first[k])first[k]=e.from;
        last[k]=e.to;
    }
    need(!(first[0]&&first[1])||both(first),"incompatible first locations");
    later(t,c,step_,cost_);
    if(finished()){
        need(close_step_==step_&&close_cost_==cost_&&both(first)&&destsame(first,last),
             "closed goal lacks two verified return histories");
    }
}
void Memory::settled_with(const Carry&c) const{
    need(!c.pending()&&!pending_move()&&!c.view().holding&&!c.held_origin()&&
         c.owner()==owner_&&c.world()==world_&&c.step()==step_&&c.cost()==cost_,
         "joint save/settle: pending, foreign or inconsistent physical clock");
    validate();Dest last{};
    for(int i=0;i<n_;i++)last[moves_[i].id-1]=moves_[i].to;
    for(int i=0;i<2;i++)if(last[i])need(c.item_at(*last[i])==std::optional<int>(i+1),
                                        "own last witnessed placement disagrees with settled own map");
}
Bytes Memory::history_payload(int b) const{
    need(!pending_move()&&b>=0&&b<=4,"invalid or unsettled history projection");
    W w;
    if(b==1||b==2){auto d=b==1?latest_read(*this,n_):first_read(*this,n_);
        w.u8(std::uint8_t((d[0]?1:0)|(d[1]?2:0)));for(const auto& p:d)if(p)coords(w,*p);
    }else if(b==3||b==4){
        w.u8(std::uint8_t(n_));for(int i=0;i<n_;i++)wevent(w,moves_[i]);
    }
    return std::move(w.bytes);
}
RecoveryView Memory::project(int b) const{
    auto h=history_payload(b);RecoveryView v;
    v.owner_=owner_;v.world_=world_;v.arm_=b;v.cut_=n_;v.history_bytes=h.size();
    v.pending=granted()&&!finished();if(!v.pending)return v;
    if(b==1||b==2){ // reconstruction can only see the permitted 1+2N-byte sufficient statistic
        R r(h);auto mask=r.u8();for(int i=0;i<2;i++)if(mask&(1<<i))v.destination[i]=coords(r);r.end();
    }else if(b==3)v.destination=rewind_history(*this,n_);
    else if(b==4)v.destination=first_read(*this,n_); // independent chronological event query
    v.certifies_original=(b>=2&&both(v.destination));return v;
}
bool Memory::finish_if_observed(const Carry&c,const RecoveryView&v){
    need(v.owner_==owner_&&v.world_==world_&&v.arm_>=0&&v.arm_<=4&&v.cut_>=0&&v.cut_<=n_&&
         c.owner()==owner_&&c.world()==world_&&c.step()==step_&&c.cost()==cost_&&!c.pending(),
         "foreign or invalid completion request");
    // No privileged success oracle for a weak policy. Even landing on the truth by chance is
    // evaluated by the external auditor, not spuriously certified by the individual.
    if(finished()||!granted()||!v.pending||v.arm_<2||!v.certifies_original||
       !both(v.destination)||pending_move()||c.view().holding)return false;
    const Dest own=v.arm_==3?rewind_history(*this,v.cut_):first_read(*this,v.cut_);
    need(destsame(own,v.destination),"targets do not belong to this permitted original-source projection");
    for(int i=0;i<2;i++)if(c.item_at(*own[i])!=std::optional<int>(i+1))return false;
    close_step_=step_;close_cost_=cost_;
    return true;
}
Bytes Memory::encode() const{
    validate();W w;
    w.u32(0x314d4147u);w.u32(1);w.u64(owner_);w.u64(world_);
    wstep(w,step_);w.u32(static_cast<std::uint32_t>(cost_));
    wstep(w,grant_step_);w.u32(static_cast<std::uint32_t>(grant_cost_));
    wstep(w,close_step_);w.u32(static_cast<std::uint32_t>(close_cost_));
    w.u8(static_cast<std::uint8_t>(n_));for(int i=0;i<n_;i++)wevent(w,moves_[i]);
    need(w.bytes.size()<=MemoryLimit,"private event wire cap");return std::move(w.bytes);
}
Memory Memory::decode(const Bytes&b,std::uint64_t eo,std::uint64_t ew){
    need(b.size()<=MemoryLimit,"oversized private memory");R r(b);
    need(r.u32()==0x314d4147u&&r.u32()==1&&r.u64()==eo&&r.u64()==ew,"private memory schema/identity mismatch");
    Memory m(eo,ew);m.step_=rstep(r);m.cost_=read_cost(r);m.grant_step_=rstep(r);m.grant_cost_=read_cost(r);
    m.close_step_=rstep(r);m.close_cost_=read_cost(r);m.n_=r.u8();
    need(m.n_<=MaxEvents,"more than eight move events");for(int i=0;i<m.n_;i++)m.moves_[i]=revent(r);
    r.end();m.validate();return m;
}
Bytes pack_joint(const Carry&c,const Memory&m){
    m.settled_with(c);
    auto world=c.world_bytes(),actor=c.actor_bytes(),mem=m.encode();
    W w;w.blob(Magic);w.u32(1);w.u64(m.owner_);w.u64(m.world_);
    blob(w,world);blob(w,actor);blob(w,mem);auto check=gnle7::checksum(w.bytes);w.u64(check);
    need(w.bytes.size()<=Memory::JointLimit,"joint checkpoint cap");
    return std::move(w.bytes);
}
std::pair<Carry,Memory> open_joint(const Bytes&b,std::uint64_t eo,std::uint64_t ew){
    need(eo&&ew&&b.size()<=Memory::JointLimit&&b.size()>=47,"invalid joint envelope");
    R r(b);need(r.blob(Magic.size())==Magic&&r.u32()==1&&r.u64()==eo&&r.u64()==ew,"joint identity/schema mismatch");
    auto wb=blob(r,Carry::WorldWireLimit);auto ab=blob(r,Carry::ActorWireLimit);auto mb=blob(r,Memory::MemoryLimit);
    auto before=r.pos;auto wanted=r.u64();r.end();
    need(gnle7::checksum(Bytes(b.begin(),b.begin()+before))==wanted,"joint checksum mismatch");
    // No birth/regeneration. The authoritative Carry codec restores exactly the serialized current world.
    auto c=Carry::restore(wb,ab,eo,ew);auto m=Memory::decode(mb,eo,ew);m.settled_with(c);
    return {std::move(c),std::move(m)};
}
static_assert(sizeof(Memory)<=Memory::MemoryLimit,"added persistent private-state cap");
static_assert(40+50*Memory::MaxEvents<=Memory::MemoryLimit,"bounded movement history wire cap");
static_assert(Carry::ActorBudget+Memory::MemoryLimit+2*Memory::JointLimit<=64*1024,
              "joint private envelope exceeds ownership budget");
} // namespace gnle12
