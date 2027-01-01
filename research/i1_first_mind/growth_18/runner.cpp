// GNLE16 trusted recorder. Physical authority never reaches a policy; six actual paid branches.
#include "activity.hpp"
#include "../growth_13/eval_io.hpp"
#include "../growth_14/reach.hpp"
#include <iostream>
namespace eval16 {
using namespace gnle15;
using gnle16::Skill; using gnle16::FinalGoal;
using eval11::ck;using eval11::Bytes;using U=std::uint64_t;namespace fs=std::filesystem;
using Act=gnle::Action;
U wid(int id){return 180000u+U(id);}
const char* tf(bool x){return x?"true":"false";}
std::string pts(const std::vector<Point>&p){std::ostringstream o;o<<"[";for(std::size_t i=0;i<p.size();++i){if(i)o<<",";o<<eval11::xy(p[i]);}return o.str()+"]";}
std::string loc(std::optional<Point>p){return p?eval11::xy(*p):"null";}
std::string grid(const gnle::State&s){std::string g;for(auto&c:s.layout.cells)g+=c.wall?'#':char('0'+c.station);return g;}
std::string state(const Carry&c){auto s=c.audit_state();auto p=eval12::positions(s);std::ostringstream o;o<<"{\"steps\":"<<s.steps<<",\"charge\":"<<c.cost()<<",\"pos\":"<<eval11::xy(s.pos)<<",\"dir\":"<<s.dir<<",\"hand\":"<<s.holding<<",\"terminal\":"<<tf(s.terminal)<<",\"objects\":["<<p[0]<<","<<p[1]<<"]}";return o.str();}
std::string guess(const Guess&v){return "["+std::to_string(v.code)+","+std::to_string(v.preferred)+"]";}
std::string pred(const Prediction&v){std::ostringstream o;o<<"["<<tf(v.known)<<","<<tf(v.conflicting)<<","<<v.hand<<","<<v.front<<","<<v.cost<<","<<v.support<<"]";return o.str();}
struct Log:eval11::Log {
 using eval11::Log::Log;int previous=0;
 void check(){ck(actions>=0&&previous>=0&&actions+previous<=18432,"aggregate actual action cap");ck(std::chrono::duration_cast<std::chrono::seconds>(eval11::Clock::now()-start).count()<=360,"wall deadline");}
 template<class...A>void row(const char*kind,A&&...x){std::ostringstream o;o<<"{\"type\":\""<<kind<<"\",\"phase\":"<<phase<<",\"seq\":"<<++count<<",\"pid\":"<<::getpid();(o<<...<<x);o<<"}\n";auto s=o.str();
  ck(bytes+s.size()<=(phase==1?18u:44u)*1024*1024,"per-phase raw budget");bytes+=s.size();f<<s;f.flush();ck(bool(f),"receipt not archived");}
 void close(){check();row("end",",\"actions\":",actions,",\"charge\":",cost,",\"wait_ns\":0,\"own_max\":",own_max);
  eval11::publish(dir/("p"+std::to_string(phase)+".done"),std::to_string(::getpid())+"\t"+std::to_string(actions)+"\t"+std::to_string(cost)+"\t0");}
};
struct Case {int id,ref,swap,probe;U seed;Task task;};
std::vector<Case> cases(const std::string&txt){std::istringstream in(txt);std::string line;std::vector<Case>z;std::set<U> seeds;int n1=0;std::array<int,3> ng{};
 while(std::getline(in,line)){auto f=eval11::split(line);ck(f.size()==12&&z.size()<24,"cohort columns");std::array<U,12>v{};for(int k=0;k<12;++k)v[k]=eval11::number(f[k]);
 ck(v[0]==1+z.size()&&seeds.insert(v[1]).second&&v[2]>=1&&v[2]<=2&&v[3]<=1&&v[4]>=1&&v[4]<=2,"cohort identity");
 Task t{};t.first=int(v[4]);t.site={v[5],v[6]};for(int j=0;j<4;++j){ck(v[7+j]==3||v[7+j]==4,"cold order");t.cold[j]=int(v[7+j]);}
 ck(v[11]>=1&&v[11]<=3,"probe kind");++ng[v[11]-1];z.push_back({int(v[0]),int(v[2]),int(v[3]),int(v[11]),v[1],t});n1+=t.first==1;}
 ck(z.size()==24&&n1==12&&ng==std::array<int,3>{{8,8,8}},"prospective balance");return z;}
constexpr std::size_t SaveCap=16384;
void pub(const fs::path&p,const Bytes&b){ck(!b.empty()&&b.size()<=SaveCap,"save cap");eval11::publish(p,b.data(),b.size(),SaveCap);}
fs::path snap(const Log&l,const char*tag,int id){return l.dir/(std::string(tag)+"-"+std::to_string(id)+".bin");}
int realindex(const gnle::State&s,Point birth_relative){int x=s.layout.start.x+birth_relative.x,y=s.layout.start.y+birth_relative.y;ck(x>=0&&y>=0&&x<s.layout.n&&y<s.layout.n,"relative target out of board");return y*s.layout.n+x;}
struct Recorder {
 Log&l;int id,arm;const Learner&m;const Skill&sk;std::array<int,2> negative{};std::optional<Point> site{};int grants=0;
 std::string label()const{return ",\"owner\":"+std::to_string(id)+",\"arm\":"+std::to_string(arm);}
 gnle16::Signals hooks(){gnle16::Signals all;auto&h=all.guided;h.native.on_before=[this](const Carry&c,Act a){l.check();ck(l.actions+l.previous<18432&&c.step()<128,"stop BEFORE exceeding native budget");
  ck(int(a)>=0&&int(a)<=4,"only Carry actions");
  l.row("before",label(),",\"action\":",int(a),",\"world\":",c.world(),",\"step\":",c.step(),",\"charge\":",c.cost(),",\"body\":",eval11::xy(c.scene().body),",\"view\":",eval11::obs(c.view()));};
 h.native.on_commit=[this](const Carry&c,const gnle8::PublicCommit&p){auto n=c.native_commit_for_recorder();l.row("commit",label(),",\"step\":",p.step,",\"action\":",int(p.action),",\"public\":",p.observation,",\"native_base\":",n.base.observation,",\"native_terrain\":",n.observation);};
 h.native.on_paid=[this](const Carry&c,const gnle11::Paid&r,Point f){++l.actions;l.cost+=r.cost;
  auto own=c.own_bytes()+16384+sizeof(Learner)+sk.private_bytes();ck(sk.private_bytes()<=2048&&sk.nodes()<=8&&own<=65536,"owner budget");l.own_max=std::max(l.own_max,own);
  l.row("receipt",label(),",\"step\":",r.commit.step,",\"action\":",int(r.commit.action),",\"front\":",eval11::xy(f),",\"move\":",tf(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"halt\":",tf(r.halted),",\"charge\":",r.cost,",\"total\":",r.total,",\"view\":",eval11::obs(r.next));};
 h.native.on_goal=[this](const Carry&c){ck(arm==-1&&++grants==1,"external goal issued more than once");l.row("grant",label(),",\"step\":",c.step(),",\"scene\":",eval11::scene(c.scene()));};
 h.native.on_sites=[this](int ord,int token,U draw,const std::vector<Point>&pool,std::optional<Point>dest){site=dest;l.row("sites",label(),",\"ordinal\":",ord,",\"id\":",token,",\"draw\":",draw,",\"pool\":",pts(pool),",\"chosen\":",loc(dest));};
 h.native.on_decision=[this](int token,std::optional<Point>p,const char*k){l.row("navigation",label(),",\"id\":",token,",\"site\":",loc(p),",\"status\":\"",k,"\"");};
 h.on_demand=[this](const Carry&c,const Demand&d,const Choices&v){auto own=capture(c.view(),c.scene().body);
  l.row("demand",label(),",\"ordinal\":",d.ordinal,",\"kind\":",int(d.goal.kind),",\"token\":",d.goal.token,",\"front\":",eval11::xy(d.front),",\"step\":",c.step(),",\"cold\":",d.cold,",\"choices\":[",guess(v.b0),",",guess(v.b1),",",guess(v.b2),",",guess(v.b2a),",",guess(v.b34),",",guess(v.b5),"],\"pred3\":",pred(m.predict(own,3)),",\"pred4\":",pred(m.predict(own,4)),",\"records\":",m.count(),",\"frozen\":",tf(m.frozen()),",\"view\":",eval11::obs(c.view()));};
 h.on_hand_before=[this](const Carry&c,const Demand&d,int attempt,int code){l.row("hand_before",label(),",\"ordinal\":",d.ordinal,",\"kind\":",int(d.goal.kind),",\"token\":",d.goal.token,",\"attempt\":",attempt,",\"code\":",code,",\"step\":",c.step());};
 h.on_hand_after=[this](const Carry&c,const Demand&d,int attempt,int code,int cost,bool met,bool no_effect){if(no_effect)++negative.at(code-3);
  l.row("hand_after",label(),",\"ordinal\":",d.ordinal,",\"kind\":",int(d.goal.kind),",\"token\":",d.goal.token,",\"attempt\":",attempt,",\"code\":",code,",\"endstep\":",c.step(),",\"cost\":",cost,",\"met\":",tf(met),",\"no_effect\":",tf(no_effect));};
 all.on_request=[this](const Carry&c,int a,const FinalGoal&g,const gnle16::Own& own,const gnle16::Request&q,unsigned cursor){
  ck(arm==a&&arm>=0,"foreign policy event");
  l.row("request",label(),",\"step\":",c.step(),",\"goal\":[",g.token,",",eval11::xy(g.dest),"],\"cursor\":",cursor,",\"op\":",int(q.op),",\"point\":",eval11::xy(q.point),",\"code\":",q.code,",\"node\":",q.node,",\"own_items\":[",loc(own.item[0]),",",loc(own.item[1]),"],\"held_origin\":",loc(own.held_origin),",\"at_dest\":",own.at_dest?std::to_string(*own.at_dest):"null",",\"view\":",eval11::obs(c.view()));};
 return all;}
};
using Four=std::array<Bytes,4>;
Four capture4(const Carry&c,const Learner&m,const Skill&s){ck(!c.pending(),"cannot capture a pending action");return {{c.world_bytes(),c.actor_bytes(),m.save(),s.save()}};}
std::size_t total(const Four& v){std::size_t n=0;for(const auto&b:v){ck(!b.empty(),"empty native component");n+=b.size();}ck(n<=SaveCap&&v[3].size()<=2048,"owner checkpoint cap");return n;}
const std::array<const char*,4> tags{{"world","body","model","skill"}};
void store4(const Log& l,int id,const Four&v){(void)total(v);for(int j=0;j<4;++j)pub(snap(l,tags[j],id),v[j]);}
Four load4(const Log&l,int id){Four v;for(int j=0;j<4;++j)v[j]=eval11::read_bytes(snap(l,tags[j],id),SaveCap);(void)total(v);return v;}
std::string fprint(const Four&v){std::ostringstream s;s<<"[";for(int i=0;i<4;++i){if(i)s<<",";s<<gnle7::checksum(v[i]);}return s.str()+"]";}
std::string bytesizes(const Four&v){std::ostringstream s;s<<"[";for(int i=0;i<4;++i){if(i)s<<",";s<<v[i].size();}return s.str()+"]";}
bool at(const Point&a,const Point&b){return a.x==b.x&&a.y==b.y;}
struct Life{Carry c;Learner m;Skill sk;};
Life reopen(const Four&v,const Case&z){auto c=Carry::restore(v[0],v[1],z.id,wid(z.id));auto m=Learner::restore(v[2],z.id,wid(z.id));auto sk=Skill::restore(v[3],z.id,wid(z.id));
 ck(m.frozen()&&capture4(c,m,sk)==v,"owner/model/world/skill fresh reopen differs");return {std::move(c),std::move(m),std::move(sk)};}
void phase1(Log&l,const fs::path&maps){
 auto txt=eval11::textfile(maps);auto zz=cases(txt);eval11::publish(l.dir/"maps.tsv",txt);std::ostringstream tickets;
 for(const auto&z:zz){auto c=Carry::birth(z.seed,z.ref,bool(z.swap),gnle3::law((z.id-1)%4),z.id,wid(z.id));Learner m(z.id,wid(z.id));Skill sk(z.id,wid(z.id));const auto&t=z.task;
  auto b=c.audit_state();auto original=eval12::positions(b);ck(!sk.frozen()&&!sk.nodes()&&!m.count()&&!m.frozen(),"not genuinely blank");
  l.row("birth",",\"owner\":",z.id,",\"world\":",wid(z.id),",\"seed\":",z.seed,",\"ref\":",z.ref,",\"swap\":",z.swap,",\"first\":",t.first,",\"probe\":",z.probe,",\"selectors\":[",t.site[0],",",t.site[1],"],\"cold\":[",t.cold[0],",",t.cold[1],",",t.cold[2],",",t.cold[3],"],\"size\":",b.layout.n,",\"walls_stations\":\"",grid(b),"\",\"start\":",eval11::xy(b.layout.start),",\"state\":",state(c),",\"actor\":",eval11::obs(c.view()),",\"records\":",m.count(),",\"nodes\":",sk.nodes());
  Recorder rec{l,z.id,-1,m,sk};auto r=gnle16::prefix(c,m,sk,t,rec.hooks());auto end=c.audit_state();auto now=eval12::positions(end);int ix=t.first-1;
  bool full=r.picked&&rec.site&&!end.holding&&now[ix]!=original[ix]&&now[ix]==realindex(end,*rec.site)&&now[1-ix]==original[1-ix];
  ck(full==r.placed&&r.placed==m.frozen()&&r.no_effects==rec.negative[0]+rec.negative[1],"prefix completion vs authority");
  auto v=capture4(c,m,sk);store4(l,z.id,v);
  l.row("cut",rec.label(),",\"status\":\"",r.status,"\",\"issued\":",tf(r.issued),",\"picked\":",tf(r.picked),",\"placed\":",tf(full),",\"chosen\":",loc(rec.site),",\"attempts\":",r.attempts,",\"no_effects\":",r.no_effects,",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"records\":",m.count(),",\"skill_frozen\":",tf(sk.frozen()),",\"nodes\":",sk.nodes(),",\"bytes\":",bytesizes(v),",\"pins\":",fprint(v));
  tickets<<z.id<<'\t'<<int(full)<<'\n';
 }eval11::publish(l.dir/"prefix.tsv",tickets.str());l.row("all_prefixes_sealed",",\"owners\":24");
}
struct Entry{Case z;Life life;gnle16::Prep prep;Four cut;};
void phase2(Log&l){
 l.prev(1);l.previous=int(eval11::number(eval11::split(eval11::textfile(l.dir/"p1.done",256)).at(1)));ck(l.previous<=24*128,"previous cap");
 auto zz=cases(eval11::textfile(l.dir/"maps.tsv"));std::istringstream in(eval11::textfile(l.dir/"prefix.tsv"));std::string line;int restored=0;
 std::array<int,3> ng{};std::vector<Entry> eligible;eligible.reserve(24);
 for(const auto&z:zz){ck(bool(std::getline(in,line)),"prefix ticket missing");auto f=eval11::split(line);ck(f.size()==2&&eval11::number(f[0])==U(z.id)&&eval11::number(f[1])<=1,"bad prefix ticket");
  if(f[1]!="1"){l.row("eligibility",",\"owner\":",z.id,",\"arm\":-2,\"probe\":",z.probe,",\"eligible\":false,\"reason\":\"FIRST_NOT_COMPLETE\"");continue;}
  auto saved=load4(l,z.id);auto life=reopen(saved,z);auto&c=life.c;auto&m=life.m;auto&sk=life.sk;++restored;
  l.row("reopen",",\"owner\":",z.id,",\"arm\":-2,\"probe\":",z.probe,",\"world\":",c.world(),",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"view\":",eval11::obs(c.view()),",\"nodes\":",sk.nodes(),",\"pins\":",fprint(saved),",\"bytes\":",bytesizes(saved));
  Recorder rec{l,z.id,-2,m,sk};auto prep=gnle16::prepare(c,z.task.first,z.probe,z.task.site[1],m,rec.hooks());auto cut=capture4(c,m,sk);
  ck(cut[2]==saved[2]&&cut[3]==saved[3],"second preparation leaked into first evidence");
  if(prep.eligible){ck(prep.goal.token==3-z.task.first&&!c.pending(),"invalid enrolled token");auto st=c.audit_state();auto obj=eval12::positions(st);int idx=prep.goal.token-1,dest=realindex(st,prep.goal.dest),source=realindex(st,prep.source);ck(!st.layout.cells.at(dest).wall&&!st.layout.cells.at(dest).station,"illegal target");auto held=c.held_origin();
   bool legal=z.probe==3?(!st.holding&&at(prep.source,prep.goal.dest)&&obj[idx]==dest):
        (dest!=source&&!st.layout.cells[dest].object&&(z.probe==1?(!st.holding&&obj[idx]==source):(st.holding==idx+1&&obj[idx]<0&&held&&at(*held,prep.source))));
   ck(legal,"fabricated preparation");++ng.at(z.probe-1);
  }
  l.row("eligibility",rec.label(),",\"probe\":",z.probe,",\"eligible\":",tf(prep.eligible),",\"reason\":\"",prep.status,"\",\"token\":",prep.goal.token,",\"target\":",eval11::xy(prep.goal.dest),",\"source\":",eval11::xy(prep.source),",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"view\":",eval11::obs(c.view()),",\"pins\":",fprint(cut),",\"bytes\":",bytesizes(cut));
  if(prep.eligible)eligible.push_back({z,std::move(life),prep,std::move(cut)});
 }
 ck(!std::getline(in,line),"extra ticket");bool A=restored>=18&&*std::min_element(ng.begin(),ng.end())>=6;
 l.row("gateA",",\"restored\":",restored,",\"by_probe\":[",ng[0],",",ng[1],",",ng[2],"],\"pass\":",tf(A));if(!A)return;
 for(const auto&e:eligible)for(int arm=0;arm<6;++arm){Life life=e.life;auto&c=life.c;auto&m=life.m;auto&sk=life.sk;
  ck(capture4(c,m,sk)==e.cut,"comparator did not start exact live cut");int start=c.step(),fee=c.cost();const auto&g=e.prep.goal;auto st0=c.audit_state();auto orig=eval12::positions(st0);
  l.row("branch_start",",\"owner\":",e.z.id,",\"arm\":",arm,",\"probe\":",e.z.probe,",\"goal\":[",g.token,",",eval11::xy(g.dest),"],\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"view\":",eval11::obs(c.view()),",\"pins\":",fprint(e.cut),",\"nodes\":",sk.nodes(),",\"permission_bytes\":",sk.permission_bytes(static_cast<gnle16::Arm>(arm)),",\"skill_private_bytes\":",sk.private_bytes(),",\"common_own_bytes\":",c.own_bytes()+16384+sizeof(Learner)+sk.private_bytes());
  Recorder rec{l,e.z.id,arm,m,sk};auto out=gnle16::run_arm(c,g,sk,m,arm,rec.hooks());ck(m.save()==e.cut[2]&&sk.save()==e.cut[3]&&rec.grants==0,"test evidence written/foreign directive");
  auto st=c.audit_state();auto endp=eval12::positions(st);int k=g.token-1;bool physical=!st.holding&&endp[k]==realindex(st,g.dest);bool other_unchanged=endp[1-k]==orig[1-k];
  l.row("suffix",rec.label(),",\"probe\":",e.z.probe,",\"status\":\"",out.status,"\",\"claim\":",tf(out.claim),",\"controller_physical\":",tf(out.physical),",\"authority\":",tf(physical),",\"other_unchanged\":",tf(other_unchanged),",\"steps\":",c.step()-start,",\"cost\":",c.cost()-fee,",\"hands\":",out.hands,",\"faces\":",out.faces,",\"no_effects\":",out.no_effects,",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"model_unchanged\":true");
 }
}
}
int main(int n,char**v){try{if(n==4&&std::string(v[1])=="p1"){eval16::Log l(v[3],1);eval16::phase1(l,v[2]);l.close();return 0;}
 if(n==3&&std::string(v[1])=="p2"){eval16::Log l(v[2],2);eval16::phase2(l);l.close();return 0;}
 throw std::invalid_argument("p1 MAPS.tsv RAW/native or p2 RAW/native");
}catch(const std::exception&e){std::cerr<<"GNLE16_STOP: "<<e.what()<<'\n';return 1;}}
