// GNLE28B one actual native authority, fixed own opportunities and typed contact protocol.
#include "schedule.hpp"
#include "contact.hpp"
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
using gnle28::Schedule;using Mind=gnle28::Mind;using gnle28::ContactAuthority;using gnle28::ContactCut;using gnle28::Message;using gnle28::MessageKind;using gnle28::MessageReceipt;using gnle28::MessageCode;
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

std::string belief(const Mind&m,U t){auto b=m.belief(t);std::ostringstream o;o<<"{\"status\":"<<qs(gnle28::status_name(b.status))<<",\"first\":"<<xy(b.first)<<",\"last\":"<<xy(b.last)<<",\"first_ref\":"<<b.first_ref<<",\"last_ref\":"<<b.last_ref<<",\"invalid_ref\":"<<b.invalid_ref<<",\"empty_ref\":"<<b.empty_ref<<"}";return o.str();}
struct Spec{int id,base,rotation,start;U world;std::array<U,2> owners,objects;};
std::vector<Spec> specs(const std::string&path){
 std::ifstream f(path);ck(bool(f),"missing input");std::vector<Spec> v;std::set<U> ids;std::string line;int starts[2][2]{};
 while(std::getline(f,line)){Spec s{};std::istringstream l(line);ck(bool(l>>s.id>>s.base>>s.rotation>>s.start>>s.world>>s.owners[0]>>s.owners[1]>>s.objects[0]>>s.objects[1]),"input fields");std::string tail;ck(!(l>>tail)&&s.id==int(v.size()+1)&&s.id<=11,"exact fixed roster");ck(s.base==(s.id<=8?(s.id-1)/4:s.id<11?2:3)&&s.rotation==(s.id<=8?(s.id-1)%4:0)&&s.start>=0&&s.start<=1&&(s.id<=8||s.start==0),"fixed blind symmetry/start schema");for(U x:{s.world,s.owners[0],s.owners[1],s.objects[0],s.objects[1]})ck(x&&ids.insert(x).second,"opaque identities unique");if(s.id<=8)++starts[s.base][s.start];v.push_back(s);}
 ck(v.size()==11&&starts[0][0]==2&&starts[0][1]==2&&starts[1][0]==2&&starts[1][1]==2,"balanced starting actor independent sealed draw");return v;
}
struct Geometry{Layout layout;std::array<P,2> objects,dests;};
Geometry geometry(const Spec&s){
 Geometry z{};auto&l=z.layout;l.n=11;l.object_ids=s.objects;
 std::array<P,2> a=s.base==1?std::array<P,2>{{{4,4},{6,6}}}:std::array<P,2>{{{4,5},{6,5}}};
 std::array<P,2> p=s.base==2?std::array<P,2>{{{5,5},{5,6}}}:std::array<P,2>{{{5,4},{5,6}}};
 std::array<P,2> d=s.base==1?std::array<P,2>{{{2,3},{8,7}}}:s.base==2?std::array<P,2>{{{2,5},{6,6}}}:std::array<P,2>{{{2,5},{8,5}}};
 for(int i=0;i<2;++i){l.start[i]=rot(a[i],s.rotation);z.objects[i]=rot(p[i],s.rotation);z.dests[i]=rot(d[i],s.rotation);}l.heading={(1+s.rotation)%4,(3+s.rotation)%4};
 for(int y=0;y<11;++y)for(int x=0;x<11;++x){bool w=x==0||x==10||y==0||y==10||(s.base==1&&x==2&&y==8);auto q=rot({x,y},s.rotation);auto&c=l.cells[q.y*11+q.x];c.wall=w;c.station=0;c.object=0;c.terrain=w?-1:0;c.peer=0;}
 for(int i=0;i<2;++i)l.cells[z.objects[i].y*11+z.objects[i].x].object=s.objects[i];return z;
}
bool observed(const Obs&o,U t){return std::any_of(o.cells.begin(),o.cells.end(),[&](const Cell&c){return c.wall==0&&c.object==t;});}
std::optional<Cell> own_cell(const Obs&o,P q){const int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){int h=o.dir,k=(h+1)%4;P p{o.local.x+f*dx[h]+r*dx[k],o.local.y+f*dy[h]+r*dy[k]};auto c=o.cells[(f+2)*5+r+2];if(eq(p,q)&&c.wall>=0)return c;}return {};}
std::string kind(const Mind&m){return m.job_kind()==gnle28::Kind::RELOCATE?"RELOCATE":m.job_kind()==gnle28::Kind::FIND?"FIND":"NONE";}
std::string job(const gnle28::JobRecord&j){
 std::ostringstream o;o<<"{\"kind\":"<<qs(gnle28::kind_name(j.kind))<<",\"result\":"<<qs(gnle28::job_result_name(j.result))<<",\"object\":"<<j.object<<",\"destination\":"<<xy(j.destination)<<",\"fixed_position\":"<<xy(j.fixed_position)<<",\"refs\":["<<j.object_ref<<','<<j.destination_ref<<','<<j.start_ref<<','<<j.end_ref<<','<<j.pick_ref<<','<<j.effect_ref<<','<<j.search_start<<','<<j.search_end<<','<<j.freeze_ref<<','<<j.fixed_ref<<','<<j.wait_ref<<"],\"revise\":"<<tf(j.revise)<<",\"wait_code\":"<<int(j.wait_code)<<"}";return o.str();
}

