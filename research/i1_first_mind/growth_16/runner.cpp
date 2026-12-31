#include "activity.hpp"
#include "policy.hpp"
#include "../growth_14/reach.hpp"
#include "../growth_13/eval_io.hpp"
#include <iostream>
namespace eval14 {
using Pair=eval12::Pair;using eval12::positions;
using gnle12::Carry;using gnle12::Memory;using gnle12::Point;using gnle12::Hooks;
using eval11::ck;using eval11::U;using eval11::Bytes;namespace fs=std::filesystem;using Act=gnle::Action;
struct Log:eval11::Log{
 using eval11::Log::Log;
 // GNLE11 used P3 only for epilogue; GNLE14 genuinely continues remaining B3 lives there.
 template<class...T> void row(const char* kind,T&&...parts){
  if(phase!=3){eval11::Log::row(kind,std::forward<T>(parts)...);return;}
  std::ostringstream o;o<<"{\"type\":\""<<kind<<"\",\"phase\":3,\"seq\":"<<++count<<",\"pid\":"<<::getpid();(o<<...<<parts);o<<"}\n";
  auto s=o.str();ck(bytes+s.size()<=18*1024*1024,"phase 3 raw cap");bytes+=s.size();f<<s;f.flush();ck(bool(f),"raw write failure");
 }
};
struct Case {int o,ref,swap,kind,first;U seed;std::array<U,2> selector;};
inline U wid(int o){return 160000U+U(o);}
std::vector<Case> read_cases(const fs::path&p){
 std::vector<Case>a;std::set<U> ids;std::array<int,3> classes{};int f1=0;std::istringstream in(eval11::textfile(p));std::string line;
 while(std::getline(in,line)){auto s=eval11::split(line);ck(s.size()==8&&a.size()<16,"corpus shape");std::array<U,8> v{};
 for(int j=0;j<8;++j)v[j]=eval11::number(s[j]);
 ck(v[0]==a.size()+1&&v[2]>=1&&v[2]<=2&&v[3]<=1&&v[4]<=2&&v[5]>=1&&v[5]<=2&&ids.insert(v[1]).second,"corpus row");
 a.push_back({int(v[0]),int(v[2]),int(v[3]),int(v[4]),int(v[5]),v[1],{v[6],v[7]}});++classes[v[4]];f1+=v[5]==1;}
 ck(a.size()==16&&classes==std::array<int,3>{8,4,4}&&f1==8,"corpus balance");return a;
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
  };
  h.on_paid=[this](const Carry&c,const gnle11::Paid&r,Point frontxy){m.paid(pre,prebody,r,c);++l.actions;l.cost+=r.cost;
   l.own_max=std::max(l.own_max,c.own_bytes()+m.own_bytes());ck(l.own_max<=65536&&m.own_bytes()<=1024&&m.event_count()<=8,"owner memory cap");
   l.row("receipt",",\"owner\":",id,",\"arm\":",arm,",\"step\":",r.commit.step,",\"action\":",int(r.commit.action),",\"front\":",eval11::xy(frontxy),",\"move\":",tf(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"halt\":",tf(r.halted),",\"charge\":",r.cost,",\"total\":",r.total,",\"view\":",eval11::obs(r.next),",\"records\":",m.event_count(),",\"pending_move\":",tf(m.pending_move()),",\"new_bytes\":",m.own_bytes());
   if(r.dropped){ck(m.event_count()==n_before+1,"missing paid event");const auto& e=m.event(m.event_count()-1);
    l.row("event",",\"owner\":",id,",\"arm\":",arm,",\"serial\":",e.seq,",\"id\":",e.id,",\"from\":",eval11::xy(e.from),",\"to\":",eval11::xy(e.to),",\"pick\":",e.pick_step,",\"drop\":",e.drop_step,",\"pick_total\":",e.pick_total,",\"drop_total\":",e.drop_total,",\"prepost\":[",e.pick_pre,",",e.pick_post,",",e.drop_pre,",",e.drop_post,"],\"activity\":",e.activity,",\"result\":",tf(e.result));}
   l.guard();};
  h.on_sites=[this](int k,int obj,U draw,const std::vector<Point>&pool,std::optional<Point> s){
   l.row("sites",",\"owner\":",id,",\"arm\":",arm,",\"move\":",k,",\"id\":",obj,",\"draw\":",draw,",\"pool\":",point_list(pool),",\"chosen\":",loc(s));};
  h.on_goal=[this](const Carry&c){ck(arm==-1&&!m.granted(),"task reissue/non-prefix grant");m.grant(c);   l.row("grant",",\"owner\":",id,",\"step\":",c.step(),",\"scene\":",eval11::scene(c.scene()));};
  h.on_decision=[this](int obj,std::optional<Point> p,const char*s){l.row("decision",",\"owner\":",id,",\"arm\":",arm,",\"id\":",obj,",\"target\":",loc(p),",\"kind\":\"",s,"\"");};
  return h;
 }
};
void partial(Log& l,const std::string& name,const Carry& c){
 artifact(l.dir/(name+"-world.bin"),c.world_bytes());artifact(l.dir/(name+"-actor.bin"),c.actor_bytes());
}
bool settled(const Carry& c,const Memory& m){return !c.pending()&&!c.view().holding&&!m.pending_move();}
using Proof=eval12::PathProof;
// Privileged PRE-strategy source qualification ONLY. A scripted finite witness is valid here,
// never as the candidate. BFS permits physical forward/turn/pick/drop with the true body
// and the remaining native horizon. Fixed macro witnesses failing do NOT imply impossibility.
Proof ordered_witness(const gnle::State& s,const Pair& goals,const std::vector<std::pair<int,int>>& macro){
 const auto& g=s.layout;int N=g.n*g.n;auto occ=positions(s);
 if(s.terminal||s.holding||N>121||N<1)return {};
 std::vector<std::pair<int,int>> op;
 for(auto z:macro){int id=z.first,t=z.second,k=id-1;if(k<0||k>=2||occ[k]<0||t<0||t>=N||g.cells[t].wall||g.cells[t].station||occ[k]==t||occ[1-k]==t)return {};
  op.push_back({3,occ[k]});op.push_back({4,t});occ[k]=t;}
 if(occ!=goals)return {};
 const int L=int(op.size()),B=128-s.steps;int count=(L+1)*4*N;std::vector<int> par(count,-1),act(count,-1),dist(count,-1);std::queue<int> q;
 auto code=[&](int k,int p,int d){return 4*(k*N+p)+d;};int init=code(0,s.pos.y*g.n+s.pos.x,s.dir);dist[init]=0;q.push(init);int visited=0;
 while(!q.empty()){int u=q.front();q.pop();++visited;int k=u/(4*N),p=u/4%N,d=u%4;
  if(k==L){std::string path;for(int v=u;v!=init;v=par[v])path.push_back(char('0'+act[v]));std::reverse(path.begin(),path.end());return {1,visited,path};}
  if(dist[u]>=B)continue;
  auto push=[&](int v,int a){if(dist[v]<0){dist[v]=dist[u]+1;par[v]=u;act[v]=a;q.push(v);}};
  push(code(k,p,(d+3)%4),1);push(code(k,p,(d+1)%4),2);int f=eval12::front(g,p,d);
  if(f>=0){push(code(k,f,d),0);if(f==op[k].second)push(code(k+1,p,d),op[k].first);}
 }
 return {-1,visited,{}};
}
Proof prequalify(const gnle::State& s,const Pair& goals,int kind){
 if(kind!=0)return eval12::prove(s,goals);
 auto p=positions(s);int total=0;
 for(int id:{1,2})for(int b=0;b<int(s.layout.cells.size());++b){
  if(s.layout.cells[b].wall||s.layout.cells[b].station||b==goals[0]||b==goals[1])continue;
  if(p[id-1]!=goals[2-id]||p[2-id]!=goals[id-1])return {};
  auto w=ordered_witness(s,goals,{{id,b},{3-id,goals[2-id]},{id,goals[id-1]}});total+=w.visits;
  if(w.code==1){w.visits=total;return w;}
 }
 auto w=eval12::prove(s,goals);w.visits+=total;return w;
}
struct Ticket {int o,kind,first,settled,ready;Pair goals;};
bool classmatch(const Ticket& t,const Carry& c,const Memory& m){
 if(!settled(c,m)||c.done()||!m.granted()||m.finished())return false;
 auto p=positions(c.audit_state());int i=t.first-1,j=1-i;const auto&g=t.goals;
 if(p[i]<0||p[j]<0||m.event_count()!=(t.kind==0?3:2)||m.event(0).id!=i+1||m.event(1).id!=j+1)return false;
 const bool ineutral=p[i]!=g[i]&&p[i]!=g[j],jneutral=p[j]!=g[i]&&p[j]!=g[j];
 return t.kind==0?(m.event(2).id==i+1&&p[i]==g[j]&&p[j]==g[i]):t.kind==1?(ineutral&&p[j]==g[i]):(ineutral&&jneutral&&p[i]!=p[j]);
}
std::vector<Ticket> tickets(const Log& l){
 std::vector<Ticket>a;std::istringstream in(eval11::textfile(l.dir/"tickets.tsv"));std::string s;
 while(std::getline(in,s)){auto f=eval11::split(s);ck(f.size()==7&&a.size()<16,"ticket shape");std::array<int,7>n{};
  for(int j=0;j<7;++j){auto q=eval11::number(f[j]);ck(q<=121,"ticket range");n[j]=int(q);}
  ck(n[0]==int(a.size())+1&&n[1]<=2&&n[2]>=1&&n[2]<=2&&n[3]<=1&&n[4]<=n[3]&&n[5]!=n[6],"ticket identity");
  a.push_back({n[0],n[1],n[2],n[3],n[4],{n[5],n[6]}});}
 ck(a.size()==16,"missing ticket");return a;
}
void run1(Log& l,const std::vector<Case>&a){
 Controls ctlset;std::ostringstream t;
 for(auto& z:a){
  auto c=Carry::birth(z.seed,z.ref,bool(z.swap),gnle3::law((z.o-1)%4),U(z.o),wid(z.o));auto m=Memory::birth(z.o,wid(z.o));
  const auto birth=c.audit_state();const auto g=positions(birth);
  l.row("birth",",\"owner\":",z.o,",\"world\":",wid(z.o),",\"seed\":",z.seed,",\"ref\":",z.ref,",\"swap\":",z.swap,",\"kind\":",z.kind,",\"first\":",z.first,",\"selectors\":[",z.selector[0],",",z.selector[1],"],\"size\":",birth.layout.n,",\"walls_stations\":\"",grid(birth),"\",\"start\":",eval11::xy(birth.layout.start),",\"state\":",state(c),",\"actor\":",eval11::obs(c.view()),",\"granted\":",tf(m.granted()),",\"records\":",m.event_count());
  Recorder r{l,ctlset,z.o,-1,m,false};auto w=gnle14::establish(c,static_cast<gnle14::Task>(z.kind),z.first,z.selector,r.hooks());
  Ticket tc{z.o,z.kind,z.first,int(settled(c,m)),int(w.ready),g};
  ck(w.moves==m.event_count()&&(!w.ready||classmatch(tc,c,m)),"prefix source counterfeit");
  if(tc.settled)artifact(cutpath(l,z.o),gnle12::pack_joint(c,m));else partial(l,"prefix-partial-"+std::to_string(z.o),c);
  l.row("cut",",\"owner\":",z.o,",\"status\":\"",w.status,"\",\"moves\":",w.moves,",\"ready\":",tf(tc.ready),",\"settled\":",tf(tc.settled),",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"goal\":",tf(m.granted()&&!m.finished()),",\"records\":",m.event_count());
  t<<z.o<<'\t'<<z.kind<<'\t'<<z.first<<'\t'<<tc.settled<<'\t'<<tc.ready<<'\t'<<g[0]<<'\t'<<g[1]<<'\n';
 }
 eval11::publish(l.dir/"tickets.tsv",t.str());l.row("all_prefixes_sealed",",\"owners\":16");
}
bool qualify(Log& l,const std::vector<Ticket>& a){
 std::array<int,3> counts{};int reachable=0;
 for(const auto& t:a){if(!t.settled){ck(!t.ready,"unsettled marked ready");continue;}
  const auto raw=eval11::read_bytes(cutpath(l,t.o),Memory::JointLimit);auto life=gnle12::open_joint(raw,t.o,wid(t.o));auto&c=life.first;auto&m=life.second;
  ck(gnle12::pack_joint(c,m)==raw&&bool(t.ready)==classmatch(t,c,m),"fresh byte/qualification mismatch");
  Proof w;bool ran=false;if(t.ready){++counts[t.kind];ran=true;w=prequalify(c.audit_state(),t.goals,t.kind);if(t.kind==0&&w.code==1)++reachable;}
  l.row("reopened",",\"owner\":",t.o,",\"bytes\":",raw.size(),",\"world\":",wid(t.o),",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"records\":",m.event_count(),",\"ready\":",tf(t.ready),",\"goal\":",tf(m.granted()&&!m.finished()),",\"proof_attempted\":",tf(ran),",\"path_code\":",w.code,",\"proof_visits\":",w.visits,",\"witness\":\"",w.path,"\"");
 }
 bool pass=counts[0]>=6&&reachable>=4&&counts[1]>=3&&counts[2]>=3;
 l.row("gateA",",\"swap\":",counts[0],",\"reachable_swap\":",reachable,",\"oneway\":",counts[1],",\"ordinary\":",counts[2],",\"pass\":",tf(pass));
 return pass;
}
struct Mid{int owner=0,prestep=0,precost=0,events=0,moves=0,buffer=0,replans=0;};
std::size_t workspace(int arm){return arm<3?0:gnle14::policy_workspace(arm);}
void done(Log&l,const Ticket&t,int arm,Carry&c,Memory&m,const char*status,int moves,int stage,int plans,int s,int ch){
 bool good=settled(c,m);
 if(good)artifact(armend(l,t.o,arm),gnle12::pack_joint(c,m));else partial(l,"end-partial-"+std::to_string(t.o)+"-"+std::to_string(arm),c);
 l.row("suffix",",\"owner\":",t.o,",\"arm\":",arm,",\"status\":\"",status,"\",\"moves\":",moves,",\"buffers\":",stage,",\"replans\":",plans,",\"claimed_complete\":",tf(m.finished()),",\"settled\":",tf(good),",\"records\":",m.event_count(),",\"steps\":",c.step()-s,",\"cost\":",c.cost()-ch,",\"state\":",state(c));
}
void start(Log&l,const Ticket&t,int arm,const Carry&c,const Memory&m){
 const auto v=m.project(arm==2?3:2);auto sz=workspace(arm);ck(sz<=1024&&c.own_bytes()+m.own_bytes()+sz<=65536,"policy workspace cap");l.own_max=std::max(l.own_max,c.own_bytes()+m.own_bytes()+sz);
 l.row("branch_start",",\"owner\":",t.o,",\"arm\":",arm,",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"destination\":",destinations(v),",\"history_bytes\":",v.history_bytes,",\"workspace\":",(arm<3?std::string("null"):std::to_string(sz)),",\"common_actor_and_memory\":",c.own_bytes()+m.own_bytes(),",\"reverse_event_scratch\":",(arm==2?sizeof(gnle12::MoveEvent):0),",\"records\":",m.event_count());
}
using Life=std::pair<Carry,Memory>;
Life open_cut(const Log&l,const Ticket&t){auto bytes=eval11::read_bytes(cutpath(l,t.o),Memory::JointLimit);auto life=gnle12::open_joint(bytes,t.o,wid(t.o));ck(gnle12::pack_joint(life.first,life.second)==bytes,"different branch cut");return life;}
void comparator(Log&l,Controls&ct,const Ticket&t,int arm){
 auto life=open_cut(l,t);auto&c=life.first;auto&m=life.second;int s=c.step(),ch=c.cost();start(l,t,arm,c,m);
 Recorder r{l,ct,t.o,arm,m,false};auto h=r.hooks();auto w=gnle14::baseline(c,m,arm,h);
 ck(w.restored==m.finished(),"false baseline closure");done(l,t,arm,c,m,w.status,w.moves,w.staged,w.replans,s,ch);
}
bool same_dest(const gnle12::Targets&a,const gnle12::Targets&b){for(int i=0;i<2;++i)if(bool(a[i])!=bool(b[i])||(a[i]&&!eq(*a[i],*b[i])))return false;return true;}
void publish_mid(const Log&l,Mid m){std::ostringstream o;o<<m.owner<<'\t'<<m.prestep<<'\t'<<m.precost<<'\t'<<m.events<<'\t'<<m.moves<<'\t'<<m.buffer<<'\t'<<m.replans;eval11::publish(l.dir/"mid.tsv",o.str());}
Mid get_mid(const Log&l){auto f=eval11::split(eval11::textfile(l.dir/"mid.tsv"));ck(f.size()==7,"mid ticket shape");std::array<int,7>a{};
 for(int i=0;i<7;++i){auto v=eval11::number(f[i]);ck(v<=1000,"mid ticket range");a[i]=int(v);}ck(a[0]<=16&&a[1]<=128&&a[3]<=8,"mid ticket identity");return {a[0],a[1],a[2],a[3],a[4],a[5],a[6]};}
