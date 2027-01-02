#pragma once
#include "../b1/history.hpp"
#include <algorithm>
#include <optional>

namespace gnle23b2 {
using gnle23b1::A;using gnle23b1::Paid;using gnle23b1::B;using gnle23b1::Bytes;
using gnle23b1::History;using gnle23b1::Entry;using gnle23b1::EventPhase;
namespace history_detail=gnle23b1::history_detail;
using E=gnle19::Evidence;using WE=gnle20::WorkEvidence;using Window=gnle21::Window;
using Why=gnle21::paid_detail::Why;
enum class Phase:std::uint8_t {Scout,EarlyDecision,EarlyMaintain,EarlySettled,Guide,Teach,LateMaintain,Named,Final};
// Separate research protocol. All actual physical transactions remain the
// original single gnle18::Body commit/apply, identical to GPB1. No old
// decoder or prerequisite is modified.
class PaidBody {
    static constexpr std::uint32_t Magic=0x32423347; // G3B2: isolated no-Draw diagnostic envelope
    static constexpr unsigned NoCmd=255;
    B body_;E evidence_;WE work_evidence_;History history_;
    Phase phase_=Phase::Scout;
    bool prefix_closed_=false,prefix_ok_=false,refused_=false,guide_proof_=false;
    int prefix_steps_=0,prefix_cost_=0,guide_picks_=0,guide_drops_=0,guide_object_=0;
    unsigned consumed_=0,pending_=NoCmd; // 0 none;1 early;2 late. Set before submission.
    Window early_{},late_{};
    bool diagnostic_=false,diagnostic_arrived_=false,diagnostic_aborted_=false;
    using Hd=History;
    static void ck(bool x,const char*s){history_detail::ck(x,s);}
    explicit PaidBody(B b,E e,WE w,History h):body_(std::move(b)),evidence_(std::move(e)),work_evidence_(std::move(w)),history_(std::move(h)){}
    bool dead()const{return body_.done()||body_.view().remaining<=0;}
    bool early_active()const{return phase_==Phase::EarlyMaintain;}
    Window& active(){ck(window_active(),"no active maintenance");return early_active()?early_:late_;}
    const Window& active()const{ck(window_active(),"no active maintenance");return early_active()?early_:late_;}
    void close(Why reason){
        const bool early=early_active();auto& w=active();w.finished=true;w.reason=reason;
        phase_=early?Phase::EarlySettled:Phase::Named;
    }
    bool early_moved()const{
        for(unsigned i=0;i<history_.size();++i){auto e=history_.at(i);if(e.phase==EventPhase::Early&&e.moved)return true;}return false;
    }
    void arrive(){
        auto& w=active();ck(w.started&&w.return_steps>0&&body_.at_source(),"return without actual navigation");
        w.reached=true;
        if(dead())close(Why::Clock);
        else if(body_.reserve()<1)close(Why::Resources);
        else if(body_.view().holding)close(Why::Held);
        else if(!body_.positive_draw_available())close(Why::NoPositive);
        else if(diagnostic_){
            ck(early_active()&&consumed_==1&&early_moved()&&!w.local&&!w.q,"diagnostic lacks actual moved return");
            // The genuine source contact that would allow next DRAW is
            // recorded without issuing it. No clock/resource mutation here.
            diagnostic_arrived_=true;close(Why::Contact);
        }else w.reason=Why::Contact;
    }
    void window_receipt(A a,const gnle18::Result& x){
        auto& w=active();ck(w.opened&&!w.finished&&pending_==unsigned(a),"unrequested maintenance receipt");
        pending_=NoCmd;
        if(!x.accepted){w.refused=true;close(x.code==gnle18::Code::Resource?Why::Resources:x.code==gnle18::Code::Blocked?Why::Blocked:Why::Unknown);return;}
        if(a==gnle18::Draw){
            ck(!diagnostic_&&(w.local||w.reached)&&body_.at_source()&&!w.q&&x.q>1&&x.q<=32&&x.cost==1,"nonlocal, diagnostic, or repeated native draw");
            w.q=x.q;close(Why::Recovered);return;
        }
        ck(w.started&&!w.local&&!w.reached&&history_detail::nav(a),"non-navigation pursuit");
        ++w.return_steps;w.return_cost+=x.cost;
        if(body_.at_source())arrive();
        else if(dead())close(Why::Clock);
        else if(body_.reserve()<1)close(Why::Resources);
    }
    void open(bool early,bool affirmative){
        // Same old conservative cost/time/net certificate. D1 may seek
        // on this certificate; D2 additionally gates at the frozen R<=64
        // cut outside this shared authority. No remote quote or new rule.
        ck(!consumed_&&pending_==NoCmd,"maintenance opportunity already consumed");
        phase_=early?Phase::EarlyMaintain:Phase::LateMaintain;
        auto& w=active();ck(!w.opened&&!w.finished,"duplicate maintenance decision");
        w.opened=true;w.cut_step=body_.step();w.cut_cost=body_.cost();w.cut_r=body_.reserve();
        if(refused_){close(Why::Blocked);return;}
        if(dead()){close(Why::Clock);return;}
        if(body_.view().holding){close(Why::Held);return;}
        if(body_.reserve()<1){close(Why::Resources);return;}
        if(!affirmative){close(Why::Quiet);return;}
        if(!evidence_.source()){close(Why::Unknown);return;}
        const auto z=gnle19::estimate(body_,evidence_);
        if(!z.source||!z.route||z.upper<0||z.steps_hi<0||body_.reserve()<z.upper+1||
           body_.view().remaining<z.steps_hi+1||z.q_lo<=z.upper+1||z.q_lo<=1){
            close(Why::Unknown);return;
        }
        if(body_.at_source()){
            ck(!diagnostic_,"diagnostic may not use zero-travel local draw");
            w.local=true;
            if(!body_.positive_draw_available()){close(Why::NoPositive);return;}
            w.reason=Why::Contact;
        }else{
            if(!body_.toward_source()){close(Why::Unknown);return;}
            w.started=true;w.reason=Why::Seeking;
        }
    }
    struct Ledger{int steps=0,cost=0,q=0,picks=0,drops=0,obj=0,nav_steps=0,nav_cost=0,draws=0;};
    std::array<Ledger,5> phase_ledger()const{
        std::array<Ledger,5> x{};
        for(unsigned i=0;i<history_.size();++i){auto e=history_.at(i);auto& l=x[unsigned(e.phase)];
            ++l.steps;l.cost+=e.fee;l.q+=e.q;
            if(e.picked_id){++l.picks;l.obj=e.picked_id;}
            if(e.dropped_id){ck(l.obj==e.dropped_id,"foreign history drop");++l.drops;}
            if(history_detail::nav(e.action)){++l.nav_steps;l.nav_cost+=e.fee;}
            if(e.action==gnle18::Draw)++l.draws;
        }
        return x;
    }
    static bool blank(const Window&w){
        return !w.opened&&!w.started&&!w.local&&!w.reached&&!w.finished&&!w.refused&&
            !w.cut_step&&!w.cut_cost&&!w.cut_r&&!w.return_steps&&!w.return_cost&&!w.q&&w.reason==Why::None;
    }
    void validate_window(const Window&w,const Ledger&l,int cut_step,int cut_cost,int prior_q,bool is_active,bool submitted)const{
        if(!w.opened){ck(blank(w)&&!l.steps&&!submitted,"unopened maintenance mutated");return;}
        ck(w.cut_step==cut_step&&w.cut_cost==cut_cost&&w.cut_r==128-cut_cost+prior_q&&
           w.return_steps==l.nav_steps&&w.return_cost==l.nav_cost&&w.q==l.q&&l.draws==int(w.q!=0)&&
           w.paid_steps()==l.steps&&w.paid_cost()==l.cost&&(!w.started||!w.local)&&
           (!w.return_steps||w.started)&&(!w.reached||(w.started&&w.return_steps>0))&&
           (!w.q||((w.local||w.reached)&&w.q>1&&w.q<=32&&w.finished&&w.reason==Why::Recovered))&&
           (!w.refused||refused_)&&submitted==bool(l.steps||w.refused)&&
           (is_active?!w.finished:w.finished)&&w.reason!=Why::None,"typed history contradicts maintenance decision");
        if(is_active)ck((w.local||w.reached)?(body_.at_source()&&w.reason==Why::Contact):
                         (w.started&&!body_.at_source()&&w.reason==Why::Seeking),"invalid in-flight maintenance state");
    }
    void validate()const{
        history_.match(body_);evidence_.match(body_);work_evidence_.match(body_);
        const auto l=phase_ledger();const auto& s=l[0];const auto& e=l[1];const auto& g=l[2];const auto& t=l[3];const auto& n=l[4];
        ck(pending_==NoCmd&&consumed_<=2&&prefix_closed_==(phase_!=Phase::Scout)&&
           (!prefix_closed_?(!prefix_steps_&&!prefix_cost_&&!prefix_ok_):
            (prefix_steps_==s.steps&&prefix_cost_==s.cost&&(!prefix_ok_||prefix_steps_>0)))&&
           guide_picks_==g.picks&&guide_drops_==g.drops&&guide_object_==g.obj&&
           guide_picks_<=1&&guide_drops_<=guide_picks_&&
           (!guide_proof_||(prefix_ok_&&guide_picks_==1&&guide_drops_==1))&&
           (!body_.guard_for_recorder()||refused_)&&body_.reserve()==128-body_.cost()+early_.q+late_.q&&
           early_.q+late_.q<=32,"invalid integrated typed history/owner budget");
        validate_window(early_,e,s.steps,s.cost,0,phase_==Phase::EarlyMaintain,consumed_==1);
        validate_window(late_,t,s.steps+e.steps+g.steps,s.cost+e.cost+g.cost,e.q,phase_==Phase::LateMaintain,consumed_==2);
        ck(!(consumed_==1&&late_.opened)&&(!late_.opened||guide_proof_)&&
           (!g.steps||(early_.finished&&prefix_ok_))&&(!n.steps||(guide_proof_&&(early_.finished&&(consumed_==1||late_.finished))))&&
           (!refused_||phase_!=Phase::Scout||!prefix_closed_),"invalid one-opportunity history ordering");
        if(diagnostic_){
            ck(prefix_ok_&&early_.opened&&!early_.local&&!early_.q&&!late_.opened&&consumed_!=2&&
               !guide_proof_&&!n.steps&&phase_!=Phase::Scout&&phase_!=Phase::EarlyDecision&&
               phase_!=Phase::Teach&&phase_!=Phase::LateMaintain&&phase_!=Phase::Named,
               "diagnostic escaped return-only authority");
            if(diagnostic_arrived_)ck(consumed_==1&&early_moved()&&early_.started&&early_.reached&&early_.finished&&
                early_.reason==Why::Contact&&!early_.refused, "diagnostic arrival not backed by actual paid return");
            else ck(!g.steps&&phase_!=Phase::Guide&&early_.reason!=Why::Contact,"diagnostic guide before real arrival");
            if(diagnostic_aborted_)ck(phase_==Phase::Final,"aborted diagnostic reactivated");
            if(phase_==Phase::EarlySettled&&diagnostic_arrived_)ck(body_.at_source()&&!body_.view().holding, "diagnostic close not at actual source");
        }else ck(!diagnostic_arrived_&&!diagnostic_aborted_&&
            !(early_.finished&&early_.reason==Why::Contact)&&!(late_.finished&&late_.reason==Why::Contact),
            "regular branch skipped physical Draw");
        switch(phase_){
        case Phase::Scout:ck(!early_.opened&&!g.steps&&!late_.opened&&!n.steps&&!guide_proof_,"scout granted future work");break;
        case Phase::EarlyDecision:ck(prefix_ok_&&!early_.opened&&!g.steps&&!late_.opened&&!n.steps&&!guide_proof_&&!refused_,"unsettled early decision");break;
        case Phase::EarlyMaintain:ck(prefix_ok_&&early_.opened&&!g.steps&&!late_.opened&&!n.steps&&!guide_proof_&&!refused_,"unsettled early maintenance");break;
        case Phase::EarlySettled:ck(prefix_ok_&&early_.finished&&!g.steps&&!late_.opened&&!n.steps&&!guide_proof_,"unsettled early result");break;
        case Phase::Guide:ck(prefix_ok_&&early_.finished&&!late_.opened&&!n.steps&&!guide_proof_,"invalid guide phase");break;
        case Phase::Teach:ck(prefix_ok_&&early_.finished&&guide_picks_==1&&guide_drops_==1&&!late_.opened&&!n.steps&&!guide_proof_&&!refused_,"invalid teach phase");break;
        case Phase::LateMaintain:ck(guide_proof_&&early_.finished&&late_.opened&&!n.steps&&!refused_,"bad late window phase");break;
        case Phase::Named:ck(guide_proof_&&early_.finished&&(consumed_==1||late_.finished),"bad named phase");break;
        case Phase::Final:break; // actual refusal/unsupported/clock stop, or explicit ended slot
        }
    }
    static void wire_window(gnle7::Writer&w,const Window&x){
        for(bool b:{x.opened,x.started,x.local,x.reached,x.finished,x.refused})w.boolean(b);
        for(int i:{x.cut_step,x.cut_cost,x.cut_r,x.return_steps,x.return_cost,x.q})w.i32(i);
        w.u8(unsigned(x.reason));
    }
    static Window read_window(gnle7::Reader&r){
        Window x;for(bool*b:{&x.opened,&x.started,&x.local,&x.reached,&x.finished,&x.refused})*b=r.boolean();
        for(int*i:{&x.cut_step,&x.cut_cost,&x.cut_r,&x.return_steps,&x.return_cost,&x.q})*i=r.i32();
        const auto t=r.u8();ck(t<unsigned(Why::Count),"bad window reason");x.reason=Why(t);return x;
    }
public:
    static constexpr std::size_t SaveLimit=16384,ActorBudget=B::ActorBudget+sizeof(E)+sizeof(WE)+4096;
    static PaidBody birth(std::uint64_t seed,int ref,bool swap,gnle3::Law law,std::uint64_t owner,std::uint64_t world){
        auto b=B::birth(seed,ref,swap,law,owner,world);auto e=E::birth(b);auto w=WE::birth(b);
        PaidBody p(std::move(b),std::move(e),std::move(w),History(owner,world));p.validate();return p;
    }
    const B& body()const{return body_;}const E& evidence()const{return evidence_;}const WE& work_evidence()const{return work_evidence_;}
    const History& history()const{return history_;}
    std::size_t history_manager_bytes()const{return sizeof(PaidBody)-sizeof(B)-sizeof(E)-sizeof(WE);}
    bool scouting()const{return phase_==Phase::Scout;}bool guiding()const{return phase_==Phase::Guide;}bool teaching()const{return phase_==Phase::Teach;}
    bool early_deciding()const{return phase_==Phase::EarlyDecision;}bool early_finished()const{return early_.finished;}
    bool prefix_closed()const{return prefix_closed_;}bool prefix_ok()const{return prefix_ok_;}int prefix_steps()const{return prefix_steps_;}int prefix_cost()const{return prefix_cost_;}
    bool blocked()const{return refused_;}
    bool guide_physical_complete()const{return guide_picks_==1&&guide_drops_==1&&!body_.view().holding&&!refused_;}
    bool diagnostic()const{return diagnostic_;}
    bool diagnostic_arrived()const{return diagnostic_arrived_;}
    bool diagnostic_aborted()const{return diagnostic_aborted_;}
    const char* diagnostic_status()const{return !diagnostic_?"NORMAL":diagnostic_aborted_?"RETURN_ONLY_ABORTED":diagnostic_arrived_?"RETURN_ONLY_ARRIVED":"RETURN_ONLY_PENDING";}
    bool opportunity_used()const{return consumed_!=0;}bool early_submitted()const{return consumed_==1;}bool late_submitted()const{return consumed_==2;}
    bool window_active()const{return phase_==Phase::EarlyMaintain||phase_==Phase::LateMaintain;}
    const Window& early_window()const{return early_;}const Window& late_window()const{return late_;}
    const Window& window()const{return consumed_==1||(!late_.opened&&phase_!=Phase::LateMaintain)?early_:late_;}
    bool window_finished()const{return (consumed_==1&&early_.finished)||late_.finished;}
    bool named_work_ready()const{return !diagnostic_&&phase_==Phase::Named&&guide_proof_&&window_finished()&&!refused_&&!dead()&&!body_.view().holding&&body_.reserve()>0;}
    bool final()const{return phase_==Phase::Final;}
    const char* phase_name()const{
        switch(phase_){
        case Phase::Scout:return "SCOUT";case Phase::EarlyDecision:return "EARLY_DECISION";case Phase::EarlyMaintain:return "EARLY_MAINTENANCE";
        case Phase::EarlySettled:return "EARLY_SETTLED";case Phase::Guide:return "GUIDE";case Phase::Teach:return "TEACH";
        case Phase::LateMaintain:return "LATE_MAINTENANCE";case Phase::Named:return "NAMED";case Phase::Final:return "FINAL";
        }
        return "INVALID";
    }
    Paid apply(A a){
        ck(!refused_&&!dead(),"motor unavailable after trusted refusal/lifetime");EventPhase ph;
        if(scouting()){ck(history_detail::nav(a),"not scout");ph=EventPhase::Scout;}
        else if(guiding()){ck(prefix_ok_&&(history_detail::nav(a)||history_detail::hand(a)),"not guide");ph=EventPhase::Guide;}
        else if(window_active()){
            ck(pending_==unsigned(a)&&(!diagnostic_||(early_active()&&history_detail::nav(a))),"maintenance requires actual permitted pending own proposal");
            unsigned kind=early_active()?1:2;ck(!consumed_||consumed_==kind,"second maintenance opportunity");
            consumed_=kind;ph=kind==1?EventPhase::Early:EventPhase::Late;
        }else if(phase_==Phase::Named){ck(!diagnostic_&&guide_proof_&&window_finished()&&(history_detail::nav(a)||history_detail::hand(a)),"not named");ph=EventPhase::Named;}
        else throw std::invalid_argument("motor not permitted at idle cut");
        Paid p{};p.pre=gnle15::capture(body_.view(),body_.scene().body);const auto h=body_.view().dir;p.commit=body_.commit(a);
        const int r0=body_.reserve(),c0=body_.cost(),s0=body_.step();
        p.result=body_.apply(p.commit); // unchanged original authoritative paid transaction
        p.post=gnle15::capture(body_.view(),body_.scene().body);p.post_step=body_.step();
        const auto& x=p.result;
        if(x.accepted){
            ck(x.code==gnle18::Code::Paid&&x.cost>=1&&x.cost<=6&&x.total==body_.cost()&&
               body_.step()==s0+1&&body_.cost()==c0+x.cost&&body_.reserve()==r0-x.cost+x.q&&
               (a==gnle18::Draw?(x.cost==1&&x.q>1&&x.q<=32):x.q==0),"native paid receipt discontinuity");
            history_.append(p,body_,ph,h);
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
        return p;
    }
    bool seal_exploration(){
        if(!scouting()||pending_!=NoCmd)return false;
        prefix_closed_=true;prefix_steps_=body_.step();prefix_cost_=body_.cost();
        prefix_ok_=prefix_steps_>0&&gnle21::paid_detail::both(body_)&&!body_.view().holding&&!refused_&&!dead();
        phase_=prefix_ok_?Phase::EarlyDecision:Phase::Final;return true;
    }
    bool open_early(bool affirmative){
        if(!early_deciding()||!prefix_ok_||early_.opened||consumed_||pending_!=NoCmd)return false;
        open(true,affirmative);return true;
    }
    bool open_early_diagnostic(){
        // Evaluator may invoke only for a previously observed legitimate
        // nonlocal return witness, from the same common cut. It verifies
        // each actual next_window proposal/receipt against that witness.
        if(!early_deciding()||!prefix_ok_||early_.opened||consumed_||pending_!=NoCmd||
           body_.at_source()||diagnostic_)return false;
        diagnostic_=true;open(true,true);return true;
    }
    bool stop_diagnostic(){
        // A mismatched witnessed proposal can be cancelled BEFORE submission;
        // neither the proposal nor the stop becomes a paid event. All already
        // accepted actions and refusals stay in the canonical actual history.
        if(!diagnostic_||(phase_!=Phase::EarlyMaintain&&phase_!=Phase::EarlySettled))return false;
        if(pending_!=NoCmd){ck(history_detail::nav(A(pending_)),"cannot cancel non-nav diagnostic");pending_=NoCmd;}
        if(window_active())close(Why::Unknown);
        diagnostic_aborted_=true;phase_=Phase::Final;return true;
    }
    bool finish_early(){
        if(phase_!=Phase::EarlySettled||!early_.finished||pending_!=NoCmd)return false;
        phase_=refused_||dead()||body_.reserve()<1||body_.view().holding||
            (diagnostic_&&(!diagnostic_arrived_||diagnostic_aborted_))?Phase::Final:Phase::Guide;return true;
    }
    bool seal_guide(){
        if(!guiding()||!guide_physical_complete()||pending_!=NoCmd)return false;
        phase_=diagnostic_?Phase::Final:Phase::Teach;return true;
    }
    bool open_window(bool affirmative,bool guided_and_two_names){
        // This is the old late opportunity prerequisite, NEVER weakened.
        if(diagnostic_||!teaching()||pending_!=NoCmd||late_.opened||guide_proof_||!guided_and_two_names||
           !prefix_ok_||!guide_physical_complete())return false;
        guide_proof_=true;
        if(consumed_==1){ck(early_.finished,"unsettled consumed early");phase_=Phase::Named;return true;}
        ck(!consumed_,"duplicate late grant");open(false,affirmative);return true;
    }
    std::optional<A> next_window(){
        ck(pending_==NoCmd,"unsettled maintenance action");if(!window_active())return {};
        if(dead()){close(Why::Clock);return {};}
        if(body_.reserve()<1){close(Why::Resources);return {};}
        if(refused_){close(Why::Blocked);return {};}
        const auto& w=active();
        if(w.local||w.reached){
            ck(!diagnostic_&&body_.at_source()&&w.reason==Why::Contact,"not actual source contact");
            if(!body_.positive_draw_available()){close(Why::NoPositive);return {};}
            pending_=unsigned(gnle18::Draw);return gnle18::Draw;
        }
        ck(w.started&&!body_.at_source(),"not actual away-source pursuit");
        const auto a=body_.toward_source();if(!a){close(Why::Unknown);return {};}
        ck(history_detail::nav(*a),"not own navigation");pending_=unsigned(*a);return a;
    }
    bool finish_named(){if(phase_!=Phase::Named||pending_!=NoCmd)return false;phase_=Phase::Final;return true;}
    bool finish_failed(){
        if(pending_!=NoCmd||window_active()||phase_==Phase::Scout)return false;
        phase_=Phase::Final;return true;
    }
    Bytes save()const{
        validate();gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(body_.owner());w.u64(body_.world());
        for(auto x:{body_.save(),evidence_.save(body_),work_evidence_.save(body_),history_.save()}){w.u32(std::uint32_t(x.size()));w.blob(x);}
        w.u8(unsigned(phase_));for(bool x:{prefix_closed_,prefix_ok_,refused_,guide_proof_})w.boolean(x);
        for(int x:{prefix_steps_,prefix_cost_,guide_picks_,guide_drops_,guide_object_})w.i32(x);
        w.u8(consumed_);w.boolean(diagnostic_);w.boolean(diagnostic_arrived_);w.boolean(diagnostic_aborted_);wire_window(w,early_);wire_window(w,late_);
        w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()<=SaveLimit,"new integrated body wire cap");return w.bytes;
    }
    static PaidBody restore(const Bytes& bytes,std::uint64_t owner,std::uint64_t world,bool expected_diagnostic=false){
        ck(bytes.size()>=8&&bytes.size()<=SaveLimit,"integrated B2 body size");gnle7::Reader r(bytes);
        ck(r.u32()==Magic&&r.u8()==1&&r.u64()==owner&&r.u64()==world,"foreign B2 body identity");
        auto n=r.u32();ck(n<=B::SaveLimit,"native body wire cap");auto b=B::restore(r.blob(n),owner,world);
        auto m=r.u32();ck(m==E::WireSize,"own evidence wire cap");auto e=E::restore(r.blob(m),b);
        auto k=r.u32();ck(k==WE::WireSize,"work evidence wire cap");auto we=WE::restore(r.blob(k),b);
        auto j=r.u32();ck(j<=History::WireLimit,"typed history wire cap");auto h=History::restore(r.blob(j),b);
        PaidBody p(std::move(b),std::move(e),std::move(we),std::move(h));
        auto ph=r.u8();ck(ph<=unsigned(Phase::Final),"bad B1 integration phase");p.phase_=Phase(ph);
        for(bool*x:{&p.prefix_closed_,&p.prefix_ok_,&p.refused_,&p.guide_proof_})*x=r.boolean();
        for(int*x:{&p.prefix_steps_,&p.prefix_cost_,&p.guide_picks_,&p.guide_drops_,&p.guide_object_})*x=r.i32();
        p.consumed_=r.u8();p.diagnostic_=r.boolean();p.diagnostic_arrived_=r.boolean();p.diagnostic_aborted_=r.boolean();
        ck(p.diagnostic_==expected_diagnostic,"wrong regular/diagnostic checkpoint authority");p.early_=read_window(r);p.late_=read_window(r);
        ck(r.u64()==gnle7::checksum(Bytes(bytes.begin(),bytes.end()-8)),"B2 integration checksum");r.end();
        p.validate();ck(p.save()==bytes,"noncanonical B2 body");return p;
    }
};
static_assert(sizeof(PaidBody)<=sizeof(B)+sizeof(E)+sizeof(WE)+4096,"B1 typed history plus phase manager exceeds 4KiB");
} // namespace gnle23b2