const char* mk(MessageKind k){switch(k){case MessageKind::ASK_LOCATION:return "ASK_LOCATION";case MessageKind::REPORT_PLACEMENT:return "REPORT_PLACEMENT";case MessageKind::UNKNOWN:return "UNKNOWN";}return "INVALID";}
const char* mc(MessageCode c){switch(c){case MessageCode::Accepted:return "ACCEPTED";case MessageCode::NoContact:return "NO_CONTACT";case MessageCode::Expired:return "EXPIRED";case MessageCode::Duplicate:return "DUPLICATE";case MessageCode::Conflict:return "CONFLICT";case MessageCode::Wrong:return "WRONG";case MessageCode::Limit:return "LIMIT";case MessageCode::NoPending:return "NO_PENDING";case MessageCode::Invalid:return "INVALID";}return "INVALID";}
std::string msg(const Message&m){std::ostringstream o;o<<"{\"kind\":"<<qs(mk(m.kind))<<",\"contact\":"<<m.contact<<",\"token\":"<<m.token<<",\"dx\":"<<m.dx<<",\"dy\":"<<m.dy<<",\"historical\":"<<tf(m.historical)<<"}";return o.str();}
std::string mreceipt(const MessageReceipt&r){return "{\"code\":"+qs(mc(r.code))+",\"accepted\":"+tf(r.accepted)+",\"packet\":"+msg(r.packet)+"}";}
std::string comm(const Mind&m){const auto&c=m.communication();const auto&k=m.clue();std::ostringstream o;o<<"{\"attempted\":"<<tf(c.attempted)<<",\"ask_accepted\":"<<tf(c.ask_accepted)<<",\"response_received\":"<<tf(c.response_received)<<",\"inbound\":"<<tf(c.inbound)<<",\"report_sent\":"<<tf(c.report_sent)<<",\"report_ablated\":"<<tf(c.report_ablated)<<",\"inbound_expired\":"<<tf(c.inbound_expired)<<",\"ask_contact\":"<<c.ask_contact<<",\"ask_token\":"<<c.ask_token<<",\"inbound_contact\":"<<c.inbound_contact<<",\"inbound_token\":"<<c.inbound_token<<",\"ask_ref\":"<<c.ask_ref<<",\"receive_ref\":"<<c.receive_ref<<",\"inbound_ref\":"<<c.inbound_ref<<",\"report_ref\":"<<c.report_ref<<",\"report_evidence\":"<<c.report_evidence<<",\"received_kind\":"<<qs(mk(c.received_kind))<<",\"sent_kind\":"<<qs(mk(c.sent_kind))<<",\"received_delta\":"<<xy(c.received_delta)<<",\"receive_anchor\":"<<xy(c.receive_anchor)<<",\"sent_delta\":"<<xy(c.sent_delta)<<",\"clue\":{\"state\":"<<qs(gnle28::clue_state_name(k.state))<<",\"candidate\":"<<xy(k.candidate)<<",\"ref\":"<<k.ref<<"}}";return o.str();}
std::string memory(const Mind&m,const Spec&s){
 auto b=m.save();std::ostringstream o;o<<"{\"pin\":"<<pin(b)<<",\"size\":"<<b.size()<<",\"logical_bytes\":"<<m.memory_bytes()<<",\"observations\":"<<m.observation_count()<<",\"active_observations\":"<<m.active_count()<<",\"ref\":"<<m.current_ref()<<",\"beliefs\":["<<belief(m,s.objects[0])<<','<<belief(m,s.objects[1])<<"],\"jobs\":["<<job(m.job(1))<<','<<job(m.job(2))<<"],\"job_count\":"<<m.job_count()<<",\"job_id\":"<<m.job_id()<<",\"job_kind\":"<<qs(kind(m))<<",\"job_object\":"<<m.job_object()<<",\"job_destination\":"<<xy(m.job_destination())<<",\"job_reason\":"<<qs(m.job_reason())<<",\"job_active\":"<<tf(m.job_active())<<",\"job_done\":"<<tf(m.job_done())<<",\"job_success\":"<<tf(m.job_success())<<",\"job_waiting\":"<<tf(m.job_waiting())<<",\"search_paid\":"<<m.search_paid()<<",\"search_units\":"<<m.search_units()<<",\"communication\":"<<comm(m)<<"}";return o.str();
}
std::string activity(const gnle28::ActorActivity&a){std::ostringstream o;o<<"{\"opportunities\":"<<a.opportunities<<",\"attempts\":"<<a.attempts<<",\"paid\":"<<a.paid<<",\"waits\":"<<a.waits<<",\"fees\":"<<a.fees<<",\"observation_changes\":"<<a.observation_changes<<",\"demands\":"<<a.demands<<",\"resources\":"<<a.resources<<",\"signals\":"<<a.signals<<",\"received\":"<<a.received<<"}";return o.str();}
std::string sched(const Schedule&s){auto a=s.audit();std::ostringstream o;o<<"{\"world\":"<<a.world<<",\"owners\":["<<a.owners[0]<<','<<a.owners[1]<<"],\"start\":"<<a.start<<",\"next\":"<<a.next<<",\"opportunities\":"<<a.opportunities<<",\"cycles\":"<<a.cycles<<",\"cycle_active\":"<<tf(a.cycle_active)<<",\"last_cycle_active\":"<<tf(a.last_cycle_active)<<",\"quiescent\":"<<tf(a.quiescent)<<",\"wake_pending\":"<<tf(a.wake_pending)<<",\"cap_reached\":"<<tf(a.cap_reached)<<",\"wakes\":"<<a.wakes<<",\"last_wake_actor\":"<<a.last_wake_actor<<",\"last_wake_reason\":"<<int(a.last_wake_reason)<<",\"actors\":["<<activity(a.actors[0])<<','<<activity(a.actors[1])<<"]}";return o.str();}
B readfile(const std::string&f){std::ifstream i(f,std::ios::binary);ck(bool(i),"missing original snapshot");return B(std::istreambuf_iterator<char>(i),{});}
void put(const std::string&f,const B&x){ck(!std::ifstream(f,std::ios::binary).good(),"refuse overwrite original");std::ofstream o(f,std::ios::binary);ck(bool(o),"create raw original");o.write(reinterpret_cast<const char*>(x.data()),x.size());o.flush();ck(bool(o),"raw original write");}
std::string path(const std::string&d,int i,const std::string&label){return d+"/cut-"+std::to_string(i)+"-"+label+".bin";}

