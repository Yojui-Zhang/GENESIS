// GNLE17 trusted activity recorder. Evaluator-only authority never reaches a teacher or a policy.
#include "life.hpp"
#include <tuple>
#include "../growth_13/eval_io.hpp"
#include "../growth_14/reach.hpp"
#include <iostream>
namespace eval17 {
using namespace gnle15;
using gnle16::Skill; using gnle16::FinalGoal;
using eval11::ck;using eval11::Bytes;using U=std::uint64_t;namespace fs=std::filesystem;
using Act=gnle::Action;
U wid(int id){return 190000u+U(id);}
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
  ck(bytes+s.size()<=(phase==3?39u:9u)*1024*1024,"per-phase raw budget");bytes+=s.size();f<<s;f.flush();ck(bool(f),"receipt not archived");}
 void close(){check();row("end",",\"actions\":",actions,",\"charge\":",cost,",\"wait_ns\":0,\"own_max\":",own_max);
  eval11::publish(dir/("p"+std::to_string(phase)+".done"),std::to_string(::getpid())+"\t"+std::to_string(actions)+"\t"+std::to_string(cost)+"\t0");}
};
struct Recorder {
 Log&l;int id,arm,label_index,expected_policy;const Learner&m;const Skill&sk;int grant_step=-1;std::array<int,2> negative{};std::optional<Point> site{};int grants=0;
 std::string label()const{return ",\"owner\":"+std::to_string(id)+",\"arm\":"+std::to_string(arm)+",\"label\":"+std::to_string(label_index);}
 gnle16::Signals hooks(){gnle16::Signals all;auto&h=all.guided;h.native.on_before=[this](const Carry&c,Act a){l.check();ck(l.actions+l.previous<16384&&c.step()<128,"stop BEFORE exceeding native budget");
  ck(int(a)>=0&&int(a)<=4,"only Carry actions");
  l.row("before",label(),",\"action\":",int(a),",\"world\":",c.world(),",\"step\":",c.step(),",\"charge\":",c.cost(),",\"body\":",eval11::xy(c.scene().body),",\"view\":",eval11::obs(c.view()));};
 h.native.on_commit=[this](const Carry&c,const gnle8::PublicCommit&p){auto n=c.native_commit_for_recorder();l.row("commit",label(),",\"step\":",p.step,",\"action\":",int(p.action),",\"public\":",p.observation,",\"native_base\":",n.base.observation,",\"native_terrain\":",n.observation);};
 h.native.on_paid=[this](const Carry&c,const gnle11::Paid&r,Point f){++l.actions;l.cost+=r.cost;
  auto own=c.own_bytes()+16384+sizeof(Learner)+sk.private_bytes()+gnle17::integration_bytes();ck(sk.private_bytes()<=2048&&sk.nodes()<=8&&own<=65536,"owner budget");l.own_max=std::max(l.own_max,own);
  l.row("receipt",label(),",\"step\":",r.commit.step,",\"action\":",int(r.commit.action),",\"front\":",eval11::xy(f),",\"move\":",tf(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"halt\":",tf(r.halted),",\"charge\":",r.cost,",\"total\":",r.total,",\"view\":",eval11::obs(r.next));};
 h.native.on_goal=[this](const Carry&c){ck(arm==-1&&++grants==1,"external goal issued more than once");grant_step=c.step();l.row("grant",label(),",\"step\":",c.step(),",\"scene\":",eval11::scene(c.scene()));};
 h.native.on_sites=[this](int ord,int token,U draw,const std::vector<Point>&pool,std::optional<Point>dest){site=dest;l.row("sites",label(),",\"ordinal\":",ord,",\"id\":",token,",\"draw\":",draw,",\"pool\":",pts(pool),",\"chosen\":",loc(dest));};
 h.native.on_decision=[this](int token,std::optional<Point>p,const char*k){l.row("navigation",label(),",\"id\":",token,",\"site\":",loc(p),",\"status\":\"",k,"\"");};
 h.on_demand=[this](const Carry&c,const Demand&d,const Choices&v){auto own=capture(c.view(),c.scene().body);
  l.row("demand",label(),",\"ordinal\":",d.ordinal,",\"kind\":",int(d.goal.kind),",\"token\":",d.goal.token,",\"front\":",eval11::xy(d.front),",\"step\":",c.step(),",\"cold\":",d.cold,",\"choices\":[",guess(v.b0),",",guess(v.b1),",",guess(v.b2),",",guess(v.b2a),",",guess(v.b34),",",guess(v.b5),"],\"pred3\":",pred(m.predict(own,3)),",\"pred4\":",pred(m.predict(own,4)),",\"records\":",m.count(),",\"frozen\":",tf(m.frozen()),",\"view\":",eval11::obs(c.view()));};
 h.on_hand_before=[this](const Carry&c,const Demand&d,int attempt,int code){l.row("hand_before",label(),",\"ordinal\":",d.ordinal,",\"kind\":",int(d.goal.kind),",\"token\":",d.goal.token,",\"attempt\":",attempt,",\"code\":",code,",\"step\":",c.step());};
 h.on_hand_after=[this](const Carry&c,const Demand&d,int attempt,int code,int cost,bool met,bool no_effect){if(no_effect)++negative.at(code-3);
  l.row("hand_after",label(),",\"ordinal\":",d.ordinal,",\"kind\":",int(d.goal.kind),",\"token\":",d.goal.token,",\"attempt\":",attempt,",\"code\":",code,",\"endstep\":",c.step(),",\"cost\":",cost,",\"met\":",tf(met),",\"no_effect\":",tf(no_effect));};
 all.on_request=[this](const Carry&c,int a,const FinalGoal&g,const gnle16::Own& own,const gnle16::Request&q,unsigned cursor){
  ck(expected_policy==a&&arm>=0,"foreign policy event");
  l.row("request",label(),",\"policy\":",a,",\"step\":",c.step(),",\"goal\":[",g.token,",",eval11::xy(g.dest),"],\"cursor\":",cursor,",\"op\":",int(q.op),",\"point\":",eval11::xy(q.point),",\"code\":",q.code,",\"node\":",q.node,",\"own_items\":[",loc(own.item[0]),",",loc(own.item[1]),"],\"held_origin\":",loc(own.held_origin),",\"at_dest\":",own.at_dest?std::to_string(*own.at_dest):"null",",\"view\":",eval11::obs(c.view()));};
 return all;}
};
using gnle17::Individual;using gnle17::Image;using gnle17::Places;using gnle17::Candidates;using gnle17::Symbol;using gnle17::SymbolWork;
bool at(Point a,Point b){return a.x==b.x&&a.y==b.y;}
int realindex(const gnle::State&s,Point p){int x=p.x+s.layout.start.x,y=p.y+s.layout.start.y;ck(x>=0&&y>=0&&x<s.layout.n&&y<s.layout.n,"relative target outside authority board");return y*s.layout.n+x;}
struct Case{int id,ref,swap;U seed;Task t;U a,b;std::array<Symbol,2> name;int ticket,formal;};
std::vector<Case> cases(const std::string& txt){
 std::istringstream in(txt);std::string line;std::vector<Case> zz;std::set<U> seeds,ranks,names;std::array<int,4> cross{};
 while(std::getline(in,line)){auto f=eval11::split(line);ck(f.size()==16&&zz.size()<16,"map row shape");std::array<U,16> a{};for(int i=0;i<16;++i)a[i]=eval11::number(f[i]);
 ck(a[0]==zz.size()+1&&seeds.insert(a[1]).second&&a[2]>=1&&a[2]<=2&&a[3]<=1&&a[4]>=1&&a[4]<=2&&a[14]<16&&ranks.insert(a[14]).second&&a[15]<=1,"bad prospective owner");
 Task t{};t.first=int(a[4]);t.site={a[5],0};for(int j=0;j<4;++j){ck(a[6+j]==3||a[6+j]==4,"invalid frozen cold code");t.cold[j]=int(a[6+j]);}
 for(int j:{12,13})ck(a[j]>0&&a[j]<=std::numeric_limits<Symbol>::max()&&names.insert(a[j]).second,"unknown/colliding name");
 ++cross[2*(t.first-1)+a[15]];
 zz.push_back({int(a[0]),int(a[2]),int(a[3]),a[1],t,a[10],a[11],{Symbol(a[12]),Symbol(a[13])},int(a[14])+1,int(a[15])});}
 ck(zz.size()==16&&cross==std::array<int,4>{{4,4,4,4}},"unbalanced corpus");return zz;
}
std::string sizes(const Image&i){std::ostringstream o;o<<"[";for(unsigned j=0;j<i.part.size();++j)o<<(j?",":"")<<i.part[j].size();return o.str()+"]";}
std::string pins(const Image&i){std::ostringstream o;o<<"[";for(unsigned j=0;j<i.part.size();++j)o<<(j?",":"")<<gnle7::checksum(i.part[j]);return o.str()+"]";}
fs::path named(const Log&l,int id,int phase){return l.dir/("cut"+std::to_string(phase)+"-"+std::to_string(id)+".bin");}
void pub(const fs::path&p,const Image&i){auto b=i.encode();eval11::publish(p,b.data(),b.size(),16384);}
Image get(const Log&l,const Case&z,int phase){return Image::decode(eval11::read_bytes(named(l,z.id,phase),16384),z.id,wid(z.id),phase);}
void restored(Log&l,const Case&z,const Individual& life,const Image&i,int cp){const auto&c=life.body;
 ck(gnle17::reserve_private(life)<=65536&&gnle17::integration_bytes()<=2048,"private cap");l.own_max=std::max(l.own_max,gnle17::reserve_private(life));
 l.row(cp==1?"reopen1":"reopen2",",\"owner\":",z.id,",\"world\":",c.world(),",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"view\":",eval11::obs(c.view()),",\"nodes\":",life.skill.nodes(),",\"names\":",life.places.count(),",\"bytes\":",sizes(i),",\"pins\":",pins(i));}
struct PairCut{std::vector<Point> pool;std::optional<Candidates> pair;};
PairCut lawful(Individual&p,const Case&z){
 auto pre=gnle17::snapshot(p,{});PairCut x;gnle16::Signals h;
 h.guided.native.on_sites=[&](int o,int id,U,const std::vector<Point>&v,std::optional<Point>){ck(o==2&&id==3-z.t.first,"wrong observed pool");x.pool=v;};
 auto prep=gnle16::prepare(p.body,z.t.first,1,z.a,p.hand,h);
 ck(gnle17::snapshot(p,{}).part==pre.part,"inspection mutated live cut");
 if(prep.eligible)x.pair=gnle17::select_places(x.pool,z.a,z.b,p.body.owner(),p.body.world());
 return x;
}
std::string pair_json(const std::optional<Candidates>& c){return c?pts({c->at[0],c->at[1]}):"null";}
// Trusted admission only: reject the whole pair if reality differs. No redrawing,
 // repaired coordinate, path, occupancy signal or count supplied to the actor/teacher.
bool admissible_authority(const Carry&c,const Candidates&x,int token){
 auto st=c.audit_state();auto object=eval12::positions(st);
 if(st.holding||at(x.at[0],x.at[1])||object[token-1]<0)return false;
 for(auto p:x.at){int xx=p.x+st.layout.start.x,yy=p.y+st.layout.start.y;
  if(xx<0||yy<0||xx>=st.layout.n||yy>=st.layout.n)return false;
  int i=yy*st.layout.n+xx;const auto& cell=st.layout.cells.at(i);
  if(i==object[token-1]||cell.wall||cell.station||cell.object||c.item_at(p)!=0)return false;
 }
 return true;
}
struct Ticket{Case z;Candidates candidates;};
std::string public_line(const Ticket&e){const auto&z=e.z;std::ostringstream o;o<<z.ticket<<'\t'<<z.name[0]<<'\t'<<z.name[1];
 for(Point p:e.candidates.at)o<<'\t'<<p.x<<'\t'<<p.y;return o.str()+"\n";}
std::array<int,17> roster(const Log& l){std::array<int,17> ok{};std::istringstream in(eval11::textfile(l.dir/"eligibility.tsv"));std::string line;
 for(int i=1;i<=16;++i){ck(bool(std::getline(in,line)),"missing eligibility");auto f=eval11::split(line);ck(f.size()==2&&eval11::number(f[0])==U(i)&&eval11::number(f[1])<2,"bad eligibility");ok[i]=int(eval11::number(f[1]));}
 ck(!std::getline(in,line),"excess eligibility");return ok;}
void phase1(Log&l,const fs::path&maps){
 auto txt=eval11::textfile(maps);auto zz=cases(txt);eval11::publish(l.dir/"maps.tsv",txt);std::vector<Ticket> tickets;std::ostringstream elig;
 for(auto&z:zz){
  Individual life{Carry::birth(z.seed,z.ref,bool(z.swap),gnle3::law((z.id-1)%4),z.id,wid(z.id)),Learner(z.id,wid(z.id)),Skill(z.id,wid(z.id)),Places(z.id,wid(z.id))};
  auto&c=life.body;auto&m=life.hand;auto&s=life.skill;auto b=c.audit_state();auto origin=eval12::positions(b);
  ck(!c.step()&&!c.cost()&&!m.frozen()&&!m.count()&&!s.frozen()&&!s.nodes()&&!life.places.count(),"nonblank birth");
  l.row("birth",",\"owner\":",z.id,",\"world\":",c.world(),",\"seed\":",z.seed,",\"ref\":",z.ref,",\"swap\":",z.swap,",\"first\":",z.t.first,",\"size\":",b.layout.n,",\"walls_stations\":\"",grid(b),"\",\"start\":",eval11::xy(b.layout.start),",\"state\":",state(c),",\"actor\":",eval11::obs(c.view()),",\"records\":0,\"nodes\":0,\"names\":0");
  Recorder rec{l,z.id,-1,-1,-1,m,s};auto r=gnle16::prefix(c,m,s,z.t,rec.hooks());auto st=c.audit_state();auto now=eval12::positions(st);int k=z.t.first-1;
  bool placed=r.picked&&rec.site&&!st.holding&&now[k]!=origin[k]&&now[k]==realindex(st,*rec.site)&&now[1-k]==origin[1-k];
  ck(placed==r.placed&&placed==m.frozen()&&r.no_effects==rec.negative[0]+rec.negative[1],"prefix vs authority");
  auto im=gnle17::snapshot(life,{});pub(named(l,z.id,1),im);auto pairs=placed&&s.frozen()&&s.nodes()?lawful(life,z):PairCut{};
  bool explored=rec.grant_step>0;bool legal=pairs.pair&&admissible_authority(c,*pairs.pair,3-z.t.first);bool eligible=explored&&placed&&legal;
  l.row("cut1",rec.label(),",\"world\":",c.world(),",\"executed\":",tf(r.issued),",\"explored\":",tf(explored),",\"grant_step\":",rec.grant_step,",\"placed\":",tf(placed),",\"eligible\":",tf(eligible),",\"authority_legal_pair\":",tf(legal),",\"chosen\":",loc(rec.site),",\"status\":\"",r.status,"\",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"records\":",m.count(),",\"nodes\":",s.nodes(),",\"bytes\":",sizes(im),",\"pins\":",pins(im),",\"pool\":",pts(pairs.pool),",\"pair\":",pair_json(pairs.pair),",\"ticket\":",z.ticket);
  elig<<z.id<<'\t'<<int(eligible)<<'\n';if(eligible)tickets.push_back({z,*pairs.pair});
 }
 std::sort(tickets.begin(),tickets.end(),[](const Ticket&a,const Ticket&b){return a.z.ticket<b.z.ticket;});
 std::ostringstream lines;for(auto&e:tickets)lines<<public_line(e);
 eval11::publish(l.dir/"eligibility.tsv",elig.str());eval11::publish(l.dir/"teacher.public.tsv",lines.str());
 l.row("public_sealed",",\"owners\":16,\"tickets\":",tickets.size());
}
struct Answer{int ticket;std::array<Symbol,2> names;std::array<int,2> index;};
std::vector<Answer> answers(const Log& l,const std::vector<Case>&zz,const std::array<int,17>&enroll){
 std::vector<const Case*> roster;for(auto&z:zz)if(enroll[z.id])roster.push_back(&z);
 std::sort(roster.begin(),roster.end(),[](const Case*a,const Case*b){return a->ticket<b->ticket;});
 std::istringstream in(eval11::textfile(l.dir/"teacher.reply.tsv",4096));std::vector<Answer> out;std::string line;int forward=0;
 while(std::getline(in,line)){ck(out.size()<roster.size(),"extra teacher record");auto f=eval11::split(line);ck(f.size()==5,"teacher format");auto&z=*roster[out.size()];
  U name0=eval11::number(f[1]),name1=eval11::number(f[3]),p0=eval11::number(f[2]),p1=eval11::number(f[4]);
  ck(eval11::number(f[0])==U(z.ticket)&&name0==z.name[0]&&name1==z.name[1]&&p0<2&&p1<2&&p0!=p1,"teacher record outside issued points or names");
  out.push_back({z.ticket,z.name,{int(p0),int(p1)}});forward+=!p0;}
 ck(out.size()==roster.size()&&std::abs(int(roster.size())-2*forward)<=1,"incomplete/unbalanced independent teacher batch: no retry");
 return out;
}
const Answer& for_owner(const std::vector<Answer>&ans,const Case&z){for(const auto&a:ans)if(a.ticket==z.ticket)return a;throw std::runtime_error("teacher declaration not retained");}
void predecessor(Log&l,int phase){l.prev(phase);auto f=eval11::split(eval11::textfile(l.dir/("p"+std::to_string(phase)+".done"),256));ck(f.size()==4,"bad predecessor");l.previous+=int(eval11::number(f[1]));ck(l.previous<=16384,"previous actions exceed cap");}
void phase2(Log&l){
 predecessor(l,1);auto zz=cases(eval11::textfile(l.dir/"maps.tsv"));auto ok=roster(l);auto ans=answers(l,zz,ok);std::vector<Ticket> ts;
 std::array<std::string,17> public_rows;std::istringstream public_in(eval11::textfile(l.dir/"teacher.public.tsv"));std::string pline;int last=0;
 while(std::getline(public_in,pline)){auto f=eval11::split(pline);ck(f.size()==7,"teacher public shape");auto n=eval11::number(f[0]);
  ck(n<=16&&n>U(last),"teacher public order/duplicate");last=int(n);public_rows.at(n)=pline+"\n";}
 for(const auto&z:zz){if(!ok[z.id])continue;auto im=get(l,z,1);auto p=gnle17::open(im);restored(l,z,p,im,1);auto pairs=lawful(p,z);ck(pairs.pair&&admissible_authority(p.body,*pairs.pair,3-z.t.first),"restored ground referents invalid");
  ts.push_back({z,*pairs.pair});ck(public_rows.at(z.ticket)==public_line(ts.back()),"issued public point differs BEFORE teaching");
  const auto&a=for_owner(ans,z);ck(!p.places.count(),"names prior to teaching");
  for(int j=0;j<2;++j){auto verdict=p.places.teach(z.id,wid(z.id),a.names[j],a.index[j],*pairs.pair,unsigned(j+1));ck(verdict==gnle17::PlaceStatus::Added,"invalid actual teacher declaration");
   l.row("teach",",\"owner\":",z.id,",\"ordinal\":",j+1,",\"symbol\":",a.names[j],",\"candidate\":",a.index[j],",\"point\":",eval11::xy(pairs.pair->at[a.index[j]]),",\"status\":",int(verdict),",\"step\":",p.body.step(),",\"cost\":",p.body.cost());}
  auto next=gnle17::snapshot(p,{2,{0,0,false},0});for(int i=0;i<4;++i)ck(im.part[i]==next.part[i],"teaching changed non-place state");
  ck(p.places.count()==2&&next.part[4]!=im.part[4],"teaching did not retain two names");pub(named(l,z.id,2),next);
  l.row("cut2",",\"owner\":",z.id,",\"state\":",state(p.body),",\"nodes\":",p.skill.nodes(),",\"names\":",p.places.count(),",\"bytes\":",sizes(next),",\"pins\":",pins(next),",\"skill_unchanged\":true,\"world_body_unchanged\":true");
 }
 std::sort(ts.begin(),ts.end(),[](const Ticket&a,const Ticket&b){return a.z.ticket<b.z.ticket;});std::string public_rebuilt;for(auto&t:ts)public_rebuilt+=public_line(t);
 ck(eval11::textfile(l.dir/"teacher.public.tsv")==public_rebuilt,"teacher ticket list does not match own restored perceptions");l.row("teaching_sealed",",\"restored\":",ts.size(),",\"declarations\":",2*ts.size());
}
bool own_met(const Carry&c,const FinalGoal&g){return !c.view().holding&&c.item_at(g.dest)==g.token;}
struct Entry{Case z;Image cut;Candidates pair;std::array<int,2> binding;int near=0;};
void controls(Log&l,const Case&z,Individual&p,const Image&cut,const Candidates&places,const Answer&a){
 using S=gnle17::PlaceStatus;auto&c=p.body;int token=3-z.t.first;auto first=SymbolWork{token,a.names[0],true};
 auto check=[&](const char*name,bool pass,int status,Symbol symbol,int submitted_index){
  bool same=gnle17::snapshot(p,cut.work).part==cut.part;
  l.row("control",",\"owner\":",z.id,",\"test\":\"",name,"\",\"pass\":",tf(pass&&same),",\"status\":",status,
   ",\"symbol\":",symbol,",\"submitted_index\":",submitted_index,",\"step\":",c.step(),",\"cost\":",c.cost(),",\"unchanged\":",tf(same));
  ck(pass&&same,"negative control failed");};
 Symbol unknown=1;while(unknown==a.names[0]||unknown==a.names[1])++unknown;
 check("UNKNOWN_SYMBOL",!gnle17::personal_goal(p.places,z.id,c.world(),{token,unknown,true}),-1,unknown,-1);
 check("FOREIGN_OWNER",!gnle17::personal_goal(p.places,U(z.id)+16,c.world(),first),-1,first.name,-1);
 check("FOREIGN_WORLD",!gnle17::personal_goal(p.places,z.id,c.world()+16,first),-1,first.name,-1);
 auto d=p.places.teach(z.id,c.world(),first.name,a.index[0],places,3);
 check("DUPLICATE",d==S::Duplicate,int(d),first.name,a.index[0]);auto f=p.places.teach(z.id,c.world(),first.name,1-a.index[0],places,3);
 check("CONFLICT",f==S::Conflict,int(f),first.name,1-a.index[0]);
 auto first_image=get(l,z,1);check("TEACH_SKILL",first_image.part[3]==cut.part[3]&&first_image.part[2]==cut.part[2],0,first.name,-1);
 auto g=gnle17::personal_goal(p.places,z.id,c.world(),first);
 check("READ_ONLY",g&&g->token==token&&at(g->dest,places.at[a.index[0]]),0,first.name,-1);
 check("PREMATURE",g&&!own_met(c,*g),0,first.name,-1);
}
void phase3(Log&l){
 predecessor(l,2);auto p1=eval11::split(eval11::textfile(l.dir/"p1.done",256));ck(p1.size()==4,"missing first phase");l.previous+=int(eval11::number(p1[1]));l.check();
 auto zz=cases(eval11::textfile(l.dir/"maps.tsv"));auto ok=roster(l);auto ans=answers(l,zz,ok);std::vector<Entry> entries;
 for(const auto&z:zz){if(!ok[z.id])continue;
  auto im=get(l,z,2);auto p=gnle17::open(im);auto&c=p.body;restored(l,z,p,im,2);
  ck(p.places.count()==2&&p.hand.frozen()&&p.skill.frozen()&&p.skill.nodes(),"missing retained capabilities");
  auto before=get(l,z,1);for(int j=0;j<4;++j)ck(before.part[j]==im.part[j],"same-world/own skill lost before P3");
  auto candidate=lawful(p,z).pair;ck(candidate&&admissible_authority(c,*candidate,3-z.t.first),"candidate sites invalid after second reopen");const auto&a=for_owner(ans,z);
  controls(l,z,p,im,*candidate,a);
  auto st=c.audit_state();auto cur=eval12::positions(st);int token=3-z.t.first;ck(!st.holding&&cur[token-1]>=0,"wrong common cut");
  auto sc=c.scene();ck(sc.object_seen[token-1]&&cur[token-1]==realindex(st,sc.object[token-1]),"second object's own initial location missing");
  auto dist=[&](Point x){return std::abs(x.x-sc.object[token-1].x)+std::abs(x.y-sc.object[token-1].y);};
  int nearest=dist(candidate->at[1])<dist(candidate->at[0])?1:0;
  for(int name=0;name<2;++name){Point goal=candidate->at[a.index[name]];int target=realindex(st,goal);
   ck(target!=cur[0]&&target!=cur[1]&&!st.layout.cells.at(target).wall&&!st.layout.cells.at(target).station,"illegal ground referent");
   auto expected=cur;expected[token-1]=target;
   const auto proof=eval12::prove(st,expected);
   l.row("witness",",\"owner\":",z.id,",\"label\":",name,",\"token\":",token,",\"dest\":",eval11::xy(goal),",\"authority_target\":",target,",\"code\":",proof.code,",\"visits\":",proof.visits,",\"path\":\"",proof.path,"\"");}
  entries.push_back({z,std::move(im),*candidate,a.index,nearest});
 }
 l.row("pre_outcome_seal",",\"enrolled\":",entries.size(),",\"witness_count\":",2*entries.size(),",\"all_requested_after_reopen\":true");
 if(entries.size()<12){l.row("gateA_stop",",\"eligible\":",entries.size(),",\"required\":12");return;}
 for(const auto&e:entries){const auto&z=e.z;
  // One prospectively formal request; all other executions are same-cut
  // counterfactuals. No branch output can influence selection of another.
  for(int j:{z.formal,1-z.formal})for(int arm:{0,1,2,3,5,6,7}){
   auto p=gnle17::open(e.cut);auto&c=p.body;auto&h=p.hand;auto&sk=p.skill;auto base=c.audit_state();auto origin=eval12::positions(base);
   int id=3-z.t.first;bool formal=j==z.formal;
   SymbolWork req{id,z.name[j],true};Point truth=e.pair.at[e.binding[j]];
   ck(p.body.step()>0&&!p.body.pending()&&!p.body.view().holding,"bad branch start");
   l.row("branch_start",",\"owner\":",z.id,",\"arm\":",arm,",\"label\":",j,",\"formal\":",tf(formal),",\"formal_life\":",tf(formal&&arm==3),",\"world\":",c.world(),",\"token\":",id,",\"symbol\":",req.name,
    ",\"authorized\":",tf(req.authorized),",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"view\":",eval11::obs(c.view()),",\"bytes\":",sizes(e.cut),",\"pins\":",pins(e.cut),",\"private_bytes\":",gnle17::reserve_private(p),",\"integration_bytes\":",gnle17::integration_bytes(),",\"blank_scratch_bytes\":",arm==1?sizeof(Skill):0);
   std::optional<FinalGoal> g;int exec=-1;
   if(arm==0){Places blank(c.owner(),c.world());g=gnle17::personal_goal(blank,c.owner(),c.world(),req);ck(!g,"blank place accidentally resolved");}
   else if(arm==1||arm==3){g=gnle17::personal_goal(p.places,c.owner(),c.world(),req);exec=arm==1?0:4;}
   else if(arm==2){g=p.places.latest(c.owner(),c.world(),req);exec=4;}
   else if(arm==5){g=FinalGoal{id,truth};exec=5;} // known coordinate, explicitly extra information
   else if(arm==6){g=FinalGoal{id,e.pair.at[j]};exec=4;} // fixed name/candidate order, not private lookup
   else if(arm==7){g=FinalGoal{id,e.pair.at[j?1-e.near:e.near]};exec=4;} // static source distance order
   std::optional<Point> dst;if(g)dst=g->dest;
   l.row("resolution",",\"owner\":",z.id,",\"arm\":",arm,",\"label\":",j,",\"token\":",id,",\"symbol\":",req.name,",\"resolved\":",loc(dst),",\"access\":",arm,",\"executor\":",g?exec:-1);
   int start=c.step(),charge=c.cost();gnle16::Outcome result{};result.status="UNKNOWN_SYMBOL";
   if(g&&arm==1){
    // A genuine removal: instantiate a blank skill (never give it the learned
    // hand association or learned graph). A terminal state is still observable.
    Skill blank(c.owner(),c.world());
    ck(gnle17::reserve_private(p)+sizeof(blank)<=65536&&gnle17::integration_bytes()+sizeof(blank)<=2048,"blank comparator scratch cap");
    l.own_max=std::max(l.own_max,gnle17::reserve_private(p)+sizeof(blank));gnle16::Own own{};auto s=c.scene();
    own.local=gnle15::capture(c.view(),s.body);for(int k=0;k<2;++k)if(s.object_seen[k])own.item[k]=s.object[k];
    own.held_origin=c.held_origin();own.at_dest=c.item_at(g->dest);
    auto q=blank.choose(gnle16::Arm::B34,own,*g,0);Recorder rec{l,z.id,arm,j,0,h,sk};rec.hooks().on_request(c,0,*g,own,q,0);
    ck(q.op==gnle16::Op::Unknown||q.op==gnle16::Op::Done,"blank skill invented action");
    result.claim=q.op==gnle16::Op::Done;result.physical=own_met(c,*g);result.status=result.claim?"DONE":"NO_SKILL";
   }else if(g){
    Recorder rec{l,z.id,arm,j,exec,h,sk};result=gnle16::run_arm(c,*g,sk,h,exec,rec.hooks());
   }
   auto st=c.audit_state();auto ends=eval12::positions(st);bool correct=!st.holding&&ends[id-1]==realindex(st,truth);
   bool other=origin[2-id]==ends[2-id];if(g)ck(result.physical==own_met(c,*g),"result does not match nominated coordinate");
   bool symbol_claim=result.claim&&(arm==1||arm==3||arm==5); // others nominate unverified coordinate, not certified name
   int disposition=symbol_claim?2:g?1:0;auto fin=gnle17::snapshot(p,{3,req,disposition});for(int k=2;k<5;++k)ck(fin.part[k]==e.cut.part[k],"suffix wrote prior capability");
   auto name="final-"+std::to_string(z.id)+"-"+std::to_string(j)+"-"+std::to_string(arm)+".bin";pub(l.dir/name,fin);
   l.row("suffix",",\"owner\":",z.id,",\"arm\":",arm,",\"label\":",j,",\"formal\":",tf(formal),",\"formal_life\":",tf(formal&&arm==3),",\"symbol\":",req.name,",\"truth\":",eval11::xy(truth),
      ",\"goal\":",loc(dst),",\"status\":\"",result.status,"\",\"claim\":",tf(result.claim),",\"symbol_claim\":",tf(symbol_claim),
      ",\"bogus_if_promoted\":",tf(result.claim&&!correct),",\"authority\":",tf(correct),",\"other_unchanged\":",tf(other),
      ",\"steps\":",c.step()-start,",\"cost\":",c.cost()-charge,",\"hands\":",result.hands,",\"faces\":",result.faces,",\"no_effects\":",result.no_effects,
      ",\"state\":",state(c),",\"scene\":",eval11::scene(c.scene()),",\"model_unchanged\":true,\"skill_unchanged\":true,\"places_unchanged\":true,\"final_bytes\":",fin.encode().size());
  }
 }
}
} // namespace eval17
int main(int n,char**v){try{
 if(n==4&&std::string(v[1])=="p1"){eval17::Log l(v[3],1);eval17::phase1(l,v[2]);l.close();return 0;}
 if(n==3&&std::string(v[1])=="p2"){eval17::Log l(v[2],2);eval17::phase2(l);l.close();return 0;}
 if(n==3&&std::string(v[1])=="p3"){eval17::Log l(v[2],3);eval17::phase3(l);l.close();return 0;}
 throw std::invalid_argument("p1 MAPS.tsv RAW/native, p2 RAW/native, p3 RAW/native");
 }catch(const std::exception&e){std::cerr<<"GNLE17_STOP: "<<e.what()<<'\n';return 1;}}
