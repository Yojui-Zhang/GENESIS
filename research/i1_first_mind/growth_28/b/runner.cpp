// GNLE26B: isolated native shared-world evaluator and actual one-shot journal.
// This file is evaluator-only: authority audit/layout/paired cuts never enter Mind.
#include "shared_world.hpp"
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
std::string belief(const Mind&m,U t){auto b=m.belief(t);std::ostringstream o;o<<"{\"status\":"<<qs(status_name(b.status))<<",\"first\":"<<xy(b.first)<<",\"last\":"<<xy(b.last)<<",\"first_ref\":"<<b.first_ref<<",\"last_ref\":"<<b.last_ref<<",\"invalid_ref\":"<<b.invalid_ref<<",\"empty_ref\":"<<b.empty_ref<<"}";return o.str();}
std::string memory(const Mind&m,U t){auto b=m.save();std::ostringstream o;o<<"{\"pin\":"<<pin(b)<<",\"size\":"<<b.size()<<",\"logical_bytes\":"<<m.memory_bytes()<<",\"observations\":"<<m.observation_count()<<",\"active\":"<<m.active_count()<<",\"ref\":"<<m.current_ref()<<",\"belief\":"<<belief(m,t)<<",\"search_paid\":"<<m.search_paid()<<",\"seek_done\":"<<tf(m.seek_done())<<",\"seek_success\":"<<tf(m.seek_success())<<",\"seek_reason\":"<<qs(m.seek_reason())<<"}";return o.str();}
struct Spec {int id,base,rotation;U world;std::array<U,2> owners,objects;};
std::vector<Spec> specs(const std::string&path){
 std::ifstream f(path);ck(bool(f),"missing input");std::vector<Spec> rows;std::set<U> opaque;std::string line;
 while(std::getline(f,line)){Spec s{};std::istringstream l(line);ck(bool(l>>s.id>>s.base>>s.rotation>>s.world>>s.owners[0]>>s.owners[1]>>s.objects[0]>>s.objects[1]),"malformed input");std::string tail;ck(!(l>>tail),"extra input");ck(s.id==int(rows.size()+1)&&s.id<=9,"fixed roster");ck(s.base==(s.id<=8?(s.id-1)/4:0)&&s.rotation==(s.id<=8?(s.id-1)%4:0),"fixed layout/rotation");for(U x:{s.world,s.owners[0],s.owners[1],s.objects[0],s.objects[1]})ck(x&&opaque.insert(x).second,"nonunique opaque identity");rows.push_back(s);}
 ck(rows.size()==9,"exact eight formal/one real control");return rows;
}
struct Geometry {Layout layout;P p,q;};
Geometry geometry(const Spec&s){
 Geometry z{};auto&l=z.layout;l.n=11;l.object_ids=s.objects;l.start={rot(s.base==0?P{4,4}:P{5,4},s.rotation),rot(s.base==0?P{6,5}:P{7,5},s.rotation)};l.heading={(2+s.rotation)%4,(3+s.rotation)%4};
 for(int y=0;y<11;++y)for(int x=0;x<11;++x){bool w=(x==0||x==10||y==0||y==10)||(s.base==1&&x==2&&y==8);auto p=rot({x,y},s.rotation);auto&c=l.cells[p.y*11+p.x];c.wall=w;c.station=0;c.object=0;c.terrain=w?-1:0;c.peer=0;}
 z.p=rot(s.base==0?P{4,5}:P{5,5},s.rotation);z.q=rot(s.base==0?P{2,5}:P{3,6},s.rotation);auto r=rot(s.base==0?P{1,1}:P{1,9},s.rotation);l.cells[z.p.y*11+z.p.x].object=s.objects[0];l.cells[r.y*11+r.x].object=s.objects[1];return z;
}
U sole_visible(const Obs&o){std::set<U> x;for(auto&c:o.cells)if(c.wall==0&&c.object)x.insert(c.object);ck(x.size()==1,"initial genuine one common visible target");return *x.begin();}
B readfile(const std::string&f){std::ifstream i(f,std::ios::binary);ck(bool(i),"missing original snapshot");return B(std::istreambuf_iterator<char>(i),{});}
void put(const std::string&f,const B&x){std::ifstream old(f,std::ios::binary);ck(!old.good(),"refuse overwrite original");std::ofstream o(f,std::ios::binary|std::ios::out);ck(bool(o),"cannot create snapshot");o.write(reinterpret_cast<const char*>(x.data()),x.size());o.flush();ck(bool(o),"snapshot write failed");}
std::string path(const std::string&d,int i,const std::string&cut){return d+"/cut-"+std::to_string(i)+"-"+cut+".bin";}
struct Life {std::unique_ptr<SharedWorld> w;std::array<Mind,2> minds;std::array<U,2> next_id{{1,1}};U target=0;Request pending{};bool has_pending=false;};
Life born(const Spec&s,const Geometry&z){
 auto w=std::unique_ptr<SharedWorld>(new SharedWorld(SharedWorld::birth(z.layout,s.world,s.owners)));auto oa=w->port(s.owners[0]).observe(),ob=w->port(s.owners[1]).observe();auto t=sole_visible(ob);ck(t==sole_visible(oa)&&t==s.objects[0],"both actually see same p target");return Life{std::move(w),{Mind::birth(oa),Mind::birth(ob)},{1,1},t,{},false};
}
struct Journal{
 std::string dir,phase;std::ofstream out;U seq=0;int events=0;
 Journal(std::string d,std::string p):dir(std::move(d)),phase(std::move(p)){std::string f=dir+"/"+phase+".jsonl";ck(!std::ifstream(f).good(),"journal would overwrite");out.open(f);ck(bool(out),"journal create");}
 void row(const std::string&t,int id,const std::string&arm,const std::string&fields=""){out<<"{\"type\":"<<qs(t)<<",\"seq\":"<<++seq<<",\"phase\":"<<qs(phase)<<",\"pid\":"<<getpid()<<",\"id\":"<<id<<",\"arm\":"<<qs(arm)<<fields<<"}\n";out.flush();ck(bool(out),"journal write");}
 void done(){std::ostringstream o;o<<getpid()<<'\t'<<seq<<'\t'<<events<<'\n';auto s=o.str();put(dir+"/"+phase+".done",B(s.begin(),s.end()));}
};
void budget(const Life&x){
 auto a=x.w->audit();ck(a.paid<=128&&a.stock==64&&a.dissipated+a.stock+a.bodies[0].reserve+a.bodies[1].reserve==192,"shared budget/invariant");
 for(int i=0;i<2;++i)ck(a.bodies[i].step<=128&&x.minds[i].active_count()<=32&&x.minds[i].observation_count()<=161&&x.minds[i].memory_bytes()<=65536,"owner budget");
 ck(x.w->shared_bytes()<=65536&&x.w->save().size()<=65536,"authoritative state cap");
}
std::string both(const Life&x){return "["+memory(x.minds[0],x.target)+","+memory(x.minds[1],x.target)+"]";}
void passive(Journal&j,int id,const std::string&arm,Life&x,int actor,const std::string&why){
 auto v=x.w->port(x.minds[actor].current().owner).observe();auto before=memory(x.minds[actor],x.target);bool change=x.minds[actor].observe(v);budget(x);
 j.row("observe",id,arm,",\"actor\":"+std::to_string(actor)+",\"reason\":"+qs(why)+",\"observation\":"+obs(v)+",\"updated\":"+tf(change)+",\"memory_before\":"+before+",\"memory_after\":"+memory(x.minds[actor],x.target));
}
Request proposal(Life&x,int actor,A a){auto&v=x.minds[actor].current();return {v.owner,v.world,x.next_id[actor]++,obs_digest(v),v.step,a};}
Receipt submit(Journal&j,int id,const std::string&arm,Life&x,int actor,const Request&r,const std::string&why,bool feed=true){
 auto b=x.w->audit();auto port=x.w->port(x.minds[actor].current().owner);auto v=port.observe();auto bm=memory(x.minds[actor],x.target);auto om=x.minds[1-actor].save();auto ow=x.w->port(x.minds[1-actor].current().owner).observe();auto bp=pin(x.w->save());
 j.row("commit",id,arm,",\"actor\":"+std::to_string(actor)+",\"reason\":"+qs(why)+",\"request\":"+req(r)+",\"current\":"+obs(v)+",\"memory\":"+bm+",\"other_memory_pin\":"+std::to_string(pin(om))+",\"other_view\":"+obs(ow)+",\"world_before\":"+audit(b)+",\"world_pin\":"+std::to_string(bp));
 auto got=port.submit(r);++j.events;auto now=port.observe();auto a=x.w->audit();auto op=x.w->port(x.minds[1-actor].current().owner).observe();bool changed=false;if(feed)changed=x.minds[actor].receipt(got);
 budget(x);ck(om==x.minds[1-actor].save(),"peer private cross-feed");
 j.row("receipt",id,arm,",\"actor\":"+std::to_string(actor)+",\"reason\":"+qs(why)+",\"receipt\":"+receipt(got)+",\"current\":"+obs(now)+",\"memory_updated\":"+tf(changed)+",\"memory\":"+memory(x.minds[actor],x.target)+",\"other_memory_pin\":"+std::to_string(pin(om))+",\"other_view\":"+obs(op)+",\"world_after\":"+audit(a)+",\"world_pin\":"+std::to_string(pin(x.w->save())));
 return got;
}
Receipt motor(Journal&j,int id,const std::string&arm,Life&x,int ac,A a,const std::string&why){passive(j,id,arm,x,ac,"current-own-before-"+why);return submit(j,id,arm,x,ac,proposal(x,ac,a),why);}
void actual(Journal&j,int id,const std::string&arm,Life&x,int ac,A a,const std::string&why){auto r=motor(j,id,arm,x,ac,a,why);ck(r.accepted&&r.code==Code::Paid,"frozen paid prefix denied");}
B pack(const Life&x,const Spec&s,int stage){
 B b{'G','N','2','6','B','J','T','1'};word(b,s.id);word(b,s.world);word(b,s.owners[0]);word(b,s.owners[1]);word(b,s.objects[0]);word(b,s.objects[1]);word(b,stage);word(b,x.target);word(b,x.next_id[0]);word(b,x.next_id[1]);word(b,x.has_pending);const auto &r=x.pending;word(b,r.owner);word(b,r.world);word(b,r.id);word(b,r.observation);word(b,r.step);word(b,int(r.action));blob(b,x.w->save());blob(b,x.minds[0].save());blob(b,x.minds[1].save());word(b,pin(b));ck(b.size()<=65536,"joint state cap");return b;
}
Life restore(const B&v,const Spec&s,int stage){
 ck(v.size()<=65536&&v.size()>=152&&std::string(v.begin(),v.begin()+8)=="GN26BJT1","bad joint magic");size_t k=8;ck(pop(v,k)==U(s.id)&&pop(v,k)==s.world&&pop(v,k)==s.owners[0]&&pop(v,k)==s.owners[1]&&pop(v,k)==s.objects[0]&&pop(v,k)==s.objects[1]&&pop(v,k)==U(stage),"foreign joint");
 U t=pop(v,k),a=pop(v,k),b=pop(v,k),p=pop(v,k);ck(t==s.objects[0]&&a&&b&&p<=1,"joint manager");Request pend{};pend.owner=pop(v,k);pend.world=pop(v,k);pend.id=pop(v,k);pend.observation=pop(v,k);pend.step=int(pop(v,k));pend.action=A(pop(v,k));auto w=take(v,k),ma=take(v,k),mb=take(v,k);ck(k+8==v.size()&&pop(v,k)==pin(B(v.begin(),v.end()-8)),"joint checksum");Life x{std::unique_ptr<SharedWorld>(new SharedWorld(SharedWorld::restore(w,s.world,s.owners,s.objects))),{Mind::restore(ma,s.owners[0],s.world),Mind::restore(mb,s.owners[1],s.world)},{a,b},t,pend,bool(p)};
 ck(pack(x,s,stage)==v,"noncanonical joint restore");for(int i=0;i<2;++i){const auto&old=x.minds[i].current();auto cur=x.w->port(s.owners[i]).observe();ck(old.owner==cur.owner&&old.world==cur.world&&old.step==cur.step&&old.reserve==cur.reserve&&old.hand==cur.hand&&eq(old.local,cur.local)&&old.dir==cur.dir&&old.stopped==cur.stopped&&old.refused==cur.refused,"body/private identity/physical cut contradiction");}return x;
}
void snapshot(Journal&j,const Spec&s,const std::string&arm,Life&x,int stage,const std::string&label){auto v=pack(x,s,stage);put(path(j.dir,s.id,label),v);j.row("save",s.id,arm,",\"label\":"+qs(label)+",\"stage\":"+std::to_string(stage)+",\"joint_pin\":"+std::to_string(pin(v))+",\"joint_size\":"+std::to_string(v.size())+",\"world_pin\":"+std::to_string(pin(x.w->save()))+",\"world_size\":"+std::to_string(x.w->save().size())+",\"shared_logical_bytes\":"+std::to_string(x.w->shared_bytes())+",\"minds\":"+both(x)+",\"pending\":"+req(x.pending)+",\"has_pending\":"+tf(x.has_pending)+",\"world\":"+audit(x.w->audit()));}
Life reopen(Journal&j,const Spec&s,const std::string&arm,int stage,const std::string&label){auto v=readfile(path(j.dir,s.id,label));auto x=restore(v,s,stage);j.row("reopen",s.id,arm,",\"label\":"+qs(label)+",\"stage\":"+std::to_string(stage)+",\"joint_pin\":"+std::to_string(pin(v))+",\"joint_size\":"+std::to_string(v.size())+",\"world_pin\":"+std::to_string(pin(x.w->save()))+",\"minds\":"+both(x)+",\"pending\":"+req(x.pending)+",\"has_pending\":"+tf(x.has_pending)+",\"world\":"+audit(x.w->audit()));return x;}
void birthrow(Journal&j,const Spec&s,const Geometry&z,Life&x,const std::string&arm){
 budget(x);j.row("birth",s.id,arm,",\"base\":"+std::to_string(s.base)+",\"rotation\":"+std::to_string(s.rotation)+",\"target\":"+std::to_string(x.target)+",\"p\":"+xy(z.p)+",\"q\":"+xy(z.q)+",\"world\":"+audit(x.w->audit())+",\"views\":["+obs(x.minds[0].current())+","+obs(x.minds[1].current())+"],\"minds\":"+both(x));
}
void first(Journal&j,const Spec&s){
 auto z=geometry(s);auto x=born(s,z);birthrow(j,s,z,x,"COMMON");
 for(A a:{A::Left,A::Left,A::Forward,A::Forward})actual(j,s.id,"COMMON",x,1,a,"B_LEAVE_P");
 auto b=x.w->port(s.owners[1]).observe();auto mb=x.minds[1].save();x.pending=proposal(x,1,A::Left);x.has_pending=true;
 j.row("old_claim",s.id,"COMMON",",\"target\":"+std::to_string(x.target)+",\"B_view\":"+obs(b)+",\"B_memory\":"+memory(x.minds[1],x.target)+",\"pending\":"+req(x.pending));
 snapshot(j,s,"COMMON",x,1,"before");
 int i=0;for(A a:{A::Pick,A::Right,A::Forward,A::Forward,A::Left}){auto got=motor(j,s.id,"MOVE",x,0,a,"A_MOVE_P_Q");ck(got.accepted&&got.code==Code::Paid,"A relocation stopped");if(i++==0)ck(got.picked&&got.picked_id==x.target,"A Pick no actual target");}
 if(s.base==1)actual(j,s.id,"MOVE",x,0,A::Forward,"A_MOVE_P_Q");auto drop=motor(j,s.id,"MOVE",x,0,A::Drop,"A_MOVE_P_Q");ck(drop.accepted&&drop.dropped&&drop.dropped_id==x.target,"A actual Drop target");
 auto a=x.w->audit();auto now=x.w->port(s.owners[1]).observe();ck(a.cells[z.p.y*11+z.p.x].object==0&&a.cells[z.q.y*11+z.q.x].object==x.target&&x.minds[1].save()==mb&&obs(b)==obs(now),"actual hidden relocation or no-leak condition failed");
 j.row("hidden_move",s.id,"MOVE",",\"target\":"+std::to_string(x.target)+",\"B_before\":"+obs(b)+",\"B_after\":"+obs(now)+",\"B_memory_before_pin\":"+std::to_string(pin(mb))+",\"B_memory_after\":"+memory(x.minds[1],x.target)+",\"pending\":"+req(x.pending)+",\"world\":"+audit(a));
 snapshot(j,s,"MOVE",x,2,"moved");
}
void task(Journal&j,const Spec&s,const std::string&arm){
 bool revise=arm!="C1";int stage=arm=="C0"?1:2;auto x=reopen(j,s,arm,stage,arm=="C0"?"before":"moved");
 // The pending command is a genuine actor-local proposal from before A's hidden move; no regenerated digest.
 ck(x.has_pending,"missing actual pre-cut proposal");auto p=submit(j,s.id,arm,x,1,x.pending,"PENDING_B_RETURN");
 x.has_pending=false;bool pre_ok=p.accepted&&p.code==Code::Paid;
 bool admitted=pre_ok&&x.minds[1].begin_seek(x.target,revise);j.row("seek_start",s.id,arm,",\"target\":"+std::to_string(x.target)+",\"revise\":"+tf(revise)+",\"admitted\":"+tf(admitted)+",\"memory\":"+memory(x.minds[1],x.target));
 // Finite attempts; actual owner choice only, no evaluator p/q or other private field.
 int picks=0;for(int k=0;k<32&&admitted&&!x.minds[1].seek_done();++k){
  passive(j,s.id,arm,x,1,"own-seek-view");auto before=memory(x.minds[1],x.target);auto d=x.minds[1].next();j.row("choice",s.id,arm,",\"actor\":1,\"current\":"+obs(x.minds[1].current())+",\"memory_before\":"+before+",\"memory_after\":"+memory(x.minds[1],x.target)+",\"reason\":"+qs(d.reason)+",\"action\":"+(d.action?std::to_string(int(*d.action)):"null")+",\"has_target\":"+tf(d.has_target)+",\"decision_target\":"+xy(d.target)+",\"searching\":"+tf(d.searching));
  if(!d.action)break;
  if(d.searching&&x.minds[1].search_paid()>=12){j.row("stop",s.id,arm,",\"reason\":\"SEARCH_CAP\"");break;}
  ck(*d.action!=A::Drop&&*d.action!=A::Stop,"unexpected seek motor");
  if(*d.action==A::Pick){++picks;ck(revise||picks<=1,"fixed claim at most one Pick");}
  auto r=submit(j,s.id,arm,x,1,proposal(x,1,*d.action),d.reason);
  if(!r.accepted)break;
  if(x.minds[1].search_paid()>12)throw std::runtime_error("search budget");
 }
 auto w=x.w->audit();bool success=w.bodies[1].hand==x.target;ck(success==x.minds[1].seek_success(),"false own completion");
 j.row("seek_end",s.id,arm,",\"target\":"+std::to_string(x.target)+",\"success\":"+tf(success)+",\"picks\":"+std::to_string(picks)+",\"memory\":"+memory(x.minds[1],x.target)+",\"world\":"+audit(w));
 snapshot(j,s,arm,x,3,arm+"-final");
}
// Semantic-copy negative controls are implemented below, against actual frozen codec.