std::string crecord(const gnle28::ContactRecord&r){std::ostringstream o;o<<"{\"phase\":"<<int(r.phase)<<",\"ask_id\":"<<r.ask_id<<",\"token\":"<<r.token<<",\"contact\":"<<r.contact<<",\"reply_id\":"<<r.reply_id<<",\"ask_opportunity\":"<<r.ask_opportunity<<",\"pose\":["<<xy(r.pose[0])<<','<<xy(r.pose[1])<<"],\"heading\":["<<r.heading[0]<<','<<r.heading[1]<<"],\"peer_offset\":"<<xy(r.peer_offset)<<",\"ask_taken\":"<<tf(r.ask_taken)<<",\"response_taken\":"<<tf(r.response_taken)<<",\"reply\":"<<msg(r.reply)<<"}";return o.str();}
std::string contact(const ContactAuthority&c){auto a=c.audit();std::ostringstream o;o<<"{\"world\":"<<a.world<<",\"owners\":["<<a.owners[0]<<','<<a.owners[1]<<"],\"issued\":"<<a.issued<<",\"active\":"<<a.active<<",\"records\":["<<crecord(a.records[0])<<','<<crecord(a.records[1])<<"]}";return o.str();}
struct Life{
 std::unique_ptr<SharedWorld> w;std::array<Mind,2> minds;std::unique_ptr<Schedule> scheduler;std::unique_ptr<ContactAuthority> channel;
 std::array<U,2> next_id{{1,1}},next_msg{{1,1}};
 std::array<bool,2> new_demand{{false,false}},captured{{false,false}},pair_ready{{false,false}};
 bool ready=false,observed_change=false,received=false,ask_taken=false,paused=false;
 int paused_actor=-1;bool mid_ok=false;
};
Life born(const Spec&s,const Geometry&z){
 auto w=std::unique_ptr<SharedWorld>(new SharedWorld(SharedWorld::birth(z.layout,s.world,s.owners)));auto a=w->port(s.owners[0]).observe(),b=w->port(s.owners[1]).observe();
 for(const auto&o:{a,b})for(U t:s.objects)ck(observed(o,t),"both initial tokens actually visible");
 return Life{std::move(w),{Mind::birth(a),Mind::birth(b)},std::unique_ptr<Schedule>(new Schedule(Schedule::birth(s.world,s.owners,s.start))),std::unique_ptr<ContactAuthority>(new ContactAuthority(ContactAuthority::birth(s.world,s.owners)))};
}
struct Journal{
 std::string dir,phase;std::ofstream out;U seq=0;int attempts=0;
 Journal(std::string d,std::string p):dir(std::move(d)),phase(std::move(p)){std::string f=dir+"/"+phase+".jsonl";ck(!std::ifstream(f).good(),"journal no overwrite");out.open(f);ck(bool(out),"journal create");}
 void row(const std::string&t,int id,const std::string&arm,const std::string&fields=""){out<<"{\"type\":"<<qs(t)<<",\"seq\":"<<++seq<<",\"phase\":"<<qs(phase)<<",\"pid\":"<<getpid()<<",\"id\":"<<id<<",\"arm\":"<<qs(arm)<<fields<<"}\n";out.flush();ck(bool(out),"journal write");}
 void done(){std::ostringstream o;o<<getpid()<<'\t'<<seq<<'\t'<<attempts<<'\n';auto s=o.str();put(dir+"/"+phase+".done",B(s.begin(),s.end()));}
};
std::size_t shared_size(const Life&x){return x.w->shared_bytes()+x.scheduler->bytes()+x.channel->bytes();}
void budget(const Life&x){
 auto w=x.w->audit();auto z=x.scheduler->audit();ck(w.paid<=128&&w.stock==64&&w.stock+w.dissipated+w.bodies[0].reserve+w.bodies[1].reserve==192&&z.opportunities<=Schedule::OpportunityCap&&shared_size(x)<=65536,"world/schedule/contact budget");
 for(int i=0;i<2;++i)ck(w.bodies[i].step<=128&&x.minds[i].active_count()<=32&&x.minds[i].observation_count()<=161&&x.minds[i].memory_bytes()<=65536&&x.minds[i].communication_bytes()<=256&&x.minds[i].search_units()<=12&&x.minds[i].job_count()<=2,"private/clue/search/life budget");
}
std::string both(const Life&x,const Spec&s){return "["+memory(x.minds[0],s)+","+memory(x.minds[1],s)+"]";}
Request proposal(Life&x,int ac,A a){const auto&o=x.minds[ac].current();return {o.owner,o.world,x.next_id[ac]++,obs_digest(o),o.step,a};}
ContactCut cut(Life&x){return {x.scheduler->audit().opportunities,{x.minds[0].current(),x.minds[1].current()},*x.w,*x.scheduler,true};}
bool clue(const Mind&m){return m.clue().state==gnle28::ClueState::UNVERIFIED_CLUE;}
B pack(const Life&x,const Spec&s,int stage){
 B b{'G','N','2','8','B','J','T','1'};for(U u:{U(s.id),s.world,s.owners[0],s.owners[1],s.objects[0],s.objects[1],U(s.start),U(stage),x.next_id[0],x.next_id[1],x.next_msg[0],x.next_msg[1],U(x.new_demand[0]),U(x.new_demand[1]),U(x.captured[0]),U(x.captured[1]),U(x.pair_ready[0]),U(x.pair_ready[1]),U(x.ready),U(x.observed_change),U(x.received),U(x.ask_taken),U(x.paused),U(x.paused_actor+1),U(x.mid_ok)})word(b,u);
 blob(b,x.w->save());blob(b,x.minds[0].save());blob(b,x.minds[1].save());blob(b,x.scheduler->save());blob(b,x.channel->save());word(b,pin(b));ck(b.size()<=65536,"one shared world/two private/schedule/contact joint cap");return b;
}
Life restore(const B&v,const Spec&s,int stage){
 ck(v.size()<=65536&&v.size()>=216&&std::string(v.begin(),v.begin()+8)=="GN28BJT1","joint format");size_t k=8;ck(pop(v,k)==U(s.id)&&pop(v,k)==s.world&&pop(v,k)==s.owners[0]&&pop(v,k)==s.owners[1]&&pop(v,k)==s.objects[0]&&pop(v,k)==s.objects[1]&&pop(v,k)==U(s.start)&&pop(v,k)==U(stage),"joint identity");
 U a=pop(v,k),b=pop(v,k),ma0=pop(v,k),mb0=pop(v,k);ck(a&&b&&ma0&&mb0,"request counters");std::array<bool,2> demands{},cap{},pairs{};for(auto* x:{&demands,&cap,&pairs})for(bool&d:*x){U z=pop(v,k);ck(z<=1,"manager flag");d=bool(z);}
 U ready=pop(v,k),changed=pop(v,k),received=pop(v,k),taken=pop(v,k),paused=pop(v,k),pa=pop(v,k),mid=pop(v,k);ck(ready<=1&&changed<=1&&received<=1&&taken<=1&&paused<=1&&pa<=2&&mid<=1&&(!changed||ready)&&(!received||ready)&&(!taken||ready&&received)&&(!paused||pa>0),"joint pending state");
 auto w=take(v,k),ma=take(v,k),mb=take(v,k),sc=take(v,k),ch=take(v,k);ck(k+8==v.size()&&pop(v,k)==pin(B(v.begin(),v.end()-8)),"joint checksum");Life x{std::unique_ptr<SharedWorld>(new SharedWorld(SharedWorld::restore(w,s.world,s.owners,s.objects))),{Mind::restore(ma,s.owners[0],s.world),Mind::restore(mb,s.owners[1],s.world)},std::unique_ptr<Schedule>(new Schedule(Schedule::restore(sc,s.world,s.owners,s.start))),std::unique_ptr<ContactAuthority>(new ContactAuthority(ContactAuthority::restore(ch,s.world,s.owners))),{a,b},{ma0,mb0},demands,cap,pairs,bool(ready),bool(changed),bool(received),bool(taken),bool(paused),int(pa)-1,bool(mid)};
 for(int i=0;i<2;++i){const auto&old=x.minds[i].current();auto cur=x.w->port(s.owners[i]).observe();ck(old.owner==cur.owner&&old.world==cur.world&&old.step==cur.step&&old.reserve==cur.reserve&&old.hand==cur.hand&&eq(old.local,cur.local)&&old.dir==cur.dir&&old.stopped==cur.stopped&&old.refused==cur.refused,"own body/private physical cut");}
 const auto ca=x.channel->audit();
 for(int i=0;i<2;++i){
  const auto&c=x.minds[i].communication();const auto&own=ca.records[i];const auto&in=ca.records[1-i];using CP=gnle28::ContactPhase;
  ck(c.ask_accepted==(own.phase!=CP::None),"own accepted ASK and actual contact ledger mismatch");
  if(c.ask_accepted)ck(c.ask_contact==own.contact&&c.ask_token==own.token,"own contact identity mismatch");
  if(c.response_received)ck(own.phase==CP::Complete&&own.response_taken&&own.reply.kind==c.received_kind&&own.reply.dx==c.received_delta.x&&own.reply.dy==c.received_delta.y,"received reply provenance mismatch");
  if(own.phase==CP::Complete)ck(c.response_received,"completed transport without own actual receive");
  if(own.phase==CP::ExpiredNotified)ck(c.clue.state==gnle28::ClueState::EXPIRED,"own expiration notice not retained");
  if(c.inbound)ck(in.ask_taken&&c.inbound_contact==in.contact&&c.inbound_token==in.token,"inbound contact identity mismatch");
  if(c.report_sent)ck(c.inbound&&in.reply_id&&in.reply.kind==c.sent_kind&&in.reply.dx==c.sent_delta.x&&in.reply.dy==c.sent_delta.y,"reported content provenance mismatch");
  if(in.reply_id)ck(c.report_sent,"transport reply without own actual report record");
  if(c.inbound_expired)ck(in.phase==CP::Expired||in.phase==CP::ExpiredNotified,"unmatched own inbound expiry");
 }
 if(x.ready){int ac=x.scheduler->next();ck(obs(x.minds[ac].current())==obs(x.w->port(s.owners[ac]).observe()),"exact own ready settled cut");}
 budget(x);ck(pack(x,s,stage)==v,"joint exact canonical restore");return x;
}
std::string flags(const Life&x){return ",\"new_demand\":["+std::string(tf(x.new_demand[0]))+","+tf(x.new_demand[1])+"],\"captured\":["+tf(x.captured[0])+","+tf(x.captured[1])+"],\"pair_ready\":["+tf(x.pair_ready[0])+","+tf(x.pair_ready[1])+"],\"observation_ready\":"+tf(x.ready)+",\"observation_changed\":"+tf(x.observed_change)+",\"received_this_opportunity\":"+tf(x.received)+",\"ask_taken_this_opportunity\":"+tf(x.ask_taken)+",\"paused_clue\":"+tf(x.paused)+",\"paused_actor\":"+std::to_string(x.paused_actor)+",\"mid_ok\":"+tf(x.mid_ok);}
std::string snapshot_meta(const Life&x,const Spec&s){return ",\"world_pin\":"+std::to_string(pin(x.w->save()))+",\"schedule_pin\":"+std::to_string(pin(x.scheduler->save()))+",\"contact_pin\":"+std::to_string(pin(x.channel->save()))+",\"shared_logical\":"+std::to_string(shared_size(x))+",\"minds\":"+both(x,s)+",\"schedule\":"+sched(*x.scheduler)+",\"contact\":"+contact(*x.channel)+",\"world\":"+audit(x.w->audit())+flags(x);}
void snapshot(Journal&j,const Spec&s,const std::string&arm,Life&x,int stage,const std::string&label){auto v=pack(x,s,stage);put(path(j.dir,s.id,label),v);j.row("save",s.id,arm,",\"label\":"+qs(label)+",\"stage\":"+std::to_string(stage)+",\"joint_pin\":"+std::to_string(pin(v))+",\"joint_size\":"+std::to_string(v.size())+snapshot_meta(x,s));}
Life reopen(Journal&j,const Spec&s,const std::string&arm,int stage,const std::string&label){auto v=readfile(path(j.dir,s.id,label));auto x=restore(v,s,stage);j.row("reopen",s.id,arm,",\"label\":"+qs(label)+",\"stage\":"+std::to_string(stage)+",\"joint_pin\":"+std::to_string(pin(v))+",\"joint_size\":"+std::to_string(v.size())+snapshot_meta(x,s));return x;}
void birthrow(Journal&j,const Spec&s,const Geometry&z,Life&x,const std::string&arm){budget(x);j.row("birth",s.id,arm,",\"base\":"+std::to_string(s.base)+",\"rotation\":"+std::to_string(s.rotation)+",\"start_actor\":"+std::to_string(s.start)+",\"initial_objects\":["+xy(z.objects[0])+","+xy(z.objects[1])+"],\"typed_destinations\":["+xy(z.dests[0])+","+xy(z.dests[1])+"],\"world\":"+audit(x.w->audit())+",\"views\":["+obs(x.minds[0].current())+","+obs(x.minds[1].current())+"],\"minds\":"+both(x,s)+",\"schedule\":"+sched(*x.scheduler)+",\"contact\":"+contact(*x.channel));}
void grant_first(Journal&j,const Spec&s,Life&x,int ac,U t,P dest,const std::string&arm){const auto&o=x.minds[ac].current();auto c=own_cell(o,dest);ck(observed(o,t)&&c&&c->wall==0&&!c->object&&!c->station&&!c->peer,"initial typed observed destination");auto before=memory(x.minds[ac],s);bool ok=x.minds[ac].begin_relocate(t,dest);x.new_demand[ac]=ok;j.row("typed_grant",s.id,arm,",\"actor\":"+std::to_string(ac)+",\"job\":1,\"kind\":\"RELOCATE\",\"object\":"+std::to_string(t)+",\"destination\":"+xy(dest)+",\"granted\":"+tf(ok)+",\"observation\":"+obs(o)+",\"before\":"+before+",\"after\":"+memory(x.minds[ac],s));}
void grant_second(Journal&j,const Spec&s,Life&x,int ac,const std::string&arm){U t=s.objects[1-ac];ck(x.minds[ac].belief(t).first_ref>0,"typed FIND own originally seen token");auto before=memory(x.minds[ac],s);bool ok=x.minds[ac].begin_find(t);x.new_demand[ac]=ok;j.row("typed_grant",s.id,arm,",\"actor\":"+std::to_string(ac)+",\"job\":2,\"kind\":\"FIND\",\"object\":"+std::to_string(t)+",\"granted\":"+tf(ok)+",\"destination_supplied\":false,\"before\":"+before+",\"after\":"+memory(x.minds[ac],s));}
void observe_turn(Journal&j,const Spec&s,Life&x,const std::string&arm){ck(!x.ready,"duplicate own observation opportunity");int a=x.scheduler->next();auto o=x.w->port(s.owners[a]).observe();auto before=memory(x.minds[a],s);x.observed_change=x.minds[a].observe(o);x.ready=true;j.row("observe",s.id,arm,",\"actor\":"+std::to_string(a)+",\"observation\":"+obs(o)+",\"changed\":"+tf(x.observed_change)+",\"memory_before\":"+before+",\"memory_after\":"+memory(x.minds[a],s)+",\"schedule\":"+sched(*x.scheduler));}
void clear_turn(Life&x,int a){x.ready=x.observed_change=x.received=x.ask_taken=false;x.new_demand[a]=false;}
std::optional<Receipt> settle(Journal&j,const Spec&s,Life&x,const std::string&arm,const std::optional<Request>&request,const std::string&reason,bool feed=true){
 int a=x.scheduler->next();auto port=x.w->port(s.owners[a]);auto own=port.observe(),peer=x.w->port(s.owners[1-a]).observe();auto other=x.minds[1-a].save(),prior=x.minds[a].save();auto w=x.w->audit();
 j.row("opportunity",s.id,arm,",\"actor\":"+std::to_string(a)+",\"reason\":"+qs(reason)+",\"request\":"+(request?req(*request):"null")+",\"own_view\":"+obs(own)+",\"peer_view\":"+obs(peer)+",\"own_memory\":"+memory(x.minds[a],s)+",\"peer_memory_pin\":"+std::to_string(pin(other))+",\"own_observation_changed\":"+tf(x.observed_change)+",\"new_demand\":"+tf(x.new_demand[a])+",\"received\":"+tf(x.received)+",\"schedule_before\":"+sched(*x.scheduler)+",\"world_before\":"+audit(w)+",\"world_pin\":"+std::to_string(pin(x.w->save()))+",\"contact_pin\":"+std::to_string(pin(x.channel->save())));
 auto r=x.scheduler->complete(a,port,request,x.observed_change,x.new_demand[a],x.received);bool applied=false;if(r){++j.attempts;if(feed&&gnle28::actor_receipt_allowed(*r))applied=x.minds[a].receipt(*r);}clear_turn(x,a);budget(x);ck(other==x.minds[1-a].save(),"no peer receipt feed");
 j.row("settle",s.id,arm,",\"actor\":"+std::to_string(a)+",\"reason\":"+qs(reason)+",\"receipt\":"+(r?receipt(*r):"null")+",\"own_view\":"+obs(port.observe())+",\"peer_view\":"+obs(x.w->port(s.owners[1-a]).observe())+",\"private_updated\":"+tf(applied)+",\"own_private_exact_unchanged\":"+tf(prior==x.minds[a].save())+",\"own_memory\":"+memory(x.minds[a],s)+",\"peer_memory_pin\":"+std::to_string(pin(other))+",\"schedule_after\":"+sched(*x.scheduler)+",\"world_after\":"+audit(x.w->audit())+",\"world_pin\":"+std::to_string(pin(x.w->save()))+",\"contact_pin\":"+std::to_string(pin(x.channel->save())));return r;
}
void signal(Journal&j,const Spec&s,Life&x,const std::string&arm,const std::string&reason){
 int a=x.scheduler->next();auto port=x.w->port(s.owners[a]);auto w=x.w->save();auto mind=x.minds[a].save(),peer=x.minds[1-a].save();
 j.row("signal_opportunity",s.id,arm,",\"actor\":"+std::to_string(a)+",\"reason\":"+qs(reason)+",\"own_observation_changed\":"+tf(x.observed_change)+",\"new_demand\":"+tf(x.new_demand[a])+",\"received\":"+tf(x.received)+",\"minds\":"+both(x,s)+",\"schedule_before\":"+sched(*x.scheduler)+",\"world_before\":"+audit(x.w->audit())+",\"contact_pin\":"+std::to_string(pin(x.channel->save())));
 x.scheduler->complete_signal(a,port,x.observed_change,x.new_demand[a],x.received);clear_turn(x,a);budget(x);ck(w==x.w->save()&&mind==x.minds[a].save()&&peer==x.minds[1-a].save(),"signal opportunity cannot mutate physical or private data");
 j.row("signal_settle",s.id,arm,",\"actor\":"+std::to_string(a)+",\"reason\":"+qs(reason)+",\"minds\":"+both(x,s)+",\"schedule_after\":"+sched(*x.scheduler)+",\"world_after\":"+audit(x.w->audit())+",\"world_pin\":"+std::to_string(pin(w))+",\"contact_pin\":"+std::to_string(pin(x.channel->save())));
}
std::string cut_packets(Life&x,const Spec&s){return ",\"actor_packets\":["+obs(x.minds[0].current())+","+obs(x.minds[1].current())+"],\"actual_legal_packets\":["+obs(x.w->port(s.owners[0]).observe())+","+obs(x.w->port(s.owners[1]).observe())+"]";}
void message_row(Journal&j,const Spec&s,Life&x,const std::string&arm,int a,const std::string&op,U id,const MessageReceipt&r,const std::string&before,U ch0,U w0,bool changed,const std::string&more=""){
 ck(pin(x.w->save())==w0,"message must not change physical authority");j.row("message",s.id,arm,",\"actor\":"+std::to_string(a)+",\"operation\":"+qs(op)+",\"request_id\":"+std::to_string(id)+",\"receipt\":"+mreceipt(r)+",\"private_before\":"+before+",\"private_after\":"+memory(x.minds[a],s)+",\"private_changed\":"+tf(changed)+",\"peer_memory_pin\":"+std::to_string(pin(x.minds[1-a].save()))+",\"contact_before_pin\":"+std::to_string(ch0)+",\"contact_after_pin\":"+std::to_string(pin(x.channel->save()))+",\"contact\":"+contact(*x.channel)+",\"schedule\":"+sched(*x.scheduler)+",\"world_pin\":"+std::to_string(w0)+",\"world\":"+audit(x.w->audit())+cut_packets(x,s)+more);
}
MessageReceipt send_ask(Journal&j,const Spec&s,Life&x,const std::string&arm,int a,bool control_replay=false){
 auto before=memory(x.minds[a],s);auto w0=pin(x.w->save()),c0=pin(x.channel->save());auto id=x.next_msg[a]++;U token=x.minds[a].job_object();auto q=x.channel->ask(a,id,token,cut(x));bool change=q.accepted?x.minds[a].accept_ask(q):x.minds[a].deny_ask(q);if(q.accepted)ck(change,"actual admitted ask must consume once");
 message_row(j,s,x,arm,a,"ASK",id,q,before,c0,w0,change,",\"asked_token\":"+std::to_string(token));
 if(control_replay&&q.accepted){
  auto m=x.minds[a].save();auto c=x.channel->save();auto h=memory(x.minds[a],s);
  auto dup=x.channel->ask(a,id,token,cut(x));message_row(j,s,x,arm,a,"ASK_EXACT_REPLAY",id,dup,h,pin(c),w0,false,",\"asked_token\":"+std::to_string(token));
  U altered=s.objects[0]==token?s.objects[1]:s.objects[0];auto con=x.channel->ask(a,id,altered,cut(x));message_row(j,s,x,arm,a,"ASK_ALTERED_REPLAY",id,con,h,pin(c),w0,false,",\"asked_token\":"+std::to_string(altered));
  bool ok=!dup.accepted&&dup.code==MessageCode::Duplicate&&!con.accepted&&con.code==MessageCode::Conflict&&c==x.channel->save()&&m==x.minds[a].save();j.row("control_summary",s.id,arm,",\"name\":\"REPLAY_CONFLICT\",\"status\":"+qs(ok?"PASS":"FAIL"));
 }
 return q;
}
bool take_response(Journal&j,const Spec&s,Life&x,const std::string&arm,bool normal_capture){
 int a=x.scheduler->next();auto before=memory(x.minds[a],s);auto w0=pin(x.w->save()),c0=pin(x.channel->save());auto r=x.channel->take_response(a,cut(x));bool diff=false,change=false;
 if(r.accepted){if(r.packet.kind==MessageKind::REPORT_PLACEMENT)diff=x.minds[a].content_choice_differs(r);change=x.minds[a].receive(r);ck(change,"actual response not consumed");x.received=true;}
 else if(r.code==MessageCode::Expired){change=x.minds[a].expire(r);x.received=change;}
 if(normal_capture&&diff&&clue(x.minds[a])&&x.captured[a])x.pair_ready[a]=true;
 message_row(j,s,x,arm,a,"TAKE_RESPONSE",0,r,before,c0,w0,change,std::string(",\"pure_same_private_choice_differs\":")+tf(diff)+",\"actual_clue_unverified\":"+tf(clue(x.minds[a]))+",\"pair_ready\":"+tf(x.pair_ready[a]));
 return r.accepted&&clue(x.minds[a]);
}
bool take_ask(Journal&j,const Spec&s,Life&x,const std::string&arm){
 int a=x.scheduler->next();auto before=memory(x.minds[a],s);auto w0=pin(x.w->save()),c0=pin(x.channel->save());auto r=x.channel->take_ask(a,cut(x));bool change=false;
 if(r.accepted){change=x.minds[a].receive_ask(r);x.received=true;x.ask_taken=change;}
 message_row(j,s,x,arm,a,"TAKE_ASK",0,r,before,c0,w0,change);
 if(r.accepted&&!change){auto ch0=pin(x.channel->save());auto d=x.channel->decline(a,cut(x));message_row(j,s,x,arm,a,"DECLINE_UNBOUND_ASK",0,d,memory(x.minds[a],s),ch0,w0,false);}
 return x.ask_taken;
}
bool respond(Journal&j,const Spec&s,Life&x,const std::string&arm,bool ablate,bool capture){
 int a=x.scheduler->next(),to=1-a;auto original=x.minds[a].report();auto before=memory(x.minds[a],s);auto w0=pin(x.w->save()),c0=pin(x.channel->save());
 if(!original){auto r=x.channel->decline(a,cut(x));bool ch=x.minds[a].expire(r);message_row(j,s,x,arm,a,"DECLINE",0,r,before,c0,w0,ch);return false;}
 if(capture&&original->kind==MessageKind::REPORT_PLACEMENT&&!x.captured[to]){x.captured[to]=true;j.row("candidate_precontent",s.id,arm,",\"receiver\":"+std::to_string(to)+",\"sender\":"+std::to_string(a)+",\"actual_own_report_proposal\":"+msg(*original));snapshot(j,s,arm,x,4,to==0?"pair-A":"pair-B");}
 auto actual=*original;bool ablated=ablate&&actual.kind==MessageKind::REPORT_PLACEMENT;if(ablated){actual.kind=MessageKind::UNKNOWN;actual.dx=actual.dy=0;actual.historical=false;}
 U id=x.next_msg[a]++;auto r=x.channel->respond(a,id,actual,cut(x));bool change=r.accepted?x.minds[a].accept_report(r,ablated):x.minds[a].expire(r);
 if(r.accepted)ck(change,"actual report must be retained once");message_row(j,s,x,arm,a,"RESPOND",id,r,before,c0,w0,change,",\"own_generated_report\":"+msg(*original)+",\"actually_submitted\":"+msg(actual)+",\"intentional_ablation\":"+tf(ablated));
 if(r.accepted){signal(j,s,x,arm,ablated?"UNKNOWN_ABLATION":actual.kind==MessageKind::REPORT_PLACEMENT?"REPORT_PLACEMENT":"ACTUAL_UNKNOWN");return true;}return false;
}
bool opportunity(Journal&j,const Spec&s,Life&x,const std::string&arm,bool messaging,bool normal_capture=false,bool pause=false,int ablate_receiver=-1,bool* alt_used=nullptr){
 int a=x.scheduler->next();if(!x.ready)observe_turn(j,s,x,arm);
 if(messaging){
  if(!x.received&&(x.channel->report_pending_for(a)||(x.minds[a].communication().ask_accepted&&!x.minds[a].communication().response_received&&x.minds[a].clue().state==gnle28::ClueState::AWAITING))){
   bool unverified=take_response(j,s,x,arm,normal_capture);if(pause&&unverified&&!x.paused){x.paused=true;x.paused_actor=a;j.row("actual_unverified_cut",s.id,arm,",\"actor\":"+std::to_string(a)+",\"private\":"+memory(x.minds[a],s)+",\"schedule\":"+sched(*x.scheduler)+",\"contact\":"+contact(*x.channel));return false;}
  }
  if(x.ask_taken||x.channel->request_pending_for(a)||x.channel->response_due_for(a)){
   if(!x.ask_taken&&x.channel->request_pending_for(a))take_ask(j,s,x,arm);
   if(x.ask_taken){bool local=alt_used&&!*alt_used&&ablate_receiver==1-a;bool ablate=arm=="C1"||local;bool acted=respond(j,s,x,arm,ablate,normal_capture);if(local&&acted)*alt_used=true;if(acted)return true;}
  }
 }
 auto before=memory(x.minds[a],s);auto d=x.minds[a].next(messaging);auto choice=[&](const std::string&b0){j.row("choice",s.id,arm,",\"actor\":"+std::to_string(a)+",\"observation\":"+obs(x.minds[a].current())+",\"memory_before\":"+b0+",\"memory_after\":"+memory(x.minds[a],s)+",\"reason\":"+qs(d.reason)+",\"action\":"+(d.action?std::to_string(int(*d.action)):"null")+",\"ask\":"+tf(d.ask)+",\"has_target\":"+tf(d.has_target)+",\"target\":"+xy(d.target)+",\"searching\":"+tf(d.searching));};choice(before);
 if(d.ask){ck(messaging&&!d.action,"ASK excludes motor");auto r=send_ask(j,s,x,arm,a);if(r.accepted){signal(j,s,x,arm,"ASK_LOCATION");return true;}before=memory(x.minds[a],s);d=x.minds[a].next(false);ck(!d.ask,"no repeating rejected ask");choice(before);}
 std::optional<Request> r;if(d.action)r=proposal(x,a,*d.action);settle(j,s,x,arm,r,d.reason);return true;
}
void stoprow(Journal&j,const Spec&s,Life&x,const std::string&arm,const std::string&reason){j.row("stage_end",s.id,arm,",\"reason\":"+qs(reason)+",\"minds\":"+both(x,s)+",\"schedule\":"+sched(*x.scheduler)+",\"contact\":"+contact(*x.channel)+",\"world\":"+audit(x.w->audit())+flags(x));}
void loop(Journal&j,const Spec&s,Life&x,const std::string&arm,bool mid,bool messaging,bool capture=false,bool allow_pause=false,int ablate_receiver=-1){
 bool alt=false;bool paused_now=false;while(!x.scheduler->quiescent()&&!x.scheduler->cap_reached()&&x.w->audit().paid<128){if(!opportunity(j,s,x,arm,messaging,capture,allow_pause,ablate_receiver,&alt)){paused_now=true;break;}auto a=x.w->audit();if(mid&&a.bodies[0].step>=2&&a.bodies[1].step>=2){x.mid_ok=true;break;}}
 stoprow(j,s,x,arm,paused_now?"ACTUAL_UNVERIFIED_PAUSE":mid&&x.mid_ok?"FIRST_QUALIFIED_MIDCUT":x.scheduler->quiescent()?"ACTUAL_QUIESCENT":x.w->audit().paid>=128?"WORLD_STEP_CAP":"OPPORTUNITY_CAP");
}
void first(Journal&j,const Spec&s){auto z=geometry(s);auto x=born(s,z);birthrow(j,s,z,x,"FIRST");for(int a=0;a<2;++a)grant_first(j,s,x,a,s.objects[a],{z.dests[a].x-z.layout.start[a].x,z.dests[a].y-z.layout.start[a].y},"FIRST");loop(j,s,x,"FIRST",true,false);snapshot(j,s,"FIRST",x,1,"mid");}

