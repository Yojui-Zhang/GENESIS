// GNLE21 independent recorder. One paid native body per active branch.
#include "paid_body.hpp"
#include "guided_life.hpp"
#include "eval_io21.hpp"
#include "../growth_21/pursuit_policy.hpp"
#include "../growth_22/sustained_life.hpp"
#include <array>
#include <iostream>
#include <map>
#include <tuple>
namespace eval21 {
using namespace gnle18;
using gnle21::PaidBody;using gnle21::Guided;using A=gnle::Action;
const char* bit(bool b){return b?"true":"false";}
struct Case{int id,ref,swap;U seed;};
std::vector<Case> maps(const std::string&in){std::istringstream f(in);std::string line;std::set<U> uniq;std::vector<Case> out;while(std::getline(f,line)){
 auto w=split(line);ck(w.size()==4&&out.size()<16,"public corpus shape");U id=num(w[0]),seed=num(w[1]),r=num(w[2]),s=num(w[3]);
 ck(id==out.size()+1&&r>=1&&r<=2&&s<=1&&uniq.insert(seed).second,"bad public corpus");out.push_back({int(id),int(r),int(s),seed});}ck(out.size()==16,"incomplete public maps");return out;}
std::string label(int id,int arm){return ",\"owner\":"+std::to_string(id)+",\"arm\":"+std::to_string(arm);}
template<class P>std::string xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
std::string seen(const Body&b){auto s=b.scene();std::ostringstream o;o<<"{\"seen\":["<<s.object_seen[0]<<","<<s.object_seen[1]<<"],\"objects\":["<<xy(s.object[0])<<","<<xy(s.object[1])<<"],\"local\":"<<xy(s.body)<<",\"station\":"<<xy(s.station)<<",\"station_seen\":"<<bit(s.station_seen)<<"}";return o.str();}
std::string view(const Body&b){auto v=b.view();std::ostringstream o;o<<"{\"dir\":"<<v.dir<<",\"initial\":"<<v.initial_dir<<",\"hand\":"<<v.holding<<",\"remaining\":"<<v.remaining<<",\"ref\":"<<v.reference<<",\"cells\":\"";
 for(unsigned j=0;j<25;j++)for(int x:{v.cells[j].wall,v.cells[j].station,v.cells[j].object,v.surface[j]}){ck(x>=-1&&x<=9,"local cell range");o<<(x==-1?'-':char('0'+x));}o<<"\"}";return o.str();}
std::string state(const Body&b){auto s=b.audit();std::ostringstream o;o<<"{\"r\":"<<s.r<<",\"s\":"<<s.s<<",\"d\":"<<s.d<<",\"step\":"<<s.step<<",\"cost\":"<<s.cost<<",\"x\":"<<s.x<<",\"y\":"<<s.y<<",\"dir\":"<<s.dir<<",\"hand\":"<<s.holding<<",\"draws\":"<<s.draws<<",\"terminal\":"<<bit(s.terminal)<<",\"at_source\":"<<bit(b.at_source())<<"}";return o.str();}
const char* code(Code z){switch(z){case Code::Paid:return "PAID";case Code::Resource:return "RESOURCE";case Code::Illegal:return "ILLEGAL";case Code::Stale:return "STALE";case Code::Blocked:return "BLOCKED";}throw std::runtime_error("unknown authority code");}
void conserved(const Body&b){auto v=b.audit();ck(v.r>=0&&v.r<=128&&v.s>=0&&v.s<=64&&v.d>=0&&v.r+v.s+v.d==192&&v.d==v.cost&&v.step>=0&&v.step<=128&&v.draws>=0&&v.r==b.reserve()&&v.cost==b.cost()&&v.step==b.step(),"native conservation/clock disagreement");}
std::string caudit(const Audit&v){std::ostringstream o;o<<"{\"r\":"<<v.r<<",\"s\":"<<v.s<<",\"d\":"<<v.d<<",\"step\":"<<v.step<<",\"cost\":"<<v.cost<<",\"x\":"<<v.x<<",\"y\":"<<v.y<<",\"dir\":"<<v.dir<<",\"hand\":"<<v.holding<<",\"draws\":"<<v.draws<<",\"terminal\":"<<bit(v.terminal)<<"}";return o.str();}
gnle21::Paid apply(Log&l,int id,int a,PaidBody&paid,A act,const char*work){
 const auto&b=paid.body();ck(l.previous+l.actions<12288&&l.prior_tries+l.tries<12288&&!b.done()&&b.step()<128,"activity attempted at hard bound");ck(int(act)>=0&&(int(act)<=4||act==Draw),"operation outside permission");conserved(b);
 ++l.tries;auto before=b.audit();auto pre=b.save();auto pre_physical=b.physical_bytes_for_recorder();int g0=b.guard_for_recorder();auto p=b.commit(act);ck(p.owner==U(id)&&p.world==wid(id)&&p.step==before.step&&p.action==act,"unbound native commit");l.row("commit",label(id,a),",\"work\":\"",work,"\",\"action\":",int(act),",\"step\":",p.step,",\"bind\":",p.observation,",\"state\":",state(b),",\"view\":",view(b),",\"before_pin\":",gnle7::checksum(pre),",\"physical_before\":",gnle7::checksum(pre_physical),",\"guard_before\":",g0);
 auto reply=paid.apply(act);const auto&r=reply.result;auto post=b.audit();conserved(b);
 if(r.accepted){++l.actions;l.cost+=r.cost;ck(r.code==Code::Paid&&r.cost>=1&&post.step==before.step+1&&post.d==before.d+r.cost&&post.cost==before.cost+r.cost&&r.total==post.cost,"accepted receipt disagreement");
  if(act==Draw){int q=std::min(32,std::min(before.s,128-(before.r-1)));ck(before.r>=1&&q>1&&r.q==q&&r.cost==1&&post.r==before.r-1+q&&post.s==before.s-q&&post.draws==before.draws+1,"false recovery");}
  else ck(!r.q&&post.r==before.r-r.cost&&post.s==before.s&&post.draws==before.draws,"ordinary debit disagreement");
 }else{
  if(r.code==Code::Resource&&act!=Draw)++l.unaffordable;const auto after=b.save();int expect=(r.code==Code::Resource)?1:((r.code==Code::Illegal&&act==Draw&&!b.done())?2:g0);
  ck(r.code!=Code::Paid&&r.cost==0&&r.q==0&&pre_physical==b.physical_bytes_for_recorder()&&b.guard_for_recorder()==expect,"refusal mutated physical world/body or inconsistent guard");
  if(expect==g0)ck(after==pre,"refusal modified unrelated guard or physical bytes");
  else ck(after.size()==pre.size()&&after.size()>=42&&std::equal(pre.begin(),pre.begin()+24,after.begin())&&std::equal(pre.begin()+26,pre.end()-8,after.begin()+26)&&after[24]==expect&&after[25]==int(act),"only denial guard/action/checksum may differ");
 }
 l.row("receipt",label(id,a),",\"work\":\"",work,"\",\"action\":",int(act),",\"accepted\":",bit(r.accepted),",\"code\":\"",code(r.code),"\",\"cost\":",r.cost,",\"q\":",r.q,",\"moved\":",bit(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"halted\":",bit(r.halted),",\"state\":",state(b),",\"view\":",view(b),",\"after_pin\":",gnle7::checksum(b.save()),",\"physical_after\":",gnle7::checksum(b.physical_bytes_for_recorder()),",\"guard_after\":",b.guard_for_recorder());return reply;}
using P=gnle8::Point;
struct Rank{int first=0;U first_site=0;std::array<int,4> cold{};U sitea=0,siteb=0;int formal=0;U order=0;};
using Ranks=std::array<Rank,17>;
Ranks ranks(const std::string&in){Ranks z{};std::istringstream s(in);std::string line;int i=0,f=0,g=0;while(std::getline(s,line)){auto v=split(line);ck(v.size()==11&&++i<=16&&num(v[0])==U(i),"ranks rows");
 auto&d=z[i];d.first=int(num(v[1]));d.first_site=num(v[2]);for(int k=0;k<4;++k){U a=num(v[k+3]);ck(a==3||a==4,"cold action");d.cold[k]=int(a);}
 d.sitea=num(v[7]);d.siteb=num(v[8]);d.formal=int(num(v[9]));d.order=num(v[10]);ck((d.first==1||d.first==2)&&(d.formal==1||d.formal==2),"ranks control");f+=d.first==1;g+=d.formal==1;}
 ck(i==16&&f==8&&g==8,"rank balance");return z;}
int coord(std::string v){int n=0;auto r=std::from_chars(v.data(),v.data()+v.size(),n);ck(r.ec==std::errc{}&&r.ptr==v.data()+v.size()&&n>=-12&&n<=12,"bad coordinate");return n;}
struct Ticket {int id,slot;P p;};
std::vector<Ticket> tickets(std::string in){std::vector<Ticket> z;std::set<std::pair<int,int>> seen;std::istringstream f(in);std::string line;
 while(std::getline(f,line)){auto v=split(line);ck(v.size()==4,"teacher packet");int i=int(num(v[0])),s=int(num(v[1]));ck(i>=1&&i<=16&&s>=1&&s<=2&&seen.insert({i,s}).second,"ticket shape");z.push_back({i,s,{coord(v[2]),coord(v[3])}});}
 ck(z.size()%2==0&&z.size()<=32,"ticket count");return z;}
using Names=std::array<std::array<std::uint32_t,2>,17>;
Names names(const std::string&in,const std::vector<Ticket>&ts){Names n{};std::set<U> all;std::istringstream f(in);std::string line;size_t k=0;
 while(std::getline(f,line)){auto v=split(line);ck(v.size()==3&&k<ts.size(),"teacher response shape");auto t=ts[k++];U sym=num(v[2]);ck(num(v[0])==U(t.id)&&num(v[1])==U(t.slot)&&sym>6&&sym<=UINT32_MAX&&all.insert(sym).second,"teacher distinct/ordered");n[t.id][t.slot-1]=std::uint32_t(sym);}
 ck(k==ts.size(),"teacher missing names");return n;}
struct Owner{PaidBody body;Guided mind;};
Parts image(const Owner&o){return {o.body.save(),o.mind.save(o.body)};}
bool same(const Parts&a,const Parts&b){return a.body==b.body&&a.guide==b.guide;}
void budget(Log&l,const Owner&o){const size_t extra=sizeof(Guided);ck(extra<=2048&&PaidBody::ActorBudget+extra<=65536,"private integration cap");l.ownmax=std::max(l.ownmax,PaidBody::ActorBudget+extra);}
std::string mindstate(const Guided&m){std::ostringstream s;s<<"{\"guided\":"<<bit(m.guided())<<",\"guide_done\":"<<bit(m.guide_done())<<",\"guide_reason\":\""<<m.guide_reason()<<"\",\"named_done\":"<<bit(m.named_done())<<",\"named_success\":"<<bit(m.named_success())<<",\"nodes\":"<<m.nodes()<<",\"hand_count\":"<<m.hand_count()<<",\"place_count\":"<<m.place_count()<<",\"hand_bytes\":"<<m.hand_bytes().size()<<",\"skill_bytes\":"<<m.skill_bytes().size()<<",\"place_bytes\":"<<m.place_bytes().size()<<"}";return s.str();}
void jointrow(Log&l,const char*t,int i,int st,int a,const Owner&o,const Parts&p,const Bytes&w){
 const auto&b=o.body.body();auto bb=b.save(),ee=o.body.evidence().save(b),we=o.body.work_evidence().save(b);
 l.row(t,label(i,a),",\"stage\":",st,",\"world\":",b.world(),",\"bytes\":",w.size(),",\"paid_bytes\":",p.body.size(),",\"guide_bytes\":",p.guide.size(),",\"integration_ram\":",sizeof(Guided),",\"wire\":",gnle7::checksum(w),",\"bpin\":",gnle7::checksum(bb),",\"paid_pin\":",gnle7::checksum(p.body),",\"guide_pin\":",gnle7::checksum(p.guide),",\"epin\":",gnle7::checksum(ee),",\"wepin\":",gnle7::checksum(we),",\"hand_pin\":",gnle7::checksum(o.mind.hand_bytes()),",\"skill_pin\":",gnle7::checksum(o.mind.skill_bytes()),",\"place_pin\":",gnle7::checksum(o.mind.place_bytes()),",\"guard\":",b.guard_for_recorder(),",\"physical_pin\":",gnle7::checksum(b.physical_bytes_for_recorder()),",\"state\":",state(b),",\"mind\":",mindstate(o.mind),",\"scene\":",seen(b),",\"view\":",view(b));}
void save(Log&l,int i,int st,int a,const Owner&o){budget(l,o);auto p=image(o);auto w=pack(i,st,a,p);put(file(l.dir,i,st,a),w);jointrow(l,"save",i,st,a,o,p,w);}
Owner restore(const Parts&p,int i){auto b=PaidBody::restore(p.body,U(i),wid(i));auto m=Guided::restore(p.guide,b);return {std::move(b),std::move(m)};}
Owner reopen(Log&l,int i,int st,int a){auto w=get(file(l.dir,i,st,a));auto p=unpack(w,i,st,a);auto o=restore(p,i);ck(same(p,image(o)),"nonexact joint reopen");budget(l,o);jointrow(l,"reopen",i,st,a,o,p,w);return o;}
std::string estimates(const gnle19::Estimate&f){std::ostringstream o;o<<"{\"lower\":"<<f.lower<<",\"upper\":"<<f.upper<<",\"steps_lo\":"<<f.steps_lo<<",\"steps_hi\":"<<f.steps_hi<<",\"q_lo\":"<<f.q_lo<<",\"q_hi\":"<<f.q_hi<<",\"stock_lo\":"<<f.stock_lo<<",\"stock_hi\":"<<f.stock_hi<<",\"work\":"<<f.work<<",\"scans\":"<<f.scans<<",\"route\":"<<bit(f.route)<<",\"source\":"<<bit(f.source)<<",\"exact_path\":"<<bit(f.exact_path)<<"}";return o.str();}
using Roster=std::array<bool,17>;
Roster roster(Log&l){Roster o{};for(auto x:tickets(txt(l.dir/"TEACHER_PACKET.tsv")))o[x.id]=true;return o;}
void phase1(Log&l,const fs::path&pub,const fs::path&rank){
 auto pi=txt(pub),ri=txt(rank);auto mm=maps(pi);auto rr=ranks(ri);puts(l.dir/"public.tsv",pi);puts(l.dir/"ranks.tsv",ri);
 std::vector<std::tuple<U,int,int,P>> named;std::ostringstream later;
 for(auto c:mm){int i=c.id;const auto&x=rr[i];auto b=PaidBody::birth(c.seed,c.ref,c.swap,gnle3::law((i-1)%4),U(i),wid(i));auto m=Guided::birth(b);Owner o{std::move(b),std::move(m)};const auto&v=o.body.body();
  ck(v.step()==0&&v.reserve()==128&&v.at_source(),"nonblank birth");l.row("birth",label(i,-1),",\"world\":",wid(i),",\"seed\":",c.seed,",\"ref\":",c.ref,",\"swap\":",c.swap,",\"state\":",state(v),",\"scene\":",seen(v),",\"view\":",view(v));
  while(!v.done()){auto a=v.scout();if(!a)break;ck(*a==A::Forward||*a==A::Right||*a==A::Left,"scout has no actual hand task");
   auto r=apply(l,i,-1,o.body,*a,"W0");o.mind.record_scout(r,o.body);if(!r.result.accepted)break;}
  ck(o.body.seal_exploration(),"first quiet seal refused");l.row("first_quiet",label(i,-1),",\"state\":",state(v),",\"eligible\":",bit(o.body.prefix_ok()),",\"scene\":",seen(v),",\"no_draw\":true");
  bool grant=o.body.prefix_ok()&&o.mind.begin_guide(o.body,x.first,x.first_site,x.cold);
  if(grant){l.row("guide_grant",label(i,-1),",\"target\":",x.first,",\"site_rank\":",x.first_site,",\"state\":",state(v));
   while(true){auto a=o.mind.next_guide(o.body);if(!a)break;ck(*a!=Draw&&*a!=A::Stop,"guide cannot draw or terminate world explicitly");
     auto r=apply(l,i,-1,o.body,*a,"GUIDE");o.mind.guide_receipt(r,o.body);}
   ck(o.mind.guide_done(),"guide not formally ended");}
  const bool completed=grant&&o.mind.guide_completed();const bool learned=completed&&o.mind.guided();const bool eligible=learned&&o.mind.seal_pair(o.body,x.sitea,x.siteb);
  if(eligible){auto p=o.mind.pair();ck(bool(p),"missing legal pair");for(int j=0;j<2;++j)named.emplace_back(x.order,i,j+1,p->at[j]);}
  later<<i<<'\t'<<(3-x.first)<<'\t'<<x.formal<<'\n';
  l.row("guide_end",label(i,-1),",\"granted\":",bit(grant),",\"success\":",bit(completed),",\"skill_ready\":",bit(learned),",\"name_eligible\":",bit(eligible),",\"mind\":",mindstate(o.mind),",\"state\":",state(v),",\"scene\":",seen(v),",\"first_target\":",x.first,",\"first_dest\":",grant?xy(o.mind.guide_destination()):"null");
  save(l,i,1,-1,o);
 }
 std::sort(named.begin(),named.end(),[](const auto&a,const auto&b){return std::tie(std::get<0>(a),std::get<1>(a),std::get<2>(a))<std::tie(std::get<0>(b),std::get<1>(b),std::get<2>(b));});
 std::ostringstream ts;for(auto&o:named){auto p=std::get<3>(o);ts<<std::get<1>(o)<<'\t'<<std::get<2>(o)<<'\t'<<p.x<<'\t'<<p.y<<'\n';}
 puts(l.dir/"TEACHER_PACKET.tsv",ts.str());puts(l.dir/"LATER.tsv",later.str());l.row("teacher_packet_sealed",",\"owners\":16,\"declarations\":",named.size(),",\"paid_teacher_answers\":0");
}
struct Ready{int i;bool seek;bool local;Parts original;};
void phase2(Log&l,const fs::path&namepath){
 l.prev(1);auto tt=tickets(txt(l.dir/"TEACHER_PACKET.tsv"));auto ntext=txt(namepath);auto ns=names(ntext,tt);puts(l.dir/"NAMES.tsv",ntext);
 auto ok=roster(l);std::vector<Ready> all;std::ostringstream asgn;
 for(int i=1;i<=16;++i){if(!ok[i]){asgn<<i<<"\t-1\n";continue;}auto o=reopen(l,i,1,-1);auto&b=o.body.body();const auto orig=image(o);const auto hand=o.mind.hand_bytes(),skill=o.mind.skill_bytes();
  auto p=o.mind.pair();ck(bool(p)&&o.mind.guided(),"unqualified teacher entry");
  for(int j=0;j<2;++j){const auto sym=ns[i][j];auto point=p->at[j];auto ans=o.mind.teach(o.body,sym,j);
    ck(ans==gnle17::PlaceStatus::Added,"actual teacher declaration refused");
    ck(o.body.save()==orig.body&&o.mind.hand_bytes()==hand&&o.mind.skill_bytes()==skill,"naming modified physical/skill");
    l.row("teach",label(i,-1),",\"slot\":",j+1,",\"symbol\":",sym,",\"point\":",xy(point),",\"state\":",state(b),",\"skill_pin\":",gnle7::checksum(skill));}
  auto z=image(o);
  // A named symbol alone cannot authorize external work during no-task maintenance.
  ck(!o.mind.begin_named(o.body,1,ns[i][0])&&same(z,image(o)),"teaching or no-task window authorized work");
  l.row("control",",\"name\":\"NO_WORK_FROM_NAMING\",\"owner\":",i,",\"pass\":true");
  save(l,i,2,-1,o);auto est=gnle19::estimate(b,o.body.evidence());auto a=gnle20::select_maintenance(b,o.body.evidence(),est,3,true),d=gnle20::select_maintenance(b,o.body.evidence(),est,4,true);
  ck(a.seek==d.seek&&a.draw_here==d.draw_here&&same(z,image(o)),"C2 no same-info equivalence");
  const bool ask=a.seek||a.draw_here;
  l.row("decision",label(i,1),",\"seek\":",bit(a.seek),",\"local\":",bit(a.draw_here),",\"affirmative\":",bit(ask),",\"reason\":\"",a.reason,"\",\"state\":",state(b),",\"estimate\":",estimates(est),",\"future_task_visible\":false,\"C0_stay\":true,\"C2_equal_readonly\":true");
  asgn<<i<<'\t'<<int(ask)<<'\n';all.push_back({i,a.seek,a.draw_here,std::move(z)});
 }
 puts(l.dir/"strategies.tsv",asgn.str());l.row("all_name_and_needs_sealed",",\"eligible\":",all.size(),",\"future_task_visible\":false");
 for(auto&x:all)for(int a=0;a<=(x.seek||x.local?1:0);++a){auto o=restore(x.original,x.i);auto&b=o.body.body();const auto h=o.mind.hand_bytes(),s=o.mind.skill_bytes(),p=o.mind.place_bytes();const auto before=b.audit();
  ck(o.body.open_window(a==1,true),"second window did not open");
  if(o.body.window_active()){auto pre=image(o);
   ck(!o.mind.begin_named(o.body,3-o.mind.guide_target(),ns[x.i][0])&&same(pre,image(o)),"active idle maintenance authorized named work");
   l.row("control",",\"name\":\"NO_WORK_FROM_ACTIVE_MAINTENANCE\",\"owner\":",x.i,",\"arm\":",a,",\"pass\":true");}
  while(true){auto op=o.body.next_window();if(!op)break;ck(*op==Draw||*op==A::Forward||*op==A::Left||*op==A::Right,"maintenance attempted work");auto r=apply(l,x.i,a,o.body,*op,"MAINTENANCE");(void)r;}
  ck(o.body.window_finished(),"unsettled maintenance window");auto stable=o.body.save();ck(!o.body.open_window(true,true)&&!o.body.next_window().has_value()&&o.body.save()==stable,"maintenance regrant");
  ck(h==o.mind.hand_bytes()&&s==o.mind.skill_bytes()&&p==o.mind.place_bytes(),"maintenance modified acquired skill/names");
  const int q=before.s-b.audit().s,fee=b.cost()-before.cost;
  ck(b.reserve()-before.r==q-fee&&b.audit().draws-before.draws<=1,"window double charge/supply");
  l.row("maintenance_end",label(x.i,a),",\"q\":",q,",\"cost\":",fee,",\"net\":",q-fee,",\"local\":",bit(o.body.window().local),",\"seek\":",bit(o.body.window().started),",\"kind\":\"",q?(o.body.window().local?"LOCAL_DRAW":"SEEK_DRAW"):"NO_DRAW","\",\"status\":\"",o.body.window().status(),"\",\"state\":",state(b),",\"repeat_blocked\":true,\"skill_pin\":",gnle7::checksum(s));
  save(l,x.i,3,a,o);
 }
}
using Mapping=std::array<int,17>;
Mapping mapping(Log&l){Mapping a{};std::istringstream s(txt(l.dir/"strategies.tsv"));std::string line;int i=0;
 while(std::getline(s,line)){auto v=split(line);ck(v.size()==2&&++i<=16&&num(v[0])==U(i),"assignment");if(v[1]=="-1")a[i]=-1;else{ck(num(v[1])<=1,"bad branch");a[i]=int(num(v[1]));}}ck(i==16,"assignment count");return a;}
using Later=std::array<std::pair<int,int>,17>;
Later later(Log&l){Later a{};std::istringstream s(txt(l.dir/"LATER.tsv"));std::string line;int i=0;
 while(std::getline(s,line)){auto v=split(line);ck(v.size()==3&&++i<=16&&num(v[0])==U(i),"later task");auto t=num(v[1]),n=num(v[2]);ck(t>=1&&t<=2&&n>=1&&n<=2,"later request");a[i]={int(t),int(n)};}ck(i==16,"later count");return a;}
void phase3(Log&l){l.prev(1);l.prev(2);auto as=mapping(l);auto tt=tickets(txt(l.dir/"TEACHER_PACKET.tsv"));auto ns=names(txt(l.dir/"NAMES.tsv"),tt);
 std::vector<std::tuple<int,int,Owner>> ready;
 for(int i=1;i<=16;++i)for(int a=0;a<=as[i];++a){auto o=reopen(l,i,3,a);const auto p=image(o);
  ck(!o.body.open_window(true,true)&&!o.body.next_window().has_value()&&same(p,image(o)),"fresh body granted old window");
  l.row("control",",\"name\":\"REOPEN_NO_REPEAT\",\"owner\":",i,",\"arm\":",a,",\"pass\":true");
  bool rejected=false;try{(void)PaidBody::restore(p.body,U(i)+100,wid(i));}catch(const std::exception&){rejected=true;}
  bool bad=false;try{auto truncated=p.body;truncated.pop_back();(void)PaidBody::restore(truncated,U(i),wid(i));}catch(const std::exception&){bad=true;}
  bool mismatch=false;try{(void)unpack(pack(i,3,a,p),i+1,3,a);}catch(const std::exception&){mismatch=true;}
  ck(rejected&&bad&&mismatch,"wrong/invalid owner body joint accepted");l.row("control",",\"name\":\"WRONG_IDENTITY\",\"owner\":",i,",\"arm\":",a,",\"pass\":true");
  std::uint32_t unknown=1;while(unknown==ns[i][0]||unknown==ns[i][1])++unknown;
  ck(!o.mind.resolve(o.body,3-o.mind.guide_target(),unknown)&&!o.mind.begin_named(o.body,3-o.mind.guide_target(),unknown)&&same(p,image(o)),"unknown name obtained authorization");
  l.row("control",",\"name\":\"UNKNOWN_NAME_ZERO_ACTION\",\"owner\":",i,",\"arm\":",a,",\"pass\":true");
  ready.emplace_back(i,a,std::move(o));}
 auto jobs=later(l);l.row("formal_reveal",",\"all_branches\":",ready.size(),",\"named_teacher_withdrawn\":true");
 for(auto&v:ready){const int i=std::get<0>(v),a=std::get<1>(v);auto&o=std::get<2>(v);const auto&b=o.body.body();
  const auto [target,slot]=jobs[i];const auto symbol=ns[i][slot-1];auto pair=o.mind.pair();ck(bool(pair),"names not retained");const auto expected=pair->at[slot-1];
  auto old=image(o);auto goal=o.mind.resolve(o.body,target,symbol);bool match=goal&&goal->token==target&&goal->dest.x==expected.x&&goal->dest.y==expected.y;ck(match&&same(old,image(o)),"C2 same-info resolution mismatch");
  auto request=o.mind.check_named(o.body,target,symbol);ck(same(old,image(o)),"direct skill check moved body");
  l.row("C2_direct",label(i,a),",\"op\":",int(request.op),",\"point\":",xy(request.point),",\"code\":",request.code,",\"node\":",request.node,",\"paid\":0");
  const auto skill=o.mind.skill_bytes(),hand=o.mind.hand_bytes(),place=o.mind.place_bytes();const bool grant=o.mind.begin_named(o.body,target,symbol);
  l.row("named_request",label(i,a),",\"target\":",target,",\"symbol\":",symbol,",\"granted\":",bit(grant),",\"C2_lookup_equal\":true,\"state\":",state(b));
  if(grant){auto q=o.mind.check_named(o.body,target,symbol);ck(q.op==request.op&&q.point.x==request.point.x&&q.point.y==request.point.y&&q.code==request.code&&q.node==request.node,"direct same-info decision diverged");while(true){auto op=o.mind.next_named(o.body);if(!op)break;ck(*op!=Draw&&*op!=A::Stop,"named work no recovery/new authority");auto r=apply(l,i,a,o.body,*op,"NAMED");o.mind.named_receipt(r,o.body);}
   ck(o.mind.named_done()&&o.body.finish_named(),"named work not closed");}else if(!o.body.final())ck(o.body.finish_named(),"unavailable named work not terminal");
  bool success=grant&&o.mind.named_success();auto s=b.scene();if(success)ck(!b.view().holding&&s.object_seen[target-1]&&s.object[target-1].x==expected.x&&s.object[target-1].y==expected.y,"named work not delivered");
  ck(o.mind.skill_bytes()==skill&&o.mind.hand_bytes()==hand&&o.mind.place_bytes()==place,"new work mutated acquisition evidence");
  auto after=image(o);if(grant){ck(!o.mind.begin_named(o.body,target,symbol)&&!o.body.next_window().has_value()&&same(after,image(o)),"duplicate completed work/idle wake");
   l.row("control",",\"name\":\"NO_REPEATED_WORK_OR_WAKE\",\"owner\":",i,",\"arm\":",a,",\"pass\":true");}
  l.row("named_end",label(i,a),",\"granted\":",bit(grant),",\"success\":",bit(success),",\"reason\":\"",grant?o.mind.named_reason():"INELIGIBLE","\",\"target\":",target,",\"symbol\":",symbol,",\"expected\":",xy(expected),",\"skill_pin\":",gnle7::checksum(skill),",\"state\":",state(b),",\"scene\":",seen(b));save(l,i,4,a,o);
 }
}
}
int main(int argc,char**argv){using namespace eval21;try{
 ck(argc>=3,"p1 PUBLIC RANKS RAW | p2 NAMES RAW | p3 RAW");std::string p=argv[1];ck((p=="p1"&&argc==5)||(p=="p2"&&argc==4)||(p=="p3"&&argc==3),"phase args");
 int ph=p[1]-'0';Log l(argv[argc-1],ph);if(ph==1)phase1(l,argv[2],argv[3]);else if(ph==2)phase2(l,argv[2]);else phase3(l);l.close();return 0;
 }catch(const std::exception&e){std::cerr<<"GNLE21 STOP: "<<e.what()<<"\n";return 1;}}
