// GNLE20: formal recorder, not a cognitive module. No future work descriptors to policy.
#include "sustained_life.hpp"
#include "sustained_work.hpp"
#include "eval_io20.hpp"
#include "../growth_21/pursuit_policy.hpp"
#include <array>
#include <iostream>
#include <map>
#include <tuple>
namespace eval20 {
using namespace gnle18;using A=gnle::Action;
using gnle20::Life;using gnle19::Evidence;using gnle20::WorkEvidence;using gnle20::Job;using gnle20::Work;
const char* bit(bool b){return b?"true":"false";}
struct Case{int id,ref,swap;U seed;};
std::vector<Case> maps(const std::string&in){std::istringstream f(in);std::string line;std::set<U> uniq;std::vector<Case> out;while(std::getline(f,line)){
 auto w=split(line);ck(w.size()==4&&out.size()<24,"public corpus shape");U id=num(w[0]),seed=num(w[1]),r=num(w[2]),s=num(w[3]);
 ck(id==out.size()+1&&r>=1&&r<=2&&s<=1&&uniq.insert(seed).second,"bad public corpus");out.push_back({int(id),int(r),int(s),seed});}ck(out.size()==24,"incomplete public maps");return out;}
std::string label(int id,int arm){return ",\"owner\":"+std::to_string(id)+",\"arm\":"+std::to_string(arm);}
template<class P>std::string xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
std::string seen(const Body&b){auto s=b.scene();std::ostringstream o;o<<"{\"seen\":["<<s.object_seen[0]<<","<<s.object_seen[1]<<"],\"objects\":["<<xy(s.object[0])<<","<<xy(s.object[1])<<"],\"local\":"<<xy(s.body)<<",\"station\":"<<xy(s.station)<<",\"station_seen\":"<<bit(s.station_seen)<<"}";return o.str();}
std::string view(const Body&b){auto v=b.view();std::ostringstream o;o<<"{\"dir\":"<<v.dir<<",\"initial\":"<<v.initial_dir<<",\"hand\":"<<v.holding<<",\"remaining\":"<<v.remaining<<",\"ref\":"<<v.reference<<",\"cells\":\"";
 for(unsigned j=0;j<25;j++)for(int x:{v.cells[j].wall,v.cells[j].station,v.cells[j].object,v.surface[j]}){ck(x>=-1&&x<=9,"local cell range");o<<(x==-1?'-':char('0'+x));}o<<"\"}";return o.str();}
std::string state(const Body&b){auto s=b.audit();std::ostringstream o;o<<"{\"r\":"<<s.r<<",\"s\":"<<s.s<<",\"d\":"<<s.d<<",\"step\":"<<s.step<<",\"cost\":"<<s.cost<<",\"x\":"<<s.x<<",\"y\":"<<s.y<<",\"dir\":"<<s.dir<<",\"hand\":"<<s.holding<<",\"draws\":"<<s.draws<<",\"terminal\":"<<bit(s.terminal)<<",\"at_source\":"<<bit(b.at_source())<<"}";return o.str();}
const char* code(Code z){switch(z){case Code::Paid:return "PAID";case Code::Resource:return "RESOURCE";case Code::Illegal:return "ILLEGAL";case Code::Stale:return "STALE";case Code::Blocked:return "BLOCKED";}throw std::runtime_error("unknown authority code");}
void conserved(const Body&b){auto v=b.audit();ck(v.r>=0&&v.r<=128&&v.s>=0&&v.s<=64&&v.d>=0&&v.r+v.s+v.d==192&&v.d==v.cost&&v.step>=0&&v.step<=128&&v.draws>=0&&v.r==b.reserve()&&v.cost==b.cost()&&v.step==b.step(),"native conservation/clock disagreement");}
std::string caudit(const Audit&v){std::ostringstream o;o<<"{\"r\":"<<v.r<<",\"s\":"<<v.s<<",\"d\":"<<v.d<<",\"step\":"<<v.step<<",\"cost\":"<<v.cost<<",\"x\":"<<v.x<<",\"y\":"<<v.y<<",\"dir\":"<<v.dir<<",\"hand\":"<<v.holding<<",\"draws\":"<<v.draws<<",\"terminal\":"<<bit(v.terminal)<<"}";return o.str();}
Result apply(Log&l,int id,int a,Body&b,A act,const char*work){
 ck(l.previous+l.actions<18432&&l.prior_tries+l.tries<18432&&!b.done()&&b.step()<128,"activity attempted at hard bound");ck(int(act)>=0&&(int(act)<=4||act==Draw),"operation outside permission");conserved(b);
 ++l.tries;auto before=b.audit();auto pre=b.save();auto pre_physical=b.physical_bytes_for_recorder();int g0=b.guard_for_recorder();auto p=b.commit(act);ck(p.owner==U(id)&&p.world==wid(id)&&p.step==before.step&&p.action==act,"unbound native commit");l.row("commit",label(id,a),",\"work\":\"",work,"\",\"action\":",int(act),",\"step\":",p.step,",\"bind\":",p.observation,",\"state\":",state(b),",\"view\":",view(b),",\"before_pin\":",gnle7::checksum(pre),",\"physical_before\":",gnle7::checksum(pre_physical),",\"guard_before\":",g0);
 auto r=b.apply(p);auto post=b.audit();conserved(b);
 if(r.accepted){++l.actions;l.cost+=r.cost;ck(r.code==Code::Paid&&r.cost>=1&&post.step==before.step+1&&post.d==before.d+r.cost&&post.cost==before.cost+r.cost&&r.total==post.cost,"accepted receipt disagreement");
  if(act==Draw){int q=std::min(32,std::min(before.s,128-(before.r-1)));ck(before.r>=1&&q>1&&r.q==q&&r.cost==1&&post.r==before.r-1+q&&post.s==before.s-q&&post.draws==before.draws+1,"false recovery");}
  else ck(!r.q&&post.r==before.r-r.cost&&post.s==before.s&&post.draws==before.draws,"ordinary debit disagreement");
 }else{
  if(r.code==Code::Resource&&act!=Draw)++l.unaffordable;const auto after=b.save();int expect=(r.code==Code::Resource)?1:((r.code==Code::Illegal&&act==Draw&&!b.done())?2:g0);
  ck(r.code!=Code::Paid&&r.cost==0&&r.q==0&&pre_physical==b.physical_bytes_for_recorder()&&b.guard_for_recorder()==expect,"refusal mutated physical world/body or inconsistent guard");
  if(expect==g0)ck(after==pre,"refusal modified unrelated guard or physical bytes");
  else ck(after.size()==pre.size()&&after.size()>=42&&std::equal(pre.begin(),pre.begin()+24,after.begin())&&std::equal(pre.begin()+26,pre.end()-8,after.begin()+26)&&after[24]==expect&&after[25]==int(act),"only denial guard/action/checksum may differ");
 }
 l.row("receipt",label(id,a),",\"work\":\"",work,"\",\"action\":",int(act),",\"accepted\":",bit(r.accepted),",\"code\":\"",code(r.code),"\",\"cost\":",r.cost,",\"q\":",r.q,",\"moved\":",bit(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"halted\":",bit(r.halted),",\"state\":",state(b),",\"view\":",view(b),",\"after_pin\":",gnle7::checksum(b.save()),",\"physical_after\":",gnle7::checksum(b.physical_bytes_for_recorder()),",\"guard_after\":",b.guard_for_recorder());return r;}
using Key=std::pair<int,int>;
struct Owner{Body b; Life life; Evidence e; WorkEvidence we;};
using Ranks=std::array<std::array<U,3>,25>;
Ranks ranks(const std::string&s){Ranks o{};std::istringstream f(s);std::string line;int j=0;
 while(std::getline(f,line)){auto v=split(line);ck(v.size()==4&&++j<=24&&num(v[0])==U(j),"rank rows");
  for(int k=0;k<3;++k)o[j][k]=num(v[k+1]);}ck(j==24,"rank count");return o;}
int coord(const std::string&v){int n=0;const auto r=std::from_chars(v.data(),v.data()+v.size(),n);ck(r.ec==std::errc{}&&r.ptr==v.data()+v.size()&&n>=-12&&n<=12,"bad job coordinate");return n;}
using Jobs=std::array<std::optional<Job>,25>;
Jobs jobs(const std::string&s){Jobs o{};std::istringstream f(s);std::string line;int j=0;
 while(std::getline(f,line)){auto v=split(line);ck(v.size()==4&&++j<=24&&num(v[0])==U(j)&&num(v[1])<=2,"job rows");
  auto t=num(v[1]);if(t)o[j]=Job{int(t),gnle8::Point{coord(v[2]),coord(v[3])}};else ck(v[2]=="0"&&v[3]=="0","bad missing descriptor");}
 ck(j==24,"job count");return o;}
std::string jobrow(int id,const std::optional<Job>&j){std::ostringstream s;s<<id<<'\t'<<(j?j->target:0)<<'\t'<<(j?j->destination.x:0)<<'\t'<<(j?j->destination.y:0)<<'\n';return s.str();}
Parts image(const Owner&o){return {o.b.save(),o.life.save(o.b),o.e.save(o.b),o.we.save(o.b)};}
void budget(Log&l,const Owner&o){auto p=image(o);
 const auto extra=sizeof(Life)+sizeof(WorkEvidence)+sizeof(Work);ck(extra<=1024&&p.life.size()+p.worke.size()<=1024&&Body::ActorBudget+sizeof(Evidence)+extra<=65536,"new multiwindow RAM/wire cap");
 l.ownmax=std::max(l.ownmax,Body::ActorBudget+sizeof(Evidence)+extra);}
std::string life_state(const Life&m);
void jointrow(Log&l,const char*t,int i,int st,int a,const Owner&o,const Parts&p,const Bytes&w){
 l.row(t,label(i,a),",\"stage\":",st,",\"world\":",o.b.world(),",\"bytes\":",w.size(),",\"body_bytes\":",p.body.size(),",\"life_bytes\":",p.life.size(),",\"e_bytes\":",p.evidence.size(),",\"we_bytes\":",p.worke.size(),",\"new_ram\":",sizeof(Life)+sizeof(WorkEvidence)+sizeof(Work),",\"wire\":",gnle7::checksum(w),",\"bpin\":",gnle7::checksum(p.body),",\"lpin\":",gnle7::checksum(p.life),",\"epin\":",gnle7::checksum(p.evidence),",\"wepin\":",gnle7::checksum(p.worke),",\"guard\":",o.b.guard_for_recorder(),",\"physical_pin\":",gnle7::checksum(o.b.physical_bytes_for_recorder()),",\"state\":",state(o.b),",\"life\":",life_state(o.life),",\"scene\":",seen(o.b),",\"view\":",view(o.b));}
void save(Log&l,int i,int st,int a,const Owner&o){conserved(o.b);budget(l,o);auto p=image(o);auto w=pack(i,st,a,p);put(file(l.dir,i,st,a),w);jointrow(l,"save",i,st,a,o,p,w);}
Owner restore_parts(const Parts&p,int i){auto b=Body::restore(p.body,U(i),wid(i));auto m=Life::restore(p.life,b);auto e=Evidence::restore(p.evidence,b);auto we=WorkEvidence::restore(p.worke,b);return {std::move(b),std::move(m),std::move(e),std::move(we)};}
Owner reopen(Log&l,int i,int st,int a){auto w=get(file(l.dir,i,st,a));auto p=unpack(w,i,st,a);auto o=restore_parts(p,i);auto q=image(o);
 ck(p.body==q.body&&p.life==q.life&&p.evidence==q.evidence&&p.worke==q.worke,"nonexact reopen");conserved(o.b);budget(l,o);jointrow(l,"reopen",i,st,a,o,p,w);return o;}
bool same(const Parts&a,const Parts&b){return a.body==b.body&&a.life==b.life&&a.evidence==b.evidence&&a.worke==b.worke;}
void observe(Owner&o,A a,const Result&r){o.e.observe(o.b,a,r);o.we.observe(o.b,a,r);}
std::string life_state(const Life&m){
 std::ostringstream s;s<<"{\"phase\":\""<<m.phase_name()<<"\",\"eligible\":"<<bit(m.prefix_ok())<<",\"prefix_done\":"<<bit(m.prefix_done())<<",\"prefix_steps\":"<<m.prefix_steps()<<",\"prefix_cost\":"<<m.prefix_cost()<<",\"windows\":"<<m.windows_used()<<",\"work_count\":"<<m.work_count()<<",\"final\":"<<bit(m.final())<<",\"current_window\":"<<m.current_window()<<",\"window_records\":[";
 for(int q=1;q<=2;++q){const auto&w=m.window(q);if(q==2)s<<',';s<<"{\"used\":"<<bit(w.used)<<",\"started\":"<<bit(w.started)<<",\"local\":"<<bit(w.local)<<",\"draw_allowed\":"<<bit(w.draw_allowed)<<",\"reached\":"<<bit(w.reached)<<",\"finished\":"<<bit(w.finished)<<",\"refused\":"<<bit(w.refused)<<",\"at_source\":"<<bit(w.at_source)<<",\"cut_step\":"<<w.cut_step<<",\"cut_cost\":"<<w.cut_cost<<",\"cut_r\":"<<w.cut_r<<",\"return_steps\":"<<w.return_steps<<",\"return_cost\":"<<w.return_cost<<",\"q\":"<<w.q<<",\"reason\":\""<<w.status()<<"\"}";}
 s<<"],\"work_records\":[";
 for(int q=1;q<=2;++q){const auto&w=m.work(q);if(q==2)s<<',';s<<"{\"granted\":"<<bit(w.granted)<<",\"ended\":"<<bit(w.ended)<<",\"completed\":"<<bit(w.completed)<<",\"picked\":"<<bit(w.picked)<<",\"dropped\":"<<bit(w.dropped)<<",\"refused\":"<<bit(w.refused)<<",\"target\":"<<w.target<<",\"begin_step\":"<<w.begin_step<<",\"begin_cost\":"<<w.begin_cost<<",\"steps\":"<<w.steps<<",\"cost\":"<<w.cost<<",\"origin\":"<<xy(w.origin)<<",\"destination\":"<<xy(w.destination)<<",\"reason\":\""<<w.status()<<"\"}";}
 s<<"]}";return s.str();
}
std::string estimates(const gnle19::Estimate&f){std::ostringstream o;o<<"{\"lower\":"<<f.lower<<",\"upper\":"<<f.upper<<",\"steps_lo\":"<<f.steps_lo<<",\"steps_hi\":"<<f.steps_hi<<",\"q_lo\":"<<f.q_lo<<",\"q_hi\":"<<f.q_hi<<",\"stock_lo\":"<<f.stock_lo<<",\"stock_hi\":"<<f.stock_hi<<",\"work\":"<<f.work<<",\"scans\":"<<f.scans<<",\"route\":"<<bit(f.route)<<",\"source\":"<<bit(f.source)<<",\"exact_path\":"<<bit(f.exact_path)<<"}";return o.str();}
using Assignment=std::array<std::array<int,5>,25>;
Assignment assignment(Log&l,int n){std::istringstream f(txt(l.dir/("strategies"+std::to_string(n)+".tsv")));Assignment aa{};std::string s;
 for(int i=1;i<=24;i++){ck(bool(std::getline(f,s)),"missing assignment");auto v=split(s);ck(v.size()==6&&num(v[0])==U(i),"assignment shape");for(int a=0;a<5;a++){auto r=num(v[a+1]);ck(r<unsigned(n==1?2:4),"bad representative");aa[i][a]=int(r);}}
 ck(!std::getline(f,s),"extra assignments");return aa;}
std::vector<Key> reps(const Assignment&a){std::vector<Key> q;for(int i=1;i<=24;i++){std::set<int>z(a[i].begin(),a[i].end());for(int r:z)q.emplace_back(i,r);}return q;}
int rule(int phase,int a){static constexpr int r[2][5]={{0,3,2,3,0},{0,0,2,3,3}};return r[phase-1][a];}
// Pure decision with target-free own evidence.
bool sealed_decision(Log&l,int i,int a,int w,int rep,const Owner&o,bool eligible,const gnle19::Estimate&est){
 auto z=gnle20::select_maintenance(o.b,o.e,est,rule(w,a),eligible);bool action=z.seek||z.draw_here;
 ck(!action||(eligible&&!o.b.done()&&!o.b.view().holding&&(z.draw_here==o.b.at_source())&&(z.seek!=z.draw_here)),"invalid sealed maintenance request");
 l.row("decision",label(i,a),",\"window\":",w,",\"old_rep\":",rep,",\"rule\":",rule(w,a),",\"eligible\":",bit(eligible),",\"affirmative\":",bit(action),",\"seek\":",bit(z.seek),",\"local\":",bit(z.draw_here),",\"reason\":\"",z.reason,"\",\"external_active\":false,\"future_task_visible\":false,\"state\":",state(o.b),",\"bpin\":",gnle7::checksum(o.b.save()),",\"lpin\":",gnle7::checksum(o.life.save(o.b)),",\"epin\":",gnle7::checksum(o.e.save(o.b)),",\"wepin\":",gnle7::checksum(o.we.save(o.b)),",\"estimate\":",estimates(est));return action;
}
void phase1(Log&l,const fs::path&pub,const fs::path&rank){
 auto tin=txt(pub),rin=txt(rank);auto pp=maps(tin);auto rr=ranks(rin);puts(l.dir/"public.tsv",tin);puts(l.dir/"ranks.tsv",rin);
 std::ostringstream j1,j2,aa;int eligible=0;
 for(auto c:pp){int i=c.id;auto b=Body::birth(c.seed,c.ref,c.swap!=0,gnle3::law((i-1)%4),U(i),wid(i));auto m=Life::birth(b);auto e=Evidence::birth(b);auto we=WorkEvidence::birth(b);Owner o{std::move(b),std::move(m),std::move(e),std::move(we)};
  ck(o.b.reserve()==128&&o.b.step()==0&&o.b.at_source()&&o.life.windows_used()==0,"nonblank W0");
  l.row("birth",label(i,-1),",\"seed\":",c.seed,",\"ref\":",c.ref,",\"swap\":",c.swap,",\"state\":",state(o.b),",\"view\":",view(o.b),",\"scene\":",seen(o.b));
  if(i==1){auto x=image(o);auto z=restore_parts(x,i);ck(!z.life.open_window(z.b,true,true)&&same(x,image(z)),"external active granted maintenance");
   l.row("unfinished_control",",\"stage\":0,\"pass\":true,\"bpin\":",gnle7::checksum(x.body),",\"lpin\":",gnle7::checksum(x.life));}
  while(true){auto a=o.life.advance_prefix(o.b);if(!a)break;ck(*a==A::Forward||*a==A::Left||*a==A::Right,"non-scout");auto r=apply(l,i,-1,o.b,*a,"W0");observe(o,*a,r);o.life.prefix_receipt(o.b,*a,r);}
  ck(o.life.prefix_done()&&o.life.windows_used()==0&&o.life.prefix_steps()==o.b.step()&&o.life.prefix_cost()==o.b.cost(),"invalid W0 cut");
  auto j=o.life.prefix_ok()?gnle20::select_jobs(o.b,o.e,o.we,rr[i][0],rr[i][1],rr[i][2]):std::nullopt;std::optional<Job> x,y;
  if(j){x=(*j)[0];y=(*j)[1];ck(x->target!=y->target&&(x->destination.x!=y->destination.x||x->destination.y!=y->destination.y),"duplicate target pair");++eligible;}
  j1<<jobrow(i,x);j2<<jobrow(i,y);l.row("cut",label(i,-1),",\"pair\":",bit(bool(j)),",\"state\":",state(o.b),",\"life\":",life_state(o.life),",\"scene\":",seen(o.b),",\"view\":",view(o.b));save(l,i,0,-1,o);
  auto orig=image(o);auto est=gnle19::estimate(o.b,o.e);aa<<i;
  std::set<int> seek;
  for(int a=0;a<5;a++){int p=sealed_decision(l,i,a,1,-1,o,bool(j)&&o.life.may_maintain(o.b),est);aa<<'\t'<<p;seek.insert(p);ck(same(orig,image(o)),"policy touched physical state");}aa<<'\n';
  for(int p:seek){auto z=restore_parts(orig,i);save(l,i,1,p,z);}
 }
 puts(l.dir/"W1.tsv",j1.str());puts(l.dir/"W2.tsv",j2.str());puts(l.dir/"strategies1.tsv",aa.str());l.row("first_sealed",",\"owners\":24,\"decisions\":120,\"eligible_pairs\":",eligible,",\"tasks_granted\":0");}
void maintenance(Log&l,Key k,Owner&o,int w,bool seek){
 auto&b=o.b;auto&m=o.life;int i=k.first,a=k.second;const auto r0=b.reserve(),c0=b.cost(),s0=b.step(),ss=b.audit().s,draw0=b.audit().draws;
 bool opened=m.open_window(b,seek,true);if(!opened){ck(m.final()&&!seek,"life should not grant third/ineligible window");}
 if(opened){while(true){auto op=m.advance_seek(b);if(!op)break;ck((*op==A::Forward||*op==A::Right||*op==A::Left||*op==Draw),"illegal maintenance motor");if(*op==Draw)ck(b.at_source()&&b.audit().draws==draw0,"repeat or offsite DRAW");
    auto r=apply(l,i,a,b,*op,w==1?"M1":"M2");observe(o,*op,r);m.seek_receipt(b,*op,r);}
  auto before=image(o);ck(!m.open_window(b,true,true)&&!m.advance_seek(b).has_value()&&same(before,image(o)),"repeat wake granted motor");
  l.row("window_wake",label(i,a),",\"window\":",w,",\"pass\":true,\"draws\":",b.audit().draws,",\"pin\":",gnle7::checksum(before.life));}
 const auto q=ss-b.audit().s,charges=b.cost()-c0,steps=b.step()-s0;ck(q>=0&&q<=32&&b.audit().draws-draw0<=1&&b.reserve()-r0==q-charges,"window payment disagreement");
 l.row("maintenance_end",label(i,a),",\"window\":",w,",\"opened\":",bit(opened),",\"seek\":",bit(seek),",\"draws\":",b.audit().draws-draw0,",\"q\":",q,",\"cost\":",charges,",\"steps\":",steps,",\"net\":",b.reserve()-r0,",\"state\":",state(b),",\"life\":",life_state(m),",\"future_task_visible\":false,\"kind\":\"",q?(o.life.window(w).local?"LOCAL_DRAW":"SEEK_DRAW"):(seek?"ATTEMPT_NO_DRAW":"QUIET"),"\"");}
bool work(Log&l,Key k,Owner&o,int w,const std::optional<Job>&j){
 auto&m=o.life;auto&b=o.b;const int i=k.first,a=k.second;
 bool gr=j&&m.may_work(b)&&m.open_work(b,j->target,j->destination);bool success=false;std::string reason="UNAVAILABLE";
 if(!gr){if(!m.final())ck(m.end_unavailable_work(b),"unavailable work not recorded");}
 else{
  l.row("work_grant",label(i,a),",\"work\":",w,",\"target\":",j->target,",\"dest\":",xy(j->destination),",\"state\":",state(b),",\"life\":",life_state(m));
  auto obj=Work::begin(b,j->target,j->destination,o.e,o.we);
  auto before=image(o);ck(!m.open_window(b,true,true)&&same(before,image(o)),"active work admitted maintenance");
  l.row("active_work_control",label(i,a),",\"work\":",w,",\"pass\":true");
  while(true){auto op=obj.next(b,o.e,o.we);if(!op)break;ck(*op==A::Forward||*op==A::Left||*op==A::Right||*op==A::Pick||*op==A::Drop,"work authority bypass");
   auto r=apply(l,i,a,b,*op,w==1?"W1":"W2");observe(o,*op,r);obj.receipt(b,*op,r,o.e,o.we);m.work_receipt(b,*op,r);}
  ck(obj.done(),"unsettled work");success=obj.success();reason=obj.reason();auto wire=obj.save(b);const auto fname="work"+std::to_string(w)+"-"+std::to_string(i)+"-"+std::to_string(a)+".bin";put(l.dir/fname,wire);l.row("work_wire",label(i,a),",\"work\":",w,",\"file\":\"",fname,"\",\"bytes\":",wire.size(),",\"pin\":",gnle7::checksum(wire));
  ck(m.end_work(b,success),"real work not accepted as ended");
  auto after=image(o);ck(!m.end_work(b,success)&&!m.open_work(b,j->target,j->destination)&&same(after,image(o)),"duplicate work event");
  l.row("duplicate_work_control",label(i,a),",\"work\":",w,",\"pass\":true,\"held\":",b.view().holding);
 }
 l.row("work_end",label(i,a),",\"work\":",w,",\"granted\":",bit(gr),",\"success\":",bit(success),",\"reason\":\"",reason,"\",\"target\":",j?j->target:0,",\"dest\":",j?xy(j->destination):"[0,0]",",\"state\":",state(b),",\"life\":",life_state(m));return success;}
bool first(Log&l,Key k,Owner&o,const Jobs&j){maintenance(l,k,o,1,k.second!=0);const bool yes=work(l,k,o,1,j[k.first]);save(l,k.first,2,k.second,o);return yes;}
void phase2(Log&l){l.prev(1);auto a=assignment(l,1);auto j=jobs(txt(l.dir/"W1.tsv"));Key mid{0,0};
 for(auto k:reps(a)){auto o=reopen(l,k.first,1,k.second);if(first(l,k,o,j)&&a[k.first][3]==k.second){mid=k;l.row("first_B3_work_cut",label(k.first,k.second),",\"state\":",state(o.b),",\"life\":",life_state(o.life));break;}}
 puts(l.dir/"cursor.tsv",std::to_string(mid.first)+"\t"+std::to_string(mid.second));l.row("process_cut",",\"mid_owner\":",mid.first,",\"mid_rep\":",mid.second);}
void phase3(Log&l){
 l.prev(1);l.prev(2);auto a=assignment(l,1);auto j=jobs(txt(l.dir/"W1.tsv"));auto f=split(txt(l.dir/"cursor.tsv",64));ck(f.size()==2&&num(f[0])<=24&&num(f[1])<=1,"cursor");Key mid{int(num(f[0])),int(num(f[1]))};
 if(mid.first){auto o=reopen(l,mid.first,2,mid.second);ck(a[mid.first][3]==mid.second&&o.life.work(1).completed&&o.life.windows_used()==1&&o.life.second_cut(),"mid state not actual B3 W1");
   auto p=image(o);ck(!o.life.open_work(o.b,o.life.work(1).target,o.life.work(1).destination)&&!o.life.end_work(o.b,true)&&same(p,image(o)),"resume reissued old work");
   l.row("resume_B3",label(mid.first,mid.second),",\"state\":",state(o.b),",\"life\":",life_state(o.life),",\"lpin\":",gnle7::checksum(p.life),",\"no_reissue\":true");}
 for(auto k:reps(a))if(mid.first&&k>mid){auto o=reopen(l,k.first,1,k.second);first(l,k,o,j);}
 std::ostringstream aa;Assignment second{};
 for(int i=1;i<=24;++i){std::map<int,Parts> original;
  std::map<int,std::set<int>> groups;aa<<i;
  for(int b=0;b<5;++b){int r=a[i][b];auto o=reopen(l,i,2,r);ck(o.life.windows_used()==1&&o.life.work(1).ended,"first cycle unsettled");
   const bool eligible=bool(j[i])&&o.life.may_maintain(o.b);
   auto est=gnle19::estimate(o.b,o.e);auto base=image(o);const int go=int(sealed_decision(l,i,b,2,r,o,eligible,est));ck(same(base,image(o)),"side effects in second cut");
   const int p=2*r+go;second[i][b]=p;aa<<'\t'<<p;groups[r].insert(p);original[r]=std::move(base);
  }aa<<'\n';
  for(const auto&g:groups)for(int p:g.second){auto o=restore_parts(original.at(g.first),i);save(l,i,3,p,o);}
 }
 puts(l.dir/"strategies2.tsv",aa.str());l.row("second_sealed",",\"decisions\":120,\"W2_grants\":0");
 for(auto k:reps(second)){auto o=reopen(l,k.first,3,k.second);maintenance(l,k,o,2,k.second%2!=0);save(l,k.first,4,k.second,o);}
 l.row("second_windows_ended",",\"owners\":24,\"W2_grants\":0,\"reps\":",reps(second).size());}
void phase4(Log&l){
 l.prev(1);l.prev(2);l.prev(3);auto a=assignment(l,2);auto rr=reps(a);std::vector<std::pair<Key,Owner>> all;
 for(auto k:rr){auto o=reopen(l,k.first,4,k.second);ck(o.life.final()||o.life.seek_finished(),"second window still running");all.emplace_back(k,std::move(o));}
 auto j=jobs(txt(l.dir/"W2.tsv"));l.row("W2_revealed",",\"reps\":",rr.size());
 for(auto&x:all){auto k=x.first;auto&o=x.second;work(l,k,o,2,j[k.first]);ck(o.life.final(),"not final after work2");
   auto p=image(o);ck(!o.life.open_window(o.b,true,true)&&!o.life.advance_seek(o.b).has_value()&&same(p,image(o)),"third window or terminal wake");
   l.row("final_wake",label(k.first,k.second),",\"pass\":true,\"held\":",o.b.view().holding,",\"state\":",state(o.b));save(l,k.first,5,k.second,o);
 }
}
}
int main(int argc,char**argv){using namespace eval20;try{
 ck(argc>=3,"p1 PUBLIC RANKS RAW | p2 RAW | p3 RAW | p4 RAW");std::string p=argv[1];ck((p=="p1"&&argc==5)||((p=="p2"||p=="p3"||p=="p4")&&argc==3),"phase args");
 int ph=p[1]-'0';Log l(argv[argc-1],ph);if(ph==1)phase1(l,argv[2],argv[3]);else if(ph==2)phase2(l);else if(ph==3)phase3(l);else phase4(l);l.close();return 0;
 }catch(const std::exception&e){std::cerr<<"GNLE20 STOP: "<<e.what()<<"\n";return 1;}}
