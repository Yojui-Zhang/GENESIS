#pragma once
#include "paid_body.hpp"
#include "../b1/skill_refs.hpp"
#include <array>
#include <optional>
#include <vector>
#include <stdexcept>

// GNLE23 B2: exact B1 History, HandRefs, SkillRef and B34 learner.
// The only isolated Guided change is one frozen preintervention common
// later-pair ticket, plus actual postguide admission (no reranking).
// Motor proposals only; learn exclusively from the settled PaidBody receipts.
// No second Carry, native authority calls, engine-answer comparator or future
// task in the owner. The independent teacher names observed slots only.
namespace gnle23b2 {
using Paid=gnle21::Paid;
using gnle23b1::HandRefs;using gnle23b1::SkillRef;
namespace refs_detail=gnle23b1::refs_detail;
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
    static constexpr std::uint32_t Magic=0x32524747u; // GGR2, distinct B2 common-task reference envelope
    static constexpr int NoCmd=255;
    std::uint64_t owner_,world_,site_rank_=0;
    HandRefs hands_;
    SkillRef skill_;
    gnle17::Places places_;
    // Preintervention frozen own sites. Merely possessing the ticket is
    // NOT a name or a later-work grant. Only a real successful formal Guide
    // can admit exactly this pair; diagnostic arms may never admit/teach.
    std::optional<gnle17::Candidates> common_pair_;
    bool pair_admitted_=false;
    std::uint64_t pair_rank0_=0,pair_rank1_=0;
    P other_origin_{};
    std::uint8_t first_=0,guide_phase_=0,attempts_=0,pending_=NoCmd,guide_step_=0,guide_cost_=0;
    std::array<std::uint8_t,2> cold_{{3,3}};
    // Common own-observed pool membership, NOT another world/map/history.
    std::array<std::uint8_t,(guide_detail::K+7)/8> ticket_pool_{};
    std::uint8_t ticket_step_=0,ticket_cost_=0;
    std::uint16_t ticket_count_=0;
    std::uint64_t ticket_body_pin_=0,ticket_view_pin_=0,ticket_pin_=0;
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
    void validate_receipt(const Paid&r,const B&b,EventPhase phase)const{
        using namespace guide_detail;bind(b);
        ck(r.commit.owner==owner_&&r.commit.world==world_&&r.post_step==b.body().step()&&
           equal(r.post,local(b.body())),"unbound public paid receipt");
        ck(b.history().size()==unsigned(b.body().step()),"unbound absolute history");
        if(r.result.accepted){
            ck(r.result.code==gnle18::Code::Paid&&r.commit.step+1==r.post_step&&
               r.result.cost>=1&&r.result.cost<=6&&r.result.total==b.body().cost()&&!r.result.q,"learning without actual paid receipt");
            const auto e=refs_detail::event(b.history(),unsigned(r.post_step));
            ck(e.phase==phase&&e.action==r.commit.action&&e.fee==r.result.cost&&e.q==r.result.q&&
               equal(e.pre,r.pre)&&equal(e.post,r.post)&&e.picked_id==r.result.picked_id&&e.dropped_id==r.result.dropped_id,
               "actual receipt differs from canonical absolute event");
        }else ck(r.commit.step==r.post_step&&!r.result.cost&&!r.result.q&&equal(r.pre,r.post),"failed receipt modified learning observation");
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
    bool ticket_has(unsigned i)const{return (ticket_pool_[i/8]>>(i%8))&1u;}
    void ticket_add(unsigned i){ticket_pool_[i/8]|=std::uint8_t(1u<<(i%8));}
    std::optional<gnle17::Candidates> recompute_pair(const B&b)const{
        using namespace guide_detail;
        if(!first_||!ordinary(b,other_origin_))return {};
        std::vector<P> sites;sites.reserve(ticket_count_);
        // Exact original frozen common pool minus the prebound Guide
        // destination: the other original item and origin were excluded
        // at common pool creation, never inspect any later discovered site.
        for(unsigned i=0;i<K;++i)if(ticket_has(i)&&!same(xy(i),dest_))sites.push_back(xy(i));
        return gnle17::select_places(sites,pair_rank0_,pair_rank1_,owner_,world_);
    }
    bool same_pair(const std::optional<gnle17::Candidates>&a,const std::optional<gnle17::Candidates>&b)const{
        using namespace guide_detail;
        return bool(a)==bool(b)&&(!a||(a->owner==b->owner&&a->world==b->world&&
            same(a->at[0],b->at[0])&&same(a->at[1],b->at[1])));
    }
    void write_common_pair(gnle7::Writer&w)const{
        w.u64(pair_rank0_);w.u64(pair_rank1_);point(w,other_origin_);
        w.boolean(bool(common_pair_));if(common_pair_)for(auto p:common_pair_->at)point(w,p);
    }
    Bytes ticket_core()const{
        gnle7::Writer w;w.u64(owner_);w.u64(world_);w.u8(first_);w.u64(site_rank_);
        w.u8(cold_[0]);w.u8(cold_[1]);w.u8(ticket_step_);w.u8(ticket_cost_);
        w.u32(ticket_count_);w.u64(ticket_body_pin_);w.u64(ticket_view_pin_);
        point(w,origin_);point(w,dest_);for(auto v:ticket_pool_)w.u8(v);write_common_pair(w);return w.bytes;
    }
    void validate_ticket(const B&b)const{
        using namespace guide_detail;
        ck(!(ticket_pool_.back()&0xfe),"noncanonical candidate pool trailing bits"); // 625 = 78*8+1
        unsigned n=0;P chosen{};
        for(unsigned i=0;i<K;++i)if(ticket_has(i)){
            ck(first_&&ordinary(b,xy(i))&&!same(xy(i),origin_)&&!same(xy(i),other_origin_),"ticket not own ordinary candidate");
            if(ticket_count_&&n==site_rank_%ticket_count_)chosen=xy(i);++n;
        }
        if(!first_){
            ck(!n&&!ticket_count_&&!ticket_step_&&!ticket_cost_&&!ticket_body_pin_&&!ticket_view_pin_&&!ticket_pin_&&
               !site_rank_&&!pair_rank0_&&!pair_rank1_&&same(origin_,{})&&same(dest_,{})&&same(other_origin_,{})&&
               !common_pair_&&!pair_admitted_&&cold_[0]==3&&cold_[1]==3,"unprepared guide carries ticket data");return;
        }
        ck(token(first_)&&n&&n==ticket_count_&&same(chosen,dest_)&&ticket_step_>0&&ticket_step_==b.prefix_steps()&&
           ticket_cost_==b.prefix_cost()&&ticket_pin_==gnle7::checksum(ticket_core())&&
           (cold_[0]==3||cold_[0]==4)&&(cold_[1]==3||cold_[1]==4),"invalid frozen common guide ticket");
        ck(same_pair(common_pair_,recompute_pair(b)),"common later pair not same frozen own rank and pool");
        if(common_pair_){
            for(auto p:common_pair_->at)ck(ticket_has(unsigned(ix(p)))&&ordinary(b,p)&&!same(p,dest_)&&
                 !same(p,origin_)&&!same(p,other_origin_),"common later site contradicts frozen legal pool");
            ck(!same(common_pair_->at[0],common_pair_->at[1]),"duplicate common later site");
        }
        if(b.early_deciding()){
            auto sites=pool(b,origin_);auto sc=b.body().scene();
            ck(sc.object_seen[first_-1]&&same(sc.object[first_-1],origin_)&&sc.object_seen[2-first_]&&
               same(sc.object[2-first_],other_origin_)&&sites.size()==n&&
               ticket_step_==b.body().step()&&ticket_cost_==b.body().cost()&&
               ticket_body_pin_==gnle7::checksum(b.save())&&ticket_view_pin_==gnle8::public_hash(b.body().view()),
               "common native cut differs from frozen guide ticket");
            for(auto p:sites)ck(ticket_has(unsigned(ix(p))),"common observed pool differs from ticket");
        }
    }
    // Re-derive guide progression from original typed events. No native call,
    // no synthetic observation, no extra skill or hand receipt.
    void validate_lineage(const B&b)const{
        using namespace guide_detail;
        const auto&h=b.history();unsigned total=0,seen_guide=0,seen_named=0,attempts=0,phase=guide_phase_?1:0;
        unsigned end=0,cost=0,hand_refs=0,named_hands=0;bool placed=false,n_pick=false,n_drop=false;
        auto named_goal=resolve(b,named_.object,named_.name);
        validate_ticket(b);
        ck(h.owner()==owner_&&h.world()==world_&&h.size()==unsigned(b.body().step()),"private canonical history owner");
        for(unsigned i=0;i<h.size();++i){
            const auto e=h.at(i);ck(unsigned(e.step)==i+1,"absolute event mismatch");total+=unsigned(e.fee);
            if(e.phase==EventPhase::Guide){
                ck(first_&&phase&&!placed&&i>=ticket_step_,"unguided actual GUIDE event");++seen_guide;
                if(hand(e.action)){
                    ck(hand_refs<hands_.count()&&hands_.ref(hand_refs++)==unsigned(e.step),"guide actual hand reference missing");
                    P p=phase==1?origin_:dest_;auto o=e.pre;
                    G g{phase==1?Kind::InHand:Kind::AtFront,int(first_)};
                    ck(attempts<2&&same({o.x,o.y},p)&&o.wall==0&&!o.station&&
                       (phase==1?(!o.hand&&o.front==first_):(o.hand==first_&&!o.front))&&
                       int(e.action)==(attempts?7-cold_[phase-1]:cold_[phase-1]),"guide receipt differs from actual frozen hand objective");
                    ++attempts;
                    if(gnle15::meets(e.post,g)){
                        if(phase==1){ck(e.picked_id==first_&&!e.dropped_id,"no actual guide Pick");phase=2;attempts=0;}
                        else{ck(e.dropped_id==first_&&!e.picked_id,"no actual guide Drop");placed=true;end=unsigned(e.step);cost=total;}
                    }else ck(!e.picked_id&&!e.dropped_id,"unconfirmed guide effect");
                }
            }else if(e.phase==EventPhase::Named){
                ck(named_started_&&guided()&&named_goal.has_value(),"ungranted actual NAMED event");++seen_named;
                if(hand(e.action)){
                    ++named_hands;
                    if(e.picked_id){ck(e.picked_id==named_.object&&!n_pick&&!n_drop,"named actual Pick mismatch");n_pick=true;}
                    if(e.dropped_id){ck(e.dropped_id==named_.object&&n_pick&&!n_drop&&
                      same({e.post.x,e.post.y},named_goal->dest),"named actual Drop mismatch");n_drop=true;}
                }
            }
        }
        ck(total==unsigned(b.body().cost())&&hand_refs==hands_.count()&&phase==guide_phase_&&attempts==attempts_&&
           placed==first_placed_&&end==guide_step_&&cost==guide_cost_&&hands_.frozen()==placed&&skill_.frozen()==placed&&
           skill_.terminal_step()==end,"private guide projection differs from actual complete event lineage");
        ck((!seen_guide||guide_why_!=Why::NONE)&&(!guide_phase_||first_),"actual guide but no admitted start");
        if(prepared()&&!guide_phase_){
            const auto sc=b.body().scene();
            ck(!b.body().view().holding&&sc.object_seen[first_-1]&&same(sc.object[first_-1],origin_)&&
               at(b,dest_)==0,"prepared original target/destination no longer lawful");
        }
        ck((guide_phase_==0)==(guide_why_==Why::NONE)&&(!placed||(guide_why_==(skill_.nodes()?Why::COMPLETE:Why::UNSUPPORTED)))&&
           (placed||guide_why_!=Why::COMPLETE),"invalid guide result/phase");
        ck(!guided()||at(b,dest_)==first_,"actual first item no longer at its established site");
        ck((!named_started_||guided())&&named_started_==named_.authorized&&
          (!named_started_?(!named_.object&&!named_.name&&!seen_named&&named_why_==Why::NONE):
             (named_.object==3-first_&&named_.name&&named_goal&&named_why_!=Why::NONE&&places_.count()==2))&&
          n_pick==named_picked_&&n_drop==named_dropped_&&named_hands==named_cursor_,"named state not derived from actual events");
        if(named_success())ck(named_goal&&n_pick&&n_drop&&achieved(b,*named_goal),"false named delivery claim");
        ck(!places_.count()||pair_admitted_,"names without actual common pair admission");
        ck(!b.diagnostic()||(!pair_admitted_&&!places_.count()&&!named_started_&&!seen_named),"diagnostic acquired later authority");
        if(pair_admitted_){
            ck(guided()&&common_pair_&&!same(common_pair_->at[0],common_pair_->at[1]),"unqualified common name pair");
            for(auto p:common_pair_->at)ck(ordinary(b,p),"name not own ordinary floor");
            if(!named_started_){
                const auto sc=b.body().scene();
                ck(sc.object_seen[2-first_]&&same(sc.object[2-first_],other_origin_)&&
                   at(b,common_pair_->at[0])==0&&at(b,common_pair_->at[1])==0,"admitted common pair no longer legal");
            }
            const auto pb=places_.save();for(unsigned j=0;j<places_.count();++j){
                const unsigned q=22+9*j;P p{int(pb[q+4])-12,int(pb[q+5])-12};unsigned slot=pb[q+6];
                ck(slot<2&&same(p,common_pair_->at[slot]),"name binding differs from frozen admitted common pair");
            }
        }
        if(named_started_)ck(pair_admitted_&&named_goal&&same(named_goal->dest,common_pair_->at[0])&&
             same(named_origin_,other_origin_),"later task differs from frozen common other-object/slot1");
    }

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
    bool prepared()const{return first_!=0;}
    unsigned guide_pool_count()const{return ticket_count_;}
    std::uint64_t guide_ticket_pin()const{return ticket_pin_;}
    unsigned guide_terminal_step()const{return skill_.terminal_step();}
    unsigned skill_edge_count()const{return skill_.edge_count();}
    unsigned skill_edge_ref(unsigned i)const{return skill_.edge_ref(i);}
    unsigned hand_ref(unsigned i)const{return hands_.ref(i);}
    bool legacy_equivalent(const B&b)const{bind(b);return bool(skill_.legacy(b.history()));}
    bool named_done()const{return named_started_&&named_why_!=Why::ACTIVE;}
    bool named_success()const{return named_why_==Why::COMPLETE;}
    const char* named_reason()const{return why(named_why_);}
    const char* reason()const{return named_reason();}
    int named_target()const{return named_.object;}
    std::uint32_t named_symbol()const{return named_.name;}
    // Only evaluator sees a presealed descriptor through common_pair().
    // Maintenance receives PaidBody only. Actual teacher/public pair is
    // returned by pair() only after formal successful Guide admission.
    std::optional<gnle17::Candidates> common_pair()const{return common_pair_;}
    std::optional<gnle17::Candidates> pair()const{return pair_admitted_?common_pair_:std::optional<gnle17::Candidates>{};}
    bool pair_admitted()const{return pair_admitted_;}
    Bytes hand_bytes()const{return hands_.save();} Bytes skill_bytes()const{return skill_.save();} Bytes place_bytes()const{return places_.save();}
    void record_scout(const Paid&r,const B&b){
        validate_receipt(r,b,EventPhase::Scout);ck(!first_&&!skill_.frozen()&&guide_detail::motion(r.commit.action),"non-scout in first history");
        // Canonical History already retains actual Scout evidence.
    }
    bool prepare_guide(const B&b,int obj,std::uint64_t site,const std::array<int,4>& cold,
                       std::uint64_t name_rank0,std::uint64_t name_rank1){
        using namespace guide_detail;bind(b);auto s=b.body().scene();
        if(first_||!b.early_deciding()||!token(obj)||!live(b.body())||b.body().step()==0||b.blocked()||
           b.body().view().holding||!s.object_seen[0]||!s.object_seen[1]||!ordinary(b,s.object[obj-1]))return false;
        ck((cold[0]==3||cold[0]==4)&&(cold[1]==3||cold[1]==4),"cold hand menu");
        const P origin=s.object[obj-1];const auto sites=pool(b,origin);
        if(sites.empty())return false; // no actual common ticket
        first_=std::uint8_t(obj);site_rank_=site;cold_={std::uint8_t(cold[0]),std::uint8_t(cold[1])};
        origin_=origin;other_origin_=s.object[2-first_];dest_=sites[site_rank_%sites.size()];ticket_count_=std::uint16_t(sites.size());
        pair_rank0_=name_rank0;pair_rank1_=name_rank1;
        for(auto p:sites)ticket_add(unsigned(ix(p)));
        common_pair_=recompute_pair(b);
        ticket_step_=std::uint8_t(b.body().step());ticket_cost_=std::uint8_t(b.body().cost());
        ticket_body_pin_=gnle7::checksum(b.save());ticket_view_pin_=gnle8::public_hash(b.body().view());
        ticket_pin_=gnle7::checksum(ticket_core());validate_ticket(b);return true;
    }
    bool begin_guide(const B&b){
        using namespace guide_detail;bind(b);auto s=b.body().scene();
        if(!prepared()||guide_phase_||!b.guiding()||!b.early_finished()||!live(b.body())||b.blocked()||
           b.body().reserve()<1||b.body().view().holding||!s.object_seen[first_-1]||
           !same(s.object[first_-1],origin_)||at(b,dest_)!=0)return false;
        validate_ticket(b);guide_phase_=1;guide_why_=Why::ACTIVE;return true;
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
        const int first=hands_.projection(b.history(),first_).choose(o,g,cold_[guide_phase_-1]).b0.code;
        ck(first==cold_[guide_phase_-1],"non-cold guided operation");
        const int code=attempts_==0?first:7-first;
        ck(legal_hand(b,code),"guided operation would violate native ordinary site");
        return request(A(code));
    }
    void guide_receipt(const Paid&r,const B&b){
        using namespace guide_detail;validate_receipt(r,b,EventPhase::Guide);const auto a=r.commit.action;
        ck(guide_why_==Why::ACTIVE&&pending_==int(a),"unrequested guided receipt");pending_=NoCmd;
        if(!r.result.accepted){guide_why_=refused(r.result.code);return;}
        if(hand(a)){
            auto g=goal();hands_.append(b.history(),unsigned(r.post_step),first_);++attempts_;
            if(!gnle15::meets(r.post,g)){
                if(attempts_>=2)guide_why_=Why::NO_EFFECT;
                return;
            }
            ck(!gnle15::meets(r.pre,g),"already fulfilled guided receipt");
            if(guide_phase_==1){
                ck(r.result.picked&&r.result.picked_id==first_&&at(b,origin_)==0,"unconfirmed actual guide Pick");
                guide_phase_=2;attempts_=0;
                if(!ordinary(b,dest_)||at(b,dest_)!=0){guide_why_=Why::NO_SITE;return;} // never rerank
            }else{
                ck(r.result.dropped&&r.result.dropped_id==first_&&achieved(b,{int(first_),dest_})&&at(b,origin_)==0,
                   "unconfirmed actual guided relocation");
                first_placed_=true;guide_step_=std::uint8_t(b.body().step());guide_cost_=std::uint8_t(b.body().cost());
                hands_.freeze(b.history(),first_);const bool supported=skill_.freeze(b.history(),unsigned(r.post_step),{int(first_),dest_});
                guide_why_=supported?Why::COMPLETE:Why::UNSUPPORTED;
            }
        }
    }
    bool seal_pair(const B&b){
        using namespace guide_detail;bind(b);
        if(pair_admitted_||!common_pair_||!guided()||places_.count()||!b.teaching()||b.diagnostic())return false;
        validate_ticket(b);auto s=b.body().scene();const int other=3-first_;
        if(!s.object_seen[other-1]||!same(s.object[other-1],other_origin_)||
           !ordinary(b,s.object[other-1])||b.body().view().holding)return false;
        for(auto p:common_pair_->at)if(!ordinary(b,p)||at(b,p)!=0)return false;
        pair_admitted_=true;return true; // identical presealed coordinates, never rerank
    }
    gnle17::PlaceStatus teach(const B&b,std::uint32_t symbol,int slot){
        using namespace guide_detail;bind(b);
        if(!guided()||!pair_admitted_||!common_pair_||!b.teaching()||b.diagnostic()||named_started_||slot<0||slot>1||
           b.body().view().holding||!ordinary(b,common_pair_->at[slot])||at(b,common_pair_->at[slot])!=0)return gnle17::PlaceStatus::Invalid;
        return places_.teach(owner_,world_,symbol,slot,*common_pair_,places_.count()+1);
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
        if(named_started_||!b.named_work_ready()||!guided()||!pair_admitted_||!common_pair_||b.diagnostic()||
           places_.count()!=2||obj!=3-first_)return false;
        auto g=resolve(b,obj,symbol);if(!g||!same(g->dest,common_pair_->at[0]))return false;
        auto s=b.body().scene();if(!s.object_seen[obj-1]||!same(s.object[obj-1],other_origin_))return false;
        named_={obj,symbol,true};named_started_=true;named_why_=Why::ACTIVE;named_origin_=s.object[obj-1];
        if(b.body().view().holding)named_why_=Why::WRONG_HAND;
        return true;
    }
    std::optional<A> next_named(const B&b){
        using namespace guide_detail;bind(b);ck(pending_==NoCmd,"unsettled named work");
        if(!named_started_||named_why_!=Why::ACTIVE)return {};
        auto stop=[&](Why w)->std::optional<A>{named_why_=w;return {};};
        auto g=resolve(b,named_.object,named_.name);ck(bool(g),"lost actual taught name");
        const auto o=own(b,*g);const auto q=skill_.choose(gnle16::Arm::B34,o,*g,named_cursor_);
        if(auto legacy=skill_.legacy(b.history()))
            ck(refs_detail::req_eq(q,legacy->choose(gnle16::Arm::B34,o,*g,named_cursor_)),"legacy same-stream learned consumer mismatch");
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
        using namespace guide_detail;validate_receipt(r,b,EventPhase::Named);const auto a=r.commit.action;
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
        bind(b);ck(pending_==NoCmd&&guide_why_!=Why::ACTIVE&&named_why_!=Why::ACTIVE,"cannot save active/pending native work");
        validate_lineage(b);
        gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);
        w.u8(std::uint8_t(b.body().step()));w.u8(std::uint8_t(b.body().cost()));w.u8(std::uint8_t(b.body().reserve()));w.u64(gnle8::public_hash(b.body().view()));
        w.u8(first_);w.u64(site_rank_);for(auto x:cold_)w.u8(x);
        w.u8(ticket_step_);w.u8(ticket_cost_);w.u32(ticket_count_);w.u64(ticket_body_pin_);w.u64(ticket_view_pin_);w.u64(ticket_pin_);
        for(auto v:ticket_pool_)w.u8(v);
        w.u8(guide_phase_);w.u8(attempts_);w.u8(guide_step_);w.u8(guide_cost_);w.boolean(first_placed_);w.u8(std::uint8_t(guide_why_));point(w,origin_);point(w,dest_);
        write_common_pair(w);w.boolean(pair_admitted_);
        w.boolean(named_started_);w.boolean(named_picked_);w.boolean(named_dropped_);w.u8(std::uint8_t(named_why_));
        w.u8(std::uint8_t(named_.object));w.u32(named_.name);w.boolean(named_.authorized);point(w,named_origin_);
        w.u8(std::uint8_t(named_cursor_));w.boolean(bool(last_no_effect_));
        if(last_no_effect_){point(w,last_no_effect_->point);w.u8(std::uint8_t(last_no_effect_->code));w.u8(std::uint8_t(last_no_effect_->node));}
        for(auto p:{hand_bytes(),skill_bytes(),place_bytes()}){w.u32(std::uint32_t(p.size()));w.blob(p);}
        w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()<=1024,"new private guided wire cap");return w.bytes;
    }
    static Guided restore(const Bytes&p,const B&b){
        ck(p.size()<=1024&&p.size()>=40,"invalid new private guided wire");gnle7::Reader r(p);
        ck(r.u32()==Magic&&r.u8()==1&&r.u64()==b.body().owner()&&r.u64()==b.body().world(),"foreign guided reference envelope");
        Guided m(b.body().owner(),b.body().world());
        ck(r.u8()==b.body().step()&&r.u8()==b.body().cost()&&r.u8()==b.body().reserve()&&r.u64()==gnle8::public_hash(b.body().view()),"inconsistent guided/body cut");
        m.first_=r.u8();m.site_rank_=r.u64();for(auto&x:m.cold_)x=r.u8();
        m.ticket_step_=r.u8();m.ticket_cost_=r.u8();auto np=r.u32();ck(np<=guide_detail::K,"ticket count");m.ticket_count_=std::uint16_t(np);
        m.ticket_body_pin_=r.u64();m.ticket_view_pin_=r.u64();m.ticket_pin_=r.u64();for(auto&v:m.ticket_pool_)v=r.u8();
        m.guide_phase_=r.u8();m.attempts_=r.u8();m.guide_step_=r.u8();m.guide_cost_=r.u8();m.first_placed_=r.boolean();
        ck(m.guide_phase_<=2&&m.attempts_<=2,"invalid guided phase/attempts");
        auto reason=[&](){auto t=r.u8();ck(t<=std::uint8_t(Why::NOT_TWO_PAYABLE)&&t!=std::uint8_t(Why::ACTIVE),"bad settled private status");return Why(t);};
        m.guide_why_=reason();m.origin_=point(r);m.dest_=point(r);
        m.pair_rank0_=r.u64();m.pair_rank1_=r.u64();m.other_origin_=point(r);
        if(r.boolean()){auto a=point(r),c=point(r);ck(!guide_detail::same(a,c),"duplicate common candidates");m.common_pair_=gnle17::Candidates{{a,c},m.owner_,m.world_};}
        m.pair_admitted_=r.boolean();
        m.named_started_=r.boolean();m.named_picked_=r.boolean();m.named_dropped_=r.boolean();m.named_why_=reason();
        m.named_.object=r.u8();m.named_.name=r.u32();m.named_.authorized=r.boolean();m.named_origin_=point(r);m.named_cursor_=r.u8();
        if(r.boolean()){auto q=point(r);int code=r.u8(),node=r.u8();ck((code==3||code==4)&&node<int(gnle16::Skill::NodeCap),"invalid last learned request");m.last_no_effect_=gnle16::Request{gnle16::Op::Hand,q,code,node};}
        auto read=[&](unsigned cap){auto n=r.u32();ck(n>0&&n<=cap,"private reference component cap");return r.blob(n);};
        auto h=read(HandRefs::WireCap),s=read(SkillRef::WireCap),q=read(gnle17::Places::WireCap);
        refs_detail::checksum(r,p);
        m.hands_=HandRefs::restore(h,b.history(),m.first_,m.first_placed_);
        m.skill_=SkillRef::restore(s,b.history(),m.guide_step_,m.first_placed_?gnle16::FinalGoal{int(m.first_),m.dest_}:gnle16::FinalGoal{});
        m.places_=gnle17::Places::restore(q,m.owner_,m.world_);
        m.validate_lineage(b);ck(m.save(b)==p,"noncanonical new private cut");return m;
    }
};
static_assert(sizeof(Guided)<=1024,"new private reference and ticket state cap");
} // namespace gnle23b2
