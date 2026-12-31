#include "life.hpp"
#include <algorithm>
#include <stdexcept>
#include <utility>

namespace gnle11 {
namespace {
using gnle7::Bytes; using gnle7::Reader; using gnle7::Writer;
using gnle8::OwnScene; using gnle8::PublicObs; using gnle8::PublicCommit; using gnle::Action;
const Bytes Magic{'G','M','L','I','F','E','1'};
constexpr std::size_t MaskAt=7+4+8+8+8;
constexpr int H=128;
void need(bool b,const char* why){if(!b)throw std::logic_error(why);}
bool id(int v){return v==1||v==2;}
bool hand(int v){return v==0||id(v);}
bool eq(Point a,Point b){return a.x==b.x&&a.y==b.y;}
bool eq(const OwnScene& a,const OwnScene& b){
    return eq(a.object[0],b.object[0])&&eq(a.object[1],b.object[1])&&eq(a.station,b.station)&&
      eq(a.body,b.body)&&a.heading==b.heading&&a.object_seen==b.object_seen&&
      a.station_seen==b.station_seen&&a.reference_station==b.reference_station;
}
bool eq(const Request& a,const Request& b){
    return a.owner==b.owner&&a.world==b.world&&a.word==b.word&&a.number==b.number&&
      a.step==b.step&&a.cost==b.cost&&a.observation==b.observation&&eq(a.scene,b.scene);
}
bool eq(const PublicCommit& a,const PublicCommit& b){
    return a.owner==b.owner&&a.world==b.world&&a.step==b.step&&a.observation==b.observation&&a.action==b.action;
}
void clock_ok(int t,int c){need(t>=0&&t<=H&&c>=t&&c<=6*t,"invalid native tick or accumulated expense");}
void later(int t,int c,int u,int d){
    clock_ok(t,c);clock_ok(u,d);need(u>=t&&d-c>=u-t&&d-c<=6*(u-t),"nonmonotone native history");
}
void coords(Point p){need(p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12,"own relative coordinate outside board");}
void frame(const OwnScene& s,int ref){
    coords(s.object[0]);coords(s.object[1]);coords(s.body);coords(s.station);
    need(id(ref)&&s.reference_station==ref&&s.heading>=0&&s.heading<4,"own cue frame/reference");
    need(!s.object_seen[0]||!s.object_seen[1]||!eq(s.object[0],s.object[1]),"incompatible seen tokens");
}
void wpoint(Writer& w,Point p){w.i32(p.x);w.i32(p.y);}
Point rpoint(Reader& r){Point p{r.i32(),r.i32()};coords(p);return p;}
void wscene(Writer& w,const OwnScene& s){
    wpoint(w,s.object[0]);wpoint(w,s.object[1]);wpoint(w,s.station);wpoint(w,s.body);
    w.i32(s.heading);w.boolean(s.object_seen[0]);w.boolean(s.object_seen[1]);
    w.boolean(s.station_seen);w.i32(s.reference_station);
}
OwnScene rscene(Reader& r){
    OwnScene s{};s.object[0]=rpoint(r);s.object[1]=rpoint(r);s.station=rpoint(r);s.body=rpoint(r);
    s.heading=r.i32();s.object_seen[0]=r.boolean();s.object_seen[1]=r.boolean();
    s.station_seen=r.boolean();s.reference_station=r.i32();frame(s,s.reference_station);return s;
}
void wrequest(Writer& w,const Request& a){
    w.u64(a.owner);w.u64(a.world);w.u64(a.word);w.i32(a.number);w.i32(a.step);w.i32(a.cost);
    w.u64(a.observation);wscene(w,a.scene);
}
Request rrequest(Reader& r){
    Request a{};a.owner=r.u64();a.world=r.u64();a.word=r.u64();a.number=r.i32();
    a.step=r.i32();a.cost=r.i32();a.observation=r.u64();a.scene=rscene(r);return a;
}
void wtouch(Writer& w,const Touch& t){
    w.boolean(t.present);if(!t.present)return;
    w.i32(t.step);w.i32(t.cost_before);w.i32(t.total);w.u64(t.pre);w.u64(t.post);
    w.i32(t.old_hand);w.i32(t.new_hand);w.i32(t.old_front);w.i32(t.new_front);
    w.i32(t.old_wall);w.i32(t.new_wall);w.i32(t.old_station);w.i32(t.new_station);
    w.boolean(t.transferred);w.i32(t.id);
}
Touch rtouch(Reader& r){
    Touch t{};t.present=r.boolean();if(!t.present)return t;
    t.step=r.i32();t.cost_before=r.i32();t.total=r.i32();t.pre=r.u64();t.post=r.u64();
    t.old_hand=r.i32();t.new_hand=r.i32();t.old_front=r.i32();t.new_front=r.i32();
    t.old_wall=r.i32();t.new_wall=r.i32();t.old_station=r.i32();t.new_station=r.i32();
    t.transferred=r.boolean();t.id=r.i32();return t;
}
void valid_touch(const Touch& t,Action a){
    if(!t.present)return;
    clock_ok(t.step,t.cost_before);need(t.step<H&&t.total==t.cost_before+1,"Pick/Drop must be one real paid step");
    need(hand(t.old_hand)&&hand(t.new_hand)&&hand(t.old_front)&&hand(t.new_front)&&
       t.old_wall>=-1&&t.old_wall<=1&&t.old_wall==t.new_wall&&
       hand(t.old_station)&&t.old_station==t.new_station,"invalid unchanged front geometry");
    bool transfer=false;int token=0;
    if(a==Action::Pick){transfer=t.old_hand==0&&t.old_wall==0&&id(t.old_front);token=t.old_front;}
    else {need(a==Action::Drop,"not a hand operation");
          transfer=id(t.old_hand)&&t.old_wall==0&&!t.old_front;token=t.old_hand;
          need(!t.old_station,"life only permits neutral nonstation Drop");}
    need(t.transferred==transfer&&t.id==(transfer?token:0),"unwitnessed or lost transfer");
    need(t.new_hand==(transfer?(a==Action::Pick?token:0):t.old_hand)&&
         t.new_front==(transfer?(a==Action::Pick?0:token):t.old_front),"front/hand conservation");
}
Touch witnessed(const PublicObs& pre,int old_cost,const Paid& p){
    const auto& a=pre.cells[17];const auto& z=p.next.cells[17];const bool pick=p.commit.action==Action::Pick;
    Touch t{};t.present=true;t.step=p.commit.step;t.cost_before=old_cost;t.total=p.total;
    t.pre=gnle8::public_hash(pre);t.post=gnle8::public_hash(p.next);
    t.old_hand=pre.holding;t.new_hand=p.next.holding;t.old_front=a.object;t.new_front=z.object;
    t.old_wall=a.wall;t.new_wall=z.wall;t.old_station=a.station;t.new_station=z.station;
    t.transferred=pick?p.picked:p.dropped;t.id=pick?p.picked_id:p.dropped_id;
    need(pre.dir==p.next.dir&&pre.initial_dir==p.next.initial_dir&&pre.reference==p.next.reference&&
         !p.moved&&p.cost==1,"unsettled hand proof");valid_touch(t,p.commit.action);return t;
}
void wlesson(Writer& w,const Lesson& e){
    wrequest(w,e.request);w.boolean(e.received);w.i32(e.point);wtouch(w,e.pick);
    w.i32(e.end_step);w.i32(e.end_cost);w.boolean(e.confirmed);w.u8(e.before);w.u8(e.after);
}
Lesson rlesson(Reader& r){
    Lesson e{};e.request=rrequest(r);e.received=r.boolean();e.point=r.i32();e.pick=rtouch(r);
    e.end_step=r.i32();e.end_cost=r.i32();e.confirmed=r.boolean();e.before=r.u8();e.after=r.u8();return e;
}
void wdecision(Writer& w,const Decision& d){
    w.i32(d.phase);w.i32(d.prefix);w.i32(d.step);w.i32(d.cost);w.i32(d.choice);w.i32(d.holding);
    w.boolean(d.live);w.boolean(d.terminal);w.u8(d.mask);w.u64(d.observation);wscene(w,d.scene);
}
Decision rdecision(Reader& r){
    Decision d{};d.phase=r.i32();d.prefix=r.i32();d.step=r.i32();d.cost=r.i32();d.choice=r.i32();
    d.holding=r.i32();d.live=r.boolean();d.terminal=r.boolean();d.mask=r.u8();d.observation=r.u64();d.scene=rscene(r);return d;
}
void wrel(Writer& w,const Relocation& m){
    w.i32(m.phase);w.i32(m.start_step);w.i32(m.start_cost);w.i32(m.end_step);w.i32(m.end_cost);w.i32(m.id);
    w.boolean(m.origin_seen);w.boolean(m.selected);w.boolean(m.changed);wpoint(w,m.origin);wpoint(w,m.site);
    wtouch(w,m.drop);wscene(w,m.after);w.u64(m.observation);
}
Relocation rrel(Reader& r){
    Relocation m{};m.phase=r.i32();m.start_step=r.i32();m.start_cost=r.i32();
    m.end_step=r.i32();m.end_cost=r.i32();m.id=r.i32();
    m.origin_seen=r.boolean();m.selected=r.boolean();m.changed=r.boolean();m.origin=rpoint(r);
    m.site=rpoint(r);m.drop=rtouch(r);m.after=rscene(r);m.observation=r.u64();return m;
}
bool matched(const Lesson& e){return e.received&&id(e.point)&&e.pick.present&&e.pick.transferred&&e.pick.id==e.point;}
bool apply_record(gnle8::Meaning& m,const Lesson& e){
    return m.teach(e.request.word,e.request.scene,e.point,e.pick.transferred?e.pick.id:0,matched(e));
}
bool eligible(const gnle8::OwnScene& s,bool terminal,int holding){
    return !terminal&&!holding&&gnle8::complete(s);
}
int explicit_rule(const std::array<Lesson,2>& es,int n,const OwnScene& cue){
    if(!gnle8::complete(cue)||gnle8::distance_tie(cue))return 0;
    int answer=0;bool have=false;
    for(unsigned h=0;h<6;++h){
        bool retained=true;for(int i=0;i<n;++i)if(es[i].confirmed){
            have=true;int a=gnle8::referent(es[i].request.scene,h);if(a&&a!=es[i].point)retained=false;
        }
        if(!retained)continue;
        int a=gnle8::referent(cue,h);if(!a||(answer&&answer!=a))return 0;answer=a;
    }
    return have?answer:0;
}
bool checksum_ok(const Bytes& b){
    if(b.size()<8||b.size()>Life::JointLimit)return false;
    const std::size_t n=b.size()-8;std::uint64_t got=0;
    for(unsigned j=0;j<8;++j)got|=std::uint64_t(b[n+j])<<(8*j);
    return got==gnle7::checksum(Bytes(b.begin(),b.begin()+n));
}
} // local

Life::Life(Carry&& c,std::uint64_t w):carry_(std::move(c)),word_(w){
    need(word_&&carry_.owner()&&carry_.world()&&id(carry_.view().reference),"life bindings");
    need(own_bytes()<=OwnerLimit,"logical owner cap");
}
Life::Ptr Life::birth(Carry&& c,std::uint64_t w){
    need(c.step()==0&&c.cost()==0&&!c.pending()&&!c.done()&&!c.view().holding,"birth requires genuine fresh physical world");
    Ptr p(new Life(std::move(c),w));need(p->knowledge_.records()==0&&p->knowledge_.mask(w)==63&&
       p->knowledge_.confirmed(w)==0&&!p->knowledge_.predict(w,p->carry_.scene()),"birth is not blank");
    return p;
}
std::size_t Life::own_bytes() const{
    // Logical bound: 24KiB includes own navigation/map/codec; counting sizeof(Life)
    // again conservatively includes fixed live map too. Cognition-side scratch includes
    // comparison/prefix rebuild and both bounded copies of the compact cognition region.
    // External joint/evaluator authority media, process and audit output are not actor memory.
    return Carry::ActorBudget+sizeof(*this)+2*sizeof(gnle8::Meaning)+2*4096+2048;
}
const Lesson& Life::lesson(int i) const{need(i>=0&&i<nl_,"no such opportunity");return lessons_[i];}
const Decision& Life::decision(int i) const{need(i>=0&&i<nd_,"no such judgment");return decisions_[i];}
const Relocation& Life::relocation(int i) const{need(i>=0&&i<nr_,"no such relocation");return moves_[i];}
void Life::active() const{need(!paused_&&!reopen_&&!action_&&!carry_.pending(),"life paused, awaits actual restore, or pending");}
void Life::resume(){need(!reopen_&&!action_&&!carry_.pending()&&stage_<7,"life requires fresh open or is closed");paused_=false;}
bool Life::can_decide() const{
    return carry_.ready()||carry_.done()||carry_.view().holding||!carry_.scout();
}
int Life::judge(){
    active();need((stage_==0||stage_==3||stage_==6)&&nd_==stage_/3&&can_decide(),"not at a real settled judgment");
    Decision d{};d.phase=stage_;d.prefix=nl_;d.step=carry_.step();d.cost=carry_.cost();d.scene=carry_.scene();
    d.observation=gnle8::public_hash(carry_.view());d.holding=carry_.view().holding;d.terminal=carry_.done();
    d.live=eligible(d.scene,d.terminal,d.holding);d.mask=knowledge_.mask(word_);
    d.choice=d.live?knowledge_.predict(word_,d.scene):0;
    need(stage_||d.choice==0,"blank life cannot have learned an answer");decisions_[nd_++]=d;
    if(stage_!=6)++stage_;
    return d.choice;
}
Request Life::ask(){
    active();need((stage_==1||stage_==4)&&!asked_&&nl_==(stage_-1)/3,"teacher opportunity already used or unissued");
    Request q{};q.owner=carry_.owner();q.world=carry_.world();q.word=word_;q.number=nl_+1;
    q.step=carry_.step();q.cost=carry_.cost();q.observation=gnle8::public_hash(carry_.view());q.scene=carry_.scene();
    in_={};in_.request=q;asked_=true;answered_=false;return q;
}
void Life::reply(const Reply& r){
    active();need(asked_&&!answered_&&eq(in_.request,r.request)&&hand(r.point),"foreign, stale, repeated or invalid teacher response");
    in_.received=true;in_.point=r.point;answered_=true;
}
void Life::waive(){active();need(asked_&&!answered_,"no unresolved opportunity");answered_=true;}
std::optional<Action> Life::permitted() const{
    if(carry_.done())return {};
    if(stage_==0||stage_==3||(stage_==6&&nd_==2)){
        if(carry_.ready()||carry_.view().holding)return {};
        return carry_.scout();
    }
    if(stage_==1||stage_==4){
        if(!asked_||!answered_||!in_.received||!id(in_.point)||in_.pick.present||
           !gnle8::complete(in_.request.scene)||gnle8::distance_tie(in_.request.scene)||carry_.view().holding)return {};
        return carry_.pursue(in_.point);
    }
    if(stage_==2||stage_==5){
        if(!relocating_)return {};
        if(move_.selected&&!move_.drop.present&&carry_.view().holding==move_.id)return carry_.place(move_.site);
        if(move_.drop.transferred&&!carry_.ready()&&!carry_.view().holding)return carry_.scout();
        return {};
    }
    if(stage_==6&&nd_==3&&!held_.present&&id(decisions_[2].choice)&&!carry_.view().holding)
        return carry_.pursue(decisions_[2].choice);
    return {};
}
PublicCommit Life::begin(Action a){
    active();const auto next=permitted();need(next&&*next==a&&a!=Action::Stop,"not the registered goal-blind next action");
    old_=carry_.view();old_cost_=carry_.cost();commit_=carry_.begin(a);action_=true;
    need(commit_.owner==carry_.owner()&&commit_.world==carry_.world()&&commit_.step==H-old_.remaining&&
         commit_.observation==gnle8::public_hash(old_)&&commit_.action==a,"action/owner/public prestate mismatch");
    return commit_;
}
Paid Life::finish(){
    need(!paused_&&!reopen_&&action_&&carry_.pending(),"no pending paid action");
    const Paid p=carry_.finish();
    need(eq(p.commit,commit_)&&p.next.remaining==old_.remaining-1&&carry_.step()==commit_.step+1&&
         p.cost>=1&&p.cost<=6&&p.total==old_cost_+p.cost&&p.total==carry_.cost()&&
         gnle8::public_hash(p.next)==gnle8::public_hash(carry_.view())&&p.halted==carry_.done(),
         "paid state or owner/world does not follow commit");
    if(p.commit.action==Action::Pick){
        Touch t=witnessed(old_,old_cost_,p);
        if(stage_==1||stage_==4){need(!in_.pick.present,"second Pick in one teaching opportunity");in_.pick=t;}
        else{need(stage_==6&&nd_==3&&!held_.present,"unexpected withdrawal Pick");held_=t;}
    }else if(p.commit.action==Action::Drop){
        need((stage_==2||stage_==5)&&move_.selected&&!move_.drop.present,"unregistered relocation Drop");
        const auto s=carry_.scene();constexpr int dx[]{0,1,0,-1},dy[]{-1,0,1,0};
        const Point front{s.body.x+dx[s.heading],s.body.y+dy[s.heading]};
        need(eq(front,move_.site),"Drop did not address frozen neutral site");
        move_.drop=witnessed(old_,old_cost_,p);
    }
    action_=false;old_={};commit_={};old_cost_=0;return p;
}
void Life::finish_lesson(){
    active();need((stage_==1||stage_==4)&&asked_&&answered_&&nl_<2&&!permitted(),"unsettled teacher or legal first transfer still available");
    in_.end_step=carry_.step();in_.end_cost=carry_.cost();in_.before=knowledge_.mask(word_);
    in_.confirmed=apply_record(knowledge_,in_);in_.after=knowledge_.mask(word_);
    lessons_[nl_++]=in_;asked_=false;answered_=false;in_={};++stage_;
}
std::optional<Point> Life::start_relocation(std::uint64_t draw){
    active();need((stage_==2||stage_==5)&&!relocating_&&nr_==(stage_-2)/3&&nl_==nr_+1,"wrong or repeated relocation");
    move_={};move_.phase=stage_;move_.start_step=carry_.step();move_.start_cost=carry_.cost();
    const auto& l=lessons_[nl_-1];
    if(l.pick.transferred){
        need(carry_.view().holding==l.pick.id,"lost newly held token");
        move_.id=l.pick.id;const auto origin=carry_.held_origin();need(bool(origin),"held token lacks actual origin");
        move_.origin=*origin;move_.origin_seen=true;
        if(!carry_.done()){const auto s=carry_.choose_drop(draw);if(s){
            need(!eq(*s,*origin),"neutral implementation returned original site");
            move_.site=*s;move_.selected=true;
        }}
    }
    relocating_=true;return move_.selected?std::optional<Point>(move_.site):std::nullopt;
}
void Life::finish_relocation(){
    active();need((stage_==2||stage_==5)&&relocating_&&nr_<2&&!permitted(),"neutral movement or fresh observation outstanding");
    move_.end_step=carry_.step();move_.end_cost=carry_.cost();move_.after=carry_.scene();
    move_.observation=gnle8::public_hash(carry_.view());
    if(move_.drop.transferred){
        need(move_.selected&&id(move_.id)&&move_.drop.id==move_.id&&!carry_.view().holding&&
             !eq(move_.site,move_.origin),"paid neutral transfer mismatch");
        const auto old=carry_.item_at(move_.origin),here=carry_.item_at(move_.site);
        need(old&&*old==0&&here&&*here==move_.id,"new or previous public site not refreshed from operation");
        move_.changed=move_.after.object_seen[move_.id-1]&&eq(move_.after.object[move_.id-1],move_.site);
    }
    moves_[nr_++]=move_;move_={};relocating_=false;++stage_;
    if(stage_==3){paused_=true;reopen_=true;}
}
int Life::baseline(int b) const{
    need(stage_==6&&nd_==2&&!action_&&!carry_.pending()&&can_decide()&&b>=0&&b<=4,"not the settled common L6 decision cut");
    const auto s=carry_.scene();if(!eligible(s,carry_.done(),carry_.view().holding)||gnle8::distance_tie(s))return 0;
    if(b==0){const gnle8::Meaning blank;return blank.predict(word_,s);}
    if(b==1){gnle8::Meaning first;for(int i=0;i<nl_;++i)if(lessons_[i].confirmed){apply_record(first,lessons_[i]);break;}return first.predict(word_,s);}
    if(b==2){for(int i=nl_-1;i>=0;--i)if(lessons_[i].received&&id(lessons_[i].point))return lessons_[i].point;return 0;}
    if(b==3)return knowledge_.predict(word_,s);
    return explicit_rule(lessons_,nl_,s);
}
void Life::finish_choice(){
    active();need(stage_==6&&nd_==3&&!permitted(),"unresolved own withdrawal choice");
    stage_=7;paused_=true;
}

void Life::validate_history() const{
    // Validate actual chronology at explanation time; never "correct" an older
    // decision using knowledge that was acquired afterwards.
    need(stage_>=0&&stage_<=7&&nl_>=0&&nl_<=2&&nd_>=0&&nd_<=3&&nr_>=0&&nr_<=2,"history counts");
    const int want_l=stage_<2?0:stage_<5?1:2;
    const int want_r=stage_<3?0:stage_<6?1:2;
    const int want_d=stage_==0?0:stage_<=3?1:stage_<=5?2:3;
    need(nl_==want_l&&nr_==want_r&&
         (stage_==6?(nd_==2||nd_==3):nd_==want_d),"stage does not match recorded events");
    gnle8::Meaning rebuilt;
    int t=0,c=0;const int ref=carry_.view().reference;
    int previous_hand=0;bool previous_terminal=false;std::optional<Point> witnessed_origin;
    std::uint64_t endpoint_ob=0;bool endpoint_known=false;
    const auto endpoint=[&](int u,int expense,std::uint64_t ob){
        later(t,c,u,expense);if(u==t&&endpoint_known)need(ob==endpoint_ob,"same tick has two public observations");
        t=u;c=expense;endpoint_ob=ob;endpoint_known=true;
    };
    const auto close_at=[&](int u,int expense){later(t,c,u,expense);
        if(u!=t)endpoint_known=false;
        t=u;c=expense;
    };
    auto truth_at=[&](const Touch& a,int first_step,int first_cost,int last_step,int last_cost,Action act){
        valid_touch(a,act);if(!a.present)return;
        later(first_step,first_cost,a.step,a.cost_before);later(a.step+1,a.total,last_step,last_cost);
        endpoint(a.step,a.cost_before,a.pre);endpoint(a.step+1,a.total,a.post);
    };
    for(int i=0;i<nd_;++i){
        const auto& d=decisions_[i];frame(d.scene,ref);
        need(d.phase==3*i&&d.prefix==i&&hand(d.holding)&&d.holding==previous_hand&&hand(d.choice)&&
             d.terminal==(previous_terminal||d.step==H)&&d.mask==rebuilt.mask(word_)&&
             d.live==eligible(d.scene,d.terminal,d.holding)&&
             d.choice==(d.live?rebuilt.predict(word_,d.scene):0),"old decision disagrees with its OWN evidence prefix");
        if(previous_terminal)need(d.step==t,"paid movement after true native terminal");
        endpoint(d.step,d.cost,d.observation);previous_terminal=d.terminal;
        if(i>=nl_)continue;
        const Lesson& l=lessons_[i];const auto& q=l.request;frame(q.scene,ref);
        need(q.owner==carry_.owner()&&q.world==carry_.world()&&q.word==word_&&q.number==i+1&&
             q.step==d.step&&q.cost==d.cost&&q.observation==d.observation&&eq(q.scene,d.scene),
             "teacher request does not bind exact own prior decision, life, order or scene");
        need(hand(l.point)&&(l.received||l.point==0)&&l.before==rebuilt.mask(word_),"invalid previous hypothesis/point");
        if(l.pick.present)need(d.live&&!gnle8::distance_tie(d.scene)&&l.received&&id(l.point)&&
                               !l.pick.old_hand,"attempt without legal public lesson");
        if(!d.live||!l.received||!id(l.point)||gnle8::distance_tie(d.scene))
            need(!l.pick.present&&l.end_step==q.step&&l.end_cost==q.cost,"ineligible lesson spent actions");
        truth_at(l.pick,q.step,q.cost,l.end_step,l.end_cost,Action::Pick);
        if(l.pick.present){need(l.end_step==l.pick.step+1&&l.end_cost==l.pick.total,"activity after first Pick");
                           previous_hand=l.pick.new_hand;
                           if(l.pick.transferred){
                               need(q.scene.object_seen[l.pick.id-1],"successful lesson Pick without the earlier real sighting");
                               witnessed_origin=q.scene.object[l.pick.id-1];
                           }}
        close_at(l.end_step,l.end_cost);
        previous_terminal=previous_terminal||t==H;
        need(apply_record(rebuilt,l)==l.confirmed&&l.after==rebuilt.mask(word_)&&
             (l.after&~l.before)==0,"saved evidence/masks not derived from immutable real record");
        if(i>=nr_)continue;
        const Relocation& m=moves_[i];frame(m.after,ref);coords(m.origin);coords(m.site);
        need(m.phase==3*i+2&&m.start_step==l.end_step&&m.start_cost==l.end_cost&&
             m.id==(l.pick.transferred?l.pick.id:0)&&m.origin_seen==bool(m.id)&&
             (!m.selected||(m.origin_seen&&!eq(m.site,m.origin)))&&
             (m.origin_seen||eq(m.origin,{}))&&(m.selected||eq(m.site,{})),"neutral selection or learned origin invalid");
        if(m.origin_seen)
            need(q.scene.object_seen[m.id-1]&&eq(q.scene.object[m.id-1],m.origin),"origin not witnessed in same teaching world");
        if(!m.selected)need(!m.drop.present&&m.end_step==m.start_step&&m.end_cost==m.start_cost,
                            "unselected relocation spent actions");
        if(m.drop.present)need(m.selected&&m.drop.old_hand==m.id,"unbound Drop receipt");
        truth_at(m.drop,m.start_step,m.start_cost,m.end_step,m.end_cost,Action::Drop);
        if(m.drop.present){previous_hand=m.drop.new_hand;if(m.drop.transferred)witnessed_origin.reset();}
        const bool witnessed=m.drop.transferred&&m.drop.id==m.id&&id(m.id)&&
             m.after.object_seen[m.id-1]&&eq(m.after.object[m.id-1],m.site)&&!eq(m.site,m.origin);
        need(m.changed==witnessed,"claimed relocation lacks changed, actually observed position");
        if(previous_terminal)need(m.end_step==m.start_step,"paid relocation after true native terminal");
        endpoint(m.end_step,m.end_cost,m.observation);previous_terminal=previous_terminal||t==H;
    }
    need(rebuilt.records()==unsigned(nl_)&&rebuilt.fingerprint()==knowledge_.fingerprint()&&
         rebuilt.mask(word_)==knowledge_.mask(word_)&&rebuilt.confirmed(word_)==knowledge_.confirmed(word_),
         "current hypothesis not the replay of exactly these retained own records");
    const int now=carry_.step(),expense=carry_.cost();
    if(held_.present){
        need(stage_>=6&&nd_==3&&decisions_[2].live&&id(decisions_[2].choice)&&!held_.old_hand,
             "withdrawal transfer without prior committed own judgment");
        truth_at(held_,t,c,now,expense,Action::Pick);previous_hand=held_.new_hand;
        if(held_.transferred){
            need(decisions_[2].scene.object_seen[held_.id-1],"withdrawal Pick without the earlier real sighting");
            witnessed_origin=decisions_[2].scene.object[held_.id-1];
        }
        need(now==held_.step+1&&expense==held_.total,"spent after withdrawal first Pick");
    }
    if(previous_terminal)need(now==t,"native terminal reversed");
    endpoint(now,expense,gnle8::public_hash(carry_.view()));
    const auto physical_origin=carry_.held_origin();
    need(bool(physical_origin)==bool(witnessed_origin)&&
         (!witnessed_origin||eq(*physical_origin,*witnessed_origin)),"held origin differs from this actual Pick history");
    need(previous_hand==carry_.view().holding&&carry_.done()==(previous_terminal||now==H),
         "history does not end at restored hand/terminal state");
}
void Life::pair() const{
    need(!carry_.pending()&&!action_&&!asked_&&!answered_&&!relocating_,"pending request, action or relocation cannot be serialized");
    need(carry_.owner()&&carry_.world()&&word_&&id(carry_.view().reference)&&
         carry_.view().remaining==H-carry_.step()&&own_bytes()<=OwnerLimit,"inconsistent public paired state");
    // A sealed L7 may end with a refusal. A pending attempt may never pass as a settled decision.
    if(stage_==7&&nd_==3&&!held_.present&&id(decisions_[2].choice))
        need(carry_.done()||!carry_.pursue(decisions_[2].choice),"unspent legal withdrawal attempt");
    validate_history();
}
Bytes Life::pack() const{
    pair();
    const auto world=carry_.world_bytes(),actor=carry_.actor_bytes();
    need(!world.empty()&&world.size()<=Carry::WorldWireLimit&&!actor.empty()&&actor.size()<=Carry::ActorWireLimit,
         "native or navigation wire outside registered cap");
    Writer w;w.bytes.reserve(1024+world.size()+actor.size());w.blob(Magic);w.u32(1);
    w.u64(carry_.owner());w.u64(carry_.world());w.u64(word_);need(w.bytes.size()==MaskAt,"joint header map");
    w.u8(knowledge_.mask(word_));w.u8(static_cast<std::uint8_t>(knowledge_.confirmed(word_)));
    w.u64(knowledge_.fingerprint());w.u8(static_cast<std::uint8_t>(stage_));w.boolean(false); // no pending action/request
    w.i32(carry_.view().reference);w.i32(carry_.step());w.i32(carry_.cost());w.i32(carry_.view().holding);
    w.boolean(carry_.done());w.u64(gnle8::public_hash(carry_.view()));
    w.u8(static_cast<std::uint8_t>(nl_));w.u8(static_cast<std::uint8_t>(nd_));w.u8(static_cast<std::uint8_t>(nr_));
    for(int i=0;i<nl_;++i)wlesson(w,lessons_[i]);
    for(int i=0;i<nd_;++i)wdecision(w,decisions_[i]);
    for(int i=0;i<nr_;++i)wrel(w,moves_[i]);
    wtouch(w,held_);need(w.bytes.size()<=4096,"cognitive region exceeds registered bound");
    w.u32(static_cast<std::uint32_t>(world.size()));w.u32(static_cast<std::uint32_t>(actor.size()));
    w.blob(world);w.blob(actor);w.u64(gnle7::checksum(w.bytes));
    need(w.bytes.size()<=JointLimit,"joint envelope too large");return std::move(w.bytes);
}
Life::Ptr Life::open(const Bytes& in,std::uint64_t eo,std::uint64_t ew){
    need(in.size()>MaskAt+8&&in.size()<=JointLimit&&checksum_ok(in),"GMLIFE1 size/checksum");
    Reader r(in);need(r.blob(Magic.size())==Magic&&r.u32()==1,"unknown GMLIFE1 format");
    const auto owner=r.u64(),world=r.u64(),word=r.u64();need(owner&&world&&word&&owner==eo&&world==ew,"foreign saved owner or world");
    const unsigned saved_mask=r.u8(),saved_confirmed=r.u8();const auto fingerprint=r.u64();
    const int stage=r.u8();need(stage<=7&&!r.boolean(),"invalid stage/pending save");
    const int ref=r.i32(),step=r.i32(),cost=r.i32(),holding=r.i32();const bool terminal=r.boolean();const auto view=r.u64();
    clock_ok(step,cost);need(id(ref)&&hand(holding),"invalid saved physical summary");
    const int nl=r.u8(),nd=r.u8(),nr=r.u8();need(nl<=2&&nd<=3&&nr<=2,"history capacity");
    std::array<Lesson,2> ls{};std::array<Decision,3> ds{};std::array<Relocation,2> ms{};
    for(int i=0;i<nl;++i)ls[i]=rlesson(r);
    for(int i=0;i<nd;++i)ds[i]=rdecision(r);
    for(int i=0;i<nr;++i)ms[i]=rrel(r);
    const Touch held=rtouch(r);need(r.pos<=4096,"excess cognition bytes");
    const auto nw=r.u32(),na=r.u32();
    need(nw>0&&nw<=Carry::WorldWireLimit&&na>0&&na<=Carry::ActorWireLimit&&
         std::uint64_t(nw)+na+8==in.size()-r.pos,"incorrect native/navigation extent");
    const auto wb=r.blob(nw),ab=r.blob(na);(void)r.u64();r.end();
    // Internal restore only; no seed, generator, private evaluator label, reconstructed
    // world action, teacher invocation, or new teaching opportunity on this path.
    auto actual=Carry::restore(wb,ab,owner,world);
    need(actual.step()==step&&actual.cost()==cost&&actual.done()==terminal&&
         actual.view().holding==holding&&actual.view().reference==ref&&gnle8::public_hash(actual.view())==view&&
         actual.world_bytes()==wb&&actual.actor_bytes()==ab,"noncanonical or mismatched restored physical/actor state");
    Ptr p(new Life(std::move(actual),word));p->stage_=stage;p->nl_=nl;p->nd_=nd;p->nr_=nr;
    p->lessons_=ls;p->decisions_=ds;p->moves_=ms;p->held_=held;
    for(int i=0;i<nl;++i)apply_record(p->knowledge_,ls[i]); // only 0..2 own archived events; no physical/teacher replay
    need(p->knowledge_.mask(word)==saved_mask&&p->knowledge_.confirmed(word)==saved_confirmed&&
         p->knowledge_.fingerprint()==fingerprint,"saved cognition inconsistent with retained own evidence");
    p->pair();return p; // fresh paused process; actual PID boundary evidenced by outer immutable trace
}
Bytes Life::inconsistent_mask_for_control(const Bytes& original){
    need(original.size()>MaskAt+8&&original.size()<=JointLimit&&checksum_ok(original)&&
         std::equal(Magic.begin(),Magic.end(),original.begin()),"not a bounded original GMLIFE1 envelope");
    Bytes copy=original;copy[MaskAt]^=1;
    copy.resize(copy.size()-8);const auto chk=gnle7::checksum(copy);
    for(unsigned j=0;j<8;++j)copy.push_back(static_cast<std::uint8_t>(chk>>(8*j)));
    return copy; // disposable copy; ordinary open MUST reject even after matching outer diagnostic rehash
}
} // namespace gnle11
