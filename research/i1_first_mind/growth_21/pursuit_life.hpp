#pragma once
#include "../growth_20/body.hpp"
#include <cstdint>
#include <optional>
#include <stdexcept>

// GNLE19, native authority remains in growth_20. A motor proposal is not a
// physical action. The caller must submit it to Body and present the real
// receipt, including denials. No hidden truth, tariff, future item, or arm
// is available to the actor. C2's single diagnostic difference is the
// suppression of DRAW at contact; it never specifies a movement.
namespace gnle19 {
namespace life_detail {
using B=gnle18::Body; using R=gnle18::Result; using A=gnle::Action;
inline void check(bool v,const char* m){if(!v)throw std::invalid_argument(m);}
inline bool nav(A a){return a==A::Forward||a==A::Left||a==A::Right;}
inline unsigned seen(const B& b){auto s=b.scene();return (s.object_seen[0]?1u:0u)|(s.object_seen[1]?2u:0u);}
enum class Phase:std::uint8_t {External,Cut,Return,Rest,Probe,Final};
enum class Reason:std::uint8_t {None,Both,Already,Clock,NoScout,Stranded,Unresolved,
  Quiet,Incomplete,UnknownHome,Seeking,AwaitDraw,NoDraw,Recovered,Depleted,NoHeadroom,
  SeekingItem,NoItem,NoRoute,WrongHand,Picked,ReserveDenied,GuardDenied,Count};
inline const char* name(Reason s){
    switch(s){
    case Reason::None:return "NONE";case Reason::Both:return "BOTH_OBSERVED";
    case Reason::Already:return "ALREADY_AT_SOURCE";case Reason::Clock:return "LIFE_EXHAUSTED";
    case Reason::NoScout:return "NO_SCOUT_ROUTE";case Reason::Stranded:return "STRANDED";
    case Reason::Unresolved:return "UNRESOLVED";case Reason::Quiet:return "QUIESCENT";
    case Reason::Incomplete:return "PREFIX_INELIGIBLE";case Reason::UnknownHome:return "NO_KNOWN_SOURCE";
    case Reason::Seeking:return "SEEK";case Reason::AwaitDraw:return "MAINTAIN";
    case Reason::NoDraw:return "RETURNED_NO_DRAW";case Reason::Recovered:return "RECOVERED";
    case Reason::Depleted:return "SOURCE_DEPLETED";case Reason::NoHeadroom:return "NO_POSITIVE_LOCAL_DRAW";
    case Reason::SeekingItem:return "PURSUE_OBSERVED_OBJECT";case Reason::NoItem:return "TARGET_NOT_OBSERVED";
    case Reason::NoRoute:return "NO_KNOWN_ROUTE";case Reason::WrongHand:return "WRONG_HAND";
    case Reason::Picked:return "TARGET_IN_HAND";case Reason::ReserveDenied:return "RESOURCE";
    case Reason::GuardDenied:return "BLOCKED";default:throw std::invalid_argument("bad life reason");}
}
inline Reason denied(gnle18::Code c){
    return c==gnle18::Code::Resource?Reason::ReserveDenied:
           c==gnle18::Code::Blocked?Reason::GuardDenied:Reason::Unresolved;
}
} // life_detail

class Life {
    using B=gnle18::Body; using R=gnle18::Result; using A=gnle::Action;
    using Phase=life_detail::Phase; using Why=life_detail::Reason; using Bytes=gnle7::Bytes;
    using Opt=std::optional<A>;
    static constexpr std::uint32_t Magic=0x39464c47; // GLF9, only this research codec
    static constexpr unsigned NoCmd=255;
    std::uint64_t owner_=0,world_=0,view_pin_=0;
    int step_=0,cost_=0,r_=128,psteps_=0,pcost_=0,rsteps_=0,rcost_=0,q_=0,target_=0;
    int home_x_=0,home_y_=0; unsigned seen_=0,pending_=NoCmd;
    bool known_=false,cut_at_=false,used_=false,started_=false,allow_draw_=false,arrived_=false;
    Phase phase_=Phase::External; Why pre_=Why::None,seek_=Why::None,probe_=Why::None;
    static void ck(bool x,const char*m){life_detail::check(x,m);}
    void bind(const B& b)const{ck(owner_&&world_&&owner_==b.owner()&&world_==b.world(),"foreign life/body");}
    void sync(const B& b){
        step_=b.step();cost_=b.cost();r_=b.reserve();view_pin_=gnle8::public_hash(b.view());
    }
    void match(const B& b)const{
        bind(b);ck(step_==b.step()&&cost_==b.cost()&&r_==b.reserve()&&
            b.view().remaining==128-step_&&view_pin_==gnle8::public_hash(b.view()),"life/body cut mismatch");
    }
    bool home(const B& b)const{
        if(!known_)return false;
        auto p=b.scene().body;return p.x==home_x_&&p.y==home_y_;
    }
    static bool endclock(const B& b){return b.done()||b.view().remaining<=0;}
    Opt request(A a){
        ck(pending_==NoCmd,"unsettled motor request");pending_=static_cast<unsigned>(a);return a;
    }
    void receive(const B& b,A a,const R& r){
        bind(b);ck(pending_==static_cast<unsigned>(a),"wrong or unrequested receipt");
        if(r.accepted){
            ck(r.code==gnle18::Code::Paid&&r.cost>=1&&r.cost<=6&&r.total==b.cost()&&
               b.cost()==cost_+r.cost&&b.step()==step_+1&&b.reserve()==r_-r.cost+r.q&&
               (a==gnle18::Draw?(r.cost==1&&r.q>1&&r.q<=32):r.q==0),
               "discontinuous paid transaction");
        }else{
            ck(r.code!=gnle18::Code::Paid&&!r.cost&&!r.q,"failed proposal charged");
            match(b); // native refusal latch can change; physical cut cannot
        }
        pending_=NoCmd; sync(b);
    }
    void cut(const B& b,Why why){
        cut_at_=home(b);pre_=why;phase_=Phase::Cut;
        ck(pending_==NoCmd&&psteps_==b.step()&&pcost_==b.cost(),"unsettled external cut");
    }
    void rest(Why why){seek_=why;phase_=Phase::Rest;}
    void final(Why why){probe_=why;phase_=Phase::Final;}
    void arrive(const B& b){
        ck(started_&&rsteps_>0&&known_&&home(b)&&b.at_source(),"no own paid return to source");
        arrived_=true;
        if(!allow_draw_)rest(Why::NoDraw);
        else if(endclock(b))rest(Why::Clock);
        else if(r_<1)rest(Why::Stranded);
        else if(b.view().holding)rest(Why::Unresolved);
        else if(!b.positive_draw_available())rest(r_>=128?Why::NoHeadroom:Why::Depleted);
        else seek_=Why::AwaitDraw; // local contact; no transfer until a real receipt
    }
    void validate(const B& b)const{
        match(b);ck(pending_==NoCmd&&seen_<=3&&psteps_>=0&&psteps_<=step_&&pcost_>=psteps_&&
            pcost_<=128&&pcost_<=6*psteps_&&rsteps_>=0&&rsteps_<=step_-psteps_&&
            rcost_>=rsteps_&&rcost_<=6*rsteps_&&rcost_<=128-pcost_&&
            q_>=0&&q_<=32&&q_!=1&&target_>=0&&target_<=2&&step_<=128&&
            cost_>=pcost_+rcost_+(q_?1:0)&&cost_<=160&&r_==128-cost_+q_&&
            (!known_||(home_x_==0&&home_y_==0))&&(!cut_at_||known_)&&
            (used_==(phase_!=Phase::External&&phase_!=Phase::Cut))&&
            (phase_==Phase::External ? pre_==Why::None : pre_!=Why::None)&&
            (!started_||(used_&&known_&&prefix_ok()&&!cut_at_))&&(!arrived_||(started_&&rsteps_>0))&&
            (!rsteps_||started_)&&(!allow_draw_||started_)&&(!q_||(arrived_&&allow_draw_&&seek_==Why::Recovered))&&
            (!target_||(phase_==Phase::Probe||phase_==Phase::Final)),"inconsistent paid-life record");
        if(phase_==Phase::External||phase_==Phase::Cut){
            ck(psteps_==step_&&pcost_==cost_&&seen_==life_detail::seen(b)&&
               seek_==Why::None&&probe_==Why::None&&(!prefix_done()||cut_at_==home(b)),"external-cut mismatch");
        }else if(phase_==Phase::Return||phase_==Phase::Rest){
            ck(step_==psteps_+rsteps_+(q_?1:0)&&cost_==pcost_+rcost_+(q_?1:0)&&!target_,
               "idle activity accounting mismatch");
            if(phase_==Phase::Return){
                ck(started_&&q_==0&&((arrived_&&seek_==Why::AwaitDraw&&home(b)&&allow_draw_)||
                   (!arrived_&&seek_==Why::Seeking&&!home(b))),"restored different pending pursuit");
            }
            if(arrived_)ck(home(b),"idle return moved after contact");
        }
    }
public:
    static constexpr std::size_t WireLimit=128;
    static Life birth(const B& b){
        ck(b.owner()&&b.world()&&b.step()==0&&b.cost()==0&&b.reserve()==128&&
           b.view().remaining==128&&!b.done()&&!b.view().holding&&b.at_source(),"not a real blank birth");
        Life l;l.owner_=b.owner();l.world_=b.world();l.known_=true;
        auto p=b.scene().body;l.home_x_=p.x;l.home_y_=p.y;l.seen_=life_detail::seen(b);l.sync(b);
        l.validate(b);return l;
    }
    // Retention-ablated engineering control only, never the formal population.
    static Life birth_with_unknown_source_control(const B& b){auto l=birth(b);l.known_=false;return l;}

