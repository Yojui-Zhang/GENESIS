#pragma once
// Trusted, private GNLE11 evaluator only; the teacher receives PublicLine TSV, nothing else.
#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>
#include "carry.hpp"
namespace eval11 {
using U=std::uint64_t; using Bytes=gnle7::Bytes; namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
inline void ck(bool v,const char* m){if(!v)throw std::runtime_error(m);}
inline U number(const std::string& s){U n=0;auto v=std::from_chars(s.data(),s.data()+s.size(),n);ck(!s.empty()&&v.ec==std::errc{}&&v.ptr==s.data()+s.size(),"invalid canonical unsigned field");return n;}
inline std::vector<std::string> split(const std::string& s,char d='\t'){std::vector<std::string> v;std::size_t at=0;for(;;){auto en=s.find(d,at);v.push_back(s.substr(at,en==s.npos?en:en-at));if(en==s.npos)break;at=en+1;}return v;}
class Fd{
public:explicit Fd(int f):n(f){} Fd(const Fd&)=delete;~Fd(){if(n>=0)::close(n);} int n;
};
inline void publish(const fs::path&p,const void* data,std::size_t n,std::size_t limit){
    ck(n<=limit,"artifact exceeds bound");
    auto tmp=p.string()+".partial";Fd f(::open(tmp.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600));ck(f.n>=0,"duplicate or unavailable output part");
    const char* b=static_cast<const char*>(data);std::size_t sz=0;
    while(sz<n){auto k=::write(f.n,b+sz,n-sz);if(k<0&&errno==EINTR)continue;ck(k>0,"short output write");sz+=std::size_t(k);}
    ck(::fsync(f.n)==0,"artifact flush");ck(::link(tmp.c_str(),p.c_str())==0,"would replace artifact");ck(::unlink(tmp.c_str())==0,"cannot retire part");
}
inline void publish(const fs::path&p,const std::string&s,std::size_t limit=16384){publish(p,s.data(),s.size(),limit);}
inline Bytes read_bytes(const fs::path&p,std::size_t limit){
    Fd f(::open(p.c_str(),O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC));ck(f.n>=0,"required input missing");
    struct stat st{};ck(::fstat(f.n,&st)==0&&S_ISREG(st.st_mode)&&st.st_size>=0&&std::uint64_t(st.st_size)<=limit,"input unreadable/oversize");
    Bytes b(std::size_t(st.st_size));std::size_t pos=0;while(pos<b.size()){auto k=::read(f.n,b.data()+pos,b.size()-pos);if(k<0&&errno==EINTR)continue;ck(k>0,"incomplete input");pos+=std::size_t(k);}char tail;ck(::read(f.n,&tail,1)==0,"non-atomic growing input");return b;
}
inline std::string textfile(const fs::path&p,std::size_t lim=16384){auto b=read_bytes(p,lim);return {b.begin(),b.end()};}
struct Input{int owner;U seed;int ref,perm;U word;bool near;U selector[2];};
inline std::vector<Input> corpus(const fs::path&p){
    auto s=textfile(p);std::istringstream is(s);std::string l;std::vector<Input> a;std::set<U> ids,words;int near=0;
    while(std::getline(is,l)){auto f=split(l);ck(f.size()==8&&a.size()<16,"map columns/cohort");std::array<U,8> n{};for(unsigned j=0;j<8;++j)n[j]=number(f[j]);
      ck(n[0]==a.size()+1&&n[2]>=1&&n[2]<=2&&n[3]<=1&&n[4]&&n[5]<=1&&ids.insert(n[1]).second&&words.insert(n[4]).second,"invalid locked cohort");
      a.push_back({int(n[0]),n[1],int(n[2]),int(n[3]),n[4],bool(n[5]),{n[6],n[7]}});near+=int(n[5]);}
    ck(a.size()==16&&near==8,"cohort/independent convention balance");return a;
}
inline U worldid(int owner){return 130000U+U(owner);}
template<class P> std::string xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
inline std::string scene(const gnle8::OwnScene&s){std::ostringstream o;o<<"{\"objects\":["<<xy(s.object[0])<<","<<xy(s.object[1])<<"],\"seen\":["<<s.object_seen[0]<<","<<s.object_seen[1]<<","<<s.station_seen<<"],\"station\":"<<xy(s.station)<<",\"ref\":"<<s.reference_station<<",\"body\":"<<xy(s.body)<<",\"heading\":"<<s.heading<<"}";return o.str();}
inline std::string obs(const gnle8::PublicObs&s){std::ostringstream o;o<<"{\"dir\":"<<s.dir<<",\"initial\":"<<s.initial_dir<<",\"hand\":"<<s.holding<<",\"remaining\":"<<s.remaining<<",\"ref\":"<<s.reference<<",\"cells\":\"";
    for(unsigned j=0;j<25;++j){const auto&c=s.cells[j];for(int x:{c.wall,c.station,c.object,s.surface[j]}){ck(x>=-1&&x<=9,"tile digit");o<<(x==-1?'-':char('0'+x));}}o<<"\"}";return o.str();}
struct Log{
    fs::path dir;std::ofstream f;std::size_t count=0,bytes=0;int phase;Clock::time_point start=Clock::now();
    long long wait_ns=0;int actions=0,cost=0;std::size_t own_max=0;
    Log(fs::path d,int p):dir(std::move(d)),phase(p){ck(fs::is_directory(dir),"native dir absent");auto file=dir/("p"+std::to_string(p)+".jsonl");Fd reserve(::open(file.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600));ck(reserve.n>=0,"phase already started");f.open(file,std::ios::binary|std::ios::app);ck(bool(f),"log unavailable");}
    template<class...T>void row(const char*type,T&&... fields){std::ostringstream o;o<<"{\"type\":\""<<type<<"\",\"phase\":"<<phase<<",\"seq\":"<<++count<<",\"pid\":"<<::getpid();(o<<...<<fields);o<<"}\n";auto s=o.str();ck(bytes+s.size()<=(phase==3?1u:18u)*1024*1024,"phase raw cap");bytes+=s.size();f<<s;f.flush();ck(bool(f),"raw write failure");}
    void guard(){auto active=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count()-wait_ns;ck(active<=1000000000LL*(phase==1?100:phase==2?150:30),"active phase wall deadline");ck(actions<=12288,"action cap");}
    void prev(int p){auto s=textfile(dir/("p"+std::to_string(p)+".done"),256);auto fields=split(s);ck(fields.size()==4,"invalid predecessor exit marker");auto pid=number(fields[0]);ck(pid>1&&pid<=std::uint64_t(std::numeric_limits<pid_t>::max())&&pid!=std::uint64_t(::getpid()),"same or invalid predecessor PID");int r=::kill(pid_t(pid),0);ck(r<0&&errno==ESRCH,"predecessor still alive / pid reused");row("predecessor",",\"old\":",pid,",\"old_phase\":",p,",\"reaped\":1");}
    void finish(){guard();row("end",",\"actions\":",actions,",\"charge\":",cost,",\"wait_ns\":",wait_ns,",\"own_max\":",own_max);publish(dir/("p"+std::to_string(phase)+".done"),std::to_string(::getpid())+"\t"+std::to_string(actions)+"\t"+std::to_string(cost)+"\t"+std::to_string(wait_ns));}
};
// The teacher never receives owner, body, heading, hidden state, current mask,
// teacher history, future locations/actions, etc. Public IDs are scope-local handles.
struct PublicLine{int id;U word;bool near;gnle8::OwnScene cue;};
inline std::vector<int> exchange(Log&log,const std::vector<PublicLine>&in){
    const int phase=log.phase;ck(phase==1||phase==2,"out-of-phase teacher");ck(in.size()<=16,"teacher cap");
    const auto pub=log.dir/("teacher"+std::to_string(phase)+".public.tsv"),rep=log.dir/("teacher"+std::to_string(phase)+".reply.tsv");ck(!fs::exists(pub)&&!fs::exists(rep),"previous/future teacher response exists");std::ostringstream o;
    for(std::size_t j=0;j<in.size();++j){const auto&l=in[j];const auto&s=l.cue;ck(gnle8::complete(s)&&!gnle8::distance_tie(s),"illegal public teacher cue");ck(l.id==int(j)+1+(phase-1)*16,"noncanonical random-free public handle");
      o<<l.id<<'\t'<<l.word<<'\t'<<(l.near?"near":"far")<<'\t'<<s.reference_station<<'\t'<<s.station.x<<'\t'<<s.station.y<<'\t'<<s.object[0].x<<'\t'<<s.object[0].y<<'\t'<<s.object[1].x<<'\t'<<s.object[1].y<<'\n';}
    std::vector<int> points;log.guard();publish(pub,o.str());
    if(in.empty()){log.row("teacher_wait",",\"issued\":0,\"wait_ns\":0");return points;}
    auto start=Clock::now(), end=start+std::chrono::seconds(300);
    while(!fs::exists(rep)){auto now=Clock::now();if(now>=end){log.wait_ns=300000000000LL;log.row("teacher_timeout",",\"issued\":",in.size(),",\"wait_ns\":",log.wait_ns);throw std::runtime_error("teacher wait expired: no retry");}std::this_thread::sleep_until(std::min(end,now+std::chrono::milliseconds(25)));}
    auto arrival=Clock::now();ck(arrival<=end,"first teacher response not observed within deadline");log.wait_ns=std::chrono::duration_cast<std::chrono::nanoseconds>(arrival-start).count();
    auto ans=textfile(rep,2048);std::istringstream f(ans);std::string line;std::size_t i=0;
    while(std::getline(f,line)){auto c=split(line);ck(i<in.size()&&c.size()==2&&c[0]==std::to_string(in[i].id)&&c[1].size()==1&&c[1][0]>='0'&&c[1][0]<='2',"invalid actual teacher response/order, no replacement");points.push_back(c[1][0]-'0');++i;}
    ck(i==in.size(),"incomplete actual teacher response, no replacement");log.row("teacher_wait",",\"issued\":",in.size(),",\"answered\":",points.size(),",\"wait_ns\":",log.wait_ns);return points;
}
} // namespace eval11