bool policy(Log&l,Controls&ct,const Ticket&t,int arm,bool allow_mid,Mid prior={}){
 bool resuming=prior.owner!=0;auto bytes=eval11::read_bytes(resuming?l.dir/"mid.bin":cutpath(l,t.o),Memory::JointLimit);
 auto life=gnle12::open_joint(bytes,t.o,wid(t.o));auto&c=life.first;auto&m=life.second;ck(gnle12::pack_joint(c,m)==bytes,"unexpected checkpoint bytes");
 auto orig=m.project(2);ck(orig.pending&&orig.certifies_original&&orig.destination[0]&&orig.destination[1],"no owned two-origin projection");
 int s=resuming?prior.prestep:c.step(),ch=resuming?prior.precost:c.cost(),moves=prior.moves,buffers=prior.buffer,replans=prior.replans;
 if(resuming){
  ck(arm==3&&t.o==prior.owner&&m.event_count()==prior.events&&m.granted()&&!m.finished()&&settled(c,m)&&prior.buffer>0,"bad mid-work reopen");
  l.row("mid_reopen",",\"owner\":",t.o,",\"arm\":3,\"state\":",state(c),",\"bytes\":",bytes.size(),",\"records\":",m.event_count(),",\"goals\":",destinations(orig),",\"grant_step\":",m.grant_step(),",\"goal_open\":true,\"same_wire\":true");
 }else start(l,t,arm,c,m);
 Recorder rec{l,ct,t.o,arm,m,false};auto h=rec.hooks();const char* end="INCOMPLETE";
 for(;;){
  if(!settled(c,m)){end="INCOMPLETE";break;}
  const auto v=m.project(2);ck(v.pending&&!m.finished()&&same_dest(v.destination,orig.destination),"original goal lost/replaced");
  int old=m.event_count(),nrem=Memory::MaxEvents-old;
  auto d=gnle14::next_transfer(c,v.destination,arm,nrem,v.pending);
  std::string st=d.status;
  l.row("proposal",",\"owner\":",t.o,",\"arm\":",arm,",\"kind\":\"",d.status,"\",\"id\":",d.id,",\"from\":",loc(d.from),",\"to\":",loc(d.to),",\"blocked_id\":",d.blocked_id,",\"blocked_target\":",loc(d.blocked_target),",\"plan_len\":",d.plan_len,",\"step\":",c.step(),",\"events_left\":",nrem,",\"original\":",destinations(v),",\"scene\":",eval11::scene(c.scene()),",\"active\":",tf(v.pending));
  if(st=="COMPLETE"){bool cert=m.finish_if_observed(c,v);end=cert?"COMPLETE":"UNCERTIFIED_ENDPOINTS";
   if(cert&&arm==3&&!ct.c[5]){const auto stable=gnle12::pack_joint(c,m);auto closed=m.project(2);int p=c.step();auto none=gnle14::next_transfer(c,closed.destination,arm,nrem,closed.pending);
    auto rejected=gnle14::apply_transfer(c,closed.destination,none,nrem,h,closed.pending);
    bool ok=std::string(none.status)=="NO_ACTIVE_GOAL"&&!none.actionable()&&!rejected.moved&&c.step()==p&&gnle12::pack_joint(c,m)==stable;
    l.row("guard_probe",",\"owner\":",t.o,",\"arm\":3,\"kind\":\"closed_no_repeat\",\"status\":\"",rejected.status,"\",\"zero_step_unchanged\":",tf(ok));ctl(l,ct,5,t.o,ok);}
   break;
  }
  if(!d.actionable()){end=d.status;break;}
  ck((st=="DIRECT"||st=="BUFFER")&&d.from&&d.to&&d.id>=1&&d.id<=2&&d.step==c.step()&&d.owner==c.owner()&&d.world==c.world()&&nrem>0,"unsupported actionable nomination");
  const bool temp=st=="BUFFER";
  if(temp){ck(d.blocked_target&&d.blocked_id>=1&&d.blocked_id<=2&&d.blocked_id!=d.id&&eq(*d.blocked_target,*d.from)&&eq(*d.blocked_target,*v.destination[d.blocked_id-1])&&c.item_at(*d.from)==d.id&&c.item_at(*d.to)==0&&!eq(*d.to,*v.destination[0])&&!eq(*d.to,*v.destination[1]),"buffer not sourced from actual blockage");
   if(arm==3&&!ct.c[1]){
    auto stable=gnle12::pack_joint(c,m);
    auto budget=gnle14::next_transfer(c,v.destination,arm,0,v.pending);
    auto noprogress=gnle14::apply_transfer(c,v.destination,d,0,h,v.pending);
    bool refused=std::string(budget.status)=="INCOMPLETE"&&!budget.actionable()&&!noprogress.moved&&std::string(noprogress.status)=="INCOMPLETE"&&gnle12::pack_joint(c,m)==stable&&!m.finished();
    l.row("guard_probe",",\"owner\":",t.o,",\"arm\":3,\"kind\":\"administrative_zero_slots\",\"status\":\"",noprogress.status,"\",\"physical_expiry\":false,\"zero_step_unchanged\":",tf(refused));ck(refused,"unfunded interface nomination acted");
    for(int k:{1,2}){
     auto invalid=d;if(k==1)invalid.to=*d.from;
     else{std::optional<Point> unknown;for(int y=-12;y<=12&&!unknown;++y)for(int x=-12;x<=12&&!unknown;++x)if(!c.item_at({x,y}))unknown=Point{x,y};ck(bool(unknown),"no unknown guard source");invalid.to=unknown;}
     auto rejected=gnle14::apply_transfer(c,v.destination,invalid,nrem,h,v.pending);
     bool ok=!rejected.moved&&std::string(rejected.status)==(k==1?"BLOCKED":"UNKNOWN")&&gnle12::pack_joint(c,m)==stable;
     l.row("guard_probe",",\"owner\":",t.o,",\"arm\":3,\"kind\":\"",k==1?"occupied":"unknown","\",\"target\":",loc(invalid.to),",\"status\":\"",rejected.status,"\",\"zero_step_unchanged\":",tf(ok));ctl(l,ct,k,t.o,ok);
    }}
   if(arm==3&&!ct.c[3])ctl(l,ct,3,t.o,v.pending&&!m.finished()&&v.certifies_original&&same_dest(v.destination,orig.destination));
  }else ck(eq(*d.to,*v.destination[d.id-1]),"nonbuffer failed to target original");
  int before_step=c.step();auto w=gnle14::apply_transfer(c,v.destination,d,nrem,h,v.pending);
  if(!w.moved){ck(m.event_count()==old,"failed transfer created complete event");
   l.row("transfer",",\"owner\":",t.o,",\"arm\":",arm,",\"decision_step\":",before_step,",\"kind\":\"",d.status,"\",\"status\":\"",w.status,"\",\"moved\":false,\"records\":",m.event_count(),",\"step\":",c.step());
   end=w.status;break;
  }
  ck(settled(c,m)&&w.from&&w.to&&eq(*w.from,*d.from)&&eq(*w.to,*d.to)&&m.event_count()==old+1,"unmatched real move");
  auto& e=m.event(old);ck(e.result&&e.id==d.id&&eq(e.from,*d.from)&&eq(e.to,*d.to),"claimed transfer not paid");
  ++moves;if(temp){++buffers;++replans;}auto current=m.project(2);
  bool cleared=temp&&d.blocked_target&&c.item_at(*d.blocked_target)==0&&c.item_at(*d.to)==d.id;
  ck(!temp||cleared,"temporary step did not free nominated original");
  l.row("transfer",",\"owner\":",t.o,",\"arm\":",arm,",\"decision_step\":",before_step,",\"kind\":\"",d.status,"\",\"id\":",d.id,",\"from\":",loc(d.from),",\"to\":",loc(d.to),",\"blocked_id\":",d.blocked_id,",\"blocked_target\":",loc(d.blocked_target),",\"status\":\"",w.status,"\",\"moved\":true,\"cleared\":",tf(cleared),",\"goal_open\":",tf(current.pending),",\"original\":",destinations(current),",\"records\":",m.event_count(),",\"step\":",c.step());
  if(temp&&arm==3){
   bool still_open=current.pending&&!m.finished()&&same_dest(current.destination,orig.destination)&&m.grant_step()>=0;
   if(!ct.c[4])ctl(l,ct,4,t.o,still_open&&cleared);
   if(!ct.c[6]){auto stable=gnle12::pack_joint(c,m);auto stale=gnle14::apply_transfer(c,current.destination,d,Memory::MaxEvents-m.event_count(),h,current.pending);
    bool ok=!stale.moved&&std::string(stale.status)=="STALE"&&gnle12::pack_joint(c,m)==stable;
    l.row("guard_probe",",\"owner\":",t.o,",\"arm\":3,\"kind\":\"old_proposal\",\"status\":\"",stale.status,"\",\"zero_step_unchanged\":",tf(ok));ctl(l,ct,6,t.o,ok);}
   if(allow_mid&&still_open){
    auto stable=gnle12::pack_joint(c,m);artifact(l.dir/"mid.bin",stable);publish_mid(l,{t.o,s,ch,m.event_count(),moves,buffers,replans});
    l.row("mid_save",",\"owner\":",t.o,",\"arm\":3,\"state\":",state(c),",\"bytes\":",stable.size(),",\"records\":",m.event_count(),",\"goals\":",destinations(current),",\"grant_step\":",m.grant_step(),",\"goal_open\":true");return true;
   }
  }
  ck(moves<=Memory::MaxEvents,"unbounded goal recursion");
 }
 done(l,t,arm,c,m,end,moves,buffers,replans,s,ch);return false;
}
void run2(Log&l){
 l.prev(1);Controls ct;auto a=tickets(l);bool go=qualify(l,a);
 eval11::publish(l.dir/"admitted.txt",std::string(go?"1":"0"));
 if(go){
  for(auto& t:a)if(t.ready)for(int arm:{0,1,2,4}){if(arm==4)policy(l,ct,t,arm,false);else comparator(l,ct,t,arm);}
  for(auto& t:a)if(t.ready&&policy(l,ct,t,3,true))return; // immediate process termination after sealed first actual buffer
 }
 publish_mid(l,{});
}
void run3(Log&l){
 l.prev(2);auto a=tickets(l);auto m=get_mid(l);Controls ct;
 if(!m.owner){ck(!fs::exists(l.dir/"mid.bin"),"orphan mid-work cut");l.row("no_mid_source",",\"available\":false");return;}
 ck(eval11::textfile(l.dir/"admitted.txt",1)=="1"&&a.at(m.owner-1).ready,"unqualified continuation");
 // Real P3; no duplicate prefix, buffer or successful branch, and no goal reissue.
 policy(l,ct,a.at(m.owner-1),3,false,m);
 for(auto&t:a)if(t.o>m.owner&&t.ready)policy(l,ct,t,3,false);
}
}
int main(int n,char**v){try{
 if(n==4&&std::string(v[1])=="p1"){auto a=eval14::read_cases(v[2]);eval14::Log l(v[3],1);eval14::run1(l,a);l.finish();return 0;}
 if(n==3&&std::string(v[1])=="p2"){eval14::Log l(v[2],2);eval14::run2(l);l.finish();return 0;}
 if(n==3&&std::string(v[1])=="p3"){eval14::Log l(v[2],3);eval14::run3(l);l.guard();l.row("end",",\"actions\":",l.actions,",\"charge\":",l.cost,",\"wait_ns\":",l.wait_ns,",\"own_max\":",l.own_max);eval11::publish(l.dir/"p3.done",std::to_string(::getpid())+"\t"+std::to_string(l.actions)+"\t"+std::to_string(l.cost)+"\t0");return 0;}
 throw std::invalid_argument("expected p1 MAPS output or p2/p3 output");
}catch(const std::exception&e){std::cerr<<"GNLE14_STOP: "<<e.what()<<'\n';return 1;}}
