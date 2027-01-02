#pragma once
#include "history.hpp"
#include <algorithm>
#include <optional>

namespace gnle25b {
using E=gnle19::Evidence;using WE=gnle20::WorkEvidence;using Window=gnle21::Window;
using Why=gnle21::paid_detail::Why;
enum class Phase:std::uint8_t {Scout,EarlyDecision,EarlyMaintain,EarlySettled,Guide,Teach,LateMaintain,Ready,Active,Satisfied,Quiescent,Stranded,Exhausted,Stopped,DemandDecision,DemandMaintain};
struct Job{
    unsigned id=0,mask=0;
    bool granted=false,ended=false,satisfied=false,refused=false;
    std::array<gnle8::Point,2> destinations{},start_positions{},end_positions{};
    int start_step=0,start_cost=0,start_r=0,end_step=0,end_cost=0,end_r=0,end_hand=0;
};
// Separate research protocol. All actual physical transactions remain the
// original single gnle18::Body commit/apply, identical to GPB1. No old
// decoder or prerequisite is modified.
class PaidBody {
    static constexpr std::uint32_t Magic=0x32423547; // G5B2, continuing demand only; old G5B1 decoder untouched
    static constexpr unsigned NoCmd=255;
    B body_;E evidence_;WE work_evidence_;History history_;
    Phase phase_=Phase::Scout;
    bool prefix_closed_=false,prefix_ok_=false,refused_=false,guide_proof_=false;
    int prefix_steps_=0,prefix_cost_=0,guide_picks_=0,guide_drops_=0,guide_object_=0;
    unsigned consumed_=0,pending_=NoCmd; // 0 none;1 early (forbidden);2 late;3 demand. Set before submission, never cleared.
    Window early_{},late_{};
    std::array<Job,2> jobs_{};
    unsigned jobs_used_=0;
    Window demand_{}; // original closed late window is never reset
    bool diagnostic_=false,diagnostic_closed_=false,diagnostic_abort_=false;
    int demand_upper_=0,demand_steps_hi_=0,demand_q_lo_=0; // actual pre-motor positive certificate only
    // This is an ephemeral restore cut, NOT a serialized lease or proof of
    // process exit. The evaluator additionally verifies old PID reaped.
    bool fresh_quiescent_=false;
    using Hd=History;
    static void ck(bool x,const char*s){history_detail::ck(x,s);}
    explicit PaidBody(B b,E e,WE w,History h):body_(std::move(b)),evidence_(std::move(e)),work_evidence_(std::move(w)),history_(std::move(h)){}
    bool dead()const{return body_.done()||body_.view().remaining<=0;}
    bool early_active()const{return phase_==Phase::EarlyMaintain;}
    Phase stop_phase()const{
        if(dead())return Phase::Exhausted;
        if(refused_||body_.reserve()<1||body_.view().holding)return Phase::Stranded;
        return Phase::Stopped;
    }
    bool viable()const{return !refused_&&!dead()&&body_.reserve()>0&&!body_.view().holding;}
    static bool same(gnle8::Point a,gnle8::Point b){return a.x==b.x&&a.y==b.y;}
    static bool equal(const std::array<gnle8::Point,2>&a,const std::array<gnle8::Point,2>&b){return same(a[0],b[0])&&same(a[1],b[1]);}
    bool ordinary(gnle8::Point p)const{
        int i=gnle19::policy_detail::index(p.x,p.y);return i>=0&&evidence_.cell(i)>=2&&!work_evidence_.station_id(i);
    }
    std::array<gnle8::Point,2> positions()const{
        auto s=body_.scene();std::array<gnle8::Point,2> v{};
        for(int k=0;k<2;++k){if(body_.view().holding==k+1)continue;ck(s.object_seen[k],"actual object location unavailable");v[k]=s.object[k];}
        return v;
    }
    bool task_actual(const Job& j,const std::array<gnle8::Point,2>&v,int hand)const{
        if(hand)return false;
        for(unsigned i=0;i<2;++i)if((j.mask&(1u<<i))&&!same(j.destinations[i],v[i]))return false;
        return true;
    }
    Window& active(){ck(window_active(),"no active maintenance");return early_active()?early_:demand_maintaining()?demand_:late_;}
    const Window& active()const{ck(window_active(),"no active maintenance");return early_active()?early_:demand_maintaining()?demand_:late_;}
    void close(Why reason){
        const bool early=early_active(),demand=demand_maintaining();auto& w=active();w.finished=true;w.reason=reason;
        if(demand&&diagnostic_&&!diagnostic_closed_)diagnostic_abort_=true;
        phase_=early?Phase::EarlySettled:demand?Phase::Active:viable()?Phase::Ready:stop_phase();
    }
    void arrive(){
        auto& w=active();ck(w.started&&w.return_steps>0&&body_.at_source(),"return without actual navigation");
        w.reached=true;
        // Hold the diagnostic at true source contact, before any Draw or free tick.
        if(demand_maintaining()&&diagnostic_){w.reason=Why::Contact;return;}
        if(dead())close(Why::Clock);
        else if(body_.reserve()<1)close(Why::Resources);
        else if(body_.view().holding)close(Why::Held);
        else if(!body_.positive_draw_available())close(Why::NoPositive);
        else w.reason=Why::Contact;
    }
    void window_receipt(A a,const gnle18::Result& x){
        auto& w=active();ck(w.opened&&!w.finished&&pending_==unsigned(a),"unrequested maintenance receipt");
        pending_=NoCmd;
        if(!x.accepted){w.refused=true;close(x.code==gnle18::Code::Resource?Why::Resources:x.code==gnle18::Code::Blocked?Why::Blocked:Why::Unknown);return;}
        if(a==gnle18::Draw){
            ck(!diagnostic_&&(w.local||w.reached)&&body_.at_source()&&!w.q&&x.q>1&&x.q<=32&&x.cost==1,"nonlocal or repeated native draw");
            w.q=x.q;close(Why::Recovered);return;
        }
        ck(w.started&&!w.local&&!w.reached&&history_detail::nav(a),"non-navigation pursuit");
        ++w.return_steps;w.return_cost+=x.cost;
        if(body_.at_source())arrive();
        else if(dead())close(Why::Clock);
        else if(body_.reserve()<1)close(Why::Resources);
    }
    void open(bool early,bool affirmative){
        // Engineering-only eligibility: old conservative cost/time/net
        // certificate with no added low-reserve threshold. No remote quote.
        ck(!consumed_&&pending_==NoCmd&&(!early||!affirmative),"maintenance opportunity already consumed or early not authorized");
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
            w.local=true;
            if(!body_.positive_draw_available()){close(Why::NoPositive);return;}
            w.reason=Why::Contact;
        }else{
            if(!body_.toward_source()){close(Why::Unknown);return;}
            w.started=true;w.reason=Why::Seeking;
        }
    }
    struct Ledger{int steps=0,cost=0,q=0,picks=0,drops=0,obj=0,nav_steps=0,nav_cost=0,draws=0;};
    std::array<Ledger,7> phase_ledger()const{
        std::array<Ledger,7> x{};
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
    void validate_jobs(int base_step,int base_cost)const{
        ck(jobs_used_<=2,"more than two actual continuing demands");
        int step=base_step,cost=base_cost;
        std::array<gnle8::Point,2> prior{};int prior_hand=0;
        for(unsigned k=0;k<2;++k){
            const Job&j=jobs_[k];
            if(k>=jobs_used_){
                ck(!j.id&&!j.mask&&!j.granted&&!j.ended&&!j.satisfied&&!j.refused&&
                   !j.start_step&&!j.start_cost&&!j.start_r&&!j.end_step&&!j.end_cost&&!j.end_r&&!j.end_hand&&
                   equal(j.destinations,{})&&equal(j.start_positions,{})&&equal(j.end_positions,{}),"ungranted task mutation");
                continue;
            }
            ck(j.granted&&j.id==k+1&&j.mask==(k?3u:(1u<<unsigned(2-guide_object_)))&&
               j.start_step==step&&j.start_cost==cost&&j.start_r==128-cost+late_.q&&
               j.start_r>0&&j.start_step<128&&!same(j.start_positions[0],j.start_positions[1]),"actual job grant/boundary");
            for(unsigned t=0;t<2;++t)ck(ordinary(j.start_positions[t])&&
                ((j.mask&(1u<<t))?ordinary(j.destinations[t]):same(j.destinations[t],{})),"invalid known job demand/site");
            if(k){
                ck(jobs_[0].ended&&jobs_[0].satisfied&&!jobs_[0].refused&&!prior_hand&&
                   equal(j.start_positions,prior)&&!same(j.destinations[0],j.destinations[1]),"second grant without genuine completed first");
            }else ck(!task_actual(j,j.start_positions,0),"first actual task was already satisfied");
            int end=j.ended?j.end_step:body_.step();
            ck(end>=step&&end<=body_.step()&&(!j.ended?k+1==jobs_used_&&(phase_==Phase::Active||demand_deciding()||demand_maintaining()):true),"invalid active job boundary");
            int held=0,picks=0,drops=0;auto pos=j.start_positions;
            for(int i=step;i<end;++i){
                const auto e=history_.at(unsigned(i));
                ck(e.step==i+1&&e.pre.hand==held,"non-job absolute history event");
                if(k&&e.phase==EventPhase::Demand){
                    ck(i<j.start_step+demand_.paid_steps()&&!held&&!e.post.hand&&!e.picked_id&&!e.dropped_id,
                       "demand maintenance is not joint work");
                    cost+=e.fee;continue;
                }
                ck(e.phase==(k?EventPhase::Joint:EventPhase::Named)&&
                   (!k||(demand_.opened&&demand_.finished&&i>=j.start_step+demand_.paid_steps())),
                   "non-job actual history event");
                if(e.picked_id){
                    unsigned t=unsigned(e.picked_id-1);
                    ck(!held&&t<2&&(k||bool(j.mask&(1u<<t)))&&same(pos[t],{e.pre.x,e.pre.y}),"actual job picked wrong object/contact");
                    held=e.picked_id;++picks;
                }
                if(e.dropped_id){
                    unsigned t=unsigned(e.dropped_id-1);
                    ck(held==e.dropped_id&&t<2,"actual job dropped wrong object");
                    pos[t]={e.post.x,e.post.y};held=0;++drops;
                }
                ck(e.post.hand==held,"actual job hold chain");cost+=e.fee;
            }
            if(held)pos[unsigned(held-1)]={};
            bool achieved=task_actual(j,pos,held);
            if(!k&&achieved)ck(picks==1&&drops==1&&end>step,"first job success needs true paid delivery");
            if(j.ended){
                ck(j.end_cost==cost&&j.end_r==128-cost+late_.q+(k?demand_.q:0)&&j.end_hand==held&&
                   equal(j.end_positions,pos)&&j.satisfied==achieved&&(!j.refused||!j.satisfied),"actual job result differs from typed receipt history");
            }else ck(!j.satisfied&&!j.refused&&!j.end_step&&!j.end_cost&&!j.end_r&&!j.end_hand&&equal(j.end_positions,{}),"active task has invented settlement");
            prior=pos;prior_hand=held;step=end;
        }
        ck(step==body_.step()&&cost==body_.cost(),"unowned paid work outside actual grant");
        if(jobs_used_){
            const auto&j=jobs_[jobs_used_-1];
            ck(equal(positions(),prior)&&body_.view().holding==prior_hand&&
               (!j.ended||j.refused==refused_),"current native scene/refusal contradicts latest job");
        }
        if(phase_==Phase::Active||demand_deciding()||demand_maintaining())ck(jobs_used_&&!jobs_[jobs_used_-1].ended,"active without actual grant");
        if(phase_==Phase::Satisfied||phase_==Phase::Quiescent)ck(jobs_used_&&jobs_[jobs_used_-1].ended&&jobs_[jobs_used_-1].satisfied,"quiescence without actual satisfied work");
        if(phase_==Phase::Quiescent)ck(viable(),"nonviable body marked continuing quiescent");
        if(phase_==Phase::Ready)ck(!jobs_used_&&guide_proof_&&viable(),"ready after consumed grant or stop");
        if(phase_==Phase::Exhausted)ck(dead(),"exhausted without native terminal clock");
        if(phase_==Phase::Stranded)ck(!dead()&&(refused_||body_.reserve()<1||body_.view().holding),"stranded without real refusal/resource/held stop");
        if(phase_==Phase::Stopped)ck(!dead()&&!refused_&&body_.reserve()>0&&!body_.view().holding,"other stop hides physical inability");
    }
    void validate()const{
        history_.match(body_);evidence_.match(body_);work_evidence_.match(body_);
        const auto l=phase_ledger();const auto& s=l[0];const auto& e=l[1];const auto& g=l[2];const auto& t=l[3];const auto& n=l[4];const auto& d=l[5];const auto& j=l[6];
        ck(pending_==NoCmd&&consumed_<=3&&prefix_closed_==(phase_!=Phase::Scout)&&
           (!prefix_closed_?(!prefix_steps_&&!prefix_cost_&&!prefix_ok_):
            (prefix_steps_==s.steps&&prefix_cost_==s.cost&&(!prefix_ok_||prefix_steps_>0)))&&
           guide_picks_==g.picks&&guide_drops_==g.drops&&guide_object_==g.obj&&
           guide_picks_<=1&&guide_drops_<=guide_picks_&&
           (!guide_proof_||(prefix_ok_&&guide_picks_==1&&guide_drops_==1))&&
           (!body_.guard_for_recorder()||refused_)&&body_.reserve()==128-body_.cost()+early_.q+late_.q+demand_.q&&
           early_.q+late_.q+demand_.q<=32,"invalid integrated typed history/owner budget");
        validate_window(early_,e,s.steps,s.cost,0,phase_==Phase::EarlyMaintain,consumed_==1);
        validate_window(late_,t,s.steps+e.steps+g.steps,s.cost+e.cost+g.cost,e.q,phase_==Phase::LateMaintain,consumed_==2);
        ck(consumed_!=1,"no early maintenance authorized");
        validate_window(demand_,d,s.steps+e.steps+g.steps+t.steps+n.steps,s.cost+e.cost+g.cost+t.cost+n.cost,
                        e.q+t.q,demand_maintaining(),consumed_==3);
        ck((jobs_used_==2?jobs_[0].ended&&jobs_[0].satisfied:!demand_.opened&&!j.steps)&&
           (!demand_.opened||jobs_used_==2)&&
           (!j.steps||(demand_.opened&&demand_.finished&&!diagnostic_abort_))&&
           (!demand_.opened||(!demand_deciding()&&(!demand_.started&&!demand_.local||
             (late_.finished&&late_.reason==Why::Quiet&&!late_.paid_steps()&&!late_.refused&&consumed_!=2&&
              demand_.cut_r>0&&demand_.cut_r<=64&&!task_actual(jobs_[1],jobs_[1].start_positions,0)))))&&
           (!demand_.opened||demand_.cut_step==jobs_[1].start_step)&&
           ((demand_.started||demand_.local)?
             (demand_upper_>=0&&demand_steps_hi_>=0&&demand_q_lo_<=32&&demand_q_lo_>demand_upper_+1&&
              demand_q_lo_>1&&demand_.cut_r>=demand_upper_+1&&128-demand_.cut_step>=demand_steps_hi_+1):
             (!demand_upper_&&!demand_steps_hi_&&!demand_q_lo_))&&
           (!diagnostic_||(demand_.opened&&demand_.started&&!demand_.local&&!demand_.q&&consumed_!=2))&&
           (!diagnostic_closed_||(diagnostic_&&demand_.finished&&demand_.reached&&demand_.return_steps>0&&
             consumed_==3&&demand_.reason==Why::Quiet))&&
           (!diagnostic_abort_||(diagnostic_&&demand_.finished&&!diagnostic_closed_&&!j.steps))&&
           (!diagnostic_||!j.steps||diagnostic_closed_)&&
           (!diagnostic_||!demand_.finished||diagnostic_closed_||diagnostic_abort_||
             demand_.refused||demand_.reason==Why::Clock||demand_.reason==Why::Resources||demand_.reason==Why::Unknown),
           "invalid continuing-demand authority or diagnostic lifecycle");
        if(demand_.reached){
            bool moved=false;for(int i=demand_.cut_step;i<demand_.cut_step+demand_.return_steps;++i){
                const auto x=history_.at(unsigned(i));moved=moved||x.moved;
                if(i+1==demand_.cut_step+demand_.return_steps){const auto p=history_detail::pose(x.post,x.post_dir);
                   ck(p.x==0&&p.y==0,"demand return did not reach own source");}
            }
            ck(moved,"nonlocal demand return without actual movement");
        }
        ck(!early_.return_steps&&!early_.q&&!early_.refused&&phase_!=Phase::EarlyMaintain,"early activity outside scope");
        if(!guide_proof_)ck(!jobs_used_&&!n.steps&&!d.steps&&!j.steps,"job without actual taught guide");
        validate_jobs(s.steps+e.steps+g.steps+t.steps,s.cost+e.cost+g.cost+t.cost);
        ck(!(consumed_==1&&late_.opened)&&(!late_.opened||guide_proof_)&&
           (!g.steps||(early_.finished&&prefix_ok_))&&(!n.steps||(guide_proof_&&(early_.finished&&(consumed_==1||late_.finished))))&&
           (!refused_||phase_!=Phase::Scout||!prefix_closed_),"invalid one-opportunity history ordering");
        switch(phase_){
        case Phase::Scout:ck(!early_.opened&&!g.steps&&!late_.opened&&!n.steps&&!guide_proof_,"scout granted future work");break;
        case Phase::EarlyDecision:ck(prefix_ok_&&!early_.opened&&!g.steps&&!late_.opened&&!n.steps&&!guide_proof_&&!refused_,"unsettled early decision");break;
        case Phase::EarlyMaintain:ck(prefix_ok_&&early_.opened&&!g.steps&&!late_.opened&&!n.steps&&!guide_proof_&&!refused_,"unsettled early maintenance");break;
        case Phase::EarlySettled:ck(prefix_ok_&&early_.finished&&!g.steps&&!late_.opened&&!n.steps&&!guide_proof_,"unsettled early result");break;
        case Phase::Guide:ck(prefix_ok_&&early_.finished&&!late_.opened&&!n.steps&&!guide_proof_,"invalid guide phase");break;
        case Phase::Teach:ck(prefix_ok_&&early_.finished&&guide_picks_==1&&guide_drops_==1&&!late_.opened&&!n.steps&&!guide_proof_&&!refused_,"invalid teach phase");break;
        case Phase::LateMaintain:ck(guide_proof_&&early_.finished&&late_.opened&&!n.steps&&!refused_,"bad late window phase");break;
        case Phase::Ready:case Phase::Active:case Phase::Satisfied:case Phase::Quiescent:
            ck(guide_proof_&&early_.finished&&late_.finished&&
               (jobs_used_!=2||(demand_.opened&&demand_.finished)),"task phase before legal maintenance settle");break;
        case Phase::DemandDecision:ck(guide_proof_&&late_.finished&&jobs_used_==2&&!demand_.opened&&!j.steps&&viable(),"unsettled later actual demand");break;
        case Phase::DemandMaintain:ck(guide_proof_&&late_.finished&&jobs_used_==2&&demand_.opened&&!demand_.finished&&!j.steps&&!refused_,"invalid actual demand maintenance");break;
        case Phase::Stranded:ck(!dead()&&(refused_||body_.reserve()<1||body_.view().holding),"invalid stranded stop");break;
        case Phase::Exhausted:ck(dead(),"invalid native exhaustion");break;
        case Phase::Stopped:break; // honest unavailable/unknown live outcome, no regrant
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
    static void wire_job(gnle7::Writer&w,const Job&j){
        w.u8(j.id);w.u8(j.mask);for(bool b:{j.granted,j.ended,j.satisfied,j.refused})w.boolean(b);
        for(const auto& a:{j.destinations,j.start_positions,j.end_positions})for(auto p:a){w.i32(p.x);w.i32(p.y);}
        for(int x:{j.start_step,j.start_cost,j.start_r,j.end_step,j.end_cost,j.end_r,j.end_hand})w.i32(x);
    }
    static Job read_job(gnle7::Reader&r){
        Job j;j.id=r.u8();j.mask=r.u8();for(bool*b:{&j.granted,&j.ended,&j.satisfied,&j.refused})*b=r.boolean();
        for(auto*a:{&j.destinations,&j.start_positions,&j.end_positions})for(auto&p:*a){p.x=r.i32();p.y=r.i32();}
        for(int*x:{&j.start_step,&j.start_cost,&j.start_r,&j.end_step,&j.end_cost,&j.end_r,&j.end_hand})*x=r.i32();return j;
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
    bool opportunity_used()const{return consumed_!=0;}bool early_submitted()const{return consumed_==1;}bool late_submitted()const{return consumed_==2;}
    bool demand_submitted()const{return consumed_==3;}
    bool demand_deciding()const{return phase_==Phase::DemandDecision;}
    bool demand_maintaining()const{return phase_==Phase::DemandMaintain;}
    const Window& demand_window()const{return demand_;}
    bool demand_diagnostic()const{return diagnostic_;}
    bool diagnostic_aborted()const{return diagnostic_abort_;}
    bool diagnostic_closed()const{return diagnostic_closed_;}
    bool diagnostic_contact()const{return demand_maintaining()&&diagnostic_&&demand_.reached&&body_.at_source()&&pending_==NoCmd;}
    std::size_t demand_admin_bytes()const{return sizeof(demand_)+3*sizeof(bool)+3*sizeof(int);}
    std::size_t demand_manager_bytes()const{return demand_admin_bytes();}
    int demand_upper()const{return demand_upper_;}
    int demand_steps_hi()const{return demand_steps_hi_;}
    int demand_q_lo()const{return demand_q_lo_;}
    bool demand_eligible()const{
        if(!demand_deciding()||!viable()||consumed_||!late_.finished||late_.reason!=Why::Quiet||
           late_.paid_steps()||late_.refused||body_.reserve()>64||jobs_used_!=2||
           task_actual(jobs_[1],positions(),body_.view().holding)||!evidence_.source())return false;
        const auto z=gnle19::estimate(body_,evidence_);
        return z.source&&z.route&&z.upper>=0&&z.steps_hi>=0&&body_.reserve()>=z.upper+1&&
            body_.view().remaining>=z.steps_hi+1&&z.q_lo>z.upper+1&&z.q_lo>1&&
            (body_.at_source()?body_.positive_draw_available():bool(body_.toward_source()));
    }
    bool window_active()const{return early_active()||phase_==Phase::LateMaintain||demand_maintaining();}
    const Window& early_window()const{return early_;}const Window& late_window()const{return late_;}
    const Window& window()const{return consumed_==1||(!late_.opened&&phase_!=Phase::LateMaintain)?early_:late_;}
    bool window_finished()const{return (consumed_==1&&early_.finished)||late_.finished;}
    bool quiescent()const{return phase_==Phase::Quiescent;}
    bool satisfied()const{return phase_==Phase::Satisfied;}
    bool stranded()const{return phase_==Phase::Stranded;}
    bool exhausted()const{return phase_==Phase::Exhausted;}
    bool stopped()const{return phase_==Phase::Stopped;}
    bool active_work()const{return phase_==Phase::Active;}
    bool fresh_quiescent()const{return fresh_quiescent_&&quiescent();}
    unsigned job_count()const{return jobs_used_;}
    unsigned job_id()const{return jobs_used_;}
    const Job& job(unsigned id)const{ck(id>=1&&id<=2,"bad job ordinal");return jobs_[id-1];}
    std::size_t task_admin_bytes()const{return sizeof(jobs_)+sizeof(jobs_used_)+sizeof(fresh_quiescent_)+sizeof(phase_)+sizeof(early_)+sizeof(late_)+sizeof(consumed_)+sizeof(pending_)+demand_admin_bytes();}
    bool named_work_ready()const{return guide_proof_&&window_finished()&&viable()&&
        ((phase_==Phase::Ready&&!jobs_used_)||(fresh_quiescent()&&jobs_used_==1&&jobs_[0].ended&&jobs_[0].satisfied&&!jobs_[0].refused));}
    bool final()const{return stranded()||exhausted()||stopped();}
    const char* phase_name()const{
        switch(phase_){
        case Phase::Scout:return "SCOUT";case Phase::EarlyDecision:return "EARLY_DECISION";case Phase::EarlyMaintain:return "EARLY_MAINTENANCE";
        case Phase::EarlySettled:return "EARLY_SETTLED";case Phase::Guide:return "GUIDE";case Phase::Teach:return "TEACH";
        case Phase::LateMaintain:return "LATE_MAINTENANCE";case Phase::Ready:return "READY";case Phase::Active:return "ACTIVE";
        case Phase::Satisfied:return "SATISFIED";case Phase::Quiescent:return "QUIESCENT";
        case Phase::DemandDecision:return "DEMAND_DECISION";case Phase::DemandMaintain:return "DEMAND_MAINTENANCE";
        case Phase::Stranded:return "STRANDED";case Phase::Exhausted:return "EXHAUSTED";case Phase::Stopped:return "STOPPED";
        }
        return "INVALID";
    }
    Paid apply(A a){
        ck(!refused_&&!dead(),"motor unavailable after trusted refusal/lifetime");EventPhase ph;
        if(scouting()){ck(history_detail::nav(a),"not scout");ph=EventPhase::Scout;}
        else if(guiding()){ck(prefix_ok_&&(history_detail::nav(a)||history_detail::hand(a)),"not guide");ph=EventPhase::Guide;}
        else if(window_active()){
            ck(pending_==unsigned(a),"maintenance requires actual pending own proposal");
            unsigned kind=early_active()?1:demand_maintaining()?3:2;ck(!consumed_||consumed_==kind,"second maintenance opportunity");
            ck(!(diagnostic_&&a==gnle18::Draw),"diagnostic Draw forbidden");
            consumed_=kind;ph=kind==1?EventPhase::Early:kind==2?EventPhase::Late:EventPhase::Demand;
        }else if(active_work()){ck(jobs_used_&&!jobs_[jobs_used_-1].ended&&guide_proof_&&window_finished()&&
            (jobs_used_==1||(demand_.opened&&demand_.finished&&!diagnostic_abort_&&(!diagnostic_||diagnostic_closed_)))&&
            (history_detail::nav(a)||history_detail::hand(a)),"no active job motor");ph=jobs_used_==1?EventPhase::Named:EventPhase::Joint;}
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
        phase_=prefix_ok_?Phase::EarlyDecision:stop_phase();return true;
    }
    bool open_early(bool affirmative){
        if(affirmative||!early_deciding()||!prefix_ok_||early_.opened||consumed_||pending_!=NoCmd)return false;
        open(true,affirmative);return true;
    }
    bool finish_early(){
        if(phase_!=Phase::EarlySettled||!early_.finished||pending_!=NoCmd)return false;
        phase_=viable()?Phase::Guide:stop_phase();return true;
    }
    bool seal_guide(){
        if(!guiding()||!guide_physical_complete()||pending_!=NoCmd)return false;
        phase_=Phase::Teach;return true;
    }
    bool open_window(bool affirmative,bool guided_and_two_names){
        // This is the old late opportunity prerequisite, NEVER weakened.
        if(!teaching()||pending_!=NoCmd||late_.opened||guide_proof_||!guided_and_two_names||
           !prefix_ok_||!guide_physical_complete())return false;
        guide_proof_=true;
        ck(!consumed_&&early_.finished,"duplicate late grant or unsealed early");open(false,affirmative);return true;
    }
    bool open_demand(bool affirmative,bool diagnostic=false){
        if(!demand_deciding()||demand_.opened||pending_!=NoCmd||jobs_used_!=2)return false;
        const bool eligible=demand_eligible();
        if(diagnostic&&(!affirmative||!eligible||body_.at_source()))return false;
        diagnostic_=diagnostic;phase_=Phase::DemandMaintain;
        auto&w=demand_;w.opened=true;w.cut_step=body_.step();w.cut_cost=body_.cost();w.cut_r=body_.reserve();
        if(!eligible){close(Why::Ineligible);return true;}
        if(!affirmative){close(Why::Quiet);return true;}
        const auto z=gnle19::estimate(body_,evidence_); // same actual unchanged grant cut
        demand_upper_=z.upper;demand_steps_hi_=z.steps_hi;demand_q_lo_=z.q_lo;
        if(body_.at_source()){w.local=true;w.reason=Why::Contact;}
        else{w.started=true;w.reason=Why::Seeking;}
        return true;
    }
    bool close_diagnostic(){
        if(!diagnostic_contact()||consumed_!=3||!demand_.return_steps||diagnostic_abort_||demand_.q)return false;
        diagnostic_closed_=true;close(Why::Quiet);return true;
    }
    bool abort_diagnostic(){
        if(!diagnostic_||diagnostic_closed_)return false;
        // An actual denied receipt may already have closed the diagnostic.
        if(!demand_maintaining())return active_work()&&diagnostic_abort_;
        // A pre-submission witness mismatch cancels only the outstanding own
        // navigation proposal; no native commit, no fee, no new authority.
        if(pending_!=NoCmd&&!history_detail::nav(A(pending_)))return false;
        pending_=NoCmd;
        diagnostic_abort_=true;close(Why::Unknown);return true;
    }
    std::optional<A> next_window(){
        ck(pending_==NoCmd,"unsettled maintenance action");if(!window_active())return {};
        if(diagnostic_contact())return {}; // evaluator compares exact actual witness before explicit no-Draw closure
        if(dead()){close(Why::Clock);return {};}
        if(body_.reserve()<1){close(Why::Resources);return {};}
        if(refused_){close(Why::Blocked);return {};}
        const auto& w=active();
        if(w.local||w.reached){
            ck(body_.at_source()&&w.reason==Why::Contact,"not actual source contact");
            if(!body_.positive_draw_available()){close(Why::NoPositive);return {};}
            pending_=unsigned(gnle18::Draw);return gnle18::Draw;
        }
        ck(w.started&&!body_.at_source(),"not actual away-source pursuit");
        const auto a=body_.toward_source();if(!a){close(Why::Unknown);return {};}
        ck(history_detail::nav(*a),"not own navigation");pending_=unsigned(*a);return a;
    }
    bool open_job(unsigned id,unsigned mask,const std::array<gnle8::Point,2>&destinations){
        if(!named_work_ready()||id!=jobs_used_+1||id<1||id>2||
           mask!=(id==1?(1u<<unsigned(2-guide_object_)):3u))return false;
        const auto s=body_.scene();if(!s.object_seen[0]||!s.object_seen[1])return false;
        for(unsigned t=0;t<2;++t)if((mask&(1u<<t))?!ordinary(destinations[t]):!same(destinations[t],{}))return false;
        if(id==2&&same(destinations[0],destinations[1]))return false;
        Job j;j.id=id;j.mask=mask;j.granted=true;j.destinations=destinations;j.start_positions=positions();
        if(id==1&&task_actual(j,j.start_positions,0))return false;
        j.start_step=body_.step();j.start_cost=body_.cost();j.start_r=body_.reserve();
        jobs_[jobs_used_++]=j;fresh_quiescent_=false;phase_=id==1?Phase::Active:Phase::DemandDecision;validate();return true;
    }
    bool finish_job(bool achieved){
        if(!active_work()||pending_!=NoCmd||!jobs_used_)return false;
        auto&j=jobs_[jobs_used_-1];ck(!j.ended,"repeat job settlement");
        j.end_positions=positions();j.end_step=body_.step();j.end_cost=body_.cost();j.end_r=body_.reserve();j.end_hand=body_.view().holding;
        ck(achieved==task_actual(j,j.end_positions,j.end_hand),"declared job disagrees with actual actor scene");
        j.ended=true;j.satisfied=achieved;j.refused=refused_;
        phase_=achieved?Phase::Satisfied:stop_phase();validate();return true;
    }
    bool settle_quiescent(){
        if(!satisfied()||pending_!=NoCmd||!jobs_used_||!jobs_[jobs_used_-1].satisfied)return false;
        fresh_quiescent_=false;phase_=viable()?Phase::Quiescent:stop_phase();validate();return true;
    }
    bool finish_failed(){
        if(pending_!=NoCmd||window_active()||demand_deciding()||phase_==Phase::Scout||active_work()||satisfied()||quiescent())return false;
        phase_=stop_phase();return true;
    }
    Bytes save()const{
        validate();gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(body_.owner());w.u64(body_.world());
        for(auto x:{body_.save(),evidence_.save(body_),work_evidence_.save(body_),history_.save()}){w.u32(std::uint32_t(x.size()));w.blob(x);}
        w.u8(unsigned(phase_));for(bool x:{prefix_closed_,prefix_ok_,refused_,guide_proof_})w.boolean(x);
        for(int x:{prefix_steps_,prefix_cost_,guide_picks_,guide_drops_,guide_object_})w.i32(x);
        w.u8(consumed_);wire_window(w,early_);wire_window(w,late_);w.u8(jobs_used_);for(const auto&j:jobs_)wire_job(w,j);
        wire_window(w,demand_);for(bool x:{diagnostic_,diagnostic_closed_,diagnostic_abort_})w.boolean(x);
        for(int x:{demand_upper_,demand_steps_hi_,demand_q_lo_})w.i32(x);
        w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()<=SaveLimit,"new integrated body wire cap");return w.bytes;
    }
    static PaidBody restore(const Bytes& bytes,std::uint64_t owner,std::uint64_t world){
        ck(bytes.size()>=8&&bytes.size()<=SaveLimit,"continuing body wire size");gnle7::Reader r(bytes);
        ck(r.u32()==Magic&&r.u8()==1&&r.u64()==owner&&r.u64()==world,"foreign continuing body identity");
        auto n=r.u32();ck(n<=B::SaveLimit,"native body wire cap");auto b=B::restore(r.blob(n),owner,world);
        auto m=r.u32();ck(m==E::WireSize,"own evidence wire cap");auto e=E::restore(r.blob(m),b);
        auto k=r.u32();ck(k==WE::WireSize,"work evidence wire cap");auto we=WE::restore(r.blob(k),b);
        auto j=r.u32();ck(j<=History::WireLimit,"typed history wire cap");auto h=History::restore(r.blob(j),b);
        PaidBody p(std::move(b),std::move(e),std::move(we),std::move(h));
        auto ph=r.u8();ck(ph<=unsigned(Phase::DemandMaintain),"bad continuing integration phase");p.phase_=Phase(ph);
        for(bool*x:{&p.prefix_closed_,&p.prefix_ok_,&p.refused_,&p.guide_proof_})*x=r.boolean();
        for(int*x:{&p.prefix_steps_,&p.prefix_cost_,&p.guide_picks_,&p.guide_drops_,&p.guide_object_})*x=r.i32();
        p.consumed_=r.u8();p.early_=read_window(r);p.late_=read_window(r);p.jobs_used_=r.u8();for(auto&j:p.jobs_)j=read_job(r);
        p.demand_=read_window(r);for(bool*x:{&p.diagnostic_,&p.diagnostic_closed_,&p.diagnostic_abort_})*x=r.boolean();
        for(int*x:{&p.demand_upper_,&p.demand_steps_hi_,&p.demand_q_lo_})*x=r.i32();
        ck(r.u64()==gnle7::checksum(Bytes(bytes.begin(),bytes.end()-8)),"continuing integration checksum");r.end();
        p.validate();ck(p.save()==bytes,"noncanonical continuing body");p.fresh_quiescent_=p.quiescent()&&p.jobs_used_==1;return p;
    }
};
static_assert(sizeof(PaidBody)<=sizeof(B)+sizeof(E)+sizeof(WE)+4096,"typed history plus phase manager exceeds 4KiB");
static_assert(sizeof(std::array<Job,2>)+3*sizeof(Window)+35+3*sizeof(int)<=1024,"new task admin exceeds 1KiB");
static_assert(sizeof(Window)+3*sizeof(bool)+3*sizeof(int)<=512,"incremental demand manager exceeds 512B");
} // namespace gnle25b