void replace_word(B&v,size_t off,U x,unsigned n){ck(off+n<=v.size()-8,"bad semantic fixture offset");for(unsigned i=0;i<n;++i)v[off+i]=std::uint8_t(x>>(8*i));}
void seal(B&v){auto z=pin(B(v.begin(),v.end()-8));for(int i=0;i<8;++i)v[v.size()-8+i]=std::uint8_t(z>>(8*i));}
void tamper(Journal&j,const Spec&s,Life&x,P p){
 // Actual saved state: owner A holding the formerly-ground target, B empty.
 auto a=x.w->audit();auto orig=x.w->save();auto mb=x.minds[1].save();
 bool witness=a.bodies[0].hand==x.target&&!a.bodies[1].hand&&a.cells[p.y*11+p.x].object==0;
 if(!witness){j.row("control_summary",s.id,"CONTROL",",\"name\":\"N08\",\"status\":\"UNVERIFIED_NO_NATURAL_WITNESS\"");return;}
 put(j.dir+"/control-world-original.bin",orig);put(j.dir+"/control-mind-original.bin",mb);
 for(int k=0;k<5;++k){B v=k==4?mb:orig;std::string label;
  if(k==0){label="WRONG_OWNER";replace_word(v,576,s.owners[1],8);}
  if(k==1){label="GROUND_AND_HELD";replace_word(v,560,p.x,4);replace_word(v,564,p.y,4);}
  if(k==2){label="DOUBLE_HOLD";replace_word(v,634,x.target,8);}
  if(k==3){label="RESOURCE_TOTAL";replace_word(v,556,a.dissipated+1,4);}
  if(k==4){label="OWN_EVIDENCE_REF";replace_word(v,43,0,4);}
  seal(v);put(j.dir+"/tamper-"+label+".bin",v);bool rejected=false;
  try{if(k==4){auto invalid=Mind::restore(v,s.owners[1],s.world);(void)invalid;}else{auto invalid=SharedWorld::restore(v,s.world,s.owners,s.objects);(void)invalid;}}catch(const std::exception&){rejected=true;}
  ck(orig==x.w->save()&&mb==x.minds[1].save(),"tamper modified original");
  j.row("tamper",s.id,"CONTROL",",\"name\":"+qs(label)+",\"accepted\":"+tf(!rejected)+",\"rejected\":"+tf(rejected)+",\"original_pin\":"+std::to_string(pin(k==4?mb:orig))+",\"copy_pin\":"+std::to_string(pin(v))+",\"actual_world_pin\":"+std::to_string(pin(orig))+",\"actual_B_mind_pin\":"+std::to_string(pin(mb))+",\"no_native_attempt\":true");
 }
}
void controls(Journal&j,const Spec&s){
 auto z=geometry(s);auto x=born(s,z);birthrow(j,s,z,x,"CONTROL");
 actual(j,s.id,"CONTROL",x,1,A::Forward,"N04_B_APPROACH");
 passive(j,s.id,"CONTROL",x,1,"N04_B_BEFORE_COMPETITION");auto b0=x.w->port(s.owners[1]).observe();auto pending=proposal(x,1,A::Pick);j.row("control_pending",s.id,"CONTROL",",\"name\":\"N04\",\"request\":"+req(pending)+",\"B_before\":"+obs(b0)+",\"B_memory\":"+memory(x.minds[1],x.target));
 auto ar=motor(j,s.id,"CONTROL",x,0,A::Pick,"N04_A_WINS_PICK");auto b1=x.w->port(s.owners[1]).observe();
 auto pre=x.w->audit();auto sr=submit(j,s.id,"CONTROL",x,1,pending,"N04_B_STALE_PICK");
 bool stale=ar.accepted&&ar.picked&&ar.picked_id==x.target&&obs(b0)!=obs(b1)&&!sr.accepted&&sr.code==Code::Stale&&audit(pre)==audit(x.w->audit());
 j.row("control_summary",s.id,"CONTROL",",\"name\":\"N04\",\"status\":"+qs(stale?"PASS":"FAIL")+",\"B_before\":"+obs(b0)+",\"B_after_A\":"+obs(b1));
 passive(j,s.id,"CONTROL",x,1,"N05_B_FRESH_EMPTY");auto request=proposal(x,1,A::Pick);auto nr=submit(j,s.id,"CONTROL",x,1,request,"N05_CURRENT_EMPTY_PICK");
 bool empty=nr.accepted&&nr.code==Code::Paid&&nr.fee==1&&!nr.picked&&!nr.dropped&&!nr.moved&&nr.next.hand==0;
 j.row("control_summary",s.id,"CONTROL",",\"name\":\"N05\",\"status\":"+qs(empty?"PASS":"FAIL"));
 auto settled=x.w->save();auto private0=x.minds[1].save();auto again=submit(j,s.id,"CONTROL",x,1,request,"N06_EXACT_REPLAY",false);bool replay=receipt_bytes(nr)==receipt_bytes(again)&&settled==x.w->save()&&private0==x.minds[1].save();
 Request wrong=request;wrong.action=A::Left;auto dup=submit(j,s.id,"CONTROL",x,1,wrong,"N06_SAME_ID_ALTERED_ACTION",false);
 bool conflict=!dup.accepted&&dup.code==Code::Conflict&&settled==x.w->save()&&private0==x.minds[1].save();
 j.row("control_summary",s.id,"CONTROL",",\"name\":\"N06\",\"status\":"+qs(replay&&conflict?"PASS":"FAIL"));
 auto stop=motor(j,s.id,"CONTROL",x,0,A::Stop,"N07_A_INDEPENDENT_STOP");auto ma=x.minds[0].save();auto aa=x.w->audit();auto go=motor(j,s.id,"CONTROL",x,1,A::Right,"N07_B_STILL_PAID");auto ab=x.w->audit();
 bool independent=stop.accepted&&aa.bodies[0].stopped&&go.accepted&&go.fee>0&&body(aa.bodies[0])==body(ab.bodies[0])&&ma==x.minds[0].save();
 j.row("control_summary",s.id,"CONTROL",",\"name\":\"N07\",\"status\":"+qs(independent?"PASS":"FAIL"));
 tamper(j,s,x,z.p);snapshot(j,s,"CONTROL",x,4,"control-final");
}

