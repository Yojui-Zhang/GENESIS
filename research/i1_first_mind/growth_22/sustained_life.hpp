#pragma once
#include "../growth_21/pursuit_policy.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>

// GNLE20 -- bounded event controller. Native motor, balance, world, map and
// lifetime limits are unchanged. There is no timer/wake-based work. The two
// maintenance choices are sealed by the existing GNLE19 policy at real cuts;
// no later work destination or comparison arm is passed to that policy.
namespace gnle20 {
using B20=gnle18::Body; using R20=gnle18::Result; using A20=gnle::Action;
namespace sustained_detail {
inline void ck(bool ok,const char* m){if(!ok)throw std::invalid_argument(m);}
inline bool nav(A20 a){return a==A20::Forward||a==A20::Left||a==A20::Right;}
inline unsigned seen(const B20& b){const auto s=b.scene();return (s.object_seen[0]?1u:0u)|(s.object_seen[1]?2u:0u);}
inline bool eq(gnle8::Point a,gnle8::Point b){return a.x==b.x&&a.y==b.y;}
inline bool point(gnle8::Point p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12;}
enum class Phase:std::uint8_t {External,Cut,Maintain,Rest,Work,Final};
enum class Reason:std::uint8_t {None,Both,Already,Clock,NoRoute,Reserve,Blocked,Unresolved,Quiet,Ineligible,Seeking,Maintain,NoDraw,Recovered,SourceDepleted,NoHeadroom,Held,WorkActive,Completed,Ended,Unavailable,Count};
inline const char* name(Reason a){
 switch(a){
 case Reason::None:return "NONE";case Reason::Both:return "BOTH_OBSERVED";
 case Reason::Already:return "ALREADY_AT_SOURCE";case Reason::Clock:return "LIFE_EXHAUSTED";
 case Reason::NoRoute:return "NO_KNOWN_ROUTE";case Reason::Reserve:return "RESOURCE";
 case Reason::Blocked:return "BLOCKED";case Reason::Unresolved:return "UNRESOLVED";
 case Reason::Quiet:return "QUIESCENT";case Reason::Ineligible:return "INELIGIBLE";
 case Reason::Seeking:return "SEEK";case Reason::Maintain:return "MAINTAIN";
 case Reason::NoDraw:return "RETURNED_NO_DRAW";case Reason::Recovered:return "RECOVERED";
 case Reason::SourceDepleted:return "SOURCE_DEPLETED";case Reason::NoHeadroom:return "NO_POSITIVE_LOCAL_DRAW";
 case Reason::Held:return "HAND_OCCUPIED";case Reason::WorkActive:return "EXTERNAL_WORK";
 case Reason::Completed:return "COMPLETED";case Reason::Ended:return "ENDED_INCOMPLETE";
 case Reason::Unavailable:return "NOT_GRANTED";default:throw std::invalid_argument("bad life reason");
 }
}
inline Reason denied(gnle18::Code c){return c==gnle18::Code::Resource?Reason::Reserve:c==gnle18::Code::Blocked?Reason::Blocked:Reason::Unresolved;}
inline Reason get_reason(gnle7::Reader& r){auto v=r.u8();ck(v<unsigned(Reason::Count),"unknown reason");return Reason(v);}
inline void put_point(gnle7::Writer& w,gnle8::Point p){w.i32(p.x);w.i32(p.y);}
inline gnle8::Point get_point(gnle7::Reader& r){return {r.i32(),r.i32()};}
}
struct WindowRecord{
 using Why=sustained_detail::Reason;
 bool used=false,started=false,local=false,draw_allowed=false,reached=false,finished=false,at_source=false,refused=false;
 int cut_step=0,cut_cost=0,cut_r=0,return_steps=0,return_cost=0,q=0;
 Why reason=Why::None;
 int net()const{return q-return_cost-(q?1:0);}
 int paid_steps()const{return return_steps+(q?1:0);}
 int paid_cost()const{return return_cost+(q?1:0);}
 const char* status()const{return sustained_detail::name(reason);}
};
struct WorkRecord{
 using Why=sustained_detail::Reason;
 bool granted=false,ended=false,completed=false,picked=false,dropped=false,refused=false;
 int target=0,begin_step=0,begin_cost=0,steps=0,cost=0;
 gnle8::Point origin{},destination{};
 Why reason=Why::None;
 const char* status()const{return sustained_detail::name(reason);}
};
class Life{
 using B=B20;using R=R20;using A=A20;using Opt=std::optional<A>;using Bytes=gnle7::Bytes;
 using Phase=sustained_detail::Phase;using Why=sustained_detail::Reason;
 static constexpr std::uint32_t Magic=0x304c5347; // GSL0, isolated GNLE20 codec
 static constexpr unsigned NoCmd=255;
 std::uint64_t owner_=0,world_=0,view_pin_=0;
 int step_=0,cost_=0,r_=128,psteps_=0,pcost_=0;
 unsigned seen_=0,pending_=NoCmd,windows_=0,works_=0;
 bool origin_known_=false,prefix_at_=false;
 gnle8::Point home_{};
 Phase phase_=Phase::External;Why prefix_=Why::None;
 std::array<WindowRecord,2> win_{};
 std::array<WorkRecord,2> job_{};
 static void ck(bool x,const char* m){sustained_detail::ck(x,m);}
 void bind(const B& b)const{ck(owner_&&world_&&owner_==b.owner()&&world_==b.world(),"foreign sustained life");}
 void sync(const B& b){step_=b.step();cost_=b.cost();r_=b.reserve();view_pin_=gnle8::public_hash(b.view());}
 void match(const B& b)const{bind(b);ck(step_==b.step()&&cost_==b.cost()&&r_==b.reserve()&&
  b.view().remaining==128-step_&&view_pin_==gnle8::public_hash(b.view()),"life/body paid cut mismatch");}
 bool home(const B& b)const{return origin_known_&&sustained_detail::eq(home_,b.scene().body);}
 static bool clock_exhausted(const B& b){return b.done()||b.view().remaining<=0;}
 WindowRecord& current(){ck(windows_>0&&windows_<=2,"no current window");return win_[windows_-1];}
 const WindowRecord& current()const{ck(windows_>0&&windows_<=2,"no current window");return win_[windows_-1];}
 WorkRecord& active_work(){ck(windows_>0&&windows_<=2&&phase_==Phase::Work,"no active work");return job_[windows_-1];}
 Opt request(A a){ck(pending_==NoCmd,"unsettled life motor");pending_=unsigned(a);return a;}
 void receive(const B& b,A a,const R& x,bool life_motor){
  bind(b);ck(life_motor?pending_==unsigned(a):pending_==NoCmd,"unsolicited or wrong pending receipt");
  if(x.accepted){
   ck(x.code==gnle18::Code::Paid&&x.cost>=1&&x.cost<=6&&x.total==b.cost()&&
    b.step()==step_+1&&b.cost()==cost_+x.cost&&b.reserve()==r_-x.cost+x.q&&
    (a==gnle18::Draw?(x.cost==1&&x.q>1&&x.q<=32):x.q==0),"not a continuous paid receipt");
  }else{ck(x.code!=gnle18::Code::Paid&&!x.cost&&!x.q,"denial charged");match(b);}
  pending_=NoCmd;sync(b);
 }
 void cut_prefix(const B& b,Why why){prefix_at_=home(b);prefix_=why;phase_=Phase::Cut;}
 void rest(Why why){auto& w=current();w.reason=why;w.finished=true;phase_=Phase::Rest;}
 void arrival(const B& b){
  auto& w=current();ck(w.started&&w.return_steps>0&&home(b)&&b.at_source(),"no actual paid arrival");
  w.reached=true;
  if(!w.draw_allowed)rest(Why::NoDraw);
  else if(clock_exhausted(b))rest(Why::Clock);
  else if(r_<1)rest(Why::Reserve);
  else if(b.view().holding)rest(Why::Held);
  else if(!b.positive_draw_available())rest(r_>=128?Why::NoHeadroom:Why::SourceDepleted);
  else w.reason=Why::Maintain;
 }
 void close_job(WorkRecord& j,bool complete,Why why){
  j.ended=true;j.completed=complete;j.reason=why;++works_;
  // Every formally ended first slot is a real record/cut. A live empty-hand
  // failed but genuinely granted W1 can still have a distinct W2; it is never
  // a completed-W1 research success. Held/denied/unknown cases stay blocked.
  phase_=works_==1?Phase::Cut:Phase::Final;
 }
 void validate(const B& b)const{
  using namespace sustained_detail;
  match(b);ck(pending_==NoCmd&&origin_known_&&eq(home_,{0,0})&&seen_<=3&&
   windows_<=2&&works_<=windows_&&step_>=0&&step_<=128&&cost_>=step_&&cost_<=192&&
   psteps_>=0&&psteps_<=step_&&pcost_>=psteps_&&pcost_<=6*psteps_&&pcost_<=128&&
   r_>=0&&r_<=128,"bad life dimensions");
  ck((phase_==Phase::External)==(prefix_==Why::None),"external phase mismatch");
  int total_steps=psteps_,total_cost=pcost_,drawn=0;
  for(unsigned i=0;i<2;++i){
   const auto& w=win_[i];const auto& j=job_[i];
   ck(w.used==(i<windows_)&&j.ended==(i<works_),"slot counters not canonical");
   if(w.used){
    ck(w.cut_step==total_steps&&w.cut_cost==total_cost&&w.cut_r==128-total_cost+drawn&&
     w.return_steps>=0&&w.return_cost>=w.return_steps&&w.return_cost<=6*w.return_steps&&
     w.q>=0&&w.q<=32&&w.q!=1&&(!w.at_source||!w.started)&&(!w.local||w.at_source)&&(!w.draw_allowed||w.started||w.local)&&
     (!w.return_steps||w.started)&&(!w.reached||(w.started&&w.return_steps>0))&&
     (!w.q||((w.reached||w.local)&&w.draw_allowed&&w.finished&&w.reason==Why::Recovered)),
     "bad window receipts");
    total_steps+=w.paid_steps();total_cost+=w.paid_cost();drawn+=w.q;
    if(i+1<windows_)ck(w.finished&&j.ended,"second window outside actual W1 end");
   }else ck(w.reason==Why::None&&w.cut_step==0&&w.cut_cost==0&&w.cut_r==0&&
      w.return_steps==0&&w.return_cost==0&&w.q==0&&!w.started&&!w.local&&!w.reached&&!w.finished&&!w.draw_allowed&&!w.at_source&&!w.refused,"unused window mutation");
   if(j.granted){
    ck(w.finished&&(j.ended||(phase_==Phase::Work&&i+1==windows_))&&j.target>=1&&j.target<=2&&
     point(j.origin)&&point(j.destination)&&!eq(j.origin,j.destination)&&j.begin_step==total_steps&&j.begin_cost==total_cost&&
     j.steps>=0&&j.cost>=j.steps&&j.cost<=6*j.steps&&(!j.dropped||j.picked)&&
     (!j.completed||(j.ended&&j.picked&&j.dropped&&j.steps>=2&&!j.refused)),"bad work receipts");
    if(i)ck(job_[0].granted&&job_[0].ended&&!job_[0].refused&&job_[0].target!=j.target&&!eq(job_[0].destination,j.destination),"non-distinct work grants");
    total_steps+=j.steps;total_cost+=j.cost;
   }else ck(!j.target&&!j.picked&&!j.dropped&&!j.completed&&!j.refused&&!j.steps&&!j.cost&&
      ((!j.ended&&j.reason==Why::None)||(j.ended&&j.reason==Why::Unavailable)),"ungranted work mutation");
  }
  ck(total_steps==step_&&total_cost==cost_&&drawn<=64&&r_==128-cost_+drawn,"actual cumulative ledger mismatch");
  if(phase_==Phase::External)ck(!windows_&&!works_&&seen_==seen(b),"bad external own sight");
  if(phase_==Phase::Cut)ck(windows_==works_&&windows_<2&&(windows_==0||job_[0].ended),"invalid external cut");
  if(phase_==Phase::Maintain)ck(windows_==works_+1&&!current().finished&&(current().started||current().local)&&
   ((current().reached||current().local)?(home(b)&&current().reason==Why::Maintain):(!home(b)&&current().reason==Why::Seeking)),"bad resumed pursuit");
  if(phase_==Phase::Rest)ck(windows_==works_+1&&current().finished&&!job_[windows_-1].granted,"bad rest");
  if(phase_==Phase::Work)ck(windows_==works_+1&&current().finished&&job_[windows_-1].granted&&!job_[windows_-1].ended,"bad active external work");
  if(phase_==Phase::Final)ck(works_==windows_&&works_==2,"false final life");
 }
public:
 static constexpr std::size_t WireLimit=384;
 static Life birth(const B& b){
  ck(b.owner()&&b.world()&&b.step()==0&&b.cost()==0&&b.reserve()==128&&b.at_source()&&
   b.view().remaining==128&&!b.done()&&!b.view().holding,"not a blank settled life");
  Life l;l.owner_=b.owner();l.world_=b.world();l.home_=b.scene().body;l.origin_known_=true;
  l.seen_=sustained_detail::seen(b);l.sync(b);l.validate(b);return l;
 }
 Opt advance_prefix(const B& b){
  match(b);ck(pending_==NoCmd,"unsettled prefix");
  if(phase_!=Phase::External)return {};
  if(seen_==3){cut_prefix(b,home(b)?Why::Already:Why::Both);return {};}
  if(clock_exhausted(b)){cut_prefix(b,Why::Clock);return {};}
  if(b.view().holding){cut_prefix(b,Why::Held);return {};}
  auto a=b.scout();if(!a){cut_prefix(b,Why::NoRoute);return {};}
  ck(sustained_detail::nav(*a),"wrong prefix operation");return request(*a);
 }
 void prefix_receipt(const B& b,A a,const R& x){
  ck(phase_==Phase::External&&sustained_detail::nav(a),"no active prefix");
  receive(b,a,x,true);if(!x.accepted){cut_prefix(b,sustained_detail::denied(x.code));return;}
  ++psteps_;pcost_+=x.cost;const auto mask=sustained_detail::seen(b);ck(!(seen_&~mask)&&!b.view().holding,"lost observations");seen_=mask;
  if(seen_==3)cut_prefix(b,home(b)?Why::Already:Why::Both);
  else if(clock_exhausted(b))cut_prefix(b,Why::Clock);
 }