void second(Journal&j,const Spec&s){auto x=reopen(j,s,"FIRST",1,"mid");loop(j,s,x,"FIRST",false,false);snapshot(j,s,"FIRST",x,2,"first");}
void new_goals(Journal&j,const Spec&s,Life&x,const std::string&arm){
 if(x.scheduler->cap_reached()||x.w->audit().paid>=128){j.row("bounded_no_second",s.id,arm,",\"reason\":\"BOUNDARY_CAP\",\"no_new_demand\":true");return;}
 for(int i=0;i<2;++i)grant_second(j,s,x,i,arm);
 if(x.scheduler->quiescent())for(int i=0;i<2;++i)if(x.new_demand[i]){auto before=sched(*x.scheduler);bool ok=x.scheduler->wake(i,gnle28::WakeReason::NewDemand);ck(ok,"wake genuine later demand");j.row("wake",s.id,arm,",\"actor\":"+std::to_string(i)+",\"reason\":\"NEW_DEMAND\",\"before\":"+before+",\"after\":"+sched(*x.scheduler));break;}
}
void third(Journal&j,const Spec&s){for(const std::string arm:{"C0","C1","C2"}){auto x=reopen(j,s,arm,2,"first");new_goals(j,s,x,arm);bool c2=arm=="C2";loop(j,s,x,arm,false,arm!="C0",c2,c2);snapshot(j,s,arm,x,c2&&x.paused?3:5,c2&&x.paused?"C2-pause":arm+"-final");}}
void fourth(Journal&j,const Spec&s){
 std::array<bool,2> pairs{};auto f=path(j.dir,s.id,"C2-pause");
 if(std::ifstream(f).good()){
  auto x=reopen(j,s,"C2",3,"C2-pause");ck(x.paused&&x.paused_actor>=0&&x.scheduler->next()==x.paused_actor&&x.received&&clue(x.minds[x.paused_actor]),"actual unverified continuation cut");j.row("actual_resume_unverified",s.id,"C2",",\"actor\":"+std::to_string(x.paused_actor)+",\"private\":"+memory(x.minds[x.paused_actor],s)+",\"schedule\":"+sched(*x.scheduler)+",\"contact\":"+contact(*x.channel));
  loop(j,s,x,"C2",false,true,true,false);snapshot(j,s,"C2",x,5,"C2-final");pairs=x.pair_ready;
 }else{auto v=readfile(path(j.dir,s.id,"C2-final"));size_t k=8+16*8;for(bool&p:pairs)p=bool(pop(v,k));j.row("no_natural_unverified_resume",s.id,"C2",",\"original_final_pin\":"+std::to_string(pin(v))+",\"status\":\"UNVERIFIED_NO_NATURAL_CUT\"");}
 for(int i=0;i<2;++i)if(pairs[i]){auto arm=i==0?"C1A":"C1B";auto x=reopen(j,s,arm,4,i==0?"pair-A":"pair-B");ck(x.ready&&x.ask_taken&&x.scheduler->next()==1-i,"actual precontent same-cut comparison");j.row("content_ablation",s.id,arm,",\"receiver\":"+std::to_string(i)+",\"sender\":"+std::to_string(1-i)+",\"before\":"+both(x,s)+",\"world\":"+audit(x.w->audit())+",\"contact\":"+contact(*x.channel)+",\"schedule\":"+sched(*x.scheduler));loop(j,s,x,arm,false,true,false,false,i);snapshot(j,s,arm,x,5,std::string(arm)+"-final");}
}

