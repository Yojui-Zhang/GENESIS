#pragma once
#include "../growth_23/guided_life.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>

// LIFE-INTEGRITY-01: strict, inspection-only interpretation of original
// GGD1/GL15/GS16/PL17 UNSEALED bytes. No mutable Learner, Skill or Guided
// object is constructed, no observe()/freeze()/motor/teacher is called.
// Existing complete decoder remains unchanged. The raw image is the output.
namespace life_integrity {
namespace partial_detail {
using Bytes=gnle7::Bytes;using O=gnle15::OwnObs;using P=gnle8::Point;using B=gnle21::PaidBody;
inline void ck(bool v,const char*s){if(!v)throw std::invalid_argument(s);}
inline bool token(int i){return i==1||i==2;}
inline bool code(int i){return i==3||i==4;}
inline bool eq(P a,P b){return a.x==b.x&&a.y==b.y;}
inline bool eq(O a,O b){return a.hand==b.hand&&a.front==b.front&&a.wall==b.wall&&a.station==b.station&&a.x==b.x&&a.y==b.y;}
inline bool point(P p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
inline P pos(gnle7::Reader&r){P p{int(r.u8())-12,int(r.u8())-12};ck(point(p),"invalid private coordinate");return p;}
inline void obs_valid(O o){
    ck(o.hand>=0&&o.hand<=2&&o.front>=0&&o.front<=2&&o.wall>=-1&&o.wall<=1&&
       o.station>=0&&o.station<=2&&(o.wall==0||(!o.front&&!o.station))&&
       o.x>=-13&&o.x<=13&&o.y>=-13&&o.y<=13,"invalid recorded own observation");
}
inline O hand_obs(gnle7::Reader&r){O o{};o.hand=r.u8();o.front=r.u8();o.wall=int(r.u8())-1;o.station=r.u8();
    o.x=int(r.u8())-16;o.y=int(r.u8())-16;obs_valid(o);return o;}
inline O skill_obs(gnle7::Reader&r){unsigned f=r.u8();O o{int(f&3),int((f>>2)&3),int((f>>4)&3)-1,int(f>>6),int(r.u8())-16,int(r.u8())-16};obs_valid(o);return o;}
inline void checksum(gnle7::Reader&r,const Bytes& raw,const char*why){
    ck(r.pos+8==raw.size(),"unexpected saved section tail");auto h=r.u64();r.end();ck(h==gnle7::checksum(Bytes(raw.begin(),raw.end()-8)),why);
}
inline void identity(gnle7::Reader&r,std::uint32_t magic,const B&b){
    ck(r.u32()==magic&&r.u8()==1&&r.u64()==b.body().owner()&&r.u64()==b.body().world(),"foreign private identity/schema");
}
inline void own_floor(const B&b,O o){
    if(o.wall<0)return; // censored history is not silently completed
    int i=gnle19::policy_detail::index(o.x,o.y);
    ck(i>=0&&((o.wall==1)?b.evidence().cell(i)==1:b.evidence().cell(i)>=2)&&
       (o.wall!=0||b.work_evidence().station_id(i)==o.station),"historical static sight contradicts retained own map");
}
inline std::optional<int> occupant(const B&b,P p){
    auto i=gnle19::policy_detail::index(p.x,p.y);if(i<0||b.evidence().cell(i)<2)return {};
    auto s=b.body().scene();for(int j=0;j<2;++j)if(s.object_seen[j]&&eq(s.object[j],p))return j+1;return 0;
}
inline bool ordinary(const B&b,P p){int i=gnle19::policy_detail::index(p.x,p.y);return i>=0&&b.evidence().cell(i)>=2&&!b.work_evidence().station_id(i);}
// TRUSTED restore validator only: the old Body::restore has already checked
// GCA1 against its one native world, including its actual held inventory and
// former location. Project exactly one typed own held-origin field to compare
// with the private witnessed Pick. No recorder/world/hidden data in a policy.
inline std::optional<P> actual_held_origin(const B&b){
    const auto p=b.body().physical_bytes_for_recorder();gnle7::Reader q(p);
    auto n=q.u32();ck(n<=gnle11::Carry::WorldWireLimit,"bad native world section");(void)q.blob(n);
    auto m=q.u32();ck(m<=gnle11::Carry::ActorWireLimit,"bad native actor section");auto raw=q.blob(m);q.end();
    gnle7::Reader r(raw);ck(r.u32()==0x31414347u&&r.u32()==1&&r.u64()==b.body().owner()&&r.u64()==b.body().world(),"bad trusted actor domain");
    (void)r.u8();P pose{r.i32(),r.i32()};ck(eq(pose,b.body().scene().body),"trusted own pose mismatch");
    bool known=r.boolean();P origin{r.i32(),r.i32()};ck(known==bool(b.body().view().holding)&&point(origin)&&
       (known||eq(origin,{})),"trusted held-origin contradiction");
    if(known)return origin;return {};
}
struct Span {std::size_t offset=0,size=0;};
struct Rec {O pre{},post{};int action=0,fee=0,kind=0,target=0;};
inline bool fulfilled(O o,int kind,int t){return kind==0?o.hand==t:o.hand==0&&o.wall==0&&o.front==t;}
inline unsigned roles(int n,O pre){return !n?1u:((n==pre.hand?2u:0u)|(n==pre.front?4u:0u));}
struct Cell {unsigned count=0,hand=0,front=0,price=0;bool projected=false,incomplete=false,conflict=false;};
// Cross-check exact saved projections against already present finite evidence.
// This is validation arithmetic only: does not construct/advance a learner,
// infer missing observations, set a capability flag, or change any raw byte.
inline void validate_hand(const Bytes& raw,const B&b,const std::array<Rec,4>& actual,unsigned count){
    ck(raw.size()==118u+16u*count&&count<=4,"invalid partial GL15 section size");
    gnle7::Reader r(raw);identity(r,0x35314c47u,b);
    ck(!r.boolean()&&r.u8()==count,"unearned hand lock or count");
    std::array<Cell,12> cells{};std::array<int,2> by{};int last=0;
    for(unsigned i=0;i<count;++i){
        auto pre=hand_obs(r);int a=r.u8();auto post=hand_obs(r);int fee=r.u8(),kind=r.u8(),t=r.u8();const auto& x=actual[i];
        ck(eq(pre,x.pre)&&eq(post,x.post)&&a==x.action&&fee==x.fee&&kind==x.kind&&t==x.target&&code(a)&&token(t)&&kind<=1,
           "GL15 evidence not the same real GS16 hand event");
        if(!fulfilled(pre,kind,t)&&fulfilled(post,kind,t)){last=a;by[kind]=a;}
        if(pre.wall<0||pre.station)continue;
        const int cl=pre.wall==1?2:pre.front?1:0;auto& c=cells[((pre.hand?1:0)*3+cl)*2+(a==4?1:0)];
        if(!c.count)c.price=unsigned(fee+1);else if(c.price!=unsigned(fee+1))c.price=0;
        ++c.count;unsigned h=roles(post.hand,pre),f=post.wall<0?0u:roles(post.front,pre);
        if(!h||!f){c.incomplete=true;continue;}
        if(!c.projected){c.hand=h;c.front=f;c.projected=true;continue;}
        c.hand&=h;c.front&=f;if(!c.hand||!c.front)c.conflict=true;
    }
    ck(r.u8()==last&&r.u8()==by[0]&&r.u8()==by[1],"partial hand association fabricated");
    for(const auto& c:cells)ck(r.u8()==c.count&&r.u8()==c.hand&&r.u8()==c.front&&r.boolean()==c.projected&&
       r.boolean()==c.incomplete&&r.boolean()==c.conflict&&r.u8()==c.price,"partial hand table contradicts saved receipt evidence");
    checksum(r,raw,"GL15 checksum");
}
} // namespace partial_detail

class PartialGuide {
    using Bytes=gnle7::Bytes;using B=gnle21::PaidBody;using P=gnle8::Point;
    using Span=partial_detail::Span;
    Bytes raw_; // one immutable copy of original GGD1; not a second learned object or map
    std::uint64_t paid_pin_=0;
    Span hands_,skill_,places_;
    unsigned skill_n_=0,hand_n_=0,phase_=0,first_=0;
    P origin_{},destination_{};
    static Span span(gnle7::Reader&r,const Bytes& raw,std::size_t max){
        auto n=r.u32();partial_detail::ck(n>0&&n<=max&&r.pos+n<=raw.size()-8,"bad original private component");
        Span s{r.pos,n};r.pos+=n;return s;
    }
    Bytes bytes(Span s)const{return Bytes(raw_.begin()+s.offset,raw_.begin()+s.offset+s.size);}
public:
    static PartialGuide restore(const Bytes& raw,const B&b){
        using namespace partial_detail;
        // Deliberately limited engineering admission: actual pre-existing
        // paid RESOURCE-refused first guide, no completed transfer or window.
        // No fallback caught from arbitrary failed complete decode.
        ck(b.guiding()&&b.prefix_closed()&&b.prefix_ok()&&b.blocked()&&!b.guide_physical_complete()&&
           !b.window().opened&&!b.window_finished()&&b.body().guard_for_recorder()==1,"not a resource-stranded first guide");
        ck(raw.size()>=68+8&&raw.size()<=2048,"partial GGD1 size");
        PartialGuide m;gnle7::Reader r(raw);identity(r,0x31444747u,b);
        ck(r.u8()==b.body().step()&&r.u8()==b.body().cost()&&r.u8()==b.body().reserve()&&
           r.u64()==gnle8::public_hash(b.body().view()),"private/body clock-resource-observation mismatch");
        m.first_=r.u8();ck(token(m.first_),"missing actual first item");
        (void)r.u64();int cold0=r.u8(),cold1=r.u8();ck(code(cold0)&&code(cold1),"invalid original cold menu");
        m.phase_=r.u8();int attempts=r.u8();
        ck((m.phase_==1||m.phase_==2)&&attempts<=1&&!r.u8()&&!r.u8()&&!r.boolean()&&r.u8()==6,
           "partial guide cannot declare completion/skill qualification");
        m.origin_=pos(r);m.destination_=pos(r);ck(!r.boolean(),"partial guide cannot have named pair");
        ck(!r.boolean()&&!r.boolean()&&!r.boolean()&&!r.u8()&&!r.u8()&&!r.u32()&&!r.boolean()&&eq(pos(r),{})&&
           !r.u8()&&!r.boolean(),"future named task/evidence exists in partial guide");
        m.hands_=span(r,raw,gnle15::Learner::WireCap);m.skill_=span(r,raw,gnle16::Skill::WireCap);
        m.places_=span(r,raw,gnle17::Places::WireCap);checksum(r,raw,"GGD1 checksum");
        m.raw_=raw;
        const auto skil=m.skill_bytes(),hand=m.hand_bytes(),place=m.place_bytes();
        gnle7::Reader s(skil);identity(s,0x36315347u,b);ck(!s.boolean(),"partial GS16 sealed without real terminal receipt");m.skill_n_=s.u8();
        ck(m.skill_n_>0&&m.skill_n_<=128&&m.skill_n_==unsigned(b.body().step())&&skil.size()==41u+4u*m.skill_n_,
           "partial GS16 history size or clock mismatch");
        auto pre=skill_obs(s);own_floor(b,pre);
        int heading=b.body().view().initial_dir;P here{};constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
        auto front=[&](){return P{here.x+dx[heading],here.y+dy[heading]};};
        ck(heading>=0&&heading<4&&!pre.hand&&eq(front(),{pre.x,pre.y}),"nonblank history origin");
        unsigned total=0,prefix_cost=0,take_count=0,context_attempts=0;std::array<Rec,4> actual{};
        for(unsigned i=0;i<m.skill_n_;++i){
            unsigned op=s.u8();int a=op&15,fee=op>>4;auto post=skill_obs(s);
            ck(a>=0&&a<=4&&fee>=1&&fee<=6&&eq(front(),{pre.x,pre.y}),"invalid prior actual motor/charge");
            total+=unsigned(fee);if(i<unsigned(b.prefix_steps())){ck(a<=2,"hand before guide authorization");prefix_cost+=unsigned(fee);}
            own_floor(b,post);
            if(a<=2){
                if(a==0&&pre.wall==0){here.x+=dx[heading];here.y+=dy[heading];ck(point(here),"impossible observed movement");}
                else{
                    ck(fee==1,"nonentry movement charge not one");
                    if(a==1)heading=(heading+3)%4;else if(a==2)heading=(heading+1)%4;
                }
                ck(pre.hand==post.hand,"locomotion changed hand");
            }else{
                // Exact admitted public Pick/Drop affordance consistency only;
                // never call a native motor or expose a recommended action.
                ck(i>=unsigned(b.prefix_steps())&&m.hand_n_<4&&fee==1&&pre.wall==0&&!pre.station&&
                   pre.wall==post.wall&&pre.station==post.station&&eq(P{pre.x,pre.y},P{post.x,post.y}),
                   "illegal or unbound recorded hand contact");
                int kind=take_count?1:0;int cold=kind?cold1:cold0;
                ck(a==(context_attempts?7-cold:cold)&&context_attempts<2&&
                   eq({pre.x,pre.y},kind?m.destination_:m.origin_)&&
                   (kind?(pre.hand==int(m.first_)&&!pre.front):(!pre.hand&&pre.front==int(m.first_))),
                   "history not a legitimate paid first-guide menu attempt");
                ck(!fulfilled(pre,kind,int(m.first_)),"pre-satisfied recorded hand demand");
                int want_hand=pre.hand,want_front=pre.front;
                if(a==3&&!pre.hand&&token(pre.front)){want_hand=pre.front;want_front=0;}
                else if(a==4&&pre.hand&&!pre.front){want_hand=0;want_front=pre.hand;}
                ck(post.hand==want_hand&&post.front==want_front,"recorded hand contradicts actual native physical effect");
                actual[m.hand_n_++]={pre,post,a,fee,kind,int(m.first_)};++context_attempts;
                if(fulfilled(post,kind,int(m.first_))){
                    ck(kind==0&&!take_count,"supposedly incomplete guide already delivered");++take_count;context_attempts=0;
                }
            }
            ck(eq(front(),{post.x,post.y}),"recorded front position inconsistent with settled action");pre=post;
        }
        ck(total==unsigned(b.body().cost())&&prefix_cost==unsigned(b.prefix_cost())&&b.prefix_steps()>0&&
           unsigned(b.prefix_steps())<=m.skill_n_&&eq(here,b.body().scene().body)&&heading==b.body().view().dir&&
           eq(pre,gnle15::capture(b.body().view(),here)),"partial receipt chain does not reach actual retained body");
        // Unsealed GS16 saves a canonical empty demo/edge/association suffix,
        // although its raw actual prior receipts are nonempty.
        ck(!s.u8()&&s.u8()==16&&s.u8()==16&&!s.u8()&&!s.u8()&&!s.u8()&&!s.u8(),"invented learned graph or future evidence");
        checksum(s,skil,"GS16 checksum");
        auto held=actual_held_origin(b);ck(context_attempts==unsigned(attempts),"saved attempts differ from actual paid receipts");
        if(m.phase_==1)ck(!take_count&&!held&&!b.body().view().holding&&ordinary(b,m.origin_)&&
                           occupant(b,m.origin_)==int(m.first_)&&eq(m.destination_,{}),"empty-hand partial guide/body disagreement");
        else ck(take_count==1&&held&&eq(*held,m.origin_)&&b.body().view().holding==int(m.first_)&&
                ordinary(b,m.origin_)&&occupant(b,m.origin_)==0&&ordinary(b,m.destination_)&&occupant(b,m.destination_)==0&&
                !eq(m.origin_,m.destination_),"held token/origin/destination contradict actual partial receipt evidence");
        validate_hand(hand,b,actual,m.hand_n_);
        gnle7::Reader p(place);identity(p,0x37314c50u,b);ck(place.size()==30&&!p.u8(),"future place binding in incomplete guide");checksum(p,place,"PL17 checksum");
        m.paid_pin_=gnle7::checksum(b.save());return m;
    }
    Bytes save(const B&b)const{
        partial_detail::ck(paid_pin_==gnle7::checksum(b.save())&&b.blocked()&&b.guiding(),"private archive cannot attach to changed body");
        return raw_; // original encoding, original field values, original history
    }
    std::size_t retained_capacity_bytes()const{return raw_.capacity();}
    unsigned hand_count()const{return hand_n_;}
    unsigned skill_count()const{return skill_n_;}
    unsigned nodes()const{return 0;}
    unsigned place_count()const{return 0;}
    unsigned target()const{return first_;}
    unsigned guide_phase()const{return phase_;}
    P origin()const{return origin_;}
    P destination()const{return destination_;}
    bool usable()const{return false;}
    bool guided()const{return false;}
    bool guide_done()const{return true;}
    const char* status()const{return "RESTORED_PAUSED_OR_STRANDED";}
    Bytes hand_bytes()const{return bytes(hands_);}
    Bytes skill_bytes()const{return bytes(skill_);}
    Bytes place_bytes()const{return bytes(places_);}
};
static_assert(sizeof(PartialGuide)<=512,"new inspection-only state cap");
} // namespace life_integrity
