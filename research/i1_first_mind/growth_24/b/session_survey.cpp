#include "session_survey.hpp"
#include "../../guided_preview_01/valid_label.hpp"
#include <stdexcept>
#include <algorithm>

namespace gnle22b {
namespace {
using A=gnle::Action;
using Code=gnle18::Code;
constexpr std::uint32_t Magic=0x31504c47; // GLP1 product envelope; GPB1/GGD1 unchanged
constexpr unsigned WireLimit=16384;
// Product metadata only. These labels are the old B4 decision's literal
// reason, not an inferred motive or a second decision at reload.
constexpr const char* Reasons[]={
    "NOT_MADE","MODE_OFF","QUIESCENT_SUFFICIENT_RESERVE","LIFE_EXHAUSTED",
    "HAND_OCCUPIED","UNRESOLVED_HAND_OCCUPIED","STRANDED","UNRESOLVED_NO_KNOWN_SOURCE",
    "NO_POSITIVE_LOCAL_DRAW","UNRESOLVED_RETURN_OR_NET_BOUNDS","LOCAL_DRAW_CERTIFIED_POSITIVE_NET",
    "ALREADY_AT_SOURCE","UNRESOLVED_NO_KNOWN_ROUTE","UNRESOLVED_NO_COST_OR_STOCK_BOUNDS",
    "SEEK_CERTIFIED_POSITIVE_NET","LIFE_BUDGET_INSUFFICIENT","STRANDED_COST_LOWER_BOUND",
    "SOURCE_DEPLETED","QUIESCENT_NONPOSITIVE_NET"
};
constexpr unsigned ReasonCount=sizeof(Reasons)/sizeof(Reasons[0]);
void need(bool ok,const char* why){if(!ok)throw std::invalid_argument(why);}
bool token(int id){return id==1||id==2;}
bool both(const gnle18::Body& b){auto s=b.scene();return s.object_seen[0]&&s.object_seen[1];}
bool same(gnle8::Point a,gnle8::Point b){return a.x==b.x&&a.y==b.y;}
void str(gnle7::Writer& w,const std::string& s){
    need(s.size()<=48,"product string size");
    w.u8(std::uint8_t(s.size()));w.blob(Bytes(s.begin(),s.end()));
}
std::string str(gnle7::Reader& r){
    auto n=r.u8();need(n<=48,"product string size");auto x=r.blob(n);return std::string(x.begin(),x.end());
}
void blob(gnle7::Writer& w,const Bytes& x){w.u32(std::uint32_t(x.size()));w.blob(x);}
Bytes blob(gnle7::Reader& r,unsigned cap){auto n=r.u32();need(n&&n<=cap,"product nested section size");return r.blob(n);}
}
Session::Session(B&& b,const std::string& display,U seed,bool mode)
    :paid_(std::move(b)),display_(display),seed_(seed),automatic_(mode){}
constexpr U Session::mix(U v){
    v=(v^(v>>30))*0xbf58476d1ce4e5b9ULL;v=(v^(v>>27))*0x94d049bb133111ebULL;return v^(v>>31);
}
U Session::rank(U channel)const{
    // Frozen input-domain deterministic draw. Never consult the map, cost,
    // held token, training outcome, or teacher label for site ranks/cold menus.
    return mix(seed_^mix(0x9e3779b97f4a7c15ULL+channel));
}
Session Session::birth(const std::string& n,U seed,U owner,U world,bool mode){
    need(guided01::label_ok(n)&&owner&&world,"INVALID_BIRTH_IDENTITY");
    auto b=B::birth(seed,1,false,gnle3::law(0),owner,world);
    const auto s=b.body().audit();
    need(s.r==128&&s.s==64&&s.d==0&&!s.step&&!s.cost&&!s.holding&&!s.draws&&!s.terminal,"nonblank life");
    Session m(std::move(b),n,seed,mode);m.guide_=std::make_unique<G>(G::birth(m.paid_));
    need(!m.hand_count()&&!m.skill_count()&&!m.nodes()&&!m.place_count()&&!m.guided(),"nonblank mind");
    m.check_budget();return m;
}
void Session::count(const gnle21::Paid& p,const char* stage,const ReceiptSink& sink){
    ++attempts_;if(!p.result.accepted){
        if(p.result.code==Code::Resource)++resources_;
        else if(p.result.code==Code::Blocked)++blocked_;
        else ++other_;
    }
    need(attempts_<=129&&attempts_==unsigned(body().step())+resources_+blocked_+other_,"actual receipt accounting");
    if(sink)sink(p,paid_,stage);
}
std::string Session::explore(const ReceiptSink& sink){
    if(paused_)return "IS_PAUSED";
    if(stage_!=Stage::Blank)return "EXPLORATION_ALREADY_ISSUED";
    auto& b=body();
    while(!b.done()&&!paid_.blocked()){
        auto a=b.scout();
        // Native scout is already quiet when both objects are seen at birth.
        // The prior preview's single actual public turn, never a free sample.
        if(!a&&!b.step()&&both(b))a=A::Right;
        if(!a)break;
        need(*a==A::Forward||*a==A::Left||*a==A::Right,"non-motion scout");
        auto r=paid_.apply(*a);guide_->record_scout(r,paid_);count(r,"SCOUT",sink);
    }
    need(paid_.seal_exploration(),"unsettled scout");
    stage_=paid_.prefix_ok()&&!b.done()&&!paid_.blocked()?Stage::Explored:Stage::Failed;
    return stage_==Stage::Explored?"EXPLORED":why();
}
std::string Session::guide(int object,const ReceiptSink& sink){
    if(!token(object))return "INVALID_OBJECT";
    if(paused_)return "IS_PAUSED";
    if(stage_!=Stage::Explored)return "EXPLORATION_REQUIRED_OR_GUIDE_ALREADY_ISSUED";
    const std::array<int,4> cold{{3+int(rank(1)&1),3+int(rank(2)&1),3,3}};
    if(!guide_->begin_guide(paid_,object,rank(0),cold))return "GUIDE_NOT_ADMITTED";
    while(auto a=guide_->next_guide(paid_)){
        auto p=paid_.apply(*a);guide_->guide_receipt(p,paid_);count(p,"GUIDE",sink);
    }
    need(guide_->guide_done(),"unsettled guide");
    if(guide_->guided()&&guide_->guide_completed()){
        stage_=Stage::Guided;(void)guide_->seal_pair(paid_,rank(3),rank(4));
        return "GUIDED";
    }
    if(paid_.blocked()&&body().guard_for_recorder()==1){
        // Strict earlier LI parser, for exactly the same RESOURCE-stranded
        // case. If an educational failure lacks sufficient saved evidence,
        // don't construct a partial product snapshot by guessing.
        try {
            partial_=std::make_unique<P>(P::restore(guide_->save(paid_),paid_));
            guide_.reset();stage_=Stage::Stranded;paused_=true;check_budget();
            return "RESTORED_PAUSED_OR_STRANDED";
        }catch(const std::invalid_argument&){
            if(partial_)throw;
        }
    }
    stage_=Stage::Failed;return why();
}
std::string Session::teach(int slot,const std::string& label,const ReceiptSink& sink){
    if(slot<0||slot>1)return "INVALID_PLACE";
    if(!guided01::label_ok(label))return "INVALID_NAME";
    if(paused_)return "IS_PAUSED";
    if(stage_!=Stage::Guided&&stage_!=Stage::HalfNamed)return "NAMING_NOT_AVAILABLE";
    if(!labels_[slot].empty()||labels_[1-slot]==label)return "DUPLICATE_PLACE_OR_LABEL";
    if(!guide_->pair())return "NO_OBSERVED_PLACE_PAIR";
    const auto res=guide_->teach(paid_,std::uint32_t(slot+1),slot);
    if(res!=gnle17::PlaceStatus::Added)return "INVALID_OR_UNAVAILABLE_PLACE";
    labels_[slot]=label;
    stage_=Stage::HalfNamed;check_budget();
    // Once both are genuinely observed and taught, close the only quiet
    // decision opportunity before any later work input can be accepted.
    if(!labels_[0].empty()&&!labels_[1].empty())maintain(sink);
    return "TAUGHT";
}
void Session::maintain(const ReceiptSink& sink){
    need(!paid_.window_finished()&&!paid_.window().opened&&guide_->place_count()==2&&!job_,"duplicate maintenance window");
    if(automatic_){
        const auto est=gnle19::estimate(body(),paid_.evidence());
        const auto choice=gnle20::select_maintenance(body(),paid_.evidence(),est,4,true);
        maintenance_=choice.seek||choice.draw_here;
        for(unsigned i=2;i<ReasonCount;++i)if(std::string(choice.reason)==Reasons[i])decision_code_=std::uint8_t(i);
        need(decision_code_>=2,"unrecognized original B4 decision");
        decision_.lower=est.lower;decision_.upper=est.upper;decision_.steps_lo=est.steps_lo;decision_.steps_hi=est.steps_hi;
        decision_.q_lo=est.q_lo;decision_.q_hi=est.q_hi;decision_.stock_lo=est.stock_lo;decision_.stock_hi=est.stock_hi;
        decision_.route=est.route;decision_.source=est.source;decision_.exact_path=est.exact_path;
    }else decision_code_=1;
    need(paid_.open_window(maintenance_,true),"unqualified maintenance cut");
    while(auto a=paid_.next_window()){
        auto p=paid_.apply(*a);count(p,"MAINTENANCE",sink);
    }
    need(paid_.window_finished(),"unsettled maintenance");
    if(paid_.named_work_ready())stage_=Stage::Ready;
    else {
        need(paid_.finish_named(),"unavailable-life finalization");
        stage_=Stage::Final;
    }
}
std::string Session::work(int object,const std::string& label,const ReceiptSink& sink){
    if(!survey_.used||survey_active_)return "SURVEY_LEASE_REQUIRED";
    if(!token(object))return "INVALID_OBJECT";
    if(paused_)return "IS_PAUSED";
    if(stage_!=Stage::Ready||job_)return "WORK_NOT_AVAILABLE";
    if(object==guided_object())return "OTHER_OBJECT_REQUIRED";
    int slot=-1;for(int j=0;j<2;++j)if(labels_[j]==label)slot=j;
    if(slot<0||label.empty())return "UNKNOWN_NAME";
    if(!guide_->begin_named(paid_,object,std::uint32_t(slot+1)))return "WORK_NOT_ADMITTED";
    job_=true;
    while(auto a=guide_->next_named(paid_)){
        auto p=paid_.apply(*a);guide_->named_receipt(p,paid_);count(p,"NAMED",sink);
    }
    need(guide_->named_done()&&paid_.finish_named(),"unsettled named work");
    stage_=Stage::Final;return guide_->named_reason();
}
std::string Session::pause(){
    if(stranded())return "RESTORED_PAUSED_OR_STRANDED";
    if(paused_)return "ALREADY_PAUSED";
    paused_=true;return "PAUSED";
}
std::string Session::resume(){
    if(stranded())return "RESTORED_PAUSED_OR_STRANDED";
    if(stage_==Stage::Final||stage_==Stage::Failed)return "TERMINAL";
    if(!paused_)return "ALREADY_ACTIVE";
    paused_=false;return "RESUMED";
}
std::string Session::stage()const{
    switch(stage_){case Stage::Blank:return "BLANK";case Stage::Explored:return "EXPLORED";case Stage::Guided:return "GUIDED";
    case Stage::HalfNamed:return "GUIDED_ONE_NAME";case Stage::Ready:return "NAMED_READY";case Stage::Final:return "FINAL";
    case Stage::Stranded:return "STRANDED";case Stage::Failed:return "FAILED";}
    throw std::logic_error("bad lifecycle stage");
}
const char* Session::decision_reason()const{
    need(decision_code_<ReasonCount,"invalid recorded maintenance decision");return Reasons[decision_code_];
}
std::string Session::why()const{
    if(stranded())return "RESTORED_PAUSED_OR_STRANDED";
    if(stage_==Stage::Ready||stage_==Stage::Final){
        auto result=std::string(decision_reason())+" | "+paid_.window().status();
        if(job_)result+=" | "+std::string(guide_->named_reason());
        return result;
    }
    if(stage_==Stage::Failed){
        if(guide_&&guide_->guide_done())return guide_->guide_reason();
        if(paid_.blocked())return body().guard_for_recorder()==1?"RESOURCE":"BLOCKED";
        if(body().done())return "LIFE_EXHAUSTED";
        return "UNKNOWN_OBJECTS";
    }
    if(stage_==Stage::Guided&&!guide_->pair())return "NO_OBSERVED_PLACE_PAIR";
    return stage();
}
int Session::guided_object()const{return guide_?guide_->guide_target():partial_->target();}
unsigned Session::hand_count()const{return guide_?guide_->hand_count():partial_->hand_count();}
unsigned Session::skill_count()const{
    if(partial_)return partial_->skill_count();
    auto b=guide_->skill_bytes();need(b.size()>22,"skill wire");return b[22];
}
unsigned Session::nodes()const{return guide_?guide_->nodes():0;}
unsigned Session::place_count()const{return guide_?guide_->place_count():0;}
Bytes Session::hand_bytes()const{return guide_?guide_->hand_bytes():partial_->hand_bytes();}
Bytes Session::skill_bytes()const{return guide_?guide_->skill_bytes():partial_->skill_bytes();}
Bytes Session::place_bytes()const{return guide_?guide_->place_bytes():partial_->place_bytes();}
std::size_t Session::private_bytes()const{
    const auto metadata=sizeof(Session)-sizeof(B)+display_.capacity()+labels_[0].capacity()+labels_[1].capacity()+3+survey_.reason.capacity()+1;
    return B::ActorBudget+metadata+(guide_?sizeof(G):sizeof(P)+partial_->retained_capacity_bytes());
}
std::size_t Session::extra_bytes()const{
    const auto a=private_bytes(),b=B::ActorBudget+sizeof(G);return a>b?a-b:0;
}
void Session::check_budget()const{need(private_bytes()<=65536&&extra_bytes()<=2048,"product private state budget");}
bool Session::saveable()const{
    return stage_==Stage::Guided||stage_==Stage::Ready||stage_==Stage::Final||stage_==Stage::Stranded;
}
void Session::validate()const{
    need(guided01::label_ok(display_)&&body().owner()&&body().world()&&guide_.operator bool()!=partial_.operator bool()&&
         saveable(),"INVALID_SAVE_CUT");
    check_budget();const auto s=body().audit();
    need(s.r>=0&&s.r<=128&&s.s>=0&&s.s<=64&&s.d>=0&&s.r+s.s+s.d==192&&s.d==s.cost&&s.step>=0&&s.step<=128&&
         attempts_<=129&&resources_<=1&&blocked_<=1&&other_<=1&&resources_+blocked_+other_<=1&&
         attempts_==unsigned(s.step)+resources_+blocked_+other_&&
         (resources_==1)==(body().guard_for_recorder()==1)&&
         paid_.blocked()==bool(resources_+blocked_+other_),"product physical/receipt state mismatch");
    unsigned count=0;
    for(const auto& l:labels_)if(!l.empty()){need(guided01::label_ok(l),"invalid saved label");++count;}
    need((count<2||labels_[0]!=labels_[1])&&count==place_count()&&(count==0||count==2),"product label count mismatch");
    need(decision_code_<ReasonCount,"invalid recorded maintenance reason");
    const auto& e=decision_;
    const bool no_bounds=e.lower==-1&&e.upper==-1&&e.steps_lo==-1&&e.steps_hi==-1&&e.q_lo==-1&&e.q_hi==-1;
    const bool no_stock=e.stock_lo==-1&&e.stock_hi==-1;
    if(stage_==Stage::Guided||stranded()||!automatic_){
        need(decision_code_==(paid_.window().opened?1:0)&&no_bounds&&no_stock&&!e.source&&!e.route&&!e.exact_path,
             "premature or invented off-mode decision");
    }else{
        need(decision_code_>=2&&e.source&&e.stock_lo==64&&e.stock_hi==64&&(!e.exact_path||e.route)&&
             (e.route?(e.lower>=0&&e.lower<=e.upper&&e.upper<=1024&&e.steps_lo>=0&&e.steps_lo<=e.steps_hi&&e.steps_hi<=384&&
                       e.q_lo>=0&&e.q_lo<=e.q_hi&&e.q_hi<=32):no_bounds),"invalid saved own B4 bounds");
        const bool affirmative=decision_code_==10||decision_code_==14;
        need(maintenance_==affirmative,"maintenance decision disagrees with recorded original reason");
        if(affirmative){
            const auto& w=paid_.window();
            need(e.route&&w.cut_r>=1&&w.cut_r<=64&&e.upper<=std::min(w.cut_r-1,e.q_lo-2)&&
                 e.steps_hi<128-w.cut_step&&(decision_code_!=10||(e.upper==0&&e.steps_hi==0)),
                 "recorded positive decision lacks its original own certificate");
        }
    }
    if(stranded()){
        need(partial_&&paid_.guiding()&&paid_.blocked()&&body().guard_for_recorder()==1&&!count&&!maintenance_&&!job_&&!nodes()&&
             partial_->skill_count()==unsigned(s.step)&&!partial_->usable(),"stranded guide cannot gain skill or action");
        return;
    }
    need(guide_&&guide_->guided()&&guide_->guide_done()&&guide_->guide_completed()&&paid_.prefix_ok(),
         "product complete cut requires actual learned skill");
    if(count){
        auto pair=guide_->pair();need(bool(pair),"named pair missing");
        for(int k=0;k<2;++k){
            auto goal=guide_->resolve(paid_,3-guided_object(),std::uint32_t(k+1));
            need(goal&&same(goal->dest,pair->at[k]),"saved label binding contradicts real PL17");
        }
    }
    if(stage_==Stage::Guided){
        need(!count&&!job_&&!maintenance_&&paid_.guiding()&&paid_.guide_physical_complete()&&!paid_.blocked()&&
             !paid_.window().opened&&!paid_.window_finished()&&!guide_->named_target()&&!guide_->named_symbol(),"invalid pre-name guide cut");
    }else{
        const auto& w=paid_.window();
        need(count==2&&w.opened&&w.finished&&(!maintenance_||automatic_)&&
             (maintenance_||(!w.q&&!w.started&&!w.local&&!w.return_steps&&!w.return_cost&&
               (w.reason==gnle21::paid_detail::Why::Quiet||w.reason==gnle21::paid_detail::Why::Clock||
                w.reason==gnle21::paid_detail::Why::Resources)))&&
             (!w.q||(maintenance_&&automatic_))&&s.s==64-w.q&&s.draws==(w.q?1:0),"invalid settled maintenance cut");
        if(stage_==Stage::Ready){
            need(!job_&&!guide_->named_target()&&!guide_->named_symbol()&&paid_.named_work_ready(),"invalid ready cut");
        }else{
            need(stage_==Stage::Final&&paid_.final(),"invalid terminal cut");
            if(job_)need(guide_->named_done()&&guide_->named_target()==3-guided_object()&&
                         (guide_->named_symbol()==1||guide_->named_symbol()==2),"inconsistent final job");
            else need(!guide_->named_target()&&!guide_->named_symbol()&&(paid_.blocked()||body().done()||body().reserve()==0||
                     body().view().holding),"future job or unauthorized early finalization");
        }
    }
}
Bytes Session::save_product()const{
    validate();
    auto b=paid_.save();auto g=partial_?partial_->save(paid_):guide_->save(paid_);
    // Only existing canonical complete cuts, never relax original restore.
    // This check performs no native transaction, learning, or teacher activity.
    if(!partial_){const auto old=G::restore(g,paid_);need(old.save(paid_)==g,"unsupported actual guide save cut");}
    // Verify the prospective rank and cold menus still belong to this birth input.
    need(g.size()>44&&g[32]==guided_object(),"inconsistent guide input identity");
    U saved_rank=0;for(unsigned i=0;i<8;++i)saved_rank|=U(g[33+i])<<(8*i);
    need(saved_rank==rank(0)&&g[41]==3+(rank(1)&1)&&g[42]==3+(rank(2)&1),"inconsistent prospective menu/site");
    gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(body().owner());w.u64(body().world());w.u64(seed_);
    w.boolean(automatic_);w.u8(std::uint8_t(stage_));w.boolean(maintenance_);w.boolean(job_);
    for(unsigned x:{attempts_,resources_,blocked_,other_})w.u32(x);
    w.u8(decision_code_);
    for(int x:{decision_.lower,decision_.upper,decision_.steps_lo,decision_.steps_hi,decision_.q_lo,decision_.q_hi,
               decision_.stock_lo,decision_.stock_hi})w.i32(x);
    w.boolean(decision_.route);w.boolean(decision_.source);w.boolean(decision_.exact_path);
    str(w,display_);str(w,labels_[0]);str(w,labels_[1]);blob(w,b);blob(w,g);
    w.u64(gnle7::checksum(w.bytes));need(w.bytes.size()<=WireLimit,"product checkpoint cap");return w.bytes;
}
Session Session::load_product(const Bytes& bytes,const std::string& expected,U owner,U world){
    need(guided01::label_ok(expected)&&bytes.size()>=64&&bytes.size()<=WireLimit,"invalid product wire");
    gnle7::Reader r(bytes);need(r.u32()==Magic&&r.u8()==1,"invalid product version");
    const U id=r.u64(),wid=r.u64(),seed=r.u64();
    need(id&&wid&&(!owner||owner==id)&&(!world||world==wid),"foreign product identity");
    const bool mode=r.boolean();auto phase=r.u8();need(phase<=unsigned(Stage::Failed),"unknown product stage");
    const bool requested=r.boolean(),job=r.boolean();
    const unsigned attempts=r.u32(),resources=r.u32(),blocked=r.u32(),other=r.u32();
    const auto decision_code=r.u8();gnle19::Estimate decision;
    for(int* f:{&decision.lower,&decision.upper,&decision.steps_lo,&decision.steps_hi,&decision.q_lo,&decision.q_hi,
                &decision.stock_lo,&decision.stock_hi})*f=r.i32();
    decision.route=r.boolean();decision.source=r.boolean();decision.exact_path=r.boolean();
    const auto display=str(r);std::array<std::string,2> labels{{str(r),str(r)}};
    need(display==expected,"foreign product display name");
    const auto bb=blob(r,B::SaveLimit),gg=blob(r,4096);
    need(r.pos+8==bytes.size()&&r.u64()==gnle7::checksum(Bytes(bytes.begin(),bytes.end()-8)),"product checksum");r.end();
    auto b=B::restore(bb,id,wid);Session m(std::move(b),display,seed,mode);
    m.stage_=Stage(phase);need(m.saveable(),"INVALID_SAVE_CUT");
    m.labels_=std::move(labels);m.attempts_=attempts;m.resources_=resources;m.blocked_=blocked;m.other_=other;
    m.maintenance_=requested;m.job_=job;m.paused_=true;m.decision_code_=decision_code;m.decision_=decision;
    if(m.stranded())m.partial_=std::make_unique<P>(P::restore(gg,m.paid_));
    else m.guide_=std::make_unique<G>(G::restore(gg,m.paid_));
    m.validate();need(m.save_product()==bytes,"noncanonical product re-open");return m;
}

namespace {
constexpr std::uint32_t SurveyMagic=0x31565347u; // GSV1, wrapper around unchanged GLP1
bool survey_reason(const std::string&s){
    return s=="B0_STAY"||s=="STEP_CAP"||s=="NO_SAFE_CANDIDATE"||s=="BODY_NOT_AVAILABLE"||
           s=="RESOURCE"||s=="BLOCKED"||s=="ILLEGAL"||s=="STALE"||
           s=="LIFE_EXHAUSTED"||s=="RESOURCE_EXHAUSTED";
}
}
SurveyOutcome Session::survey(int arm,const Predictor& learned,const ReceiptSink& sink,const SurveyDecisionSink& decisions){
    using namespace survey_detail;
    if(arm<0||arm>5||!opened_ready_||paused_||stage_!=Stage::Ready||survey_.used||survey_active_||
       !automatic_||job_||!guide_||!guide_->guided()||guide_->place_count()!=2||
       !paid_.window_finished()||!paid_.named_work_ready()){
        SurveyOutcome denied;denied.reason="SURVEY_LEASE_NOT_ADMITTED";return denied;
    }
    // Only this explicit once-consumed research lease can issue nav-only
    // motors before the original named work. Existing PaidBody validates
    // the Named-phase motor, resource guard, physical receipt and clock.
    // No target/name for the later external task is passed to this method.
    const auto hand=hand_bytes(),skill=skill_bytes(),places=place_bytes(),guide_proof=guide_->save(paid_);
    const auto frozen=learned.save();const auto owner=body().owner(),world=body().world();
    survey_.used=true;survey_active_=true;opened_ready_=false;survey_.arm=arm;
    survey_.start_step=body().step();survey_.start_cost=body().cost();survey_.start_r=body().reserve();
    survey_.start_known=int(known_count(paid_));
    for(;;){
        const unsigned used=unsigned(body().step()-survey_.start_step);
        ck(used<=6,"survey exhausted its single native-step lease");
        auto d=choose_survey(paid_,learned,arm,6-used);
        if(decisions)decisions(d,paid_,used); // committed prior to actual operation
        if(!d.selected){survey_.reason=d.reason;break;}
        ck(d.action&&nav(*d.action)&&used<6&&paid_.named_work_ready(),"invalid survey motor proposal");
        if(!survey_.first)survey_.first=d.destination;
        auto r=paid_.apply(*d.action);
        ck(!r.result.q&&!r.result.picked&&!r.result.dropped&&!r.pre.hand&&!r.post.hand,
           "survey changed hand/body supply outside nav-only lease");
        count(r,"SURVEY",sink);
        if(!r.result.accepted){
            survey_.reason=r.result.code==Code::Resource?"RESOURCE":r.result.code==Code::Blocked?"BLOCKED":
                           r.result.code==Code::Stale?"STALE":"ILLEGAL";
            break;
        }
        if(body().done()||body().view().remaining==0){survey_.reason="LIFE_EXHAUSTED";break;}
        if(body().reserve()==0){survey_.reason="RESOURCE_EXHAUSTED";break;}
    }
    survey_.end_step=body().step();survey_.end_cost=body().cost();survey_.end_r=body().reserve();
    survey_.end_known=int(known_count(paid_));
    // A denied/exhausted survey is not a completed named task. Settle the
    // existing physical phase via its original terminal operation only;
    // no future goal, guard clearing, refill, forced drop or second lease.
    if(!paid_.named_work_ready()){
        need(paid_.finish_named(),"survey unable to settle existing phase");
        stage_=Stage::Final;
    }
    survey_active_=false;
    const auto after=guide_->save(paid_);
    need(owner==body().owner()&&world==body().world()&&hand==hand_bytes()&&skill==skill_bytes()&&
         places==place_bytes()&&learned.save()==frozen&&after.size()==guide_proof.size()&&
         after.size()>=40&&std::equal(guide_proof.begin(),guide_proof.begin()+21,after.begin())&&
         std::equal(guide_proof.begin()+32,guide_proof.end()-8,after.begin()+32),
         "survey changed original private skills, names, guide evidence or owner");
    validate_survey();check_budget();return survey_;
}
void Session::validate_survey()const{
    using namespace survey_detail;
    need(!survey_active_&&survey_manager_bytes()<=1024,"unsettled/oversize survey lease");
    const auto& z=survey_;
    if(!z.used){
        need(!job_&&z.arm==-1&&!z.start_step&&!z.end_step&&!z.start_cost&&!z.end_cost&&!z.start_r&&!z.end_r&&
             !z.start_known&&!z.end_known&&!z.first&&z.reason.empty(),"unused survey lease memory mutated");
        return;
    }
    const auto& w=paid_.window();const auto now=int(known_count(paid_));
    need(automatic_&&guide_&&guided()&&place_count()==2&&w.opened&&w.finished&&
         (stage_==Stage::Ready||stage_==Stage::Final)&&z.arm>=0&&z.arm<=5&&survey_reason(z.reason)&&
         z.start_step==w.cut_step+w.paid_steps()&&z.start_cost==w.cut_cost+w.paid_cost()&&
         z.start_r==w.cut_r+w.net()&&z.start_r>0&&z.start_step<128&&
         z.steps()>=0&&z.steps()<=6&&z.end_step<=128&&z.cost()>=z.steps()&&z.cost()<=6*z.steps()&&
         z.end_r==z.start_r-z.cost()&&z.end_r>=0&&z.end_r<=128&&
         z.start_known>0&&z.start_known<=z.end_known&&z.end_known<=now&&now<=K&&
         (!z.first||point(*z.first))&&(!z.steps()||z.first.has_value())&&
         (z.first.has_value()||(!z.cost()&&!z.gain()))&&
         (z.reason!="STEP_CAP"||z.steps()==6)&&
         ((z.arm==0)==(z.reason=="B0_STAY"))&&
         (z.arm!=0||(!z.first&&!z.steps()&&!z.cost()&&!z.gain()))&&
         z.end_step<=body().step()&&z.end_cost<=body().cost()&&
         body().reserve()==z.end_r-(body().cost()-z.end_cost)&&
         (job_||(z.end_step==body().step()&&z.end_cost==body().cost()&&z.end_r==body().reserve()&&z.end_known==now)),
         "invalid persisted survey lease/actual paid cut");
    if(!job_&&stage_==Stage::Final)
        need(paid_.final()&&(paid_.blocked()||body().done()||body().reserve()==0),"survey final without actual native stop");
    if(stage_==Stage::Ready)need(!job_&&paid_.named_work_ready(),"survey or named phase inconsistent");
}
Bytes Session::save()const{
    validate_survey();
    auto product=save_product(); // untouched existing GLP1 validation/canonical serializer
    gnle7::Writer w;w.u32(SurveyMagic);w.u8(1);
    const auto& z=survey_;
    w.boolean(z.used);w.u8(z.used?std::uint8_t(z.arm):255);
    for(int v:{z.start_step,z.end_step,z.start_cost,z.end_cost,z.start_r,z.end_r,z.start_known,z.end_known})w.i32(v);
    w.boolean(bool(z.first));if(z.first){w.i32(z.first->x);w.i32(z.first->y);}
    str(w,z.reason);blob(w,product);
    w.u64(gnle7::checksum(w.bytes));need(w.bytes.size()<=WireLimit,"survey joint envelope cap");return w.bytes;
}
Session Session::load(const Bytes& raw,const std::string& expected,U owner,U world){
    need(raw.size()<=WireLimit&&raw.size()>=50,"research survey envelope size");
    gnle7::Reader r(raw);need(r.u32()==SurveyMagic&&r.u8()==1,"wrong survey lease envelope");
    SurveyOutcome z;z.used=r.boolean();auto arm=r.u8();need((z.used&&arm<=5)||(!z.used&&arm==255),"invalid survey arm token");
    z.arm=z.used?int(arm):-1;
    for(int*p:{&z.start_step,&z.end_step,&z.start_cost,&z.end_cost,&z.start_r,&z.end_r,&z.start_known,&z.end_known})*p=r.i32();
    if(r.boolean()){gnle8::Point p{r.i32(),r.i32()};need(survey_detail::point(p),"invalid saved survey destination");z.first=p;}
    z.reason=str(r);auto product=blob(r,WireLimit);
    need(r.pos+8==raw.size()&&r.u64()==gnle7::checksum(Bytes(raw.begin(),raw.end()-8)),"survey joint checksum");r.end();
    auto m=load_product(product,expected,owner,world); // strict original GLP1, no fallback
    m.survey_=std::move(z);m.opened_ready_=m.stage_==Stage::Ready&&!m.survey_.used;
    m.validate_survey();need(m.save()==raw,"noncanonical survey lease reopen");return m;
}

} // namespace gnle22b
