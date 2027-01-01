#pragma once
#include "paid_body.hpp"
#include <native20/growth_19/places.hpp>
#include <array>
#include <optional>
#include <vector>
#include <stdexcept>

// GNLE21 adaptation of growth_17/activity.cpp, growth_18/activity.cpp and
// guided_preview_01/session.cpp. Same unmodified Learner, Skill and Places.
// Motor proposals only; learn exclusively from the settled PaidBody receipts.
// No second Carry, native authority calls, engine-answer comparator or future
// task in the owner. The independent teacher names observed slots only.
namespace gnle21 {
namespace guide_detail {
using P=gnle8::Point;using A=gnle::Action;using B=gnle18::Body;using O=gnle15::OwnObs;
using gnle19::policy_detail::ck;
using gnle19::policy_detail::K;using gnle19::policy_detail::N;
using gnle20::work_detail::ix;using gnle20::work_detail::xy;
using gnle20::work_detail::neighbor;using gnle20::work_detail::same;
inline bool motion(A a){return a==A::Forward||a==A::Left||a==A::Right;}
inline bool hand(A a){return int(a)==3||int(a)==4;}
inline bool token(int t){return t==1||t==2;}
inline bool equal(O a,O b){return a.hand==b.hand&&a.front==b.front&&a.wall==b.wall&&a.station==b.station&&a.x==b.x&&a.y==b.y;}
inline bool live(const B&b){return !b.done()&&b.view().remaining>0;}
inline O local(const B&b){return gnle15::capture(b.view(),b.scene().body);}
inline bool face(const B&b,P p){auto o=local(b);return same({o.x,o.y},p);}
inline std::optional<int> at(const PaidBody& b,P p){
    int i=ix(p);if(i<0||b.evidence().cell(i)<2)return {};
    auto s=b.body().scene();for(int j=0;j<2;++j)if(s.object_seen[j]&&same(s.object[j],p))return j+1;
    return 0;
}
inline bool ordinary(const PaidBody& b,P p){
    int i=ix(p);return i>=0&&b.evidence().cell(i)>=2&&!b.work_evidence().station_id(i);
}
inline std::optional<A> face_step(const PaidBody& b,P p){
    // Same own-floor stance BFS already used by GNLE20; when NOT facing,
    // that routine returns only motion, even for an occupied target cell.
    if(face(b.body(),p))return {};
    int i=ix(p);if(i<0||b.evidence().cell(i)<2)return {};
    auto a=gnle20::work_detail::toward_drop(b.body(),b.evidence(),i);
    if(a)ck(motion(*a),"nonlocomotion during coordinate-facing");return a;
}
inline std::vector<P> pool(const PaidBody& b,P exclude){
    // Exact old actor-local ordinary empty reachable-stance pool, y-major.
    // A known birth floor is allowed if ordinary, as in old Carry::drop_sites.
    std::array<std::uint8_t,K> reachable{};int start=ix(b.body().scene().body);
    ck(start>=0&&b.evidence().cell(start)>=2,"body not on known floor");
    reachable[start]=1;
    for(int k=0;k<128;++k){bool more=false;
        for(int i=0;i<K;++i)if(reachable[i])for(int d=0;d<4;++d){
            int j=neighbor(i,d);if(j>=0&&!reachable[j]&&b.evidence().cell(j)>=2){reachable[j]=1;more=true;}
        }if(!more)break;
    }
    auto stance=[&](int i){for(int d=0;d<4;++d){int j=neighbor(i,d);if(j>=0&&reachable[j])return true;}return false;};
    auto s=b.body().scene();std::vector<P> out;out.reserve(K);
    for(int i=0;i<K;++i){
        auto p=xy(i);
        if(!ordinary(b,p)||same(p,exclude)||!stance(i))continue;
        if((s.object_seen[0]&&same(s.object[0],p))||(s.object_seen[1]&&same(s.object[1],p)))continue;
        out.push_back(p);
    }return out;
}
inline bool achieved(const PaidBody& b,gnle16::FinalGoal g){return !b.body().view().holding&&at(b,g.dest)==g.token;}
}
class Guided {
    using B=PaidBody;using P=guide_detail::P;using A=guide_detail::A;using O=guide_detail::O;
    using Bytes=gnle7::Bytes;using G=gnle15::Goal;using Kind=gnle15::GoalKind;
    enum class Why:std::uint8_t {NONE,ACTIVE,COMPLETE,UNSUPPORTED,UNKNOWN,NO_ROUTE,RESOURCE,ILLEGAL,BLOCKED,
        CLOCK,NO_SITE,NO_EFFECT,WRONG_HAND,NOT_TWO_PAYABLE};
    static constexpr std::uint32_t Magic=0x31444747u; // GGD1, inner private section
    static constexpr int NoCmd=255;
    std::uint64_t owner_,world_,site_rank_=0;
    gnle15::Learner hands_;
    gnle16::Skill skill_;
    gnle17::Places places_;
    std::optional<gnle17::Candidates> pair_;
    std::uint8_t first_=0,guide_phase_=0,attempts_=0,pending_=NoCmd,guide_step_=0,guide_cost_=0;
    std::array<std::uint8_t,2> cold_{{3,3}};
    P origin_{},dest_{},named_origin_{};
    gnle17::SymbolWork named_{};
    bool first_placed_=false,named_started_=false,named_picked_=false,named_dropped_=false;
    Why guide_why_=Why::NONE,named_why_=Why::NONE;
    std::optional<gnle16::Request> last_no_effect_;
    unsigned named_cursor_=0;
    explicit Guided(std::uint64_t owner,std::uint64_t world):owner_(owner),world_(world),hands_(owner,world),skill_(owner,world),places_(owner,world){}
    static void ck(bool x,const char*m){guide_detail::ck(x,m);}
    void bind(const B& b)const{ck(owner_&&world_&&owner_==b.body().owner()&&world_==b.body().world(),"foreign private guided owner");}
    static const char* why(Why v){
        switch(v){
        case Why::NONE:return "NONE";case Why::ACTIVE:return "ACTIVE";case Why::COMPLETE:return "COMPLETE";
        case Why::UNSUPPORTED:return "SKILL_UNSUPPORTED";case Why::UNKNOWN:return "UNKNOWN";case Why::NO_ROUTE:return "NO_KNOWN_ROUTE";
        case Why::RESOURCE:return "RESOURCE";case Why::ILLEGAL:return "ILLEGAL";case Why::BLOCKED:return "BLOCKED";
        case Why::CLOCK:return "LIFE_EXHAUSTED";case Why::NO_SITE:return "NO_LEGAL_SITE";case Why::NO_EFFECT:return "REPEATED_NO_EFFECT";
        case Why::WRONG_HAND:return "WRONG_HAND";case Why::NOT_TWO_PAYABLE:return "NOT_A_TWO_PAYABLE_CUT";}
        throw std::logic_error("bad guide result");
    }
    static Why refused(gnle18::Code v){return v==gnle18::Code::Resource?Why::RESOURCE:v==gnle18::Code::Blocked?Why::BLOCKED:Why::ILLEGAL;}
    std::optional<A> request(A a){ck(pending_==NoCmd,"unsettled guided motor");pending_=std::uint8_t(a);return a;}
    void validate_receipt(const Paid&r,const B&b)const{
        using namespace guide_detail;bind(b);
        ck(r.commit.owner==owner_&&r.commit.world==world_&&r.post_step==b.body().step()&&
           equal(r.post,local(b.body())),"unbound public paid receipt");
        if(r.result.accepted)ck(r.result.code==gnle18::Code::Paid&&r.commit.step+1==r.post_step&&
           r.result.cost>=1&&r.result.cost<=6&&r.result.total==b.body().cost()&&!r.result.q,"learning without actual paid receipt");
        else ck(r.commit.step==r.post_step&&!r.result.cost&&!r.result.q&&equal(r.pre,r.post),"failed receipt modified learning observation");
    }
    G goal()const{return {guide_phase_==1?Kind::InHand:Kind::AtFront,int(first_)};}
    P target_point()const{return guide_phase_==1?origin_:dest_;}
    std::optional<A> guide_stop(Why w){guide_why_=w;return {};}
    bool legal_hand(const B&b,int code)const{
        using namespace guide_detail;auto o=local(b.body());
        if(!live(b.body())||(code!=3&&code!=4))return false;
        // Only the original Carry restriction on a potentially effectful
        // Drop: a held object's origin or a station is not a lawful new site.
        if(code!=4||!o.hand||o.wall!=0||o.front)return true;
        return !o.station&&!same({o.x,o.y},first_placed_?named_origin_:origin_);
    }
    gnle16::Own own(const B&b,gnle16::FinalGoal g)const{
        using namespace guide_detail;gnle16::Own o{};const auto s=b.body().scene();o.local=local(b.body());
        for(int j=0;j<2;++j)if(s.object_seen[j])o.item[j]=s.object[j];
        if(o.local.hand==g.token&&named_picked_)o.held_origin=named_origin_;
        o.at_dest=at(b,g.dest);return o;
    }
    static void point(gnle7::Writer&w,P p){w.u8(std::uint8_t(p.x+12));w.u8(std::uint8_t(p.y+12));}
    static P point(gnle7::Reader&r){P p{int(r.u8())-12,int(r.u8())-12};ck(guide_detail::ix(p)>=0,"invalid saved own place");return p;}
public:
    static Guided birth(const B&b){ck(b.body().step()==0&&b.body().cost()==0&&!b.body().view().holding,"nonblank guided birth");return Guided(b.body().owner(),b.body().world());}
    std::size_t private_bytes()const{return sizeof(Guided);}
    unsigned nodes()const{return skill_.nodes();}
    unsigned hand_count()const{return unsigned(hands_.count());}
    unsigned place_count()const{return places_.count();}
    bool guided()const{return first_placed_&&hands_.frozen()&&skill_.frozen()&&skill_.nodes()>0;}
    bool guide_completed()const{return first_placed_;}
    bool guide_done()const{return guide_why_!=Why::NONE&&guide_why_!=Why::ACTIVE;}
    const char* guide_reason()const{return why(guide_why_);}
    int guide_target()const{return first_;}
    P guide_destination()const{return dest_;}
    bool named_done()const{return named_started_&&named_why_!=Why::ACTIVE;}
    bool named_success()const{return named_why_==Why::COMPLETE;}
    const char* named_reason()const{return why(named_why_);}
    const char* reason()const{return named_reason();}
    int named_target()const{return named_.object;}
    std::uint32_t named_symbol()const{return named_.name;}
    std::optional<gnle17::Candidates> pair()const{return pair_;}
    Bytes hand_bytes()const{return hands_.save();} Bytes skill_bytes()const{return skill_.save();} Bytes place_bytes()const{return places_.save();}
    void record_scout(const Paid&r,const B&b){
        validate_receipt(r,b);ck(!first_&&!skill_.frozen()&&guide_detail::motion(r.commit.action),"non-scout in first history");
        if(r.result.accepted)skill_.observe(r.post_step,r.pre,int(r.commit.action),r.post,r.result.cost);
    }
    bool begin_guide(const B&b,int obj,std::uint64_t site,const std::array<int,4>& cold){
        using namespace guide_detail;bind(b);auto s=b.body().scene();
        if(first_||!b.guiding()||!token(obj)||!live(b.body())||b.body().step()==0||
           b.body().view().holding||!s.object_seen[0]||!s.object_seen[1])return false;
        ck((cold[0]==3||cold[0]==4)&&(cold[1]==3||cold[1]==4),"cold hand menu");
        first_=std::uint8_t(obj);site_rank_=site;cold_={std::uint8_t(cold[0]),std::uint8_t(cold[1])};
        origin_=s.object[obj-1];guide_phase_=1;guide_why_=Why::ACTIVE;return true;
    }
    std::optional<A> next_guide(const B&b){
        using namespace guide_detail;bind(b);ck(pending_==NoCmd,"unsettled guide");
        if(guide_why_!=Why::ACTIVE)return {};
        if(!live(b.body()))return guide_stop(Why::CLOCK);
        const P p=target_point();auto g=goal();const auto o=local(b.body());
        if((guide_phase_==1&&o.hand)||(guide_phase_==2&&o.hand!=first_))return guide_stop(Why::WRONG_HAND);
        if(!face(b.body(),p)){
            auto a=face_step(b,p);return a?request(*a):guide_stop(Why::NO_ROUTE);
        }
        // Original two-context hand-menu qualification, but no affordability
        // query: actual Body may reject either payable attempt, and no learning
        // takes place if it does. The chooser is given no answer/semantic bit.
        if(o.wall!=0||o.station||!ordinary(b,p)||at(b,p)!=(guide_phase_==1?int(first_):0)||
           (guide_phase_==2&&same(p,origin_))||gnle15::meets(o,g))return guide_stop(Why::NOT_TWO_PAYABLE);
        if(attempts_>=2)return guide_stop(Why::NO_EFFECT);
        const int first=hands_.choose(o,g,cold_[guide_phase_-1]).b0.code;
        ck(first==cold_[guide_phase_-1],"non-cold guided operation");
        const int code=attempts_==0?first:7-first;
        ck(legal_hand(b,code),"guided operation would violate native ordinary site");
        return request(A(code));
    }
    void guide_receipt(const Paid&r,const B&b){
        using namespace guide_detail;validate_receipt(r,b);const auto a=r.commit.action;
        ck(guide_why_==Why::ACTIVE&&pending_==int(a),"unrequested guided receipt");pending_=NoCmd;
        if(!r.result.accepted){guide_why_=refused(r.result.code);return;}
        skill_.observe(r.post_step,r.pre,int(a),r.post,r.result.cost);
        if(hand(a)){
            auto g=goal();hands_.observe(r.pre,int(a),r.post,r.result.cost,g);++attempts_;
            if(!gnle15::meets(r.post,g)){
                if(attempts_>=2)guide_why_=Why::NO_EFFECT;
                return;
            }
            ck(!gnle15::meets(r.pre,g),"already fulfilled guided receipt");
            if(guide_phase_==1){
                ck(r.result.picked&&r.result.picked_id==first_&&at(b,origin_)==0,"unconfirmed actual guide Pick");
                auto sites=pool(b,origin_);if(sites.empty()){guide_why_=Why::NO_SITE;return;}
                dest_=sites[site_rank_%sites.size()];guide_phase_=2;attempts_=0;
            }else{
                ck(r.result.dropped&&r.result.dropped_id==first_&&achieved(b,{int(first_),dest_})&&at(b,origin_)==0,
                   "unconfirmed actual guided relocation");
                first_placed_=true;guide_step_=std::uint8_t(b.body().step());guide_cost_=std::uint8_t(b.body().cost());
                hands_.freeze();const bool supported=skill_.freeze({int(first_),dest_});
                guide_why_=supported?Why::COMPLETE:Why::UNSUPPORTED;
            }
        }
    }
    bool seal_pair(const B&b,std::uint64_t a,std::uint64_t c){
        using namespace guide_detail;bind(b);if(pair_||!guided()||places_.count()||!b.guiding())return false;
        auto s=b.body().scene();const int other=3-first_;
        if(!s.object_seen[other-1]||!ordinary(b,s.object[other-1])||b.body().view().holding)return false;
        auto sites=pool(b,s.object[other-1]);pair_=gnle17::select_places(sites,a,c,owner_,world_);return bool(pair_);
    }
    gnle17::PlaceStatus teach(const B&b,std::uint32_t symbol,int slot){
        using namespace guide_detail;bind(b);
        if(!guided()||!pair_||!b.guiding()||named_started_||slot<0||slot>1||
           b.body().view().holding||!ordinary(b,pair_->at[slot])||at(b,pair_->at[slot])!=0)return gnle17::PlaceStatus::Invalid;
        return places_.teach(owner_,world_,symbol,slot,*pair_,places_.count()+1);
    }
    std::optional<gnle16::FinalGoal> resolve(const B&b,int obj,std::uint32_t symbol)const{
        bind(b);return places_.resolve(owner_,world_,{obj,symbol,true});
    }
    // C2 direct exact same-information verification: no alternate model,
    // no native operation and no new target supplied to the actual skill.
    gnle16::Request check_named(const B&b,int obj,std::uint32_t symbol)const{
        auto g=resolve(b,obj,symbol);if(!g||!guided())return {};
        return skill_.choose(gnle16::Arm::B34,own(b,*g),*g,named_cursor_);
    }
    bool begin_named(const B&b,int obj,std::uint32_t symbol){
        using namespace guide_detail;bind(b);
        if(named_started_||!b.named_work_ready()||!guided()||places_.count()!=2||obj!=3-first_)return false;
        auto g=resolve(b,obj,symbol);if(!g)return false; // unknown causes no history or action
        named_={obj,symbol,true};named_started_=true;named_why_=Why::ACTIVE;
        auto s=b.body().scene();if(s.object_seen[obj-1])named_origin_=s.object[obj-1];else named_why_=Why::UNKNOWN;
        if(b.body().view().holding)named_why_=Why::WRONG_HAND;
        return true;
    }
    std::optional<A> next_named(const B&b){
        using namespace guide_detail;bind(b);ck(pending_==NoCmd,"unsettled named work");
        if(!named_started_||named_why_!=Why::ACTIVE)return {};
        auto stop=[&](Why w)->std::optional<A>{named_why_=w;return {};};
        auto g=resolve(b,named_.object,named_.name);ck(bool(g),"lost actual taught name");
        const auto o=own(b,*g);const auto q=skill_.choose(gnle16::Arm::B34,o,*g,named_cursor_);
        if(q.op==gnle16::Op::Unknown)return stop(Why::UNKNOWN);
        if(q.op==gnle16::Op::Done){
            ck(achieved(b,*g)&&named_picked_&&named_dropped_,"false named delivery claim");
            return stop(Why::COMPLETE);
        }
        if(!live(b.body()))return stop(Why::CLOCK);
        if(q.op==gnle16::Op::Face){
            auto a=face_step(b,q.point);if(!a)return stop(Why::NO_ROUTE);
            last_no_effect_.reset();return request(*a);
        }
        ck(q.op==gnle16::Op::Hand,"unexpected private skill operation");
        if(!face(b.body(),q.point)||!legal_hand(b,q.code))return stop(Why::ILLEGAL);
        if(last_no_effect_&&last_no_effect_->node==q.node&&last_no_effect_->code==q.code&&same(last_no_effect_->point,q.point))
            return stop(Why::NO_EFFECT);
        // Save requested contact only if no effect follows. This is not an
        // extra goal/answer; request is exactly the frozen learned graph.
        last_no_effect_=q;return request(A(q.code));
    }
    void named_receipt(const Paid&r,const B&b){
        using namespace guide_detail;validate_receipt(r,b);const auto a=r.commit.action;
        ck(named_started_&&named_why_==Why::ACTIVE&&pending_==int(a),"unrequested named receipt");
        pending_=NoCmd;if(!r.result.accepted){named_why_=refused(r.result.code);return;}
        // Deliberately NO hands_.observe, skill_.observe, freeze, or teaching.
        if(hand(a)){
            ++named_cursor_;
            if(r.pre.hand!=r.post.hand||r.pre.front!=r.post.front)last_no_effect_.reset();
            if(r.result.picked){ck(r.result.picked_id==named_.object&&!named_picked_,"wrong actual named Pick");named_picked_=true;}
            if(r.result.dropped){
                auto g=resolve(b,named_.object,named_.name);
                ck(g&&r.result.dropped_id==named_.object&&named_picked_&&!named_dropped_&&achieved(b,*g),"wrong actual named Drop");
                named_dropped_=true;
            }
        }
    }
    Bytes save(const B&b)const{
        bind(b);ck(pending_==NoCmd,"cannot save pending native operation");
        gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);
        w.u8(std::uint8_t(b.body().step()));w.u8(std::uint8_t(b.body().cost()));w.u8(std::uint8_t(b.body().reserve()));w.u64(gnle8::public_hash(b.body().view()));
        w.u8(first_);w.u64(site_rank_);for(auto x:cold_)w.u8(x);w.u8(guide_phase_);w.u8(attempts_);
        w.u8(guide_step_);w.u8(guide_cost_);w.boolean(first_placed_);w.u8(std::uint8_t(guide_why_));point(w,origin_);point(w,dest_);
        w.boolean(bool(pair_));if(pair_)for(auto p:pair_->at)point(w,p);
        w.boolean(named_started_);w.boolean(named_picked_);w.boolean(named_dropped_);w.u8(std::uint8_t(named_why_));
        w.u8(std::uint8_t(named_.object));w.u32(named_.name);w.boolean(named_.authorized);point(w,named_origin_);
        w.u8(std::uint8_t(named_cursor_));w.boolean(bool(last_no_effect_));
        if(last_no_effect_){point(w,last_no_effect_->point);w.u8(std::uint8_t(last_no_effect_->code));w.u8(std::uint8_t(last_no_effect_->node));}
        for(auto p:{hand_bytes(),skill_bytes(),place_bytes()}){w.u32(std::uint32_t(p.size()));w.blob(p);}
        w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()<=4096,"private guided wire cap");return w.bytes;
    }
    static Guided restore(const Bytes&p,const B&b){
        ck(p.size()<=4096&&p.size()>=40,"invalid private guided wire");gnle7::Reader r(p);
        ck(r.u32()==Magic&&r.u8()==1&&r.u64()==b.body().owner()&&r.u64()==b.body().world(),"foreign guided envelope");
        Guided m(b.body().owner(),b.body().world());
        ck(r.u8()==b.body().step()&&r.u8()==b.body().cost()&&r.u8()==b.body().reserve()&&r.u64()==gnle8::public_hash(b.body().view()),"inconsistent guided/body cut");
        m.first_=r.u8();m.site_rank_=r.u64();for(auto&x:m.cold_)x=r.u8();m.guide_phase_=r.u8();m.attempts_=r.u8();
        m.guide_step_=r.u8();m.guide_cost_=r.u8();m.first_placed_=r.boolean();
        auto reason=[&](){auto t=r.u8();ck(t<=std::uint8_t(Why::NOT_TWO_PAYABLE),"bad private status");return Why(t);};
        m.guide_why_=reason();m.origin_=point(r);m.dest_=point(r);
        if(r.boolean()){auto a=point(r),c=point(r);ck(!guide_detail::same(a,c),"duplicate actual candidates");m.pair_=gnle17::Candidates{{a,c},m.owner_,m.world_};}
        m.named_started_=r.boolean();m.named_picked_=r.boolean();m.named_dropped_=r.boolean();m.named_why_=reason();
        m.named_.object=r.u8();m.named_.name=r.u32();m.named_.authorized=r.boolean();m.named_origin_=point(r);m.named_cursor_=r.u8();
        if(r.boolean()){auto q=point(r);int code=r.u8(),node=r.u8();ck((code==3||code==4)&&node<int(gnle16::Skill::NodeCap),"invalid last learned request");m.last_no_effect_=gnle16::Request{gnle16::Op::Hand,q,code,node};}
        auto read=[&](unsigned cap){auto n=r.u32();ck(n>0&&n<=cap,"private component cap");return r.blob(n);};
        auto h=read(gnle15::Learner::WireCap),s=read(gnle16::Skill::WireCap),q=read(gnle17::Places::WireCap);
        auto sum=r.u64();r.end();ck(sum==gnle7::checksum(Bytes(p.begin(),p.end()-8)),"guided checksum");
        // Historical failed unsealed attempts are saved but not admitted to this
        // prior frozen decoder. No manufactured training or re-teach.
        ck(m.first_placed_&&m.guide_why_==Why::COMPLETE&&guide_detail::token(m.first_)&&
           m.guide_phase_==2&&m.guide_step_>0&&m.guide_step_<=b.body().step()&&m.guide_cost_<=b.body().cost()&&
           s.size()>22&&s[22]==m.guide_step_,"not an actual frozen guide cut");
        m.hands_=gnle15::Learner::restore(h,m.owner_,m.world_);m.skill_=gnle16::Skill::restore(s,m.owner_,m.world_);
        m.places_=gnle17::Places::restore(q,m.owner_,m.world_);
        ck(m.guided()&&guide_detail::at(b,m.dest_)==m.first_&&(!m.places_.count()||m.pair_)&&
           (!m.named_started_||m.named_.object==3-m.first_)&&m.named_started_==m.named_.authorized&&
           (m.named_started_?m.named_.name!=0:!m.named_.name)&&(!m.named_dropped_||m.named_picked_),"restored private life contradicts body");
        if(m.pair_)for(auto x:m.pair_->at)ck(guide_detail::ordinary(b,x),"named site not own ordinary floor");
        if(m.named_success()){auto g=m.resolve(b,m.named_.object,m.named_.name);ck(g&&m.named_picked_&&m.named_dropped_&&guide_detail::achieved(b,*g),"saved named success inconsistent");}
        ck(m.save(b)==p,"noncanonical private guided cut");return m;
    }
};
static_assert(sizeof(Guided)<=2048,"private learned integration state cap");
} // namespace gnle21
