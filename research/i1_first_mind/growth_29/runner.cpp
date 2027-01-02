// GNLE27: one actual alternating shared authority; evaluator-only journal/typed jobs.
#include "schedule.hpp"
#include "private_mind.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <csignal>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <memory>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <unistd.h>
using namespace gnle26;
using gnle27::Schedule;using Mind=gnle27::Mind;
using U=std::uint64_t;
using A=Action;
using B=Bytes;
using P=Point;
namespace {
void ck(bool ok,const char* x){if(!ok)throw std::runtime_error(x);}
U pin(const B&b){U h=14695981039346656037ULL;for(auto v:b){h^=v;h*=1099511628211ULL;}return h;}
void word(B&b,U x){for(int i=0;i<8;++i)b.push_back(std::uint8_t(x>>(8*i)));}
U pop(const B&b,size_t&k){ck(k+8<=b.size(),"joint truncated");U x=0;for(int i=0;i<8;++i)x|=U(b[k++])<<(8*i);return x;}
void blob(B&b,const B&x){word(b,x.size());b.insert(b.end(),x.begin(),x.end());}
B take(const B&b,size_t&k){auto n=pop(b,k);ck(n<=65536&&k+n<=b.size(),"joint nested range");B a(b.begin()+k,b.begin()+k+n);k+=n;return a;}
std::string qs(const std::string&s){std::ostringstream o;o<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')o<<'\\'<<c;else if(c<32)throw std::runtime_error("bad journal string");else o<<c;}o<<'"';return o.str();}
const char* tf(bool x){return x?"true":"false";}
std::string xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
bool eq(P x,P y){return x.x==y.x&&x.y==y.y;}
P rot(P p,int r){while(r--)p={10-p.y,p.x};return p;}
std::string cell(const Cell&c){std::ostringstream o;o<<'['<<c.wall<<','<<c.station<<','<<c.object<<','<<c.terrain<<','<<c.peer<<']';return o.str();}
template<class T>std::string cells(const T&a){std::ostringstream o;o<<'[';bool first=true;for(const auto&c:a){if(!first)o<<',';first=false;o<<cell(c);}o<<']';return o.str();}
std::string obs(const Obs&v){
 std::ostringstream o;o<<"{\"owner\":"<<v.owner<<",\"world\":"<<v.world<<",\"local\":"<<xy(v.local)<<",\"dir\":"<<v.dir<<",\"initial_dir\":"<<v.initial_dir<<",\"hand\":"<<v.hand<<",\"step\":"<<v.step<<",\"reserve\":"<<v.reserve<<",\"stopped\":"<<tf(v.stopped)<<",\"refused\":"<<tf(v.refused)<<",\"cells\":"<<cells(v.cells)<<",\"digest\":"<<obs_digest(v)<<"}";return o.str();
}
std::string body(const BodyRow&v){
 std::ostringstream o;o<<"{\"owner\":"<<v.owner<<",\"start\":"<<xy(v.start)<<",\"pos\":"<<xy(v.pos)<<",\"initial_dir\":"<<v.initial_dir<<",\"dir\":"<<v.dir<<",\"hand\":"<<v.hand<<",\"step\":"<<v.step<<",\"reserve\":"<<v.reserve<<",\"stopped\":"<<tf(v.stopped)<<",\"refused\":"<<tf(v.refused)<<"}";return o.str();
}
std::string audit(const Audit&v){
 std::ostringstream o;o<<"{\"world\":"<<v.world<<",\"n\":"<<v.n<<",\"paid\":"<<v.paid<<",\"stock\":"<<v.stock<<",\"dissipated\":"<<v.dissipated<<",\"objects\":["<<v.object_ids[0]<<','<<v.object_ids[1]<<"],\"bodies\":["<<body(v.bodies[0])<<','<<body(v.bodies[1])<<"],\"cells\":"<<cells(v.cells)<<"}";return o.str();
}
std::string req(const Request&v){
 std::ostringstream o;o<<"{\"owner\":"<<v.owner<<",\"world\":"<<v.world<<",\"request_id\":"<<v.id<<",\"observation\":"<<v.observation<<",\"step\":"<<v.step<<",\"action\":"<<int(v.action)<<"}";return o.str();
}
const char* code(Code v){switch(v){case Code::Paid:return "PAID";case Code::Stale:return "STALE";case Code::Foreign:return "FOREIGN";case Code::Conflict:return "CONFLICT";case Code::Resource:return "RESOURCE";case Code::Stopped:return "STOPPED";case Code::Budget:return "BUDGET";case Code::Illegal:return "ILLEGAL";}return "UNKNOWN_CODE";}
std::string receipt(const Receipt&v){
 std::ostringstream o;o<<"{\"request\":"<<req(v.request)<<",\"code\":"<<qs(code(v.code))<<",\"accepted\":"<<tf(v.accepted)<<",\"moved\":"<<tf(v.moved)<<",\"picked\":"<<tf(v.picked)<<",\"dropped\":"<<tf(v.dropped)<<",\"picked_id\":"<<v.picked_id<<",\"dropped_id\":"<<v.dropped_id<<",\"fee\":"<<v.fee<<",\"next\":"<<obs(v.next)<<",\"receipt_pin\":"<<pin(receipt_bytes(v))<<"}";return o.str();
}

std::string belief(const Mind&m,U t){auto b=m.belief(t);std::ostringstream o;o<<"{\"status\":"<<qs(gnle27::status_name(b.status))<<",\"first\":"<<xy(b.first)<<",\"last\":"<<xy(b.last)<<",\"first_ref\":"<<b.first_ref<<",\"last_ref\":"<<b.last_ref<<",\"invalid_ref\":"<<b.invalid_ref<<",\"empty_ref\":"<<b.empty_ref<<"}";return o.str();}
struct Spec{int id,base,rotation,start;U world;std::array<U,2> owners,objects;};
std::vector<Spec> specs(const std::string&path){
 std::ifstream f(path);ck(bool(f),"missing input");std::vector<Spec> v;std::set<U> ids;std::string line;int starts[2][2]{};
 while(std::getline(f,line)){Spec s{};std::istringstream l(line);ck(bool(l>>s.id>>s.base>>s.rotation>>s.start>>s.world>>s.owners[0]>>s.owners[1]>>s.objects[0]>>s.objects[1]),"input fields");std::string tail;ck(!(l>>tail)&&s.id==int(v.size()+1)&&s.id<=9,"exact fixed roster");ck(s.base==(s.id<=8?(s.id-1)/4:2)&&s.rotation==(s.id<=8?(s.id-1)%4:0)&&s.start>=0&&s.start<=1&&(s.id!=9||s.start==0),"fixed blind symmetry/start schema");for(U x:{s.world,s.owners[0],s.owners[1],s.objects[0],s.objects[1]})ck(x&&ids.insert(x).second,"opaque identities unique");if(s.id<=8)++starts[s.base][s.start];v.push_back(s);}
 ck(v.size()==9&&starts[0][0]==2&&starts[0][1]==2&&starts[1][0]==2&&starts[1][1]==2,"balanced starting actor independent sealed draw");return v;
}
struct Geometry{Layout layout;std::array<P,2> objects,dests;};
Geometry geometry(const Spec&s){
 Geometry z{};auto&l=z.layout;l.n=11;l.object_ids=s.objects;
 std::array<P,2> a=s.base==1?std::array<P,2>{{{4,4},{6,6}}}:std::array<P,2>{{{4,5},{6,5}}};
 std::array<P,2> p=s.base==2?std::array<P,2>{{{5,5},{5,6}}}:std::array<P,2>{{{5,4},{5,6}}};
 std::array<P,2> d=s.base==1?std::array<P,2>{{{2,3},{8,7}}}:std::array<P,2>{{{2,5},{8,5}}};
 for(int i=0;i<2;++i){l.start[i]=rot(a[i],s.rotation);z.objects[i]=rot(p[i],s.rotation);z.dests[i]=rot(d[i],s.rotation);}l.heading={(1+s.rotation)%4,(3+s.rotation)%4};
 for(int y=0;y<11;++y)for(int x=0;x<11;++x){bool w=x==0||x==10||y==0||y==10||(s.base==1&&x==2&&y==8);auto q=rot({x,y},s.rotation);auto&c=l.cells[q.y*11+q.x];c.wall=w;c.station=0;c.object=0;c.terrain=w?-1:0;c.peer=0;}
 for(int i=0;i<2;++i)l.cells[z.objects[i].y*11+z.objects[i].x].object=s.objects[i];return z;
}
bool observed(const Obs&o,U t){return std::any_of(o.cells.begin(),o.cells.end(),[&](const Cell&c){return c.wall==0&&c.object==t;});}
std::optional<Cell> own_cell(const Obs&o,P q){const int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){int h=o.dir,k=(h+1)%4;P p{o.local.x+f*dx[h]+r*dx[k],o.local.y+f*dy[h]+r*dy[k]};auto c=o.cells[(f+2)*5+r+2];if(eq(p,q)&&c.wall>=0)return c;}return {};}
std::string kind(const Mind&m){return m.job_kind()==gnle27::Kind::RELOCATE?"RELOCATE":m.job_kind()==gnle27::Kind::FIND?"FIND":"NONE";}
std::string job(const gnle27::JobRecord&j){
 std::ostringstream o;o<<"{\"kind\":"<<qs(gnle27::kind_name(j.kind))<<",\"result\":"<<qs(gnle27::job_result_name(j.result))<<",\"object\":"<<j.object<<",\"destination\":"<<xy(j.destination)<<",\"fixed_position\":"<<xy(j.fixed_position)<<",\"refs\":["<<j.object_ref<<','<<j.destination_ref<<','<<j.start_ref<<','<<j.end_ref<<','<<j.pick_ref<<','<<j.effect_ref<<','<<j.search_start<<','<<j.search_end<<','<<j.freeze_ref<<','<<j.fixed_ref<<','<<j.wait_ref<<"],\"revise\":"<<tf(j.revise)<<",\"wait_code\":"<<int(j.wait_code)<<"}";return o.str();
}
std::string memory(const Mind&m,const Spec&s){
 auto b=m.save();std::ostringstream o;o<<"{\"pin\":"<<pin(b)<<",\"size\":"<<b.size()<<",\"logical_bytes\":"<<m.memory_bytes()<<",\"observations\":"<<m.observation_count()<<",\"active_observations\":"<<m.active_count()<<",\"ref\":"<<m.current_ref()<<",\"beliefs\":["<<belief(m,s.objects[0])<<','<<belief(m,s.objects[1])<<"],\"jobs\":["<<job(m.job(1))<<','<<job(m.job(2))<<"],\"job_count\":"<<m.job_count()<<",\"job_id\":"<<m.job_id()<<",\"job_kind\":"<<qs(kind(m))<<",\"job_object\":"<<m.job_object()<<",\"job_destination\":"<<xy(m.job_destination())<<",\"job_reason\":"<<qs(m.job_reason())<<",\"job_active\":"<<tf(m.job_active())<<",\"job_done\":"<<tf(m.job_done())<<",\"job_success\":"<<tf(m.job_success())<<",\"job_waiting\":"<<tf(m.job_waiting())<<",\"search_paid\":"<<m.search_paid()<<"}";return o.str();
}
std::string activity(const gnle27::ActorActivity&a){std::ostringstream o;o<<"{\"opportunities\":"<<a.opportunities<<",\"attempts\":"<<a.attempts<<",\"paid\":"<<a.paid<<",\"waits\":"<<a.waits<<",\"fees\":"<<a.fees<<",\"observation_changes\":"<<a.observation_changes<<",\"demands\":"<<a.demands<<",\"resources\":"<<a.resources<<"}";return o.str();}
std::string sched(const Schedule&s){auto a=s.audit();std::ostringstream o;o<<"{\"world\":"<<a.world<<",\"owners\":["<<a.owners[0]<<','<<a.owners[1]<<"],\"start\":"<<a.start<<",\"next\":"<<a.next<<",\"opportunities\":"<<a.opportunities<<",\"cycles\":"<<a.cycles<<",\"cycle_active\":"<<tf(a.cycle_active)<<",\"last_cycle_active\":"<<tf(a.last_cycle_active)<<",\"quiescent\":"<<tf(a.quiescent)<<",\"wake_pending\":"<<tf(a.wake_pending)<<",\"cap_reached\":"<<tf(a.cap_reached)<<",\"wakes\":"<<a.wakes<<",\"last_wake_actor\":"<<a.last_wake_actor<<",\"last_wake_reason\":"<<int(a.last_wake_reason)<<",\"actors\":["<<activity(a.actors[0])<<','<<activity(a.actors[1])<<"]}";return o.str();}
B readfile(const std::string&f){std::ifstream i(f,std::ios::binary);ck(bool(i),"missing original snapshot");return B(std::istreambuf_iterator<char>(i),{});}
void put(const std::string&f,const B&x){ck(!std::ifstream(f,std::ios::binary).good(),"refuse overwrite original");std::ofstream o(f,std::ios::binary);ck(bool(o),"create raw original");o.write(reinterpret_cast<const char*>(x.data()),x.size());o.flush();ck(bool(o),"raw original write");}
std::string path(const std::string&d,int i,const std::string&label){return d+"/cut-"+std::to_string(i)+"-"+label+".bin";}
struct Life{
 std::unique_ptr<SharedWorld> w;
 std::array<Mind,2> minds;
 std::unique_ptr<Schedule> scheduler;
 std::array<U,2> next_id{{1,1}};
 std::array<bool,2> new_demand{{false,false}},captured{{false,false}};
 bool ready=false,observed_change=false,mid_ok=false;
};
Life born(const Spec&s,const Geometry&z){
 auto w=std::unique_ptr<SharedWorld>(new SharedWorld(SharedWorld::birth(z.layout,s.world,s.owners)));auto a=w->port(s.owners[0]).observe(),b=w->port(s.owners[1]).observe();
 for(const auto&o:{a,b})for(U t:s.objects)ck(observed(o,t),"both initial tokens must actually visible");
 return Life{std::move(w),{Mind::birth(a),Mind::birth(b)},std::unique_ptr<Schedule>(new Schedule(Schedule::birth(s.world,s.owners,s.start)))};
}
struct Journal{
 std::string dir,phase;std::ofstream out;U seq=0;int attempts=0;
 Journal(std::string d,std::string p):dir(std::move(d)),phase(std::move(p)){std::string f=dir+"/"+phase+".jsonl";ck(!std::ifstream(f).good(),"journal no overwrite");out.open(f);ck(bool(out),"journal create");}
 void row(const std::string&t,int id,const std::string&arm,const std::string&fields=""){out<<"{\"type\":"<<qs(t)<<",\"seq\":"<<++seq<<",\"phase\":"<<qs(phase)<<",\"pid\":"<<getpid()<<",\"id\":"<<id<<",\"arm\":"<<qs(arm)<<fields<<"}\n";out.flush();ck(bool(out),"journal write");}
 void done(){std::ostringstream o;o<<getpid()<<'\t'<<seq<<'\t'<<attempts<<'\n';auto s=o.str();put(dir+"/"+phase+".done",B(s.begin(),s.end()));}
};
void budget(const Life&x){
 auto w=x.w->audit();auto z=x.scheduler->audit();ck(w.paid<=128&&w.stock==64&&w.stock+w.dissipated+w.bodies[0].reserve+w.bodies[1].reserve==192&&z.opportunities<=Schedule::OpportunityCap&&x.w->shared_bytes()+x.scheduler->bytes()<=65536,"world/schedule bounded resources");
 for(int i=0;i<2;++i)ck(w.bodies[i].step<=128&&x.minds[i].active_count()<=32&&x.minds[i].observation_count()<=161&&x.minds[i].memory_bytes()<=65536&&x.minds[i].search_paid()<=12&&x.minds[i].job_count()<=2,"private/lifetime budget");
}
std::string both(const Life&x,const Spec&s){return "["+memory(x.minds[0],s)+","+memory(x.minds[1],s)+"]";}
Request proposal(Life&x,int ac,A a){const auto&o=x.minds[ac].current();return {o.owner,o.world,x.next_id[ac]++,obs_digest(o),o.step,a};}
B pack(const Life&x,const Spec&s,int stage){
 B b{'G','N','2','7','J','T','0','1'};for(U u:{U(s.id),s.world,s.owners[0],s.owners[1],s.objects[0],s.objects[1],U(s.start),U(stage),x.next_id[0],x.next_id[1],U(x.new_demand[0]),U(x.new_demand[1]),U(x.captured[0]),U(x.captured[1]),U(x.ready),U(x.observed_change),U(x.mid_ok)})word(b,u);
 blob(b,x.w->save());blob(b,x.minds[0].save());blob(b,x.minds[1].save());blob(b,x.scheduler->save());word(b,pin(b));ck(b.size()<=65536,"one world/two private/one schedule joint cap");return b;
}
Life restore(const B&v,const Spec&s,int stage){
 ck(v.size()<=65536&&v.size()>=152&&std::string(v.begin(),v.begin()+8)=="GN27JT01","joint format");size_t k=8;ck(pop(v,k)==U(s.id)&&pop(v,k)==s.world&&pop(v,k)==s.owners[0]&&pop(v,k)==s.owners[1]&&pop(v,k)==s.objects[0]&&pop(v,k)==s.objects[1]&&pop(v,k)==U(s.start)&&pop(v,k)==U(stage),"joint authority identity");
 U a=pop(v,k),b=pop(v,k);ck(a&&b,"request counters");std::array<bool,2> demand{},cap{};for(bool&d:demand){U z=pop(v,k);ck(z<=1,"demand flag");d=bool(z);}for(bool&d:cap){U z=pop(v,k);ck(z<=1,"contrast flag");d=bool(z);}U ready=pop(v,k),changed=pop(v,k),mid=pop(v,k);ck(ready<=1&&changed<=1&&mid<=1&&(!changed||ready),"observation cut flag");
 auto w=take(v,k),ma=take(v,k),mb=take(v,k),sc=take(v,k);ck(k+8==v.size()&&pop(v,k)==pin(B(v.begin(),v.end()-8)),"joint checksum");
 Life x{std::unique_ptr<SharedWorld>(new SharedWorld(SharedWorld::restore(w,s.world,s.owners,s.objects))),{Mind::restore(ma,s.owners[0],s.world),Mind::restore(mb,s.owners[1],s.world)},std::unique_ptr<Schedule>(new Schedule(Schedule::restore(sc,s.world,s.owners,s.start))),{a,b},demand,cap,bool(ready),bool(changed),bool(mid)};
 for(int i=0;i<2;++i){const auto&old=x.minds[i].current();auto cur=x.w->port(s.owners[i]).observe();ck(old.owner==cur.owner&&old.world==cur.world&&old.step==cur.step&&old.reserve==cur.reserve&&old.hand==cur.hand&&eq(old.local,cur.local)&&old.dir==cur.dir&&old.stopped==cur.stopped&&old.refused==cur.refused,"own body/private evidence identity");}
 if(x.ready){int ac=x.scheduler->next();ck(obs(x.minds[ac].current())==obs(x.w->port(s.owners[ac]).observe()),"predecision own observation cut");}
 budget(x);ck(pack(x,s,stage)==v,"joint exact canonical restore");return x;
}
std::string flags(const Life&x){return ",\"new_demand\":["+std::string(tf(x.new_demand[0]))+","+tf(x.new_demand[1])+"],\"captured\":["+tf(x.captured[0])+","+tf(x.captured[1])+"],\"observation_ready\":"+tf(x.ready)+",\"observation_changed\":"+tf(x.observed_change)+",\"mid_ok\":"+tf(x.mid_ok);}
void snapshot(Journal&j,const Spec&s,const std::string&arm,Life&x,int stage,const std::string&label){
 auto v=pack(x,s,stage);put(path(j.dir,s.id,label),v);j.row("save",s.id,arm,",\"label\":"+qs(label)+",\"stage\":"+std::to_string(stage)+",\"joint_pin\":"+std::to_string(pin(v))+",\"joint_size\":"+std::to_string(v.size())+",\"world_pin\":"+std::to_string(pin(x.w->save()))+",\"schedule_pin\":"+std::to_string(pin(x.scheduler->save()))+",\"shared_logical\":"+std::to_string(x.w->shared_bytes()+x.scheduler->bytes())+",\"minds\":"+both(x,s)+",\"schedule\":"+sched(*x.scheduler)+",\"world\":"+audit(x.w->audit())+flags(x));
}
Life reopen(Journal&j,const Spec&s,const std::string&arm,int stage,const std::string&label){
 auto v=readfile(path(j.dir,s.id,label));auto x=restore(v,s,stage);j.row("reopen",s.id,arm,",\"label\":"+qs(label)+",\"stage\":"+std::to_string(stage)+",\"joint_pin\":"+std::to_string(pin(v))+",\"joint_size\":"+std::to_string(v.size())+",\"world_pin\":"+std::to_string(pin(x.w->save()))+",\"schedule_pin\":"+std::to_string(pin(x.scheduler->save()))+",\"minds\":"+both(x,s)+",\"schedule\":"+sched(*x.scheduler)+",\"world\":"+audit(x.w->audit())+flags(x));return x;
}
void birthrow(Journal&j,const Spec&s,const Geometry&z,Life&x,const std::string&arm){
 budget(x);j.row("birth",s.id,arm,",\"base\":"+std::to_string(s.base)+",\"rotation\":"+std::to_string(s.rotation)+",\"start_actor\":"+std::to_string(s.start)+",\"initial_objects\":["+xy(z.objects[0])+","+xy(z.objects[1])+"],\"typed_destinations\":["+xy(z.dests[0])+","+xy(z.dests[1])+"],\"world\":"+audit(x.w->audit())+",\"views\":["+obs(x.minds[0].current())+","+obs(x.minds[1].current())+"],\"minds\":"+both(x,s)+",\"schedule\":"+sched(*x.scheduler));
}
void grant_first(Journal&j,const Spec&s,Life&x,int ac,U t,P dest,const std::string&arm){
 const auto&o=x.minds[ac].current();auto c=own_cell(o,dest);ck(observed(o,t)&&c&&c->wall==0&&!c->object&&!c->station&&!c->peer,"initial actual known legal typed destination/own token");
 auto before=memory(x.minds[ac],s);bool ok=x.minds[ac].begin_relocate(t,dest);x.new_demand[ac]=ok;
 j.row("typed_grant",s.id,arm,",\"actor\":"+std::to_string(ac)+",\"job\":1,\"kind\":\"RELOCATE\",\"object\":"+std::to_string(t)+",\"destination\":"+xy(dest)+",\"granted\":"+tf(ok)+",\"observation\":"+obs(o)+",\"before\":"+before+",\"after\":"+memory(x.minds[ac],s));
}
void grant_second(Journal&j,const Spec&s,Life&x,int ac){
 U t=s.objects[1-ac];auto b=x.minds[ac].belief(t);ck(b.first_ref>0,"peer original token must be own known evidence");auto before=memory(x.minds[ac],s);
 bool ok=x.minds[ac].begin_find(t);x.new_demand[ac]=ok;
 j.row("typed_grant",s.id,"C0",",\"actor\":"+std::to_string(ac)+",\"job\":2,\"kind\":\"FIND\",\"object\":"+std::to_string(t)+",\"granted\":"+tf(ok)+",\"destination_supplied\":false,\"before\":"+before+",\"after\":"+memory(x.minds[ac],s));
}
void observe_turn(Journal&j,const Spec&s,Life&x,const std::string&arm){
 ck(!x.ready,"duplicate observation at opportunity");int a=x.scheduler->next();auto o=x.w->port(s.owners[a]).observe();auto before=memory(x.minds[a],s);x.observed_change=x.minds[a].observe(o);x.ready=true;
 j.row("observe",s.id,arm,",\"actor\":"+std::to_string(a)+",\"observation\":"+obs(o)+",\"changed\":"+tf(x.observed_change)+",\"memory_before\":"+before+",\"memory_after\":"+memory(x.minds[a],s)+",\"schedule\":"+sched(*x.scheduler));
}
std::optional<Receipt> settle(Journal&j,const Spec&s,Life&x,const std::string&arm,const std::optional<Request>&request,const std::string&motivation,bool feed=true){
 int ac=x.scheduler->next();auto port=x.w->port(s.owners[ac]);auto own=port.observe();auto other=x.w->port(s.owners[1-ac]).observe();auto peer=x.minds[1-ac].save(),prior=x.minds[ac].save();auto w=x.w->audit();auto sch=sched(*x.scheduler);auto wd=pin(x.w->save());
 bool changed=x.ready&&x.observed_change;bool demand=x.new_demand[ac];
 j.row("opportunity",s.id,arm,",\"actor\":"+std::to_string(ac)+",\"reason\":"+qs(motivation)+",\"request\":"+(request?req(*request):"null")+",\"own_view\":"+obs(own)+",\"peer_view\":"+obs(other)+",\"own_memory\":"+memory(x.minds[ac],s)+",\"peer_memory_pin\":"+std::to_string(pin(peer))+",\"own_observation_changed\":"+tf(changed)+",\"new_demand\":"+tf(demand)+",\"schedule_before\":"+sch+",\"world_before\":"+audit(w)+",\"world_pin\":"+std::to_string(wd));
 auto r=x.scheduler->complete(ac,port,request,changed,demand);bool applied=false;
 if(r){++j.attempts;if(feed&&gnle27::actor_receipt_allowed(*r))applied=x.minds[ac].receipt(*r);}
 x.ready=x.observed_change=false;x.new_demand[ac]=false;budget(x);ck(x.minds[1-ac].save()==peer,"peer private cross-feed");
 j.row("settle",s.id,arm,",\"actor\":"+std::to_string(ac)+",\"reason\":"+qs(motivation)+",\"receipt\":"+(r?receipt(*r):"null")+",\"own_view\":"+obs(port.observe())+",\"peer_view\":"+obs(x.w->port(s.owners[1-ac]).observe())+",\"private_updated\":"+tf(applied)+",\"own_private_exact_unchanged\":"+tf(prior==x.minds[ac].save())+",\"own_memory\":"+memory(x.minds[ac],s)+",\"peer_memory_pin\":"+std::to_string(pin(peer))+",\"schedule_after\":"+sched(*x.scheduler)+",\"world_after\":"+audit(x.w->audit())+",\"world_pin\":"+std::to_string(pin(x.w->save())));
 return r;
}
void opportunity(Journal&j,const Spec&s,Life&x,const std::string&arm,bool allow_capture=false){
 int a=x.scheduler->next();if(!x.ready)observe_turn(j,s,x,arm);
 bool genuine_peer_move=false;
 if(allow_capture&&x.minds[a].job_count()==2&&x.minds[1-a].job_count()>=1){
  const auto&j1=x.minds[1-a].job(1);auto z=x.w->audit();U target=x.minds[a].job_object();bool grounded=false;
  for(const auto&c:z.cells)if(c.object==target){grounded=true;break;}
  genuine_peer_move=j1.kind==gnle27::Kind::RELOCATE&&j1.result==gnle27::JobResult::COMPLETE&&j1.object==target&&grounded;
 }
 if(allow_capture&&genuine_peer_move&&!x.captured[a]&&x.minds[a].contrast_ready()){
  x.captured[a]=true;j.row("natural_contrast",s.id,arm,",\"actor\":"+std::to_string(a)+",\"memory\":"+memory(x.minds[a],s)+",\"observation\":"+obs(x.minds[a].current())+",\"schedule\":"+sched(*x.scheduler));snapshot(j,s,arm,x,3,a==0?"pair-A":"pair-B");
 }
 auto before=memory(x.minds[a],s);auto d=x.minds[a].next();auto after=memory(x.minds[a],s);
 j.row("choice",s.id,arm,",\"actor\":"+std::to_string(a)+",\"observation\":"+obs(x.minds[a].current())+",\"memory_before\":"+before+",\"memory_after\":"+after+",\"reason\":"+qs(d.reason)+",\"action\":"+(d.action?std::to_string(int(*d.action)):"null")+",\"has_target\":"+tf(d.has_target)+",\"target\":"+xy(d.target)+",\"searching\":"+tf(d.searching));
 std::optional<Request> r;if(d.action)r=proposal(x,a,*d.action);settle(j,s,x,arm,r,d.reason);
}
void stoprow(Journal&j,const Spec&s,Life&x,const std::string&arm,const std::string&reason){j.row("stage_end",s.id,arm,",\"reason\":"+qs(reason)+",\"minds\":"+both(x,s)+",\"schedule\":"+sched(*x.scheduler)+",\"world\":"+audit(x.w->audit())+flags(x));}
void loop(Journal&j,const Spec&s,Life&x,const std::string&arm,bool mid,bool capture){
 // A hard cap is a stop, never fake time or forced extra action. Every other
 // iteration is the fixed next actor's actual observation + one own choice.
 while(!x.scheduler->quiescent()&&!x.scheduler->cap_reached()&&x.w->audit().paid<128){
  opportunity(j,s,x,arm,capture);auto a=x.w->audit();if(mid&&a.bodies[0].step>=2&&a.bodies[1].step>=2){x.mid_ok=true;break;}
 }
 stoprow(j,s,x,arm,x.mid_ok&&mid?"FIRST_QUALIFIED_MIDCUT":x.scheduler->quiescent()?"ACTUAL_QUIESCENT":x.w->audit().paid>=128?"WORLD_STEP_CAP":"OPPORTUNITY_CAP");
}
void first(Journal&j,const Spec&s){
 auto z=geometry(s);auto x=born(s,z);birthrow(j,s,z,x,"C0");
 for(int i=0;i<2;++i){P p{z.dests[i].x-z.layout.start[i].x,z.dests[i].y-z.layout.start[i].y};grant_first(j,s,x,i,s.objects[i],p,"C0");}
 loop(j,s,x,"C0",true,false);ck(!x.ready,"actual settled midcut");snapshot(j,s,"C0",x,1,"mid");
}
void second(Journal&j,const Spec&s){auto x=reopen(j,s,"C0",1,"mid");loop(j,s,x,"C0",false,false);snapshot(j,s,"C0",x,2,"first");}
void third(Journal&j,const Spec&s){
 std::array<bool,2> cap{};
 {auto x=reopen(j,s,"C0",2,"first");
  if(x.scheduler->cap_reached()||x.w->audit().paid>=128){j.row("bounded_no_second",s.id,"C0",",\"reason\":\"BOUNDARY_CAP\",\"no_new_demand\":true,\"schedule\":"+sched(*x.scheduler)+",\"world\":"+audit(x.w->audit()));}
  else for(int i=0;i<2;++i)grant_second(j,s,x,i);
  if(x.scheduler->quiescent())for(int i=0;i<2;++i)if(x.new_demand[i]){auto before=sched(*x.scheduler);bool ok=x.scheduler->wake(i,gnle27::WakeReason::NewDemand);j.row("wake",s.id,"C0",",\"actor\":"+std::to_string(i)+",\"reason\":\"NEW_DEMAND\",\"accepted\":"+tf(ok)+",\"before\":"+before+",\"after\":"+sched(*x.scheduler));ck(ok,"actual second demand wake");break;}
  loop(j,s,x,"C0",false,true);snapshot(j,s,"C0",x,4,"final");cap=x.captured;
 }
 // Exactly one alternative for each actual natural saved actor cut, never rerun formal C0.
 for(int i=0;i<2;++i)if(cap[i]){auto arm=i==0?"C1A":"C1B";auto x=reopen(j,s,arm,3,i==0?"pair-A":"pair-B");ck(x.ready&&x.scheduler->next()==i&&x.minds[i].contrast_ready(),"natural own comparison cut");auto prior=memory(x.minds[i],s);auto other=x.minds[1-i].save();bool ok=x.minds[i].freeze_stale();ck(ok&&other==x.minds[1-i].save(),"only selected actor policy may differ");
  j.row("freeze_policy",s.id,arm,",\"actor\":"+std::to_string(i)+",\"before\":"+prior+",\"after\":"+memory(x.minds[i],s)+",\"other_pin\":"+std::to_string(pin(other))+",\"world\":"+audit(x.w->audit())+",\"schedule\":"+sched(*x.scheduler));
  loop(j,s,x,arm,false,false);snapshot(j,s,arm,x,4,i==0?"C1A-final":"C1B-final");
 }
}

void setword(B&v,size_t at,U val,unsigned n){ck(at+n<=v.size(),"semantic copy bounds");for(unsigned k=0;k<n;++k)v[at+k]=std::uint8_t(val>>(8*k));}
void seal_range(B&v,size_t a,size_t n){ck(n>=8&&a+n<=v.size(),"semantic checksum bounds");setword(v,a+n-8,pin(B(v.begin()+a,v.begin()+a+n-8)),8);}
void tamper(Journal&j,const Spec&s,Life&x,P p){
 auto o=pack(x,s,5);put(j.dir+"/control-original-joint.bin",o);
 auto a=x.w->audit();bool witness=a.bodies[0].hand==s.objects[0]&&a.bodies[1].hand==0&&a.cells[p.y*11+p.x].object==0&&x.minds[1].job_count()>=1&&x.minds[1].job(1).object_ref>0;
 if(!witness){j.row("control_summary",s.id,"CONTROL",",\"name\":\"SEMANTIC_JOINT\",\"status\":\"UNVERIFIED_NO_NATURAL_WITNESS\"");return;}
 size_t k=144;std::array<size_t,4> off{},len{};for(int i=0;i<4;++i){len[i]=pop(o,k);off[i]=k;k+=len[i];}ck(k+8==o.size(),"control original nested format");
 for(int z=0;z<5;++z){B v=o;std::string name;
  if(z==0){name="JOINT_OWNER";setword(v,24,s.owners[1],8);}
  if(z==1){name="GROUND_AND_HELD";setword(v,off[0]+560,p.x,4);setword(v,off[0]+564,p.y,4);seal_range(v,off[0],len[0]);}
  if(z==2){name="DOUBLE_HOLD";setword(v,off[0]+634,s.objects[0],8);seal_range(v,off[0],len[0]);}
  if(z==3){name="RESOURCE_TOTAL";setword(v,off[0]+556,a.dissipated+1,4);seal_range(v,off[0],len[0]);}
  if(z==4){name="PRIVATE_TYPED_DEMAND_REF";setword(v,off[2]+88,0,4);seal_range(v,off[2],len[2]);}
  seal_range(v,0,v.size());put(j.dir+"/tamper-"+name+".bin",v);bool rejected=false;
  try{auto invalid=restore(v,s,5);(void)invalid;}catch(const std::exception&){rejected=true;}
  ck(pack(x,s,5)==o,"tamper mutated actual original");
  j.row("tamper",s.id,"CONTROL",",\"name\":"+qs(name)+",\"rejected\":"+tf(rejected)+",\"original_pin\":"+std::to_string(pin(o))+",\"copy_pin\":"+std::to_string(pin(v))+",\"no_native_attempt\":true");
 }
}
void controls(Journal&j,const Spec&s){
 auto z=geometry(s);auto x=born(s,z);birthrow(j,s,z,x,"CONTROL");
 for(int i=0;i<2;++i)grant_first(j,s,x,i,s.objects[0],{z.dests[i].x-z.layout.start[i].x,z.dests[i].y-z.layout.start[i].y},"CONTROL");
 // Two genuine actor proposals for the same visible token from opposing stances.
 auto b_before=memory(x.minds[1],s);auto d=x.minds[1].next();auto b_after=memory(x.minds[1],s);if(!d.action||*d.action!=A::Pick){j.row("control_summary",s.id,"CONTROL",",\"name\":\"STALE_NO_PRIVATE\",\"status\":\"UNVERIFIED_NO_NATURAL_PICK\"");return;}
 auto old=proposal(x,1,*d.action);j.row("control_pending",s.id,"CONTROL",",\"actor\":1,\"request\":"+req(old)+",\"view\":"+obs(x.minds[1].current())+",\"before\":"+b_before+",\"after\":"+b_after);
 opportunity(j,s,x,"CONTROL");
 auto w0=x.w->audit();auto oldB=x.minds[1].save();put(j.dir+"/control-stale-private-before.bin",oldB);auto stale=settle(j,s,x,"CONTROL",old,"STALE_COMPETITION",false);
 bool direct_handler_changed=false;if(stale&&stale->code==Code::Stale)direct_handler_changed=x.minds[1].receipt(*stale);
 auto afterB=x.minds[1].save();put(j.dir+"/control-stale-private-after.bin",afterB);
 bool st=stale&&!stale->accepted&&stale->code==Code::Stale&&!stale->fee&&audit(w0)==audit(x.w->audit())&&oldB==afterB&&!direct_handler_changed;
 j.row("control_summary",s.id,"CONTROL",",\"name\":\"STALE_NO_PRIVATE\",\"status\":"+qs(st?"PASS":"FAIL")+",\"before_private_pin\":"+std::to_string(pin(oldB))+",\"after_private_pin\":"+std::to_string(pin(afterB))+",\"direct_handler_changed\":"+tf(direct_handler_changed));
 bool custody=w0.bodies[0].hand==s.objects[0]&&!w0.bodies[1].hand&&w0.cells[z.objects[0].y*11+z.objects[0].x].object==0;
 j.row("control_summary",s.id,"CONTROL",",\"name\":\"SAME_TOKEN_COMPETITION\",\"status\":"+qs(custody&&st?"PASS":"FAIL"));
 // Actual stopped A cannot halt B. This is a named control, not a formal actor motor.
 observe_turn(j,s,x,"CONTROL");auto stop=settle(j,s,x,"CONTROL",proposal(x,0,A::Stop),"CONTROL_A_STOP");
 auto frozenA=x.minds[0].save();auto aw=x.w->audit();
 observe_turn(j,s,x,"CONTROL");auto nowB=x.minds[1].save();put(j.dir+"/control-stale-private-observed.bin",nowB);auto be=x.minds[1].belief(s.objects[0]);auto b0=x.minds[1].current();bool explicit_update=oldB!=nowB&&be.empty_ref>0&&be.invalid_ref>0&&b0.cells[17].wall==0&&!b0.cells[17].object;
 j.row("control_summary",s.id,"CONTROL",",\"name\":\"SEPARATE_OBSERVE\",\"status\":"+qs(explicit_update?"PASS":"FAIL")+",\"old_private_pin\":"+std::to_string(pin(oldB))+",\"own_observed_private_pin\":"+std::to_string(pin(nowB)));
 // Preserve actual replacement decision. If there is no motor, the independent
 // control can still exercise a real legal B Turn (not counted as actor choice).
 auto pm=memory(x.minds[1],s);auto move=x.minds[1].next();j.row("control_choice",s.id,"CONTROL",",\"actor\":1,\"old_action\":"+std::to_string(int(old.action))+",\"action\":"+(move.action?std::to_string(int(*move.action)):"null")+",\"before\":"+pm+",\"after\":"+memory(x.minds[1],s)+",\"reason\":"+qs(move.reason));
 auto fresh=proposal(x,1,move.action&&*move.action!=A::Pick?*move.action:A::Left);auto got=settle(j,s,x,"CONTROL",fresh,move.action&&*move.action!=A::Pick?"B_OWN_CHANGED_ACTION":"CONTROL_B_TURN");
 bool independent=stop&&stop->accepted&&aw.bodies[0].stopped&&got&&got->accepted&&got->fee>0&&body(aw.bodies[0])==body(x.w->audit().bodies[0])&&frozenA==x.minds[0].save();
 j.row("control_summary",s.id,"CONTROL",",\"name\":\"INDEPENDENT_STOP\",\"status\":"+qs(independent?"PASS":"FAIL"));
 observe_turn(j,s,x,"CONTROL");settle(j,s,x,"CONTROL",{},"A_WAIT_STOPPED");
 observe_turn(j,s,x,"CONTROL");auto stable=x.w->save(),m=x.minds[1].save();auto repeat=settle(j,s,x,"CONTROL",fresh,"EXACT_REPLAY",false);
 bool replay=got&&repeat&&receipt_bytes(*got)==receipt_bytes(*repeat)&&stable==x.w->save()&&m==x.minds[1].save();
 observe_turn(j,s,x,"CONTROL");settle(j,s,x,"CONTROL",{},"A_WAIT_STOPPED");
 observe_turn(j,s,x,"CONTROL");auto wrong=fresh;wrong.action=fresh.action==A::Left?A::Right:A::Left;stable=x.w->save();m=x.minds[1].save();auto conflict=settle(j,s,x,"CONTROL",wrong,"ALTERED_ID",false);
 bool denied=conflict&&!conflict->accepted&&conflict->code==Code::Conflict&&stable==x.w->save()&&m==x.minds[1].save();
 j.row("control_summary",s.id,"CONTROL",",\"name\":\"REPLAY_CONFLICT\",\"status\":"+qs(replay&&denied?"PASS":"FAIL"));
 tamper(j,s,x,z.objects[0]);snapshot(j,s,"CONTROL",x,5,"control-final");
}

void predecessor(Journal&j,const std::string&ph){
 std::ifstream f(j.dir+"/"+ph+".done");int p=0;U seq=0;int n=0;ck(bool(f>>p>>seq>>n)&&p>0&&p!=getpid(),"missing prior process completion");errno=0;ck(kill(p,0)==-1&&errno==ESRCH,"predecessor not proven exited");j.row("predecessor",0,"ADMIN",",\"old_phase\":"+qs(ph)+",\"old_pid\":"+std::to_string(p)+",\"old_seq\":"+std::to_string(seq)+",\"old_attempts\":"+std::to_string(n)+",\"exited\":true");
}
}
int main(int argc,char**argv){
 try{ck(argc==4,"usage runner p1|p2|p3 INPUT.tsv raw_dir");std::string p=argv[1];ck(p=="p1"||p=="p2"||p=="p3","phase");auto specs0=specs(argv[2]);Journal j(argv[3],p);
 if(p=="p1"){for(int i=0;i<8;++i)first(j,specs0[i]);controls(j,specs0[8]);}
 if(p=="p2"){predecessor(j,"p1");for(int i=0;i<8;++i)second(j,specs0[i]);}
 if(p=="p3"){predecessor(j,"p1");predecessor(j,"p2");for(int i=0;i<8;++i)third(j,specs0[i]);}
 j.row("end",0,"ADMIN",",\"attempts\":"+std::to_string(j.attempts));j.done();return 0;
 }catch(const std::exception&e){std::cerr<<"GNLE27 stop: "<<e.what()<<'\n';return 1;}
}