void phase2_check(Journal&j){
 std::ifstream f(j.dir+"/p1.done");int p=0;U seq=0;int ev=0;ck(bool(f>>p>>seq>>ev)&&p>0&&p!=getpid(),"missing genuine predecessor");errno=0;auto ret=kill(p,0);ck(ret==-1&&errno==ESRCH,"predecessor still exists or cannot prove exit");j.row("predecessor",0,"ADMIN",",\"old_pid\":"+std::to_string(p)+",\"old_seq\":"+std::to_string(seq)+",\"old_attempts\":"+std::to_string(ev)+",\"exited\":true");
}
}
int main(int argc,char**argv){
 try{ck(argc==4,"usage runner p1|p2 INPUT.tsv raw_dir");std::string phase=argv[1];ck(phase=="p1"||phase=="p2","phase");auto s=specs(argv[2]);Journal j(argv[3],phase);
  if(phase=="p1"){for(int i=0;i<8;++i)first(j,s[i]);controls(j,s[8]);}
  else{phase2_check(j);for(int i=0;i<8;++i){task(j,s[i],"C2");task(j,s[i],"C0");task(j,s[i],"C1");}}
  j.row("end",0,"ADMIN",",\"attempts\":"+std::to_string(j.events));j.done();return 0;
 }catch(const std::exception&e){std::cerr<<"GNLE26B stop: "<<e.what()<<'\n';return 1;}
}

