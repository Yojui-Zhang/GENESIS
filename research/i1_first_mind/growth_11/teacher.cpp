#include "teacher.hpp"
#include <algorithm>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <ctime>
#include <filesystem>
#include <map>
#include <set>
#include <stdexcept>
#include <string_view>
#include <system_error>
#include <thread>
#include <tuple>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

namespace gnle9teacher {
namespace {
namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;
using Ns = std::chrono::nanoseconds;
constexpr std::int64_t wait_cap_ns = 300000000000LL;
[[noreturn]] void bad(const char* s) { throw std::runtime_error(std::string("GNLE09 teacher: ")+s); }
[[noreturn]] void syserr(const char* s) { throw std::system_error(errno,std::generic_category(),s); }
struct Fd {
    int fd;
    explicit Fd(int f):fd(f) {}
    Fd(const Fd&)=delete; Fd& operator=(const Fd&)=delete;
    ~Fd(){ if(fd>=0) ::close(fd); }
};
struct Meter {
    Stats& s; Clock::time_point start=Clock::now(); std::clock_t cpu=std::clock();
    ~Meter(){
        s.wall_seconds+=std::chrono::duration<double>(Clock::now()-start).count();
        const auto end=std::clock();
        if(end!=std::clock_t(-1) && cpu!=std::clock_t(-1))
            s.cpu_seconds+=double(end-cpu)/CLOCKS_PER_SEC;
    }
};
void fresh(int dir, const std::string& name) {
    struct stat st{};
    if(::fstatat(dir,name.c_str(),&st,AT_SYMLINK_NOFOLLOW)==0) bad("protocol file already exists");
    if(errno!=ENOENT) syserr("check fresh teacher file");
}
bool same(const Cue& a, const Cue& b) {
    return a.owner==b.owner && a.token==b.token && a.convention==b.convention &&
           a.reference==b.reference && a.ref.x==b.ref.x && a.ref.y==b.ref.y &&
           a.object1.x==b.object1.x && a.object1.y==b.object1.y &&
           a.object2.x==b.object2.x && a.object2.y==b.object2.y;
}
std::string xy(Point p) { return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]"; }
std::string prompt(int id,const Cue& c) {
    // Whitelisted literals only, no free text and no private identity in output.
    return "{\"id\":"+std::to_string(id)+",\"token\":\""+std::to_string(c.token)+
           "\",\"public_convention\":\""+c.convention+"\",\"reference_station\":"+
           std::to_string(c.reference)+",\"reference_xy\":"+xy(c.ref)+
           ",\"object1_xy\":"+xy(c.object1)+",\"object2_xy\":"+xy(c.object2)+"}\n";
}
void publish(int dir,const std::string& n,const std::string& data) {
    const auto tmp=n+".part";
    Fd f(::openat(dir,tmp.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600));
    if(f.fd<0) syserr("create fresh teacher projection part");
    std::size_t pos=0;
    while(pos<data.size()) {
        auto w=::write(f.fd,data.data()+pos,data.size()-pos);
        if(w<0 && errno==EINTR) continue;
        if(w<0) syserr("write teacher projection");
        if(w==0) bad("incomplete teacher projection");
        pos+=static_cast<std::size_t>(w);
    }
    if(::fsync(f.fd)<0) syserr("sync teacher projection");
    if(::linkat(dir,tmp.c_str(),dir,n.c_str(),0)<0) syserr("publish fresh teacher projection");
    if(::unlinkat(dir,tmp.c_str(),0)<0) syserr("unlink published teacher part");
}
int await_reply(int dir,const std::string& n,std::int64_t& spent,double& seconds) {
    const auto start=Clock::now();
    const auto deadline=start+Ns(wait_cap_ns-spent);
    struct WaitMeter {
        Clock::time_point start; std::int64_t& spent; double& seconds;
        ~WaitMeter() {
            spent+=std::chrono::duration_cast<Ns>(Clock::now()-start).count();
            seconds=double(spent)/1.0e9;
        }
    } meter{start,spent,seconds};
    for(;;) {
        if(Clock::now()>=deadline) bad("combined teacher wait expired");
        const int fd=::openat(dir,n.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
        if(fd>=0) return fd;
        if(errno!=ENOENT && errno!=EINTR) syserr("open actual teacher reply");
        const auto now=Clock::now();
        std::this_thread::sleep_until(std::min(deadline,now+std::chrono::milliseconds(25)));
    }
}
std::vector<int> read_points(int fd,int first,std::size_t count) {
    struct stat st{};
    if(::fstat(fd,&st)!=0) syserr("stat teacher reply");
    if(!S_ISREG(st.st_mode)||st.st_size<=0||st.st_size>2048) bad("invalid reply file shape");
    std::string s; char buf[256];
    for(;;) {
        const auto n=::read(fd,buf,sizeof(buf));
        if(n<0 && errno==EINTR) continue;
        if(n<0) syserr("read actual teacher reply");
        if(!n) break;
        s.append(buf,static_cast<std::size_t>(n));
        if(s.size()>2048) bad("reply exceeds bound");
    }
    if(s.size()!=static_cast<std::size_t>(st.st_size)) bad("non-atomic reply");
    std::vector<int> result(count,-1);
    for(std::size_t pos=0;pos<s.size();) {
        auto stop=s.find('\n',pos); if(stop==std::string::npos) stop=s.size();
        const std::string_view line(s.data()+pos,stop-pos);
        auto split=line.find('\t');
        if(split==std::string_view::npos || split==0 || split+2!=line.size() ||
           line.front()<'1'||line.front()>'9'||line.back()<'0'||line.back()>'2')
            bad("reply must be id<TAB>point only");
        int id=0;
        auto f=std::from_chars(line.data(),line.data()+split,id);
        if(f.ec!=std::errc() || f.ptr!=line.data()+split || id<first ||
           static_cast<std::size_t>(id-first)>=count) bad("unknown teacher reply id");
        auto& r=result[static_cast<std::size_t>(id-first)];
        if(r!=-1) bad("duplicate teacher reply id");
        r=int(line.back()-'0'); pos=stop+1;
    }
    if(std::find(result.begin(),result.end(),-1)!=result.end()) bad("missing teacher reply");
    return result;
}
std::string entry(const std::string& dir,const char* file) { return (fs::path(dir)/file).string(); }
} // namespace

Session::Session(const std::string& dir)
    :Session(entry(dir,"phase1_public.jsonl"),entry(dir,"phase1_reply.tsv"),
             entry(dir,"phase2_public.jsonl"),entry(dir,"phase2_reply.tsv")) {}
Session::Session(const std::string& a,const std::string& b,const std::string& c,const std::string& d) {
    const std::array<fs::path,4> paths{a,b,c,d};
    fs::path parent;
    std::set<std::string> names;
    for(std::size_t i=0;i<paths.size();++i) {
        auto p=paths[i].parent_path();
        if(p.empty()) p=".";
        p=p.lexically_normal();
        if(i && p!=parent) bad("teacher paths must share a directory");
        parent=p; name_[i]=paths[i].filename().string();
        if(name_[i].empty() || name_[i]=="." || name_[i]==".." ||
           name_[i].find('\0')!=std::string::npos || !names.insert(name_[i]).second)
            bad("four distinct protocol filenames required");
    }
    if(!names.insert(name_[0]+".part").second || !names.insert(name_[2]+".part").second)
        bad("projection part collides with protocol filename");
    Fd dir(::open(parent.c_str(),O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW));
    if(dir.fd<0) syserr("open teacher output directory");
    for(const auto& n:names) fresh(dir.fd,n);
    dir_=dir.fd; dir.fd=-1;
}
Session::~Session(){ if(dir_>=0) ::close(dir_); }

std::vector<Reply> Session::exchange(int phase,const std::vector<Request>& requests) {
    if(failed_||phase!=next_||phase<1||phase>2) bad("phase already spent, out of order, or terminal");
    failed_=true; ++next_; Meter timer{stats_};
    const int ix=phase-1, first=1+(ix?stats_.distinct_published[0]:0);
    const auto& pub=name_[2*ix]; const auto& rep=name_[2*ix+1];
    fresh(dir_,pub); fresh(dir_,rep);
    if(requests.size()>std::size_t(ix?24:8)) bad("phase request budget exceeded");
    std::set<std::tuple<int,std::uint64_t,int>> slots;
    std::map<int,std::set<std::uint64_t>> words;
    std::vector<Cue> unique; std::vector<std::size_t> index;
    for(const auto& q:requests) {
        const auto& v=q.cue;
        if(v.owner<0 || (v.convention!="near" && v.convention!="far") ||
           (v.reference!=1 && v.reference!=2)) bad("invalid public curriculum projection");
        if(ix?(q.strategy<1||q.strategy>3):q.strategy!=0) bad("invalid phase strategy");
        if(!slots.emplace(v.owner,v.token,q.strategy).second) bad("repeat request for one policy word");
        words[v.owner].insert(v.token);
        if(words.size()>4 || words[v.owner].size()>2) bad("owner/word bound exceeded");
        const auto it=std::find_if(unique.begin(),unique.end(),[&](const Cue& x){ return same(x,v); });
        index.push_back(static_cast<std::size_t>(it-unique.begin()));
        if(it==unique.end()) unique.push_back(v);
    }
    std::string data;
    for(std::size_t i=0;i<unique.size();++i) data+=prompt(first+static_cast<int>(i),unique[i]);
    publish(dir_,pub,data);
    stats_.distinct_published[ix]=static_cast<int>(unique.size());
    for(const auto& q:requests)
        if(ix) ++stats_.charges[q.strategy]; else for(auto& n:stats_.charges) ++n;
    std::vector<Reply> result;
    if(!unique.empty()) {
        Fd f(await_reply(dir_,rep,wait_ns_,stats_.wait_seconds));
        if(wait_ns_>wait_cap_ns) bad("combined teacher wait expired");
        auto points=read_points(f.fd,first,unique.size());
        stats_.distinct_answered[ix]=static_cast<int>(points.size());
        stats_.abstentions[ix]=static_cast<int>(std::count(points.begin(),points.end(),0));
        for(auto i:index) result.push_back(Reply{first+static_cast<int>(i),points[i]});
    }
    failed_=false;
    return result;
}
} // namespace gnle9teacher
