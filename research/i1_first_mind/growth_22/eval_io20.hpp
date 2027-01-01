#pragma once
// Evaluator only. No corpus, private audit or future probe is handed to a policy.
#include "../growth_20/body.hpp"
#include <algorithm>
#include <utility>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
namespace eval20 {
using U=std::uint64_t; using Bytes=gnle7::Bytes; namespace fs=std::filesystem;
inline void ck(bool b,const char*s){if(!b)throw std::runtime_error(s);}
inline U num(const std::string&s){U n=0;auto v=std::from_chars(s.data(),s.data()+s.size(),n);ck(!s.empty()&&v.ptr==s.data()+s.size()&&v.ec==std::errc{},"bad uint");return n;}
inline auto split(const std::string&s){std::vector<std::string> v;size_t j=0;for(;;){size_t k=s.find('\t',j);v.push_back(s.substr(j,k==s.npos?k:k-j));if(k==s.npos)break;j=k+1;}return v;}
struct Fd{int f;explicit Fd(int x):f(x){}Fd(const Fd&)=delete;~Fd(){if(f>=0)::close(f);}};
inline Bytes get(const fs::path&p,size_t lim=16384){Fd d(::open(p.c_str(),O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC));struct stat st{};ck(d.f>=0&&::fstat(d.f,&st)==0&&S_ISREG(st.st_mode)&&st.st_size>=0&&U(st.st_size)<=lim,"missing/large input");Bytes b(size_t(st.st_size),0);size_t at=0;while(at<b.size()){auto z=::read(d.f,b.data()+at,b.size()-at);if(z<0&&errno==EINTR)continue;ck(z>0,"short input");at+=size_t(z);}char c;ck(::read(d.f,&c,1)==0,"growing input");return b;}
inline std::string txt(const fs::path&p,size_t lim=16384){auto b=get(p,lim);return {b.begin(),b.end()};}
inline void put(const fs::path&p,const Bytes&b){ck(b.size()<=16384,"oversize checkpoint");auto part=p.string()+".partial";Fd d(::open(part.c_str(),O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW|O_WRONLY,0600));ck(d.f>=0,"duplicate/unavailable part");size_t at=0;while(at<b.size()){auto n=::write(d.f,b.data()+at,b.size()-at);if(n<0&&errno==EINTR)continue;ck(n>0,"write failed");at+=size_t(n);}ck(::fsync(d.f)==0&&::link(part.c_str(),p.c_str())==0&&::unlink(part.c_str())==0,"checkpoint publishing failure");}
inline void puts(const fs::path&p,const std::string&s){put(p,Bytes(s.begin(),s.end()));}
inline void word(Bytes&v,U x){for(unsigned i=0;i<8;i++)v.push_back(std::uint8_t(x>>(8*i)));}
inline U grab(const Bytes&v,size_t&at){ck(at<=v.size()&&v.size()-at>=8,"truncated joint");U x=0;for(unsigned i=0;i<8;i++)x|=U(v[at++])<<(8*i);return x;}
inline constexpr U wid(int id){return 220000U+U(id);}
struct Parts { Bytes body,life,evidence,worke; };
inline Bytes pack(int id,int stage,int arm,const Parts& p){
 Bytes b={'G','N','2','0','J','N','T',1};
 for(U x:{U(id),wid(id),U(stage),U(arm+1),U(p.body.size()),U(p.life.size()),U(p.evidence.size()),U(p.worke.size())})word(b,x);
 for(const Bytes* v:{&p.body,&p.life,&p.evidence,&p.worke})b.insert(b.end(),v->begin(),v->end());
 word(b,gnle7::checksum(b));ck(b.size()<=16384,"joint cap");return b;
}
inline Parts unpack(const Bytes& b,int id,int stage,int arm){
 const Bytes tag={'G','N','2','0','J','N','T',1};ck(b.size()>=80&&b.size()<=16384&&std::equal(tag.begin(),tag.end(),b.begin()),"joint tag/size");size_t at=8;
 ck(grab(b,at)==U(id)&&grab(b,at)==wid(id)&&grab(b,at)==U(stage)&&grab(b,at)==U(arm+1),"foreign joint");
 U n=grab(b,at),m=grab(b,at),e=grab(b,at),w=grab(b,at);ck(n<=16384&&m+w<=1024&&e<=2048&&at+n+m+e+w+8==b.size(),"bad sections");
 Parts p;for(auto dest:{std::make_pair(&p.body,n),std::make_pair(&p.life,m),std::make_pair(&p.evidence,e),std::make_pair(&p.worke,w)}){dest.first->assign(b.begin()+at,b.begin()+at+dest.second);at+=dest.second;}
 const U sum=gnle7::checksum(Bytes(b.begin(),b.begin()+at));ck(grab(b,at)==sum,"joint checksum");return p;
}
inline fs::path file(const fs::path&d,int id,int stage,int arm){return d/("joint"+std::to_string(stage)+"-"+std::to_string(arm+1)+"-"+std::to_string(id)+".bin");}
struct Log{
 fs::path dir;std::ofstream f;int phase,actions=0,cost=0,previous=0,unaffordable=0,tries=0,prior_tries=0;size_t seq=0,bytes=0,ownmax=0;
 explicit Log(fs::path p,int ph):dir(std::move(p)),phase(ph){ck(fs::is_directory(dir),"missing raw dir");auto path=dir/("p"+std::to_string(ph)+".jsonl");Fd d(::open(path.c_str(),O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600));ck(d.f>=0,"phase already started");f.open(path,std::ios::binary|std::ios::app);ck(bool(f),"log unavailable");}
 template<class...A>void row(const char*t,A&&...x){std::ostringstream o;o<<"{\"type\":\""<<t<<"\",\"phase\":"<<phase<<",\"seq\":"<<++seq<<",\"pid\":"<<::getpid();(o<<...<<x);o<<"}\n";auto s=o.str();ck(bytes+s.size()<=size_t(phase==1?12:phase==2?8:phase==3?16:18)*1024*1024,"per-phase log cap");bytes+=s.size();f<<s;f.flush();ck(bool(f),"log failed");}
 void prev(int ph){auto v=split(txt(dir/("p"+std::to_string(ph)+".done"),256));ck(v.size()==3,"bad predecessor");U p=num(v[0]);ck(p>1&&p<=U(std::numeric_limits<pid_t>::max())&&p!=U(::getpid()),"invalid predecessor PID");int r=::kill(pid_t(p),0);ck(r<0&&errno==ESRCH,"predecessor alive or reused PID");previous+=int(num(v[1]));prior_tries+=int(num(txt(dir/("p"+std::to_string(ph)+"-attempts.tsv"),64)));row("predecessor",",\"old\":",p,",\"old_phase\":",ph,",\"reaped\":1");}
 void close(){ck(prior_tries+tries<=18432,"aggregate transaction proposal cap");puts(dir/("p"+std::to_string(phase)+"-attempts.tsv"),std::to_string(tries));puts(dir/("p"+std::to_string(phase)+"-denials.tsv"),std::to_string(unaffordable));ck(previous+actions<=18432,"aggregate native budget exceeded");row("end",",\"actions\":",actions,",\"charge\":",cost,",\"own_max\":",ownmax);puts(dir/("p"+std::to_string(phase)+".done"),std::to_string(::getpid())+"\t"+std::to_string(actions)+"\t"+std::to_string(cost));}
};
}
