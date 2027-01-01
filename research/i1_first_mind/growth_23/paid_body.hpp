#pragma once
#include "../growth_22/sustained_life.hpp"
#include "../growth_22/sustained_work.hpp"
#include <native20/growth_17/learner.hpp>
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>

// GNLE21 one paid body. Never expose a mutable Carry or Body. All guided,
// autonomously maintained and later named actions synchronously pass the
// original Body's exact current commit and actual receipt. Cognitive receipt
// consumers see only their own already-available before/after observation.
namespace gnle21 {
using B=gnle18::Body;
using A=gnle::Action;
using E=gnle19::Evidence;
using WE=gnle20::WorkEvidence;
using Bytes=gnle7::Bytes;
struct Paid {
    gnle18::Commit commit;
    gnle18::Result result;
    gnle15::OwnObs pre,post;
    int post_step=0;
};
namespace paid_detail {
inline void ck(bool x,const char* why){if(!x)throw std::invalid_argument(why);}
inline bool nav(A a){return a==A::Forward||a==A::Left||a==A::Right;}
inline bool hand(A a){return a==A::Pick||a==A::Drop;}
inline bool both(const B& b){auto s=b.scene();return s.object_seen[0]&&s.object_seen[1];}
enum class Phase:std::uint8_t {Scout,Guide,Maintain,Named,Final};
enum class Why:std::uint8_t {None,Ineligible,Quiet,Seeking,Contact,Recovered,Resources,Blocked,Clock,Held,Unknown,NoPositive,Count};
inline const char* status(Why x){
    switch(x){
    case Why::None:return "NONE";case Why::Ineligible:return "INELIGIBLE";
    case Why::Quiet:return "QUIESCENT";case Why::Seeking:return "SEEK";
    case Why::Contact:return "MAINTAIN";case Why::Recovered:return "RECOVERED";
    case Why::Resources:return "RESOURCE";case Why::Blocked:return "BLOCKED";
    case Why::Clock:return "LIFE_EXHAUSTED";case Why::Held:return "HAND_OCCUPIED";
    case Why::Unknown:return "UNRESOLVED";case Why::NoPositive:return "NO_POSITIVE_LOCAL_DRAW";
    default:throw std::invalid_argument("bad maintenance result");
    }
}
}
struct Window {
    using Why=paid_detail::Why;
    bool opened=false,started=false,local=false,reached=false,finished=false,refused=false;
    int cut_step=0,cut_cost=0,cut_r=0,return_steps=0,return_cost=0,q=0;
    Why reason=Why::None;
    int net()const{return q-return_cost-(q?1:0);}
    int paid_steps()const{return return_steps+(q?1:0);}
    int paid_cost()const{return return_cost+(q?1:0);}
    const char* status()const{return paid_detail::status(reason);}
};
class PaidBody {
    using Phase=paid_detail::Phase;using Why=paid_detail::Why;
    static constexpr std::uint32_t Magic=0x31425047; // GPB1, GNLE21 body/observations only
    static constexpr unsigned NoCmd=255;
    B body_;
    E evidence_;
    WE work_evidence_;
    Phase phase_=Phase::Scout;
    bool prefix_closed_=false,prefix_ok_=false,refused_=false,guide_proof_=false;
    int prefix_steps_=0,prefix_cost_=0,guide_picks_=0,guide_drops_=0,guide_object_=0;
    int last_step_=0,last_cost_=0;
    std::uint64_t view_pin_=0;
    unsigned pending_=NoCmd;
    Window window_{};
    static void ck(bool x,const char* why){paid_detail::ck(x,why);}
    explicit PaidBody(B b,E e,WE w):body_(std::move(b)),evidence_(std::move(e)),work_evidence_(std::move(w)){settle();}
    void settle(){last_step_=body_.step();last_cost_=body_.cost();view_pin_=gnle8::public_hash(body_.view());}
    bool dead()const{return body_.done()||body_.view().remaining<=0;}
    void close_window(Why why){
        window_.finished=true;window_.reason=why;
        phase_=window_.opened&&guide_proof_?Phase::Named:Phase::Final;
    }
    void arrive(){
        ck(window_.started&&window_.return_steps>0&&body_.at_source(),"return without actual navigation");
        window_.reached=true;
        if(dead())close_window(Why::Clock);
        else if(body_.reserve()<1)close_window(Why::Resources);
        else if(body_.view().holding)close_window(Why::Held);
        else if(!body_.positive_draw_available())close_window(Why::NoPositive);
        else window_.reason=Why::Contact;
    }
    void window_receipt(A a,const gnle18::Result& x){
        ck(phase_==Phase::Maintain&&window_.opened&&!window_.finished&&pending_==unsigned(a),"unrequested maintenance receipt");
        pending_=NoCmd;
        if(!x.accepted){
            window_.refused=true;close_window(x.code==gnle18::Code::Resource?Why::Resources:
                x.code==gnle18::Code::Blocked?Why::Blocked:Why::Unknown);return;
        }
        if(a==gnle18::Draw){
            ck((window_.local||window_.reached)&&body_.at_source()&&!window_.q&&x.q>1&&x.q<=32&&x.cost==1,
               "nonlocal or repeated native draw");
            window_.q=x.q;close_window(Why::Recovered);return;
        }
        ck(window_.started&&!window_.local&&!window_.reached&&paid_detail::nav(a),"non-navigation pursuit");
        ++window_.return_steps;window_.return_cost+=x.cost;
        if(body_.at_source())arrive();
        else if(dead())close_window(Why::Clock);
        else if(body_.reserve()<1)close_window(Why::Resources);
    }
    void validate()const{
        evidence_.match(body_);work_evidence_.match(body_);
        ck(pending_==NoCmd&&last_step_==body_.step()&&last_cost_==body_.cost()&&
           view_pin_==gnle8::public_hash(body_.view())&&body_.view().remaining==128-last_step_&&
           prefix_closed_==(phase_!=Phase::Scout)&&
           prefix_steps_>=0&&prefix_steps_<=last_step_&&prefix_cost_>=prefix_steps_&&prefix_cost_<=last_cost_&&
           guide_picks_>=0&&guide_drops_>=0&&guide_drops_<=guide_picks_&&guide_object_>=0&&guide_object_<=2&&
           (!guide_picks_||guide_object_)&&(!guide_proof_||(prefix_ok_&&guide_picks_==1&&guide_drops_==1))&&
           (!window_.started||window_.opened)&&(!window_.local||(window_.opened&&!window_.started))&&
           (!window_.reached||(window_.started&&window_.return_steps>0))&&
           window_.return_steps>=0&&window_.return_cost>=window_.return_steps&&window_.return_cost<=6*window_.return_steps&&
           window_.q>=0&&window_.q<=32&&window_.q!=1&&
           (!window_.q||(window_.opened&&window_.finished&&(window_.reached||window_.local)))&&
           body_.reserve()==128-body_.cost()+window_.q&&body_.cost()<=160,"invalid settled integrated body");
        if(window_.opened){
            ck(guide_proof_&&window_.cut_step>=prefix_steps_&&window_.cut_cost>=prefix_cost_&&
               window_.cut_r==128-window_.cut_cost&&last_step_>=window_.cut_step+window_.paid_steps()&&
               last_cost_>=window_.cut_cost+window_.paid_cost(),"invalid maintenance ledger");
            if(phase_==Phase::Maintain)ck(!window_.finished&&last_step_==window_.cut_step+window_.paid_steps()&&
               last_cost_==window_.cut_cost+window_.paid_cost()&&
               ((window_.local||window_.reached)?(body_.at_source()&&window_.reason==Why::Contact):
                (window_.started&&!body_.at_source()&&window_.reason==Why::Seeking)),"invalid in-flight window");
            else ck(window_.finished&&(phase_==Phase::Named||phase_==Phase::Final),"opened window not sealed");
        }else{
            ck(!window_.started&&!window_.local&&!window_.reached&&!window_.q&&!window_.return_steps&&!window_.return_cost&&
               !window_.refused&&!guide_proof_&&
               (window_.finished?(phase_==Phase::Final&&window_.reason==Why::Ineligible):
                (phase_==Phase::Scout||phase_==Phase::Guide)),"unopened maintenance mutated");
        }
    }
public:
    static constexpr std::size_t ActorBudget=B::ActorBudget+sizeof(E)+sizeof(WE)+512;
    static constexpr std::size_t SaveLimit=8192;
    static PaidBody birth(std::uint64_t seed,int ref,bool swap,gnle3::Law law,std::uint64_t owner,std::uint64_t world){
        auto b=B::birth(seed,ref,swap,law,owner,world);
        auto e=E::birth(b);auto w=WE::birth(b);return PaidBody(std::move(b),std::move(e),std::move(w));
    }
    const B& body()const{return body_;}
    const E& evidence()const{return evidence_;}
    const WE& work_evidence()const{return work_evidence_;}
    bool scouting()const{return phase_==Phase::Scout;}
    bool guiding()const{return phase_==Phase::Guide;}
    bool prefix_closed()const{return prefix_closed_;}
    bool prefix_ok()const{return prefix_ok_;}
    int prefix_steps()const{return prefix_steps_;}
    int prefix_cost()const{return prefix_cost_;}
    bool blocked()const{return refused_;}
    bool guide_physical_complete()const{return guide_picks_==1&&guide_drops_==1&&!body_.view().holding&&!refused_;}
    bool window_active()const{return phase_==Phase::Maintain;}
    bool window_finished()const{return window_.finished;}
    const Window& window()const{return window_;}
    bool named_work_ready()const{return phase_==Phase::Named&&guide_proof_&&window_.finished&&!refused_&&!dead()&&!body_.view().holding&&body_.reserve()>0;}
    bool final()const{return phase_==Phase::Final;}
    const char* phase_name()const{
        switch(phase_){case Phase::Scout:return "SCOUT";case Phase::Guide:return "GUIDE";
        case Phase::Maintain:return "MAINTENANCE";case Phase::Named:return "NAMED";case Phase::Final:return "FINAL";}
        return "INVALID";
    }