 bool open_window(const B& b,bool seek,bool allow_draw){
  match(b);if(phase_!=Phase::Cut||pending_!=NoCmd||windows_>=2||works_!=windows_)return false;
  ++windows_;auto& w=current();w.used=true;w.cut_step=step_;w.cut_cost=cost_;w.cut_r=r_;w.at_source=home(b);
  if(!prefix_ok()||(windows_==2&&!job_[0].granted)){rest(Why::Ineligible);return true;}
  if(clock_exhausted(b)){rest(Why::Clock);return true;}
  if(b.view().holding){rest(Why::Held);return true;}
  if(windows_==2&&(win_[0].refused||job_[0].refused)){rest(Why::Blocked);return true;}
  if(r_<1){rest(Why::Reserve);return true;}
  if(!seek){rest(w.at_source?Why::Already:Why::Quiet);return true;}
  if(!origin_known_){rest(Why::Unresolved);return true;}
  if(w.at_source){
   // A natural contact decision is not an autonomous return. Same native
   // transfer/fee, only on actual observed positive supply, no extra move.
   w.local=true;w.draw_allowed=allow_draw;
   if(!allow_draw){rest(Why::NoDraw);return true;}
   if(!b.positive_draw_available()){rest(r_>=128?Why::NoHeadroom:Why::SourceDepleted);return true;}
   w.reason=Why::Maintain;phase_=Phase::Maintain;return true;
  }
  w.started=true;w.draw_allowed=allow_draw;w.reason=Why::Seeking;phase_=Phase::Maintain;return true;
 }
 Opt advance_seek(const B& b){
  match(b);ck(pending_==NoCmd,"unsettled maintenance motor");
  if(phase_!=Phase::Maintain)return {};
  const auto& w=current();
  if(w.reached||w.local){
   ck(home(b)&&w.draw_allowed&&w.reason==Why::Maintain,"outside source contact");
   if(clock_exhausted(b)){rest(Why::Clock);return {};}
   if(!b.positive_draw_available()){rest(r_<1?Why::Reserve:Why::NoHeadroom);return {};}
   return request(gnle18::Draw);
  }
  if(clock_exhausted(b)){rest(Why::Clock);return {};}
  if(r_<1){rest(Why::Reserve);return {};}
  if(!origin_known_||home(b)||b.view().holding){rest(Why::Unresolved);return {};}
  auto a=b.toward_source();if(!a){rest(Why::NoRoute);return {};}
  ck(sustained_detail::nav(*a),"wrong return operation");return request(*a);
 }
 void seek_receipt(const B& b,A a,const R& x){
  ck(phase_==Phase::Maintain&&(sustained_detail::nav(a)||a==gnle18::Draw),"no active maintenance");
  auto& w=current();receive(b,a,x,true);
  if(!x.accepted){w.refused=true;rest(sustained_detail::denied(x.code));return;}
  if(a==gnle18::Draw){ck((w.reached||w.local)&&w.draw_allowed&&home(b)&&!w.q,"unexpected draw");w.q=x.q;rest(Why::Recovered);return;}
  ++w.return_steps;w.return_cost+=x.cost;
  if(home(b))arrival(b);else if(clock_exhausted(b))rest(Why::Clock);else if(r_<1)rest(Why::Reserve);
 }

