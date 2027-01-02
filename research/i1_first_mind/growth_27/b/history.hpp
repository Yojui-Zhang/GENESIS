#pragma once
#include "../../growth_23/paid_body.hpp"
#include <array>
#include <algorithm>
#include <cstdint>
#include <stdexcept>

// Versioned continuing-demand research provenance; old G3H1 history stays immutable. Every accepted PAID event appears ONCE,
// in absolute native step order. A denial is a separate latch, not history.
namespace gnle25b {
using A=gnle::Action;using Paid=gnle21::Paid;using B=gnle18::Body;using Bytes=gnle7::Bytes;
enum class EventPhase:std::uint8_t {Scout,Early,Guide,Late,Named,Demand,Joint};
struct Entry {
    int step=0;EventPhase phase=EventPhase::Scout;A action=A::Forward;
    int fee=0,q=0,pre_dir=0,post_dir=0;bool moved=false;
    int picked_id=0,dropped_id=0;gnle15::OwnObs pre{},post{};
};
namespace history_detail {
inline void ck(bool x,const char*s){if(!x)throw std::invalid_argument(s);}
inline bool same(gnle15::OwnObs a,gnle15::OwnObs b){return a.hand==b.hand&&a.front==b.front&&a.wall==b.wall&&a.station==b.station&&a.x==b.x&&a.y==b.y;}
inline bool nav(A a){return a==A::Forward||a==A::Left||a==A::Right;}
inline bool hand(A a){return a==A::Pick||a==A::Drop;}
inline bool maintenance(EventPhase p){return p==EventPhase::Early||p==EventPhase::Late||p==EventPhase::Demand;}
inline gnle8::Point pose(gnle15::OwnObs o,int h){
    using namespace gnle19::policy_detail;ck(h>=0&&h<=3,"invalid history heading");
    return {o.x-dx[h],o.y-dy[h]};
}
inline bool point(gnle8::Point p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
inline void obs_ok(gnle15::OwnObs a){
    ck(a.hand>=0&&a.hand<=2&&a.front>=0&&a.front<=2&&a.wall>=-1&&a.wall<=1&&
       a.station>=0&&a.station<=2&&(a.wall==0||(!a.station&&!a.front))&&
       a.x>=-13&&a.x<=13&&a.y>=-13&&a.y<=13,"bad history own observation");
}
inline std::array<std::uint8_t,3> pack(gnle15::OwnObs a){
    obs_ok(a);return {std::uint8_t(a.hand|(a.front<<2)|((a.wall+1)<<4)|(a.station<<6)),
                     std::uint8_t(a.x+16),std::uint8_t(a.y+16)};
}
inline gnle15::OwnObs unpack(const std::uint8_t*p){
    gnle15::OwnObs a{int(p[0]&3),int((p[0]>>2)&3),int((p[0]>>4)&3)-1,
                   int(p[0]>>6),int(p[1])-16,int(p[2])-16};obs_ok(a);return a;
}
inline int pick(const Entry& e){return e.action==A::Pick&&e.pre.wall==0&&!e.pre.hand?e.pre.front:0;}
inline int drop(const Entry& e){return e.action==A::Drop&&e.pre.wall==0&&!e.pre.front?e.pre.hand:0;}
}
class History{
    static constexpr std::uint32_t Magic=0x32483547; // G5H2; absolute Demand and Joint phases after original Named
public:
    static constexpr unsigned HeaderBytes=22,RecordBytes=14,StepCap=128,
                              WireLimit=HeaderBytes+RecordBytes*StepCap+8;
private:
    using Row=std::array<std::uint8_t,RecordBytes>;
    std::array<Row,StepCap> rows_{};
    std::uint64_t owner_=0,world_=0;std::uint8_t count_=0;
    static Row encode(const Entry& e){
        using namespace history_detail;const auto p=pack(e.pre),q=pack(e.post);
        ck(e.step>=1&&e.step<=128&&int(e.phase)>=0&&int(e.phase)<=6&&e.fee>=1&&e.fee<=6&&e.q>=0&&e.q<=32&&
           e.pre_dir>=0&&e.pre_dir<=3&&e.post_dir>=0&&e.post_dir<=3,"invalid typed history record");
        return {std::uint8_t(e.step),std::uint8_t(e.phase),std::uint8_t(e.action),std::uint8_t(e.fee),std::uint8_t(e.q),
                std::uint8_t(e.pre_dir),std::uint8_t(e.post_dir),std::uint8_t(e.moved),
                p[0],p[1],p[2],q[0],q[1],q[2]};
    }
    static Entry decode(const Row&r){
        using namespace history_detail;Entry e{};ck(r[7]<=1,"noncanonical moved flag");
        e.step=r[0];e.phase=EventPhase(r[1]);e.action=A(r[2]);e.fee=r[3];e.q=r[4];e.pre_dir=r[5];e.post_dir=r[6];e.moved=bool(r[7]);
        e.pre=unpack(r.data()+8);e.post=unpack(r.data()+11);e.picked_id=pick(e);e.dropped_id=drop(e);return e;
    }
    struct Totals{int cost=0,q=0,draws=0;bool early=false,late=false,demand=false;};
    Totals validate_rows()const{
        using namespace history_detail;using gnle19::policy_detail::dx;using gnle19::policy_detail::dy;
        ck(owner_&&world_&&count_<=StepCap,"invalid paid history envelope");
        Totals z;Entry prev{};bool held=false;gnle8::Point origin{};
        for(unsigned i=0;i<count_;++i){
            const auto e=decode(rows_[i]);const auto a=e.action;const auto p=e.phase;
            ck(e.step==int(i)+1&&encode(e)==rows_[i]&&(!i||unsigned(p)>=unsigned(prev.phase)),"duplicate/skipped/foreign history phase or step");
            const bool main=nav(a)||hand(a);
            ck(p==EventPhase::Scout?nav(a):maintenance(p)?(nav(a)||a==gnle18::Draw):main,"invalid paid phase/motor");
            ck(!i?e.pre.hand==0:same(prev.post,e.pre)&&prev.post_dir==e.pre_dir,"broken actual observation chain");
            if(i&&e.phase==prev.phase)ck(prev.action!=gnle18::Draw,"extra maintenance motor after Draw");
            if(p==EventPhase::Early)z.early=true;
            if(p==EventPhase::Late)z.late=true;
            if(p==EventPhase::Demand)z.demand=true;
            ck(int(z.early)+int(z.late)+int(z.demand)<=1,"consumed opportunity issued twice");
            const auto x=pose(e.pre,e.pre_dir),y=pose(e.post,e.post_dir);
            ck(point(x)&&point(y)&&(!i?x.x==0&&x.y==0:true),"invalid history odometry");
            const bool moved=a==A::Forward&&e.pre.wall==0;
            int h=(e.pre_dir+(a==A::Left?3:a==A::Right?1:0))%4;
            ck(e.moved==moved&&h==e.post_dir&&y.x==x.x+(moved?dx[e.pre_dir]:0)&&y.y==x.y+(moved?dy[e.pre_dir]:0),"actual paid pose/motor mismatch");
            const int reserve=128-z.cost+z.q,supply=64-z.q;
            ck(e.fee>=1&&e.fee<=6&&reserve>=e.fee&&(moved||e.fee==1),"bad paid history fee");
            if(a==gnle18::Draw){
                ck(!z.draws&&x.x==0&&x.y==0&&!e.pre.hand&&same(e.pre,e.post)&&
                   e.q==std::min(32,std::min(supply,129-reserve))&&e.q>1,"illegal or mismatched history Draw");
                ++z.draws;
            }else ck(e.q==0,"non-Draw minted resource");
            const int pk=pick(e),dp=drop(e);
            ck(e.post.hand==(pk?pk:dp?0:e.pre.hand),"history hand mismatch");
            if(hand(a)){
                ck(e.pre.wall==e.post.wall&&e.pre.station==e.post.station&&
                   e.post.front==(pk?0:dp?dp:e.pre.front),"history hand contact mismatch");
            }
            if(pk){ck(!held,"history double possession");held=true;origin={e.pre.x,e.pre.y};}
            if(dp){ck(held&&!e.pre.station&&(origin.x!=e.pre.x||origin.y!=e.pre.y),"history invalid ordinary Drop");held=false;}
            z.cost+=e.fee;z.q+=e.q;ck(128-z.cost+z.q>=0&&z.q<=32,"history resource overdraft");
            prev=e;
        }
        return z;
    }
public:
    History()=default;
    History(std::uint64_t owner,std::uint64_t world):owner_(owner),world_(world){history_detail::ck(owner&&world,"missing history identity");}
    std::uint64_t owner()const{return owner_;}std::uint64_t world()const{return world_;}
    unsigned size()const{return count_;}
    Entry at(unsigned i)const{history_detail::ck(i<count_,"invalid absolute history ref");return decode(rows_[i]);}
    int cost()const{return validate_rows().cost;}
    int drawn()const{return validate_rows().q;}
    void match(const B& b)const{
        using namespace history_detail;auto z=validate_rows();
        ck(owner_==b.owner()&&world_==b.world()&&count_==b.step()&&z.cost==b.cost()&&
           b.reserve()==128-z.cost+z.q,"history contradicts real body/identity");
        if(count_){auto e=at(count_-1);ck(e.post_dir==b.view().dir&&same(e.post,gnle15::capture(b.view(),b.scene().body)),"history actual last own pose mismatch");}
        else ck(b.step()==0&&b.cost()==0&&b.reserve()==128&&b.at_source()&&!b.view().holding,"nonblank history");
    }
    void append(const Paid&p,const B&b,EventPhase ph,int before_dir){
        using namespace history_detail;
        ck(p.result.accepted&&p.result.code==gnle18::Code::Paid&&p.commit.owner==owner_&&p.commit.world==world_&&
           count_<StepCap&&p.commit.step==count_&&p.post_step==int(count_)+1,"not next actual typed receipt");
        Entry e{p.post_step,ph,p.commit.action,p.result.cost,p.result.q,before_dir,b.view().dir,p.result.moved,
                p.result.picked_id,p.result.dropped_id,p.pre,p.post};
        ck(e.picked_id==pick(e)&&e.dropped_id==drop(e)&&p.result.picked==bool(e.picked_id)&&p.result.dropped==bool(e.dropped_id),"native typed hand result disagrees");
        rows_[count_++]=encode(e);match(b);
    }
    Bytes save()const{
        validate_rows();gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);w.u8(count_);
        for(unsigned i=0;i<count_;++i)for(auto x:rows_[i])w.u8(x);
        w.u64(gnle7::checksum(w.bytes));return w.bytes;
    }
    static History restore(const Bytes& raw,const B& b){
        using namespace history_detail;
        ck(raw.size()>=HeaderBytes+8&&raw.size()<=WireLimit,"invalid typed history wire size");gnle7::Reader r(raw);
        ck(r.u32()==Magic&&r.u8()==1&&r.u64()==b.owner()&&r.u64()==b.world(),"foreign typed history version/owner/world");
        History h(b.owner(),b.world());h.count_=r.u8();
        ck(h.count_<=StepCap&&raw.size()==HeaderBytes+RecordBytes*h.count_+8,"typed history exact size");
        for(unsigned i=0;i<h.count_;++i)for(auto& x:h.rows_[i])x=r.u8();
        ck(r.u64()==gnle7::checksum(Bytes(raw.begin(),raw.end()-8)),"typed history checksum");r.end();
        h.match(b);ck(h.save()==raw,"noncanonical absolute history");return h;
    }
};
static_assert(sizeof(History)<=2048,"compact canonical history memory");
} // namespace gnle25b