    // Actual proposal/receipt only: no alternate controller and no synthetic
    // result. A genuine paid invalid-hand/no-effect attempt remains observable;
    // a refused command remains only a refusal, never a learning receipt.
    Paid apply(A a){
        ck(!refused_&&!dead(),"motor unavailable after trusted refusal/lifetime");
        if(scouting())ck(paid_detail::nav(a),"only actual scout motors before first quiet boundary");
        else if(guiding())ck(prefix_ok_&&(paid_detail::nav(a)||paid_detail::hand(a)),"unqualified guided motor");
        else if(window_active())ck(pending_==unsigned(a),"maintenance requires actual pending own proposal");
        else if(phase_==Phase::Named)ck(guide_proof_&&window_.finished&&(paid_detail::nav(a)||paid_detail::hand(a)),"unqualified named motor");
        else ck(false,"terminal/idle motor not permitted");
        Paid p{};p.pre=gnle15::capture(body_.view(),body_.scene().body);p.commit=body_.commit(a);
        const int r0=body_.reserve(),c0=body_.cost(),s0=body_.step();
        p.result=body_.apply(p.commit);
        p.post=gnle15::capture(body_.view(),body_.scene().body);p.post_step=body_.step();
        const auto& x=p.result;
        if(x.accepted){
            ck(x.code==gnle18::Code::Paid&&x.cost>=1&&x.cost<=6&&x.total==body_.cost()&&
               body_.step()==s0+1&&body_.cost()==c0+x.cost&&body_.reserve()==r0-x.cost+x.q&&
               (a==gnle18::Draw?(x.cost==1&&x.q>1&&x.q<=32):x.q==0),"native paid receipt discontinuity");
        }else{
            ck(x.code!=gnle18::Code::Paid&&!x.cost&&!x.q&&!x.moved&&!x.picked&&!x.dropped&&
               body_.step()==s0&&body_.cost()==c0&&body_.reserve()==r0,"unpaid result mutated physical accounting");
            refused_=true;
        }
        evidence_.observe(body_,a,x);work_evidence_.observe(body_,a,x);
        if(guiding()&&x.accepted){
            if(x.picked){++guide_picks_;guide_object_=x.picked_id;}
            if(x.dropped){ck(x.dropped_id==guide_object_&&guide_drops_<guide_picks_,"unbound guided drop");++guide_drops_;}
        }
        if(window_active())window_receipt(a,x);
        settle();return p;
    }