 // The external Work navigator is separate. It has validated an actual
 // prebound ordinary destination from own observations before this grant.
 // Life independently retains the real Pick/Drop receipts and native result.
 bool open_work(const B& b,int target,gnle8::Point destination){
  using namespace sustained_detail;
  if(!may_work(b)||target<1||target>2||!point(destination))return false;
  const auto s=b.scene();if(!s.object_seen[target-1]||eq(s.object[target-1],destination))return false;
  if(windows_==2&&(!job_[0].granted||!job_[0].ended||target==job_[0].target||eq(job_[0].destination,destination)))return false;
  auto& j=job_[windows_-1];if(j.ended||j.granted)return false;
  j.granted=true;j.target=target;j.origin=s.object[target-1];j.destination=destination;
  j.begin_step=step_;j.begin_cost=cost_;j.reason=Why::WorkActive;phase_=Phase::Work;return true;
 }
 void work_receipt(const B& b,A a,const R& x){
  using namespace sustained_detail;
  auto& j=active_work();ck(!j.refused&&!j.dropped&&(nav(a)||a==A::Pick||a==A::Drop),"no valid continuing work");
  receive(b,a,x,false);
  if(!x.accepted){j.refused=true;j.reason=denied(x.code);return;}
  ++j.steps;j.cost+=x.cost;
  if(x.picked){ck(a==A::Pick&&x.picked_id==j.target&&!j.picked&&!x.dropped&&b.view().holding==j.target,"wrong pickup");j.picked=true;}
  if(x.dropped){
   const auto s=b.scene();ck(a==A::Drop&&j.picked&&x.dropped_id==j.target&&!j.dropped&&!x.picked&&
     !b.view().holding&&s.object_seen[j.target-1]&&eq(s.object[j.target-1],j.destination),
     "drop did not physically relocate assigned object to legal bound destination");j.dropped=true;
  }
 }
 bool end_work(const B& b,bool completed){
  using namespace sustained_detail;
  match(b);if(phase_!=Phase::Work||pending_!=NoCmd)return false;
  auto& j=active_work();const auto s=b.scene();
  const bool actual=j.picked&&j.dropped&&!j.refused&&!b.view().holding&&
    s.object_seen[j.target-1]&&eq(s.object[j.target-1],j.destination);
  ck(actual==completed,"declared work result differs from actual paid relocation");
  const auto why=actual?Why::Completed:j.refused?j.reason:clock_exhausted(b)?Why::Clock:b.view().holding?Why::Held:Why::Ended;
  close_job(j,actual,why);return true;
 }
 bool end_unavailable_work(const B& b){
  match(b);if(phase_!=Phase::Rest||pending_!=NoCmd||works_+1!=windows_)return false;
  auto& j=job_[windows_-1];if(j.granted||j.ended)return false;
  close_job(j,false,Why::Unavailable);return true;
 }

