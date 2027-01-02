// GNLE23-B1: one actual native body per branch, actual receipt evidence only.
#include "paid_body.hpp"
#include "guided_life.hpp"
#include "../../growth_23/eval_io21.hpp"
#include "../../guided_preview_01/valid_label.hpp"
#include <array>
#include <iostream>
#include <map>
#include <tuple>
namespace eng23 {
using namespace eval21;
using B=gnle23b1::PaidBody; using G=gnle23b1::Guided;
using A=gnle::Action;using P=gnle8::Point;using Paid=gnle21::Paid;
constexpr U world(int id){return 260000U+U(id);}
const char* bit(bool b){return b?"true":"false";}
std::string js(const std::string&s){std::ostringstream o;o<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')o<<'\\'<<char(c);else if(c<32)o<<' ';else o<<char(c);}o<<'"';return o.str();}
std::string mark(int id,int arm){return ",\"id\":"+std::to_string(id)+",\"arm\":"+std::to_string(arm);}
std::string xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
U pin(const Bytes& b){return gnle7::checksum(b);}
U mix(U v){v=(v^(v>>30))*0xbf58476d1ce4e5b9ULL;v=(v^(v>>27))*0x94d049bb133111ebULL;return v^(v>>31);}
U rank(U seed,U channel){return mix(seed^mix(0x9e3779b97f4a7c15ULL+channel));}
struct Case{int id;U seed;int target;};
std::vector<Case> maps(const fs::path& p){std::vector<Case> out;std::set<U> uniq;std::istringstream in(txt(p));std::string s;while(std::getline(in,s)){auto v=split(s);ck(v.size()==3&&out.size()<8,"map shape");U id=num(v[0]),seed=num(v[1]),t=num(v[2]);ck(id==out.size()+1&&seed>0&&seed<=UINT32_MAX&&uniq.insert(seed).second&&t==1+(id+1)%2,"map input");out.push_back({int(id),seed,int(t)});}ck(out.size()==8,"all eight blank owners");return out;}
std::vector<Case> remaining_maps(const fs::path& p){auto out=maps(p);out.erase(out.begin());ck(out.size()==7&&out.front().id==2&&out.back().id==8,"original unused owners O2-O8");return out;}
class Journal{
 fs::path dir_;std::ofstream out_;size_t bytes_=0,seq_=0;int phase_,paid_=0,attempts_=0,fee_=0;size_t private_=0,history_=0;
public:
 explicit Journal(fs::path p,int ph):dir_(std::move(p)),phase_(ph){Fd f(::open((dir_/("p"+std::to_string(ph)+".jsonl")).c_str(),O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600));ck(f.f>=0,"duplicate phase");out_.open(dir_/("p"+std::to_string(ph)+".jsonl"),std::ios::binary|std::ios::app);ck(bool(out_),"raw log");}
 const fs::path& dir()const{return dir_;}
 template<class...T>void row(const char*t,T&&...x){std::ostringstream s;s<<"{\"type\":"<<js(t)<<",\"phase\":"<<phase_<<",\"seq\":"<<++seq_<<",\"pid\":"<<::getpid();(s<<...<<x);s<<"}\n";auto r=s.str();bytes_+=r.size();ck(bytes_<=3u*1024*1024,"bounded raw phase");out_<<r<<std::flush;ck(bool(out_),"raw failed");}
 void prev(int n){auto v=split(txt(dir_/("p"+std::to_string(n)+".done"),256));ck(v.size()==4,"missing predecessor");U p=num(v[0]);ck(p>1&&p<=(U)std::numeric_limits<pid_t>::max()&&p!=U(::getpid()),"not fresh pid");int r=::kill(pid_t(p),0);ck(r<0&&errno==ESRCH,"old pid alive/reused");row("predecessor",",\"old_phase\":",n,",\"old_pid\":",p,",\"reaped\":true");}
 void receipt(const Paid&r){++attempts_;if(r.result.accepted){++paid_;fee_+=r.result.cost;}ck(attempts_<=2064,"phase motor budget");}
 void budget(size_t a,size_t h){ck(a<=65536&&h<=4096,"private/history+manager cap");private_=std::max(private_,a);history_=std::max(history_,h);}
 void close(){row("aggregate",",\"attempts\":",attempts_,",\"paid\":",paid_,",\"fee\":",fee_,",\"private_max\":",private_,",\"history_manager_max\":",history_);puts(dir_/("p"+std::to_string(phase_)+".done"),std::to_string(::getpid())+"\t"+std::to_string(attempts_)+"\t"+std::to_string(paid_)+"\t"+std::to_string(fee_));}
};
std::string obs(const gnle15::OwnObs&o){std::ostringstream s;s<<'['<<o.hand<<','<<o.front<<','<<o.wall<<','<<o.station<<','<<o.x<<','<<o.y<<']';return s.str();}
std::string physical(const gnle18::Body& b){const auto a=b.audit();std::ostringstream s;s<<"{\"r\":"<<a.r<<",\"s\":"<<a.s<<",\"d\":"<<a.d<<",\"step\":"<<a.step<<",\"remaining\":"<<b.view().remaining<<",\"x\":"<<a.x<<",\"y\":"<<a.y<<",\"dir\":"<<a.dir<<",\"hand\":"<<a.holding<<",\"draws\":"<<a.draws<<",\"terminal\":"<<bit(a.terminal)<<",\"guard\":"<<b.guard_for_recorder()<<",\"pin\":"<<pin(b.physical_bytes_for_recorder())<<'}';return s.str();}
std::string seen(const gnle18::Body&b){auto a=b.scene();std::ostringstream s;s<<"{\"seen\":["<<a.object_seen[0]<<','<<a.object_seen[1]<<"],\"objects\":["<<xy(a.object[0])<<','<<xy(a.object[1])<<"],\"local\":"<<xy(a.body)<<'}';return s.str();}
const char* code(gnle18::Code c){switch(c){case gnle18::Code::Paid:return "PAID";case gnle18::Code::Resource:return "RESOURCE";case gnle18::Code::Illegal:return "ILLEGAL";case gnle18::Code::Stale:return "STALE";case gnle18::Code::Blocked:return "BLOCKED";}throw std::runtime_error("unknown native result");}
void conserved(const gnle18::Body&b){auto a=b.audit();ck(a.r>=0&&a.r<=128&&a.s>=0&&a.s<=64&&a.d==a.cost&&a.r+a.s+a.d==192&&a.step>=0&&a.step<=128&&a.draws>=0&&a.draws<=1,"native accounting");}
Paid motor(Journal&j,int id,int arm,B&b,A op,const char*ctx){
 const auto&v=b.body();ck(id>=2&&id<=8,"only unused O2-O8 motors");conserved(v);const bool at_source=v.at_source();auto a=v.audit();auto bytes=v.physical_bytes_for_recorder();auto orig=v.save();const auto h=b.history().size();ck(!v.done()&&v.step()<128&&v.owner()==U(id)&&v.world()==world(id),"unavailable/foreign actual action");
 auto expect=v.commit(op);j.row("commit",mark(id,arm),",\"context\":",js(ctx),",\"action\":",int(op),",\"bind\":",expect.observation,",\"state\":",physical(v),",\"history_count\":",h);
 auto p=b.apply(op);j.receipt(p);const auto r=p.result;auto z=v.audit();conserved(v);ck(p.commit.owner==expect.owner&&p.commit.world==expect.world&&p.commit.step==expect.step&&p.commit.observation==expect.observation&&p.commit.action==op&&p.post_step==z.step,"receipt binding");
 if(r.accepted){ck(r.code==gnle18::Code::Paid&&r.cost>=1&&r.cost<=6&&z.step==a.step+1&&z.d==a.d+r.cost&&z.r==a.r-r.cost+r.q&&z.s==a.s-r.q&&r.total==z.d&&b.history().size()==h+1,"actual paid history/conservation");
  if(op==gnle18::Draw){int q=std::min({32,a.s,129-a.r});ck(at_source&&!a.holding&&r.cost==1&&q>1&&r.q==q&&z.draws==a.draws+1&&a.draws==0&&!r.picked&&!r.dropped&&!r.moved,"actual paid draw");}
  else ck(!r.q&&z.draws==a.draws,"ordinary paid action affected stock");
 }else{ck(r.code!=gnle18::Code::Paid&&!r.cost&&!r.q&&!r.moved&&!r.picked&&!r.dropped&&bytes==v.physical_bytes_for_recorder()&&h==b.history().size(),"denial changed physical/history");
  const auto&after=v.save();auto g0=orig[24];auto g1=after[24];const auto desired=r.code==gnle18::Code::Resource?1:(r.code==gnle18::Code::Illegal&&op==gnle18::Draw&&!v.done()?2:g0);
  ck(after.size()==orig.size()&&g1==desired&&std::equal(orig.begin(),orig.begin()+24,after.begin())&&std::equal(orig.begin()+26,orig.end()-8,after.begin()+26),"native refusal altered non-guard bytes");}
 j.row("receipt",mark(id,arm),",\"context\":",js(ctx),",\"action\":",int(op),",\"accepted\":",bit(r.accepted),",\"code\":",js(code(r.code)),",\"fee\":",r.cost,",\"q\":",r.q,",\"moved\":",bit(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"pre_obs\":",obs(p.pre),",\"post_obs\":",obs(p.post),",\"state\":",physical(v),",\"history_count\":",b.history().size());return p;
}
struct Parts{Bytes body,guide;};struct Owner{B b;G g;};
Parts image(const Owner&o){return {o.b.save(),o.g.save(o.b)};}
Bytes pack(int id,int arm,int step,const Parts&p){Bytes b={'G','N','2','3','B','1','J','1'};for(U x:{U(id),world(id),U(arm+1),U(step),U(p.body.size()),U(p.guide.size())})word(b,x);b.insert(b.end(),p.body.begin(),p.body.end());b.insert(b.end(),p.guide.begin(),p.guide.end());word(b,pin(b));ck(b.size()<=16384,"joint cap");return b;}
Parts unpack(const Bytes&b,int id,int arm,int step){const Bytes magic={'G','N','2','3','B','1','J','1'};ck(b.size()>=64&&b.size()<=16384&&std::equal(magic.begin(),magic.end(),b.begin()),"joint magic");size_t at=8;ck(grab(b,at)==U(id)&&grab(b,at)==world(id)&&grab(b,at)==U(arm+1)&&grab(b,at)==U(step),"joint identity/phase");auto n=grab(b,at),m=grab(b,at);ck(n&&m&&at+n+m+8==b.size(),"joint range");Parts p;p.body.assign(b.begin()+at,b.begin()+at+n);at+=n;p.guide.assign(b.begin()+at,b.begin()+at+m);at+=m;auto x=pin(Bytes(b.begin(),b.begin()+at));ck(grab(b,at)==x,"joint hash");return p;}
fs::path cut(const fs::path&d,int id,int arm,int stage){return d/("cut"+std::to_string(stage)+"-"+std::to_string(id)+"-"+std::to_string(arm+1)+".bin");}
std::string mind(const G&g){std::ostringstream s;s<<"{\"prepared\":"<<bit(g.prepared())<<",\"guided\":"<<bit(g.guided())<<",\"guide_complete\":"<<bit(g.guide_completed())<<",\"guide_reason\":"<<js(g.guide_reason())<<",\"target\":"<<g.guide_target()<<",\"dest\":"<<xy(g.guide_destination())<<",\"nodes\":"<<g.nodes()<<",\"hand_count\":"<<g.hand_count()<<",\"place_count\":"<<g.place_count()<<",\"named_done\":"<<bit(g.named_done())<<",\"named_success\":"<<bit(g.named_success())<<",\"hand_pin\":"<<pin(g.hand_bytes())<<",\"skill_pin\":"<<pin(g.skill_bytes())<<",\"place_pin\":"<<pin(g.place_bytes())<<'}';return s.str();}
std::string lifecycle(const B&b){std::ostringstream s;s<<"{\"phase\":"<<js(b.phase_name())<<",\"prefix_ok\":"<<bit(b.prefix_ok())<<",\"opportunity_used\":"<<bit(b.opportunity_used())<<",\"early_submitted\":"<<bit(b.early_submitted())<<",\"late_submitted\":"<<bit(b.late_submitted())<<",\"ready\":"<<bit(b.named_work_ready())<<",\"history_count\":"<<b.history().size()<<'}';return s.str();}
void budget(Journal&j,const Owner&o){j.budget(B::ActorBudget+o.g.private_bytes(),o.b.history_manager_bytes()+o.g.private_bytes());}
void record(Journal&j,const char*t,int id,int a,int st,const Owner&o,const Bytes&w){budget(j,o);j.row(t,mark(id,a),",\"stage\":",st,",\"size\":",w.size(),",\"pin\":",pin(w),",\"history_pin\":",pin(o.b.history().save()),",\"history_bytes\":",o.b.history().save().size(),",\"state\":",physical(o.b.body()),",\"life\":",lifecycle(o.b),",\"mind\":",mind(o.g));}
void save(Journal&j,int id,int a,int st,const Owner&o){auto w=pack(id,a,st,image(o));put(cut(j.dir(),id,a,st),w);record(j,"save",id,a,st,o,w);}
Owner restore(const Parts&p,int id){ck(id>=2&&id<=8,"only unused O2-O8 restore");auto b=B::restore(p.body,U(id),world(id));auto g=G::restore(p.guide,b);Owner o{std::move(b),std::move(g)};ck(image(o).body==p.body&&image(o).guide==p.guide,"exact canonical joint restore");return o;}
Owner reopen(Journal&j,int id,int a,int st){ck(id>=2&&id<=8,"only unused O2-O8 reopen");auto w=get(cut(j.dir(),id,a,st));auto o=restore(unpack(w,id,a,st),id);record(j,"reopen",id,a,st,o,w);return o;}
struct Candidate{bool early=false;gnle19::Estimate e;int minnet=0;};
Candidate early(const B&b){const auto&v=b.body();Candidate c;c.e=gnle19::estimate(v,b.evidence());auto&e=c.e;c.minnet=e.q_lo-e.upper-1;c.early=b.prefix_ok()&&!b.blocked()&&!v.done()&&!v.view().holding&&v.reserve()>0&&e.source&&e.route&&e.upper>=0&&v.reserve()>=e.upper+1&&v.view().remaining>=e.steps_hi+1&&e.q_lo>1&&c.minnet>0;return c;}
void window(Journal&j,int id,int arm,Owner&o,const char*ctx){while(auto a=o.b.next_window()){ck(*a==A::Forward||*a==A::Left||*a==A::Right||*a==gnle18::Draw,"nonmaintenance action");(void)motor(j,id,arm,o.b,*a,ctx);}}
struct Ticket{int id,arm,slot;P p;};
int signed_coord(const std::string&s){int p=0;auto r=std::from_chars(s.data(),s.data()+s.size(),p);ck(r.ec==std::errc{}&&r.ptr==s.data()+s.size()&&p>=-12&&p<=12,"public site coord");return p;}
std::vector<Ticket> tickets(const fs::path&p){std::vector<Ticket> t;std::istringstream s(txt(p));std::string line;std::set<std::tuple<int,int,int>> seen;while(std::getline(s,line)){auto v=split(line);ck(v.size()==5&&t.size()<28,"teacher packet");int i=int(num(v[0])),a=int(num(v[1])),n=int(num(v[2]));ck(i>=2&&i<=8&&a>=0&&a<=1&&n==(t.size()%2?2:1)&&seen.insert({i,a,n}).second,"teacher ordered slots");if(n==2)ck(t.back().id==i&&t.back().arm==a,"teacher pair");t.push_back({i,a,n,{signed_coord(v[3]),signed_coord(v[4])}});}ck(t.size()%2==0,"two actual observed sites");return t;}
bool cjk_label(const std::string&s){if(!guided01::label_ok(s)||s=="未知"||s=="未命名"||s=="未知地點")return false;unsigned count=0;for(size_t i=0;i<s.size();){unsigned a=static_cast<unsigned char>(s[i++]);if(a<0xe0)return false;unsigned n=a<0xf0?2:3;unsigned cp=a&(n==2?15:7);for(unsigned k=0;k<n;++k)cp=(cp<<6)|(static_cast<unsigned char>(s[i++])&63);if(!((cp>=0x3400&&cp<=0x4dbf)||(cp>=0x4e00&&cp<=0x9fff)||(cp>=0x20000&&cp<=0x2fa1f)||(cp>=0x30000&&cp<=0x323af)))return false;++count;}return count>=2&&count<=16;}
using Labels=std::map<std::tuple<int,int,int>,std::string>;
Labels names(const fs::path&p,const std::vector<Ticket>&t){Labels l;std::set<std::string>all;std::istringstream s(txt(p));std::string line;size_t n=0;while(std::getline(s,line)){auto v=split(line);ck(v.size()==4&&n<t.size(),"one teacher response");auto a=t[n++];ck(num(v[0])==U(a.id)&&num(v[1])==U(a.arm)&&num(v[2])==U(a.slot)&&cjk_label(v[3])&&all.insert(v[3]).second,"independent names only");l[{a.id,a.arm,a.slot}]=v[3];}ck(n==t.size(),"missing names");return l;}
std::uint32_t symbol(int id,int arm,int slot){return std::uint32_t(100+4*id+2*arm+slot);}
// Every branch is constructed sequentially from the common actual paid cut.
// No restoration is used as a second chance for a failed scout.
void phase1(Journal&j,const fs::path&input){
 auto all=remaining_maps(input);puts(j.dir()/"public.tsv",txt(input));std::ostringstream roster;
 for(auto c:all){const int i=c.id;Parts common;Candidate decision;U frozen_pin=0;{auto b=B::birth(c.seed,1,false,gnle3::law(0),U(i),world(i));auto g=G::birth(b);Owner o{std::move(b),std::move(g)};const auto&v=o.b.body();conserved(v);ck(v.step()==0&&v.reserve()==128&&v.at_source()&&o.b.history().size()==0,"not blank");
  j.row("birth",mark(i,-1),",\"world\":",world(i),",\"seed\":",c.seed,",\"target\":",c.target,",\"state\":",physical(v),",\"life\":",lifecycle(o.b));
  while(!v.done()&&!o.b.blocked()){auto a=v.scout();auto s=v.scene();if(!a&&!v.step()&&s.object_seen[0]&&s.object_seen[1])a=A::Right;if(!a)break;ck(*a==A::Forward||*a==A::Left||*a==A::Right,"native scout action");auto p=motor(j,i,-1,o.b,*a,"SCOUT");o.g.record_scout(p,o.b);if(!p.result.accepted)break;}
  ck(o.b.seal_exploration(),"scout cut");const bool lawful=o.b.prefix_ok()&&!v.done()&&!o.b.blocked()&&v.reserve()>0&&!v.view().holding;
  const std::array<int,4> cold{{3+int(rank(c.seed,1)&1),3+int(rank(c.seed,2)&1),3,3}};const auto sr=rank(c.seed,0);
  const bool prepared=lawful&&o.g.prepare_guide(o.b,c.target,sr,cold);decision=early(o.b);const auto&e=decision.e;
  j.row("common_cut",mark(i,-1),",\"lawful\":",bit(lawful),",\"prepared\":",bit(prepared),",\"early_certified\":",bit(prepared&&decision.early),",\"site_rank\":",sr,",\"cold\":[",cold[0],",",cold[1],"],\"target\":",c.target,",\"dest\":",prepared?xy(o.g.guide_destination()):"null",",\"ticket_pool_count\":",o.g.guide_pool_count(),",\"ticket_pin\":",o.g.guide_ticket_pin(),",\"lower\":",e.lower,",\"upper\":",e.upper,",\"steps_lo\":",e.steps_lo,",\"steps_hi\":",e.steps_hi,",\"q_lo\":",e.q_lo,",\"q_hi\":",e.q_hi,",\"stock_lo\":",e.stock_lo,",\"minnet_old\":",decision.minnet,",\"guide_min2_clock\":",bit(v.view().remaining>=e.steps_hi+3),",\"state\":",physical(v),",\"life\":",lifecycle(o.b),",\"scene\":",seen(v));
  // Never manufacture a guide or regrant to an unsuccessful Scout.
  if(!prepared){(void)o.b.finish_failed();save(j,i,-1,0,o);roster<<i<<"\t0\t0\n";continue;}
  save(j,i,-1,0,o);common=image(o);frozen_pin=o.g.guide_ticket_pin();}bool usable[2]={false,false};
  for(int a=0;a<=(decision.early?1:0);++a){auto z=restore(common,i);const auto start=z.b.body().audit();const auto frozen=z.g.guide_destination();const auto before=z.g.skill_bytes();ck(z.b.open_early(a==1),"early gate");window(j,i,a,z,"EARLY");ck(z.b.finish_early(),"early seal");const auto end=z.b.body().audit();ck(z.g.guide_destination().x==frozen.x&&z.g.guide_destination().y==frozen.y&&z.g.guide_ticket_pin()==frozen_pin&&z.g.skill_bytes()==before,"early motor changed task or skill");
   const bool ok=z.b.guiding()&&!z.b.blocked()&&!z.b.body().done()&&z.b.body().reserve()>0&&!z.b.body().view().holding;usable[a]=ok;
   j.row("early_end",mark(i,a),",\"affirmative\":",bit(a==1),",\"usable\":",bit(ok),",\"fee\":",end.d-start.d,",\"steps\":",end.step-start.step,",\"q\":",start.s-end.s,",\"net\":",end.r-start.r,",\"state\":",physical(z.b.body()),",\"life\":",lifecycle(z.b));
   if(!ok)(void)z.b.finish_failed();save(j,i,a,1,z);
  }
  roster<<i<<'\t'<<int(usable[0])<<'\t'<<int(usable[1])<<'\n';
 }
 puts(j.dir()/"PRE_GUIDE.tsv",roster.str());
}
using Roster=std::array<std::array<bool,2>,9>;
Roster roster(const fs::path&p){Roster r{};std::istringstream s(txt(p));std::string line;int i=1;while(std::getline(s,line)){auto v=split(line);ck(v.size()==3&&++i<=8&&num(v[0])==U(i)&&num(v[1])<=1&&num(v[2])<=1,"roster shape");r[i][0]=num(v[1])!=0;r[i][1]=num(v[2])!=0;}ck(i==8,"seven consecutive unused owner roster rows O2-O8");return r;}
void phase2(Journal&j){
 j.prev(1);auto all=remaining_maps(j.dir()/"public.tsv");auto r=roster(j.dir()/"PRE_GUIDE.tsv");std::ostringstream out,skill_roster,packet;
 for(auto c:all){const int i=c.id;bool ok[2]={false,false},skill_ready[2]={false,false};for(int a:{0,1}){if(!r[i][a])continue;
  auto o=reopen(j,i,a,1);const auto&v=o.b.body();const auto frozen=o.g.guide_destination();ck(o.b.guiding()&&o.g.prepared()&&o.g.guide_target()==c.target,"invalid actual restored guide descriptor");
  bool grant=o.g.begin_guide(o.b);j.row("guide_grant",mark(i,a),",\"granted\":",bit(grant),",\"target\":",c.target,",\"dest\":",xy(frozen),",\"state\":",physical(v));
  if(grant){while(auto op=o.g.next_guide(o.b)){ck(int(*op)>=0&&int(*op)<=4,"guide extra motor");auto p=motor(j,i,a,o.b,*op,"GUIDE");o.g.guide_receipt(p,o.b);}ck(o.g.guide_done(),"unsettled guide");}
  ck(o.g.guide_destination().x==frozen.x&&o.g.guide_destination().y==frozen.y,"guide descriptor reselected");
  auto q=v.scene();bool phys=grant&&o.g.guide_completed(),learned=phys&&o.g.guided();skill_ready[a]=learned;if(phys)ck(!v.view().holding&&q.object_seen[c.target-1]&&q.object[c.target-1].x==frozen.x&&q.object[c.target-1].y==frozen.y,"false actual guide relocation");
  bool legacy_compatible=false; if(learned&&a==0){legacy_compatible=o.g.legacy_equivalent(o.b);ck(legacy_compatible,"new skill disagrees same actual legacy stream");}
  if(learned){ck(o.b.seal_guide(),"actual guide seal");ok[a]=o.g.seal_pair(o.b,rank(c.seed,3),rank(c.seed,4));}else (void)o.b.finish_failed();
  j.row("guide_end",mark(i,a),",\"granted\":",bit(grant),",\"physical_complete\":",bit(phys),",\"learned\":",bit(learned),",\"name_eligible\":",bit(ok[a]),",\"legacy_compatible\":",bit(legacy_compatible),",\"state\":",physical(v),",\"life\":",lifecycle(o.b),",\"mind\":",mind(o.g),",\"scene\":",seen(v));
  save(j,i,a,2,o);
  if(ok[a]){auto p=o.g.pair();ck(bool(p),"missing two actual observed site candidates");for(int n=0;n<2;++n)packet<<i<<'\t'<<a<<'\t'<<n+1<<'\t'<<p->at[n].x<<'\t'<<p->at[n].y<<'\n';}
 }out<<i<<'\t'<<int(ok[0])<<'\t'<<int(ok[1])<<'\n';skill_roster<<i<<'\t'<<int(skill_ready[0])<<'\t'<<int(skill_ready[1])<<'\n';}
 puts(j.dir()/"POST_GUIDE.tsv",out.str());puts(j.dir()/"POST_SKILL.tsv",skill_roster.str());puts(j.dir()/"TEACHER_PACKET.tsv",packet.str());j.row("teacher_packet_sealed",",\"declarations\":",tickets(j.dir()/"TEACHER_PACKET.tsv").size(),",\"paid_teacher_answers\":0");
}
void semantic_controls(Journal&,const Bytes&,int,int);
void phase3(Journal&j,const fs::path&namefile){
 j.prev(1);j.prev(2);auto all=remaining_maps(j.dir()/"public.tsv");auto r=roster(j.dir()/"POST_GUIDE.tsv");auto skills=roster(j.dir()/"POST_SKILL.tsv");auto ts=tickets(j.dir()/"TEACHER_PACKET.tsv");auto ns=names(namefile,ts);puts(j.dir()/"NAMES.tsv",txt(namefile));
 std::optional<std::tuple<int,int,Bytes>> tamper;
 for(auto c:all){int i=c.id;for(int a:{0,1}){if(!skills[i][a])continue;auto o=reopen(j,i,a,2);const auto&v=o.b.body();auto h=o.g.hand_bytes(),s=o.g.skill_bytes();auto p=o.g.pair();ck(o.g.guided()&&o.b.teaching(),"not actual postskill teaching cut");
  if(a==1&&v.audit().draws==1&&!tamper)tamper=std::make_tuple(i,a,get(cut(j.dir(),i,a,2)));
  if(!r[i][a]){ck(!p,"name eligibility mismatch");j.row("no_legal_name_pair",mark(i,a),",\"state\":",physical(v),",\"life\":",lifecycle(o.b));continue;}ck(bool(p),"missing actual teacher sites");
  for(int n=1;n<=2;++n){auto it=ns.find({i,a,n});ck(it!=ns.end(),"teacher pair incomplete");auto x=symbol(i,a,n);auto at=p->at[n-1];auto z=std::find_if(ts.begin(),ts.end(),[&](auto t){return t.id==i&&t.arm==a&&t.slot==n;});ck(z!=ts.end()&&z->p.x==at.x&&z->p.y==at.y,"teacher not same actual observed point");auto prior=o.b.save();auto result=o.g.teach(o.b,x,n-1);ck(result==gnle17::PlaceStatus::Added&&prior==o.b.save()&&h==o.g.hand_bytes()&&s==o.g.skill_bytes(),"teaching altered physical/skill");j.row("teach",mark(i,a),",\"slot\":",n,",\"symbol\":",x,",\"name\":",js(it->second),",\"point\":",xy(at),",\"paid\":0");}
  ck(o.g.place_count()==2,"two actual names");auto pbytes=o.g.place_bytes();const auto before=v.audit();auto est=gnle19::estimate(v,o.b.evidence());auto choice=gnle20::select_maintenance(v,o.b.evidence(),est,4,true);const bool ask=choice.seek||choice.draw_here;const bool consumed=o.b.opportunity_used();
  const bool transitioned=o.b.open_window(ask,true);ck(transitioned,"completed teaching did not formally settle");window(j,i,a,o,"LATE");const bool opened=o.b.late_window().opened;const auto after=v.audit();
  ck(h==o.g.hand_bytes()&&s==o.g.skill_bytes()&&pbytes==o.g.place_bytes(),"maintenance rewrote old skill/place");if(consumed)ck(before.step==after.step&&before.r==after.r&&before.s==after.s&&before.d==after.d&&!o.b.late_submitted(),"consumed early was regranted late");
  j.row("late_end",mark(i,a),",\"requested\":",bit(ask),",\"opened\":",bit(opened),",\"early_consumed\":",bit(consumed),",\"reason\":",js(choice.reason),",\"fee\":",after.d-before.d,",\"q\":",before.s-after.s,",\"state\":",physical(v),",\"life\":",lifecycle(o.b));
  // No formal task is presented to a blocked, terminal or otherwise unavailable body.
  bool grant=false,success=false;const int target=3-c.target;const auto name=symbol(i,a,1);const auto dest=p->at[0];
  if(o.b.named_work_ready()){
   auto g=o.g.resolve(o.b,target,name);ck(g&&g->token==target&&g->dest.x==dest.x&&g->dest.y==dest.y,"actual name binding");grant=o.g.begin_named(o.b,target,name);j.row("named_grant",mark(i,a),",\"granted\":",bit(grant),",\"target\":",target,",\"symbol\":",name,",\"dest\":",xy(dest),",\"state\":",physical(v));
   if(grant){while(auto op=o.g.next_named(o.b)){ck(int(*op)>=0&&int(*op)<=4,"named extra motor");auto rr=motor(j,i,a,o.b,*op,"NAMED");o.g.named_receipt(rr,o.b);}ck(o.g.named_done(),"unsettled named task");success=o.g.named_success();if(success){auto q=v.scene();ck(q.object_seen[target-1]&&q.object[target-1].x==dest.x&&q.object[target-1].y==dest.y&&!v.view().holding,"false named completion");}}
  }
  if(!o.b.final())ck(o.b.finish_named(),"named formal terminal");
  ck(h==o.g.hand_bytes()&&s==o.g.skill_bytes()&&pbytes==o.g.place_bytes(),"named use rewrote prior skill/place");j.row("named_end",mark(i,a),",\"granted\":",bit(grant),",\"success\":",bit(success),",\"reason\":",js(grant?o.g.named_reason():"BODY_NOT_AVAILABLE"),",\"target\":",target,",\"dest\":",xy(dest),",\"state\":",physical(v),",\"life\":",lifecycle(o.b),",\"mind\":",mind(o.g),",\"scene\":",seen(v));save(j,i,a,3,o);
 }}
 if(tamper){const auto&[id,arm,w]=*tamper;semantic_controls(j,w,id,arm);}else j.row("controls_unverified",",\"reason\":\"NO_ACTUAL_EARLY_DRAW_POSTSKILL_CHECKPOINT\"");
}
// Six independent corrupted COPIES of one naturally obtained exact postskill
// checkpoint. All ordinary checksums recomputed; no physics or recovery action.
struct Slice{size_t at,len;};
U le(const Bytes&b,size_t at,unsigned n){ck(n<=8&&at+n<=b.size(),"wire field");U x=0;for(unsigned i=0;i<n;++i)x|=U(b[at+i])<<(8*i);return x;}
void write_le(Bytes&b,size_t at,U x,unsigned n){ck(n<=8&&at+n<=b.size(),"wire field");for(unsigned i=0;i<n;++i)b[at+i]=std::uint8_t(x>>(8*i));}
void rehash(Bytes&b,size_t at,size_t n){ck(n>=8&&at+n<=b.size(),"wire hash range");write_le(b,at+n-8,pin(Bytes(b.begin()+at,b.begin()+at+n-8)),8);}
Slice sections(const Bytes&b,size_t&at){auto n=le(b,at,4);at+=4;ck(n>=8&&at+n<=b.size(),"nested wire");Slice x{at,size_t(n)};at+=n;return x;}
Slice find_section(const Bytes&b,const std::array<std::uint8_t,4>&magic){std::optional<Slice>found;for(size_t i=4;i+12<=b.size();++i)if(std::equal(magic.begin(),magic.end(),b.begin()+i)){U n=le(b,i-4,4);if(n>=12&&i+n<=b.size()&&le(b,i+n-8,8)==pin(Bytes(b.begin()+i,b.begin()+i+n-8))){ck(!found,"ambiguous nested section");found=Slice{i,size_t(n)};}}ck(bool(found),"missing actual nested section");return *found;}
void semantic_controls(Journal&j,const Bytes&w,int id,int arm){
 auto original=unpack(w,id,arm,2);unsigned actual_n=0;int draw_step=0;{auto active=restore(original,id);actual_n=active.b.history().size();for(unsigned i=0;i<actual_n;++i){auto e=active.b.history().at(i);if(e.action==gnle18::Draw)draw_step=e.step;}
 ck(draw_step>0&&active.g.guided()&&active.g.hand_count()>0&&active.b.early_submitted(),"unqualified actual semantic control source");}
 size_t pos=21;for(int k=0;k<3;++k)(void)sections(original.body,pos);auto hs=sections(original.body,pos);const size_t manager=pos;
 auto hand=find_section(original.guide,{'G','H','R','1'});auto skill=find_section(original.guide,{'G','S','R','1'});ck(original.guide[hand.at+22]>0&&original.guide[skill.at+25]>0,"real reference source");
 const auto original_file=cut(j.dir(),id,arm,2);const U original_pin=pin(w);
 auto check=[&](const char*name,Parts p,int wrong=0){Bytes t=pack(id,arm,2,p);if(wrong){write_le(t,8,U(id+1000),8);write_le(t,16,world(id)+1000,8);rehash(t,0,t.size());}ck(t!=w,"semantic copy unchanged");put(j.dir()/(std::string("tamper-")+name+".bin"),t);bool denied=false;std::string reason;
  try{auto x=restore(unpack(t,id,arm,2),id);(void)x;}catch(const std::exception&e){denied=true;reason=e.what();}
  ck(get(original_file)==w,"semantic control changed original");j.row("semantic_control",mark(id,arm),",\"name\":",js(name),",\"rejected\":",bit(denied),",\"reason\":",js(reason),",\"actual_draw_step\":",draw_step,",\"actual_history_count\":",actual_n,",\"copy_pin\":",pin(t),",\"original_pin\":",original_pin,",\"paid\":0,\"original_unchanged\":true");ck(denied,"semantic invalid checkpoint admitted");};
 {auto p=original;p.guide[skill.at+27]=std::uint8_t(actual_n+1);rehash(p.guide,skill.at,skill.len);rehash(p.guide,0,p.guide.size());check("NONEXISTENT_REF",std::move(p));}
 {auto p=original;p.guide[hand.at+23]=std::uint8_t(draw_step);rehash(p.guide,hand.at,hand.len);rehash(p.guide,0,p.guide.size());check("DRAW_AS_HAND_REF",std::move(p));}
 {auto p=original;ck(actual_n>1,"duplicate absolute step source");p.body[hs.at+22+14]=1;rehash(p.body,hs.at,hs.len);rehash(p.body,0,p.body.size());check("DUPLICATE_ABSOLUTE_STEP",std::move(p));}
 {auto p=original;auto& q=p.body[hs.at+22+14*(draw_step-1)+4];ck(q>1,"actual positive draw source");q=std::uint8_t(q-1);rehash(p.body,hs.at,hs.len);rehash(p.body,0,p.body.size());check("INCONSISTENT_Q",std::move(p));}
 {auto p=original;ck(p.body[manager+25]==1,"actual consumed early source");p.body[manager+25]=0;rehash(p.body,0,p.body.size());check("EARLY_AS_AVAILABLE_LATE",std::move(p));}
 check("WRONG_OWNER_WORLD",original,1);
}
} // namespace eng23
int main(int argc,char**argv){try{using namespace eng23;ck(argc>=3,"p1 MAPS RAW | p2 RAW | p3 NAMES RAW");std::string ph=argv[1];int stage=ph=="p1"?1:ph=="p2"?2:ph=="p3"?3:0;ck(stage>0&&argc==(stage==2?3:4),"phase args");Journal j(argv[argc-1],stage);if(stage==1)phase1(j,argv[2]);else if(stage==2)phase2(j);else phase3(j,argv[2]);j.close();return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
