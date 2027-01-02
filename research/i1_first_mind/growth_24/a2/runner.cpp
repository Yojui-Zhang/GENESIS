// GNLE22-A2: passive observation recorder only. The old public Preview
// controls every actual blank scout/guide motor. No survey or policy trial.
#include "../../guided_life_preview_01/session.hpp"
#include "recorder.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <streambuf>
#include <string>
#include <vector>
#include <sys/stat.h>
#include <unistd.h>
namespace a2_run {
using U=std::uint64_t;namespace fs=std::filesystem;
using S=guided_life_preview::Session;using P=gnle21::PaidBody;using A=gnle::Action;
void ck(bool b,const char*s){if(!b)throw std::runtime_error(s);}
U number(const std::string&s){U v=0;auto r=std::from_chars(s.data(),s.data()+s.size(),v);ck(!s.empty()&&r.ec==std::errc{}&&r.ptr==s.data()+s.size(),"invalid frozen input integer");return v;}
std::vector<std::string> split(const std::string&s){std::vector<std::string> v;size_t p=0;while(true){auto q=s.find('\t',p);v.push_back(s.substr(p,q==s.npos?q:q-p));if(q==s.npos)return v;p=q+1;}}
std::string textfile(const fs::path&p){std::ifstream f(p,std::ios::binary);ck(bool(f),"input unavailable");std::string s((std::istreambuf_iterator<char>(f)),{});ck(s.size()<=8192,"input size");return s;}
struct Entry{int id;U seed;int target;};
std::vector<Entry> cases(const std::string&s){std::vector<Entry>v;std::set<U>seed;std::istringstream f(s);std::string l;while(std::getline(f,l)){
 auto c=split(l);ck(c.size()==3&&v.size()<16,"wrong input shape");U i=number(c[0]),z=number(c[1]),t=number(c[2]);ck(i==v.size()+1&&z&&seed.insert(z).second&&t==1+(i+1)%2,"wrong frozen owner/seed/guide order");v.push_back({int(i),z,int(t)});}
 ck(v.size()==16,"exact 16 new blanks required");return v;}
std::string js(const std::string&s){std::ostringstream o;o<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')o<<'\\'<<char(c);else if(c<32)o<<' ';else o<<char(c);}o<<'"';return o.str();}
const char* bit(bool b){return b?"true":"false";}
class CapBuf:public std::streambuf {
 std::streambuf* to_;std::size_t left_;
public:
 CapBuf(std::streambuf* p,std::size_t cap):to_(p),left_(cap){}
 std::streamsize xsputn(const char*s,std::streamsize n)override{
    if(n<0||std::size_t(n)>left_)throw std::runtime_error("raw evidence cap");
    auto x=to_->sputn(s,n);if(x!=n)throw std::runtime_error("raw evidence write");left_-=std::size_t(x);return x;
 }
 int_type overflow(int_type c)override{if(traits_type::eq_int_type(c,traits_type::eof()))return traits_type::not_eof(c);
    if(!left_)throw std::runtime_error("raw evidence cap");
    auto x=to_->sputc(traits_type::to_char_type(c));if(traits_type::eq_int_type(x,traits_type::eof()))throw std::runtime_error("raw evidence write");--left_;return x;}
 int sync()override{return to_->pubsync();}
};
class Out{
 std::ofstream file_;CapBuf bounded_;
public:
 std::ostream stream;
 Out(const fs::path&p,std::size_t cap):file_(p,std::ios::binary|std::ios::out),bounded_(file_.rdbuf(),cap),stream(&bounded_){
  ck(bool(file_),"raw output unavailable");stream.exceptions(std::ios::badbit|std::ios::failbit);}
};
std::string state(const S&s){
 const auto&b=s.body();auto p=b.scene().body;auto&v=b.view();
 ck(b.step()>=0&&b.step()<=128&&b.cost()>=0&&b.reserve()>=0&&b.reserve()==128-b.cost()&&v.remaining==128-b.step()&&s.private_bytes()<=65536,"native state/cap");
 std::ostringstream o;
 o<<"{\"r\":"<<b.reserve()<<",\"s\":64,\"d\":"<<b.cost()<<",\"step\":"<<b.step()<<",\"remaining\":"<<v.remaining
  <<",\"x\":"<<p.x<<",\"y\":"<<p.y<<",\"dir\":"<<v.dir<<",\"hand\":"<<v.holding<<",\"terminal\":"<<bit(b.done())
  <<",\"blocked\":"<<bit(s.paid().blocked())<<",\"stage\":"<<js(s.stage())<<",\"guided\":"<<bit(s.guided())
  <<",\"guided_object\":"<<s.guided_object()<<",\"skill_steps\":"<<s.skill_count()<<",\"hand_records\":"<<s.hand_count()
  <<",\"nodes\":"<<s.nodes()<<",\"places\":"<<s.place_count()<<",\"attempts\":"<<s.attempts()
  <<",\"resource_denials\":"<<s.resource_denials()<<",\"blocked_denials\":"<<s.blocked_denials()<<",\"other_denials\":"<<s.other_denials()
  <<",\"private_bytes\":"<<s.private_bytes()<<",\"window_opened\":"<<bit(s.paid().window().opened)
  <<",\"window_q\":"<<s.paid().window().q<<",\"job_issued\":"<<bit(s.job_issued())<<"}";return o.str();
}
void main(const fs::path&input,const fs::path&out){
 ck(fs::is_directory(out)&&fs::directory_iterator(out)==fs::directory_iterator(),"unique empty raw directory required");
 auto in=textfile(input);auto seeds=cases(in);Out copy(out/"public.tsv",8192);copy.stream<<in;copy.stream.flush();
 Out acts(out/"actions.jsonl",14u*1024*1024),own(out/"owners.jsonl",1024u*1024);
 int calls=0,paid=0,fees=0;unsigned complete=0;std::uint64_t seq=0;
 for(auto c:seeds){
  // Mode off and rank/guide semantics EXACTLY same public Preview. No post
  // guide naming, maintenance, work, second grant or alternative world.
  const U owner=U(c.id),world=240000U+owner;
  auto s=S::birth("A2Owner"+std::to_string(c.id),c.seed,owner,world,false);
  ck(!s.body().step()&&!s.body().cost()&&s.body().reserve()==128&&!s.body().view().holding,"nonblank actual life");
  auto record=[&](const char*t,const std::string&more=""){own.stream<<"{\"type\":"<<js(t)<<",\"seq\":"<<++seq<<",\"pid\":"<<::getpid()<<",\"id\":"<<c.id<<",\"owner\":"<<owner<<",\"world\":"<<world<<",\"state\":"<<state(s)<<more<<"}\n";own.stream.flush();};
  record("birth",",\"seed\":"+std::to_string(c.seed)+",\"first_object\":"+std::to_string(c.target));
  gnle22a2::Recorder rec(acts.stream);rec.init(s.paid());
  unsigned own_calls=0;int own_paid=0,own_fees=0;
  const auto sink=[&](const gnle21::Paid&p,const gnle21::PaidBody&b,const char*context){
   ck((std::string(context)=="SCOUT"||std::string(context)=="GUIDE")&&int(p.commit.action)>=0&&int(p.commit.action)<=4&&!p.result.q,"out of scope native transaction");
   ck(p.commit.owner==owner&&p.commit.world==world&&++own_calls<=129&&++calls<=2064,"event owner or hard receipt cap");
   if(p.result.accepted){++own_paid;++paid;own_fees+=p.result.cost;fees+=p.result.cost;}
   ck(b.body().step()==own_paid&&b.body().cost()==own_fees&&b.body().reserve()==128-own_fees&&p.post_step==own_paid&&
      !b.window().opened&&b.window().q==0,"out of scope resource/time");
   rec.receipt(p,b,context);
  };
  const auto ex=s.explore(sink);record("explore_end",",\"result\":"+js(ex));
  std::string g="EXPLORATION_NOT_ADMITTED";
  if(ex=="EXPLORED")g=s.guide(c.target,sink);
  record("guide_end",",\"result\":"+js(g));
  ck(s.attempts()==own_calls&&s.body().step()==own_paid&&s.body().cost()==own_fees&&!s.place_count()&&!s.paid().window().opened&&
     !s.job_issued(),"non-prefix external activation");
  if(s.guided()&&g=="GUIDED")++complete;
  // No authoritative world images or hidden target are read by this harness.
  // Retain exact actual first-skill/hand bytes, including unsealed prefixes.
  const auto raw=[&](const std::string& suffix,const auto&bytes){
   Out f(out/("owner-"+std::to_string(c.id)+"-"+suffix+".bin"),16384);
   if(!bytes.empty())f.stream.write(reinterpret_cast<const char*>(bytes.data()),bytes.size());
   f.stream.flush();
  };
  raw("hand",s.hand_bytes());raw("skill",s.skill_bytes());raw("places",s.place_bytes());
  record("end",",\"paid\":"+std::to_string(own_paid)+",\"fee\":"+std::to_string(own_fees)+",\"receipts\":"+std::to_string(own_calls)+",\"result\":"+js(g));
  acts.stream.flush();
 }
 own.stream<<"{\"type\":\"aggregate\",\"seq\":"<<++seq<<",\"pid\":"<<::getpid()<<",\"owners\":16,\"paid\":"<<paid<<",\"fee\":"<<fees<<",\"receipts\":"<<calls<<",\"guided\":"<<complete<<"}\n";own.stream.flush();acts.stream.flush();
 std::cout<<"GNLE22 A2 recorder ended: "<<16<<" lives, "<<paid<<" native paid steps, "<<calls<<" actual receipts. Raw evidence retained.\n";
}
}
int main(int argc,char**argv){try{a2_run::ck(argc==3,"usage: a2_runner PUBLIC_MAPS.tsv RAW_DIR");a2_run::main(argv[1],argv[2]);return 0;}catch(const std::exception&e){std::cerr<<"GNLE22 A2 STOP: "<<e.what()<<'\n';return 1;}}