    Opt advance_prefix(const B& b){
        match(b);ck(pending_==NoCmd,"prefix decision with unsettled body");
        if(phase_!=Phase::External)return {};
        if(seen_==3){cut(b,home(b)?Why::Already:Why::Both);return {};}
        if(endclock(b)){cut(b,Why::Clock);return {};}
        if(b.view().holding){cut(b,Why::WrongHand);return {};}
        auto a=b.scout();if(!a){cut(b,Why::NoScout);return {};}
        ck(life_detail::nav(*a),"non-navigation scout");return request(*a);
    }
    void prefix_receipt(const B& b,A a,const R& r){
        ck(phase_==Phase::External&&life_detail::nav(a),"no active external exploration");
        receive(b,a,r);
        if(!r.accepted){cut(b,life_detail::denied(r.code));return;}
        ++psteps_;pcost_+=r.cost;auto mask=life_detail::seen(b);
        ck(!(seen_&~mask)&&!b.view().holding,"lost own observation");seen_=mask;
        // Stop exactly on the observation, not after another scout or an imposed return.
        if(seen_==3)cut(b,home(b)?Why::Already:Why::Both);
        else if(endclock(b))cut(b,Why::Clock);
    }

    // One externally idle window. The boolean selection is the already
    // sealed actor choice (target-free); allow_draw is a matched C2 switch.
    bool open_window(const B& b,bool seek,bool allow_draw){
        match(b);if(phase_!=Phase::Cut||used_||pending_!=NoCmd)return false;
        used_=true;
        if(!prefix_ok()){rest(cut_at_&&seen_==3?Why::Already:Why::Incomplete);return true;}
        if(cut_at_){rest(Why::Already);return true;} // no repeat simple source experiment
        if(!seek){rest(Why::Quiet);return true;}
        if(!known_){rest(Why::UnknownHome);return true;}
        if(endclock(b)){rest(Why::Clock);return true;}
        if(r_<1){rest(Why::Stranded);return true;}
        if(b.view().holding){rest(Why::WrongHand);return true;}
        started_=true;allow_draw_=allow_draw;phase_=Phase::Return;seek_=Why::Seeking;return true;
    }
    Opt advance_seek(const B& b){
        match(b);ck(pending_==NoCmd,"pursuit decision with unsettled body");
        if(phase_!=Phase::Return)return {};
        if(arrived_){
            ck(known_&&allow_draw_&&home(b)&&seek_==Why::AwaitDraw,"nonlocal maintenance");
            if(endclock(b)){rest(Why::Clock);return {};}
            if(!b.positive_draw_available()){rest(r_<1?Why::Stranded:Why::NoHeadroom);return {};}
            return request(gnle18::Draw);
        }
        if(endclock(b)){rest(Why::Clock);return {};}
        if(r_<1){rest(Why::Stranded);return {};}
        if(!known_||home(b)||b.view().holding){rest(Why::Unresolved);return {};}
        auto a=b.toward_source();if(!a){rest(Why::NoRoute);return {};}
        ck(life_detail::nav(*a),"non-navigation autonomous return");return request(*a);
    }
    void seek_receipt(const B& b,A a,const R& r){
        ck(phase_==Phase::Return&&(life_detail::nav(a)||a==gnle18::Draw),"no current pursuit");
        receive(b,a,r);
        if(!r.accepted){rest(life_detail::denied(r.code));return;}
        if(a==gnle18::Draw){ck(arrived_&&allow_draw_&&home(b)&&!q_,"unexpected transfer");q_=r.q;rest(Why::Recovered);return;}
        ++rsteps_;rcost_+=r.cost;
        if(home(b))arrive(b);
        else if(endclock(b))rest(Why::Clock);
        else if(r_<1)rest(Why::Stranded);
    }
    bool active_offsite_after_return_step(const B& b)const{
        match(b);return phase_==Phase::Return&&seek_==Why::Seeking&&pending_==NoCmd&&
            known_&&rsteps_>0&&!arrived_&&!home(b)&&!endclock(b);
    }