bool peer_visible(const Obs&o){return std::count_if(o.cells.begin(),o.cells.end(),[](const Cell&c){return c.wall==0&&c.peer==1;})==1;}
void ctl_summary(Journal&j,const Spec&s,const char*name,const char*status){j.row("control_summary",s.id,"CONTROL",",\"name\":"+qs(name)+",\"status\":"+qs(status));}
void controls(Journal&j,const Spec&s){
 auto z=geometry(s);auto x=born(s,z);birthrow(j,s,z,x,"CONTROL");
 if(s.id==11){
  for(int a=0;a<2;++a)grant_first(j,s,x,a,s.objects[a],{z.dests[a].x-z.layout.start[a].x,z.dests[a].y-z.layout.start[a].y},"CONTROL");
  loop(j,s,x,"CONTROL",false,false);new_goals(j,s,x,"CONTROL");
  if(!x.scheduler->cap_reached()&&!x.scheduler->quiescent()&&x.w->audit().paid<128){
   int a=x.scheduler->next();observe_turn(j,s,x,"CONTROL");auto u=x.w->port(s.owners[0]).observe(),v=x.w->port(s.owners[1]).observe();
   if(x.minds[a].job_active()&&x.minds[a].job_kind()==gnle28::Kind::FIND&&(!peer_visible(u)||!peer_visible(v))){
    auto before=memory(x.minds[a],s);auto m=x.minds[a].save(),ch=x.channel->save();U w0=pin(x.w->save()),id=x.next_msg[a]++,token=x.minds[a].job_object();auto r=x.channel->ask(a,id,token,cut(x));message_row(j,s,x,"CONTROL",a,"NO_CONTACT_CONTROL_ASK",id,r,before,pin(ch),w0,false,",\"asked_token\":"+std::to_string(token));
    bool ok=!r.accepted&&r.code==MessageCode::NoContact&&m==x.minds[a].save()&&ch==x.channel->save()&&pin(x.w->save())==w0;
    ctl_summary(j,s,"NO_CONTACT",ok?"PASS":"FAIL");
   }else ctl_summary(j,s,"NO_CONTACT","UNVERIFIED_NO_NATURAL_CUT");
  }else ctl_summary(j,s,"NO_CONTACT","UNVERIFIED_NO_NATURAL_CUT");
  snapshot(j,s,"CONTROL",x,6,"control-final");return;
 }
 // ID9/10: B genuinely relocates its own token2. A initially has no typed
 // placement, and does not move while B works. The fixed dedicated controls
 // may then exercise actual A Pick/Turn; these are never formal actor motors.
 grant_first(j,s,x,1,s.objects[1],{z.dests[1].x-z.layout.start[1].x,z.dests[1].y-z.layout.start[1].y},"CONTROL");
 while(!x.scheduler->quiescent()&&!x.scheduler->cap_reached()&&x.w->audit().paid<128&&!x.minds[1].job_done())opportunity(j,s,x,"CONTROL",false);
 if(!x.minds[1].job_success()||x.scheduler->next()!=0||x.scheduler->quiescent()){ctl_summary(j,s,s.id==9?"NO_PRIOR_PLACEMENT_UNKNOWN":"CONTACT_EXPIRY","UNVERIFIED_NO_NATURAL_PRIOR_COMPLETION");snapshot(j,s,"CONTROL",x,6,"control-final");return;}
 observe_turn(j,s,x,"CONTROL");auto pick=settle(j,s,x,"CONTROL",proposal(x,0,A::Pick),"ACTUAL_CONTROL_A_PICK_WITHOUT_PLACEMENT");
 if(!pick||!pick->accepted||pick->picked_id!=s.objects[0]){ctl_summary(j,s,s.id==9?"NO_PRIOR_PLACEMENT_UNKNOWN":"CONTACT_EXPIRY","UNVERIFIED_NO_ACTUAL_PICK");snapshot(j,s,"CONTROL",x,6,"control-final");return;}
 grant_second(j,s,x,1,"CONTROL");observe_turn(j,s,x,"CONTROL");
 if(!x.minds[1].job_active()||!x.minds[1].can_ask()||!x.channel->contact_available(cut(x))){ctl_summary(j,s,s.id==9?"NO_PRIOR_PLACEMENT_UNKNOWN":"CONTACT_EXPIRY","UNVERIFIED_NO_LAWFUL_CONTROL_ASK");snapshot(j,s,"CONTROL",x,6,"control-final");return;}
 auto b0=memory(x.minds[1],s);auto d=x.minds[1].next(true);ck(d.ask&&!d.action,"control actual own ASK decision");j.row("choice",s.id,"CONTROL",",\"actor\":1,\"observation\":"+obs(x.minds[1].current())+",\"memory_before\":"+b0+",\"memory_after\":"+memory(x.minds[1],s)+",\"reason\":"+qs(d.reason)+",\"action\":null,\"ask\":true,\"has_target\":"+tf(d.has_target)+",\"target\":"+xy(d.target)+",\"searching\":"+tf(d.searching));auto q=send_ask(j,s,x,"CONTROL",1,s.id==9);
 if(!q.accepted){ctl_summary(j,s,s.id==9?"NO_PRIOR_PLACEMENT_UNKNOWN":"CONTACT_EXPIRY","FAIL");snapshot(j,s,"CONTROL",x,6,"control-final");return;}
 signal(j,s,x,"CONTROL","ACTUAL_CONTROL_ASK");
 if(s.id==9){
  opportunity(j,s,x,"CONTROL",true);
  auto a=x.channel->audit().records[1];bool u=a.reply_id&&a.reply.kind==MessageKind::UNKNOWN&&x.minds[0].job_count()==0&&x.minds[0].communication().report_evidence==0;
  if(x.scheduler->next()==1&&!x.scheduler->quiescent())opportunity(j,s,x,"CONTROL",true);
  ctl_summary(j,s,"NO_PRIOR_PLACEMENT_UNKNOWN",u?"PASS":"FAIL");
 }else{
  observe_turn(j,s,x,"CONTROL");auto b=x.w->audit();auto turn=settle(j,s,x,"CONTROL",proposal(x,0,A::Left),"ACTUAL_CONTACT_BREAK_TURN");
  observe_turn(j,s,x,"CONTROL");auto ch=x.channel->save();auto m=memory(x.minds[1],s);auto w0=pin(x.w->save());auto e=x.channel->expire(1,cut(x));bool changed=x.minds[1].expire(e);x.received=changed;
  message_row(j,s,x,"CONTROL",1,"EXPIRE_AFTER_ACTUAL_CONTACT_CHANGE",0,e,m,pin(ch),w0,changed);
  bool ok=turn&&turn->accepted&&b.bodies[0].dir!=x.w->audit().bodies[0].dir&&!e.accepted&&e.code==MessageCode::Expired&&changed&&x.channel->audit().records[1].reply_id==0;
  ctl_summary(j,s,"CONTACT_EXPIRY",ok?"PASS":"FAIL");
  opportunity(j,s,x,"CONTROL",true);
 }
 snapshot(j,s,"CONTROL",x,6,"control-final");
}

