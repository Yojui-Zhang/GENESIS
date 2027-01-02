// GNLE23-B2: one actual native body per branch, actual receipt evidence only.
#include "paid_body.hpp"
#include "guided_life.hpp"
#include "../../growth_23/eval_io21.hpp"
#include "../../guided_preview_01/valid_label.hpp"
#include <array>
#include <iostream>
#include <map>
#include <tuple>
namespace eng23b2 {
using namespace eval21;
using B=gnle23b2::PaidBody; using G=gnle23b2::Guided;
using A=gnle::Action;using P=gnle8::Point;using Paid=gnle21::Paid;
constexpr U world(int id){return 270000U+U(id);}
const char* bit(bool b){return b?"true":"false";}
std::string js(const std::string&s){std::ostringstream o;o<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')o<<'\\'<<char(c);else if(c<32)o<<' ';else o<<char(c);}o<<'"';return o.str();}
std::string mark(int id,int arm){return ",\"id\":"+std::to_string(id)+",\"arm\":"+std::to_string(arm);}
std::string xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
U pin(const Bytes& b){return gnle7::checksum(b);}
U mix(U v){v=(v^(v>>30))*0xbf58476d1ce4e5b9ULL;v=(v^(v>>27))*0x94d049bb133111ebULL;return v^(v>>31);}
U rank(U seed,U channel){return mix(seed^mix(0x9e3779b97f4a7c15ULL+channel));}
struct Case{int id;U seed;int target;};
std::vector<Case> maps(const fs::path& p){std::vector<Case> out;std::set<U> uniq;std::istringstream in(txt(p));std::string s;while(std::getline(in,s)){auto v=split(s);ck(v.size()==3&&out.size()<48,"map shape");U id=num(v[0]),seed=num(v[1]),t=num(v[2]);ck(id==out.size()+1&&seed>0&&seed<=UINT32_MAX&&uniq.insert(seed).second&&t==1+(id+1)%2,"map input");out.push_back({int(id),seed,int(t)});}ck(out.size()==48,"all 48 blank owners");return out;}
class Journal{
 fs::path dir_;std::ofstream out_;size_t bytes_=0,seq_=0;int phase_,paid_=0,attempts_=0,fee_=0;size_t private_=0,history_=0;
public:
 explicit Journal(fs::path p,int ph):dir_(std::move(p)),phase_(ph){Fd f(::open((dir_/("p"+std::to_string(ph)+".jsonl")).c_str(),O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600));ck(f.f>=0,"duplicate phase");out_.open(dir_/("p"+std::to_string(ph)+".jsonl"),std::ios::binary|std::ios::app);ck(bool(out_),"raw log");}
 const fs::path& dir()const{return dir_;}
 template<class...T>void row(const char*t,T&&...x){std::ostringstream s;s<<"{\"type\":"<<js(t)<<",\"phase\":"<<phase_<<",\"seq\":"<<++seq_<<",\"pid\":"<<::getpid();(s<<...<<x);s<<"}\n";auto r=s.str();bytes_+=r.size();ck(bytes_<=9u*1024*1024,"bounded raw phase");out_<<r<<std::flush;ck(bool(out_),"raw failed");}
 void prev(int n){auto v=split(txt(dir_/("p"+std::to_string(n)+".done"),256));ck(v.size()==4,"missing predecessor");U p=num(v[0]);ck(p>1&&p<=(U)std::numeric_limits<pid_t>::max()&&p!=U(::getpid()),"not fresh pid");int r=::kill(pid_t(p),0);ck(r<0&&errno==ESRCH,"old pid alive/reused");row("predecessor",",\"old_phase\":",n,",\"old_pid\":",p,",\"reaped\":true");}
 void receipt(const Paid&r){++attempts_;if(r.result.accepted){++paid_;fee_+=r.result.cost;}ck(attempts_<=18600,"phase motor budget");}
 void budget(size_t a,size_t h){ck(a<=65536&&h<=4096,"private/history+manager cap");private_=std::max(private_,a);history_=std::max(history_,h);}
 void close(){row("aggregate",",\"attempts\":",attempts_,",\"paid\":",paid_,",\"fee\":",fee_,",\"private_max\":",private_,",\"history_manager_max\":",history_);puts(dir_/("p"+std::to_string(phase_)+".done"),std::to_string(::getpid())+"\t"+std::to_string(attempts_)+"\t"+std::to_string(paid_)+"\t"+std::to_string(fee_));}
};
std::string obs(const gnle15::OwnObs&o){std::ostringstream s;s<<'['<<o.hand<<','<<o.front<<','<<o.wall<<','<<o.station<<','<<o.x<<','<<o.y<<']';return s.str();}
std::string physical(const gnle18::Body& b){const auto a=b.audit();std::ostringstream s;s<<"{\"r\":"<<a.r<<",\"s\":"<<a.s<<",\"d\":"<<a.d<<",\"step\":"<<a.step<<",\"remaining\":"<<b.view().remaining<<",\"x\":"<<a.x<<",\"y\":"<<a.y<<",\"dir\":"<<a.dir<<",\"hand\":"<<a.holding<<",\"draws\":"<<a.draws<<",\"terminal\":"<<bit(a.terminal)<<",\"guard\":"<<b.guard_for_recorder()<<",\"pin\":"<<pin(b.physical_bytes_for_recorder())<<'}';return s.str();}
std::string seen(const gnle18::Body&b){auto a=b.scene();std::ostringstream s;s<<"{\"seen\":["<<a.object_seen[0]<<','<<a.object_seen[1]<<"],\"objects\":["<<xy(a.object[0])<<','<<xy(a.object[1])<<"],\"local\":"<<xy(a.body)<<'}';return s.str();}
const char* code(gnle18::Code c){switch(c){case gnle18::Code::Paid:return "PAID";case gnle18::Code::Resource:return "RESOURCE";case gnle18::Code::Illegal:return "ILLEGAL";case gnle18::Code::Stale:return "STALE";case gnle18::Code::Blocked:return "BLOCKED";}throw std::runtime_error("unknown native result");}
void conserved(const gnle18::Body&b){auto a=b.audit();ck(a.r>=0&&a.r<=128&&a.s>=0&&a.s<=64&&a.d==a.cost&&a.r+a.s+a.d==192&&a.step>=0&&a.step<=128&&a.draws>=0&&a.draws<=1,"native accounting");}
Paid motor(Journal&j,int id,int arm,B&b,A op,const char*ctx){
 const auto&v=b.body();ck(id>=1&&id<=48,"formal owner range");conserved(v);const bool at_source=v.at_source();auto a=v.audit();auto bytes=v.physical_bytes_for_recorder();auto orig=v.save();const auto h=b.history().size();ck(!v.done()&&v.step()<128&&v.owner()==U(id)&&v.world()==world(id),"unavailable/foreign actual action");
 auto expect=v.commit(op);j.row("commit",mark(id,arm),",\"context\":",js(ctx),",\"action\":",int(op),",\"bind\":",expect.observation,",\"state\":",physical(v),",\"history_count\":",h,",\"native_pin\":",pin(orig));
 auto p=b.apply(op);j.receipt(p);const auto r=p.result;auto z=v.audit();conserved(v);ck(p.commit.owner==expect.owner&&p.commit.world==expect.world&&p.commit.step==expect.step&&p.commit.observation==expect.observation&&p.commit.action==op&&p.post_step==z.step,"receipt binding");
 if(r.accepted){ck(r.code==gnle18::Code::Paid&&r.cost>=1&&r.cost<=6&&z.step==a.step+1&&z.d==a.d+r.cost&&z.r==a.r-r.cost+r.q&&z.s==a.s-r.q&&r.total==z.d&&b.history().size()==h+1,"actual paid history/conservation");
  if(op==gnle18::Draw){int q=std::min({32,a.s,129-a.r});ck(at_source&&!a.holding&&r.cost==1&&q>1&&r.q==q&&z.draws==a.draws+1&&a.draws==0&&!r.picked&&!r.dropped&&!r.moved,"actual paid draw");}
  else ck(!r.q&&z.draws==a.draws,"ordinary paid action affected stock");
 }else{ck(r.code!=gnle18::Code::Paid&&!r.cost&&!r.q&&!r.moved&&!r.picked&&!r.dropped&&bytes==v.physical_bytes_for_recorder()&&h==b.history().size(),"denial changed physical/history");
  const auto&after=v.save();auto g0=orig[24];auto g1=after[24];const auto desired=r.code==gnle18::Code::Resource?1:(r.code==gnle18::Code::Illegal&&op==gnle18::Draw&&!v.done()?2:g0);
  ck(after.size()==orig.size()&&g1==desired&&std::equal(orig.begin(),orig.begin()+24,after.begin())&&std::equal(orig.begin()+26,orig.end()-8,after.begin()+26),"native refusal altered non-guard bytes");}
 j.row("receipt",mark(id,arm),",\"context\":",js(ctx),",\"action\":",int(op),",\"accepted\":",bit(r.accepted),",\"code\":",js(code(r.code)),",\"fee\":",r.cost,",\"q\":",r.q,",\"moved\":",bit(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"pre_obs\":",obs(p.pre),",\"post_obs\":",obs(p.post),",\"state\":",physical(v),",\"history_count\":",b.history().size(),",\"native_pin\":",pin(v.save()));return p;
}
struct Parts{Bytes body,guide;};struct Owner{B b;G g;};
Parts image(const Owner&o){return {o.b.save(),o.g.save(o.b)};}
Bytes pack(int id,int arm,int step,const Parts&p){Bytes b={'G','N','2','3','B','2','J','1'};for(U x:{U(id),world(id),U(arm+1),U(step),U(p.body.size()),U(p.guide.size())})word(b,x);b.insert(b.end(),p.body.begin(),p.body.end());b.insert(b.end(),p.guide.begin(),p.guide.end());word(b,pin(b));ck(b.size()<=16384,"joint cap");return b;}
Parts unpack(const Bytes&b,int id,int arm,int step){const Bytes magic={'G','N','2','3','B','2','J','1'};ck(b.size()>=64&&b.size()<=16384&&std::equal(magic.begin(),magic.end(),b.begin()),"joint magic");size_t at=8;ck(grab(b,at)==U(id)&&grab(b,at)==world(id)&&grab(b,at)==U(arm+1)&&grab(b,at)==U(step),"joint identity/phase");auto n=grab(b,at),m=grab(b,at);ck(n&&m&&at+n+m+8==b.size(),"joint range");Parts p;p.body.assign(b.begin()+at,b.begin()+at+n);at+=n;p.guide.assign(b.begin()+at,b.begin()+at+m);at+=m;auto x=pin(Bytes(b.begin(),b.begin()+at));ck(grab(b,at)==x,"joint hash");return p;}
fs::path cut(const fs::path&d,int id,int arm,int stage){return d/("cut"+std::to_string(stage)+"-"+std::to_string(id)+"-"+std::to_string(arm+1)+".bin");}
std::string mind(const G&g){std::ostringstream s;s<<"{\"prepared\":"<<bit(g.prepared())<<",\"guided\":"<<bit(g.guided())<<",\"guide_complete\":"<<bit(g.guide_completed())<<",\"guide_reason\":"<<js(g.guide_reason())<<",\"target\":"<<g.guide_target()<<",\"dest\":"<<xy(g.guide_destination())<<",\"nodes\":"<<g.nodes()<<",\"hand_count\":"<<g.hand_count()<<",\"place_count\":"<<g.place_count()<<",\"named_done\":"<<bit(g.named_done())<<",\"named_success\":"<<bit(g.named_success())<<",\"hand_pin\":"<<pin(g.hand_bytes())<<",\"skill_pin\":"<<pin(g.skill_bytes())<<",\"place_pin\":"<<pin(g.place_bytes())<<'}';return s.str();}
std::string lifecycle(const B&b){std::ostringstream s;s<<"{\"phase\":"<<js(b.phase_name())<<",\"prefix_ok\":"<<bit(b.prefix_ok())<<",\"opportunity_used\":"<<bit(b.opportunity_used())<<",\"early_submitted\":"<<bit(b.early_submitted())<<",\"late_submitted\":"<<bit(b.late_submitted())<<",\"diagnostic\":"<<bit(b.diagnostic())<<",\"diagnostic_arrived\":"<<bit(b.diagnostic_arrived())<<",\"diagnostic_aborted\":"<<bit(b.diagnostic_aborted())<<",\"ready\":"<<bit(b.named_work_ready())<<",\"history_count\":"<<b.history().size()<<'}';return s.str();}
void budget(Journal&j,const Owner&o){j.budget(B::ActorBudget+o.g.private_bytes(),o.b.history_manager_bytes()+o.g.private_bytes());}
void record(Journal&j,const char*t,int id,int a,int st,const Owner&o,const Bytes&w){budget(j,o);j.row(t,mark(id,a),",\"stage\":",st,",\"size\":",w.size(),",\"pin\":",pin(w),",\"history_pin\":",pin(o.b.history().save()),",\"history_bytes\":",o.b.history().save().size(),",\"state\":",physical(o.b.body()),",\"life\":",lifecycle(o.b),",\"mind\":",mind(o.g));}
void save(Journal&j,int id,int a,int st,const Owner&o){auto w=pack(id,a,st,image(o));put(cut(j.dir(),id,a,st),w);record(j,"save",id,a,st,o,w);}
Owner restore(const Parts&p,int id,int arm){ck(id>=1&&id<=48&&arm>=-1&&arm<=2,"formal owner/arm range");auto b=B::restore(p.body,U(id),world(id),arm==2);auto g=G::restore(p.guide,b);Owner o{std::move(b),std::move(g)};ck(image(o).body==p.body&&image(o).guide==p.guide,"exact canonical joint restore");return o;}
Owner reopen(Journal&j,int id,int a,int st){ck(id>=1&&id<=48,"formal reopen owner");auto w=get(cut(j.dir(),id,a,st));auto o=restore(unpack(w,id,a,st),id,a);record(j,"reopen",id,a,st,o,w);return o;}
struct Candidate{bool early=false;gnle19::Estimate e;int minnet=0;};
Candidate early(const B&b){const auto&v=b.body();Candidate c;c.e=gnle19::estimate(v,b.evidence());auto&e=c.e;c.minnet=e.q_lo-e.upper-1;c.early=b.prefix_ok()&&!b.blocked()&&!v.done()&&!v.view().holding&&v.reserve()>0&&e.source&&e.route&&e.upper>=0&&v.reserve()>=e.upper+1&&v.view().remaining>=e.steps_hi+1&&e.q_lo>1&&c.minnet>0;return c;}
void window(Journal&j,int id,int arm,Owner&o,const char*ctx){while(auto a=o.b.next_window()){ck(*a==A::Forward||*a==A::Left||*a==A::Right||*a==gnle18::Draw,"nonmaintenance action");(void)motor(j,id,arm,o.b,*a,ctx);}}
struct Ticket{int id,slot;P p;};
int signed_coord(const std::string&s){int p=0;auto r=std::from_chars(s.data(),s.data()+s.size(),p);ck(r.ec==std::errc{}&&r.ptr==s.data()+s.size()&&p>=-12&&p<=12,"public site coord");return p;}
std::vector<Ticket> tickets(const fs::path&p){std::vector<Ticket> t;std::istringstream s(txt(p));std::string line;int last=0;while(std::getline(s,line)){auto v=split(line);ck(v.size()==4&&t.size()<96,"teacher packet");int i=int(num(v[0])),n=int(num(v[1]));ck(i>=1&&i<=48&&n==(t.size()%2?2:1)&&(n==1?i>last:i==last),"teacher ordered owner pair");t.push_back({i,n,{signed_coord(v[2]),signed_coord(v[3])}});last=i;}ck(t.size()%2==0,"two actual observed sites");return t;}
bool cjk_label(const std::string&s){if(!guided01::label_ok(s)||s=="未知"||s=="未命名"||s=="未知地點")return false;unsigned count=0;for(size_t i=0;i<s.size();){unsigned a=static_cast<unsigned char>(s[i++]);if(a<0xe0)return false;unsigned n=a<0xf0?2:3;unsigned cp=a&(n==2?15:7);for(unsigned k=0;k<n;++k)cp=(cp<<6)|(static_cast<unsigned char>(s[i++])&63);if(!((cp>=0x3400&&cp<=0x4dbf)||(cp>=0x4e00&&cp<=0x9fff)||(cp>=0x20000&&cp<=0x2fa1f)||(cp>=0x30000&&cp<=0x323af)))return false;++count;}return count>=2&&count<=16;}
using Labels=std::map<std::pair<int,int>,std::string>;
Labels names(const fs::path&p,const std::vector<Ticket>&t){Labels l;std::set<std::string>all;std::istringstream s(txt(p));std::string line;size_t n=0;while(std::getline(s,line)){auto v=split(line);ck(v.size()==3&&n<t.size(),"one teacher response");auto a=t[n++];ck(num(v[0])==U(a.id)&&num(v[1])==U(a.slot)&&cjk_label(v[2])&&all.insert(v[2]).second,"independent names only");l[{a.id,a.slot}]=v[2];}ck(n==t.size(),"missing names");return l;}
std::uint32_t symbol(int id,int slot){return std::uint32_t(100+2*id+slot);}
std::string pair_json(const std::optional<gnle17::Candidates>&p){return p?"["+xy(p->at[0])+","+xy(p->at[1])+"]":"null";}
struct Witness{A action;Bytes pre,post;Paid receipt;};
bool sameobs(gnle15::OwnObs a,gnle15::OwnObs b){return a.hand==b.hand&&a.front==b.front&&a.wall==b.wall&&a.station==b.station&&a.x==b.x&&a.y==b.y;}
bool samereceipt(const Paid&a,const Paid&b){const auto&x=a.result;const auto&y=b.result;return a.commit.owner==b.commit.owner&&a.commit.world==b.commit.world&&a.commit.step==b.commit.step&&a.commit.observation==b.commit.observation&&a.commit.action==b.commit.action&&a.post_step==b.post_step&&sameobs(a.pre,b.pre)&&sameobs(a.post,b.post)&&x.accepted==y.accepted&&x.code==y.code&&x.cost==y.cost&&x.q==y.q&&x.total==y.total&&x.moved==y.moved&&x.picked==y.picked&&x.dropped==y.dropped&&x.picked_id==y.picked_id&&x.dropped_id==y.dropped_id&&x.halted==y.halted;}
using Roster=std::array<std::array<bool,3>,49>;
Roster roster(const fs::path&p){Roster r{};std::istringstream s(txt(p));std::string line;int i=0;while(std::getline(s,line)){auto v=split(line);ck(v.size()==4&&++i<=48&&num(v[0])==U(i)&&num(v[1])<=1&&num(v[2])<=1&&num(v[3])<=1,"roster shape");for(int a=0;a<3;++a)r[i][a]=num(v[a+1])!=0;}ck(i==48,"48 original roster rows");return r;}
struct Alias{int d1=0,d2=0;bool diag=false,prepared=false,has_pair=false,mismatch=false;};
using Aliases=std::array<Alias,49>;
Aliases aliases(const fs::path&p){Aliases a{};std::istringstream s(txt(p));std::string line;int i=0;while(std::getline(s,line)){auto v=split(line);ck(v.size()==7&&++i<=48&&num(v[0])==U(i),"alias row");for(int k=1;k<=6;++k)ck(num(v[k])<=1,"alias flag");a[i]={int(num(v[1])),int(num(v[2])),bool(num(v[3])),bool(num(v[4])),bool(num(v[5])),bool(num(v[6]))};ck(a[i].d2<=a[i].d1&&(!a[i].diag||a[i].d1)&&(!a[i].has_pair||a[i].prepared)&&(!a[i].mismatch||a[i].diag),"alias relationship");}ck(i==48,"48 policy aliases");return a;}
std::string early_summary(const B&b){const auto&w=b.early_window();std::ostringstream s;s<<"{\"local\":"<<bit(w.local)<<",\"started\":"<<bit(w.started)<<",\"reached\":"<<bit(w.reached)<<",\"q\":"<<w.q<<",\"return_steps\":"<<w.return_steps<<",\"return_cost\":"<<w.return_cost<<",\"reason\":"<<js(w.status())<<'}';return s.str();}
void phase1(Journal&j,const fs::path&input){
 auto all=maps(input);puts(j.dir()/"public.tsv",txt(input));std::ostringstream ready,mapping;
 for(auto c:all){const int i=c.id;Parts common;Candidate decision;U frozen_pin=0;bool weak=false,has_pair=false;
  {auto b=B::birth(c.seed,1,false,gnle3::law(0),U(i),world(i));auto g=G::birth(b);Owner o{std::move(b),std::move(g)};const auto&v=o.b.body();conserved(v);ck(v.step()==0&&v.reserve()==128&&v.at_source()&&o.b.history().size()==0,"not blank");j.row("birth",mark(i,-1),",\"world\":",world(i),",\"seed\":",c.seed,",\"target\":",c.target,",\"state\":",physical(v),",\"life\":",lifecycle(o.b));
   while(!v.done()&&!o.b.blocked()){auto a=v.scout();auto s=v.scene();if(!a&&!v.step()&&s.object_seen[0]&&s.object_seen[1])a=A::Right;if(!a)break;ck(*a==A::Forward||*a==A::Left||*a==A::Right,"native scout action");auto p=motor(j,i,-1,o.b,*a,"SCOUT");o.g.record_scout(p,o.b);if(!p.result.accepted)break;}
   ck(o.b.seal_exploration(),"scout cut");const bool lawful=o.b.prefix_ok()&&!v.done()&&!o.b.blocked()&&v.reserve()>0&&!v.view().holding;
   const std::array<int,4> cold{{3+int(rank(c.seed,1)&1),3+int(rank(c.seed,2)&1),3,3}};const auto sr=rank(c.seed,0),na=rank(c.seed,3),nb=rank(c.seed,4);
   const bool prepared=lawful&&o.g.prepare_guide(o.b,c.target,sr,cold,na,nb);decision=early(o.b);has_pair=prepared&&bool(o.g.common_pair());weak=prepared&&decision.early&&v.reserve()<=64;
   const auto&e=decision.e;j.row("common_cut",mark(i,-1),",\"lawful\":",bit(lawful),",\"prepared\":",bit(prepared),",\"early_certified\":",bit(prepared&&decision.early),",\"low_r_certified\":",bit(weak),",\"site_rank\":",sr,",\"name_ranks\":[",na,",",nb,"],\"cold\":[",cold[0],",",cold[1],"],\"target\":",c.target,",\"dest\":",prepared?xy(o.g.guide_destination()):"null",",\"common_pair\":",pair_json(o.g.common_pair()),",\"ticket_pool_count\":",o.g.guide_pool_count(),",\"ticket_pin\":",o.g.guide_ticket_pin(),",\"lower\":",e.lower,",\"upper\":",e.upper,",\"steps_lo\":",e.steps_lo,",\"steps_hi\":",e.steps_hi,",\"q_lo\":",e.q_lo,",\"q_hi\":",e.q_hi,",\"stock_lo\":",e.stock_lo,",\"minnet_old\":",decision.minnet,",\"state\":",physical(v),",\"life\":",lifecycle(o.b),",\"scene\":",seen(v));
   // Exact policy choices sealed at common cut before any maintenance motor.
   j.row("policy_seal",mark(i,-1),",\"D0_arm\":0,\"D1_arm\":",int(prepared&&decision.early),",\"D2_arm\":",int(weak),",\"guide_target_visible_to_maintenance\":false,\"later_goal_visible_to_maintenance\":false");
   if(!prepared){(void)o.b.finish_failed();save(j,i,-1,0,o);ready<<i<<"\t0\t0\t0\n";mapping<<i<<"\t0\t0\t0\t0\t0\t0\n";continue;}
   save(j,i,-1,0,o);common=image(o);frozen_pin=o.g.guide_ticket_pin();}
  bool usable[3]={false,false,false};std::vector<Witness> route;Bytes source_reference;bool diagnostic=false,diagnostic_mismatch=false,returned_nonlocal=false,did_draw=false;
  for(int a=0;a<=(decision.early?1:0);++a){auto o=restore(common,i,a);const auto&v=o.b.body();const auto start=v.audit();const auto before=o.g.skill_bytes();ck(o.b.open_early(a==1),"early gate");
   while(auto op=o.b.next_window()){ck(*op==A::Forward||*op==A::Left||*op==A::Right||*op==gnle18::Draw,"nonmaintenance action");auto pre=v.save();if(*op==gnle18::Draw&&returned_nonlocal)source_reference=pre;auto p=motor(j,i,a,o.b,*op,"EARLY");if(*op==gnle18::Draw){did_draw=p.result.accepted;}else {route.push_back({*op,std::move(pre),v.save(),p});if(o.b.early_window().reached&&v.at_source()&&std::any_of(route.begin(),route.end(),[](const Witness&w){return w.receipt.result.moved;})){returned_nonlocal=true;source_reference=v.save();}}}
   ck(o.b.finish_early(),"early seal");const auto end=v.audit();ck(o.g.guide_ticket_pin()==frozen_pin&&o.g.skill_bytes()==before,"maintenance changed actual ticket or skill");bool ok=o.b.guiding()&&!o.b.blocked()&&!v.done()&&v.reserve()>0&&!v.view().holding;usable[a]=ok;
   j.row("early_end",mark(i,a),",\"affirmative\":",bit(a==1),",\"usable\":",bit(ok),",\"fee\":",end.d-start.d,",\"steps\":",end.step-start.step,",\"q\":",start.s-end.s,",\"net\":",end.r-start.r,",\"window\":",early_summary(o.b),",\"state\":",physical(v),",\"life\":",lifecycle(o.b));if(!ok)(void)o.b.finish_failed();save(j,i,a,1,o);
  }
  if(returned_nonlocal){
   ck(decision.early&&!source_reference.empty()&&!route.empty(),"actual nonlocal arrival witness");diagnostic=true;put(j.dir()/((did_draw?"source-before-draw-":"source-arrival-")+std::to_string(i)+".bin"),source_reference);
   auto o=restore(common,i,-1);const auto&v=o.b.body();const auto start=v.audit();ck(o.b.open_early_diagnostic(),"actual C0 diagnostic grant");size_t n=0;bool matched=true;
   while(auto op=o.b.next_window()){
    if(n>=route.size()||*op!=route[n].action||v.save()!=route[n].pre){matched=false;break;}auto p=motor(j,i,2,o.b,*op,"EARLY");if(!samereceipt(p,route[n].receipt)||v.save()!=route[n].post){matched=false;break;}++n;
   }
   if(!matched||n!=route.size()||v.save()!=source_reference||(did_draw&&!o.b.diagnostic_arrived())){diagnostic_mismatch=true;(void)o.b.stop_diagnostic();(void)o.b.finish_failed();j.row("diagnostic_mismatch",mark(i,2),",\"matched_steps\":",n,",\"required_steps\":",route.size(),",\"actual_draw\":",bit(did_draw),",\"reason\":\"ACTUAL_ROUTE_OR_SOURCE_MISMATCH\",\"state\":",physical(v),",\"life\":",lifecycle(o.b));save(j,i,2,1,o);}
   else {put(j.dir()/("source-c0-"+std::to_string(i)+".bin"),v.save());ck(o.b.finish_early(),"C0 actual arrival seal");const auto end=v.audit();const bool ok=o.b.diagnostic_arrived()&&o.b.guiding()&&!o.b.blocked()&&!v.done()&&v.reserve()>0&&!v.view().holding;usable[2]=ok;
    ck(end.s==start.s&&end.draws==start.draws&&o.g.guide_ticket_pin()==frozen_pin,"C0 no Draw/no guide change");j.row("diagnostic_match",mark(i,2),",\"actual_route_match\":true,\"source_exact_match\":true,\"actual_draw\":",bit(did_draw),",\"source_native_pin\":",pin(source_reference),",\"matched_steps\":",n,",\"usable\":",bit(ok),",\"fee\":",end.d-start.d,",\"q\":0,\"net\":",end.r-start.r,",\"window\":",early_summary(o.b),",\"state\":",physical(v),",\"life\":",lifecycle(o.b));if(!ok)(void)o.b.finish_failed();save(j,i,2,1,o);}
  }
  ready<<i<<'\t'<<int(usable[0])<<'\t'<<int(usable[1])<<'\t'<<int(usable[2])<<'\n';mapping<<i<<'\t'<<int(decision.early)<<'\t'<<int(weak)<<'\t'<<int(diagnostic)<<"\t1\t"<<int(has_pair)<<'\t'<<int(diagnostic_mismatch)<<'\n';
 }
 puts(j.dir()/"PRE_GUIDE.tsv",ready.str());puts(j.dir()/"ALIASES.tsv",mapping.str());
}
struct Admission{int prepared=0,d1=0,d2=0,different=0,common_pair=0,comparable=0,mismatches=0;bool go()const{return mismatches==0&&prepared>=32&&d1>=12&&d2>=5&&different>=5&&comparable>=24;}};
void phase2(Journal&j){
 j.prev(1);auto all=maps(j.dir()/"public.tsv");auto r=roster(j.dir()/"PRE_GUIDE.tsv");auto alias=aliases(j.dir()/"ALIASES.tsv");std::ostringstream out,skill_roster,packet,comparable;Admission sums;
 for(auto c:all){const int i=c.id;const auto m=alias[i];sums.prepared+=m.prepared;sums.d1+=m.d1;sums.d2+=m.d2;sums.different+=m.d1!=m.d2;sums.common_pair+=m.has_pair;sums.mismatches+=m.mismatch;bool ok[3]={false,false,false},skill_ready[3]={false,false,false};std::optional<gnle17::Candidates> pair;bool comp=m.has_pair;
  for(int a:{0,1,2}){if(!r[i][a])continue;auto o=reopen(j,i,a,1);const auto&v=o.b.body();const auto frozen=o.g.guide_destination();ck(o.b.guiding()&&o.g.prepared()&&o.g.guide_target()==c.target&&o.b.diagnostic()==(a==2),"invalid actual restored guide descriptor");
   bool grant=o.g.begin_guide(o.b);j.row("guide_grant",mark(i,a),",\"granted\":",bit(grant),",\"target\":",c.target,",\"dest\":",xy(frozen),",\"state\":",physical(v));
   if(grant){while(auto op=o.g.next_guide(o.b)){ck(int(*op)>=0&&int(*op)<=4,"guide extra motor");auto p=motor(j,i,a,o.b,*op,"GUIDE");o.g.guide_receipt(p,o.b);}ck(o.g.guide_done(),"unsettled guide");}
   ck(o.g.guide_destination().x==frozen.x&&o.g.guide_destination().y==frozen.y,"guide descriptor reselected");auto q=v.scene();bool phys=grant&&o.g.guide_completed(),learned=phys&&o.g.guided();if(phys)ck(!v.view().holding&&q.object_seen[c.target-1]&&q.object[c.target-1].x==frozen.x&&q.object[c.target-1].y==frozen.y,"false actual guide relocation");
   if(a==2){if(learned)ck(o.b.seal_guide()&&o.b.final(),"C0 cannot leave Guide terminal");else (void)o.b.finish_failed();ck(!o.b.named_work_ready()&&!o.g.pair(),"C0 obtained teaching/named grant");}
   else if(learned){ck(o.b.seal_guide(),"completed guide seal");skill_ready[a]=true;ok[a]=o.g.seal_pair(o.b);if(!ok[a])comp=false;else {auto p=o.g.pair();ck(bool(p)&&pair_json(p)==pair_json(o.g.common_pair()),"postguide changed common pair");if(pair)ck(pair_json(pair)==pair_json(p),"common pair mismatch between branches");else pair=p;}}
   else (void)o.b.finish_failed();
   j.row("guide_end",mark(i,a),",\"granted\":",bit(grant),",\"physical_complete\":",bit(phys),",\"learned\":",bit(learned),",\"name_eligible\":",bit(ok[a]),",\"diagnostic\":",bit(a==2),",\"common_pair\":",pair_json(o.g.common_pair()),",\"actual_pair\":",pair_json(o.g.pair()),",\"state\":",physical(v),",\"life\":",lifecycle(o.b),",\"mind\":",mind(o.g),",\"scene\":",seen(v));save(j,i,a,2,o);
  }
  sums.comparable+=comp;comparable<<i<<'\t'<<int(m.has_pair)<<'\t'<<int(comp)<<'\n';
  j.row("owner_comparable",mark(i,-1),",\"presealed_common_pair\":",bit(m.has_pair),",\"comparable\":",bit(comp),",\"reason\":",js(!m.has_pair?"NO_COMMON_PAIR":comp?"SAME_FIXED_PAIR_OR_GUIDE_NONCOMPLETION":"POSTGUIDE_PAIR_INVALID"));
  if(pair)for(int n=0;n<2;++n)packet<<i<<'\t'<<n+1<<'\t'<<pair->at[n].x<<'\t'<<pair->at[n].y<<'\n';
  out<<i<<'\t'<<int(ok[0])<<'\t'<<int(ok[1])<<"\t0\n";skill_roster<<i<<'\t'<<int(skill_ready[0])<<'\t'<<int(skill_ready[1])<<"\t0\n";
 }
 puts(j.dir()/"POST_GUIDE.tsv",out.str());puts(j.dir()/"POST_SKILL.tsv",skill_roster.str());puts(j.dir()/"COMPARABLE.tsv",comparable.str());
 puts(j.dir()/"ADMISSION.tsv",std::to_string(sums.prepared)+"\t"+std::to_string(sums.d1)+"\t"+std::to_string(sums.d2)+"\t"+std::to_string(sums.different)+"\t"+std::to_string(sums.common_pair)+"\t"+std::to_string(sums.comparable)+"\t"+std::to_string(sums.mismatches)+"\t"+std::to_string(int(sums.go())));
 j.row("admission",",\"lawful_cuts\":",sums.prepared,",\"D1_eligible\":",sums.d1,",\"D2_eligible\":",sums.d2,",\"decisions_differ\":",sums.different,",\"presealed_common_pair\":",sums.common_pair,",\"common_comparable\":",sums.comparable,",\"diagnostic_mismatches\":",sums.mismatches,",\"go\":",bit(sums.go()));
 puts(j.dir()/"TEACHER_PACKET.tsv",sums.go()?packet.str():"");j.row("teacher_packet_sealed",",\"declarations\":",tickets(j.dir()/"TEACHER_PACKET.tsv").size(),",\"paid_teacher_answers\":0,\"not_granted_if_underqualified\":true");
}
void phase3(Journal&j,const fs::path&namefile){
 j.prev(1);j.prev(2);auto values=split(txt(j.dir()/"ADMISSION.tsv"));ck(values.size()==8&&num(values[7])<=1,"frozen admission");auto ts=tickets(j.dir()/"TEACHER_PACKET.tsv");auto ns=names(namefile,ts);puts(j.dir()/"NAMES.tsv",txt(namefile));
 if(num(values[7])==0){ck(ts.empty()&&ns.empty(),"underqualified batch had teacher");j.row("underqualified_stop",",\"no_new_physical_activity\":true,\"reason\":\"GATE_A_INSUFFICIENT\"");return;}
 auto all=maps(j.dir()/"public.tsv");auto r=roster(j.dir()/"POST_GUIDE.tsv");auto skills=roster(j.dir()/"POST_SKILL.tsv");
 for(auto c:all)for(int a:{0,1}){const int i=c.id;if(!skills[i][a])continue;auto o=reopen(j,i,a,2);const auto&v=o.b.body();auto h=o.g.hand_bytes(),s=o.g.skill_bytes();auto p=o.g.pair();ck(o.g.guided()&&o.b.teaching()&&!o.b.diagnostic(),"not actual postskill teaching cut");
  if(!r[i][a]){ck(!p,"name eligibility mismatch");j.row("no_legal_name_pair",mark(i,a),",\"state\":",physical(v),",\"life\":",lifecycle(o.b));continue;}
  ck(bool(p)&&pair_json(p)==pair_json(o.g.common_pair()),"actual same frozen pair");for(int n=1;n<=2;++n){auto it=ns.find({i,n});ck(it!=ns.end(),"teacher pair incomplete");auto x=symbol(i,n);auto at=p->at[n-1];auto z=std::find_if(ts.begin(),ts.end(),[&](auto t){return t.id==i&&t.slot==n;});ck(z!=ts.end()&&z->p.x==at.x&&z->p.y==at.y,"teacher not same actual observed point");auto prior=o.b.save();auto result=o.g.teach(o.b,x,n-1);ck(result==gnle17::PlaceStatus::Added&&prior==o.b.save()&&h==o.g.hand_bytes()&&s==o.g.skill_bytes(),"teaching altered physical/skill");j.row("teach",mark(i,a),",\"slot\":",n,",\"symbol\":",x,",\"name\":",js(it->second),",\"point\":",xy(at),",\"paid\":0");}
  ck(o.g.place_count()==2,"two actual names");auto pbytes=o.g.place_bytes();const auto before=v.audit();auto est=gnle19::estimate(v,o.b.evidence());auto choice=gnle20::select_maintenance(v,o.b.evidence(),est,4,true);const bool ask=choice.seek||choice.draw_here;const bool consumed=o.b.opportunity_used();
  const bool transitioned=o.b.open_window(ask,true);ck(transitioned,"completed teaching did not formally settle");window(j,i,a,o,"LATE");const bool opened=o.b.late_window().opened;const auto after=v.audit();ck(h==o.g.hand_bytes()&&s==o.g.skill_bytes()&&pbytes==o.g.place_bytes(),"maintenance rewrote old skill/place");if(consumed)ck(before.step==after.step&&before.r==after.r&&before.s==after.s&&before.d==after.d&&!o.b.late_submitted(),"consumed early was regranted late");j.row("late_end",mark(i,a),",\"requested\":",bit(ask),",\"opened\":",bit(opened),",\"early_consumed\":",bit(consumed),",\"reason\":",js(choice.reason),",\"fee\":",after.d-before.d,",\"q\":",before.s-after.s,",\"state\":",physical(v),",\"life\":",lifecycle(o.b));
  // External later job is supplied only after actual learned guide, fresh reopen,
  // both names, and the single permitted maintenance opportunity settles.
  bool grant=false,success=false;const int target=3-c.target;const auto name=symbol(i,1);const auto dest=p->at[0];if(o.b.named_work_ready()){auto g=o.g.resolve(o.b,target,name);ck(g&&g->token==target&&g->dest.x==dest.x&&g->dest.y==dest.y,"actual common name binding");grant=o.g.begin_named(o.b,target,name);j.row("named_grant",mark(i,a),",\"granted\":",bit(grant),",\"target\":",target,",\"symbol\":",name,",\"dest\":",xy(dest),",\"state\":",physical(v));if(grant){while(auto op=o.g.next_named(o.b)){ck(int(*op)>=0&&int(*op)<=4,"named extra motor");auto rr=motor(j,i,a,o.b,*op,"NAMED");o.g.named_receipt(rr,o.b);}ck(o.g.named_done(),"unsettled named task");success=o.g.named_success();if(success){auto q=v.scene();ck(q.object_seen[target-1]&&q.object[target-1].x==dest.x&&q.object[target-1].y==dest.y&&!v.view().holding,"false named completion");}}}
  if(!o.b.final())ck(o.b.finish_named(),"named formal terminal");ck(h==o.g.hand_bytes()&&s==o.g.skill_bytes()&&pbytes==o.g.place_bytes(),"named use rewrote prior skill/place");j.row("named_end",mark(i,a),",\"granted\":",bit(grant),",\"success\":",bit(success),",\"reason\":",js(grant?o.g.named_reason():"BODY_NOT_AVAILABLE"),",\"target\":",target,",\"dest\":",xy(dest),",\"state\":",physical(v),",\"life\":",lifecycle(o.b),",\"mind\":",mind(o.g),",\"scene\":",seen(v));save(j,i,a,3,o);
 }
}
} // namespace eng23b2
int main(int argc,char**argv){try{using namespace eng23b2;ck(argc>=3,"p1 MAPS RAW | p2 RAW | p3 NAMES RAW");std::string ph=argv[1];int stage=ph=="p1"?1:ph=="p2"?2:ph=="p3"?3:0;ck(stage>0&&argc==(stage==2?3:4),"phase args");Journal j(argv[argc-1],stage);if(stage==1)phase1(j,argv[2]);else if(stage==2)phase2(j);else phase3(j,argv[2]);j.close();return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
