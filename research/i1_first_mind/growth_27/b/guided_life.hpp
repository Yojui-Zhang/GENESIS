#pragma once
#include "paid_body.hpp"
#include "skill_refs.hpp"
#include <array>
#include <optional>
#include <vector>
#include <stdexcept>
#include <string_view>
#include <cstdlib>

// GNLE25: isolated continued work protocol; unchanged B1 skill references.
// References only; no duplicate raw skill history or native replay.
// Motor proposals only; learn exclusively from the settled PaidBody receipts.
// No second Carry, native authority calls, engine-answer comparator or future
// task in the owner. The independent teacher names observed slots only.
namespace gnle25b {
using Paid=gnle21::Paid;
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
struct JointChoice {
    int target=0;gnle8::Point destination{};bool temporary=false;
    unsigned satisfied_mask=0;const char* reason="UNKNOWN";
};
class Guided {
    using B=PaidBody;using P=guide_detail::P;using A=guide_detail::A;using O=guide_detail::O;
    using Bytes=gnle7::Bytes;using G=gnle15::Goal;using Kind=gnle15::GoalKind;
    enum class Why:std::uint8_t {NONE,ACTIVE,COMPLETE,UNSUPPORTED,UNKNOWN,NO_ROUTE,RESOURCE,ILLEGAL,BLOCKED,
        CLOCK,NO_SITE,NO_EFFECT,WRONG_HAND,NOT_TWO_PAYABLE,DEPENDENCY,NO_RESERVE,DIAGNOSTIC_ABORTED};
    static constexpr std::uint32_t Magic=0x36524747u; // GGR6, continuing reference format with Demand/Joint history
    static constexpr int NoCmd=255;
    std::uint64_t owner_,world_,site_rank_=0;
    HandRefs hands_;
    SkillRef skill_;
    gnle17::Places places_;
    std::optional<gnle17::Candidates> pair_;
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
    // One later demand, not a second skill or duplicate world. Only approved
    // goal names and a single in-flight subgoal; actual changes live in History.
    struct JointState {
        std::array<gnle17::Symbol,2> names{};
        std::array<P,2> goals{};
        P origin{},destination{};
        std::optional<gnle16::Request> no_effect;
        unsigned cursor=0,satisfied=0,moves=0,temps=0;
        int target=0;
        bool started=false,dependency=false,picked=false,temporary=false;
        Why reason=Why::NONE;
    } joint_;
    static_assert(sizeof(JointState)<=192,"joint demand manager cap");
    explicit Guided(std::uint64_t owner,std::uint64_t world):owner_(owner),world_(world),hands_(owner,world),skill_(owner,world),places_(owner,world){}
    static void ck(bool x,const char*m){guide_detail::ck(x,m);}
    void bind(const B& b)const{ck(owner_&&world_&&owner_==b.body().owner()&&world_==b.body().world(),"foreign private guided owner");}
    static const char* why(Why v){
        switch(v){
        case Why::NONE:return "NONE";case Why::ACTIVE:return "ACTIVE";case Why::COMPLETE:return "COMPLETE";
        case Why::UNSUPPORTED:return "SKILL_UNSUPPORTED";case Why::UNKNOWN:return "UNKNOWN";case Why::NO_ROUTE:return "NO_KNOWN_ROUTE";
        case Why::RESOURCE:return "RESOURCE";case Why::ILLEGAL:return "ILLEGAL";case Why::BLOCKED:return "BLOCKED";
        case Why::CLOCK:return "LIFE_EXHAUSTED";case Why::NO_SITE:return "NO_LEGAL_SITE";case Why::NO_EFFECT:return "REPEATED_NO_EFFECT";
        case Why::WRONG_HAND:return "WRONG_HAND";case Why::NOT_TWO_PAYABLE:return "NOT_A_TWO_PAYABLE_CUT";
        case Why::DEPENDENCY:return "DEPENDENCY_BLOCKED";
        case Why::NO_RESERVE:return "NO_RESERVE";case Why::DIAGNOSTIC_ABORTED:return "DIAGNOSTIC_ABORTED";}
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
    Bytes ticket_core()const{
        gnle7::Writer w;w.u64(owner_);w.u64(world_);w.u8(first_);w.u64(site_rank_);
        w.u8(cold_[0]);w.u8(cold_[1]);w.u8(ticket_step_);w.u8(ticket_cost_);
        w.u32(ticket_count_);w.u64(ticket_body_pin_);w.u64(ticket_view_pin_);
        point(w,origin_);point(w,dest_);for(auto v:ticket_pool_)w.u8(v);return w.bytes;
    }
    void validate_ticket(const B&b)const{
        using namespace guide_detail;
        ck(!(ticket_pool_.back()&0xfe),"noncanonical candidate pool trailing bits"); // 625 = 78*8+1
        unsigned n=0;P chosen{};
        for(unsigned i=0;i<K;++i)if(ticket_has(i)){
            ck(first_&&ordinary(b,xy(i))&&!same(xy(i),origin_),"ticket not own ordinary candidate");
            if(ticket_count_&&n==site_rank_%ticket_count_)chosen=xy(i);++n;
        }
        if(!first_){
            ck(!n&&!ticket_count_&&!ticket_step_&&!ticket_cost_&&!ticket_body_pin_&&!ticket_view_pin_&&!ticket_pin_&&
               !site_rank_&&same(origin_,{})&&same(dest_,{})&&cold_[0]==3&&cold_[1]==3,"unprepared guide carries ticket data");return;
        }
        ck(token(first_)&&n&&n==ticket_count_&&same(chosen,dest_)&&ticket_step_>0&&ticket_step_==b.prefix_steps()&&
           ticket_cost_==b.prefix_cost()&&ticket_pin_==gnle7::checksum(ticket_core())&&
           (cold_[0]==3||cold_[0]==4)&&(cold_[1]==3||cold_[1]==4),"invalid frozen common guide ticket");
        if(b.early_deciding()){
            auto sites=pool(b,origin_);auto sc=b.body().scene();
            ck(sc.object_seen[first_-1]&&same(sc.object[first_-1],origin_)&&sites.size()==n&&
               ticket_step_==b.body().step()&&ticket_cost_==b.body().cost()&&
               ticket_body_pin_==gnle7::checksum(b.save())&&ticket_view_pin_==gnle8::public_hash(b.body().view()),
               "common native cut differs from frozen guide ticket");
            for(auto p:sites)ck(ticket_has(unsigned(ix(p))),"common observed pool differs from ticket");
        }
    }
    static unsigned fulfilled(const std::array<P,2>& pos,const std::array<P,2>& goals){
        return unsigned(guide_detail::same(pos[0],goals[0]))|(unsigned(guide_detail::same(pos[1],goals[1]))<<1);
    }
    std::optional<std::array<P,2>> joint_goals(const B&b,const std::array<gnle17::Symbol,2>& names)const{
        using namespace guide_detail;
        if(!guided()||places_.count()!=2||!names[0]||names[0]==names[1])return {};
        auto a=resolve(b,1,names[0]),c=resolve(b,2,names[1]);
        if(!a||!c||same(a->dest,c->dest)||!ordinary(b,a->dest)||!ordinary(b,c->dest))return {};
        return std::array<P,2>{{a->dest,c->dest}};
    }
    // With two items, a direct unoccupied goal is preferable. A remaining
    // directed cycle requires one free buffer only, never an unnecessary
    // operation on a condition already satisfied. The source of all object
    // coordinates is the current own scene; unseen is not empty.
    static JointChoice decide_joint(const B&b,const std::array<P,2>& goals,bool dependency){
        using namespace guide_detail;
        JointChoice d;const auto s=b.body().scene();
        if(b.body().view().holding||!s.object_seen[0]||!s.object_seen[1])return d;
        std::array<P,2> pos{{s.object[0],s.object[1]}};
        if(same(pos[0],pos[1]))return d;
        for(unsigned i=0;i<2;++i)if(!ordinary(b,pos[i])||!ordinary(b,goals[i]))return d;
        d.satisfied_mask=fulfilled(pos,goals);
        if(d.satisfied_mask==3){d.reason="ALL_SATISFIED";return d;}
        auto route=[&](P q){return face(b.body(),q)||bool(face_step(b,q));};
        bool empty_unreachable=false;
        for(unsigned i=0;i<2;++i){
            if(d.satisfied_mask&(1u<<i))continue;
            const auto occ=at(b,goals[i]);
            if(!occ)return d;
            if(*occ==0){
                if(route(pos[i])&&route(goals[i])){
                    d.target=int(i+1);d.destination=goals[i];d.reason="DIRECT";return d;
                }
                empty_unreachable=true;
                if(!dependency){d.reason="NO_KNOWN_ROUTE";return d;}
            }else if(!dependency){
                d.reason="FIXED_BLOCKED";return d;
            }
        }
        if(empty_unreachable){d.reason="NO_KNOWN_ROUTE";return d;}
        // Distinct named goals and actual mutually occupied endpoints.
        if(d.satisfied_mask||!same(pos[0],goals[1])||!same(pos[1],goals[0]))return d;
        if(!route(pos[0])){d.reason="NO_KNOWN_ROUTE";return d;}
        // Same GNLE14 buffer principle: own empty reachable ordinary sites,
        // exclude target endpoints, nearest Manhattan to displaced item,
        // canonical y-major/x-minor tie. No hidden map or cost lookup.
        auto sites=pool(b,goals[0]);int best=100000;std::optional<P> tmp;
        for(auto q:sites)if(!same(q,goals[1])&&at(b,q)==0){
            const int dist=std::abs(q.x-pos[0].x)+std::abs(q.y-pos[0].y);
            if(dist<best){best=dist;tmp=q;}
        }
        if(!tmp){d.reason="NO_LEGAL_SITE";return d;}
        d.target=1;d.destination=*tmp;d.temporary=true;d.reason="MUTUAL_TEMP";return d;
    }
    gnle16::Own joint_own(const B&b,gnle16::FinalGoal g)const{
        gnle16::Own o{};auto s=b.body().scene();o.local=guide_detail::local(b.body());
        for(unsigned i=0;i<2;++i)if(s.object_seen[i])o.item[i]=s.object[i];
        if(o.local.hand==g.token&&joint_.picked)o.held_origin=joint_.origin;
        o.at_dest=guide_detail::at(b,g.dest);return o;
    }
    void clear_subgoal(){
        joint_.target=0;joint_.origin={};joint_.destination={};joint_.picked=false;
        joint_.temporary=false;joint_.no_effect.reset();
    }
    void validate_joint(const B&b)const{
        using namespace guide_detail;
        const auto& j=joint_;
        ck(j.started==(b.job_count()==2),"joint grant mismatched authority");
        if(!j.started){
            ck(!j.names[0]&&!j.names[1]&&!j.cursor&&!j.satisfied&&!j.moves&&!j.temps&&!j.target&&!j.picked&&!j.temporary&&
               !j.no_effect&&!j.dependency&&j.reason==Why::NONE&&same(j.origin,{})&&same(j.destination,{})&&
               same(j.goals[0],{})&&same(j.goals[1],{}),"ungiven joint need contains state");return;
        }
        auto g=joint_goals(b,j.names);const auto& first=b.job(1);const auto& grant=b.job(2);
        ck(g&&same((*g)[0],j.goals[0])&&same((*g)[1],j.goals[1])&&named_success()&&first.satisfied&&first.ended&&
           grant.granted&&grant.ended&&grant.mask==3&&grant.id==2&&same(grant.destinations[0],j.goals[0])&&same(grant.destinations[1],j.goals[1])&&
           grant.start_step==first.end_step&&grant.end_step==b.body().step()&&j.reason!=Why::NONE&&j.reason!=Why::ACTIVE&&
           grant.satisfied==(j.reason==Why::COMPLETE)&&
           (!grant.refused||(j.reason==Why::RESOURCE||j.reason==Why::BLOCKED||j.reason==Why::ILLEGAL))&&
           (j.reason!=Why::RESOURCE||grant.refused),"joint grant/current terminal evidence mismatch");
        std::array<P,2> pos=grant.start_positions;
        ck(same(pos[0],first.end_positions[0])&&same(pos[1],first.end_positions[1])&&!same(pos[0],pos[1]),"new grant fabricated starting positions");
        unsigned cursor=0,moves=0,temps=0;int held=0;
        P origin{};bool temp=false,work_seen=false;
        for(int i=grant.start_step;i<grant.end_step;++i){
            auto e=b.history().at(unsigned(i));
            if(e.phase==EventPhase::Demand){
                // Real maintenance consumes the original native clock and
                // resource, not an additional skill acquisition or work step.
                ck(!work_seen&&!held&&!e.pre.hand&&!e.post.hand&&!e.picked_id&&!e.dropped_id&&
                   (motion(e.action)||e.action==gnle18::Draw),"demand maintenance crossed actual work or hand authority");
                continue;
            }
            ck(e.phase==EventPhase::Joint&&!e.q,"physical joint outside authorized history");
            work_seen=true;
            if(!hand(e.action))continue;
            ++cursor;
            ck(e.pre.hand==held,"joint actual hand continuity");
            if(e.picked_id){
                ck(!held&&same(pos[e.picked_id-1],{e.pre.x,e.pre.y})&&!(fulfilled(pos,j.goals)&(1u<<(e.picked_id-1))),
                   "joint moved an already fulfilled or unobserved item");
                const unsigned mask=fulfilled(pos,j.goals);
                int first_unmet=(mask&1u)?2:1;int expected=0;
                if(!j.dependency){
                    ck(!same(pos[2-first_unmet],j.goals[first_unmet-1]),"fixed order crossed proven occupant");
                    expected=first_unmet;
                }else{
                    bool any_direct=false;
                    for(int k=1;k<=2;++k)if(!(mask&(1u<<(k-1)))&&!same(pos[2-k],j.goals[k-1]))any_direct=true;
                    if(any_direct){
                        // Historical hand evidence proves dependency safety. The exact
                        // chosen route/rank is checked at the actual decision cut, not
                        // retroactively by using the (possibly expanded) final map.
                        ck(!(mask&(1u<<(e.picked_id-1)))&&!same(pos[2-e.picked_id],j.goals[e.picked_id-1]),"joint picked behind an occupied goal");
                        expected=e.picked_id;
                    }else{ck(!mask&&same(pos[0],j.goals[1])&&same(pos[1],j.goals[0])&&!temps,"unproved mutual blockage");expected=1;temp=true;}
                }
                ck(e.picked_id==expected,"joint hand receipt mismatched minimal dependency order");
                held=e.picked_id;origin=pos[held-1];
            }
            if(e.dropped_id){
                P dst{e.post.x,e.post.y};ck(held&&e.dropped_id==held&&!same(dst,origin)&&!same(dst,pos[2-held])&&
                    e.post.wall==0&&!e.post.station&&ordinary(b,dst),"joint invalid actual placement");
                if(temp){ck(!same(dst,j.goals[0])&&!same(dst,j.goals[1]),"temporary placement used requested goal");++temps;}
                else ck(same(dst,j.goals[held-1]),"joint dropped outside authorized subgoal");
                pos[held-1]=dst;held=0;temp=false;++moves;
            }
        }
        ck(cursor==j.cursor&&moves==j.moves&&temps==j.temps&&temps<=1&&moves<=3&&held==b.body().view().holding&&
           (!held||(j.picked&&j.target==held&&same(j.origin,origin)&&j.temporary==temp))&&(!j.picked||held),"joint evidence tally/held mismatch");
        auto s=b.body().scene();for(int k=0;k<2;++k)if(held!=k+1)
            ck(s.object_seen[k]&&same(s.object[k],pos[k])&&same(grant.end_positions[k],pos[k]),"joint own settled position differs from actual transfers");
        unsigned mask=fulfilled(pos,j.goals);if(held)mask&=~(1u<<(held-1));
        ck(j.satisfied==mask&&(j.reason!=Why::COMPLETE||(mask==3&&!held)),"joint false completion/satisfaction");
        if(j.target){
            ck(token(j.target)&&!(mask&(1u<<(j.target-1)))&&ordinary(b,j.origin)&&ordinary(b,j.destination)&&
               same(pos[j.target-1],j.origin)&&!same(j.destination,pos[2-j.target])&&!same(j.origin,j.destination)&&
               (j.temporary?(j.dependency&&j.target==1&&!temps&&same(pos[0],j.goals[1])&&same(pos[1],j.goals[0])&&
                !same(j.destination,j.goals[0])&&!same(j.destination,j.goals[1])):
                same(j.destination,j.goals[j.target-1])),"invalid incomplete joint subgoal");
        }else ck(!held&&!j.picked&&!j.temporary&&!j.no_effect&&same(j.origin,{})&&same(j.destination,{}),"residual ungranted subgoal");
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
            }else if(e.phase==EventPhase::Named&&b.job_count()&&e.step<=b.job(1).end_step){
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
        ck(!guided()||joint_.started||at(b,dest_)==first_,"actual first item no longer at its established site");
        ck(named_started_==bool(b.job_count()),"named grant differs from authority");
        if(named_started_){
            const auto& j=b.job(1);ck(token(named_.object)&&j.granted&&j.ended&&j.id==1&&j.mask==(1u<<(named_.object-1))&&named_goal&&
                same(j.destinations[named_.object-1],named_goal->dest)&&same(j.start_positions[named_.object-1],named_origin_)&&
                same(j.start_positions[first_-1],dest_)&&j.satisfied==named_success(),"named original job binding mismatch");
        }
        ck((!named_started_||guided())&&named_started_==named_.authorized&&
          (!named_started_?(!named_.object&&!named_.name&&!seen_named&&named_why_==Why::NONE):
             (named_.object==3-first_&&named_.name&&named_goal&&named_why_!=Why::NONE&&places_.count()==2))&&
          n_pick==named_picked_&&n_drop==named_dropped_&&named_hands==named_cursor_,"named state not derived from actual events");
        if(named_success())ck(named_goal&&n_pick&&n_drop&&
            same(b.job(1).end_positions[named_.object-1],named_goal->dest)&&
            same(b.job(1).end_positions[first_-1],dest_)&&(joint_.started||achieved(b,*named_goal)),"false original named delivery claim");
        ck(!places_.count()||pair_.has_value(),"names without observed pair");
        if(pair_){
            ck(guided()&&!same(pair_->at[0],pair_->at[1]),"unqualified name pair");
            for(auto p:pair_->at)ck(ordinary(b,p),"name not own ordinary floor");
            const auto pb=places_.save();for(unsigned j=0;j<places_.count();++j){
                const unsigned q=22+9*j;P p{int(pb[q+4])-12,int(pb[q+5])-12};unsigned slot=pb[q+6];
                ck(slot<2&&same(p,pair_->at[slot]),"name binding differs from actual observed pair");
            }
        }
        validate_joint(b);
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
    std::optional<gnle17::Candidates> pair()const{return pair_;}
    Bytes hand_bytes()const{return hands_.save();} Bytes skill_bytes()const{return skill_.save();} Bytes place_bytes()const{return places_.save();}
    void record_scout(const Paid&r,const B&b){
        validate_receipt(r,b,EventPhase::Scout);ck(!first_&&!skill_.frozen()&&guide_detail::motion(r.commit.action),"non-scout in first history");
        // Canonical History already retains actual Scout evidence.
    }
    bool prepare_guide(const B&b,int obj,std::uint64_t site,const std::array<int,4>& cold){
        using namespace guide_detail;bind(b);auto s=b.body().scene();
        if(first_||!b.early_deciding()||!token(obj)||!live(b.body())||b.body().step()==0||b.blocked()||
           b.body().view().holding||!s.object_seen[0]||!s.object_seen[1]||!ordinary(b,s.object[obj-1]))return false;
        ck((cold[0]==3||cold[0]==4)&&(cold[1]==3||cold[1]==4),"cold hand menu");
        const P origin=s.object[obj-1];const auto sites=pool(b,origin);
        if(sites.empty())return false; // no actual common ticket
        first_=std::uint8_t(obj);site_rank_=site;cold_={std::uint8_t(cold[0]),std::uint8_t(cold[1])};
        origin_=origin;dest_=sites[site_rank_%sites.size()];ticket_count_=std::uint16_t(sites.size());
        for(auto p:sites)ticket_add(unsigned(ix(p)));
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
    bool seal_pair(const B&b,std::uint64_t a,std::uint64_t c){
        using namespace guide_detail;bind(b);if(pair_||!guided()||places_.count()||!b.teaching())return false;
        auto s=b.body().scene();const int other=3-first_;
        if(!s.object_seen[other-1]||!ordinary(b,s.object[other-1])||b.body().view().holding)return false;
        auto sites=pool(b,s.object[other-1]);pair_=gnle17::select_places(sites,a,c,owner_,world_);return bool(pair_);
    }
    gnle17::PlaceStatus teach(const B&b,std::uint32_t symbol,int slot){
        using namespace guide_detail;bind(b);
        if(!guided()||!pair_||!b.teaching()||named_started_||slot<0||slot>1||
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
    bool begin_named(B&b,int obj,std::uint32_t symbol){
        using namespace guide_detail;bind(b);
        if(named_started_||!b.named_work_ready()||!guided()||places_.count()!=2||obj!=3-first_)return false;
        auto g=resolve(b,obj,symbol);if(!g)return false; // unknown causes no history or action
        std::array<P,2> desired{};desired[obj-1]=g->dest;
        if(!b.open_job(1,1u<<(obj-1),desired))return false;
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
    std::size_t joint_manager_bytes()const{return sizeof(JointState);}
    JointChoice joint_choice(const B&b,const std::array<gnle17::Symbol,2>& names,bool dependency)const{
        bind(b);auto g=joint_goals(b,names);if(!g||!named_success())return {};
        return decide_joint(b,*g,dependency);
    }
    bool begin_joint(B&b,const std::array<gnle17::Symbol,2>& names,bool dependency){
        using namespace guide_detail;bind(b);
        if(joint_.started||!named_success()||b.job_count()!=1||!b.named_work_ready())return false;
        auto g=joint_goals(b,names);if(!g||!b.open_job(2,3,*g))return false;
        joint_.started=true;joint_.dependency=dependency;joint_.names=names;joint_.goals=*g;
        joint_.reason=Why::ACTIVE;const auto s=b.body().scene();
        if(s.object_seen[0]&&s.object_seen[1])joint_.satisfied=fulfilled({{s.object[0],s.object[1]}},*g);
        return true;
    }
    bool joint_done()const{return joint_.started&&joint_.reason!=Why::ACTIVE;}
    bool joint_success()const{return joint_.reason==Why::COMPLETE;}
    const char* joint_reason()const{return why(joint_.reason);}
    unsigned joint_temp_count()const{return joint_.temps;}
    unsigned joint_move_count()const{return joint_.moves;}
    unsigned joint_satisfied_mask()const{return joint_.satisfied;}
    int joint_target()const{return joint_.target;}
    P joint_destination()const{return joint_.destination;}
    bool joint_temporary()const{return joint_.temporary;}
    std::array<gnle17::Symbol,2> joint_names()const{return joint_.names;}
    std::array<P,2> joint_destinations()const{return joint_.goals;}
    // A demand lease may have actually failed or exhausted the body before
    // the original work's first motor. Close the unchanged pending need from
    // the settled window receipt; never obtain a new work/maintenance grant.
    bool end_joint_from_maintenance(const B&b){
        using namespace guide_detail;bind(b);auto&j=joint_;
        if(j.reason!=Why::ACTIVE||!j.started||!b.active_work()||b.job_id()!=2||j.target||j.cursor||j.moves)return false;
        const auto& w=b.demand_window();
        if(b.blocked()){
            ck(w.refused,"unexpected authority refusal before first joint motor");
            j.reason=w.reason==gnle21::paid_detail::Why::Resources?Why::RESOURCE:
                w.reason==gnle21::paid_detail::Why::Blocked?Why::BLOCKED:Why::ILLEGAL;return true;
        }
        if(b.diagnostic_aborted()){j.reason=Why::DIAGNOSTIC_ABORTED;return true;}
        if(!live(b.body())){j.reason=Why::CLOCK;return true;}
        if(!b.body().reserve()){j.reason=Why::NO_RESERVE;return true;}
        if(b.body().view().holding){j.reason=Why::WRONG_HAND;return true;}
        if(b.demand_diagnostic()&&!b.diagnostic_closed()){j.reason=Why::UNKNOWN;return true;}
        return false;
    }
    std::optional<A> next_joint(const B&b){
        using namespace guide_detail;bind(b);auto& j=joint_;
        ck(pending_==NoCmd,"unsettled joint action");
        if(j.reason!=Why::ACTIVE)return {};
        ck(b.active_work()&&b.job_id()==2&&named_success(),"joint requires later actual grant and settled maintenance");
        if(end_joint_from_maintenance(b))return {};
        auto stop=[&](Why w)->std::optional<A>{j.reason=w;return {};};
        if(!j.target){
            auto d=decide_joint(b,j.goals,j.dependency);j.satisfied=d.satisfied_mask;
            if(j.satisfied==3)return stop(Why::COMPLETE);
            if(!live(b.body()))return stop(Why::CLOCK);
            if(!d.target){
                const std::string_view reason=d.reason;
                return stop(reason=="FIXED_BLOCKED"?Why::DEPENDENCY:reason=="NO_LEGAL_SITE"?Why::NO_SITE:
                            reason=="NO_KNOWN_ROUTE"?Why::NO_ROUTE:Why::UNKNOWN);
            }
            ck(j.moves<3&&(!d.temporary||!j.temps),"joint minimal transfer invariant");
            j.target=d.target;j.destination=d.destination;j.temporary=d.temporary;
            j.origin=b.body().scene().object[d.target-1];
        }
        if(!live(b.body()))return stop(Why::CLOCK);
        const gnle16::FinalGoal g{j.target,j.destination};const auto o=joint_own(b,g);
        const auto q=skill_.choose(gnle16::Arm::B34,o,g,j.cursor);
        if(auto legacy=skill_.legacy(b.history()))
            ck(refs_detail::req_eq(q,legacy->choose(gnle16::Arm::B34,o,g,j.cursor)),"joint same original skill mismatch");
        if(q.op==gnle16::Op::Unknown)return stop(Why::UNKNOWN);
        // Real completion is settled in the actual Drop receipt, not from a
        // model's declaration, and the whole paired demand is checked above.
        if(q.op==gnle16::Op::Done)return stop(Why::UNKNOWN);
        if(q.op==gnle16::Op::Face){
            auto a=face_step(b,q.point);if(!a)return stop(Why::NO_ROUTE);
            j.no_effect.reset();return request(*a);
        }
        ck(q.op==gnle16::Op::Hand,"unexpected private joint learned operation");
        if(!face(b.body(),q.point)||(q.code!=3&&q.code!=4)||
           (q.code==4&&o.local.hand&&o.local.wall==0&&!o.local.front&&
            (o.local.station||same({o.local.x,o.local.y},j.origin))))return stop(Why::ILLEGAL);
        if(j.no_effect&&refs_detail::req_eq(*j.no_effect,q))return stop(Why::NO_EFFECT);
        j.no_effect=q;return request(A(q.code));
    }
    void joint_receipt(const Paid&r,const B&b){
        using namespace guide_detail;auto&j=joint_;validate_receipt(r,b,EventPhase::Joint);
        ck(b.active_work()&&b.job_id()==2&&j.reason==Why::ACTIVE&&j.target&&pending_==int(r.commit.action),"unrequested joint receipt");
        pending_=NoCmd;
        if(!r.result.accepted){j.reason=refused(r.result.code);return;}
        if(!hand(r.commit.action))return;
        ++j.cursor;
        if(r.pre.hand!=r.post.hand||r.pre.front!=r.post.front)j.no_effect.reset();
        if(r.result.picked){
            ck(!j.picked&&r.result.picked_id==j.target&&same({r.pre.x,r.pre.y},j.origin)&&at(b,j.origin)==0,"joint actual Pick mismatch");
            j.picked=true;
        }
        if(r.result.dropped){
            ck(j.picked&&r.result.dropped_id==j.target&&achieved(b,{j.target,j.destination})&&at(b,j.origin)==0,"joint actual Drop mismatch");
            ++j.moves;if(j.temporary)++j.temps;clear_subgoal();
        }
        auto s=b.body().scene();j.satisfied=0;
        for(unsigned k=0;k<2;++k)if(s.object_seen[k]&&same(s.object[k],j.goals[k]))j.satisfied|=1u<<k;
        if(j.satisfied==3&&!b.body().view().holding)j.reason=Why::COMPLETE;
    }
    Bytes save(const B&b)const{
        bind(b);ck(pending_==NoCmd&&guide_why_!=Why::ACTIVE&&named_why_!=Why::ACTIVE&&joint_.reason!=Why::ACTIVE,"cannot save active/pending native work");
        validate_lineage(b);
        gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);
        w.u8(std::uint8_t(b.body().step()));w.u8(std::uint8_t(b.body().cost()));w.u8(std::uint8_t(b.body().reserve()));w.u64(gnle8::public_hash(b.body().view()));
        w.u8(first_);w.u64(site_rank_);for(auto x:cold_)w.u8(x);
        w.u8(ticket_step_);w.u8(ticket_cost_);w.u32(ticket_count_);w.u64(ticket_body_pin_);w.u64(ticket_view_pin_);w.u64(ticket_pin_);
        for(auto v:ticket_pool_)w.u8(v);
        w.u8(guide_phase_);w.u8(attempts_);w.u8(guide_step_);w.u8(guide_cost_);w.boolean(first_placed_);w.u8(std::uint8_t(guide_why_));point(w,origin_);point(w,dest_);
        w.boolean(bool(pair_));if(pair_)for(auto p:pair_->at)point(w,p);
        w.boolean(named_started_);w.boolean(named_picked_);w.boolean(named_dropped_);w.u8(std::uint8_t(named_why_));
        w.u8(std::uint8_t(named_.object));w.u32(named_.name);w.boolean(named_.authorized);point(w,named_origin_);
        w.u8(std::uint8_t(named_cursor_));w.boolean(bool(last_no_effect_));
        if(last_no_effect_){point(w,last_no_effect_->point);w.u8(std::uint8_t(last_no_effect_->code));w.u8(std::uint8_t(last_no_effect_->node));}
        // Appended separately versioned, no changes to the old hand/skill/place bytes.
        w.boolean(joint_.started);w.boolean(joint_.dependency);w.u8(std::uint8_t(joint_.reason));
        for(auto n:joint_.names)w.u32(n);for(auto q:joint_.goals)point(w,q);
        w.u8(std::uint8_t(joint_.target));point(w,joint_.origin);point(w,joint_.destination);
        w.boolean(joint_.picked);w.boolean(joint_.temporary);w.u8(std::uint8_t(joint_.cursor));
        w.u8(std::uint8_t(joint_.satisfied));w.u8(std::uint8_t(joint_.moves));w.u8(std::uint8_t(joint_.temps));
        w.boolean(bool(joint_.no_effect));if(joint_.no_effect){point(w,joint_.no_effect->point);w.u8(std::uint8_t(joint_.no_effect->code));w.u8(std::uint8_t(joint_.no_effect->node));}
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
        auto reason=[&](){auto t=r.u8();ck(t<=std::uint8_t(Why::DIAGNOSTIC_ABORTED)&&t!=std::uint8_t(Why::ACTIVE),"bad settled private status");return Why(t);};
        m.guide_why_=reason();ck(unsigned(m.guide_why_)<=unsigned(Why::NOT_TWO_PAYABLE),"joint reason in old guide field");m.origin_=point(r);m.dest_=point(r);
        if(r.boolean()){auto a=point(r),c=point(r);ck(!guide_detail::same(a,c),"duplicate actual candidates");m.pair_=gnle17::Candidates{{a,c},m.owner_,m.world_};}
        m.named_started_=r.boolean();m.named_picked_=r.boolean();m.named_dropped_=r.boolean();m.named_why_=reason();ck(unsigned(m.named_why_)<=unsigned(Why::NOT_TWO_PAYABLE),"joint reason in original named field");
        m.named_.object=r.u8();m.named_.name=r.u32();m.named_.authorized=r.boolean();m.named_origin_=point(r);m.named_cursor_=r.u8();
        if(r.boolean()){auto q=point(r);int code=r.u8(),node=r.u8();ck((code==3||code==4)&&node<int(gnle16::Skill::NodeCap),"invalid last learned request");m.last_no_effect_=gnle16::Request{gnle16::Op::Hand,q,code,node};}
        auto& j=m.joint_;j.started=r.boolean();j.dependency=r.boolean();j.reason=reason();
        for(auto& n:j.names)n=r.u32();for(auto& q:j.goals)q=point(r);
        j.target=r.u8();j.origin=point(r);j.destination=point(r);j.picked=r.boolean();j.temporary=r.boolean();
        j.cursor=r.u8();j.satisfied=r.u8();j.moves=r.u8();j.temps=r.u8();
        ck(j.target<=2&&j.satisfied<=3&&j.moves<=3&&j.temps<=1,"invalid settled joint metadata");
        if(r.boolean()){auto q=point(r);int code=r.u8(),node=r.u8();ck((code==3||code==4)&&node<int(gnle16::Skill::NodeCap),"invalid joint no-effect request");j.no_effect=gnle16::Request{gnle16::Op::Hand,q,code,node};}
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
} // namespace gnle25b