 bool prefix_done()const{return phase_!=Phase::External;}
 bool prefix_ok()const{return psteps_>0&&seen_==3&&(prefix_==Why::Both||prefix_==Why::Already);}
 int prefix_steps()const{return psteps_;} int prefix_cost()const{return pcost_;}
 bool prefix_at_source()const{return prefix_at_;} bool source_known()const{return origin_known_;}
 int windows_used()const{return int(windows_);} int current_window()const{return int(windows_);}
 int work_count()const{return int(works_);}
 const WindowRecord& window(int ordinal)const{ck(ordinal>=1&&ordinal<=2,"bad window ordinal");return win_[ordinal-1];}
 const WorkRecord& work(int ordinal)const{ck(ordinal>=1&&ordinal<=2,"bad job ordinal");return job_[ordinal-1];}
 bool used()const{return windows_!=0;} bool cut_at_source()const{return windows_?current().at_source:prefix_at_;}
 bool seek_started()const{return windows_&&current().started;}
 bool local_draw_requested()const{return windows_&&current().local;}
 bool seek_finished()const{return windows_&&current().finished;}
 bool reached_source()const{return windows_&&current().reached;}
 bool drew()const{return windows_&&current().q>0;}
 int return_steps()const{return windows_?current().return_steps:0;}
 int return_cost()const{return windows_?current().return_cost:0;}
 int draw_q()const{return windows_?current().q:0;}
 int cut_reserve()const{return windows_?current().cut_r:128-pcost_;}
 const char* seek_reason()const{return windows_?current().status():"NONE";}
 const char* prefix_reason()const{return sustained_detail::name(prefix_);}
 bool final()const{return phase_==Phase::Final;}
 bool second_cut()const{return phase_==Phase::Cut&&windows_==1&&works_==1&&job_[0].ended;}
 bool window_ready()const{return phase_==Phase::Cut;}
 bool may_maintain(const B& b)const{
  match(b);return phase_==Phase::Cut&&pending_==NoCmd&&windows_<2&&works_==windows_&&prefix_ok()&&
   !clock_exhausted(b)&&!b.view().holding&&r_>0&&(!windows_||(job_[0].granted&&job_[0].ended&&!job_[0].refused&&!win_[0].refused));
 }
 bool may_work(const B& b)const{
  match(b);return phase_==Phase::Rest&&pending_==NoCmd&&works_+1==windows_&&prefix_ok()&&
   !clock_exhausted(b)&&!b.view().holding&&r_>0&&!current().refused&&
   (windows_==1||(job_[0].granted&&job_[0].ended&&!job_[0].refused&&!win_[0].refused));
 }
 bool work_active()const{return phase_==Phase::Work;}
 const char* phase_name()const{
  switch(phase_){case Phase::External:return "EXTERNAL";case Phase::Cut:return "CUT";case Phase::Maintain:return "MAINTENANCE";
  case Phase::Rest:return "REST";case Phase::Work:return "WORK";case Phase::Final:return "FINAL";}return "INVALID";
 }
 Bytes save(const B& b)const{
  using namespace sustained_detail;
  validate(b);gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(owner_);w.u64(world_);w.u64(view_pin_);
  for(int v:{step_,cost_,r_,psteps_,pcost_})w.i32(v);
  w.u8(seen_);w.u8(windows_);w.u8(works_);w.boolean(origin_known_);w.boolean(prefix_at_);put_point(w,home_);
  w.u8(unsigned(phase_));w.u8(unsigned(prefix_));
  for(const auto& x:win_){
   for(bool z:{x.used,x.started,x.local,x.draw_allowed,x.reached,x.finished,x.at_source,x.refused})w.boolean(z);
   for(int z:{x.cut_step,x.cut_cost,x.cut_r,x.return_steps,x.return_cost,x.q})w.i32(z);
   w.u8(unsigned(x.reason));
  }
  for(const auto& x:job_){
   for(bool z:{x.granted,x.ended,x.completed,x.picked,x.dropped,x.refused})w.boolean(z);
   for(int z:{x.target,x.begin_step,x.begin_cost,x.steps,x.cost})w.i32(z);
   put_point(w,x.origin);put_point(w,x.destination);w.u8(unsigned(x.reason));
  }
  w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()<=WireLimit,"life wire budget");return w.bytes;
 }
 static Life restore(const Bytes& a,const B& b){
  using namespace sustained_detail;
  ck(a.size()>=8&&a.size()<=WireLimit,"life wire size");gnle7::Reader r(a);
  ck(r.u32()==Magic&&r.u8()==1,"life format mismatch");Life l;l.owner_=r.u64();l.world_=r.u64();l.view_pin_=r.u64();
  for(int*p:{&l.step_,&l.cost_,&l.r_,&l.psteps_,&l.pcost_})*p=r.i32();
  l.seen_=r.u8();l.windows_=r.u8();l.works_=r.u8();l.origin_known_=r.boolean();l.prefix_at_=r.boolean();l.home_=get_point(r);
  auto ph=r.u8();ck(ph<=unsigned(Phase::Final),"bad phase");l.phase_=Phase(ph);l.prefix_=get_reason(r);
  for(auto& x:l.win_){
   for(bool*p:{&x.used,&x.started,&x.local,&x.draw_allowed,&x.reached,&x.finished,&x.at_source,&x.refused})*p=r.boolean();
   for(int*p:{&x.cut_step,&x.cut_cost,&x.cut_r,&x.return_steps,&x.return_cost,&x.q})*p=r.i32();
   x.reason=get_reason(r);
  }
  for(auto& x:l.job_){
   for(bool*p:{&x.granted,&x.ended,&x.completed,&x.picked,&x.dropped,&x.refused})*p=r.boolean();
   for(int*p:{&x.target,&x.begin_step,&x.begin_cost,&x.steps,&x.cost})*p=r.i32();
   x.origin=get_point(r);x.destination=get_point(r);x.reason=get_reason(r);
  }
  auto pin=r.u64();r.end();ck(pin==gnle7::checksum(Bytes(a.begin(),a.end()-8)),"life checksum");l.validate(b);return l;
 }
};
// v10.1.1: allow a naturally local source decision under the same threshold,
// zero return cost/time, and actual source contact. Offsite uses unchanged
// GNLE19 exactly; no prospective task, new heuristic or remote quote.
inline gnle19::Choice select_maintenance(const B20& b,const gnle19::Evidence& e,
 const gnle19::Estimate& z,int arm,bool eligible){
    sustained_detail::ck(arm>=0&&arm<=4,"bad maintenance arm");
    if(!eligible||!b.at_source())return gnle19::choose(b,e,z,arm,eligible);
    e.match(b);
    if(arm==0)return {false,false,"QUIESCENT_B0"};
    if(!(arm==1?b.reserve()<128:b.reserve()<=64))return {false,false,"QUIESCENT_SUFFICIENT_RESERVE"};
    if(b.done()||b.view().remaining<=0)return {false,false,"LIFE_EXHAUSTED"};
    if(b.view().holding)return {false,false,"HAND_OCCUPIED"};
    if(b.reserve()<1)return {false,false,"STRANDED"};
    if(!e.source())return {false,false,"UNRESOLVED_NO_KNOWN_SOURCE"};
    if(!b.positive_draw_available())return {false,false,"NO_POSITIVE_LOCAL_DRAW"};
    if(arm>=3&&(!z.route||!z.source||z.upper!=0||z.steps_hi!=0||z.q_lo<=1))
       return {false,false,"UNRESOLVED_RETURN_OR_NET_BOUNDS"};
    return {false,true,arm>=3?"LOCAL_DRAW_CERTIFIED_POSITIVE_NET":"LOCAL_DRAW_FIXED"};
}
static_assert(sizeof(Life)+Life::WireLimit<=1024,"two-window controller exceeds 1 KiB");
} // namespace gnle20