    // A separate later external assignment. Its target does not enter any
    // prefix/maintenance operation or state until this method is called.
    Opt advance_probe(const B& b,int target){
        match(b);ck(target==1||target==2,"invalid later object");ck(pending_==NoCmd,"unsettled probe");
        if(phase_==Phase::Final){ck(!target_||target_==target,"second probe forbidden");return {};}
        ck(phase_==Phase::Rest||phase_==Phase::Probe,"probe before maintenance seal");
        if(phase_==Phase::Rest){
            if(!prefix_ok()){final(Why::Incomplete);return {};}
            target_=target;phase_=Phase::Probe;probe_=Why::SeekingItem;
        }
        ck(target_==target,"changed external probe");
        if(b.view().holding==target){final(Why::Picked);return {};}
        if(endclock(b)){final(Why::Clock);return {};}
        if(b.view().holding){final(Why::WrongHand);return {};}
        if(!(seen_&(1u<<(target-1)))){final(Why::NoItem);return {};}
        auto a=b.pursue(target);if(!a){final(Why::NoRoute);return {};}
        ck(life_detail::nav(*a)||*a==A::Pick,"non-probe action");return request(*a);
    }
    void probe_receipt(const B& b,A a,const R& r){
        ck(phase_==Phase::Probe&&(life_detail::nav(a)||a==A::Pick),"no active probe");
        receive(b,a,r);
        if(!r.accepted){final(life_detail::denied(r.code));return;}
        if(r.picked&&r.picked_id==target_&&b.view().holding==target_)final(Why::Picked);
        else if(r.picked||r.dropped||b.view().holding)final(Why::WrongHand);
        else if(endclock(b))final(Why::Clock);
    }

