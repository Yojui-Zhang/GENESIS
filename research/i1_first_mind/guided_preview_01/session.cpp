#include "session.hpp"
#include "valid_label.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>

namespace guided01 {
gnle15::Result first_after_real_scout(gnle11::Carry&,gnle15::Learner&,const gnle15::Task&,const gnle15::Signals&);
namespace {
void need(bool b,const char* why){if(!b)throw std::runtime_error(why);}
using Body=gnle11::Carry; using P=gnle11::Point;
bool token(int x){return x==1||x==2;}
bool eq(P a,P b){return a.x==b.x&&a.y==b.y;}
bool inside(P p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
bool both(const Body& b){auto s=b.scene();return s.object_seen[0]&&s.object_seen[1];}
bool live(const Body& b){return !b.pending()&&!b.done()&&b.view().remaining>0;}
bool motion(gnle::Action a){return a==gnle::Action::Forward||a==gnle::Action::Right||a==gnle::Action::Left;}
// Learning receives only its own pre/post public observation, code, actual charge and
// native serial clock, including the independent exploration before user guidance.
struct RecordPrefix {
    gnle16::Skill& skill; const Hooks& out;
    std::optional<gnle15::OwnObs> before; int clock=-1,code=-1;
    Hooks hooks(){
        Hooks h=out;
        h.on_before=[this](const Body& b,gnle::Action a){
            need(!before,"interleaved exploration/guide receipt");
            before=gnle15::capture(b.view(),b.scene().body);clock=b.step();code=int(a);
            if(out.on_before)out.on_before(b,a);
        };
        h.on_paid=[this](const Body& b,const gnle11::Paid& r,P f){
            need(before&&b.step()==clock+1&&r.commit.step==clock&&int(r.commit.action)==code,
                 "nonconsecutive prefix");
            skill.observe(b.step(),*before,code,gnle15::capture(b.view(),b.scene().body),r.cost);
            before.reset();if(out.on_paid)out.on_paid(b,r,f);
        };return h;
    }
};
struct SliceBoundary{}; // thrown only by our PRE-begin hook; never after a commit.
}

Session Session::birth(const std::string& n,std::uint32_t seed,U owner,U world){
    need(label_ok(n)&&owner&&world,"INVALID_BIRTH_IDENTITY");
    // The optional world code generates terrain only. It does not assign a skill,
    // site, desired object, owner identity, action, or example outcome.
    gnle17::Individual p{Body::birth(seed,1,false,gnle3::law(0),owner,world),
        gnle15::Learner(owner,world),gnle16::Skill(owner,world),gnle17::Places(owner,world)};
    need(!p.body.step()&&!p.body.cost()&&!p.body.view().holding&&!p.hand.count()&&!p.hand.frozen()&&
         !p.skill.frozen()&&!p.skill.nodes()&&!p.places.count(),"nonblank birth");
    return Session(std::move(p),n);
}

std::size_t Session::extra_bytes()const{
    // Count in-object metadata and all dynamic string capacities conservatively,
    // including SSO storage a second time. Previous private allocations unchanged.
    return sizeof(Session)-sizeof(gnle17::Individual)+3+name_.capacity()+labels_[0].capacity()+labels_[1].capacity();
}

std::string Session::explore(unsigned n,const Hooks& out){
    if(!n||n>128)return "INVALID_BUDGET";
    if(paused_)return "IS_PAUSED";
    if(first_)return "GUIDE_ALREADY_ISSUED";
    auto& b=life_.body;
    if(!live(b))return "CLOCK_EXPIRED";
    RecordPrefix record{life_.skill,out,{},-1,-1};const auto h=record.hooks();
    unsigned paid=0;
    while(paid<n){
        if(b.step()>0&&both(b))return "EXPLORED";
        if(!live(b))return "CLOCK_EXPIRED";
        auto a=b.scout();
        // If a blank birth already sees the two tokens AND reference, the
        // original scout correctly needs no route. A single actual public
        // right turn samples another local view, rather than claiming a free exploration.
        if(!a&&!b.step()&&b.ready())a=gnle::Action::Right;
        if(!a)return "UNKNOWN_OBJECTS";
        need(motion(*a),"frontier yielded nonmotion");
        gnle12::paid_action(b,*a,h);++paid;
    }
    return !live(b)?"CLOCK_EXPIRED":(both(b)?"EXPLORED":"EXPLORING");
}

std::string Session::guide(int id,const Hooks& out){
    if(!token(id))return "INVALID_OBJECT";
    if(first_)return "GUIDE_ALREADY_ISSUED";
    if(paused_)return "IS_PAUSED";
    auto& b=life_.body;
    if(!live(b))return "CLOCK_EXPIRED";
    if(b.step()==0||!both(b)||b.view().holding)return "EXPLORATION_REQUIRED";
    first_=id; // Record the *single* real authorization, including a failed guide.
    gnle15::Task task{};task.first=id;
    // Fixed opportunity, not a seed-conditioned site or choice tuned to outcome.
    // Both training contexts try code 3 first; actual effects/no-effects drive learning.
    task.site={0u,0u};task.cold={3,3,3,3};
    RecordPrefix record{life_.skill,out,{},-1,-1};gnle15::Signals sinks;sinks.native=record.hooks();
    auto r=first_after_real_scout(b,life_.hand,task,sinks);
    need(!record.before&&!b.pending(),"unterminated guidance commitment");
    if(!r.placed)return r.status;
    const auto scene=b.scene();
    need(life_.hand.frozen()&&!b.view().holding&&scene.object_seen[id-1]&&b.item_at(scene.object[id-1])==id,
         "unconfirmed physical first transfer");
    const bool supported=life_.skill.freeze({id,scene.object[id-1]});
    if(!supported)return "SKILL_UNSUPPORTED";
    form_pair();return "GUIDED";
}
void Session::form_pair(){
    need(!pair_&&!life_.places.count(),"former place memory is not replaceable");
    if(!learn_ok())return;
    gnle16::Signals sink;
    sink.guided.native.on_sites=[this](int ordinal,int id,U,const std::vector<P>& pool,std::optional<P>){
        need(ordinal==2&&id==3-first_,"wrong observed pool");
        // Ordinary two first distinct entries of the *whole* canonical y-major
        // existing reachable, personally observed empty, nonstation pool; no hidden world.
        pair_=gnle17::select_places(pool,0u,0u,life_.body.owner(),life_.body.world());
    };
    // GNLE16 kind=1 is a read-only actor-map qualification, not T2 pre-positioning.
    (void)gnle16::prepare(life_.body,first_,1,0u,life_.hand,sink);
}
std::string Session::teach(int where,const std::string& label){
    if(!label_ok(label))return "INVALID_NAME";
    if(where<0||where>1)return "INVALID_PLACE";
    if(!learn_ok())return "NO_SKILL";
    if(!pair_)return "NO_LEGAL_PLACES";
    if(active_.object)return "WORK_ACTIVE";
    auto& b=life_.body;
    // No renaming or reassignment: stable code is the actual teaching receipt
    // number, independent of visible P1/P2 index, never an unverified text hash.
    for(unsigned i=0;i<life_.places.count();++i)if(labels_[i]==label){
        auto dst=life_.places.resolve(b.owner(),b.world(),{1,i+1,true});
        return dst&&eq(dst->dest,pair_->at[unsigned(where)])?"DUPLICATE_NAME":"NAME_CONFLICT";
    }
    if(life_.places.count()>=2)return "PLACE_LIMIT";
    const auto here=b.item_at(pair_->at[unsigned(where)]);
    if(!here||*here)return "PLACE_NOT_EMPTY";
    unsigned k=life_.places.count();
    auto ans=life_.places.teach(b.owner(),b.world(),k+1,where,*pair_,k+1);
    if(ans!=gnle17::PlaceStatus::Added)return "NAME_CONFLICT";
    labels_[k]=label;return "TAUGHT";
}
std::string Session::deliver(int id,const std::string& label){
    if(!token(id))return "INVALID_OBJECT";
    if(!label_ok(label))return "INVALID_NAME";
    if(active_.object)return "WORK_ACTIVE";
    if(!learn_ok())return "NO_SKILL";
    auto& b=life_.body;
    unsigned index=0;while(index<life_.places.count()&&labels_[index]!=label)++index;
    if(index>=life_.places.count())return "UNKNOWN_NAME";
    int code=int(index+1);
    auto g=gnle17::personal_goal(life_.places,b.owner(),b.world(),{id,std::uint32_t(code),true});
    if(!g)return "UNKNOWN_NAME";
    const auto at=b.item_at(g->dest);
    if(!at)return "UNKNOWN_LOCATION";
    if(*at&&*at!=id)return "PLACE_OCCUPIED";
    if(b.pending()||b.view().holding)return "UNSETTLED_BODY";
    const auto scene=b.scene();if(!scene.object_seen[id-1])return "UNKNOWN_OBJECT";
    if(*at!=id&&!live(b))return "CLOCK_EXPIRED";
    active_={id,code,b.step(),b.cost()};return "AUTHORIZED";
}
std::string Session::run(unsigned n,const Hooks& out){
    if(!n||n>128)return "INVALID_BUDGET";
    if(!active_.object)return "NO_ACTIVE_WORK";
    if(paused_)return "IS_PAUSED";
    auto& b=life_.body;const int start=b.step();
    auto g=gnle17::personal_goal(life_.places,b.owner(),b.world(),{active_.object,std::uint32_t(active_.code),true});
    need(g.has_value()&&learn_ok()&&!b.pending(),"invalid active work");
    gnle16::Signals s;s.guided.native=out;
    s.guided.native.on_before=[&](const Body& c,gnle::Action a){
        if(unsigned(c.step()-start)>=n)throw SliceBoundary{}; // no begin, receipt or fee
        if(out.on_before)out.on_before(c,a);
    };
    gnle16::Outcome r;
    try{
        // Same unmodified learned B34 (arm 4). Chooser sees ONLY own local
        // map/hand and requested final relation; its B34 path ignores cursor.
        r=gnle16::run_arm(b,*g,life_.skill,life_.hand,4,s);
    }catch(const SliceBoundary&){
        need(!b.pending()&&b.step()==start+int(n),"unsafe slice boundary");return "RUNNING";
    }
    // The only completion path is the learned arm's claim AND current physical
    // target as witnessed in the maintained map (checked independently in acceptance).
    const bool physical=!b.view().holding&&b.item_at(g->dest)==g->token;
    if(r.claim&&(!r.physical||!physical))throw std::logic_error("false completion STOP");
    // An unchanged, already-fulfilled repeat is a free confirmation, not a
    // second historical transport. Preserve the previous *actual* start/end
    // and charge. Thus the post-work checkpoint survives a passive recheck byte for byte.
    if(r.claim&&physical&&result_==1&&last_.object==active_.object&&last_.code==active_.code&&
       active_.begin==b.step()&&active_.cost==b.cost()&&end_==b.step()&&endcost_==b.cost()){
        active_={};return "DONE";
    }
    last_=active_;active_={};end_=b.step();endcost_=b.cost();result_=(r.claim&&physical)?1:2;
    return result_==1?"DONE":std::string(r.status);
}
std::string Session::pause(){if(life_.body.pending())return "UNSETTLED_BODY";paused_=true;return "PAUSED";}
std::string Session::resume(){if(life_.body.pending())return "UNSETTLED_BODY";paused_=false;return "RESUMED";}
std::string Session::why()const{
    if(active_.object||last_.object){
        const auto& j=active_.object?active_:last_;
        const std::string evidence="這是使用者指定的物件 "+std::to_string(j.object)+" 與本人第 "+std::to_string(j.code)+
            " 筆地點記憶「"+labels_[unsigned(j.code-1)]+"」；搬運技能有 "+std::to_string(life_.skill.nodes())+
            " 個來源可追溯的節點。";
        if(active_.object)return evidence+"目前從當下的手、身體位置及已知地圖決定動作。";
        return evidence+"最近工作"+(result_==1?"已實際到位":"未完成")+"；累計該次 "+
            std::to_string(end_-j.begin)+" 步、成本 "+std::to_string(endcost_-j.cost)+"。";
    }
    if(first_)return "首次引導已授權；實際保留 "+std::to_string(life_.hand.count())+" 筆手部操作經驗，目前沒有外部搬運要求。";
    return "尚未取得引導技能或搬運授權；探索只使用本人可觀測的地圖。";
}


namespace {
constexpr std::size_t MaxFile=16*1024;
constexpr int MaxCost=128*6;
void name_out(gnle7::Writer& w,const std::string& n){
    need(n.size()<=48,"NAME_TOO_LONG");w.u8(std::uint8_t(n.size()));
    for(unsigned char c:n)w.u8(c);
}
std::string name_in(gnle7::Reader& r){
    unsigned n=r.u8();need(n<=48,"NAME_TOO_LONG");auto bytes=r.blob(n);
    return std::string(bytes.begin(),bytes.end());
}
int charge_in(gnle7::Reader& r){auto v=r.u32();need(v<=MaxCost,"INVALID_COST");return int(v);}
bool possible_clock(int a,int ca,int b,int cb){
    return a>=0&&b>=a&&b<=128&&ca>=0&&cb>=ca&&cb<=MaxCost&&cb-ca>=b-a&&cb-ca<=6*(b-a);
}
}

void Session::validate()const{
    const auto& b=life_.body;const auto o=b.owner(),w=b.world();
    need(o&&w&&label_ok(name_)&&!b.pending(),"INVALID_STABLE_CUT");
    need(life_.hand.frozen()&&life_.skill.frozen()&&token(first_),"SAVE_REQUIRES_GUIDED_CUT");
    // This preview deliberately does not save an ACTIVE paid carry midway through
    // its route. The original native codec *does* verify held identity/origin on
    // a terminal exhausted cut; such a cut remains viewable without refilling.
    need(!b.view().holding||(!active_.object&&b.done()),"SAVE_HELD_ACTIVE");
    need(extra_bytes()+gnle17::integration_bytes()<=2048&&extra_bytes()+gnle17::reserve_private(life_)<=65536,
         "PRIVATE_BUDGET");
    const auto raw=life_.skill.save();const int k=raw.at(22); // pinned GS16 witness count
    need(k>0&&k<=128&&raw.at(26u+4u*unsigned(k))==first_,"GUIDE_RECEIPT_MISMATCH");
    int initial_cost=0;for(int j=0;j<k;++j)initial_cost+=raw.at(26u+4u*unsigned(j))>>4;
    need(possible_clock(0,0,k,initial_cost)&&possible_clock(k,initial_cost,b.step(),b.cost()),
         "DETACHED_GUIDE_HISTORY");
    unsigned n=life_.places.count();need(n<=2&&(!n||bool(pair_)),"INVALID_NAMES");
    if(pair_){
        need(learn_ok()&&pair_->owner==o&&pair_->world==w&&!eq(pair_->at[0],pair_->at[1]),"INVALID_PLACE_PAIR");
        auto map=b.actor_bytes();constexpr int side=gnle11::CarryOwn::N;
        for(P p:pair_->at){
            need(inside(p),"PLACE_OUTSIDE_OWN_MAP");
            std::size_t at=62+4u*std::size_t((p.y+side/2)*side+p.x+side/2);
            need(map.at(at)==1&&map.at(at+1)==0&&bool(b.item_at(p)),"PLACE_NOT_OBSERVED_FLOOR");
        }
    }
    const auto names=life_.places.save();
    for(unsigned j=0;j<2;++j){
        if(j>=n){need(labels_[j].empty(),"UNBOUND_NAME");continue;}
        need(label_ok(labels_[j])&&(!j||labels_[j]!=labels_[0]),"INVALID_NAME");
        const auto actual=life_.places.resolve(o,w,{1,j+1,true});const auto cand=names.at(22+9*j+6);
        need(actual&&cand<2&&eq(actual->dest,pair_->at[cand]),"NAME_BINDING_MISMATCH");
    }
    auto valid_job=[&](const Job& j){
        if(!j.object)return !j.code&&!j.begin&&!j.cost;
        return learn_ok()&&token(j.object)&&j.code>=1&&j.code<=int(n)&&
               possible_clock(k,initial_cost,j.begin,j.cost)&&possible_clock(j.begin,j.cost,b.step(),b.cost());
    };
    need(valid_job(active_)&&valid_job(last_),"INVALID_WORK");
    int cut=k,cutcost=initial_cost;
    if(last_.object){
        need((result_==1||result_==2)&&possible_clock(last_.begin,last_.cost,end_,endcost_)&&
             possible_clock(end_,endcost_,b.step(),b.cost()),"INVALID_OUTCOME");
        if(result_==1&&end_==b.step()){
            const auto goal=gnle17::personal_goal(life_.places,o,w,{last_.object,std::uint32_t(last_.code),true});
            need(goal&&!b.view().holding&&b.item_at(goal->dest)==last_.object,"FALSE_SAVED_COMPLETION");
        }
        cut=end_;cutcost=endcost_;
    }else need(!result_&&!end_&&!endcost_,"OUTCOME_WITHOUT_REQUEST");
    if(active_.object)need(active_.begin==cut&&active_.cost==cutcost,"DETACHED_CURRENT_WORK");
    else need(b.step()==cut&&b.cost()==cutcost,"UNACCOUNTED_WORLD_CHANGE");
}

Bytes Session::save()const{
    validate();
    auto im=gnle17::snapshot(life_,{}); // extracts the five unchanged original components, NO GMDEV1 stage in new format
    gnle7::Writer w;
    for(char c:std::string("GMGUIDE1"))w.u8(std::uint8_t(c));
    w.u8(1);w.u64(im.owner);w.u64(im.world);name_out(w,name_);
    w.u8(std::uint8_t(first_));w.boolean(paused_);
    w.u8(std::uint8_t(active_.object));w.u8(std::uint8_t(active_.code));w.u8(std::uint8_t(active_.begin));w.u32(std::uint32_t(active_.cost));
    w.u8(std::uint8_t(last_.object));w.u8(std::uint8_t(last_.code));w.u8(std::uint8_t(result_));
    w.u8(std::uint8_t(last_.begin));w.u8(std::uint8_t(end_));w.u32(std::uint32_t(last_.cost));w.u32(std::uint32_t(endcost_));
    w.u8(std::uint8_t(life_.body.step()));w.u32(std::uint32_t(life_.body.cost()));
    for(const auto& name:labels_)name_out(w,name);
    w.boolean(bool(pair_));if(pair_)for(P p:pair_->at){w.u8(std::uint8_t(p.x+12));w.u8(std::uint8_t(p.y+12));}
    for(const auto& part:im.part){need(!part.empty()&&w.bytes.size()+4+part.size()+8<=MaxFile,"FILE_BUDGET");
        w.u32(std::uint32_t(part.size()));w.blob(part);}
    w.u64(gnle7::checksum(w.bytes));return std::move(w.bytes);
}
Session Session::load(const Bytes& bytes,const std::string& expected,U owner,U world){
    need(label_ok(expected)&&owner&&world,"EXPECTED_IDENTITY_REQUIRED");
    need(bytes.size()>=96&&bytes.size()<=MaxFile,"FILE_SIZE");
    gnle7::Reader r(bytes);
    for(char c:std::string("GMGUIDE1"))need(r.u8()==std::uint8_t(c),"FILE_TYPE");
    need(r.u8()==1,"FILE_VERSION");
    U o=r.u64(),v=r.u64();
    const std::string display=name_in(r);
    need(o==owner&&v==world&&display==expected,"FOREIGN_IDENTITY");
    const int first=r.u8();const bool paused=r.boolean();Job active{},last{};
    active.object=r.u8();active.code=r.u8();active.begin=r.u8();active.cost=charge_in(r);
    last.object=r.u8();last.code=r.u8();const int result=r.u8();
    last.begin=r.u8();const int end=r.u8();last.cost=charge_in(r);const int endcost=charge_in(r);
    const int step=r.u8();const int cost=charge_in(r);
    std::array<std::string,2> labels;for(auto& label:labels)label=name_in(r);
    std::optional<gnle17::Candidates> pair;
    if(r.boolean()){
        pair=gnle17::Candidates{};pair->owner=o;pair->world=v;
        for(auto& p:pair->at){p.x=int(r.u8())-12;p.y=int(r.u8())-12;need(inside(p),"PLACE_OUTSIDE_MAP");}
    }
    gnle17::Image im{o,v,{},{}};
    constexpr std::array<std::size_t,5> bounds={Body::WorldWireLimit,Body::ActorWireLimit,
        gnle15::Learner::WireCap,gnle16::Skill::WireCap,gnle17::Places::WireCap};
    for(unsigned j=0;j<5;++j){
        auto length=r.u32();need(length&&length<=bounds[j],"COMPONENT_LENGTH");im.part[j]=r.blob(length);
    }
    auto h=r.u64();r.end();need(h==gnle7::checksum(Bytes(bytes.begin(),bytes.end()-8)),"CORRUPT_SAVE");
    // Direct native readers validate owner, world, public map/pose/hand/clock,
    // genuine frozen evidence, skill and teaching records. Never call birth,
    // observe/teach/freeze, a fixture or a candidate policy while opening.
    Session s(gnle17::open(im),display);
    s.first_=first;s.paused_=paused;s.active_=active;s.last_=last;s.result_=result;
    s.end_=end;s.endcost_=endcost;s.labels_=std::move(labels);s.pair_=pair;
    need(s.life_.body.step()==step&&s.life_.body.cost()==cost,"DETACHED_CLOCK");
    need(s.save()==bytes,"NONCANONICAL_SAVE");
    return s;
}
} // namespace guided01

