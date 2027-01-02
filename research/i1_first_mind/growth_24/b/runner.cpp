// GNLE22 Stage B: common actual first life; one independent name batch;
// six separate lawful continuations of the same settled cut. No new engine.
#include "session_survey.hpp"
#include "../../guided_preview_01/valid_label.hpp"
#include "learning_recorder.hpp"
#include "../../growth_23/eval_io21.hpp"
#include <array>
#include <iostream>
#include <map>
#include <tuple>
namespace run22 {
using namespace eval21;
using S=gnle22b::Session;using P=gnle21::PaidBody;using A=gnle::Action;using Pred=gnle22b::Predictor;
using namespace gnle22a2::record_detail;
const char* bit(bool b){return b?"true":"false";}
std::string js(const std::string&s){std::ostringstream o;o<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')o<<'\\'<<char(c);else if(c<32)o<<' ';else o<<char(c);}o<<'"';return o.str();}
std::string label(int i){return "B22Owner"+std::to_string(i);}
U world(int i){return 250000U+U(i);}
struct Entry{int id;U seed;int target;};
std::vector<Entry> maps(const std::string&s){std::vector<Entry>v;std::set<U>seeds;std::istringstream f(s);std::string z;while(std::getline(f,z)){auto x=split(z);eval21::ck(x.size()==3&&v.size()<24,"input shape");U i=num(x[0]),seed=num(x[1]),t=num(x[2]);eval21::ck(i==v.size()+1&&seed&&seed<=UINT32_MAX&&seeds.insert(seed).second&&t==1+(i+1)%2,"input order");v.push_back({int(i),seed,int(t)});}eval21::ck(v.size()==24,"24 births");return v;}
class Bounded:public std::streambuf{
 std::streambuf* f_;size_t rem_;
public:
 Bounded(std::streambuf*f,size_t cap):f_(f),rem_(cap){}
 std::streamsize xsputn(const char*s,std::streamsize n)override{eval21::ck(n>=0&&size_t(n)<=rem_,"raw evidence cap");auto r=f_->sputn(s,n);eval21::ck(r==n,"raw write");rem_-=size_t(r);return r;}
 int_type overflow(int_type c)override{if(traits_type::eq_int_type(c,traits_type::eof()))return traits_type::not_eof(c);eval21::ck(rem_>0,"raw cap");auto x=f_->sputc(traits_type::to_char_type(c));eval21::ck(!traits_type::eq_int_type(x,traits_type::eof()),"raw write");--rem_;return x;}
 int sync()override{return f_->pubsync();}
};
struct File {
 std::ofstream raw;Bounded bounded;std::ostream out;
 File(const fs::path&p,size_t cap):raw(p,std::ios::binary),bounded(raw.rdbuf(),cap),out(&bounded){eval21::ck(bool(raw),"raw file");out.exceptions(std::ios::badbit|std::ios::failbit);}
};
struct Meta{
 fs::path dir;int phase;File file;unsigned seq=0;unsigned paid=0,tries=0,fee=0;size_t private_max=0;
 Meta(fs::path p,int ph):dir(std::move(p)),phase(ph),file(dir/("p"+std::to_string(ph)+".jsonl"),1024u*1024){}
 template<class...T>void row(const char*t,T&&...x){auto&o=file.out;o<<"{\"type\":"<<js(t)<<",\"seq\":"<<++seq<<",\"pid\":"<<::getpid()<<",\"phase\":"<<phase;(o<<...<<x);o<<"}\n"<<std::flush;}
 void prev(int ph){auto z=split(txt(dir/("p"+std::to_string(ph)+".done"),256));eval21::ck(z.size()==4,"phase predecessor");U p=num(z[0]);eval21::ck(p>1&&p<=U(std::numeric_limits<pid_t>::max())&&p!=U(::getpid()),"not fresh PID");int r=::kill(pid_t(p),0);eval21::ck(r<0&&errno==ESRCH,"previous native process alive/reused");row("predecessor",",\"old_phase\":",ph,",\"old_pid\":",p,",\"reaped\":true");}
 void receipt(const gnle21::Paid&r){++tries;if(r.result.accepted){++paid;fee+=r.result.cost;}}
 void close(){row("aggregate",",\"accepted\":",paid,",\"attempts\":",tries,",\"charge\":",fee,",\"private_max\":",private_max);puts(dir/("p"+std::to_string(phase)+".done"),std::to_string(::getpid())+"\t"+std::to_string(paid)+"\t"+std::to_string(tries)+"\t"+std::to_string(fee));}
};
std::string mark(int i,int a){return ",\"id\":"+std::to_string(i)+",\"arm\":"+std::to_string(a);}
std::string pos(gnle8::Point p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
U pin(const Bytes&b){return gnle7::checksum(b);}
std::string status(Meta&l,const S&s){
 const auto&b=s.body();const auto&w=s.paid().window();auto own=b.scene();size_t extra=s.survey_manager_bytes();const size_t private_total=s.private_bytes()+2*Pred::WireSize;
 eval21::ck(private_total<=65536&&extra<=1024&&b.step()>=0&&b.step()<=128&&b.reserve()==128-b.cost()+w.q,"state/survey budget");
 l.private_max=std::max(l.private_max,private_total);std::ostringstream o;
 o<<"{\"stage\":"<<js(s.stage())<<",\"paused\":"<<bit(s.paused())<<",\"guided\":"<<bit(s.guided())<<",\"guided_object\":"<<s.guided_object()<<",\"places\":"<<s.place_count()<<",\"r\":"<<b.reserve()<<",\"s\":"<<192-b.reserve()-b.cost()<<",\"d\":"<<b.cost()<<",\"step\":"<<b.step()<<",\"remaining\":"<<b.view().remaining<<",\"hand\":"<<b.view().holding<<",\"terminal\":"<<bit(b.done())<<",\"blocked\":"<<bit(s.paid().blocked())<<",\"local\":"<<pos(own.body)<<",\"objects\":["<<pos(own.object[0])<<","<<pos(own.object[1])<<"],\"seen\":["<<own.object_seen[0]<<","<<own.object_seen[1]<<"],\"job_issued\":"<<bit(s.job_issued())<<",\"work_success\":"<<bit(s.work_success())<<",\"survey_used\":"<<bit(s.survey_used())<<",\"window_opened\":"<<bit(w.opened)<<",\"window_finished\":"<<bit(w.finished)<<",\"window_q\":"<<w.q<<",\"window_fee\":"<<w.paid_cost()<<",\"window_net\":"<<w.net()<<",\"hand_pin\":"<<pin(s.hand_bytes())<<",\"skill_pin\":"<<pin(s.skill_bytes())<<",\"place_pin\":"<<pin(s.place_bytes())<<",\"body_pin\":"<<pin(s.paid().save())<<",\"attempts\":"<<s.attempts()<<",\"private_bytes\":"<<private_total<<",\"learner_conservative_bytes\":"<<2*Pred::WireSize<<",\"manager_bytes\":"<<extra<<"}";return o.str();
}
struct Parts{Bytes session;Pred::Bytes learner;};
Bytes joint(int i,int st,int a,const Parts&p){
 Bytes b={'G','N','2','2','B','J','T','1'};
 for(U x:{U(i),world(i),U(st),U(a+1),U(p.session.size()),U(p.learner.size())})word(b,x);
 b.insert(b.end(),p.session.begin(),p.session.end());b.insert(b.end(),p.learner.begin(),p.learner.end());word(b,pin(b));eval21::ck(b.size()<=16384,"joint save cap");return b;
}
Parts unjoint(const Bytes&b,int i,int st,int a){
 const Bytes m={'G','N','2','2','B','J','T','1'};eval21::ck(b.size()>=64&&b.size()<=16384&&std::equal(m.begin(),m.end(),b.begin()),"wrong joint header");size_t o=8;
 eval21::ck(grab(b,o)==U(i)&&grab(b,o)==world(i)&&grab(b,o)==U(st)&&grab(b,o)==U(a+1),"wrong cut identity");U n=grab(b,o),e=grab(b,o);eval21::ck(n<=16384&&e==Pred::WireSize&&o+n+e+8==b.size(),"joint size");Parts p;p.session.assign(b.begin()+o,b.begin()+o+n);o+=n;std::copy(b.begin()+o,b.begin()+o+e,p.learner.begin());o+=e;U check=pin(Bytes(b.begin(),b.begin()+o));eval21::ck(grab(b,o)==check,"joint checksum");return p;
}
fs::path file(const fs::path&d,int i,int st,int a){return d/("cut"+std::to_string(st)+"-"+std::to_string(i)+"-"+std::to_string(a+1)+".bin");}
std::string predhex(Pred::Bytes p){static const char*hex="0123456789abcdef";std::string x;for(auto v:p){x+=hex[v>>4];x+=hex[v&15];}return x;}
void save(Meta&l,int i,int st,int a,const S&s,const Pred&model){
 Parts p{s.save(),model.save()};auto b=joint(i,st,a,p);put(file(l.dir,i,st,a),b);l.row("save",mark(i,a),",\"stage\":",st,",\"bytes\":",b.size(),",\"pin\":",pin(b),",\"learner\":",js(predhex(p.learner)),",\"state\":",status(l,s));}
struct Owner{S s;Pred p;};
Owner reopen(Meta&l,int i,int st,int a){
 auto raw=get(file(l.dir,i,st,a));auto p=unjoint(raw,i,st,a);auto s=S::load(p.session,label(i),U(i),world(i));auto m=Pred::restore(p.learner);
 eval21::ck(s.save()==p.session&&m.save()==p.learner&&s.paused(),"fresh exact cut");
 l.row("reopen",mark(i,a),",\"stage\":",st,",\"bytes\":",raw.size(),",\"pin\":",pin(raw),",\"learner\":",js(predhex(m.save())),",\"state\":",status(l,s));return {std::move(s),std::move(m)};
}
void private_files(Meta&l,const S&s,int i,int st,int a){
 const auto base="private-"+std::to_string(st)+"-"+std::to_string(i)+"-"+std::to_string(a+1);
 put(l.dir/(base+"-hand.bin"),s.hand_bytes());put(l.dir/(base+"-skill.bin"),s.skill_bytes());put(l.dir/(base+"-place.bin"),s.place_bytes());
}
class StageRecorder{
 std::ostream& o_;Meta& l_;int id_,arm_;Snapshot prev_;unsigned seq_=0;
public:
 StageRecorder(std::ostream&o,Meta&l,int i,int a,const P&p):o_(o),l_(l),id_(i),arm_(a),prev_(snap(p)){
  o_<<"{\"type\":\"init\",\"id\":"<<id_<<",\"arm\":"<<arm_<<",\"seq\":0,\"state\":";snapshot(o_,prev_);o_<<"}\n"<<std::flush;
 }
 void receipt(const gnle21::Paid&p,const P&b,const char*ctx){
  eval21::ck(p.commit.owner==U(id_)&&p.commit.world==world(id_)&&p.commit.step==prev_.step&&p.post_step==b.body().step()&&sameown(p.pre,gnle15::capture(prev_.view,prev_.pose)),"foreign/discontinuous receipt");
  auto now=snap(b);const auto&r=p.result;const std::string c(ctx);bool scope=(l_.phase==2&&c=="MAINTENANCE")||(l_.phase==3&&(c=="SURVEY"||c=="NAMED"));eval21::ck(scope,"unexpected external activity");
  eval21::ck((c=="MAINTENANCE"&&(int(p.commit.action)<=2||p.commit.action==gnle18::Draw))||(c=="SURVEY"&&int(p.commit.action)<=2)||(c=="NAMED"&&int(p.commit.action)<=4),"out of scope motor");
  eval21::ck(now.step==prev_.step+int(r.accepted)&&now.d==prev_.d+r.cost&&now.r==prev_.r-r.cost+r.q&&now.s==prev_.s-r.q&&r.total==now.d&&sameown(p.post,gnle15::capture(now.view,now.pose)),"receipt payment disagreement");
  auto n=novelty(prev_,now);if(!r.moved)eval21::ck(prev_.visible==now.visible,"stationary novelty");
  if(!r.accepted)eval21::ck(!r.cost&&!r.q&&!r.moved&&!r.picked&&!r.dropped&&samepose(prev_,now)&&sameview(prev_,now),"refusal changed physical state");
  l_.receipt(p);
  o_<<"{\"type\":\"receipt\",\"id\":"<<id_<<",\"arm\":"<<arm_<<",\"seq\":"<<++seq_<<",\"context\":"<<js(c)<<",\"action\":"<<int(p.commit.action)<<",\"accepted\":"<<int(r.accepted)<<",\"code\":"<<js(code(r.code))<<",\"fee\":"<<r.cost<<",\"q\":"<<r.q<<",\"moved\":"<<int(r.moved)<<",\"pick\":"<<r.picked_id<<",\"drop\":"<<r.dropped_id<<",\"pre\":";snapshot(o_,prev_);o_<<",\"post\":";snapshot(o_,now);o_<<",\"new\":";newpoints(o_,n);o_<<"}\n"<<std::flush;prev_=now;
 }
};
struct PointTicket{int i,slot;gnle8::Point p;};
int coord(const std::string&s){int v=0;auto r=std::from_chars(s.data(),s.data()+s.size(),v);eval21::ck(r.ec==std::errc{}&&r.ptr==s.data()+s.size()&&v>=-12&&v<=12,"invalid legitimate site");return v;}
std::vector<PointTicket> tickets(std::string s){
 std::istringstream f(s);std::string z;std::vector<PointTicket> out;int last=0;
 while(std::getline(f,z)){auto v=split(z);eval21::ck(v.size()==4,"public name packet");int i=int(num(v[0])),a=int(num(v[1]));eval21::ck(i>=1&&i<=24&&a==(out.size()%2?2:1)&&(a==1?i>last:i==last),"public point order");
  last=i;out.push_back({i,a,{coord(v[2]),coord(v[3])}});
 }eval21::ck(out.size()%2==0&&out.size()<=48,"public packet count");return out;
}
using Names=std::array<std::array<std::string,2>,25>;
Names names(const std::string&s,const std::vector<PointTicket>&q){
 Names a{};std::set<std::string> used;std::istringstream f(s);std::string z;size_t j=0;
 while(std::getline(f,z)){auto v=split(z);eval21::ck(v.size()==3&&j<q.size(),"teacher row");auto t=q[j++];eval21::ck(num(v[0])==U(t.i)&&num(v[1])==U(t.slot)&&guided01::label_ok(v[2])&&used.insert(v[2]).second,"teacher distinct legal label");a[t.i][t.slot-1]=v[2];}
 eval21::ck(j==q.size(),"missing actual declaration");return a;
}
void phase1(Meta&l,const fs::path&in){
 auto text=txt(in);auto m=maps(text);puts(l.dir/"public.tsv",text);
 File actions(l.dir/"prefix.jsonl",7u*1024*1024),pred(l.dir/"predictions.jsonl",3u*1024*1024);std::ostringstream packet;
 for(auto x:m){int i=x.id;auto s=S::birth(label(i),x.seed,U(i),world(i),true);
  l.row("birth",mark(i,-1),",\"seed\":",x.seed,",\"first_object\":",x.target,",\"state\":",status(l,s));
  gnle22b::LearningRecorder r(actions.out,pred.out);r.init(s.paid());auto sink=[&](const gnle21::Paid&p,const P&b,const char*c){eval21::ck(!p.result.q&&int(p.commit.action)<=4,"prefix outside scope");l.receipt(p);r.receipt(p,b,c);};
  auto e=s.explore(sink);r.freeze_exploration(s.paid());l.row("explore_end",mark(i,-1),",\"result\":",js(e),",\"state\":",status(l,s),",\"scout_predictor\":",js(predhex(r.scout().save())));
  auto g=e=="EXPLORED"?s.guide(x.target,sink):std::string("EXPLORATION_NOT_ADMITTED");r.freeze_guide(s.paid());
  const auto&p=r.full();bool qualified=g=="GUIDED"&&s.guided()&&s.candidates().has_value();
  private_files(l,s,i,0,-1);auto model=p.save();put(l.dir/("learner-"+std::to_string(i)+".bin"),Bytes(model.begin(),model.end()));
  l.row("guide_end",mark(i,-1),",\"result\":",js(g),",\"qualified\":",bit(qualified),",\"learner\":",js(predhex(model)),",\"state\":",status(l,s));
  if(qualified){save(l,i,1,-1,s,p);auto q=*s.candidates();for(int j=0;j<2;++j)packet<<i<<'\t'<<j+1<<'\t'<<q.at[j].x<<'\t'<<q.at[j].y<<'\n';}
  else if(s.stranded()||s.guided()){
   // Supported unsuccessful state retained, but never a second grant.
   save(l,i,1,-1,s,p);}
 }
 puts(l.dir/"TEACHER_PACKET.tsv",packet.str());l.row("packet_sealed",",\"declarations\":",tickets(packet.str()).size(),",\"physical_teacher_answers\":0");
}
void phase2(Meta&l,const fs::path&teacher){
 l.prev(1);const auto packet=txt(l.dir/"TEACHER_PACKET.tsv");auto tt=tickets(packet);auto nt=txt(teacher);const auto n=names(nt,tt);puts(l.dir/"NAMES.tsv",nt);
 auto m=maps(txt(l.dir/"public.tsv"));File actions(l.dir/"maintenance.jsonl",2u*1024*1024);
 std::ostringstream later,roster;int ready=0;
 for(auto x:m){int i=x.id;if(n[i][0].empty()){
   l.row("no_names",mark(i,-1),",\"reason\":\"NO_LEGAL_ACTUAL_PAIR\"");roster<<i<<"\t0\n";continue;}
  auto o=reopen(l,i,1,-1);auto& s=o.s;auto original=o.p.save();auto hand=s.hand_bytes(),skill=s.skill_bytes();
  eval21::ck(s.guided()&&s.place_count()==0&&!s.job_issued()&&!s.survey_used()&&s.candidates(),"teacher unqualified prior state");
  auto q=*s.candidates();for(auto t:tt)if(t.i==i)eval21::ck(q.at[t.slot-1].x==t.p.x&&q.at[t.slot-1].y==t.p.y,"public point not own restored candidate");
  eval21::ck(s.resume()=="RESUMED","valid guide cannot resume");
  StageRecorder rec(actions.out,l,i,-1,s.paid());auto sink=[&](const gnle21::Paid&p,const P&b,const char*c){rec.receipt(p,b,c);};
  for(int j=0;j<2;++j){auto t=s.teach(j,n[i][j],sink);eval21::ck(t=="TAUGHT","actual legal independent declaration refused");
   l.row("teach",mark(i,-1),",\"slot\":",j+1,",\"label\":",js(n[i][j]),",\"point\":",pos(q.at[j]),",\"state\":",status(l,s));}
  eval21::ck(s.place_count()==2&&s.hand_bytes()==hand&&s.skill_bytes()==skill&&o.p.save()==original&&!s.job_issued()&&!s.survey_used()&&s.paid().window_finished(),"naming/maintenance rewrote private learning or prematurely granted task");
  private_files(l,s,i,2,-1);save(l,i,2,-1,s,o.p);
  const bool ok=s.stage()=="NAMED_READY"&&s.paid().named_work_ready()&&!s.job_issued()&&!s.survey_used();
  roster<<i<<'\t'<<int(ok)<<'\n';if(ok){++ready;later<<i<<'\t'<<3-x.target<<'\t'<<n[i][0]<<'\n';}
  l.row("natural_cut",mark(i,-1),",\"eligible\":",bit(ok),",\"state\":",status(l,s),",\"learner\":",js(predhex(original)));
 }
 puts(l.dir/"ROSTER.tsv",roster.str());puts(l.dir/"LATER.tsv",later.str());l.row("all_later_tasks_sealed",",\"eligible\":",ready,",\"teacher_withdrawn\":true,\"task_visible_to_survey\":false");
}
std::array<int,25> roster(Meta&l){std::array<int,25>v{};std::istringstream f(txt(l.dir/"ROSTER.tsv"));std::string z;int i=0;while(std::getline(f,z)){auto x=split(z);eval21::ck(x.size()==2&&++i<=24&&num(x[0])==U(i)&&num(x[1])<=1,"roster order");v[i]=int(num(x[1]));}eval21::ck(i==24,"roster count");return v;}
std::pair<int,std::string> later(Meta&l,int id){std::istringstream f(txt(l.dir/"LATER.tsv"));std::string z;std::optional<std::pair<int,std::string>> found;int last=0;while(std::getline(f,z)){auto x=split(z);eval21::ck(x.size()==3&&num(x[0])>U(last)&&num(x[0])<=24&&num(x[1])>=1&&num(x[1])<=2&&guided01::label_ok(x[2]),"sealed later row");last=int(num(x[0]));if(last==id)found=std::make_pair(int(num(x[1])),x[2]);}eval21::ck(bool(found),"missing sealed future work");return *found;}
void phase3(Meta&l){
 l.prev(1);l.prev(2);auto can=roster(l);
 File actions(l.dir/"branches.jsonl",12u*1024*1024),decisions(l.dir/"survey-decisions.jsonl",4u*1024*1024);
 int eligible=0;for(int i=1;i<=24;++i)eligible+=can[i];
 if(eligible<12){for(int i=1;i<=24;++i)if(can[i]){auto o=reopen(l,i,2,-1);eval21::ck(o.s.stage()=="NAMED_READY"&&!o.s.survey_used()&&!o.s.job_issued(),"underqualified actual cut");}
  l.row("survey_skipped",",\"eligible\":",eligible,",\"reason\":\"INSUFFICIENT_LAWFUL_CUTS\",\"paid\":0");return;}
 // One formal B3 and five explicitly separate counterfactual continuations.
 // Each is constructed from the same canonical settled image; no parallel
 // same-owner worlds or synthetic rewind inside one actual continuation.
 for(int i=1;i<=24;++i)if(can[i])for(int a:{4,0,1,2,3,5}){
  auto o=reopen(l,i,2,-1);auto&s=o.s;const auto p=o.p.save();
  eval21::ck(s.stage()=="NAMED_READY"&&s.paid().named_work_ready()&&!s.survey_used()&&!s.job_issued(),"unqualified natural cut");
  auto startHand=s.hand_bytes(),startSkill=s.skill_bytes(),startPlace=s.place_bytes();
  const auto start=snap(s.paid());
  eval21::ck(s.resume()=="RESUMED","actual fresh natural cut resume");
  StageRecorder rec(actions.out,l,i,a,s.paid());auto sink=[&](const gnle21::Paid&x,const P&b,const char*c){rec.receipt(x,b,c);};
  l.row("branch_start",mark(i,a),",\"state\":",status(l,s),",\"learner\":",js(predhex(p)),",\"task_visible\":false");
  unsigned decision_seq=0;
  const auto ds=[&](const gnle22b::SurveyChoice&c,const P&b,unsigned already){
   eval21::ck(!s.job_issued()&&s.body().owner()==U(i)&&b.body().world()==world(i)&&already<=6,"premature job or foreign survey");
   auto&out=decisions.out;out<<"{\"type\":\"survey_decision\",\"id\":"<<i<<",\"arm\":"<<a<<",\"seq\":"<<++decision_seq<<",\"already\":"<<already<<",\"selected\":"<<bit(c.selected)<<",\"point\":"<<pos(c.destination)<<",\"action\":"<<(c.action?int(*c.action):-1)<<",\"candidates\":"<<c.candidates<<",\"hops\":"<<c.hops<<",\"turns\":"<<c.turns<<",\"steps\":"<<c.steps<<",\"cost_lo\":"<<c.cost_lo<<",\"cost_hi\":"<<c.cost_hi<<",\"lower\":"<<c.lower<<",\"upper\":"<<c.upper<<",\"unknown_blockers\":"<<bit(c.unknown_blockers)<<",\"forecast\":["<<c.prediction.numerator<<","<<c.prediction.denominator<<"],\"reason\":"<<js(c.reason)<<",\"state\":";
   snapshot(out,snap(b));out<<",\"geometry\":";geometry(out,gnle22::analyze_geometry(b.body(),b.evidence()));out<<",\"learner\":"<<js(predhex(p))<<"}\n"<<std::flush;
  };
  auto result=s.survey(a,o.p,sink,ds);const auto end=snap(s.paid());
  int gain=0;for(int j=0;j<K;++j){eval21::ck(!start.known[j]||start.known[j]==end.known[j],"survey erased own knowledge");gain+=!start.known[j]&&end.known[j]!=0;}
  eval21::ck(result.used&&s.survey_used()&&!s.job_issued()&&s.hand_bytes()==startHand&&s.skill_bytes()==startSkill&&s.place_bytes()==startPlace&&o.p.save()==p&&end.step-start.step<=6&&end.s==start.s&&end.r-start.r==start.d-end.d,"survey violated one paid old-skill lease");
  eval21::ck(result.start_step==start.step&&result.end_step==end.step&&result.start_cost==start.d&&result.end_cost==end.d&&result.start_r==start.r&&result.end_r==end.r&&result.end_known-result.start_known==gain,"survey declared actual outcome mismatch");
  l.row("survey_end",mark(i,a),",\"paid\":",end.step-start.step,",\"cost\":",end.d-start.d,",\"gain\":",gain,",\"reason\":",js(result.reason),",\"first\":",result.first?pos(*result.first):"null",",\"learner\":",js(predhex(p)),",\"state\":",status(l,s),",\"future_task_visible\":false");
  save(l,i,3,a,s,o.p);
  // Only now does the evaluator acquire the already immutable actual work
  // descriptor. No task/label/point into the survey policy or learner.
  std::string r="BODY_NOT_AVAILABLE";if(s.stage()=="NAMED_READY"&&s.paid().named_work_ready()){auto job=later(l,i);l.row("task_reveal",mark(i,a),",\"object\":",job.first,",\"label\":",js(job.second));r=s.work(job.first,job.second,sink);}else l.row("named_unavailable",mark(i,a),",\"reason\":\"BODY_NOT_AVAILABLE\",\"task_disclosed\":false");
  eval21::ck(o.p.save()==p&&s.hand_bytes()==startHand&&s.skill_bytes()==startSkill&&s.place_bytes()==startPlace,"named use rewrote acquired memory");
  l.row("named_end",mark(i,a),",\"result\":",js(r),",\"actual_complete\":",bit(s.work_success()),",\"state\":",status(l,s));
  private_files(l,s,i,4,a);save(l,i,4,a,s,o.p);
 }
}
}
int main(int argc,char**argv){using namespace run22;try{
 eval21::ck(argc>=3,"p1 MAPS RAW | p2 NAMES RAW | p3 RAW");std::string p=argv[1];eval21::ck(((p=="p1"||p=="p2")&&argc==4)||(p=="p3"&&argc==3),"stage arguments");
 int ph=p[1]-'0';Meta l(argv[argc-1],ph);if(ph==1)phase1(l,argv[2]);else if(ph==2)phase2(l,argv[2]);else phase3(l);l.close();return 0;
 }catch(const std::exception&e){std::cerr<<"GNLE22 B STOP: "<<e.what()<<'\n';return 1;}}