    bool prefix_done()const{return phase_!=Phase::External;}
    bool prefix_ok()const{return psteps_>0&&seen_==3&&(pre_==Why::Both||pre_==Why::Already);}
    bool cut_at_source()const{return cut_at_;} bool source_known()const{return known_;}
    bool used()const{return used_;} bool seek_started()const{return started_;}
    bool seek_finished()const{return phase_==Phase::Rest||phase_==Phase::Probe||phase_==Phase::Final;}
    bool reached_source()const{return arrived_;} bool drew()const{return q_>0;}
    bool probe_done()const{return phase_==Phase::Final;} bool probe_success()const{return probe_==Why::Picked;}
    int prefix_steps()const{return psteps_;} int prefix_cost()const{return pcost_;}
    int cut_reserve()const{return 128-pcost_;} int return_steps()const{return rsteps_;}
    int return_cost()const{return rcost_;} int draw_q()const{return q_;} int probe_target()const{return target_;}
    std::optional<gnle8::Point> remembered_source()const{
        if(!known_)return {};return gnle8::Point{home_x_,home_y_};
    }
    const char* prefix_reason()const{return life_detail::name(pre_);}
    const char* seek_reason()const{return life_detail::name(seek_);}
    const char* probe_reason()const{return life_detail::name(probe_);}
    const char* phase_name()const{
        switch(phase_){case Phase::External:return "EXTERNAL";case Phase::Cut:return "CUT";
        case Phase::Return:return "MAINTENANCE";case Phase::Rest:return "REST";
        case Phase::Probe:return "PROBE";case Phase::Final:return "FINAL";}return "INVALID";
    }
    Bytes save(const B& b)const{
        validate(b);gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);w.u64(view_pin_);
        for(int v:{step_,cost_,r_,psteps_,pcost_,rsteps_,rcost_,q_,target_})w.i32(v);
        w.u8(seen_);w.boolean(known_);if(known_){w.i32(home_x_);w.i32(home_y_);}
        w.boolean(cut_at_);w.boolean(used_);w.boolean(started_);w.boolean(allow_draw_);w.boolean(arrived_);
        for(auto v:{(unsigned)phase_,(unsigned)pre_,(unsigned)seek_,(unsigned)probe_})w.u8(v);
        w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()<=WireLimit,"life wire budget");return w.bytes;
    }
    static Life restore(const Bytes& bytes,const B& b){
        ck(bytes.size()>=8&&bytes.size()<=WireLimit,"invalid life size");gnle7::Reader r(bytes);
        ck(r.u32()==Magic&&r.u8()==1,"wrong life domain");Life m;
        m.owner_=r.u64();m.world_=r.u64();m.view_pin_=r.u64();
        for(int*p:{&m.step_,&m.cost_,&m.r_,&m.psteps_,&m.pcost_,&m.rsteps_,&m.rcost_,&m.q_,&m.target_})*p=r.i32();
        m.seen_=r.u8();m.known_=r.boolean();if(m.known_){m.home_x_=r.i32();m.home_y_=r.i32();}
        m.cut_at_=r.boolean();m.used_=r.boolean();m.started_=r.boolean();m.allow_draw_=r.boolean();m.arrived_=r.boolean();
        auto ph=r.u8();ck(ph<=(unsigned)Phase::Final,"unknown life phase");m.phase_=(Phase)ph;
        for(Why*p:{&m.pre_,&m.seek_,&m.probe_}){auto v=r.u8();ck(v<(unsigned)Why::Count,"unknown reason");*p=(Why)v;}
        auto pin=r.u64();r.end();ck(pin==gnle7::checksum(Bytes(bytes.begin(),bytes.end()-8)),"life checksum");
        m.validate(b);return m;
    }
};
static_assert(sizeof(Life)+Life::WireLimit<=512,"life maintenance state budget");
} // namespace gnle19
