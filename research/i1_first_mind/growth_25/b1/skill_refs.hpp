#pragma once
#include "paid_body.hpp"
#include <native20/growth_19/places.hpp>
#include <array>
#include <optional>
#include <stdexcept>

// GNLE23 B1. One actual absolute History belongs to PaidBody; these private
// projections keep only actual event references and bounded learned relations.
// No second raw observation log, re-numbering, world replay, or new motor.
namespace gnle23b1 {
namespace refs_detail {
using U=std::uint64_t;using Bytes=gnle7::Bytes;using P=gnle16::Point;using O=gnle15::OwnObs;
using G=gnle16::FinalGoal;
inline void ck(bool v,const char*m){if(!v)throw std::invalid_argument(m);}
inline bool token(int n){return n==1||n==2;}
inline bool hand(int a){return a==3||a==4;}
inline bool same(P a,P b){return a.x==b.x&&a.y==b.y;}
inline bool inside(P p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
inline bool face(const gnle16::Own& v,P p){return same({v.local.x,v.local.y},p);}
inline bool eq(O a,O b){return a.hand==b.hand&&a.front==b.front&&a.wall==b.wall&&a.station==b.station&&a.x==b.x&&a.y==b.y;}
inline bool req_eq(gnle16::Request a,gnle16::Request b){return a.op==b.op&&same(a.point,b.point)&&a.code==b.code&&a.node==b.node;}
inline void point(gnle7::Writer&w,P p){ck(inside(p),"invalid referenced place");w.u8(std::uint8_t(p.x+12));w.u8(std::uint8_t(p.y+12));}
inline P point(gnle7::Reader&r){P p{int(r.u8())-12,int(r.u8())-12};ck(inside(p),"invalid reference place");return p;}
inline auto event(const History& h,unsigned step){
    ck(step>0&&step<=h.size(),"reference to absent absolute event");
    const auto e=h.at(step-1);ck(unsigned(e.step)==step,"event absolute index mismatch");return e;
}
inline auto hand_event(const History&h,unsigned step){
    auto e=event(h,step);
    ck(e.phase==EventPhase::Guide&&hand(int(e.action))&&!e.q&&e.fee>=1&&e.fee<=6,
       "reference is not a genuine paid GUIDE hand event");
    return e;
}
inline void checksum(gnle7::Reader&r,const Bytes&b){auto sum=r.u64();r.end();ck(sum==gnle7::checksum(Bytes(b.begin(),b.end()-8)),"reference checksum");}
constexpr std::uint8_t Absent=0,ItemSite=1,GoalSite=2,Held=3;
inline std::uint8_t observed(O s,int t,std::uint8_t role){
    if(s.wall!=0||s.station!=0)return Absent;
    if(s.hand==t&&s.front==0)return Held;
    if(s.hand==0&&s.front==t)return role;
    return Absent;
}
inline gnle16::Request request(const gnle16::Own& v,P p,int code,unsigned i){
    if(!inside(p)||!hand(code))return {};
    const bool align=face(v,p);
    return {align?gnle16::Op::Hand:gnle16::Op::Face,p,align?code:-1,static_cast<int>(2*i+unsigned(align))};
}
}

// Original GL15 pure conditional/association formation from actual referenced
// rows only, rebuilt in bounded scratch when needed. No duplicated hand raw
// observations are held or saved as a separate history. The actual learning
// event clock remains the canonical absolute native step.
class HandRefs {
    using U=refs_detail::U;using Bytes=gnle7::Bytes;
    static constexpr std::uint32_t Magic=0x31524847u; // GHR1
    U owner_,world_;
    bool locked_=false;
    std::uint8_t used_=0;
    std::array<std::uint8_t,gnle15::Learner::HistoryCap> steps_{};
    void match(const History&h)const{refs_detail::ck(h.owner()==owner_&&h.world()==world_,"foreign hand reference history");}
public:
    static constexpr unsigned WireCap=35; // header 23 + <=4 refs + checksum 8
    HandRefs(U o,U w):owner_(o),world_(w){refs_detail::ck(o&&w,"missing hand owner");}
    unsigned count()const{return used_;}
    bool frozen()const{return locked_;}
    unsigned ref(unsigned i)const{refs_detail::ck(i<used_,"hand ref range");return steps_[i];}
    gnle15::Learner projection(const History&h,int token)const{
        using namespace refs_detail;match(h);gnle15::Learner result(owner_,world_);
        ck(!used_||refs_detail::token(token),"unbound hand reference target");
        auto kind=gnle15::GoalKind::InHand;bool done=false;
        unsigned prior=0;
        for(unsigned j=0;j<used_;++j){
            const auto step=steps_[j];ck(step>prior&&!done,"duplicate or after-completion hand reference");prior=step;
            const auto e=hand_event(h,step);gnle15::Goal g{kind,token};
            result.observe(e.pre,int(e.action),e.post,e.fee,g); // pure actual evidence; never native
            if(!gnle15::meets(e.pre,g)&&gnle15::meets(e.post,g)){
                if(kind==gnle15::GoalKind::InHand){ck(e.picked_id==token&&!e.dropped_id,"unconfirmed acquired hand");kind=gnle15::GoalKind::AtFront;}
                else{ck(e.dropped_id==token&&!e.picked_id,"unconfirmed placed hand");done=true;}
            }else ck(!e.picked_id&&!e.dropped_id,"unbound physical hand effect");
        }
        if(locked_){ck(done,"locked hand proof requires actual two effects");result.freeze();}
        return result;
    }
    void append(const History&h,unsigned step,int token){
        using namespace refs_detail;match(h);ck(!locked_&&used_<steps_.size()&&(!used_||step>steps_[used_-1]),"invalid hand reference append");
        (void)hand_event(h,step);steps_[used_++]=std::uint8_t(step);(void)projection(h,token);
    }
    void freeze(const History&h,int token){
        refs_detail::ck(!locked_,"duplicate hand seal");locked_=true;(void)projection(h,token);
    }
    Bytes save()const{
        gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);w.boolean(locked_);w.u8(used_);
        for(unsigned i=0;i<used_;++i)w.u8(steps_[i]);w.u64(gnle7::checksum(w.bytes));return w.bytes;
    }
    // Canonical reconstruction FROM the full typed original, not from
    // attacker-supplied references. Exact equality rejects gaps, duplication,
    // foreign owner, nonexistent and DRAW-as-hand even after checksum rewrite.
    static HandRefs restore(const Bytes& b,const History&h,int token,bool complete){
        using namespace refs_detail;ck(b.size()>=31&&b.size()<=WireCap,"hand reference wire length");
        gnle7::Reader r(b);ck(r.u32()==Magic&&r.u8()==1&&r.u64()==h.owner()&&r.u64()==h.world(),"hand reference owner/version");
        ck(r.boolean()==complete,"hand seal contradicts actual guide");unsigned n=r.u8();
        ck(n<=gnle15::Learner::HistoryCap&&b.size()==31+n,"hand reference count");
        unsigned last=0;for(unsigned j=0;j<n;++j){unsigned step=r.u8();ck(step>last,"nonascending hand reference");last=step;(void)hand_event(h,step);}
        checksum(r,b);
        HandRefs out(h.owner(),h.world());
        for(unsigned j=0;j<h.size();++j){const auto e=h.at(j);if(e.phase==EventPhase::Guide&&hand(int(e.action)))out.append(h,unsigned(e.step),token);}
        if(complete)out.freeze(h,token);
        ck(out.save()==b,"hand references do not equal original actual evidence");return out;
    }
};

// Exact GS16 role/from/to/code derivation, restricted to eligible actual GUIDE
// hand effects. Scout and all intervening paid events remain in History;
// a typed EARLY/LATE/DRAW never becomes a skill event. Edge.step is ABSOLUTE.
class SkillRef {
    using U=refs_detail::U;using Bytes=gnle7::Bytes;using P=refs_detail::P;using G=refs_detail::G;
    using Request=gnle16::Request;using Own=gnle16::Own;
    static constexpr std::uint32_t Magic=0x31525347u; // GSR1
    struct Edge{std::uint8_t step=0,role=0,from=0,to=0,code=0;};
    U owner_,world_;
    std::uint8_t end_=0,used_=0,graph_=0;
    G demo_{};
    std::array<Edge,gnle16::Skill::EffectCap> edges_{};
    std::array<std::uint8_t,2> assoc_{};
    void match(const History&h)const{refs_detail::ck(h.owner()==owner_&&h.world()==world_,"foreign skill reference history");}
    void derive(const History&h){
        using namespace refs_detail;
        P origin{};bool have_origin=false,linear=true;std::array<bool,4> visited{};std::uint8_t prior=Absent;
        for(unsigned i=0;i<end_;++i){
            const auto e=h.at(i);
            ck(unsigned(e.step)==i+1,"unrenumbered guide history");
            if(e.phase!=EventPhase::Guide||!hand(int(e.action)))continue;
            const auto a=e.pre,b=e.post;const auto code=std::uint8_t(e.action);
            if(a.hand!=demo_.token&&b.hand==demo_.token)assoc_[0]=code;
            if(a.hand==demo_.token&&b.hand==0&&b.wall==0&&b.front==demo_.token&&same({b.x,b.y},demo_.dest))assoc_[1]=code;
            if(a.hand==b.hand&&a.front==b.front)continue; // actual no-effect retained in History
            if(used_==edges_.size()){used_=0;edges_={};graph_=0;return;} // exact old unsupported overflow
            P p{a.x,a.y};std::uint8_t role=Absent;
            if(same(p,demo_.dest))role=GoalSite;
            else{
                if(!have_origin&&a.wall==0&&a.front==demo_.token&&!a.hand){origin=p;have_origin=true;}
                if(have_origin&&same(p,origin))role=ItemSite;
            }
            const auto from=observed(a,demo_.token,role),to=observed(b,demo_.token,role);
            const bool first=used_==0;
            edges_[used_++]={std::uint8_t(e.step),role,from,to,code};
            if(first&&from)visited[from]=true;
            if(!role||!from||!to||from==to||(first?from!=ItemSite:from!=prior)||visited[to])linear=false;
            if(to)visited[to]=true;prior=to;
        }
        if(linear&&used_>=2&&prior==GoalSite)graph_=used_;
    }
public:
    static constexpr unsigned WireCap=37+5*gnle16::Skill::EffectCap;
    SkillRef(U o,U w):owner_(o),world_(w){refs_detail::ck(o&&w,"missing skill owner");}
    bool frozen()const{return end_!=0;}
    unsigned nodes()const{return 2u*graph_;}
    unsigned terminal_step()const{return end_;}
    unsigned edge_count()const{return used_;}
    unsigned edge_ref(unsigned i)const{refs_detail::ck(i<used_,"edge index");return edges_[i].step;}
    bool freeze(const History&h,unsigned step,G demo){
        using namespace refs_detail;match(h);ck(!end_&&token(demo.token)&&inside(demo.dest),"invalid new skill freeze");
        const auto e=hand_event(h,step);
        ck(e.dropped_id==demo.token&&!e.post.hand&&e.post.wall==0&&!e.post.station&&e.post.front==demo.token&&
           same({e.post.x,e.post.y},demo.dest),"no actual terminal GUIDE Drop");
        end_=std::uint8_t(step);demo_=demo;derive(h);return graph_!=0;
    }
    // Exact previous B34 learned relation consumer; no action lookup from
    // native truth/teacher. Demo coordinates are archival only.
    Request choose(gnle16::Arm arm,const Own&v,G g,unsigned)const{
        using namespace refs_detail;ck(arm==gnle16::Arm::B34&&token(g.token)&&inside(g.dest),"unregistered skill consumer");
        if(!v.local.hand&&v.at_dest&&*v.at_dest==g.token)return {gnle16::Op::Done,{},-1,-1};
        if(!end_||!graph_)return {};
        std::uint8_t state=Absent;
        if(v.local.hand==g.token)state=Held;
        else if(!v.local.hand){auto p=v.item[unsigned(g.token-1)];if(p&&v.at_dest&&*v.at_dest==0&&!same(*p,g.dest))state=ItemSite;}
        if(!state)return {};
        for(unsigned i=0;i<graph_;++i){
            auto e=edges_[i];if(e.from!=state)continue;
            std::optional<P> p;if(e.role==GoalSite)p=g.dest;else if(e.role==ItemSite)p=v.item[unsigned(g.token-1)];
            if(!p)return {};
            if(e.role==GoalSite&&(!v.at_dest||(*v.at_dest!=0&&*v.at_dest!=g.token)))return {};
            if(face(v,*p)&&observed(v.local,g.token,e.role)!=e.from)return {};
            return request(v,*p,e.code,i);
        }
        return {};
    }
    Bytes save()const{
        gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);
        w.u8(end_);w.u8(std::uint8_t(demo_.token));refs_detail::point(w,demo_.dest);w.u8(used_);w.u8(graph_);
        for(unsigned i=0;i<used_;++i){auto e=edges_[i];w.u8(e.step);w.u8(e.role);w.u8(e.from);w.u8(e.to);w.u8(e.code);}
        w.u8(assoc_[0]);w.u8(assoc_[1]);w.u64(gnle7::checksum(w.bytes));return w.bytes;
    }
    static SkillRef restore(const Bytes&b,const History&h,unsigned end,G demo){
        using namespace refs_detail;ck(b.size()>=37&&b.size()<=WireCap,"skill reference wire length");
        gnle7::Reader r(b);ck(r.u32()==Magic&&r.u8()==1&&r.u64()==h.owner()&&r.u64()==h.world(),"skill ref owner/version");
        unsigned actual_end=r.u8(),t=r.u8();auto p=refs_detail::point(r);unsigned n=r.u8(),g=r.u8();
        ck(actual_end==end&&t==unsigned(demo.token)&&same(p,demo.dest)&&n<=gnle16::Skill::EffectCap&&
           (g==0||(g==n&&g>=2))&&b.size()==37+5*n,"skill ref metadata mismatch");
        unsigned last=0;
        for(unsigned i=0;i<n;++i){unsigned step=r.u8();ck(step>last&&step<=end,"invalid absolute edge reference");last=step;
            const auto e=hand_event(h,step);auto role=r.u8(),from=r.u8(),to=r.u8(),code=r.u8();
            ck(role<=GoalSite&&from<=Held&&to<=Held&&code==unsigned(e.action)&&(e.pre.hand!=e.post.hand||e.pre.front!=e.post.front),
               "edge not an actual referenced GUIDE effect");}
        (void)r.u8();(void)r.u8();checksum(r,b);
        SkillRef out(h.owner(),h.world());
        if(end)out.freeze(h,end,demo);
        else ck(!demo.token&&!n&&!g,"unformed skill fabricated");
        ck(out.save()==b,"derived graph not equal to its actual original references");return out;
    }
    // Read-only compatibility on an actually contiguous old-compatible
    // SCOUT/GUIDE stream. Ineligible as soon as any other phase occurred.
    // This temporary prior decoder never becomes a second resident history,
    // nor is ever available on the early-integrated path. No world operation.
    std::optional<gnle16::Skill> legacy(const History&h)const{
        using namespace refs_detail;match(h);if(!end_)return {};
        for(unsigned i=0;i<end_;++i){const auto e=h.at(i);
            if((e.phase!=EventPhase::Scout&&e.phase!=EventPhase::Guide)||e.q)return {};
            ck(unsigned(e.step)==i+1,"legacy absolute step");
        }
        gnle16::Skill old(owner_,world_);
        for(unsigned i=0;i<end_;++i){const auto e=h.at(i);old.observe(e.step,e.pre,int(e.action),e.post,e.fee);}
        const bool supported=old.freeze(demo_);ck(supported==bool(graph_)&&old.nodes()==nodes(),"legacy supported graph mismatch");
        const auto bytes=old.save();const std::size_t at=29u+4u*end_;
        ck(bytes[at]==used_&&bytes[at+1]==graph_,"legacy graph count mismatch");
        for(unsigned i=0;i<used_;++i){const auto e=edges_[i];const auto j=at+2+9*i;
            ck(bytes[j]==e.step&&bytes[j+1]==e.role&&bytes[j+2]==e.from&&bytes[j+3]==e.to&&bytes[j+4]==e.code,"legacy edge mismatch");}
        ck(bytes[at+2+9*used_]==assoc_[0]&&bytes[at+3+9*used_]==assoc_[1],"legacy association mismatch");
        return old;
    }
};
static_assert(sizeof(HandRefs)+sizeof(SkillRef)<=256,"reference skill state cap");
} // namespace gnle23b1
