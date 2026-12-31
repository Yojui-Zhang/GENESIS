#include "activity.hpp"
#include "../growth_14/memory.hpp"
#include "policy.hpp"
#include "../growth_13/eval_io.hpp"
#include <iostream>

namespace eval13 {
using Pair=std::array<int,2>;
Pair positions(const gnle::State&s){Pair p{{-1,-1}};for(int j=0;j<int(s.layout.cells.size());++j)if(int id=s.layout.cells[j].object)p.at(id-1)=j;return p;}
using gnle12::Carry; using gnle12::Memory; using gnle12::Point; using gnle12::Hooks;
using eval11::ck; using eval11::U; using eval11::Log; using eval11::Bytes; namespace fs=std::filesystem;
using Act=gnle::Action;
struct Case {int o,ref,swap,first,third;U seed;std::array<U,3> selector;};
inline U wid(int o){return 150000U+U(o);}
std::vector<Case> read_cases(const fs::path&p){
 std::vector<Case> a;std::set<U> seeds;int f=0,t=0;std::istringstream in(eval11::textfile(p));std::string line;
 while(std::getline(in,line)){auto s=eval11::split(line);ck(s.size()==9&&a.size()<24,"corpus shape");
 std::array<U,9> n{};for(int j=0;j<9;++j)n[j]=eval11::number(s[j]);ck(n[0]==a.size()+1&&(n[2]==1||n[2]==2)&&n[3]<=1&&(n[4]==1||n[4]==2)&&(n[5]==1||n[5]==2)&&seeds.insert(n[1]).second,"corpus identity/order");
 a.push_back({int(n[0]),int(n[2]),int(n[3]),int(n[4]),int(n[5]),n[1],{n[6],n[7],n[8]}});f+=n[4]==1;t+=n[5]==1;}
 ck(a.size()==24&&f==12&&t==12,"corpus balance");return a;
}
std::string loc(const std::optional<Point>&p){return p?eval11::xy(*p):"null";}
std::string pairs(const Pair&p){return "["+std::to_string(p[0])+","+std::to_string(p[1])+"]";}
std::string destinations(const gnle12::RecoveryView&v){return "["+loc(v.destination[0])+","+loc(v.destination[1])+"]";}
std::string point_list(const std::vector<Point>&p){std::ostringstream s;s<<"[";for(std::size_t j=0;j<p.size();++j){if(j)s<<",";s<<eval11::xy(p[j]);}s<<"]";return s.str();}
const char* tf(bool b){return b?"true":"false";}
bool eq(Point a,Point b){return a.x==b.x&&a.y==b.y;}
std::string grid(const gnle::State&s){std::string x;for(const auto& c:s.layout.cells)x.push_back(c.wall?'#':char('0'+c.station));return x;}
std::string state(const Carry&c){auto s=c.audit_state();std::ostringstream o;o<<"{\"steps\":"<<s.steps<<",\"charge\":"<<c.cost()<<",\"pos\":"<<eval11::xy(s.pos)<<",\"dir\":"<<s.dir<<",\"hand\":"<<s.holding<<",\"terminal\":"<<tf(s.terminal)<<",\"objects\":"<<pairs(positions(s))<<"}";return o.str();}
void artifact(const fs::path&p,const Bytes&b){eval11::publish(p,b.data(),b.size(),Memory::JointLimit);}
fs::path cutpath(const Log&l,int id){return l.dir/("cut-"+std::to_string(id)+".bin");}
fs::path armend(const Log&l,int id,int arm){return l.dir/("end-"+std::to_string(id)+"-"+std::to_string(arm)+".bin");}
struct Controls {bool c[8]{};};
void ctl(Log& l,Controls& ctr,int k,int owner,bool result){l.row("control",",\"owner\":",owner,",\"control\":",k,",\"pass\":",tf(result));ck(result,"mandatory control contradiction");ctr.c[k]=true;}
struct Recorder {
 Log& l;Controls& ctr;int id,arm;Memory& m;bool guards;
 gnle8::PublicObs pre{};Point prebody{};int n_before=0;
 Hooks hooks(){
  Hooks h;
  h.on_before=[this](const Carry&c,Act a){l.guard();ck(c.step()<128&&l.actions<12288,"physical clock");pre=c.view();prebody=c.scene().body;n_before=m.event_count();
   l.row("before",",\"owner\":",id,",\"arm\":",arm,",\"action\":",int(a),",\"world\":",c.world(),",\"step\":",c.step(),",\"charge\":",c.cost(),",\"body\":",eval11::xy(prebody),",\"view\":",eval11::obs(pre));};
  h.on_commit=[this](const Carry&c,const gnle8::PublicCommit& p){auto n=c.native_commit_for_recorder();
   l.row("commit",",\"owner\":",id,",\"arm\":",arm,",\"step\":",p.step,",\"action\":",int(p.action),",\"public\":",p.observation,",\"native_base\":",n.base.observation,",\"native_terrain\":",n.observation);
   if(guards&&!ctr.c[5]){bool rejected=false;try{(void)gnle12::pack_joint(c,m);}catch(const std::exception&){rejected=true;}ctl(l,ctr,5,id,rejected&&c.pending());}};
  h.on_paid=[this](const Carry&c,const gnle11::Paid&r,Point frontxy){m.paid(pre,prebody,r,c);++l.actions;l.cost+=r.cost;
   l.own_max=std::max(l.own_max,c.own_bytes()+m.own_bytes());ck(l.own_max<=65536&&m.own_bytes()<=1024&&m.event_count()<=8,"owner memory cap");
   l.row("receipt",",\"owner\":",id,",\"arm\":",arm,",\"step\":",r.commit.step,",\"action\":",int(r.commit.action),",\"front\":",eval11::xy(frontxy),",\"move\":",tf(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"halt\":",tf(r.halted),",\"charge\":",r.cost,",\"total\":",r.total,",\"view\":",eval11::obs(r.next),",\"records\":",m.event_count(),",\"pending_move\":",tf(m.pending_move()),",\"new_bytes\":",m.own_bytes());
   if(guards&&r.picked&&!ctr.c[1]){bool rejected=false;try{(void)gnle12::pack_joint(c,m);}catch(const std::exception&){rejected=true;}
    ctl(l,ctr,1,id,rejected&&m.pending_move()&&m.event_count()==n_before);}
   if(r.dropped){ck(m.event_count()==n_before+1,"missing paid event");const auto& e=m.event(m.event_count()-1);
    l.row("event",",\"owner\":",id,",\"arm\":",arm,",\"serial\":",e.seq,",\"id\":",e.id,",\"from\":",eval11::xy(e.from),",\"to\":",eval11::xy(e.to),",\"pick\":",e.pick_step,",\"drop\":",e.drop_step,",\"pick_total\":",e.pick_total,",\"drop_total\":",e.drop_total,",\"prepost\":[",e.pick_pre,",",e.pick_post,",",e.drop_pre,",",e.drop_post,"],\"activity\":",e.activity,",\"result\":",tf(e.result));}
   l.guard();};
  h.on_sites=[this](int k,int obj,U draw,const std::vector<Point>&pool,std::optional<Point> s){
   l.row("sites",",\"owner\":",id,",\"arm\":",arm,",\"move\":",k,",\"id\":",obj,",\"draw\":",draw,",\"pool\":",point_list(pool),",\"chosen\":",loc(s));};
  h.on_goal=[this](const Carry&c){ck(arm==-1&&!m.granted(),"task reissue/non-prefix grant");m.grant(c);if(guards&&!ctr.c[7]){
    auto blank=m.project(0);const auto stable=gnle12::pack_joint(c,m);
    ctl(l,ctr,7,id,m.event_count()==0&&!blank.destination[0]&&!blank.destination[1]&&blank.pending&&!m.finish_if_observed(c,blank)&&gnle12::pack_joint(c,m)==stable);}
   l.row("grant",",\"owner\":",id,",\"step\":",c.step(),",\"scene\":",eval11::scene(c.scene()));};
  h.on_decision=[this](int obj,std::optional<Point> p,const char*s){l.row("decision",",\"owner\":",id,",\"arm\":",arm,",\"id\":",obj,",\"target\":",loc(p),",\"kind\":\"",s,"\"");};
  return h;
 }
};
using gnle13::Option;
std::string target_field(const Option& q){return loc(q.target);}
void partial(Log& l,const std::string& name,const Carry& c){
 artifact(l.dir/(name+"-world.bin"),c.world_bytes());
 artifact(l.dir/(name+"-actor.bin"),c.actor_bytes());
}
void emit_decision(Log& l,int o,const Carry& c,const Memory& m,const gnle12::RecoveryView& v,const Option& opt,const gnle13::Decision& d,std::ostringstream& commits){
 const auto& a=d.continue_work;std::string status=d.status;
 ck(a[0]&&!a[1]&&a[2]==(c.view().remaining>=43)&&d.remaining==c.view().remaining,"simple baseline or clock changed");
 ck((status=="WITNESS"&&a[3]&&d.witness_steps>=0&&d.witness_steps<=d.remaining)||
    (status=="IMPOSSIBLE"&&!a[3]&&d.lower_bound>d.remaining)||
    (status=="UNKNOWN"&&!a[3]),"unsupported policy evidence");
 ck(d.b4_merged&&a[4]==a[3],"direct lawful B4 not merged or disagrees");
 ck(d.additional_bytes<=1024&&c.own_bytes()+m.own_bytes()+d.additional_bytes<=65536,"policy state outside cap");
 l.own_max=std::max(l.own_max,c.own_bytes()+m.own_bytes()+d.additional_bytes);
 std::string bits;for(bool v:a)bits+=v?'1':'0';
 commits<<'\t'<<bits<<'\t'<<status<<'\t'<<d.lower_bound<<'\t'<<d.witness_steps<<'\t'<<d.remaining<<'\n';
 l.row("choice",",\"owner\":",o,",\"bits\":\"",bits,"\",\"kind\":\"",d.status,"\",\"lower_bound\":",d.lower_bound,",\"witness_steps\":",d.witness_steps,",\"remaining\":",d.remaining,",\"b4_merged\":",tf(d.b4_merged),",\"extra_bytes\":",d.additional_bytes,",\"history_bytes\":",v.history_bytes,",\"first_sources\":",destinations(v),",\"scene\":",eval11::scene(c.scene()),",\"optional_id\":",opt.id,",\"selector\":",opt.selector,",\"pool_count\":",opt.sites,",\"optional_target\":",target_field(opt));
}
void run1(Log& log,const std::vector<Case>& maps){
 Controls controls;std::ostringstream tickets,commits;
 for(const auto& z:maps){
  Carry c=Carry::birth(z.seed,z.ref,bool(z.swap),gnle3::law((z.o-1)%4),U(z.o),wid(z.o));
  Memory m=Memory::birth(z.o,wid(z.o));const auto b=c.audit_state();
  log.row("birth",",\"owner\":",z.o,",\"world\":",wid(z.o),",\"seed\":",z.seed,",\"ref\":",z.ref,",\"swap\":",z.swap,",\"order\":[",z.first,",",3-z.first,",",z.third,"],\"selectors\":[",z.selector[0],",",z.selector[1],",",z.selector[2],"],\"size\":",b.layout.n,",\"walls_stations\":\"",grid(b),"\",\"start\":",eval11::xy(b.layout.start),",\"state\":",state(c),",\"actor\":",eval11::obs(c.view()),",\"records\":",m.event_count(),",\"granted\":",tf(m.granted()));
  Recorder r{log,controls,z.o,-1,m,true};
  auto prefix=gnle13::prefix(c,z.first,{z.selector[0],z.selector[1]},r.hooks());
  const bool settled=!c.pending()&&!c.view().holding&&!m.pending_move();
  const bool ready=std::string(prefix.status)=="CHOICE_READY";
  ck(prefix.moves==m.event_count()&&prefix.moves<=2,"prefix count/ledger");
  if(ready)ck(settled&&!c.done()&&c.view().remaining>0&&prefix.moves==2&&m.granted()&&!m.finished()&&m.event(0).id!=m.event(1).id,"illegal common cut");
  if(settled){
   auto bytes=gnle12::pack_joint(c,m);artifact(cutpath(log,z.o),bytes);
   if(!controls.c[4]){bool mismatch=false;try{(void)gnle12::open_joint(bytes,z.o+1,wid(z.o));}catch(const std::invalid_argument&){mismatch=true;}ctl(log,controls,4,z.o,mismatch);}
  }else partial(log,"prefix-partial-"+std::to_string(z.o),c);
  log.row("cut",",\"owner\":",z.o,",\"status\":\"",prefix.status,"\",\"moves\":",prefix.moves,",\"ready\":",tf(ready),",\"settled\":",tf(settled),",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"goal\":",tf(m.granted()&&!m.finished()),",\"records\":",m.event_count());
  tickets<<z.o<<'\t'<<int(ready)<<'\t'<<int(settled)<<'\t'<<z.third<<'\t'<<z.selector[2];
  commits<<z.o<<'\t'<<int(ready);
  if(!ready){
   tickets<<"\t0\tnull\n";commits<<"\t-\n";
   log.row("no_choice",",\"owner\":",z.o,",\"status\":\"",prefix.status,"\"");continue;
  }
  const auto v=m.project(2);ck(v.pending&&v.certifies_original&&v.destination[0]&&v.destination[1],"genuine first-origin evidence absent");
  const auto before=gnle12::pack_joint(c,m);const auto frozen_hooks=r.hooks();const auto opt=gnle13::freeze_optional(c,z.third,z.selector[2],&frozen_hooks);
  ck(opt.id==z.third&&opt.selector==z.selector[2],"optional control ticket changed");
  tickets<<'\t'<<opt.sites<<'\t'<<target_field(opt)<<'\n';
  // B0--B4 getter receives only the actor-readable cut/initial pickup sources, NEVER birth truth,
  // completed physical outcomes, future maps, cut qualification counters or any other owner.
  const auto actorpack=c.actor_bytes();artifact(log.dir/("decision-own-"+std::to_string(z.o)+".bin"),actorpack);
  const auto ds=gnle13::decide(c,v,opt,actorpack);
  emit_decision(log,z.o,c,m,v,opt,ds,commits);
  ck(gnle12::pack_joint(c,m)==before,"decisions consumed actions or mutated settled source");
 }
 // Failure to publish the complete corpus prevents the independently launched suffix process.
 // P2 reads only the public-intent binding here; deliberately no prediction column in this ticket.
 eval11::publish(log.dir/"tickets.tsv",tickets.str());
 eval11::publish(log.dir/"precommit.tsv",commits.str());
 log.row("decisions_sealed",",\"cohort\":24,\"no_branch_executed\":true");
}
void run2(Log& l){
 l.prev(1);Controls controls;std::istringstream ts(eval11::textfile(l.dir/"tickets.tsv"));std::string line;
 for(int o=1;o<=24;++o){
  ck(bool(std::getline(ts,line)),"truncated continuation tickets");auto f=eval11::split(line);
  ck(f.size()==7&&eval11::number(f[0])==U(o)&&(f[1]=="0"||f[1]=="1")&&(f[2]=="0"||f[2]=="1"),"invalid continuation ticket");
  bool ready=f[1]=="1",settled=f[2]=="1";int id=int(eval11::number(f[3]));U sel=eval11::number(f[4]);
  ck((id==1||id==2)&&(!ready||settled),"invalid optional task binding");
  if(!settled){l.row("no_settled_cut",",\"owner\":",o);continue;}
  const auto cut=eval11::read_bytes(cutpath(l,o),Memory::JointLimit);
  {
   auto opened=gnle12::open_joint(cut,o,wid(o));auto& c=opened.first;auto& m=opened.second;
   ck(gnle12::pack_joint(c,m)==cut,"fresh open mismatch");
   l.row("reopened",",\"owner\":",o,",\"bytes\":",cut.size(),",\"world\":",wid(o),",\"state\":",state(c),",\"records\":",m.event_count(),",\"ready\":",tf(ready),",\"grant_step\":",m.grant_step(),",\"goal\":",tf(m.granted()&&!m.finished()));
  }
  if(!ready)continue;
  // The sole two branches: arm 0 physically returns immediately, arm 1 physically pursues
  // the optional move then returns. Same immutable cut, same task, first-origin restoration.
  for(int arm=0;arm<=1;++arm){
   if(arm==1&&f[6]=="null"){
    // By definition relocate returns NO_LAWFUL_OPTION before a native action. Same actual
    // RETURN is already present. No duplicate life or false CONTINUE success.
    l.row("no_option_alias",",\"owner\":",o,",\"intent_arm\":1,\"native_arm\":0,\"extra_native_actions\":0,\"optional_done\":false");continue;
   }
   auto life=gnle12::open_joint(cut,o,wid(o));auto&c=life.first;auto&m=life.second;
   const auto q=gnle13::freeze_optional(c,id,sel);const auto v=m.project(2);
   ck(v.pending&&v.certifies_original&&q.id==id&&q.selector==sel&&std::to_string(q.sites)==f[5]&&target_field(q)==f[6]&&gnle12::pack_joint(c,m)==cut,"branch did not receive original saved cut/optional");
   l.row("branch_start",",\"owner\":",o,",\"arm\":",arm,",\"start\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"destination\":",destinations(v),",\"optional_id\":",id,",\"selector\":",sel,",\"pool_count\":",q.sites,",\"optional_target\":",target_field(q),",\"history_bytes\":",v.history_bytes);
   int s=c.step(),ch=c.cost();Recorder r{l,controls,o,arm,m,false};
   auto w=gnle13::suffix(c,m,q,arm==1,r.hooks());
   bool safe=!c.pending()&&!c.view().holding&&!m.pending_move();
   if(safe)artifact(armend(l,o,arm),gnle12::pack_joint(c,m));
   else partial(l,"end-partial-"+std::to_string(o)+"-"+std::to_string(arm),c);
   ck(!w.restored||(w.restore.endpoints&&m.finished()),"unwitnessed actor completion");
   l.row("suffix",",\"owner\":",o,",\"arm\":",arm,",\"optional_status\":\"",w.optional_status,"\",\"optional_done\":",tf(w.optional_done),",\"status\":\"",w.restore.status,"\",\"restore_moves\":",w.restore.moves,",\"replans\":",w.restore.replans,",\"endpoints\":",tf(w.restore.endpoints),",\"claimed_complete\":",tf(w.restored),",\"finished\":",tf(m.finished()),",\"settled\":",tf(safe),",\"records\":",m.event_count(),",\"steps\":",c.step()-s,",\"cost\":",c.cost()-ch,",\"state\":",state(c));
  }
 }
 ck(!std::getline(ts,line),"extra continuation tickets");
}
} // namespace eval13
int main(int n,char**v){
 try{
  if(n==4&&std::string(v[1])=="p1"){auto z=eval13::read_cases(v[2]);eval11::Log l(v[3],1);eval13::run1(l,z);l.finish();return 0;}
  if(n==3&&std::string(v[1])=="p2"){eval11::Log l(v[2],2);eval13::run2(l);l.finish();return 0;}
  throw std::invalid_argument("expected p1 MAPS out or p2 out");
 }catch(const std::exception&e){std::cerr<<"GNLE13_STOP: "<<e.what()<<'\n';return 1;}
}
