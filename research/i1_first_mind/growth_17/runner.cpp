// GNLE15 trusted orchestration only. No native world law or goal-success label enters Learner.
#include "activity.hpp"
#include "../growth_13/eval_io.hpp"
#include "../growth_14/reach.hpp"
#include <iostream>
namespace eval15 {
using namespace gnle15;
using eval11::ck;using eval11::Bytes;using U=std::uint64_t;namespace fs=std::filesystem;
using Act=gnle::Action;
U wid(int id){return 170000u+U(id);}
const char* tf(bool x){return x?"true":"false";}
std::string pts(const std::vector<Point>&p){std::ostringstream o;o<<"[";for(std::size_t i=0;i<p.size();++i){if(i)o<<",";o<<eval11::xy(p[i]);}return o.str()+"]";}
std::string loc(std::optional<Point>p){return p?eval11::xy(*p):"null";}
std::string grid(const gnle::State&s){std::string g;for(auto&c:s.layout.cells)g+=c.wall?'#':char('0'+c.station);return g;}
std::string state(const Carry&c){auto s=c.audit_state();auto p=eval12::positions(s);std::ostringstream o;o<<"{\"steps\":"<<s.steps<<",\"charge\":"<<c.cost()<<",\"pos\":"<<eval11::xy(s.pos)<<",\"dir\":"<<s.dir<<",\"hand\":"<<s.holding<<",\"terminal\":"<<tf(s.terminal)<<",\"objects\":["<<p[0]<<","<<p[1]<<"]}";return o.str();}
std::string guess(const Guess&v){return "["+std::to_string(v.code)+","+std::to_string(v.preferred)+"]";}
std::string pred(const Prediction&v){std::ostringstream o;o<<"["<<tf(v.known)<<","<<tf(v.conflicting)<<","<<v.hand<<","<<v.front<<","<<v.cost<<","<<v.support<<"]";return o.str();}
struct Log:eval11::Log {
 using eval11::Log::Log;int previous=0;
 void check(){ck(actions>=0&&previous>=0&&actions+previous<=16384,"aggregate actual action cap");ck(std::chrono::duration_cast<std::chrono::seconds>(eval11::Clock::now()-start).count()<=360,"wall deadline");}
 template<class...A>void row(const char*kind,A&&...x){std::ostringstream o;o<<"{\"type\":\""<<kind<<"\",\"phase\":"<<phase<<",\"seq\":"<<++count<<",\"pid\":"<<::getpid();(o<<...<<x);o<<"}\n";auto s=o.str();
  ck(bytes+s.size()<=(phase==1?20u:40u)*1024*1024,"per-phase raw budget");bytes+=s.size();f<<s;f.flush();ck(bool(f),"receipt not archived");}
 void close(){check();row("end",",\"actions\":",actions,",\"charge\":",cost,",\"wait_ns\":0,\"own_max\":",own_max);
  eval11::publish(dir/("p"+std::to_string(phase)+".done"),std::to_string(::getpid())+"\t"+std::to_string(actions)+"\t"+std::to_string(cost)+"\t0");}
};
struct Case {int id,ref,swap;U seed;Task task;};
std::vector<Case> cases(const std::string&txt){std::istringstream in(txt);std::string line;std::vector<Case>z;std::set<U> seeds;int n1=0;
 while(std::getline(in,line)){auto f=eval11::split(line);ck(f.size()==11&&z.size()<24,"cohort columns");std::array<U,11>v{};for(int k=0;k<11;++k)v[k]=eval11::number(f[k]);
 ck(v[0]==1+z.size()&&seeds.insert(v[1]).second&&v[2]>=1&&v[2]<=2&&v[3]<=1&&v[4]>=1&&v[4]<=2,"cohort identity");
 Task t{};t.first=int(v[4]);t.site={v[5],v[6]};for(int j=0;j<4;++j){ck(v[7+j]==3||v[7+j]==4,"cold order");t.cold[j]=int(v[7+j]);}
 z.push_back({int(v[0]),int(v[2]),int(v[3]),v[1],t});n1+=t.first==1;}
 ck(z.size()==24&&n1==12,"prospective balance");return z;}
bool same(const Task&a,const Task&b){return a.first==b.first&&a.site==b.site&&a.cold==b.cold;}
constexpr std::size_t SaveCap=16384;
void pub(const fs::path&p,const Bytes&b){ck(!b.empty()&&b.size()<=SaveCap,"save cap");eval11::publish(p,b.data(),b.size(),SaveCap);}
fs::path snap(const Log&l,const char*tag,int id){return l.dir/(std::string(tag)+"-"+std::to_string(id)+".bin");}
Bytes pack(const Carry&c,const Learner&m,const Task&t){ck(m.frozen()&&!c.pending(),"unsettled save");gnle7::Writer w;w.u32(0x35314e47);w.u32(1);w.u64(c.owner());w.u64(c.world());w.i32(t.first);for(auto i:t.site)w.u64(i);for(auto k:t.cold)w.i32(k);
 for(auto v:{c.world_bytes(),c.actor_bytes(),m.save()}){w.u32(std::uint32_t(v.size()));w.blob(v);}
 auto h=gnle7::checksum(w.bytes);w.u64(h);ck(w.bytes.size()<=SaveCap,"joint save limit");return w.bytes;}
struct Life {Carry c;Learner m;Task t;};
Life open(const Bytes&b,const Case&z){ck(b.size()<=SaveCap&&b.size()>64,"joint size");gnle7::Reader r(b);ck(r.u32()==0x35314e47&&r.u32()==1&&r.u64()==U(z.id)&&r.u64()==wid(z.id),"owner/world binding");
 Task t{};t.first=r.i32();for(auto& i:t.site)i=r.u64();for(auto& k:t.cold)k=r.i32();ck(same(t,z.task),"external task changed");
 auto world=r.blob(r.u32());auto actor=r.blob(r.u32());auto mem=r.blob(r.u32());auto h=r.u64();r.end();ck(gnle7::checksum(Bytes(b.begin(),b.end()-8))==h,"wire checksum");
 auto c=Carry::restore(world,actor,z.id,wid(z.id));auto m=Learner::restore(mem,z.id,wid(z.id));
 ck(m.frozen()&&pack(c,m,t)==b,"restore not byte-exact");return {std::move(c),std::move(m),t};}
int realindex(const gnle::State&s,Point birth_relative){int x=s.layout.start.x+birth_relative.x,y=s.layout.start.y+birth_relative.y;ck(x>=0&&y>=0&&x<s.layout.n&&y<s.layout.n,"relative target out of board");return y*s.layout.n+x;}
struct Recorder {
 Log&l;int id,arm;const Learner&m;std::array<int,2> negative{};std::optional<Point> site{};int grants=0;
 std::string label()const{return ",\"owner\":"+std::to_string(id)+",\"arm\":"+std::to_string(arm);}
 Signals hooks(){Signals h;h.native.on_before=[this](const Carry&c,Act a){l.check();ck(l.actions+l.previous<16384&&c.step()<128,"stop BEFORE exceeding native budget");
  if(arm==-2)ck(int(a)>=0&&int(a)<=2,"prequalification cannot submit hand actions");
  l.row("before",label(),",\"action\":",int(a),",\"world\":",c.world(),",\"step\":",c.step(),",\"charge\":",c.cost(),",\"body\":",eval11::xy(c.scene().body),",\"view\":",eval11::obs(c.view()));};
 h.native.on_commit=[this](const Carry&c,const gnle8::PublicCommit&p){auto n=c.native_commit_for_recorder();l.row("commit",label(),",\"step\":",p.step,",\"action\":",int(p.action),",\"public\":",p.observation,",\"native_base\":",n.base.observation,",\"native_terrain\":",n.observation);};
 h.native.on_paid=[this](const Carry&c,const gnle11::Paid&r,Point f){++l.actions;l.cost+=r.cost;
  auto own=c.own_bytes()+sizeof(Learner);ck(sizeof(Learner)<=2048&&own<=65536,"owner budget");l.own_max=std::max(l.own_max,own);
  l.row("receipt",label(),",\"step\":",r.commit.step,",\"action\":",int(r.commit.action),",\"front\":",eval11::xy(f),",\"move\":",tf(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"halt\":",tf(r.halted),",\"charge\":",r.cost,",\"total\":",r.total,",\"view\":",eval11::obs(r.next));};
 h.native.on_goal=[this](const Carry&c){ck(arm==-1&&++grants==1,"external goal issued more than once");l.row("grant",label(),",\"step\":",c.step(),",\"scene\":",eval11::scene(c.scene()));};
 h.native.on_sites=[this](int ord,int token,U draw,const std::vector<Point>&pool,std::optional<Point>dest){site=dest;l.row("sites",label(),",\"ordinal\":",ord,",\"id\":",token,",\"draw\":",draw,",\"pool\":",pts(pool),",\"chosen\":",loc(dest));};
 h.native.on_decision=[this](int token,std::optional<Point>p,const char*k){l.row("navigation",label(),",\"id\":",token,",\"site\":",loc(p),",\"status\":\"",k,"\"");};
 h.on_demand=[this](const Carry&c,const Demand&d,const Choices&v){auto own=capture(c.view(),c.scene().body);
  l.row("demand",label(),",\"ordinal\":",d.ordinal,",\"kind\":",int(d.goal.kind),",\"token\":",d.goal.token,",\"front\":",eval11::xy(d.front),",\"step\":",c.step(),",\"cold\":",d.cold,",\"choices\":[",guess(v.b0),",",guess(v.b1),",",guess(v.b2),",",guess(v.b2a),",",guess(v.b34),",",guess(v.b5),"],\"pred3\":",pred(m.predict(own,3)),",\"pred4\":",pred(m.predict(own,4)),",\"records\":",m.count(),",\"frozen\":",tf(m.frozen()),",\"view\":",eval11::obs(c.view()));};
 h.on_hand_before=[this](const Carry&c,const Demand&d,int attempt,int code){l.row("hand_before",label(),",\"ordinal\":",d.ordinal,",\"kind\":",int(d.goal.kind),",\"token\":",d.goal.token,",\"attempt\":",attempt,",\"code\":",code,",\"step\":",c.step());};
 h.on_hand_after=[this](const Carry&c,const Demand&d,int attempt,int code,int cost,bool met,bool no_effect){if(no_effect)++negative.at(code-3);
  l.row("hand_after",label(),",\"ordinal\":",d.ordinal,",\"kind\":",int(d.goal.kind),",\"token\":",d.goal.token,",\"attempt\":",attempt,",\"code\":",code,",\"endstep\":",c.step(),",\"cost\":",cost,",\"met\":",tf(met),",\"no_effect\":",tf(no_effect));};
 return h;}
};
void outcome(Log&l,const char*tag,int id,int arm,const Carry&c,const Learner&m,const Result&r,const Recorder&rec,std::size_t wire=0){
 l.row(tag,",\"owner\":",id,",\"arm\":",arm,",\"status\":\"",r.status,"\",\"issued\":",tf(r.issued),",\"entry\":",tf(r.entry),",\"first_pick\":",tf(r.first_pick),",\"first_place\":",tf(r.first_place),",\"picked\":",tf(r.picked),",\"placed\":",tf(r.placed),",\"attempts\":",r.attempts,",\"no_effects\":",r.no_effects,",\"negative\":[",rec.negative[0],",",rec.negative[1],"],\"chosen\":",loc(rec.site),",\"wire\":",wire,",\"model_bytes\":",sizeof(Learner),",\"records\":",m.count(),",\"frozen\":",tf(m.frozen()),",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()));}
void phase1(Log&l,const fs::path&maps){auto txt=eval11::textfile(maps);auto zs=cases(txt);eval11::publish(l.dir/"maps.tsv",txt);std::ostringstream descriptor;
 for(const auto&z:zs){auto c=Carry::birth(z.seed,z.ref,bool(z.swap),gnle3::law((z.id-1)%4),z.id,wid(z.id));Learner m(z.id,wid(z.id));ck(m.count()==0&&!m.frozen(),"not blank learner");auto before=c.audit_state();auto initial=eval12::positions(before);const auto&t=z.task;
  l.row("birth",",\"owner\":",z.id,",\"world\":",wid(z.id),",\"seed\":",z.seed,",\"ref\":",z.ref,",\"swap\":",z.swap,",\"first\":",t.first,",\"selectors\":[",t.site[0],",",t.site[1],"],\"cold\":[",t.cold[0],",",t.cold[1],",",t.cold[2],",",t.cold[3],"],\"size\":",before.layout.n,",\"walls_stations\":\"",grid(before),"\",\"start\":",eval11::xy(before.layout.start),",\"state\":",state(c),",\"actor\":",eval11::obs(c.view()),",\"records\":",m.count());
  Recorder rec{l,z.id,-1,m};auto out=prefix(c,m,t,rec.hooks());std::size_t n=0;
  ck(out.no_effects==rec.negative[0]+rec.negative[1]&&out.issued==bool(rec.grants)&&out.placed==m.frozen(),"incorrect prefix accounting");
  if(out.placed){auto st=c.audit_state();auto now=eval12::positions(st);int j=t.first-1;
   ck(rec.site&&out.picked&&!st.holding&&now[j]!=initial[j]&&now[j]==realindex(st,*rec.site)&&now[1-j]==initial[1-j],"false first relocation");
   auto b=pack(c,m,t);n=b.size();pub(snap(l,"prefix",z.id),b);
  }else{pub(snap(l,"partial-world",z.id),c.world_bytes());pub(snap(l,"partial-body",z.id),c.actor_bytes());pub(snap(l,"partial-model",z.id),m.save());}
  outcome(l,"cut",z.id,-1,c,m,out,rec,n);
  descriptor<<z.id<<'\t'<<int(out.placed)<<'\t'<<rec.negative[0]<<'\t'<<rec.negative[1]<<'\n';}
 eval11::publish(l.dir/"prefix.tsv",descriptor.str());l.row("all_prefixes_sealed",",\"owners\":24");}
struct Ticket{int id;bool ready;int n3,n4;};
std::vector<Ticket> read_tickets(Log&l){std::istringstream in(eval11::textfile(l.dir/"prefix.tsv"));std::string line;std::vector<Ticket>x;
 while(std::getline(in,line)){auto f=eval11::split(line);ck(f.size()==4&&x.size()<24,"prefix ticket fields");std::array<int,4>v{};for(int j=0;j<4;++j){auto n=eval11::number(f[j]);ck(n<=24,"ticket range");v[j]=int(n);}ck(v[0]==int(x.size()+1)&&v[1]<=1&&v[2]<=2&&v[3]<=2,"ticket source");x.push_back({v[0],bool(v[1]),v[2],v[3]});}
 ck(x.size()==24,"fixed 24 cases");return x;}
void phase2(Log&l){l.prev(1);auto prev=eval11::split(eval11::textfile(l.dir/"p1.done",256));l.previous=int(eval11::number(prev.at(1)));ck(l.previous<=24*128,"bad previous cost");
 auto zz=cases(eval11::textfile(l.dir/"maps.tsv"));auto ts=read_tickets(l);int moves=0,n3=0,n4=0,ids=0;std::vector<int> eligible;
 for(const auto&t:ts){n3+=t.n3;n4+=t.n4;const auto&z=zz.at(t.id-1);if(!t.ready){l.row("eligibility",",\"owner\":",t.id,",\"eligible\":false,\"reason\":\"FIRST_NOT_COMPLETE\"");continue;}++moves;
  auto raw=eval11::read_bytes(snap(l,"prefix",t.id),SaveCap);auto life=open(raw,z);auto&c=life.c;auto&m=life.m;auto frozen=m.save();auto start=c.step();
  l.row("reopen",",\"owner\":",t.id,",\"arm\":-2,\"world\":",c.world(),",\"wire\":",raw.size(),",\"records\":",m.count(),",\"frozen\":true,\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"same_wire\":true");
  Recorder rec{l,z.id,-2,m};bool yes=reach_verification_entry(c,life.t,rec.hooks());ck(m.save()==frozen,"entry navigation trained the model");
  if(yes){auto s=c.view();ck(!c.done()&&!c.pending()&&s.remaining>0&&!s.holding&&s.cells[17].wall==0&&s.cells[17].object==3-z.task.first,"unlawful eligible frontier");auto b=pack(c,m,life.t);pub(snap(l,"entry",t.id),b);eligible.push_back(t.id);ids|=1<<(3-z.task.first-1);}
  l.row("eligibility",",\"owner\":",t.id,",\"arm\":-2,\"eligible\":",tf(yes),",\"reason\":\"",yes?"LEGAL_SECOND_HAND_ENTRY":"SECOND_ENTRY_NOT_REACHED","\",\"native_navigation\":",c.step()-start,",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"view\":",eval11::obs(c.view()),",\"records\":",m.count());}
 bool gate=moves>=18&&eligible.size()>=16&&n3+n4>=8&&n3>=3&&n4>=3&&ids==3;
 l.row("gateA",",\"first_moves\":",moves,",\"eligible\":",eligible.size(),",\"negative3\":",n3,",\"negative4\":",n4,",\"both_held_ids\":",tf(ids==3),",\"pass\":",tf(gate));
 if(!gate)return;
 for(int id:eligible){const auto&z=zz.at(id-1);auto raw=eval11::read_bytes(snap(l,"entry",id),SaveCap);
  for(int arm=0;arm<6;++arm){auto life=open(raw,z);auto&c=life.c;auto&m=life.m;const auto memory=m.save();auto before=c.audit_state();auto original=eval12::positions(before);int start=c.step(),charge=c.cost();
   l.row("branch_start",",\"owner\":",id,",\"arm\":",arm,",\"world\":",c.world(),",\"wire\":",raw.size(),",\"model_wire\":",memory.size(),",\"perm_bytes\":",m.permission_bytes(arm),",\"model_bytes\":",m.private_bytes(),",\"common_own_bytes\":",c.own_bytes()+m.private_bytes(),",\"records\":",m.count(),",\"frozen\":true,\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"view\":",eval11::obs(c.view()));
   Recorder rec{l,id,arm,m};auto out=verify(c,m,life.t,Arm(arm),rec.hooks());ck(m.save()==memory&&out.entry&&rec.grants==0,"formal model mutation/regrant/loss of enrolled source");
   if(out.placed){auto s=c.audit_state();auto pos=eval12::positions(s);int j=2-z.task.first;ck(out.picked&&rec.site&&!s.holding&&original[j]!=pos[j]&&pos[j]==realindex(s,*rec.site)&&original[1-j]==pos[1-j],"false held-out completion");}
   ck(out.no_effects==rec.negative[0]+rec.negative[1]&&c.step()-start<=128&&c.step()<=128,"invalid suffix count");
   outcome(l,"suffix",id,arm,c,m,out,rec);l.row("cost",",\"owner\":",id,",\"arm\":",arm,",\"steps\":",c.step()-start,",\"cost\":",c.cost()-charge,",\"same_model\":true");}}
}
}
int main(int n,char**v){try{if(n==4&&std::string(v[1])=="p1"){eval15::Log l(v[3],1);eval15::phase1(l,v[2]);l.close();return 0;}
 if(n==3&&std::string(v[1])=="p2"){eval15::Log l(v[2],2);eval15::phase2(l);l.close();return 0;}
 throw std::invalid_argument("p1 MAPS.tsv RAW/native or p2 RAW/native");
}catch(const std::exception&e){std::cerr<<"GNLE15_STOP: "<<e.what()<<'\n';return 1;}}
