// GNLE25-B: genuine later unmet need; one unused original maintenance opportunity.
#include "paid_body.hpp"
#include "guided_life.hpp"
#include "../../growth_23/eval_io21.hpp"
#include "../../guided_preview_01/valid_label.hpp"
#include <array>
#include <iostream>
#include <map>
#include <tuple>
#include <thread>
namespace eng25b {
using namespace eval21;
using B=gnle25b::PaidBody; using G=gnle25b::Guided;
using A=gnle::Action;using P=gnle8::Point;using Paid=gnle21::Paid;
constexpr U world(int id){return 300000U+U(id);}
const char* bit(bool b){return b?"true":"false";}
std::string js(const std::string&s){std::ostringstream o;o<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')o<<'\\'<<char(c);else if(c<32)o<<' ';else o<<char(c);}o<<'"';return o.str();}
std::string mark(int id,int arm){return ",\"id\":"+std::to_string(id)+",\"arm\":"+std::to_string(arm);}
std::string xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
U pin(const Bytes& b){return gnle7::checksum(b);}
U mix(U v){v=(v^(v>>30))*0xbf58476d1ce4e5b9ULL;v=(v^(v>>27))*0x94d049bb133111ebULL;return v^(v>>31);}
U rank(U seed,U channel){return mix(seed^mix(0x9e3779b97f4a7c15ULL+channel));}
struct Case{int id;U seed;int target;};
std::vector<Case> maps(const fs::path& p){std::vector<Case> out;std::set<U> uniq;std::istringstream in(txt(p));std::string s;while(std::getline(in,s)){auto v=split(s);ck(v.size()==3&&out.size()<24,"map shape");U id=num(v[0]),seed=num(v[1]),t=num(v[2]);ck(id==out.size()+1&&seed>0&&seed<=UINT32_MAX&&uniq.insert(seed).second&&t==1+(id+1)%2,"map input");out.push_back({int(id),seed,int(t)});}ck(out.size()==24,"all 24 blank owners");return out;}
class Journal{
 fs::path dir_;std::ofstream out_;size_t bytes_=0,seq_=0;int phase_,paid_=0,attempts_=0,fee_=0;size_t private_=0,history_=0;
public:
 explicit Journal(fs::path p,int ph):dir_(std::move(p)),phase_(ph){Fd f(::open((dir_/("p"+std::to_string(ph)+".jsonl")).c_str(),O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600));ck(f.f>=0,"duplicate phase");out_.open(dir_/("p"+std::to_string(ph)+".jsonl"),std::ios::binary|std::ios::app);ck(bool(out_),"raw log");}
 const fs::path& dir()const{return dir_;}
 template<class...T>void row(const char*t,T&&...x){std::ostringstream s;s<<"{\"type\":"<<js(t)<<",\"phase\":"<<phase_<<",\"seq\":"<<++seq_<<",\"pid\":"<<::getpid();(s<<...<<x);s<<"}\n";auto r=s.str();bytes_+=r.size();ck(bytes_<=6u*1024*1024,"bounded raw phase");out_<<r<<std::flush;ck(bool(out_),"raw failed");}
 void prev(int n){auto v=split(txt(dir_/("p"+std::to_string(n)+".done"),256));ck(v.size()==4,"missing predecessor");U p=num(v[0]);ck(p>1&&p<=(U)std::numeric_limits<pid_t>::max()&&p!=U(::getpid()),"not fresh pid");int r=::kill(pid_t(p),0);ck(r<0&&errno==ESRCH,"old pid alive/reused");row("predecessor",",\"old_phase\":",n,",\"old_pid\":",p,",\"reaped\":true");}
 void receipt(const Paid&r){++attempts_;if(r.result.accepted){++paid_;fee_+=r.result.cost;}ck(attempts_<=4096,"phase motor budget");}
 void budget(size_t a,size_t h){ck(a<=65536&&h<=512,"private/task manager cap");private_=std::max(private_,a);history_=std::max(history_,h);}
 void close(){row("aggregate",",\"attempts\":",attempts_,",\"paid\":",paid_,",\"fee\":",fee_,",\"private_max\":",private_,",\"incremental_manager_max\":",history_);puts(dir_/("p"+std::to_string(phase_)+".done"),std::to_string(::getpid())+"\t"+std::to_string(attempts_)+"\t"+std::to_string(paid_)+"\t"+std::to_string(fee_));}
};
std::string obs(const gnle15::OwnObs&o){std::ostringstream s;s<<'['<<o.hand<<','<<o.front<<','<<o.wall<<','<<o.station<<','<<o.x<<','<<o.y<<']';return s.str();}
std::string physical(const gnle18::Body& b){const auto a=b.audit();std::ostringstream s;s<<"{\"r\":"<<a.r<<",\"s\":"<<a.s<<",\"d\":"<<a.d<<",\"step\":"<<a.step<<",\"remaining\":"<<b.view().remaining<<",\"x\":"<<a.x<<",\"y\":"<<a.y<<",\"dir\":"<<a.dir<<",\"hand\":"<<a.holding<<",\"draws\":"<<a.draws<<",\"terminal\":"<<bit(a.terminal)<<",\"guard\":"<<b.guard_for_recorder()<<",\"pin\":"<<pin(b.physical_bytes_for_recorder())<<'}';return s.str();}
std::string seen(const gnle18::Body&b){auto a=b.scene();std::ostringstream s;s<<"{\"seen\":["<<a.object_seen[0]<<','<<a.object_seen[1]<<"],\"objects\":["<<xy(a.object[0])<<','<<xy(a.object[1])<<"],\"local\":"<<xy(a.body)<<'}';return s.str();}
const char* code(gnle18::Code c){switch(c){case gnle18::Code::Paid:return "PAID";case gnle18::Code::Resource:return "RESOURCE";case gnle18::Code::Illegal:return "ILLEGAL";case gnle18::Code::Stale:return "STALE";case gnle18::Code::Blocked:return "BLOCKED";}throw std::runtime_error("unknown native result");}
void conserved(const gnle18::Body&b){auto a=b.audit();ck(a.r>=0&&a.r<=128&&a.s>=0&&a.s<=64&&a.d==a.cost&&a.r+a.s+a.d==192&&a.step>=0&&a.step<=128&&a.draws>=0&&a.draws<=1,"native accounting");}
std::string estimate(const B& b);
Paid motor(Journal&j,int id,int arm,B&b,A op,const char*ctx){
 const auto&v=b.body();ck(id>=1&&id<=24,"formal owner range");conserved(v);const bool at_source=v.at_source();auto a=v.audit();auto bytes=v.physical_bytes_for_recorder();auto orig=v.save();const auto h=b.history().size();ck(!v.done()&&v.step()<128&&v.owner()==U(id)&&v.world()==world(id),"unavailable/foreign actual action");
 auto expect=v.commit(op);j.row("commit",mark(id,arm),",\"context\":",js(ctx),",\"action\":",int(op),",\"bind\":",expect.observation,",\"state\":",physical(v),",\"history_count\":",h,",\"native_pin\":",pin(orig),",\"source_bounds\":",(std::string(ctx)=="FIRST"||std::string(ctx)=="SECOND"||std::string(ctx)=="DEMAND")?estimate(b):"null");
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
Bytes pack(int id,int arm,int step,const Parts&p){Bytes b={'G','N','2','5','B','0','J','1'};for(U x:{U(id),world(id),U(arm+1),U(step),U(p.body.size()),U(p.guide.size())})word(b,x);b.insert(b.end(),p.body.begin(),p.body.end());b.insert(b.end(),p.guide.begin(),p.guide.end());word(b,pin(b));ck(b.size()<=16384,"joint cap");return b;}
Parts unpack(const Bytes&b,int id,int arm,int step){const Bytes magic={'G','N','2','5','B','0','J','1'};ck(b.size()>=64&&b.size()<=16384&&std::equal(magic.begin(),magic.end(),b.begin()),"joint magic");size_t at=8;ck(grab(b,at)==U(id)&&grab(b,at)==world(id)&&grab(b,at)==U(arm+1)&&grab(b,at)==U(step),"joint identity/phase");auto n=grab(b,at),m=grab(b,at);ck(n&&m&&at+n+m+8==b.size(),"joint range");Parts p;p.body.assign(b.begin()+at,b.begin()+at+n);at+=n;p.guide.assign(b.begin()+at,b.begin()+at+m);at+=m;auto x=pin(Bytes(b.begin(),b.begin()+at));ck(grab(b,at)==x,"joint hash");return p;}
fs::path cut(const fs::path&d,int id,int arm,int stage){return d/("cut"+std::to_string(stage)+"-"+std::to_string(id)+"-"+std::to_string(arm+1)+".bin");}
std::string mind(const G&g){std::ostringstream s;s<<"{\"prepared\":"<<bit(g.prepared())<<",\"guided\":"<<bit(g.guided())<<",\"guide_complete\":"<<bit(g.guide_completed())<<",\"guide_reason\":"<<js(g.guide_reason())<<",\"target\":"<<g.guide_target()<<",\"dest\":"<<xy(g.guide_destination())<<",\"nodes\":"<<g.nodes()<<",\"hand_count\":"<<g.hand_count()<<",\"place_count\":"<<g.place_count()<<",\"named_done\":"<<bit(g.named_done())<<",\"named_success\":"<<bit(g.named_success())<<",\"hand_pin\":"<<pin(g.hand_bytes())<<",\"skill_pin\":"<<pin(g.skill_bytes())<<",\"place_pin\":"<<pin(g.place_bytes())<<'}';return s.str();}
std::string lifecycle(const B&b){std::ostringstream s;s<<"{\"phase\":"<<js(b.phase_name())<<",\"prefix_ok\":"<<bit(b.prefix_ok())<<",\"opportunity_used\":"<<bit(b.opportunity_used())<<",\"late_submitted\":"<<bit(b.late_submitted())<<",\"demand_submitted\":"<<bit(b.demand_submitted())<<",\"demand_deciding\":"<<bit(b.demand_deciding())<<",\"diagnostic\":"<<bit(b.demand_diagnostic())<<",\"ready\":"<<bit(b.named_work_ready())<<",\"quiescent\":"<<bit(b.quiescent())<<",\"fresh_quiescent\":"<<bit(b.fresh_quiescent())<<",\"job_count\":"<<b.job_count()<<",\"history_count\":"<<b.history().size()<<'}';return s.str();}
void budget(Journal&j,const Owner&o){j.budget(B::ActorBudget+o.g.private_bytes(),o.b.demand_manager_bytes());}
void record(Journal&j,const char*t,int id,int a,int st,const Owner&o,const Bytes&w){budget(j,o);j.row(t,mark(id,a),",\"stage\":",st,",\"size\":",w.size(),",\"pin\":",pin(w),",\"history_pin\":",pin(o.b.history().save()),",\"history_bytes\":",o.b.history().save().size(),",\"state\":",physical(o.b.body()),",\"life\":",lifecycle(o.b),",\"mind\":",mind(o.g));}
void save(Journal&j,int id,int a,int st,const Owner&o){auto w=pack(id,a,st,image(o));put(cut(j.dir(),id,a,st),w);record(j,"save",id,a,st,o,w);}
Owner restore(const Parts&p,int id){ck(id>=1&&id<=24,"original owner");auto b=B::restore(p.body,U(id),world(id));auto g=G::restore(p.guide,b);Owner o{std::move(b),std::move(g)};ck(image(o).body==p.body&&image(o).guide==p.guide,"exact canonical joint restore");return o;}
Owner reopen(Journal&j,int id,int a,int st){auto w=get(cut(j.dir(),id,a,st));auto o=restore(unpack(w,id,a,st),id);record(j,"reopen",id,a,st,o,w);return o;}
bool eq(P a,P b){return a.x==b.x&&a.y==b.y;}
bool same(const Parts&a,const Parts&b){return a.body==b.body&&a.guide==b.guide;}
void window(Journal&j,int id,Owner&o){while(auto a=o.b.next_window()){ck(*a==A::Forward||*a==A::Left||*a==A::Right||*a==gnle18::Draw,"nonmaintenance action");(void)motor(j,id,0,o.b,*a,"LATE");}}
struct Ticket{int id,slot;P p;};
int signed_coord(const std::string&s){int p=0;auto r=std::from_chars(s.data(),s.data()+s.size(),p);ck(r.ec==std::errc{}&&r.ptr==s.data()+s.size()&&p>=-12&&p<=12,"public site coord");return p;}
std::vector<Ticket> tickets(const fs::path&p){std::vector<Ticket> t;std::istringstream s(txt(p));std::string line;int last=0;while(std::getline(s,line)){auto v=split(line);ck(v.size()==4&&t.size()<48,"teacher packet");int i=int(num(v[0])),n=int(num(v[1]));ck(i>=1&&i<=24&&n==(t.size()%2?2:1)&&(n==1?i>last:i==last),"teacher ordered owner pair");t.push_back({i,n,{signed_coord(v[2]),signed_coord(v[3])}});last=i;}ck(t.size()%2==0,"two actual observed sites");return t;}
bool cjk_label(const std::string&s){if(!guided01::label_ok(s)||s=="未知"||s=="未命名"||s=="未知地點")return false;unsigned count=0;for(size_t i=0;i<s.size();){unsigned a=static_cast<unsigned char>(s[i++]);if(a<0xe0)return false;unsigned n=a<0xf0?2:3;unsigned cp=a&(n==2?15:7);for(unsigned k=0;k<n;++k)cp=(cp<<6)|(static_cast<unsigned char>(s[i++])&63);if(!((cp>=0x3400&&cp<=0x4dbf)||(cp>=0x4e00&&cp<=0x9fff)||(cp>=0x20000&&cp<=0x2fa1f)||(cp>=0x30000&&cp<=0x323af)))return false;++count;}return count>=2&&count<=16;}
using Labels=std::map<std::pair<int,int>,std::string>;
Labels names(const fs::path&p,const std::vector<Ticket>&t){Labels l;std::set<std::string>all;std::istringstream s(txt(p));std::string line;size_t n=0;while(std::getline(s,line)){auto v=split(line);ck(v.size()==3&&n<t.size(),"one teacher response");auto a=t[n++];ck(num(v[0])==U(a.id)&&num(v[1])==U(a.slot)&&cjk_label(v[2])&&all.insert(v[2]).second,"independent names only");l[{a.id,a.slot}]=v[2];}ck(n==t.size(),"missing names");return l;}
std::uint32_t symbol(int id,int slot){return std::uint32_t(100+2*id+slot);}
std::string pair_json(const std::optional<gnle17::Candidates>&p){return p?"["+xy(p->at[0])+","+xy(p->at[1])+"]":"null";}
using Roster=std::array<bool,25>;
Roster roster(const fs::path&p){Roster r{};std::istringstream s(txt(p));std::string line;int i=0;while(std::getline(s,line)){auto v=split(line);ck(v.size()==2&&++i<=24&&num(v[0])==U(i)&&num(v[1])<=1,"roster shape");r[i]=num(v[1])!=0;}ck(i==24,"24 original roster rows");return r;}
std::string estimate(const B& b){const auto e=gnle19::estimate(b.body(),b.evidence());std::ostringstream s;s<<"{\"source\":"<<bit(e.source)<<",\"route\":"<<bit(e.route)<<",\"lower\":"<<e.lower<<",\"upper\":"<<e.upper<<",\"steps_lo\":"<<e.steps_lo<<",\"steps_hi\":"<<e.steps_hi<<",\"q_lo\":"<<e.q_lo<<",\"q_hi\":"<<e.q_hi<<",\"stock_lo\":"<<e.stock_lo<<",\"stock_hi\":"<<e.stock_hi<<'}';return s.str();}
std::string frozen(const G&g){std::ostringstream s;s<<"["<<pin(g.hand_bytes())<<','<<pin(g.skill_bytes())<<','<<pin(g.place_bytes())<<']';return s.str();}
std::string job(const B&b,unsigned n){const auto&v=b.job(n);std::ostringstream s;s<<"{\"id\":"<<v.id<<",\"mask\":"<<v.mask<<",\"granted\":"<<bit(v.granted)<<",\"ended\":"<<bit(v.ended)<<",\"satisfied\":"<<bit(v.satisfied)<<",\"refused\":"<<bit(v.refused)<<",\"dests\":["<<xy(v.destinations[0])<<','<<xy(v.destinations[1])<<"],\"start_positions\":["<<xy(v.start_positions[0])<<','<<xy(v.start_positions[1])<<"],\"end_positions\":["<<xy(v.end_positions[0])<<','<<xy(v.end_positions[1])<<"],\"start_step\":"<<v.start_step<<",\"start_cost\":"<<v.start_cost<<",\"start_r\":"<<v.start_r<<",\"end_step\":"<<v.end_step<<",\"end_cost\":"<<v.end_cost<<",\"end_r\":"<<v.end_r<<",\"end_hand\":"<<v.end_hand<<'}';return s.str();}
void phase1(Journal&j,const fs::path&input){
 auto all=maps(input);puts(j.dir()/"public.tsv",txt(input));std::ostringstream ready,packet;
 for(auto c:all){
  const int i=c.id;auto b=B::birth(c.seed,1,false,gnle3::law(0),U(i),world(i));auto g=G::birth(b);Owner o{std::move(b),std::move(g)};const auto&v=o.b.body();
  conserved(v);ck(v.step()==0&&v.reserve()==128&&v.at_source()&&o.b.history().size()==0,"not blank");j.row("birth",mark(i,0),",\"world\":",world(i),",\"seed\":",c.seed,",\"target\":",c.target,",\"state\":",physical(v),",\"life\":",lifecycle(o.b));
  while(!v.done()&&!o.b.blocked()){auto a=v.scout();auto s=v.scene();if(!a&&!v.step()&&s.object_seen[0]&&s.object_seen[1])a=A::Right;if(!a)break;auto p=motor(j,i,0,o.b,*a,"SCOUT");o.g.record_scout(p,o.b);if(!p.result.accepted)break;}
  ck(o.b.seal_exploration(),"scout cut");const bool lawful=o.b.prefix_ok()&&!v.done()&&!o.b.blocked()&&v.reserve()>0&&!v.view().holding;
  const std::array<int,4> cold{{3+int(rank(c.seed,1)&1),3+int(rank(c.seed,2)&1),3,3}};
  const bool prepared=lawful&&o.g.prepare_guide(o.b,c.target,rank(c.seed,0),cold);
  j.row("scout_end",mark(i,0),",\"lawful\":",bit(lawful),",\"prepared\":",bit(prepared),",\"target\":",c.target,",\"dest\":",prepared?xy(o.g.guide_destination()):"null",",\"state\":",physical(v));
  bool grant=false,phys=false,learned=false,admitted=false;
  if(prepared){ck(o.b.open_early(false)&&o.b.finish_early()&&o.b.guiding(),"old quiet preguide");grant=o.g.begin_guide(o.b);
   if(grant){while(auto op=o.g.next_guide(o.b)){auto p=motor(j,i,0,o.b,*op,"GUIDE");o.g.guide_receipt(p,o.b);}ck(o.g.guide_done(),"unsettled guide");}
   phys=grant&&o.g.guide_completed();learned=phys&&o.g.guided();
   if(phys){auto q=v.scene();ck(!v.view().holding&&q.object_seen[c.target-1]&&eq(q.object[c.target-1],o.g.guide_destination()),"false physical guide completion");}
   if(learned){ck(o.b.seal_guide(),"guide seal");admitted=o.g.seal_pair(o.b,rank(c.seed,3),rank(c.seed,4));}
  }
  if(!admitted)(void)o.b.finish_failed();
  j.row("guide_end",mark(i,0),",\"granted\":",bit(grant),",\"physical_complete\":",bit(phys),",\"learned\":",bit(learned),",\"name_eligible\":",bit(admitted),",\"pair\":",pair_json(o.g.pair()),",\"state\":",physical(v),",\"life\":",lifecycle(o.b),",\"mind\":",mind(o.g),",\"scene\":",seen(v),",\"source_bounds\":",estimate(o.b));
  if(admitted){auto p=o.g.pair();ck(bool(p),"actual two own sites");for(int n=0;n<2;++n)packet<<i<<'\t'<<n+1<<'\t'<<p->at[n].x<<'\t'<<p->at[n].y<<'\n';}
  ready<<i<<'\t'<<int(admitted)<<'\n';save(j,i,0,1,o);
 }
 puts(j.dir()/"GUIDE_ROSTER.tsv",ready.str());puts(j.dir()/"TEACHER_PACKET.tsv",packet.str());j.row("operator1_packet",",\"declarations\":",tickets(j.dir()/"TEACHER_PACKET.tsv").size(),",\"action_answers\":0");
}
void phase2(Journal&j,const fs::path&namefile){
 j.prev(1);auto all=maps(j.dir()/"public.tsv");auto rs=roster(j.dir()/"GUIDE_ROSTER.tsv");auto ts=tickets(j.dir()/"TEACHER_PACKET.tsv");auto ns=names(namefile,ts);puts(j.dir()/"NAMES.tsv",txt(namefile));std::ostringstream ready,packet;
 for(auto c:all){const int i=c.id;bool qready=false;if(rs[i]){
   auto o=reopen(j,i,0,1);const auto&v=o.b.body();const auto h=o.g.hand_bytes(),s=o.g.skill_bytes();auto p=o.g.pair();ck(o.g.guided()&&o.b.teaching()&&bool(p),"actual guide saved before teaching");
   for(int n=1;n<=2;++n){auto it=ns.find({i,n});ck(it!=ns.end(),"teacher pair incomplete");auto x=symbol(i,n);auto at=p->at[n-1];auto z=std::find_if(ts.begin(),ts.end(),[&](auto t){return t.id==i&&t.slot==n;});ck(z!=ts.end()&&eq(z->p,at),"teacher not same actual own site");auto prior=o.b.save();auto result=o.g.teach(o.b,x,n-1);ck(result==gnle17::PlaceStatus::Added&&prior==o.b.save()&&h==o.g.hand_bytes()&&s==o.g.skill_bytes(),"teaching changed physical/skill");j.row("teach",mark(i,0),",\"slot\":",n,",\"symbol\":",x,",\"name\":",js(it->second),",\"point\":",xy(at),",\"paid\":0");}
   auto places=o.g.place_bytes();ck(o.g.place_count()==2,"proper two names");auto prior=v.audit();auto e=gnle19::estimate(v,o.b.evidence());auto choice=gnle20::select_maintenance(v,o.b.evidence(),e,4,true);ck(o.b.open_window(choice.seek||choice.draw_here,true),"one delayed maintenance");window(j,i,o);auto after=v.audit();ck(h==o.g.hand_bytes()&&s==o.g.skill_bytes()&&places==o.g.place_bytes(),"maintenance modified learned memory");
   j.row("late_end",mark(i,0),",\"requested\":",bit(choice.seek||choice.draw_here),",\"reason\":",js(choice.reason),",\"fee\":",after.d-prior.d,",\"q\":",prior.s-after.s,",\"state\":",physical(v),",\"life\":",lifecycle(o.b));
   const int target=3-c.target;const auto sym=symbol(i,1);const auto dest=p->at[0];bool grant=false,success=false;
   if(o.b.named_work_ready()){auto z=o.g.resolve(o.b,target,sym);ck(z&&z->token==target&&eq(z->dest,dest),"correct current public name binding");grant=o.g.begin_named(o.b,target,sym);j.row("first_grant",mark(i,0),",\"granted\":",bit(grant),",\"target\":",target,",\"symbol\":",sym,",\"dest\":",xy(dest),",\"state\":",physical(v));
    if(grant){while(auto op=o.g.next_named(o.b)){auto p2=motor(j,i,0,o.b,*op,"FIRST");o.g.named_receipt(p2,o.b);}ck(o.g.named_done(),"unsettled first work");success=o.g.named_success();if(success){auto z=v.scene();ck(!v.view().holding&&z.object_seen[target-1]&&eq(z.object[target-1],dest),"false first completion");}ck(o.b.finish_job(success),"first formal settled");if(success)(void)o.b.settle_quiescent();}
   }
   if(!grant)(void)o.b.finish_failed();
   qready=success&&o.b.quiescent()&&!v.done()&&!o.b.blocked()&&!v.view().holding&&v.reserve()>0;
   ck(h==o.g.hand_bytes()&&s==o.g.skill_bytes()&&places==o.g.place_bytes(),"first work modified prior skill/place");
   j.row("first_end",mark(i,0),",\"granted\":",bit(grant),",\"success\":",bit(success),",\"eligible\":",bit(qready),",\"reason\":",js(grant?o.g.named_reason():"BODY_NOT_AVAILABLE"),",\"target\":",target,",\"dest\":",xy(dest),",\"state\":",physical(v),",\"life\":",lifecycle(o.b),",\"scene\":",seen(v),",\"job\":",job(o.b,1),",\"source_bounds\":",estimate(o.b),",\"memory_pins\":",frozen(o.g));save(j,i,0,2,o);
   if(qready)packet<<i<<"\t1\t2\t"<<ns.at({i,1})<<'\t'<<ns.at({i,2})<<'\n';
  }ready<<i<<'\t'<<int(qready)<<'\n';
 }
 puts(j.dir()/"QUIESCENT_ROSTER.tsv",ready.str());puts(j.dir()/"REQUEST_PACKET.tsv",packet.str());j.row("operator2_packet",",\"public_only\":true,\"requests_before_quiescent\":0");
}
struct Quest{std::array<std::uint32_t,2> syms{};std::array<std::string,2> labels{};};
using Requests=std::map<int,Quest>;
int slot1(int id){return id%4==1||id%4==2?1:2;}
Requests requests(const fs::path&f,const fs::path&packet,const Roster&rs){
 std::map<int,std::array<std::string,2>> l;std::istringstream in(txt(packet));std::string line;int last=0;
 while(std::getline(in,line)){auto v=split(line);ck(v.size()==5,"second operator public packet shape");int id=int(num(v[0]));ck(id>last&&id<=24&&rs[id]&&v[1]=="1"&&v[2]=="2"&&cjk_label(v[3])&&cjk_label(v[4])&&v[3]!=v[4],"second public identifiers and names");l[id]={v[3],v[4]};last=id;}
 for(int i=1;i<=24;++i)ck(rs[i]==bool(l.count(i)),"only actual settled first lives");
 Requests out;std::istringstream rr(txt(f));for(auto &[id,p]:l){Quest q;for(int k=0;k<2;++k){ck(bool(std::getline(rr,line)),"second actual request missing");auto v=split(line);int s=k?3-slot1(id):slot1(id);ck(v.size()==3&&num(v[0])==U(id)&&num(v[1])==U(k+1)&&v[2]==p[s-1],"second operator actual independent fixed balance request");q.syms[k]=symbol(id,s);q.labels[k]=v[2];}out.emplace(id,q);}
 ck(!std::getline(rr,line),"extra second requests");return out;
}
template<class C> std::string ch(const C&c){std::ostringstream s;s<<"{\"target\":"<<c.target<<",\"dest\":"<<xy(c.destination)<<",\"temporary\":"<<bit(c.temporary)<<",\"satisfied_mask\":"<<unsigned(c.satisfied_mask)<<",\"reason\":"<<js(c.reason)<<'}';return s.str();}
struct Witness{A op;Bytes pre,post;Paid receipt;};
bool sameobs(gnle15::OwnObs a,gnle15::OwnObs b){return a.hand==b.hand&&a.front==b.front&&a.wall==b.wall&&a.station==b.station&&a.x==b.x&&a.y==b.y;}
bool samereceipt(const Paid&a,const Paid&b){const auto&x=a.result;const auto&y=b.result;return a.commit.owner==b.commit.owner&&a.commit.world==b.commit.world&&a.commit.step==b.commit.step&&a.commit.observation==b.commit.observation&&a.commit.action==b.commit.action&&a.post_step==b.post_step&&sameobs(a.pre,b.pre)&&sameobs(a.post,b.post)&&x.accepted==y.accepted&&x.code==y.code&&x.cost==y.cost&&x.q==y.q&&x.total==y.total&&x.moved==y.moved&&x.picked==y.picked&&x.dropped==y.dropped&&x.picked_id==y.picked_id&&x.dropped_id==y.dropped_id&&x.halted==y.halted;}
struct Trace{std::vector<Witness> route;Bytes source,source_e,source_we;bool actual_draw=false,nonlocal=false,matched=false,mismatch=false;};
struct Seal{bool eligible=false,prior_consumed=false,unmet=false;unsigned already=0;};
std::string demand_summary(const B&b){const auto&w=b.demand_window();std::ostringstream s;s<<"{\"opened\":"<<bit(w.opened)<<",\"local\":"<<bit(w.local)<<",\"started\":"<<bit(w.started)<<",\"reached\":"<<bit(w.reached)<<",\"finished\":"<<bit(w.finished)<<",\"refused\":"<<bit(w.refused)<<",\"q\":"<<w.q<<",\"return_steps\":"<<w.return_steps<<",\"return_cost\":"<<w.return_cost<<",\"reason\":"<<js(w.status())<<'}';return s.str();}
struct Controls {
 bool idle=false,consumed=false,repeated=false,already=false,held=false,refused=false,terminal=false,tamper=false;
 void log(Journal&j,int id,int arm,const char*n,const char*reason,const B&b,U before,U after){j.row("control",mark(id,arm),",\"name\":",js(n),",\"reason\":",js(reason),",\"no_native_attempt\":true,\"pass\":true,\"prior_pin\":",before,",\"after_pin\":",after,",\"state\":",physical(b.body()),",\"history_pin\":",pin(b.history().save()));}
 void idle_check(Journal&j,int i,Owner&o){if(idle)return;auto prior=image(o);ck(!o.b.open_demand(true)&&same(prior,image(o)),"idle admission without new job");idle=true;log(j,i,0,"NO_TASK_WHILE_IDLE","ACTUAL_QUIESCENT_NO_JOB2",o.b,pin(prior.body),pin(o.b.save()));}
 void repeated_check(Journal&j,int i,int a,Owner&o,const std::array<P,2>&d){if(repeated||o.b.job_count()!=2)return;auto old=image(o);ck(!o.b.open_job(2,3,d)&&!o.b.open_demand(true)&&same(old,image(o)),"repeated old job or demand reactivated");repeated=true;log(j,i,a,"REPEAT_JOB2_ID","ACTUAL_SETTLED_JOB2",o.b,pin(old.body),pin(o.b.save()));}
 void consumed_check(Journal&j,int i,const Parts&before,const Quest&q){if(consumed)return;auto o=restore(before,i);if(!o.b.opportunity_used())return;auto original=o.b.body().save(),h=o.b.history().save();ck(o.g.begin_joint(o.b,q.syms,true),"actual negative prior consumed typed job");ck(!o.b.demand_eligible(),"prior consumed opportunity eligible");ck(o.b.open_demand(true)&&!o.b.next_window()&&original==o.b.body().save()&&h==o.b.history().save()&&!o.b.demand_submitted(),"prior consumed admitted a second motor");consumed=true;log(j,i,0,"PRIOR_CONSUMED_NO_EXTRA","ACTUAL_PRIOR_CONSUMED_COPY",o.b,pin(original),pin(o.b.body().save()));}
 void already_check(Journal&j,int i,const B&b){if(already)return;ck(b.job_count()==2&&!b.demand_submitted()&&b.demand_window().q==0,"already satisfied consumed resource");already=true;log(j,i,0,"ALREADY_SATISFIED_NO_MAINTENANCE","NATURAL_ALL_CONDITIONS_ALREADY_MET",b,pin(b.body().save()),pin(b.body().save()));}
 void stopped_check(Journal&j,int i,int a,const Parts&p){auto o=restore(p,i);const auto&v=o.b.body();bool h=v.view().holding&&!held,r=o.b.blocked()&&!refused,t=v.done()&&!terminal;if(!(h||r||t))return;auto before=image(o);ck(!o.b.named_work_ready()&&!o.b.open_demand(true),"stopped authority reactivated");if(auto pm=o.g.pair())ck(!o.b.open_job(2,3,pm->at),"held/refused/terminal reopened valid named grant");ck(same(before,image(o)),"negative stopped copy mutated");if(h){held=true;log(j,i,a,"STOPPED_HELD","ACTUAL_HELD_COPY",o.b,pin(before.body),pin(o.b.save()));}if(r){refused=true;log(j,i,a,"STOPPED_REFUSED","ACTUAL_REFUSED_COPY",o.b,pin(before.body),pin(o.b.save()));}if(t){terminal=true;log(j,i,a,"STOPPED_TERMINAL","ACTUAL_TERMINAL_COPY",o.b,pin(before.body),pin(o.b.save()));}}
 void tamper_check(Journal&j,int i,int a,const Parts&p,const B&b){if(tamper||!b.opportunity_used())return;bool witness=false;for(unsigned q=0;q<b.history().size();++q){auto e=b.history().at(q);if(e.phase==gnle25b::EventPhase::Late||e.phase==gnle25b::EventPhase::Demand){witness=true;break;}}if(!witness)return;auto x=p.body;size_t at=21;for(int z=0;z<4;++z){ck(at+4<=x.size(),"bounded tamper section");size_t n=0;for(int k=0;k<4;++k)n|=size_t(x[at+k])<<(8*k);at+=4;ck(n<=x.size()-at,"tamper within existing wire");at+=n;}ck(at+26+8<x.size()&&x[at+25]!=0,"consumed tamper actual history");x[at+25]=0;auto sum=pin(Bytes(x.begin(),x.end()-8));for(int k=0;k<8;++k)x[x.size()-8+k]=std::uint8_t(sum>>(8*k));bool rejected=false;try{auto invalid=B::restore(x,U(i),world(i));(void)invalid;}catch(const std::exception&){rejected=true;}ck(rejected&&p.body==b.save(),"semantic consumed tamper accepted or original changed");put(j.dir()/"tampered-consumed-body.bin",x);put(j.dir()/"original-consumed-body.bin",p.body);tamper=true;log(j,i,a,"SEMANTIC_CONSUMED_REJECT","ACTUAL_PAID_MAINTENANCE_HISTORY_REHASHED_COPY",b,pin(p.body),pin(b.save()));}
 void finish(Journal&j){auto one=[&](const char*n,bool x){j.row("control_summary",",\"name\":",js(n),",\"status\":",js(x?"PASS":"UNVERIFIED_NO_NATURAL_CASE"));};one("NO_TASK_WHILE_IDLE",idle);one("PRIOR_CONSUMED_NO_EXTRA",consumed);one("REPEAT_JOB2_ID",repeated);one("ALREADY_SATISFIED_NO_MAINTENANCE",already);one("STOPPED_HELD",held);one("STOPPED_REFUSED",refused);one("STOPPED_TERMINAL",terminal);one("SEMANTIC_CONSUMED_REJECT",tamper);}
};
Seal certify(const Owner&o,const Quest&q){
 const auto&b=o.b;const auto&v=b.body();const auto e=gnle19::estimate(v,b.evidence());Seal z;const auto scene=v.scene();for(int k=0;k<2;++k){auto g=o.g.resolve(b,k+1,q.syms[k]);ck(g&&g->token==k+1&&scene.object_seen[k],"actual own later target");if(eq(scene.object[k],g->dest))z.already|=1u<<k;}
 z.unmet=z.already!=3;z.prior_consumed=b.opportunity_used();
 z.eligible=z.unmet&&!z.prior_consumed&&b.quiescent()&&b.fresh_quiescent()&&!b.blocked()&&!v.done()&&!v.view().holding&&v.reserve()>0&&v.reserve()<=64&&b.late_window().opened&&b.late_window().finished&&b.late_window().reason==gnle25b::Why::Quiet&&!b.late_window().paid_steps()&&!b.late_window().refused&&e.source&&e.route&&e.upper>=0&&e.steps_hi>=0&&v.reserve()>=e.upper+1&&v.view().remaining>=e.steps_hi+1&&e.q_lo>e.upper+1&&e.q_lo>1&&(v.at_source()?v.positive_draw_available():bool(v.toward_source()));
 return z;
}
Trace run_joint(Journal&j,int i,int arm,Owner&o,const Quest&q,const Seal&sealed,Controls&ctrl,const Trace*ref=nullptr){
 const auto&v=o.b.body();auto pm=o.g.pair();ck(bool(pm)&&o.b.fresh_quiescent()&&o.b.job_count()==1&&o.b.quiescent(),"joint only actual reopened first");
 std::array<P,2> d{{pm->at[q.syms[0]==symbol(i,1)?0:1],pm->at[q.syms[1]==symbol(i,1)?0:1]}};
 auto h=o.g.hand_bytes(),s=o.g.skill_bytes(),pl=o.g.place_bytes();auto pre=v.audit();auto first=job(o.b,1);auto original=image(o);
 ck(same(original,image(o)),"initial exact owner");const bool ask=arm!=0,diag=arm==2;
 j.row("request_reveal",mark(i,arm),",\"objects\":[1,2],\"symbols\":[",q.syms[0],",",q.syms[1],"],\"labels\":[",js(q.labels[0]),",",js(q.labels[1]),"],\"dests\":[",xy(d[0]),",",xy(d[1]),"],\"state\":",physical(v),",\"scene\":",seen(v),",\"source_bounds\":",estimate(o.b),",\"already_mask\":",sealed.already,",\"first_memory_pins\":",frozen(o.g));
 bool grant=o.g.begin_joint(o.b,q.syms,true),success=false;Trace trace;
 j.row("second_grant",mark(i,arm),",\"granted\":",bit(grant),",\"life\":",lifecycle(o.b),",\"eligible\":",bit(grant&&o.b.demand_eligible()));
 ck(grant,"actual previously valid typed whole goal refused unexpectedly");ck(o.b.demand_deciding()&&o.b.demand_eligible()==sealed.eligible,"actual demand eligibility differs from presealed own state");
 ck(!ask||sealed.eligible,"duplicate equivalent branch");
 ck(o.b.open_demand(ask,diag),"actual single demand decision");size_t n=0;bool matched=true;
 while(auto op=o.b.next_window()){
   ck(*op==A::Forward||*op==A::Left||*op==A::Right||*op==gnle18::Draw,"nonmaintenance new motor");auto prior=v.save();
   if(diag&&(!ref||n>=ref->route.size()||*op!=ref->route[n].op||prior!=ref->route[n].pre||*op==gnle18::Draw)){matched=false;break;}
   if(*op==gnle18::Draw&&arm==1&&std::any_of(trace.route.begin(),trace.route.end(),[](auto&w){return w.receipt.result.moved;})){
       trace.source=prior;trace.source_e=o.b.evidence().save(v);trace.source_we=o.b.work_evidence().save(v);trace.nonlocal=true;
   }
   auto r=motor(j,i,arm,o.b,*op,"DEMAND");
   if(diag){if(!samereceipt(r,ref->route[n].receipt)||v.save()!=ref->route[n].post){matched=false;break;}++n;}
   else if(arm==1){if(*op==gnle18::Draw){trace.actual_draw=r.result.accepted;}else trace.route.push_back({*op,std::move(prior),v.save(),r});}
 }
 if(diag){
   ck(ref&&ref->actual_draw&&ref->nonlocal,"C0 only actual nonlocal returned Draw");
   matched=matched&&n==ref->route.size()&&o.b.diagnostic_contact()&&v.save()==ref->source&&o.b.evidence().save(v)==ref->source_e&&o.b.work_evidence().save(v)==ref->source_we;
   if(matched){trace.matched=true;put(j.dir()/("source-c0-"+std::to_string(i)+".bin"),v.save());put(j.dir()/("source-c0-E-"+std::to_string(i)+".bin"),o.b.evidence().save(v));put(j.dir()/("source-c0-WE-"+std::to_string(i)+".bin"),o.b.work_evidence().save(v));ck(o.b.close_diagnostic(),"actual matched no-Draw contact seal");}
   else {trace.mismatch=true;ck(o.b.abort_diagnostic(),"actual mismatched diagnostic must stop");}
   j.row("diagnostic",mark(i,arm),",\"match\":",bit(matched),",\"matched_nav\":",n,",\"required_nav\":",ref->route.size(),",\"state\":",physical(v),",\"source_pre_draw_pin\":",pin(ref->source));
 }
 if(arm==1&&trace.actual_draw&&trace.nonlocal){put(j.dir()/("source-b1-"+std::to_string(i)+".bin"),trace.source);put(j.dir()/("source-b1-E-"+std::to_string(i)+".bin"),trace.source_e);put(j.dir()/("source-b1-WE-"+std::to_string(i)+".bin"),trace.source_we);}
 const auto after_maint=v.audit();ck(h==o.g.hand_bytes()&&s==o.g.skill_bytes()&&pl==o.g.place_bytes()&&first==job(o.b,1),"maintenance changed original skill/task");
 ck(after_maint.r-pre.r==pre.s-after_maint.s-(after_maint.d-pre.d),"actual demand net accounting");
 if(!ask||diag)ck(pre.s==after_maint.s&&pre.draws==after_maint.draws,"stay or no-Draw diagnostic drew");
 if(!ask)ck(pre.step==after_maint.step&&pre.d==after_maint.d&&pre.r==after_maint.r,"B0 gained/paid maintenance");
 if(sealed.already==3){ck(!ask&&pre.step==after_maint.step&&pre.r==after_maint.r,"already fulfilled external task used resource");ctrl.already_check(j,i,o.b);}
 j.row("demand_end",mark(i,arm),",\"requested\":",bit(ask),",\"eligible\":",bit(sealed.eligible),",\"prior_consumed\":",bit(sealed.prior_consumed),",\"submitted\":",bit(o.b.demand_submitted()),",\"q\":",pre.s-after_maint.s,",\"steps\":",after_maint.step-pre.step,",\"fee\":",after_maint.d-pre.d,",\"net\":",after_maint.r-pre.r,",\"window\":",demand_summary(o.b),",\"state\":",physical(v),",\"life\":",lifecycle(o.b));
 unsigned motors=0;while(auto op=o.g.next_joint(o.b)){ck(int(*op)>=0&&int(*op)<=4,"joint extra motor");auto r=motor(j,i,arm,o.b,*op,"SECOND");++motors;o.g.joint_receipt(r,o.b);}
 ck(o.g.joint_done(),"unsettled second real work");success=o.g.joint_success();
 if(success){auto z=v.scene();ck(!v.view().holding&&z.object_seen[0]&&z.object_seen[1]&&eq(z.object[0],d[0])&&eq(z.object[1],d[1]),"false whole joint completion");}
 ck(o.b.finish_job(success),"actual whole joint formal settle");if(success)(void)o.b.settle_quiescent();
 auto end=v.audit();ck(h==o.g.hand_bytes()&&s==o.g.skill_bytes()&&pl==o.g.place_bytes()&&first==job(o.b,1),"new task rewrote old memory/actual work");ck(end.s==after_maint.s&&end.draws==after_maint.draws&&end.r==after_maint.r-(end.d-after_maint.d),"new work minted resource");
 j.row("second_end",mark(i,arm),",\"granted\":true,\"success\":",bit(success),",\"reason\":",js(o.g.joint_reason()),",\"motors\":",motors,",\"paid\":",end.step-after_maint.step,",\"fee\":",end.d-after_maint.d,",\"all_paid\":",end.step-pre.step,",\"all_fee\":",end.d-pre.d,",\"temp_count\":",o.g.joint_temp_count(),",\"state\":",physical(v),",\"life\":",lifecycle(o.b),",\"scene\":",seen(v),",\"job\":",job(o.b,2),",\"source_bounds\":",estimate(o.b),",\"memory_pins\":",frozen(o.g));save(j,i,arm,3,o);
 ctrl.repeated_check(j,i,arm,o,d);ctrl.tamper_check(j,i,arm,image(o),o.b);
 return trace;
}
void phase3(Journal&j,const fs::path&requestfile){
 j.prev(1);j.prev(2);const auto rs=roster(j.dir()/"QUIESCENT_ROSTER.tsv");auto gs=roster(j.dir()/"GUIDE_ROSTER.tsv");std::optional<Requests> all;bool first=true;Controls ctrl;std::ostringstream aliases;
 for(int i=1;i<=24;++i){
  if(!rs[i]){auto st=gs[i]?2:1;ctrl.stopped_check(j,i,0,unpack(get(cut(j.dir(),i,0,st)),i,0,st));aliases<<i<<"\t0\t0\t0\n";continue;}
  auto old=get(cut(j.dir(),i,0,2));auto common=unpack(old,i,0,2);Seal sealed;Quest q;
  {auto o=reopen(j,i,0,2);ck(o.b.quiescent()&&o.b.fresh_quiescent()&&o.b.job_count()==1&&!o.b.active_work(),"actual fresh quiescent life");
   auto prior=image(o);const auto start=std::chrono::steady_clock::now();const int target_ms=first?3000:1000;std::this_thread::sleep_for(std::chrono::milliseconds(target_ms));const auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count();auto post=image(o);
   ck(ms>=target_ms&&same(prior,post)&&o.b.quiescent()&&o.b.job_count()==1,"idle changed owner");
   j.row("idle",mark(i,0),",\"elapsed_ms\":",ms,",\"required_ms\":",target_ms,",\"body_pin\":",pin(prior.body),",\"guide_pin\":",pin(prior.guide),",\"exact_bytes\":true,\"no_second_grant\":true,\"state\":",physical(o.b.body()),",\"life\":",lifecycle(o.b));first=false;ctrl.idle_check(j,i,o);ctrl.tamper_check(j,i,0,prior,o.b);
   if(!all){all=requests(requestfile,j.dir()/"REQUEST_PACKET.tsv",rs);puts(j.dir()/"REQUESTS.tsv",txt(requestfile));}
   q=all->at(i);j.row("external_goal_arrived",mark(i,0),",\"symbols\":[",q.syms[0],",",q.syms[1],"],\"labels\":[",js(q.labels[0]),",",js(q.labels[1]),"],\"state\":",physical(o.b.body()),",\"one_new_external_goal\":true");
   sealed=certify(o,q);ck(same(prior,image(o)),"own comparison decision mutated actor");
   j.row("policy_seal",mark(i,0),",\"B0_arm\":0,\"B1_arm\":",int(sealed.eligible),",\"unmet\":",bit(sealed.unmet),",\"already_mask\":",sealed.already,",\"prior_consumed\":",bit(sealed.prior_consumed),",\"eligible\":",bit(sealed.eligible),",\"source_bounds\":",estimate(o.b),",\"state\":",physical(o.b.body()),",\"scene\":",seen(o.b.body()),",\"late_window_status\":",js(o.b.late_window().status()),",\"late_quiet\":",bit(o.b.late_window().reason==gnle25b::Why::Quiet),",\"late_paid_steps\":",o.b.late_window().paid_steps(),",\"late_refused\":",bit(o.b.late_window().refused),",\"local\":",bit(o.b.body().at_source()),",\"own_native_route\":",bit(o.b.body().at_source()?o.b.body().positive_draw_available():bool(o.b.body().toward_source())),",\"future_work_cost_peek\":false");
   (void)run_joint(j,i,0,o,q,sealed,ctrl);
  }
  if(sealed.prior_consumed)ctrl.consumed_check(j,i,common,q);
  // Source-only negative checks use stable restored actual final states,
  // never advance native physics and never reactivate a failed life.
  ctrl.stopped_check(j,i,0,unpack(get(cut(j.dir(),i,0,3)),i,0,3));
  Trace t;bool diagnostic=false;
  if(sealed.eligible){
   {auto o=restore(common,i);record(j,"comparison_reopen",i,1,2,o,old);t=run_joint(j,i,1,o,q,sealed,ctrl);}
   ctrl.stopped_check(j,i,1,unpack(get(cut(j.dir(),i,1,3)),i,1,3));
   if(t.actual_draw&&t.nonlocal){auto o=restore(common,i);record(j,"comparison_reopen",i,2,2,o,old);auto result=run_joint(j,i,2,o,q,sealed,ctrl,&t);diagnostic=true;(void)result;}
  }
  aliases<<i<<"\t1\t"<<int(sealed.eligible)<<'\t'<<int(diagnostic)<<'\n';
 }
 if(!all){all=requests(requestfile,j.dir()/"REQUEST_PACKET.tsv",rs);puts(j.dir()/"REQUESTS.tsv",txt(requestfile));ck(all->empty(),"no task without qualified body");}
 puts(j.dir()/"ALIASES.tsv",aliases.str());ctrl.finish(j);
}
} // namespace eng25b
int main(int argc,char**argv){try{using namespace eng25b;ck(argc==4,"p1 MAPS RAW | p2 NAMES RAW | p3 REQUESTS RAW");std::string ph=argv[1];int stage=ph=="p1"?1:ph=="p2"?2:ph=="p3"?3:0;ck(stage>0,"phase args");Journal j(argv[3],stage);if(stage==1)phase1(j,argv[2]);else if(stage==2)phase2(j,argv[2]);else phase3(j,argv[2]);j.close();return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