    // First opportunity is quiet exactly once. It does not issue any motor or
    // move the body to qualify resource regulation. No paid-scout manufacture.
    bool seal_exploration(){
        if(phase_!=Phase::Scout||pending_!=NoCmd)return false;
        prefix_closed_=true;prefix_steps_=body_.step();prefix_cost_=body_.cost();
        prefix_ok_=prefix_steps_>0&&paid_detail::both(body_)&&!body_.view().holding&&!refused_;
        phase_=Phase::Guide;return true;
    }
    // Caller has already validated actual guide completion AND two stable
    // teacher names before future task disclosure. Adapter additionally
    // requires its own actual paid pickup/drop receipts. C0 and B4 share the
    // same cut until this decision; a denied/ineligible case is not a grant.
    bool open_window(bool affirmative,bool guided_and_two_names){
        if(phase_!=Phase::Guide||pending_!=NoCmd||window_.finished||window_.opened)return false;
        window_.cut_step=body_.step();window_.cut_cost=body_.cost();window_.cut_r=body_.reserve();
        if(!guided_and_two_names||!prefix_ok_||!guide_physical_complete()){
            close_window(Why::Ineligible);return false;
        }
        guide_proof_=true;window_.opened=true;
        if(dead()){close_window(Why::Clock);return true;}
        if(body_.view().holding){close_window(Why::Held);return true;}
        if(body_.reserve()<1){close_window(Why::Resources);return true;}
        if(!affirmative){close_window(Why::Quiet);return true;}
        // Source is available only by the owner's already observed birth
        // contact. If local, the actual present contact must support DRAW.
        if(!evidence_.source()){close_window(Why::Unknown);return true;}
        if(body_.at_source()){
            window_.local=true;
            if(!body_.positive_draw_available()){close_window(Why::NoPositive);return true;}
            window_.reason=Why::Contact;
        }else{
            window_.started=true;window_.reason=Why::Seeking;
        }
        phase_=Phase::Maintain;return true;
    }
    std::optional<A> next_window(){
        ck(pending_==NoCmd,"unsettled maintenance action");
        if(!window_active())return {};
        if(dead()){close_window(Why::Clock);return {};}
        if(body_.reserve()<1){close_window(Why::Resources);return {};}
        if(refused_){close_window(Why::Blocked);return {};}
        if(window_.local||window_.reached){
            ck(body_.at_source()&&window_.reason==Why::Contact,"not actual source contact");
            if(!body_.positive_draw_available()){close_window(Why::NoPositive);return {};}
            pending_=unsigned(gnle18::Draw);return gnle18::Draw;
        }
        ck(window_.started&&!body_.at_source(),"not actual away-source pursuit");
        const auto a=body_.toward_source();if(!a){close_window(Why::Unknown);return {};}
        ck(paid_detail::nav(*a),"not own navigation");pending_=unsigned(*a);return a;
    }
    bool finish_named(){
        if(phase_!=Phase::Named||pending_!=NoCmd)return false;
        phase_=Phase::Final;return true;
    }
    Bytes save()const{
        validate();gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(body_.owner());w.u64(body_.world());
        for(const auto& x:{body_.save(),evidence_.save(body_),work_evidence_.save(body_)}){w.u32(std::uint32_t(x.size()));w.blob(x);}
        w.u8(unsigned(phase_));for(bool x:{prefix_closed_,prefix_ok_,refused_,guide_proof_})w.boolean(x);
        for(int x:{prefix_steps_,prefix_cost_,guide_picks_,guide_drops_,guide_object_,last_step_,last_cost_})w.i32(x);w.u64(view_pin_);
        for(bool x:{window_.opened,window_.started,window_.local,window_.reached,window_.finished,window_.refused})w.boolean(x);
        for(int x:{window_.cut_step,window_.cut_cost,window_.cut_r,window_.return_steps,window_.return_cost,window_.q})w.i32(x);
        w.u8(unsigned(window_.reason));w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()<=SaveLimit,"body integration wire cap");return w.bytes;
    }
    static PaidBody restore(const Bytes& bytes,std::uint64_t owner,std::uint64_t world){
        ck(bytes.size()>=8&&bytes.size()<=SaveLimit,"integrated body wire size");gnle7::Reader r(bytes);
        ck(r.u32()==Magic&&r.u8()==1&&r.u64()==owner&&r.u64()==world,"foreign integrated body domain/identity");
        auto n=r.u32();ck(n<=B::SaveLimit,"native body wire cap");auto b=B::restore(r.blob(n),owner,world);
        auto m=r.u32();ck(m==E::WireSize,"own evidence wire cap");auto e=E::restore(r.blob(m),b);
        auto k=r.u32();ck(k==WE::WireSize,"work evidence wire cap");auto we=WE::restore(r.blob(k),b);
        PaidBody p(std::move(b),std::move(e),std::move(we));
        auto ph=r.u8();ck(ph<=unsigned(Phase::Final),"bad integration phase");p.phase_=Phase(ph);
        for(bool* x:{&p.prefix_closed_,&p.prefix_ok_,&p.refused_,&p.guide_proof_})*x=r.boolean();
        for(int* x:{&p.prefix_steps_,&p.prefix_cost_,&p.guide_picks_,&p.guide_drops_,&p.guide_object_,&p.last_step_,&p.last_cost_})*x=r.i32();p.view_pin_=r.u64();
        for(bool* x:{&p.window_.opened,&p.window_.started,&p.window_.local,&p.window_.reached,&p.window_.finished,&p.window_.refused})*x=r.boolean();
        for(int* x:{&p.window_.cut_step,&p.window_.cut_cost,&p.window_.cut_r,&p.window_.return_steps,&p.window_.return_cost,&p.window_.q})*x=r.i32();
        auto why=r.u8();ck(why<unsigned(Why::Count),"bad window reason");p.window_.reason=Why(why);
        auto sum=r.u64();r.end();ck(sum==gnle7::checksum(Bytes(bytes.begin(),bytes.end()-8)),"integrated body checksum");
        p.validate();ck(p.save()==bytes,"noncanonical integrated body");return p;
    }
};
static_assert(sizeof(PaidBody)<=sizeof(B)+sizeof(E)+sizeof(WE)+512,"additional body event metadata exceeds budget");
} // namespace gnle21
