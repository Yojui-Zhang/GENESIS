// Standalone UI for the research-only GENESIS embodied individual. All UI fields
// are built from the current public body, observations or witnessed own history.
// Authoritative world bytes cross this file ONLY as an opaque stable checkpoint.
#include "state.hpp"
#include <array>
#include <cerrno>
#include <charconv>
#include <cstdint>
#include <cstdio>
#include <utility>
#include <dirent.h>
#include <fcntl.h>
#include <iostream>
#include <memory>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <sys/file.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

namespace {
using U=std::uint64_t;
using S=std::string;
using Bytes=gnle7::Bytes;
using Session=preview03::Session;
using Point=gnle12::Point;
using Args=std::vector<S>;
constexpr std::size_t SaveCap=16*1024;
constexpr const char* SaveName="individual.gpv3";
constexpr const char* IdentityName=".genesis-identity";
void ck(bool v,const char* why){if(!v)throw std::runtime_error(why);}
const char* tf(bool v){return v?"true":"false";}
S q(const S&s){
    const char* h="0123456789abcdef";S o="\"";
    for(unsigned char c:s){if(c=='"'||c=='\\'){o+='\\';o+=char(c);}
        else if(c<32){o+="\\u00";o+=h[c>>4];o+=h[c&15];}else o+=char(c);}
    return o+'"';
}
S xy(Point p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
U dec(const S&s){
    U v=0;auto r=std::from_chars(s.data(),s.data()+s.size(),v,10);
    ck(!s.empty()&&r.ec==std::errc{}&&r.ptr==s.data()+s.size(),"expected unsigned decimal integer");return v;
}
int between(U n,int lo,int hi){
    ck(n>=static_cast<U>(lo)&&n<=static_cast<U>(hi),"number outside supported range");return int(n);
}
Args fields(const S&s){std::istringstream in(s);Args a;S t;while(in>>t){ck(a.size()<12,"too many fields");a.push_back(t);}return a;}
U random_word(){
    U v=0;std::size_t pos=0;
    while(pos<sizeof(v)){ssize_t n=::getrandom(reinterpret_cast<char*>(&v)+pos,sizeof(v)-pos,0);
        if(n<0&&errno==EINTR)continue;
        ck(n>0,"could not obtain system randomness");pos+=std::size_t(n);}
    return v;
}
U nonzero_random(){U v=random_word();while(!v)v=random_word();return v;}
preview03::Birth birth_args(const Args&a){
    ck(a.size()==1||a.size()==12,"new: expected no parameters or a reproducibility ticket");
    preview03::Birth b{};
    if(a.size()==1){
        b.owner=nonzero_random();b.world=nonzero_random();b.seed=random_word();
        b.reference=int(1+(random_word()&1));b.swap=int(random_word()&1);b.law=int(random_word()&3);
        b.first=int(1+(random_word()&1));b.third=int(1+(random_word()&1));
        for(auto& selector:b.selectors)selector=random_word();
    }else{
        b.owner=dec(a[1]);b.world=dec(a[2]);b.seed=dec(a[3]);b.reference=between(dec(a[4]),1,2);
        b.swap=between(dec(a[5]),0,1);b.law=between(dec(a[6]),0,3);
        b.first=between(dec(a[7]),1,2);b.third=between(dec(a[8]),1,2);
        for(int i=0;i<3;++i)b.selectors[i]=dec(a[9+i]);
    }
    ck(b.owner&&b.world,"zero owner or world identity");return b;
}
struct Fd{
    int n;explicit Fd(int v=-1):n(v){}~Fd(){if(n>=0)::close(n);}
    Fd(const Fd&)=delete;Fd&operator=(const Fd&)=delete;
    void sync_close(){ck(::fsync(n)==0,"state file sync failed");int v=n;n=-1;ck(::close(v)==0,"state file close failed");}
};
void write_all(int fd,const void* input,std::size_t size){
    auto data=static_cast<const unsigned char*>(input);std::size_t off=0;
    while(off<size){ssize_t n=::write(fd,data+off,size-off);if(n<0&&errno==EINTR)continue;
        ck(n>0,"state file write failed");off+=std::size_t(n);}
}
class Directory{
    Fd dir;
    void slot_ok(const char* name)const{
        struct stat st{};int z=::fstatat(dir.n,name,&st,AT_SYMLINK_NOFOLLOW);
        if(z<0){ck(errno==ENOENT,"state slot unavailable");return;}
        ck(S_ISREG(st.st_mode)&&st.st_uid==::geteuid()&&st.st_nlink==1,"invalid state slot");
    }
    Bytes read(const char* name,std::size_t cap)const{
        Fd f(::openat(dir.n,name,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK));
        ck(f.n>=0,"checkpoint or identity not found");
        struct stat st{};ck(::fstat(f.n,&st)==0&&S_ISREG(st.st_mode)&&st.st_uid==::geteuid()&&st.st_nlink==1
            &&st.st_size>0&&static_cast<unsigned long long>(st.st_size)<=cap,"invalid state file");
        Bytes bytes(std::size_t(st.st_size));std::size_t off=0;
        while(off<bytes.size()){ssize_t n=::read(f.n,bytes.data()+off,bytes.size()-off);if(n<0&&errno==EINTR)continue;
            ck(n>0,"short state file");off+=std::size_t(n);}
        char x;ssize_t extra;do{extra=::read(f.n,&x,1);}while(extra<0&&errno==EINTR);
        ck(extra==0,"state file changed");return bytes;
    }
public:
    explicit Directory(const char* path):dir(::open(path,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW)){
        ck(dir.n>=0,"supply an existing private state directory, not a symlink");
        struct stat st{};ck(::fstat(dir.n,&st)==0&&S_ISDIR(st.st_mode)&&st.st_uid==::geteuid()
            &&!(st.st_mode&0077),"state directory must be private to its owner (0700)");
        ck(::flock(dir.n,LOCK_EX|LOCK_NB)==0,"state directory already in use");
    }
    bool empty()const{
        Fd fd(::openat(dir.n,".",O_RDONLY|O_DIRECTORY|O_CLOEXEC));ck(fd.n>=0,"cannot inspect state directory");
        DIR* d=::fdopendir(fd.n);ck(d!=nullptr,"cannot inspect state directory");fd.n=-1;bool ok=true;errno=0;
        while(auto* entry=::readdir(d)){S n=entry->d_name;if(n!="."&&n!=".."){ok=false;break;}errno=0;}
        const int e=errno;::closedir(d);ck(!e,"directory listing failed");return ok;
    }
    std::pair<U,U> identity()const{
        auto bytes=read(IdentityName,48);S s(bytes.begin(),bytes.end());auto w=fields(s);
        ck(w.size()==2,"invalid identity binding");U o=dec(w[0]),v=dec(w[1]);
        ck(o&&v&&s==std::to_string(o)+" "+std::to_string(v)+"\n","invalid identity binding");return {o,v};
    }
    void bind(U owner,U world)const{
        ck(empty(),"use a new empty directory for a new individual");
        Fd f(::openat(dir.n,IdentityName,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600));
        ck(f.n>=0,"state directory already bound or not writable");
        try{S s=std::to_string(owner)+" "+std::to_string(world)+"\n";
            write_all(f.n,s.data(),s.size());f.sync_close();ck(::fsync(dir.n)==0,"identity directory sync failed");
        }catch(...){::unlinkat(dir.n,IdentityName,0);throw;}
    }
    void save(const Session&s)const{
        auto who=identity();ck(who.first==s.body().owner()&&who.second==s.body().world(),"foreign owner or world");
        const auto bytes=s.save(); // verifies true stable native + own history before touching disk
        ck(!bytes.empty()&&bytes.size()<=SaveCap,"checkpoint outside 16 KiB limit");slot_ok(SaveName);
        constexpr const char* tmp=".individual.gpv3.stage";
        Fd f(::openat(dir.n,tmp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600));
        ck(f.n>=0,"cannot create checkpoint staging file");
        bool renamed=false;try{
            write_all(f.n,bytes.data(),bytes.size());f.sync_close();slot_ok(SaveName);
            ck(::renameat(dir.n,tmp,dir.n,SaveName)==0,"atomic replacement failed");renamed=true;
            ck(::fsync(dir.n)==0,"checkpoint installed but directory sync failed");
        }catch(...){if(!renamed)::unlinkat(dir.n,tmp,0);throw;}
    }
    Session open(const Args&a)const{
        ck(a.size()==1||a.size()==3,"open [OWNER WORLD]");auto who=identity();
        if(a.size()==3)ck(dec(a[1])==who.first&&dec(a[2])==who.second,"foreign owner or world");
        return Session::open(read(SaveName,SaveCap),who.first,who.second);
    }
};

S summary(const Session*s,bool paused){
    if(!s)return "null";
    const auto&c=s->body();const auto&m=s->memory();const auto sc=c.scene();std::ostringstream o;
    o<<"{\"owner\":"<<q(std::to_string(c.owner()))<<",\"world\":"<<q(std::to_string(c.world()))
     <<",\"step\":"<<c.step()<<",\"cost\":"<<c.cost()<<",\"remaining\":"<<c.view().remaining
     <<",\"hand\":"<<c.view().holding<<",\"body\":"<<xy(sc.body)<<",\"dir\":"<<sc.heading
     <<",\"granted\":"<<tf(m.granted())<<",\"finished\":"<<tf(m.finished())<<",\"events\":"<<m.event_count()
     <<",\"phase\":"<<q(s->phase())<<",\"ready\":"<<tf(s->ready())<<",\"stable\":"<<tf(s->stable())
     <<",\"paused\":"<<tf(paused)<<",\"pid\":"<<::getpid()<<"}";return o.str();
}
S observation(const Session&s){
    const auto&v=s.body().view();const auto sc=s.body().scene();std::ostringstream o;
    o<<",\"view\":{\"cells\":[";for(std::size_t i=0;i<v.cells.size();++i){const auto&c=v.cells[i];if(i)o<<',';
        o<<'['<<c.wall<<','<<c.station<<','<<c.object<<','<<v.surface[i]<<']';}
    o<<"],\"objects\":["<<(sc.object_seen[0]?xy(sc.object[0]):"null")<<','<<(sc.object_seen[1]?xy(sc.object[1]):"null")
     <<"],\"ref\":"<<v.reference<<",\"initial_dir\":"<<v.initial_dir<<"}";return o.str();
}
S remembered(const Session&s){
    const auto&m=s.memory();std::array<std::optional<Point>,2> orig{};std::ostringstream o;
    o<<",\"records\":[";
    for(int i=0;i<m.event_count();++i){const auto&e=m.event(i);
        if(!orig.at(std::size_t(e.id-1)))orig[e.id-1]=e.from;
        if(i)o<<',';
        o<<"{\"seq\":"<<e.seq<<",\"id\":"<<e.id<<",\"from\":"<<xy(e.from)<<",\"to\":"<<xy(e.to)
         <<",\"pick_step\":"<<e.pick_step<<",\"drop_step\":"<<e.drop_step
         <<",\"pick_cost\":"<<e.pick_total<<",\"drop_cost\":"<<e.drop_total<<",\"result\":"<<tf(e.result)<<"}";}
    o<<"],\"original\":["<<(orig[0]?xy(*orig[0]):"null")<<','<<(orig[1]?xy(*orig[1]):"null")
     <<"],\"pending_move\":"<<tf(m.pending_move())<<",\"source\":\"own_matched_pick_drop_receipts\"";return o.str();
}
S delta(const preview03::Result&r){return ",\"delta\":{\"actions\":"+std::to_string(r.actions)+",\"cost\":"+std::to_string(r.cost)+",\"events\":"+std::to_string(r.events)+"}";}
const std::set<S> commands={"new","inspect","observe","explore","assign","activity","memory","why","run","pause","save","open","resume","quit","help"};
void arity1(const Args&a){ck(a.size()==1,"command takes no parameters");}
int budget(const Args&a){ck(a.size()<=2,"expected optional step limit 1..128");return a.size()==2?between(dec(a[1]),1,128):128;}
int shell(Directory&d){
    std::unique_ptr<Session> s;bool paused=false;
    if(::isatty(STDIN_FILENO))std::cerr<<"GENESIS Embodied v0.3｜新個體：new；既有個體：open；指令說明：help\n";
    for(;;){S line;bool overflow=false;int ch=0;
        while((ch=std::cin.get())!=EOF&&ch!='\n'){if(line.size()<512)line.push_back(char(ch));else overflow=true;}
        if(ch==EOF&&line.empty()&&!overflow)return 0;
        S cmd="unknown",status="REJECTED",extra;bool ok=false,leave=false;
        const int start_step=s?s->body().step():-1,start_cost=s?s->body().cost():-1;
        try{
            ck(!overflow,"command too long");auto a=fields(line);ck(!a.empty()&&commands.count(a.front()),"unknown command");
            cmd=a.front();
            if(cmd=="new"){ck(!s,"a live individual already exists");ck(d.empty(),"use a new empty directory for a new individual");
                const auto b=birth_args(a);auto f=std::make_unique<Session>(Session::birth(b));d.bind(b.owner,b.world);s=std::move(f);paused=false;status="BORN";}
            else if(cmd=="open"){ck(!s,"cannot replace an active session");s=std::make_unique<Session>(d.open(a));paused=true;status="OPENED";}
            else if(cmd=="help"){arity1(a);status="HELP";extra=",\"commands\":[\"new\",\"inspect\",\"observe\",\"explore [N]\",\"assign\",\"activity\",\"memory\",\"why\",\"run [N]\",\"pause\",\"save\",\"open [OWNER WORLD]\",\"resume [N]\",\"quit\"]";}
            else if(cmd=="quit"){arity1(a);leave=true;status="QUIT";}
            else {ck(bool(s),"use new or open first");
                if(cmd=="inspect"){arity1(a);status="INSPECTED";}
                else if(cmd=="observe"){arity1(a);extra=observation(*s);status="OBSERVED";}
                else if(cmd=="activity"){arity1(a);const auto&m=s->memory();extra=",\"task\":"+S(m.granted()?"\"temporary_borrow_then_restore\"":"null")+",\"grant_step\":"+(m.granted()?std::to_string(m.grant_step()):"null");status="ACTIVITY";}
                else if(cmd=="memory"){arity1(a);extra=remembered(*s);status="MEMORY";}
                else if(cmd=="why"){arity1(a);extra=",\"reason\":"+q(s->why());status="WHY";}
                else if(cmd=="pause"){arity1(a);ck(s->stable(),"not at a stable save boundary");paused=true;status="PAUSED";}
                else if(cmd=="save"){arity1(a);ck(s->stable(),"not at a stable save boundary");d.save(*s);status="SAVED";}
                else if(cmd=="assign"){arity1(a);ck(!paused,"paused; resume first");const auto r=s->assign();status=r.status;extra=delta(r);}
                else if(cmd=="explore"){int n=budget(a);ck(!paused,"paused; resume first");const auto r=s->explore(n);status=r.status;extra=delta(r);}
                else if(cmd=="run"||cmd=="resume"){int n=budget(a);
                    if(cmd=="run")ck(!paused,"paused; use resume");
                    if(cmd=="resume"&&!s->memory().granted()){
                        // A pre-assign checkpoint can resume without inventing a job.
                        ck(paused,"no assigned activity");
                        paused=false;status="RESUMED_NO_TASK";extra=",\"delta\":{\"actions\":0,\"cost\":0,\"events\":0}";
                    }else{const auto r=s->run(n);paused=false;status=r.status;extra=delta(r);}
                }else throw std::runtime_error("unknown command");
            }
            ok=true;
        }catch(const std::exception&e){status=s&&start_step>=0&&(s->body().step()!=start_step||s->body().cost()!=start_cost)?"ERROR_AFTER_ACTION":"REJECTED";extra=",\"reason\":"+q(e.what());}
        std::cout<<"{\"ok\":"<<tf(ok)<<",\"cmd\":"<<q(cmd)<<",\"status\":"<<q(status)
                 <<",\"state\":"<<summary(s.get(),paused)<<extra<<"}"<<std::endl;
        if(leave||ch==EOF)return 0;
    }
}
}
int main(int argc,char**argv){
    try{ck(argc==2,"usage: Genesis-Embodied-Individual STATE_DIR");Directory dir(argv[1]);return shell(dir);}
    catch(const std::exception&e){std::cerr<<"Genesis: "<<e.what()<<'\n';return 1;}
}
