#include "activity.hpp"
#include "memory.hpp"
#include "reach.hpp"
#include "../growth_13/eval_io.hpp"
#include <iostream>

namespace eval12 {
using gnle12::Carry; using gnle12::Memory; using gnle12::Point; using gnle12::Hooks;
using eval11::ck; using eval11::U; using eval11::Log; using eval11::Bytes; namespace fs=std::filesystem;
using Act=gnle::Action;
struct Case {int o,ref,swap,first,third;U seed;std::array<U,3> selector;};
inline U wid(int o){return 140000U+U(o);}
std::vector<Case> read_cases(const fs::path&p){
 std::vector<Case> a;std::set<U> seeds;int f=0,t=0;std::istringstream in(eval11::textfile(p));std::string line;
 while(std::getline(in,line)){auto s=eval11::split(line);ck(s.size()==9&&a.size()<16,"corpus shape");
 std::array<U,9> n{};for(int j=0;j<9;++j)n[j]=eval11::number(s[j]);ck(n[0]==a.size()+1&&(n[2]==1||n[2]==2)&&n[3]<=1&&(n[4]==1||n[4]==2)&&(n[5]==1||n[5]==2)&&seeds.insert(n[1]).second,"corpus identity/order");
 a.push_back({int(n[0]),int(n[2]),int(n[3]),int(n[4]),int(n[5]),n[1],{n[6],n[7],n[8]}});f+=n[4]==1;t+=n[5]==1;}
 ck(a.size()==16&&f==8&&t==8,"corpus balance");return a;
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
void run1(Log& log,const std::vector<Case>& maps){
 int readyc=0,three=0,feasible=0,uncertain=0;Controls controls;Bytes earlier_life;int previous_owner=0;
 std::string admission;
 for(const auto& z:maps){
  Carry c=Carry::birth(z.seed,z.ref,bool(z.swap),gnle3::law((z.o-1)%4),U(z.o),wid(z.o));Memory m=Memory::birth(z.o,wid(z.o));
  const auto birth=c.audit_state();const Pair origin=positions(birth);
  log.row("birth",",\"owner\":",z.o,",\"world\":",wid(z.o),",\"seed\":",z.seed,",\"ref\":",z.ref,",\"swap\":",z.swap,",\"order\":[",z.first,",",3-z.first,",",z.third,"],\"selectors\":[",z.selector[0],",",z.selector[1],",",z.selector[2],"],\"size\":",birth.layout.n,",\"walls_stations\":\"",grid(birth),"\",\"start\":",eval11::xy(birth.layout.start),",\"state\":",state(c),",\"actor\":",eval11::obs(c.view()),",\"records\":",m.event_count(),",\"granted\":",tf(m.granted()));
  if(!controls.c[2]){auto ctrl=gnle12::open_joint(gnle12::pack_joint(c,m),z.o,wid(z.o));Recorder cr{log,controls,z.o,9,ctrl.second,false};auto preturn=ctrl.first.step(),precharge=ctrl.first.cost();
   auto r=gnle12::paid_action(ctrl.first,Act::Drop,cr.hooks());ctl(log,controls,2,z.o,!r.dropped&&ctrl.second.event_count()==0&&!ctrl.second.pending_move()&&ctrl.first.step()==preturn+1&&ctrl.first.cost()==precharge+r.cost);}
  Recorder rec{log,controls,z.o,-1,m,true};
  const auto work=gnle12::perform_prefix(c,z.first,z.third,z.selector,rec.hooks());
  bool ready=std::string(work.status)=="PREFIX_READY"&&work.moves==3;bool settled=!c.pending()&&!c.view().holding&&!m.pending_move();
  const auto st=c.audit_state();const Pair now=positions(st);bool unique=false;PathProof proof;
  if(ready){
   ck(settled&&m.granted()&&!m.finished()&&m.event_count()==3,"fake three-move cut");
   for(int j=0;j<2;++j){int recent=-1,first=-1;for(int k=0;k<m.event_count();++k){const auto&e=m.event(k);if(e.id==j+1){int pos=(e.from.y+birth.layout.start.y)*birth.layout.n+e.from.x+birth.layout.start.x;if(first<0)first=pos;recent=pos;}}
    ck(first==origin[j]&&recent>=0,"true first move disagrees with birth inventory");
    if(origin[j]!=recent&&recent!=now[j]&&origin[j]!=now[j])unique=true;}
   proof=prove(st,origin);++readyc;three+=unique;feasible+=proof.code==1;uncertain+=proof.code<0;
   if(!controls.c[3]){auto a=m.project(2),b=m.project(1);const auto&e=m.event(2);const auto& first=m.event(e.id==m.event(0).id?0:1);
    ctl(log,controls,3,z.o,a.destination[e.id-1]&&b.destination[e.id-1]&&eq(*a.destination[e.id-1],first.from)&&eq(*b.destination[e.id-1],e.from)&&!eq(first.from,e.from));}
  }
  if(settled){Bytes b=gnle12::pack_joint(c,m);artifact(cutpath(log,z.o),b);
   if(!controls.c[4]&&m.event_count()>0){if(!previous_owner){earlier_life=b;previous_owner=z.o;}else{
     auto previous=gnle12::open_joint(earlier_life,previous_owner,wid(previous_owner));bool outer=false,substitution=false;
     try{(void)gnle12::open_joint(earlier_life,z.o,wid(z.o));}catch(const std::invalid_argument&){outer=true;}
     try{(void)gnle12::pack_joint(c,previous.second);}catch(const std::invalid_argument&){substitution=true;}
     log.row("foreign_history",",\"owner\":",z.o,",\"previous_owner\":",previous_owner,",\"previous_events\":",previous.second.event_count(),",\"current_events\":",m.event_count(),",\"outer_rejected\":",tf(outer),",\"substitution_rejected\":",tf(substitution));
     ctl(log,controls,4,z.o,outer&&substitution&&previous.second.event_count()>0&&gnle12::pack_joint(c,m)==b);
    }}}
  else{artifact(log.dir/("partial-world-"+std::to_string(z.o)+".bin"),c.world_bytes());artifact(log.dir/("partial-actor-"+std::to_string(z.o)+".bin"),c.actor_bytes());}
  log.row("cut",",\"owner\":",z.o,",\"status\":\"",work.status,"\",\"moves\":",work.moves,",\"ready\":",tf(ready),",\"settled\":",tf(settled),",\"distinct\":",tf(unique),",\"path_code\":",proof.code,",\"visited\":",proof.visits,",\"witness\":\"",proof.path,"\",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"goal\":",tf(m.granted()&&!m.finished()),",\"records\":",m.event_count());
  admission+=std::to_string(z.o)+"\t"+std::to_string(settled)+"\t"+std::to_string(ready)+"\n";
 }
 const bool ga=readyc>=12&&three>=8&&feasible>=8;
 log.row("gateA",",\"ready\":",readyc,",\"distinct\":",three,",\"feasible\":",feasible,",\"uncertified\":",uncertain,",\"pass\":",tf(ga));
 eval11::publish(log.dir/"admission.tsv",admission+"G\t"+std::to_string(ga)+"\n");
}
void run2(Log& log){
 log.prev(1);Controls ctr;std::istringstream in(eval11::textfile(log.dir/"admission.tsv"));std::string line;
 std::array<bool,16> settled{},ready{};bool gate=false;
 for(int i=0;i<16;++i){ck(bool(std::getline(in,line)),"missing admission");auto f=eval11::split(line);ck(f.size()==3&&eval11::number(f[0])==U(i+1)&&eval11::number(f[1])<=1&&eval11::number(f[2])<=1,"bad admission");
  settled[i]=f[1]=="1";ready[i]=f[2]=="1";ck(!ready[i]||settled[i],"qualified cut was not settled");}
 ck(bool(std::getline(in,line))&&(line=="G\t0"||line=="G\t1"),"missing fixed Gate A");gate=line=="G\t1";ck(!std::getline(in,line),"unexpected trailing row");
 for(int i=0;i<16;++i){
  int o=i+1;if(!settled[i]){log.row("no_settled_cut",",\"owner\":",o);continue;}
  const Bytes cut=eval11::read_bytes(cutpath(log,o),Memory::JointLimit);
  {
   auto opened=gnle12::open_joint(cut,o,wid(o));const auto& c=opened.first;const auto&m=opened.second;
   ck(gnle12::pack_joint(c,m)==cut,"fresh open did not reproduce cut bytes");
   log.row("reopened",",\"owner\":",o,",\"world\":",wid(o),",\"bytes\":",cut.size(),",\"state\":",state(c),",\"records\":",m.event_count(),",\"goal\":",tf(m.granted()&&!m.finished()),",\"grant_step\":",m.grant_step(),",\"new_bytes\":",m.own_bytes(),",\"ready\":",tf(ready[i]));
  }
  if(!ready[i]||!gate)continue;
  for(int arm=0;arm<=3;++arm){
   // Isolated in-memory branch COPY decoded from the exact same authentic immutable
   // cut. Only the selected limited readout enters the identical navigation worker.
   auto life=gnle12::open_joint(cut,o,wid(o));auto& c=life.first;auto& m=life.second;
   const auto v=m.project(arm);ck(v.pending&&!m.finished()&&gnle12::pack_joint(c,m)==cut,"branch start not original goal/cut");
   log.row("projection",",\"owner\":",o,",\"arm\":",arm,",\"start\":",state(c),",\"destination\":",destinations(v),",\"bytes\":",v.history_bytes,",\"certificate\":",tf(v.certifies_original));
   if(arm==3){const auto direct=m.project(4);ck(destinations(direct)==destinations(v)&&direct.pending==v.pending&&direct.certifies_original==v.certifies_original,"B4 independent direct query divergence: stop before action");
    log.row("B4",",\"owner\":",o,",\"destination\":",destinations(direct),",\"bytes\":",direct.history_bytes,",\"merged\":true");}
   Recorder rec{log,ctr,o,arm,m,false};const int s=c.step(),cost=c.cost();const auto work=gnle12::perform_restore(c,v.destination,v.pending,rec.hooks());
   bool claim=m.finish_if_observed(c,v);ck(!claim||work.endpoints,"unwitnessed endpoint completion");const bool stable=!c.pending()&&!m.pending_move()&&!c.view().holding;
   if(stable){const Bytes end=gnle12::pack_joint(c,m);artifact(armend(log,o,arm),end);
    if(claim&&!ctr.c[6]){
      auto fresh=gnle12::open_joint(eval11::read_bytes(armend(log,o,arm),Memory::JointLimit),o,wid(o));auto&c2=fresh.first;auto&m2=fresh.second;
      auto inactive=m2.project(arm);Recorder cg{log,ctr,o,10,m2,false};auto end_again=gnle12::perform_restore(c2,inactive.destination,inactive.pending,cg.hooks());
      ctl(log,ctr,6,o,m2.finished()&&!inactive.pending&&!m2.finish_if_observed(c2,inactive)&&std::string(end_again.status)=="NO_ACTIVE_GOAL"&&!end_again.moves&&c2.cost()==c.cost()&&c2.step()==c.step()&&gnle12::pack_joint(c2,m2)==end);
    }
   }else{artifact(log.dir/("end-partial-world-"+std::to_string(o)+"-"+std::to_string(arm)+".bin"),c.world_bytes());artifact(log.dir/("end-partial-actor-"+std::to_string(o)+"-"+std::to_string(arm)+".bin"),c.actor_bytes());}
   if(arm==0&&!ctr.c[7])ctl(log,ctr,7,o,!v.destination[0]&&!v.destination[1]&&std::string(work.status)=="UNKNOWN"&&!claim&&m.granted()&&!m.finished()&&!work.moves&&s==c.step()&&cost==c.cost()&&gnle12::pack_joint(c,m)==cut);
   log.row("suffix",",\"owner\":",o,",\"arm\":",arm,",\"status\":\"",work.status,"\",\"moves\":",work.moves,",\"replans\":",work.replans,",\"nominated_endpoints\":",tf(work.endpoints),",\"claimed_complete\":",tf(claim),",\"finished\":",tf(m.finished()),",\"settled\":",tf(stable),",\"records\":",m.event_count(),",\"steps\":",c.step()-s,",\"cost\":",c.cost()-cost,",\"history_bytes\":",v.history_bytes,",\"state\":",state(c));
  }
 }
}
}
int main(int n,char**v){
 try{
  if(n==4&&std::string(v[1])=="p1"){auto z=eval12::read_cases(v[2]);eval11::Log l(v[3],1);eval12::run1(l,z);l.finish();return 0;}
  if(n==3&&std::string(v[1])=="p2"){eval11::Log l(v[2],2);eval12::run2(l);l.finish();return 0;}
  throw std::invalid_argument("expected p1 MAPS out or p2 out");
 }catch(const std::exception&e){std::cerr<<"GNLE12_STOP: "<<e.what()<<'\n';return 1;}
}
