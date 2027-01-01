// GNLE19: recorder and prospective cohorts only. No probe file in p1/p2/p3.
#include "pursuit_life.hpp"
#include "pursuit_policy.hpp"
#include "eval_io19.hpp"
#include "../growth_20/control_authority.hpp"
#include <array>
#include <iostream>
#include <tuple>
namespace eval19 {
using namespace gnle18;
using A=gnle::Action;
using gnle19::Life; using gnle19::Evidence;
static_assert(sizeof(Life)+sizeof(Evidence)+sizeof(gnle19::Estimate)+sizeof(gnle19::policy_detail::Dist)+gnle19::policy_detail::H+128<=2048,"decision scratch and resident share 2KiB cap");
const char* bit(bool b){return b?"true":"false";}
struct Case{int id,ref,swap;U seed;};
std::vector<Case> maps(const std::string&in){std::istringstream f(in);std::string line;std::set<U> uniq;std::vector<Case> out;while(std::getline(f,line)){
 auto w=split(line);ck(w.size()==4&&out.size()<24,"public corpus shape");U id=num(w[0]),seed=num(w[1]),r=num(w[2]),s=num(w[3]);
 ck(id==out.size()+1&&r>=1&&r<=2&&s<=1&&uniq.insert(seed).second,"bad public corpus");out.push_back({int(id),int(r),int(s),seed});}ck(out.size()==24,"incomplete public maps");return out;}
std::array<int,25> targets(const std::string&in){std::istringstream f(in);std::string line;std::array<int,25> o{};int j=0,one=0;
 while(std::getline(f,line)){auto w=split(line);ck(w.size()==2&&++j<=24&&num(w[0])==U(j),"probe shape/order");U t=num(w[1]);ck(t==1||t==2,"invalid probe");o[j]=int(t);one+=t==1;}ck(j==24&&one==12,"probe balance");return o;}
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
 ck(l.previous+l.actions<16384&&l.prior_tries+l.tries<16384&&!b.done()&&b.step()<128,"activity attempted at hard bound");ck(int(act)>=0&&(int(act)<=4||act==Draw),"operation outside permission");conserved(b);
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
struct Owner { Body b; Life life; Evidence e; };
std::string life_state(const Life&m){
 std::ostringstream v;v<<"{\"phase\":\""<<m.phase_name()<<"\",\"prefix_reason\":\""<<m.prefix_reason()<<"\",\"seek_reason\":\""<<m.seek_reason()<<"\",\"probe_reason\":\""<<m.probe_reason()<<"\",\"prefix_done\":"<<bit(m.prefix_done())<<",\"eligible\":"<<bit(m.prefix_ok())<<",\"origin\":"<<bit(m.source_known())<<",\"cut_at_source\":"<<bit(m.cut_at_source())<<",\"used\":"<<bit(m.used())<<",\"seek\":"<<bit(m.seek_started())<<",\"finished\":"<<bit(m.seek_finished())<<",\"reached\":"<<bit(m.reached_source())<<",\"drew\":"<<bit(m.drew())<<",\"probe_done\":"<<bit(m.probe_done())<<",\"picked\":"<<bit(m.probe_success())<<",\"prefix_steps\":"<<m.prefix_steps()<<",\"prefix_cost\":"<<m.prefix_cost()<<",\"cut_r\":"<<m.cut_reserve()<<",\"return_steps\":"<<m.return_steps()<<",\"return_cost\":"<<m.return_cost()<<",\"q\":"<<m.draw_q()<<",\"probe_target\":"<<m.probe_target()<<"}";return v.str();
}
void budget(Log&l,const Owner&o){const auto m=o.life.save(o.b),e=o.e.save(o.b);
 const size_t extra=sizeof(Life)+sizeof(Evidence);ck(extra<=2048&&m.size()+e.size()<=2048&&Body::ActorBudget+extra<=65536,"decision/owner physical RAM/wire budget");l.ownmax=std::max(l.ownmax,Body::ActorBudget+extra);}
void jointrow(Log&l,const char*t,int id,int stage,int a,const Owner&o,const Parts&p,const Bytes&w){
 l.row(t,label(id,a),",\"stage\":",stage,",\"world\":",o.b.world(),",\"bytes\":",w.size(),",\"body_bytes\":",p.body.size(),",\"life_bytes\":",p.life.size(),",\"e_bytes\":",p.evidence.size(),",\"decision_ram\":",sizeof(Life)+sizeof(Evidence),",\"wire\":",gnle7::checksum(w),",\"bpin\":",gnle7::checksum(p.body),",\"lpin\":",gnle7::checksum(p.life),",\"epin\":",gnle7::checksum(p.evidence),",\"guard\":",o.b.guard_for_recorder(),",\"physical_pin\":",gnle7::checksum(o.b.physical_bytes_for_recorder()),",\"state\":",state(o.b),",\"life\":",life_state(o.life),",\"scene\":",seen(o.b),",\"view\":",view(o.b));
}
void save(Log&l,int id,int stage,int a,const Owner&o){
 conserved(o.b);budget(l,o);Parts p{o.b.save(),o.life.save(o.b),o.e.save(o.b)};auto w=pack(id,stage,a,p);put(file(l.dir,id,stage,a),w);jointrow(l,"save",id,stage,a,o,p,w);
}
Owner reopen(Log&l,int id,int stage,int a){
 auto w=get(file(l.dir,id,stage,a));auto p=unpack(w,id,stage,a);auto b=Body::restore(p.body,U(id),wid(id));auto m=Life::restore(p.life,b);auto e=Evidence::restore(p.evidence,b);Owner o{std::move(b),std::move(m),std::move(e)};
 ck(o.b.save()==p.body&&o.life.save(o.b)==p.life&&o.e.save(o.b)==p.evidence,"noncanonical fresh reopen");conserved(o.b);budget(l,o);jointrow(l,"reopen",id,stage,a,o,p,w);return o;
}
std::string estimate_fields(const gnle19::Estimate&f){std::ostringstream o;o<<"{\"lower\":"<<f.lower<<",\"upper\":"<<f.upper<<",\"steps_lo\":"<<f.steps_lo<<",\"steps_hi\":"<<f.steps_hi<<",\"q_lo\":"<<f.q_lo<<",\"q_hi\":"<<f.q_hi<<",\"stock_lo\":"<<f.stock_lo<<",\"stock_hi\":"<<f.stock_hi<<",\"work\":"<<f.work<<",\"scans\":"<<f.scans<<",\"known_hops\":"<<f.known_hops<<",\"possible_hops\":"<<f.possible_hops<<",\"route\":"<<bit(f.route)<<",\"source\":"<<bit(f.source)<<",\"exact_path\":"<<bit(f.exact_path)<<"}";return o.str();}
void phase1(Log&l,const fs::path&pub){
 auto in=txt(pub);auto zz=maps(in);puts(l.dir/"public.tsv",in);std::ostringstream declared;int total=0,arms=0;
 for(auto c:zz){auto b=Body::birth(c.seed,c.ref,c.swap!=0,gnle3::law((c.id-1)%4),U(c.id),wid(c.id));auto m=Life::birth(b);auto e=Evidence::birth(b);Owner o{std::move(b),std::move(m),std::move(e)};const int i=c.id;
  auto st=o.b.audit();ck(st.step==0&&st.cost==0&&st.r==128&&st.s==64&&st.d==0&&o.b.at_source()&&!o.life.used(),"not actually born blank");
  l.row("birth",label(i,-1),",\"world\":",wid(i),",\"seed\":",c.seed,",\"ref\":",c.ref,",\"swap\":",c.swap,",\"law\":",(i-1)%4,",\"state\":",state(o.b),",\"scene\":",seen(o.b),",\"view\":",view(o.b));
  if(i==1){auto ab=Life::birth_with_unknown_source_control(o.b);ck(!ab.remembered_source().has_value(),"unobserved origin not absent");
   l.row("source_ablation",label(i,-1),",\"fixture\":true,\"coordinate_present\":false,\"source_known\":",bit(ab.source_known()),",\"paid\":0");const auto pre=o.life.save(o.b),bp=o.b.save();auto z=Life::restore(pre,o.b);
   bool refused=!z.open_window(o.b,true,true)&&pre==z.save(o.b)&&bp==o.b.save();
   l.row("control",",\"name\":\"EXTERNAL_NEVER_MERGED\",\"pass\":",bit(refused),",\"owner\":",i,",\"prefix_active\":true,\"issued_external_pick\":false,\"paid\":0,\"before\":",gnle7::checksum(pre),",\"after\":",gnle7::checksum(z.save(o.b)));ck(refused,"maintenance admitted during exploration");
  }
  while(true){auto a=o.life.advance_prefix(o.b);if(!a)break;ck(*a==A::Forward||*a==A::Left||*a==A::Right,"exploration cannot force return or do hand work");auto r=apply(l,i,-1,o.b,*a,"EXPLORE");o.e.observe(o.b,*a,r);o.life.prefix_receipt(o.b,*a,r);}
  ck(o.life.prefix_done()&&!o.life.used()&&o.life.cut_at_source()==o.b.at_source()&&o.life.prefix_cost()==o.b.cost()&&o.life.prefix_steps()==o.b.step(),"prefix cut not real");
  if(o.life.prefix_ok()){const auto s=o.b.scene();ck(s.object_seen[0]&&s.object_seen[1]&&o.b.step()>0&&o.b.view().holding==0,"false observation completion");}
  l.row("cut",label(i,-1),",\"external_ended\":true,\"state\":",state(o.b),",\"life\":",life_state(o.life),",\"scene\":",seen(o.b));save(l,i,0,-1,o);
  const auto base=o.b.save(),j=o.life.save(o.b),ev=o.e.save(o.b);const auto est=gnle19::estimate(o.b,o.e);std::array<bool,5> ask{};bool any=false;
  for(int a=0;a<5;a++){const auto c0=gnle19::choose(o.b,o.e,est,a,o.life.prefix_ok());ask[a]=c0.seek;
   ck(!ask[a]||(o.life.prefix_ok()&&!o.b.at_source()&&a>0&&o.b.view().holding==0),"uncut/at-source/false autonomous SEEK");
   if(a==4)ck(ask[a]==ask[3],"B4 same-information decision diverged");if(ask[a]&&a>=3)ck(est.route&&est.source&&est.upper>=0&&est.steps_hi>=0&&o.b.reserve()>=est.upper+1&&o.b.view().remaining>=est.steps_hi+1&&est.q_lo-est.upper-1>0,"unsound positive-net or affordable certificate");
   ck(base==o.b.save()&&j==o.life.save(o.b)&&ev==o.e.save(o.b),"blind choice touched actor or authority");any|=ask[a];
   l.row("decision",label(i,a),",\"external_work\":false,\"future_target_visible\":false,\"seek\":",bit(ask[a]),",\"draw_here_proposal\":",bit(c0.draw_here),",\"reason\":\"",c0.reason,"\",\"rep\":",int(ask[a]),",\"eligible\":",bit(o.life.prefix_ok()),",\"bpin\":",gnle7::checksum(base),",\"epin\":",gnle7::checksum(ev),",\"policy_bytes\":",Evidence::policy_history_bytes(a),",\"state\":",state(o.b),",\"estimate\":",estimate_fields(est));++arms;
  }
  declared<<i<<'\t'<<int(any)<<'\n';
  for(int a=0;a<=(any?2:0);++a){
   auto cb=Body::restore(base,U(i),wid(i));auto cm=Life::restore(j,cb);auto ce=Evidence::restore(ev,cb);Owner x{std::move(cb),std::move(cm),std::move(ce)};
   ck(x.life.open_window(x.b,a!=0,a==1)&&x.life.used()&&x.b.save()==base&&x.e.save(x.b)==ev,"failed single frozen nonphysical window");
   l.row("branch_declaration",label(i,a),",\"decision_seek\":",bit(a!=0),",\"draw_allowed\":",bit(a==1),",\"base_body\":",gnle7::checksum(base),",\"base_life\":",gnle7::checksum(j),",\"base_evidence\":",gnle7::checksum(ev),",\"compare\":\"",a==0?"STAY":a==1?"SEEK_DRAW":"SAME_SEEK_NO_DRAW","\"");save(l,i,1,a,x);++total;
  }
 }puts(l.dir/"cohorts.tsv",declared.str());l.row("all_sealed",",\"decisions\":",arms,",\"physical_representatives\":",total,",\"probes_read\":0,\"external_work\":false");
}
using Key=std::pair<int,int>;
std::vector<Key> keys(Log&l){std::istringstream s(txt(l.dir/"cohorts.tsv"));std::vector<Key>v;std::string z;
 for(int i=1;i<=24;++i){ck(bool(std::getline(s,z)),"short cohorts file");auto w=split(z);ck(w.size()==2&&num(w[0])==U(i)&&num(w[1])<=1,"cohorts invalid");for(int a=0;a<=(num(w[1])?2:0);++a)v.push_back({i,a});}
 ck(!std::getline(s,z),"extra cohorts rows");return v;}
bool maintenance(Log&l,Key k,Owner&o,bool interrupt){auto&b=o.b;auto&m=o.life;int i=k.first,a=k.second;
 while(true){auto op=m.advance_seek(b);if(!op)break;
  ck(a>0&&(*op==Draw||*op==A::Forward||*op==A::Right||*op==A::Left),"unauthorized maintenance act");
  if(*op==Draw)ck(a==1&&b.at_source()&&m.reached_source()&&!m.cut_at_source(),"draw without actual physical arrival");
  auto r=apply(l,i,a,b,*op,*op==Draw?"DRAW":"RETURN");o.e.observe(b,*op,r);m.seek_receipt(b,*op,r);
  if(interrupt&&a==1&&r.accepted&&*op!=Draw&&m.active_offsite_after_return_step(b)){
   ck(!b.at_source()&&m.used()&&m.return_steps()>0&&!m.seek_finished(),"no genuine in-flight charge");l.row("mid_cut",label(i,a),",\"return_steps\":",m.return_steps(),",\"last_action\":",int(*op),",\"last_moved\":",bit(r.moved),",\"life\":",life_state(m),",\"state\":",state(b));save(l,i,2,a,o);return true;}
 }
 ck(m.used()&&m.seek_finished(),"window not terminal");if(m.drew())ck(a==1&&b.at_source()&&b.audit().draws==1&&m.draw_q()>1&&m.reached_source()&&m.return_steps()>0,"false finished recovery");
 l.row("maintenance_end",label(i,a),",\"state\":",state(b),",\"life\":",life_state(m),",\"actual_net_from_cut\":",b.reserve()-m.cut_reserve(),",\"target_disclosed\":false");save(l,i,3,a,o);return false;}
void phase2(Log&l){l.prev(1);Key mid{0,0};for(auto k:keys(l)){auto o=reopen(l,k.first,1,k.second);if(maintenance(l,k,o,true)){mid=k;break;}}
 puts(l.dir/"cursor.tsv",std::to_string(mid.first)+"\t"+std::to_string(mid.second));l.row("process_cut",",\"mid_owner\":",mid.first,",\"mid_arm\":",mid.second,",\"target_disclosed\":false");}
void phase3(Log&l){l.prev(1);l.prev(2);auto vals=split(txt(l.dir/"cursor.tsv",80));ck(vals.size()==2&&num(vals[0])<=24&&num(vals[1])<=2,"cursor shape");Key mid{int(num(vals[0])),int(num(vals[1]))};auto kk=keys(l);
 ck((mid==Key{0,0})||(mid.second==1&&std::find(kk.begin(),kk.end(),mid)!=kk.end()),"cursor not genuine");
 for(auto k:kk){if(mid.first==0||k<mid){auto z=reopen(l,k.first,3,k.second);ck(z.life.used()&&z.life.seek_finished(),"earlier branch not terminal");continue;}
  auto o=reopen(l,k.first,k==mid?2:1,k.second);if(k==mid){ck(o.life.active_offsite_after_return_step(o.b)&&o.life.used()&&o.life.return_steps()>0,"not an active persisted pursuit");
   auto old=o.life.save(o.b);auto test=Life::restore(old,o.b);ck(!test.open_window(o.b,true,true)&&test.save(o.b)==old,"restart granted second window");
   l.row("mid_resume",label(k.first,k.second),",\"old_pid_reaped\":true,\"no_reissue\":true,\"negative_test_on_separate_copy\":true,\"life_pin\":",gnle7::checksum(old),",\"state\":",state(o.b));}
  ck(!maintenance(l,k,o,false),"unexpected second mid cut");}
 l.row("all_windows_ended",",\"owners\":24,\"branches\":",kk.size(),",\"mid_owner\":",mid.first,",\"mid_arm\":",mid.second,",\"probes_read\":0");}
void native_fixture(Log&l,int idx,const char*name){
 ck((idx==1||idx==4)&&l.prior_tries+l.tries+(idx==1?2:56)<=16384,"fixture transaction prebudget");auto c=gnle18::authority_control_row(idx);l.tries+=int(c.trace.size());int paid=0,fee=0,j=0;
 for(auto&t:c.trace){auto&r=t.result;ck(l.previous+l.actions+paid<16384,"native fixture cap");paid+=r.accepted;fee+=r.cost;
  l.row("fixture_receipt",",\"name\":\"",name,"\",\"ordinal\":",++j,",\"owner\":",t.commit.owner,",\"world\":",t.commit.world,",\"action\":",int(t.commit.action),",\"before\":",caudit(t.before),",\"after\":",caudit(t.after),",\"physical_before\":",t.physical_before,",\"physical_after\":",t.physical_after,",\"body_before\":",t.body_before,",\"body_after\":",t.body_after,",\"accepted\":",bit(r.accepted),",\"code\":\"",code(r.code),"\",\"cost\":",r.cost,",\"q\":",r.q);}
 for(auto&im:c.artifacts){const auto f=std::string("fixture-")+name+"-"+im.first+".bin";put(l.dir/f,im.second);l.row("fixture_image",",\"name\":\"",name,"\",\"file\":\"",f,"\",\"size\":",im.second.size(),",\"pin\":",gnle7::checksum(im.second));}
 ck(c.paid==paid&&c.charge==fee,"fixture totals");l.actions+=paid;l.cost+=fee;l.row("control",",\"name\":\"",name,"\",\"original_native_fixture\":\"",c.name,"\",\"pass\":",bit(c.pass),",\"paid\":",paid,",\"charge\":",fee,",\"evidence\":",c.detail_raw);ck(c.pass,"focused authority fixture failed");}
struct Ready { Key k;Owner o;};
void phase4(Log&l,const fs::path&sealed){
 l.prev(1);l.prev(2);l.prev(3);auto kk=keys(l);std::vector<Ready> owners;size_t returned=0,fees=0;
 for(auto k:kk){auto o=reopen(l,k.first,3,k.second);ck(o.life.seek_finished()&&o.life.used()&&o.life.probe_target()==0,"open nonterminal before probe");
  const auto b0=o.b.save(),m0=o.life.save(o.b),e0=o.e.save(o.b);
  const bool blocked=!o.life.open_window(o.b,true,true);const bool inert=!o.life.advance_seek(o.b).has_value();
  ck(blocked&&inert&&b0==o.b.save()&&m0==o.life.save(o.b)&&e0==o.e.save(o.b),"terminal wake mutated or reopened work");
  l.row("wake",label(k.first,k.second),",\"open_refused\":",bit(blocked),",\"no_motor\":",bit(inert),",\"same_body\":true,\"same_life\":true,\"same_evidence\":true,\"target_visible\":false,\"bpin\":",gnle7::checksum(b0),",\"lpin\":",gnle7::checksum(m0),",\"epin\":",gnle7::checksum(e0));
  returned+=size_t(o.life.return_steps());fees+=size_t(o.life.return_cost());owners.push_back({k,std::move(o)});
 }
 l.row("control",",\"name\":\"RESTART_NO_NEW_WINDOW\",\"pass\":true,\"observed_fresh_resumes\":",owners.size(),",\"paid\":0");
 l.row("control",",\"name\":\"TERMINAL_WAKE_INERT\",\"pass\":true,\"terminal_checked\":",owners.size(),",\"paid\":0");
 const bool unknown=gnle19::unknown_source_control();l.row("control",",\"name\":\"UNKNOWN_SOURCE\",\"pass\":",bit(unknown),",\"fixture\":true,\"known_coordinate_supplied\":false,\"paid\":0");ck(unknown,"unknown source guessed hidden location");
 native_fixture(l,1,"NO_OFFSITE_DRAW");
 ck(fees>=returned&&(returned!=0||fees==0),"free return movement");l.row("control",",\"name\":\"PAID_RETURN\",\"pass\":true,\"actual_cohort_steps\":",returned,",\"actual_cohort_fee\":",fees,",\"fallback_fixture_if_no_cohort_return\":\"UNAFFORDABLE_NO_MOVE\",\"paid\":0");
 auto in=txt(sealed);auto t=targets(in);puts(l.dir/"revealed.tsv",in);l.row("probe_reveal",",\"owners\":24,\"terminal_branches\":",kk.size(),",\"one\":12,\"two\":12");
 for(auto&v:owners){auto k=v.k;auto&o=v.o;const auto i=k.first,a=k.second;const int target=t[i];
  if(o.life.prefix_ok()){ck(o.b.scene().object_seen[target-1]&&o.b.view().holding==0,"granted never-observed item");
   l.row("probe_grant",label(i,a),",\"object\":",target,",\"state\":",state(o.b),",\"seen\":true,\"local_return_goal_ended\":true");}
  while(true){auto act=o.life.advance_probe(o.b,target);if(!act)break;
   ck(*act==A::Left||*act==A::Right||*act==A::Forward||*act==A::Pick,"forbidden probe action");auto r=apply(l,i,a,o.b,*act,"PROBE");o.e.observe(o.b,*act,r);o.life.probe_receipt(o.b,*act,r);}
  ck(o.life.probe_done()&&(!o.life.probe_success()||(o.life.prefix_ok()&&o.b.view().holding==target)),"false neutral completion");
  l.row("probe_end",label(i,a),",\"object\":",target,",\"grants\":",int(o.life.prefix_ok()),",\"success\":",bit(o.life.probe_success()),",\"status\":\"",o.life.probe_reason(),"\",\"state\":",state(o.b),",\"life\":",life_state(o.life));save(l,i,4,a,o);
 }
 int witnessed=l.unaffordable;for(int ph=1;ph<=3;++ph)witnessed+=int(num(txt(l.dir/("p"+std::to_string(ph)+"-denials.tsv"),64)));
 if(witnessed==0||returned==0)native_fixture(l,4,"UNAFFORDABLE_NO_MOVE");
 else l.row("control",",\"name\":\"UNAFFORDABLE_NO_MOVE\",\"pass\":true,\"cohort_receipts\":",witnessed,",\"paid\":0,\"charge\":0,\"no_fixture_repeated\":true");
}
}
int main(int argc,char**argv){using namespace eval19;try{
 ck(argc>=3,"p1 PUBLIC RAW | p2 RAW | p3 RAW | p4 PROBES RAW");std::string p=argv[1];ck(((p=="p1"||p=="p4")&&argc==4)||((p=="p2"||p=="p3")&&argc==3),"unexpected phase/arguments");
 int ph=p[1]-'0';Log l(argv[argc-1],ph);if(ph==1)phase1(l,argv[2]);else if(ph==2)phase2(l);else if(ph==3)phase3(l);else phase4(l,argv[2]);l.close();return 0;
 }catch(const std::exception&e){std::cerr<<"GNLE19 STOP: "<<e.what()<<"\n";return 1;}}
