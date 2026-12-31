#include "teacher_port.hpp"
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <fcntl.h>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>

namespace gnle5 {
namespace {
bool within(int v,int lo,int hi) { return v>=lo&&v<=hi; }
bool cost(double x) { return std::isfinite(x)&&x>=1&&x<=6; }
void need(bool ok) { if(!ok) throw std::invalid_argument("invalid public teacher projection"); }
bool same(const gnle4::CellBelief& a,const gnle4::CellBelief& b) {
    return a.current_value==b.current_value && a.candidate_value==b.candidate_value &&
           a.candidate_support==b.candidate_support &&
           a.confirmed_observations==b.confirmed_observations && a.revision_count==b.revision_count;
}
void belief(std::ostream& out,const gnle4::CellBelief& b) {
    need(cost(b.current_value) && within(b.confirmed_observations,0,65536) &&
         within(b.revision_count,0,b.confirmed_observations) &&
         ((b.candidate_value==-1&&b.candidate_support==0) ||
          (within(b.candidate_value,1,6)&&b.candidate_support==1)));
    out<<"{\"current\":"<<b.current_value<<",\"candidate\":"<<b.candidate_value
       <<",\"candidate_support\":"<<b.candidate_support
       <<",\"observations\":"<<b.confirmed_observations<<",\"revisions\":"<<b.revision_count<<"}";
}
const char* task(gnle::Task t) {
    switch(t) {
    case gnle::Task::Reach: return "reach";
    case gnle::Task::Pick: return "pick";
    case gnle::Task::Carry: return "carry";
    }
    throw std::invalid_argument("unknown public task");
}

// Explicit allowlist. Never serialize a world, identity, receipt, path, training
// stream, evaluator clock, global pose, navigator's remembered map or law.
std::string project(const PublicPrompt& p) {
    const auto& o=p.obs.base;
    need(within(p.surface,0,2)&&within(p.hand,0,1)&&cost(p.predicted)&&within(p.actual,1,6));
    need(within(o.dir,0,3)&&within(o.holding,0,2)&&within(o.remaining,0,128) &&
         within(o.target_object,0,2)&&within(o.target_station,0,2));
    need(o.cells[12].wall==0 && p.obs.surface[12]==p.surface && int(o.holding!=0)==p.hand);
    need(same(p.affected,p.known[3*p.hand+p.surface]));
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out<<std::setprecision(std::numeric_limits<double>::max_digits10);
    out<<"{\"local_cells_w_s_o_terrain\":[";
    for(std::size_t i=0;i<o.cells.size();++i) {
        const auto& c=o.cells[i];
        const int s=p.obs.surface[i];
        need(within(c.wall,-1,1)&&within(c.station,0,2)&&within(c.object,0,2));
        need(c.wall==0 ? within(s,0,2) : (c.station==0&&c.object==0&&s==-1));
        if(i) out<<',';
        out<<'['<<c.wall<<','<<c.station<<','<<c.object<<','<<s<<']';
    }
    out<<"],\"heading\":"<<o.dir<<",\"holding\":"<<o.holding
       <<",\"task\":{\"kind\":\""<<task(o.task)<<"\",\"goal_object\":"<<o.target_object
       <<",\"goal_station\":"<<o.target_station<<"},\"remaining\":"<<o.remaining
       <<",\"terminal\":"<<(p.terminal?"true":"false")
       <<",\"entry\":{\"surface\":"<<p.surface<<",\"pre_entry_hand\":"<<p.hand
       <<",\"predicted_charge\":"<<p.predicted<<",\"paid_charge\":"<<p.actual
       <<",\"mismatch\":"<<(p.predicted!=p.actual?"true":"false")<<"},\"affected\":";
    belief(out,p.affected);
    out<<",\"own_cells_hand_then_surface\":[";
    for(std::size_t i=0;i<p.known.size();++i) {
        if(i) out<<',';
        belief(out,p.known[i]);
    }
    out<<"]}";
    if(!out) throw std::runtime_error("public teacher projection failed");
    return out.str();
}

// Exact new regular file only. Link publishes closed bytes atomically without
// replacing any prior final file. No socket, network, child or named pipe.
void publish_new(const std::string& path,const std::string& text) {
    if(path.empty()||path.find('\0')!=std::string::npos) throw std::invalid_argument("public path");
    const std::string staging=path+".partial";
    int fd=::open(staging.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
    if(fd<0) throw std::runtime_error("new public staging file unavailable");
    bool ok=true;
    for(std::size_t pos=0;pos<text.size();) {
        const ssize_t n=::write(fd,text.data()+pos,text.size()-pos);
        if(n<0&&errno==EINTR) continue;
        if(n<=0) {ok=false;break;}
        pos+=static_cast<std::size_t>(n);
    }
    if(ok&&::fsync(fd)!=0) ok=false;
    if(::close(fd)!=0) ok=false;
    if(ok&&::link(staging.c_str(),path.c_str())!=0) ok=false;
    if(::unlink(staging.c_str())!=0) ok=false;
    if(!ok) throw std::runtime_error("public publish incomplete; do not replace or retry");
}

enum class Read { Absent, Invalid, Ready };
Read read_response(const std::string& path,std::string& bytes) {
    const int fd=::open(path.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(fd<0) return errno==ENOENT?Read::Absent:Read::Invalid;
    // Much larger than 24 maximum-size valid lines; reject rather than truncate.
    constexpr std::size_t cap=1024;
    struct stat st{};
    bool ok=::fstat(fd,&st)==0 && S_ISREG(st.st_mode) && st.st_size>0 &&
            st.st_size<=static_cast<off_t>(cap);
    char buf[256];
    while(ok) {
        const ssize_t n=::read(fd,buf,sizeof(buf));
        if(n<0&&errno==EINTR) continue;
        if(n==0) break;
        if(n<0||bytes.size()+static_cast<std::size_t>(n)>cap) {ok=false;break;}
        bytes.append(buf,static_cast<std::size_t>(n));
    }
    if(::close(fd)!=0) ok=false;
    return ok&&bytes.size()==static_cast<std::size_t>(st.st_size)?Read::Ready:Read::Invalid;
}

bool parse(const std::string& b,std::size_t count,std::array<Hint,24>& all) {
    if(count==0||count>all.size()||b.empty()) return false;
    std::array<bool,24> seen{};
    std::size_t n=0;
    for(std::size_t start=0;start<b.size();) {
        const auto e=b.find('\n',start);
        const auto line=b.substr(start,e==std::string::npos?e:e-start);
        const auto space=line.find(' ');
        if(space!=1&&space!=2) return false;
        int id=0;
        for(std::size_t j=0;j<space;++j) {
            if(line[j]<'0'||line[j]>'9') return false;
            id=id*10+line[j]-'0';
        }
        if(line[0]=='0'||id<1||static_cast<std::size_t>(id)>count||seen[id-1]) return false;
        const auto token=line.substr(space+1);
        Hint h;
        if(token=="NO_HINT") h=Hint::NoHint;
        else if(token=="RECHECK") h=Hint::Recheck;
        else if(token=="CONTINUE") h=Hint::Continue;
        else return false;
        seen[id-1]=true;
        all[id-1]=h;
        ++n;
        if(e==std::string::npos) break;
        start=e+1;
    }
    return n==count;
}
} // namespace

int TeacherBoard::add(const PublicPrompt& p) {
    if(publish_attempted_) throw std::logic_error("teacher prompts already frozen");
    const auto bytes=project(p);
    const auto at=std::find(payloads_.begin(),payloads_.end(),bytes);
    if(at!=payloads_.end()) return static_cast<int>(at-payloads_.begin())+1;
    if(payloads_.size()>=hints_.size()) throw std::length_error("unique teacher prompt cap");
    payloads_.push_back(bytes);
    return static_cast<int>(payloads_.size());
}

void TeacherBoard::publish(const std::string& path) const {
    if(publish_attempted_) throw std::logic_error("teacher prompts already published");
    publish_attempted_=true; // even failure does not reopen enrollment
    std::string rows;
    for(std::size_t i=0;i<payloads_.size();++i)
        rows+="{\"id\":"+std::to_string(i+1)+",\"payload\":"+payloads_[i]+"}\n";
    publish_new(path,rows);
    published_=true;
}

bool TeacherBoard::await(const std::string& path,int max_wait_s) {
    if(!published_||attempted_) throw std::logic_error("invalid teacher await order");
    if(max_wait_s<0||max_wait_s>600||path.empty()||path.find('\0')!=std::string::npos)
        throw std::invalid_argument("teacher wait parameters");
    attempted_=true;
    if(payloads_.empty()) return false;
    using Clock=std::chrono::steady_clock;
    const auto start=Clock::now(), end=start+std::chrono::seconds(max_wait_s);
    bool complete=false;
    for(;;) {
        std::string bytes;
        const auto r=read_response(path,bytes);
        if(r!=Read::Absent) {
            std::array<Hint,24> candidate{};
            complete=(r==Read::Ready)&&parse(bytes,payloads_.size(),candidate);
            if(complete) hints_=candidate; // no partial advice ever reaches a learner
            break;
        }
        const auto now=Clock::now();
        if(now>=end) break;
        std::this_thread::sleep_until(std::min(end,now+std::chrono::milliseconds(150)));
    }
    wait_s_=std::chrono::duration<double>(Clock::now()-start).count();
    return complete;
}

Hint TeacherBoard::hint(int id) const {
    if(!attempted_) throw std::logic_error("teacher responses have not been received");
    if(id<1||static_cast<std::size_t>(id)>payloads_.size()) throw std::out_of_range("teacher prompt id");
    return hints_[id-1];
}
Hint reverse(Hint h) {
    switch(h) {
    case Hint::NoHint: return Hint::NoHint;
    case Hint::Recheck: return Hint::Continue;
    case Hint::Continue: return Hint::Recheck;
    }
    throw std::invalid_argument("unknown teacher hint");
}
} // namespace gnle5
