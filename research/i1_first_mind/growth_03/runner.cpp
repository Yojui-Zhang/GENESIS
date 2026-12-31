// GNLE-01 evaluator only. Its layout, oracle, seeds and logs never enter Actor::decide.
#include "world.hpp"
#include "actor.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using namespace gnle;
using U=std::uint64_t;
const int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
constexpr int horizon=128;
static long long formal_steps=0,control_applies=0,mirror_applies=0,committed_rows=0;
static std::size_t max_private=0;
static int controls=0,obs_checked=0,checked_formal=0;
void need(bool ok,const std::string& s){if(!ok)throw std::runtime_error(s);}
std::string jstr(const std::string& s){
 std::ostringstream b;b<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')b<<'\\'<<c;else if(c<32)b<<'?';else b<<c;}b<<'"';return b.str();
}
void emit(const std::string& s){std::cout<<s<<'\n'<<std::flush;need(bool(std::cout),"raw output write failed");}
bool cell_eq(const Cell&a,const Cell&b){return a.wall==b.wall&&a.station==b.station&&a.object==b.object;}
bool pos_eq(Pos a,Pos b){return a.x==b.x&&a.y==b.y;}
bool layout_eq(const Layout&a,const Layout&b){
 return a.n==b.n&&pos_eq(a.start,b.start)&&a.dir==b.dir&&a.task==b.task&&a.target_object==b.target_object&&a.target_station==b.target_station&&a.cells.size()==b.cells.size()&&std::equal(a.cells.begin(),a.cells.end(),b.cells.begin(),cell_eq);
}
bool state_eq(const State&a,const State&b){return layout_eq(a.layout,b.layout)&&pos_eq(a.pos,b.pos)&&a.dir==b.dir&&a.holding==b.holding&&a.steps==b.steps&&a.success==b.success&&a.terminal==b.terminal;}
bool obs_eq(const Obs&a,const Obs&b){return std::equal(a.cells.begin(),a.cells.end(),b.cells.begin(),cell_eq)&&a.dir==b.dir&&a.initial_dir==b.initial_dir&&a.holding==b.holding&&a.remaining==b.remaining&&a.task==b.task&&a.target_object==b.target_object&&a.target_station==b.target_station;}
bool commit_eq(const Commit&a,const Commit&b){return a.owner==b.owner&&a.step==b.step&&a.observation==b.observation&&a.action==b.action;}
bool rec_eq(const Receipt&a,const Receipt&b){return commit_eq(a.commit,b.commit)&&a.accepted==b.accepted&&a.moved==b.moved&&a.success==b.success&&a.terminal==b.terminal&&obs_eq(a.next,b.next);}
std::string cell_json(const Cell&c){return "["+std::to_string(c.wall)+","+std::to_string(c.station)+","+std::to_string(c.object)+"]";}
std::string pos_json(Pos p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
template<class C> std::string cells_json(const C&cells){std::ostringstream b;b<<'[';bool first=true;for(auto&c:cells){if(!first)b<<',';first=false;b<<cell_json(c);}b<<']';return b.str();}
std::string obs_json(const Obs&o){std::ostringstream b;b<<"{\"cells\":"<<cells_json(o.cells)<<",\"dir\":"<<o.dir<<",\"initial_dir\":"<<o.initial_dir<<",\"holding\":"<<o.holding<<",\"remaining\":"<<o.remaining<<",\"task\":"<<int(o.task)<<",\"target_object\":"<<o.target_object<<",\"target_station\":"<<o.target_station<<"}";return b.str();}
std::string layout_json(const Layout&l){std::ostringstream b;b<<"{\"n\":"<<l.n<<",\"cells\":"<<cells_json(l.cells)<<",\"start\":"<<pos_json(l.start)<<",\"dir\":"<<l.dir<<",\"task\":"<<int(l.task)<<",\"target_object\":"<<l.target_object<<",\"target_station\":"<<l.target_station<<"}";return b.str();}
std::string state_json(const State&s){std::ostringstream b;b<<"{\"pos\":"<<pos_json(s.pos)<<",\"dir\":"<<s.dir<<",\"holding\":"<<s.holding<<",\"steps\":"<<s.steps<<",\"success\":"<<int(s.success)<<",\"terminal\":"<<int(s.terminal)<<"}";return b.str();}
std::string commit_json(const Commit&c){std::ostringstream b;b<<"{\"owner\":\""<<c.owner<<"\",\"step\":"<<c.step<<",\"observation_hash\":\""<<c.observation<<"\",\"action\":"<<int(c.action)<<"}";return b.str();}
std::string delta_json(const State&a,const State&b){std::ostringstream o;o<<'[';bool first=true;for(std::size_t i=0;i<a.layout.cells.size()&&i<b.layout.cells.size();i++){if(!cell_eq(a.layout.cells[i],b.layout.cells[i])){if(!first)o<<',';first=false;o<<'['<<i<<','<<cell_json(a.layout.cells[i])<<','<<cell_json(b.layout.cells[i])<<']';}}o<<']';return o.str();}
bool inside(const Layout&l,Pos p){return p.x>=0&&p.y>=0&&p.x<l.n&&p.y<l.n;}
int index(const Layout&l,Pos p){return p.y*l.n+p.x;}
std::map<int,int> counts(const State&s){std::map<int,int> m;for(auto&c:s.layout.cells)if(c.object>0)++m[c.object];if(s.holding>0)++m[s.holding];return m;}
// Independent segment/closed-cell intersection, including pinched corners.
// All coordinates for a 5x5 view have dyadic intersections representable exactly.
bool visible_reference(const Layout&l,Pos from,Pos to){
 if(!inside(l,to))return false;
 for(int y=std::min(from.y,to.y);y<=std::max(from.y,to.y);++y)
 for(int x=std::min(from.x,to.x);x<=std::max(from.x,to.x);++x){
  Pos v{x,y};if(pos_eq(v,from)||pos_eq(v,to)||l.cells[index(l,v)].wall==0)continue;
  double lo=0.0,hi=1.0;
  auto clip=[&](int origin,int delta,int center){
   if(!delta)return origin>=center-0.5&&origin<=center+0.5;
   double a=(center-0.5-origin)/delta,b=(center+0.5-origin)/delta;
   if(a>b)std::swap(a,b);lo=std::max(lo,a);hi=std::min(hi,b);return lo<=hi;
  };
  if(clip(from.x,to.x-from.x,x)&&clip(from.y,to.y-from.y,y))return false;
 }
 return true;
}
bool obs_grounded(const Obs&o,const State&s){
 if(o.dir!=s.dir||o.initial_dir!=s.layout.dir||o.holding!=s.holding||o.remaining!=horizon-s.steps||o.task!=s.layout.task||o.target_object!=s.layout.target_object||o.target_station!=s.layout.target_station||o.dir<0||o.dir>3)return false;
 int right=(s.dir+1)%4;
 for(int f=-2;f<=2;f++)for(int r=-2;r<=2;r++){
  auto c=o.cells[(f+2)*5+(r+2)]; Pos p{s.pos.x+dx[s.dir]*f+dx[right]*r,s.pos.y+dy[s.dir]*f+dy[right]*r};
  Cell expected=visible_reference(s.layout,s.pos,p)?s.layout.cells[index(s.layout,p)]:Cell{-1,0,0};
  if(!cell_eq(c,expected))return false;
 }
 return true;
}
bool redacted(const Obs&o){for(auto&c:o.cells)if(c.wall!=-1||c.station!=0||c.object!=0)return false;return o.dir==0&&o.initial_dir==0&&o.holding==0&&o.remaining==0&&o.task==Task::Reach&&o.target_object==0&&o.target_station==0;}
// Independently derive exact state change, not by calling World::apply or using Oracle.
State predicted(State p, Action a,bool& moved){
 auto&l=p.layout;Pos front{p.pos.x+dx[p.dir],p.pos.y+dy[p.dir]};
 Cell*c=inside(l,front)?&l.cells[index(l,front)]:nullptr;
 moved=false;bool success=false;
 switch(a){
 case Action::Forward:if(c&&c->wall==0){p.pos=front;moved=true;success=l.task==Task::Reach&&c->station==l.target_station;}break;
 case Action::Left:p.dir=(p.dir+3)%4;break;
 case Action::Right:p.dir=(p.dir+1)%4;break;
 case Action::Pick:if(p.holding==0&&c&&c->wall==0&&c->object>0){p.holding=c->object;c->object=0;success=l.task==Task::Pick&&p.holding==l.target_object;}break;
 case Action::Drop:if(p.holding>0&&c&&c->wall==0&&c->object==0){c->object=p.holding;p.holding=0;success=l.task==Task::Carry&&c->object==l.target_object&&c->station==l.target_station;}break;
 case Action::Stop:break;
 }
 ++p.steps;p.success=success;p.terminal=success||a==Action::Stop||p.steps==horizon;return p;
}
Commit manual(const World&w,Action a){return Commit{w.owner(),w.step(),obs_hash(w.observe()),a};}
enum class Lane{Formal,Control,Mirror};
const char* lane_name(Lane lane){return lane==Lane::Formal?"formal":(lane==Lane::Mirror?"mirror":"control");}
void initial(const std::string&session,Lane k,const World&w){
 std::ostringstream o;o<<"{\"event\":\"initial\",\"lane\":"<<jstr(lane_name(k))<<",\"session\":"<<jstr(session)<<",\"owner\":\""<<w.owner()<<"\",\"layout\":"<<layout_json(w.state().layout)<<",\"state\":"<<state_json(w.state())<<",\"obs\":"<<obs_json(w.observe())<<"}";emit(o.str());
}
Receipt transact(const std::string&session,Lane lane, World&w,const Commit&c,Actor*actor=nullptr){
 const State before=w.state();const Obs obs=w.observe();const int prev_confirmed=actor?actor->confirmed():-1;
 const long long event=++committed_rows;
 std::ostringstream b;b<<"{\"event\":\"commit\",\"number\":"<<event<<",\"lane\":"<<jstr(lane_name(lane))<<",\"session\":"<<jstr(session)<<",\"state\":"<<state_json(before)<<",\"obs\":"<<obs_json(obs)<<",\"commit\":"<<commit_json(c)<<"}";emit(b.str()); // flushed before action application
 Receipt r=w.apply(c);const State after=w.state();const Obs observed=w.observe();
 if(lane==Lane::Formal)++formal_steps;else if(lane==Lane::Control)++control_applies;else ++mirror_applies;
 bool permitted=!before.terminal&&before.steps<horizon&&c.owner==w.owner()&&c.step==before.steps&&c.observation==obs_hash(obs)&&int(c.action)>=int(Action::Forward)&&int(c.action)<=int(Action::Stop);
 bool moved=false;State expected=permitted?predicted(before,c.action,moved):before;
 bool same_state=state_eq(expected,after),conserved=counts(before)==counts(after);
 bool routed=commit_eq(c,r.commit)&&r.accepted==permitted&&r.moved==moved;
 if(c.owner==w.owner())routed=routed&&r.success==after.success&&r.terminal==after.terminal&&obs_eq(r.next,observed);
 else routed=routed&&!r.success&&!r.terminal&&redacted(r.next);
 bool local=obs_grounded(obs,before)&&obs_grounded(observed,after);
 bool budget=before.steps>=0&&after.steps<=horizon&&after.steps==before.steps+(permitted?1:0);
 const bool real=w.invariant()&&same_state&&conserved&&routed&&budget&&local;
 int ok_confirm=-1,nconfirmed=-1;std::size_t bytes=0;
 if(actor){ok_confirm=actor->confirm(r)?1:0;nconfirmed=actor->confirmed();bytes=actor->private_bytes();max_private=std::max(max_private,bytes);}
 const ConfirmedExperience* last=actor?actor->last():nullptr;
 bool experience=last&&commit_eq(last->before,c)&&last->after==obs_hash(r.next)&&last->moved==r.moved&&last->success==r.success&&last->terminal==r.terminal;
 bool behavior=!actor||(ok_confirm==1&&r.accepted&&nconfirmed==prev_confirmed+1&&nconfirmed==after.steps&&bytes<=65536&&experience);
 std::ostringstream q;q<<"{\"event\":\"receipt\",\"number\":"<<event<<",\"lane\":"<<jstr(lane_name(lane))<<",\"session\":"<<jstr(session)<<",\"commit\":"<<commit_json(r.commit)<<",\"accepted\":"<<int(r.accepted)<<",\"moved\":"<<int(r.moved)<<",\"success\":"<<int(r.success)<<",\"terminal\":"<<int(r.terminal)<<",\"obs\":"<<obs_json(r.next)<<",\"state\":"<<state_json(after)<<",\"cell_delta\":"<<delta_json(before,after)<<",\"confirm\":"<<ok_confirm<<",\"confirmed_count\":"<<nconfirmed<<",\"private_bytes\":"<<bytes<<",\"transition\":"<<int(same_state)<<",\"conservation\":"<<int(conserved)<<",\"routing\":"<<int(routed)<<",\"budget\":"<<int(budget)<<",\"local_projection\":"<<int(local)<<",\"world_invariant\":"<<int(w.invariant())<<",\"experience_exact\":"<<(actor?int(experience):-1)<<"}";emit(q.str());
 need(real&&behavior,"transition/receipt/actor invariant discrepancy at "+session+" #"+std::to_string(event));
 ++obs_checked;if(lane==Lane::Formal)++checked_formal;return r;
}
void control(const std::string&name,bool ok){emit("{\"event\":\"control_verdict\",\"name\":"+jstr(name)+",\"pass\":"+std::to_string(int(ok))+"}");need(ok,"control failed: "+name);++controls;}
Layout fixture(int n=7){
 Layout l{};l.n=n;l.cells.assign(n*n,Cell{});l.start={3,3};l.dir=1;l.task=Task::Carry;l.target_object=1;l.target_station=1;
 for(int y=0;y<n;y++)for(int x=0;x<n;x++)l.cells[y*n+x]=Cell{(x==0||x==n-1||y==0||y==n-1)?1:0,0,0};
 l.cells[1+n].station=1;l.cells[4+3*n].object=1;l.cells[3+4*n].object=2;return l;
}
void cases_controls(){
 // Explicit engineering fixtures, not generated or selected by seed/outcome.
 auto start=[](const Layout&l,U owner,const std::string&s){need(legal(l),"invalid control fixture "+s);World w(l,owner);initial(s,Lane::Control,w);return w;};
 auto go=[](const std::string&s,World&w,Action a){return transact(s,Lane::Control,w,manual(w,a));};
 {
  auto l=fixture();l.cells[3*7+4].object=0;l.cells[4*7+4].object=1;l.cells[3*7+4].wall=1;std::string s="blocked_forward";auto w=start(l,1001,s);
  auto r=go(s,w,Action::Forward);control(s,r.accepted&&!r.moved&&!r.success&&w.step()==1&&pos_eq(w.state().pos,l.start));
 }
 {
  auto l=fixture();l.cells[3*7+4].object=0;l.cells[3*7+5].object=1;std::string s="unreachable_pick_empty_drop";auto w=start(l,1002,s);
  auto r=go(s,w,Action::Pick);control("unreachable_pick",r.accepted&&!r.success&&w.state().holding==0&&w.state().layout.cells[3*7+5].object==1);
  auto d=go(s,w,Action::Drop);control("empty_drop",d.accepted&&!d.success&&w.state().holding==0&&w.state().layout.cells[3*7+4].object==0);
 }
 {
  std::string s="holding_and_occupied";auto w=start(fixture(),1003,s);
  go(s,w,Action::Pick);go(s,w,Action::Right);need(w.state().holding==1,"control pickup setup");
  auto r=go(s,w,Action::Pick);control("already_holding_pick",r.accepted&&!r.success&&w.state().holding==1&&w.state().layout.cells[4*7+3].object==2);
  auto d=go(s,w,Action::Drop);control("occupied_drop",d.accepted&&!d.success&&w.state().holding==1&&w.state().layout.cells[4*7+3].object==2);
  go(s,w,Action::Stop);auto pre=w.state();auto late=go(s,w,Action::Forward);control("post_stop",!late.accepted&&state_eq(pre,w.state()));
 }
 {
  std::string s="finished_reach";auto l=fixture();l.task=Task::Reach;l.cells[1+7].station=0;l.cells[4+3*7].object=0;l.cells[4+4*7].object=1;l.cells[4+3*7].station=1;auto w=start(l,1004,s);
  auto r=go(s,w,Action::Forward);need(r.success&&r.terminal,"reachable terminal control");auto old=w.state();auto too_late=go(s,w,Action::Forward);
  control("post_success",!too_late.accepted&&state_eq(old,w.state()));
 }
 {
  auto l=fixture();std::string sa="route_a",sb="route_b";auto a=start(l,1005,sa),b=start(l,1006,sb);Actor aa(1,a.owner()),ab(1,b.owner());
  auto ca=aa.decide(a.observe()),cb=ab.decide(b.observe());auto foreign=transact(sa,Lane::Control,a,cb);
  control("cross_owner_world_commit",!foreign.accepted&&a.step()==0);
  auto rb=transact(sb,Lane::Control,b,cb,&ab);auto rejected_foreign=!aa.confirm(rb);
  emit("{\"event\":\"confirm_attempt\",\"session\":\"route_a\",\"kind\":\"actual_other_owner\",\"pending\":"+commit_json(ca)+",\"received\":"+commit_json(rb.commit)+",\"rejected\":"+std::to_string(int(rejected_foreign))+",\"confirmed\":"+std::to_string(aa.confirmed())+"}");
  control("foreign_receipt",rejected_foreign&&aa.confirmed()==0);
  auto ra=transact(sa,Lane::Control,a,ca,&aa);need(!a.state().terminal,"stale control requires live second decision");auto fresh=aa.decide(a.observe());auto stale=!aa.confirm(ra);
  emit("{\"event\":\"confirm_attempt\",\"session\":\"route_a\",\"kind\":\"consumed_own_while_fresh_pending\",\"pending\":"+commit_json(fresh)+",\"received\":"+commit_json(ra.commit)+",\"rejected\":"+std::to_string(int(stale))+",\"confirmed\":"+std::to_string(aa.confirmed())+"}");
  control("stale_receipt",stale&&aa.confirmed()==1);auto stale_c=transact(sa,Lane::Control,a,ca);control("stale_world_commit",!stale_c.accepted&&a.step()==1);auto valid2=transact(sa,Lane::Control,a,fresh,&aa);control("fresh_after_stale",valid2.accepted&&aa.confirmed()==2);
 }
 {
  auto l=fixture(9);l.start={3,4};l.cells[3+4*9].object=0;l.cells[4+4*9].wall=1;l.cells[5+4*9].object=2;auto l2=l;l2.cells[5+4*9].object=0;l2.cells[6+4*9].object=2;
  auto a=start(l,1007,"occluded_a"),b=start(l2,1007,"occluded_b");const Obs oa=a.observe(),ob=b.observe();
  bool same=obs_eq(oa,ob)&&obs_hash(oa)==obs_hash(ob)&&oa.cells[22].wall==-1&&!layout_eq(l,l2);
  for(int arm=0;arm<3;arm++){Actor x(arm,a.owner()),y(arm,b.owner());const auto ca=x.decide(oa),cb=y.decide(ob);same=same&&commit_eq(ca,cb);
   emit("{\"event\":\"occluded_decision_pair\",\"baseline\":"+std::to_string(arm)+",\"a\":"+commit_json(ca)+",\"b\":"+commit_json(cb)+"}");}
  control("paired_hidden_layout_identical_public_obs_and_decision",same);
 }
 {
  // Same initial owner/state/commit, actually apply both paths. Not policies/episodes.
  auto l=fixture();auto a=start(l,1008,"determinism_original");World b(l,1008);initial("determinism_copy",Lane::Mirror,b);
  bool ok=true;for(auto action:{Action::Pick,Action::Right,Action::Drop,Action::Left,Action::Forward,Action::Drop,Action::Stop}){
   auto c=manual(a,action);auto p=transact("determinism_original",Lane::Control,a,c),q=transact("determinism_copy",Lane::Mirror,b,c);
   ok=ok&&rec_eq(p,q)&&state_eq(a.state(),b.state());}
  control("same_state_commit_determinism",ok);
 }
}
struct Case{int task;U seed;Layout layout;int distance=-1;};
U parse_decimal(const std::string&s){U x=0;need(!s.empty(),"empty number");auto r=std::from_chars(s.data(),s.data()+s.size(),x,10);need(r.ec==std::errc()&&r.ptr==s.data()+s.size(),"non-decimal or out-of-range seed");return x;}
std::vector<Case> load_cases(const char*name){
 std::ifstream f(name);need(bool(f),"seed input unavailable");std::vector<Case> v;std::set<U> unique;std::array<int,3> per{};
 std::string line;while(std::getline(f,line)){std::istringstream in(line);std::string t,n,junk;need(bool(in>>t>>n)&&!(in>>junk),"seed row must have two fields");const auto id=parse_decimal(t),s=parse_decimal(n);need(id<3&&unique.insert(s).second&&v.size()<24,"task/count/unique seed failure");++per[id];v.push_back({int(id),s,{},-1});}
 need(!f.bad()&&v.size()==24&&per==std::array<int,3>{8,8,8},"need 8 seeds per task, 24 total");
 bool all=true;for(std::size_t i=0;i<v.size();i++){auto&c=v[i];c.layout=generate(Task(c.task),c.seed);bool ok=legal(c.layout)&&c.layout.task==Task(c.task);if(ok)c.distance=oracle(c.layout);ok=ok&&c.distance>=1&&c.distance<=horizon;
  std::ostringstream b;b<<"{\"event\":\"qualify\",\"case\":"<<i<<",\"task\":"<<c.task<<",\"seed\":\""<<c.seed<<"\",\"layout\":"<<layout_json(c.layout)<<",\"oracle\":"<<c.distance<<",\"qualified\":"<<int(ok)<<"}";emit(b.str());all=all&&ok;}
 need(all,"one or more frozen layouts failed legal/solvability gate; no formal episodes");return v;
}
// Distinct opaque routing tags, fixed independently of the later-generated world seeds.
U routing(U x){x+=0x9e3779b97f4a7c15ULL;x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;x=(x^(x>>27))*0x94d049bb133111ebULL;return x^(x>>31);}
int evaluate(const char*name){
 emit("{\"event\":\"header\",\"schema\":\"gnle01-engineering-v1\",\"horizon\":128,\"engineering_data_only\":1,\"obs_cell_encoding\":\"[wall,station,object]\",\"formal_cases\":24,\"formal_arms\":3}");
 auto v=load_cases(name);cases_controls();
 int score[3][3]={},by_task[3]={},episodes=0;
 for(std::size_t i=0;i<v.size();++i)for(int arm=0;arm<3;++arm){
  const Case&c=v[i];U owner=routing(U(1+i*3+arm));World w(c.layout,owner);Actor a(arm,owner);auto s=std::to_string(i)+"/"+std::to_string(arm);
  initial(s,Lane::Formal,w);need(w.invariant()&&!w.state().success&&!w.state().terminal&&w.step()==0&&a.confirmed()==0&&a.private_bytes()<=65536,"bad initial owner/world");
  while(!w.state().terminal){
   need(w.step()<horizon,"episode exceeded horizon");auto ob=w.observe();auto pending=a.decide(ob);
   const bool exact=pending.owner==owner&&pending.step==w.step()&&pending.observation==obs_hash(ob)&&int(pending.action)>=0&&int(pending.action)<=5;
   need(exact,"actor produced non-current/invalid commit");transact(s,Lane::Formal,w,pending,&a);
  }
  auto z=w.state();need(z.steps>=1&&z.steps<=horizon&&a.confirmed()==z.steps&&(!z.success||z.steps>=c.distance),"episode summary/oracle lower-bound mismatch");
  ++episodes;if(z.success){++score[c.task][arm];++by_task[c.task];}
  std::ostringstream b;b<<"{\"event\":\"episode\",\"session\":"<<jstr(s)<<",\"case\":"<<i<<",\"task\":"<<c.task<<",\"baseline\":"<<arm<<",\"seed\":\""<<c.seed<<"\",\"owner\":\""<<owner<<"\",\"oracle\":"<<c.distance<<",\"steps\":"<<z.steps<<",\"success\":"<<int(z.success)<<",\"confirmed\":"<<a.confirmed()<<",\"private_bytes\":"<<a.private_bytes()<<"}";emit(b.str());
 }
 bool pass=episodes==72&&checked_formal==formal_steps&&formal_steps<=72*horizon&&by_task[0]&&by_task[1]&&by_task[2];
 std::ostringstream b;b<<"{\"event\":\"summary\",\"episodes\":"<<episodes<<",\"formal_steps\":"<<formal_steps<<",\"checked_formal\":"<<checked_formal<<",\"unscored_control_applies\":"<<control_applies<<",\"unscored_mirror_applies\":"<<mirror_applies<<",\"control_verdicts\":"<<controls<<",\"transaction_pairs\":"<<obs_checked<<",\"max_actor_private_bytes\":"<<max_private<<",\"scores_task_by_arm\":[";
 for(int t=0;t<3;t++){if(t)b<<',';b<<'['<<score[t][0]<<','<<score[t][1]<<','<<score[t][2]<<']';}b<<"],\"engineering_pass\":"<<int(pass)<<"}";emit(b.str());return pass?0:2;
}
} // namespace
int main(int argc,char**argv){try{need(argc==2,"usage: gnle01 SEEDS.txt");return evaluate(argv[1]);}catch(const std::exception&e){std::cout<<"{\"event\":\"stop\",\"reason\":"<<jstr(e.what())<<",\"formal_apply_calls\":"<<formal_steps<<",\"control_apply_calls\":"<<control_applies<<",\"mirror_apply_calls\":"<<mirror_applies<<"}\n"<<std::flush;return 1;}}
