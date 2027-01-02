#pragma once
// GNLE28: a bounded research opportunity clock around the exact GNLE26
// single authority. No motor is selected here, no Mind type or private
// belief/goal is consulted. All actual world transactions use the old Port.
#include "../../growth_28/b/shared_world.hpp"
#include <optional>
#include <limits>

namespace gnle28 {
using U=std::uint64_t;
using Bytes=gnle26::Bytes;
using gnle26::SharedWorld;
using gnle26::Request;
using gnle26::Receipt;
using gnle26::Code;
using gnle26::Obs;
enum class WakeReason:std::uint8_t {None,NewDemand,Observation,PriorReceipt,StageTransition};
struct ActorActivity {
    unsigned opportunities=0,attempts=0,paid=0,waits=0,fees=0,observation_changes=0,demands=0,resources=0,signals=0,received=0;
};
struct ScheduleAudit {
    U world=0;
    std::array<U,2> owners{};
    int start=0,next=0;
    unsigned opportunities=0,cycles=0;
    bool cycle_active=false,quiescent=false,last_cycle_active=false,wake_pending=false,cap_reached=false;
    unsigned wakes=0;
    int last_wake_actor=-1;
    WakeReason last_wake_reason=WakeReason::None;
    std::array<ActorActivity,2> actors{};
};
// A stale proposal is not a receipt available to private learning. Only a
// genuinely accepted motor or the existing own irreversible RESOURCE latch
// may go into the actor's actual receipt-handling path. The caller must make
// a separate lawful own observation if it wants the changed current view.
inline bool actor_receipt_allowed(const Receipt&r){
    return (r.accepted&&r.code==Code::Paid)||(!r.accepted&&r.code==Code::Resource);
}
class Schedule {
    static constexpr std::uint32_t Magic=0x31533847; // G8S1
    ScheduleAudit a_{};
    static void ck(bool ok,const char*why){if(!ok)throw std::invalid_argument(why);}
    static bool slot(int i){return i==0||i==1;}
    static bool valid_wake(WakeReason r){return r>WakeReason::None&&r<=WakeReason::StageTransition;}
    static void count_guard(const ActorActivity&x){
        constexpr auto max=std::numeric_limits<unsigned>::max();
        for(auto n:{x.opportunities,x.attempts,x.paid,x.waits,x.fees,x.observation_changes,x.demands,x.resources,x.signals,x.received})
            ck(n<max,"schedule accounting overflow");
    }
    bool quiet_now()const{
        return a_.opportunities>0&&a_.opportunities%2==0&&!a_.last_cycle_active&&!a_.wake_pending;
    }
    void validate()const{
        ck(a_.world&&a_.owners[0]&&a_.owners[1]&&a_.owners[0]!=a_.owners[1]&&a_.world!=a_.owners[0]&&a_.world!=a_.owners[1]&&
           slot(a_.start)&&slot(a_.next)&&a_.next==(a_.start+int(a_.opportunities%2))%2&&a_.cycles==a_.opportunities/2&&
           (a_.opportunities%2||!a_.cycle_active)&&(a_.cycles||!a_.last_cycle_active)&&
           a_.quiescent==quiet_now()&&a_.opportunities<=OpportunityCap&&a_.cap_reached==(a_.opportunities==OpportunityCap)&&a_.wakes<=a_.cycles&&
           (a_.wakes?(slot(a_.last_wake_actor)&&valid_wake(a_.last_wake_reason)):
            (a_.last_wake_actor==-1&&a_.last_wake_reason==WakeReason::None))&&
           (!a_.wake_pending||(a_.wakes>0&&a_.opportunities%2==0&&!a_.last_cycle_active)),
           "invalid alternating opportunity/wake accounting");
        U paid=0;
        for(int i=0;i<2;++i){
            const auto& x=a_.actors[i];
            const auto expected=a_.opportunities/2+unsigned(i==a_.start&&a_.opportunities%2);
            ck(x.opportunities==expected&&U(x.attempts)+x.waits+x.signals==x.opportunities&&
               x.paid<=x.attempts&&x.paid<=128&&x.fees>=x.paid&&U(x.fees)<=6*U(x.paid)&&x.fees<=64&&
               x.observation_changes<=x.opportunities&&x.demands<=x.opportunities&&x.signals<=2&&x.received<=x.opportunities&&x.resources<=1&&x.resources<=x.attempts-x.paid,
               "invalid per-owner opportunity ledger");
            paid+=x.paid;
        }
        ck(paid<=128,"scheduler exceeds native paid horizon");
    }
    void mark_wake(int actor,WakeReason reason){
        ck(a_.quiescent&&slot(actor)&&valid_wake(reason)&&a_.wakes<std::numeric_limits<unsigned>::max(),"invalid wake");
        ++a_.wakes;a_.last_wake_actor=actor;a_.last_wake_reason=reason;a_.wake_pending=true;a_.quiescent=false;
    }
    explicit Schedule(U world,std::array<U,2> owners,int first){
        a_.world=world;a_.owners=owners;a_.start=a_.next=first;validate();
    }
    static void wire_actor(gnle7::Writer&w,const ActorActivity&x){
        for(unsigned n:{x.opportunities,x.attempts,x.paid,x.waits,x.fees,x.observation_changes,x.demands,x.resources,x.signals,x.received})w.u32(n);
    }
    static ActorActivity read_actor(gnle7::Reader&r){
        ActorActivity x;
        for(unsigned*p:{&x.opportunities,&x.attempts,&x.paid,&x.waits,&x.fees,&x.observation_changes,&x.demands,&x.resources,&x.signals,&x.received})*p=r.u32();
        return x;
    }
    struct RestoreTag{};
    Schedule(RestoreTag,const Bytes&raw,U world,std::array<U,2> owners,int start){
        ck(raw.size()==WireSize,"bad opportunity checkpoint size");gnle7::Reader r(raw);
        ck(r.u32()==Magic&&r.u8()==1,"bad opportunity version");
        a_.world=r.u64();for(auto&x:a_.owners)x=r.u64();a_.start=int(r.u8());a_.next=int(r.u8());
        ck(a_.world==world&&a_.owners==owners&&a_.start==start,"foreign opportunity checkpoint");
        a_.opportunities=r.u32();a_.cycles=r.u32();a_.cycle_active=r.boolean();a_.last_cycle_active=r.boolean();a_.wake_pending=r.boolean();
        a_.wakes=r.u32();a_.last_wake_actor=r.i32();a_.last_wake_reason=WakeReason(r.u8());
        for(auto&x:a_.actors)x=read_actor(r);
        a_.quiescent=quiet_now();a_.cap_reached=a_.opportunities==OpportunityCap;
        ck(r.u64()==gnle7::checksum(Bytes(raw.begin(),raw.end()-8)),"opportunity checksum");r.end();validate();
        ck(save()==raw,"noncanonical opportunity checkpoint");
    }
public:
    static constexpr std::size_t WireSize=139;
    static constexpr unsigned OpportunityCap=512; // bounded administrative cap, NOT native stop or death
    Schedule(const Schedule&)=delete;Schedule&operator=(const Schedule&)=delete;
    Schedule(Schedule&&other)noexcept:a_(other.a_){other.a_.world=0;}
    Schedule&operator=(Schedule&&other)noexcept{if(this!=&other){a_=other.a_;other.a_.world=0;}return *this;}
    static Schedule birth(U world,std::array<U,2> owners,int start){return Schedule(world,owners,start);}
    static Schedule restore(const Bytes&raw,U world,std::array<U,2> owners,int start){return Schedule(RestoreTag{},raw,world,owners,start);}
    int next()const{validate();return a_.next;}
    bool quiescent()const{validate();return a_.quiescent;}
    bool cap_reached()const{validate();return a_.cap_reached;}
    ScheduleAudit audit()const{validate();return a_;}
    std::size_t bytes()const{return sizeof(Schedule);}
    // Evaluator reports a separately documented legitimate trigger. This is
    // not a motor or observation; owner-specific trigger never reorders next.
    bool wake(int actor,WakeReason reason){
        validate();
        if(!a_.quiescent||a_.cap_reached||!slot(actor)||!valid_wake(reason))return false;
        mark_wake(actor,reason);validate();return true;
    }
    // Changed legal observation/new typed demand are facts from that actor's
    // own opportunity manager, not inferred by a scheduler or hidden world.
    // The two internal Port::observe calls below inspect *only* the addressed
    // own physical accounting and identity; no perception is delivered to
    // an agent, no memory update, no second action. On a cached true receipt,
    // actual step/fee delta is zero, so paid activity is not double-counted.
    private:
    std::optional<Receipt> complete_impl(int actor,SharedWorld::Port port,const std::optional<Request>&request,
                                         bool own_observation_changed,bool new_demand,bool signal,bool received){
        ck(!(request&&signal),"physical and communication opportunity cannot coexist");
        validate();ck(slot(actor)&&actor==a_.next,"out-of-turn opportunity");
        ck(!a_.cap_reached,"administrative opportunity cap; no native stop");
        auto&x=a_.actors[unsigned(actor)];count_guard(x);
        ck(!signal||x.signals<2,"one ASK and one response signal per owner at most");
        const auto pre=port.observe();
        ck(pre.owner==a_.owners[unsigned(actor)]&&pre.world==a_.world,"wrong bound own port");
        if(a_.quiescent){
            ck(own_observation_changed||new_demand||received,"quiescent opportunity requires genuine wake, not repeated poll");
            mark_wake(actor,new_demand?WakeReason::NewDemand:own_observation_changed?WakeReason::Observation:WakeReason::PriorReceipt);
        }
        std::optional<Receipt> out;
        unsigned actual_paid=0,actual_fee=0,resource_latch=0;
        if(request){
            out=port.submit(*request); // ONLY real native submission in an opportunity
            const auto post=port.observe();
            const int ds=post.step-pre.step,df=pre.reserve-post.reserve;
            ck(post.owner==pre.owner&&post.world==pre.world&&ds>=0&&ds<=1&&df>=0&&df<=6&&
               (ds?df>=1:df==0),"invalid actual own paid opportunity delta");
            actual_paid=unsigned(ds);actual_fee=unsigned(df);resource_latch=unsigned(!pre.refused&&post.refused);
            if(ds)ck(out->accepted&&out->code==Code::Paid&&out->fee==df&&
                gnle26::observation_bytes(out->next)==gnle26::observation_bytes(post),"actual paid receipt/current cut mismatch");
            else ck(post.local==pre.local&&post.dir==pre.dir&&post.hand==pre.hand&&post.stopped==pre.stopped&&
                (!pre.refused||post.refused)&&(!resource_latch||out->code==Code::Resource),"unpaid request mutated own physical state");
        }
        ++x.opportunities;
        if(request)++x.attempts;else if(signal)++x.signals;else ++x.waits;
        x.paid+=actual_paid;x.fees+=actual_fee;x.resources+=resource_latch;
        x.observation_changes+=unsigned(own_observation_changed);x.demands+=unsigned(new_demand);x.received+=unsigned(received);
        // Even a denied submitted request is activity; cannot claim quiet
        // merely because an actual attempt failed. No-action alone is WAIT.
        const bool activity=bool(request)||signal||received||own_observation_changed||new_demand;
        if(a_.opportunities%2){
            a_.last_cycle_active=a_.cycle_active||activity;a_.cycle_active=false;++a_.cycles;
        }else a_.cycle_active=activity;
        ++a_.opportunities;a_.next=1-a_.next;a_.wake_pending=false;a_.quiescent=quiet_now();a_.cap_reached=a_.opportunities==OpportunityCap;
        validate();return out;
    }
    public:
    std::optional<Receipt> complete(int actor,SharedWorld::Port port,const std::optional<Request>&request,
                                    bool changed=false,bool demand=false,bool received=false){
        return complete_impl(actor,port,request,changed,demand,false,received);
    }
    void complete_signal(int actor,SharedWorld::Port port,bool changed=false,bool demand=false,bool received=false){
        (void)complete_impl(actor,port,{},changed,demand,true,received);
    }
    Bytes save()const{
        validate();gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(a_.world);for(auto id:a_.owners)w.u64(id);
        w.u8(a_.start);w.u8(a_.next);w.u32(a_.opportunities);w.u32(a_.cycles);
        w.boolean(a_.cycle_active);w.boolean(a_.last_cycle_active);w.boolean(a_.wake_pending);
        w.u32(a_.wakes);w.i32(a_.last_wake_actor);w.u8(unsigned(a_.last_wake_reason));
        for(const auto&x:a_.actors)wire_actor(w,x);
        w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()==WireSize,"opportunity wire layout");return w.bytes;
    }
};
static_assert(sizeof(Schedule)<1024,"bounded scheduler; no duplicated world or private state");
} // namespace gnle28