void predecessor(Journal&j,const std::string&ph){std::ifstream f(j.dir+"/"+ph+".done");int p=0;U seq=0;int n=0;ck(bool(f>>p>>seq>>n)&&p>0&&p!=getpid(),"missing predecessor");errno=0;ck(kill(p,0)==-1&&errno==ESRCH,"prior process not proven exited");j.row("predecessor",0,"ADMIN",",\"old_phase\":"+qs(ph)+",\"old_pid\":"+std::to_string(p)+",\"old_seq\":"+std::to_string(seq)+",\"old_attempts\":"+std::to_string(n)+",\"exited\":true");}
}
int main(int argc,char**argv){try{ck(argc==4,"usage runner p1|p2|p3|p4 INPUT.tsv raw_dir");std::string p=argv[1];ck(p=="p1"||p=="p2"||p=="p3"||p=="p4","phase");auto s=specs(argv[2]);Journal j(argv[3],p);
 if(p=="p1")for(int i=0;i<8;++i)first(j,s[i]);
 if(p=="p2"){predecessor(j,"p1");for(int i=0;i<8;++i)second(j,s[i]);}
 if(p=="p3"){predecessor(j,"p1");predecessor(j,"p2");for(int i=0;i<8;++i)third(j,s[i]);for(int i=8;i<11;++i)controls(j,s[i]);}
 if(p=="p4"){predecessor(j,"p1");predecessor(j,"p2");predecessor(j,"p3");for(int i=0;i<8;++i)fourth(j,s[i]);}
 j.row("end",0,"ADMIN",",\"attempts\":"+std::to_string(j.attempts));j.done();return 0;
 }catch(const std::exception&e){std::cerr<<"GNLE28B stop: "<<e.what()<<'\n';return 1;}}

