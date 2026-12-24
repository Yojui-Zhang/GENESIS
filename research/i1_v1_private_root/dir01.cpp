// Real empty-directory custody test only; no World, DB, IPC, or permission mint.
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <iostream>
#include <linux/fs.h>
#include <stdexcept>
#include <string>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

namespace dir01 {
constexpr char leaf[]="marker";
constexpr char missingTarget[]="dir01-absent-target";
constexpr int dirFlags=O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC;
void require(bool ok,const char* what){if(!ok)throw std::runtime_error(what);}
class Fd {
    int value=-1;
public:
    explicit Fd(int fd):value(fd){require(fd>=0,"fd acquisition failed");}
    Fd(const Fd&)=delete; Fd& operator=(const Fd&)=delete;
    ~Fd(){if(value>=0)(void)::close(value);}
    int get()const noexcept{return value;}
    void finish(){const int fd=value;value=-1;require(fd>=0&&::close(fd)==0,"checked close failed");}
};
bool same(const struct stat& a,const struct stat& b) noexcept {
    return a.st_dev==b.st_dev && a.st_ino==b.st_ino;
}
bool rootMode(const struct stat& s) noexcept {
    return S_ISDIR(s.st_mode)&&s.st_uid==0&&(s.st_mode&0022)==0;
}
bool tmpMode(const struct stat& s) noexcept {
    return S_ISDIR(s.st_mode)&&s.st_uid==0&&(s.st_mode&07777)==01777;
}
bool privateMode(const struct stat& s,uid_t uid) noexcept {
    return S_ISDIR(s.st_mode)&&s.st_uid==uid&&(s.st_mode&07777)==0700;
}
struct stat info(int fd){struct stat s{};require(::fstat(fd,&s)==0,"fstat failed");return s;}
struct stat named(int fd,const char* name){struct stat s{};require(::fstatat(fd,name,&s,AT_SYMLINK_NOFOLLOW)==0,"nofollow stat failed");return s;}
bool absent(int fd,const char* name) noexcept {
    struct stat s{};
    return ::fstatat(fd,name,&s,AT_SYMLINK_NOFOLLOW)<0 && errno==ENOENT;
}
std::string randomName(){
    unsigned char bytes[16]{};
    require(::getrandom(bytes,sizeof(bytes),GRND_NONBLOCK)==ssize_t(sizeof(bytes)),"directory entropy unavailable");
    static constexpr char hex[]="0123456789abcdef";
    std::string name="genesis-dir01-";
    for(unsigned char x:bytes){name+=hex[x>>4];name+=hex[x&15];}
    return name;
}
class Ancestor {
    Fd root{::open("/",dirFlags)},tmp{::openat(root.get(),"tmp",dirFlags)};
    struct stat root0=info(root.get()),tmp0=info(tmp.get());
    const uid_t uid=::geteuid();
public:
    Ancestor(){require(uid!=0&&::getuid()==uid&&valid(),"trusted parent unavailable");}
    bool valid()const noexcept {
        struct stat r{},t{},rPath{},tAt{},tPath{};
        return ::getuid()==uid && ::geteuid()==uid && uid!=0 &&
            ::fstat(root.get(),&r)==0 && ::fstat(tmp.get(),&t)==0 &&
            ::fstatat(AT_FDCWD,"/",&rPath,AT_SYMLINK_NOFOLLOW)==0 &&
            ::fstatat(root.get(),"tmp",&tAt,AT_SYMLINK_NOFOLLOW)==0 &&
            ::fstatat(AT_FDCWD,"/tmp",&tPath,AT_SYMLINK_NOFOLLOW)==0 &&
            rootMode(r)&&rootMode(rPath)&&tmpMode(t)&&tmpMode(tAt)&&tmpMode(tPath)&&
            same(r,root0)&&same(r,rPath)&&same(t,tmp0)&&same(t,tAt)&&same(t,tPath);
    }
    int parent()const noexcept{return tmp.get();}
    uid_t owner()const noexcept{return uid;}
    dev_t device()const noexcept{return tmp0.st_dev;}
    void finish(){tmp.finish();root.finish();}
};
// A new empty directory, at the fixed trusted location. Test-only Fixture may
// deliberately invalidate its own object. The lease does not issue permissions.
struct Fixture;
class Lease {
    friend struct Fixture;
    const Ancestor& base;
    const std::string name;
    Fd held;
    const struct stat original;
    bool sealed=false;
    static int create(const Ancestor& a,const std::string& n){
        require(a.valid(),"parent continuity unavailable before mkdirat");
        require(::mkdirat(a.parent(),n.c_str(),0700)==0,"fresh directory reservation failed");
        // No automatic cleanup/retry if creation was partial or identity unclear.
        const int fd=::openat(a.parent(),n.c_str(),dirFlags);
        require(fd>=0,"new directory open failed");
        return fd;
    }
public:
    enum class Finding {Accepted,AncestorUnavailable,DirectoryLost,DirectoryMissing,DirectoryUnknown,LeafPresent,LeafUnknown,Sealed};
    explicit Lease(const Ancestor& a):base(a),name(randomName()),held(create(a,name)),original(info(held.get())){}
    Lease(const Lease&)=delete; Lease& operator=(const Lease&)=delete;
    Finding checkFresh() noexcept {
        if(sealed)return Finding::Sealed;
        const auto reject=[this](Finding f){sealed=true;return f;};
        if(!base.valid())return reject(Finding::AncestorUnavailable);
        struct stat open{},path{},entry{};
        // A syscall failure cannot count as the predetermined mode/inode loss.
        if(::fstat(held.get(),&open)!=0)return reject(Finding::DirectoryUnknown);
        if(::fstatat(base.parent(),name.c_str(),&path,AT_SYMLINK_NOFOLLOW)!=0){
            return reject(errno==ENOENT?Finding::DirectoryMissing:Finding::DirectoryUnknown);
        }
        if(!same(open,original)||!same(open,path)||open.st_dev!=base.device()||
           !privateMode(open,base.owner())||!privateMode(path,base.owner()))return reject(Finding::DirectoryLost);
        if(::fstatat(held.get(),leaf,&entry,AT_SYMLINK_NOFOLLOW)==0)return reject(Finding::LeafPresent);
        if(errno!=ENOENT)return reject(Finding::LeafUnknown);
        return Finding::Accepted;
    }
};
const char* label(Lease::Finding f){
    using F=Lease::Finding;
    switch(f){case F::Accepted:return "Accepted";case F::AncestorUnavailable:return "AncestorUnavailable";
        case F::DirectoryLost:return "DirectoryLost";case F::DirectoryMissing:return "DirectoryMissing";
        case F::DirectoryUnknown:return "DirectoryUnknown";case F::LeafPresent:return "LeafPresent";
        case F::LeafUnknown:return "LeafUnknown";case F::Sealed:return "Sealed";}
    return "Invalid";
}
// Narrow fixture cleanup: only known objects we created, no recursion. A
// stat/then-unlink is NOT atomic against same-UID/privileged interference;
// trusted fixture domain excludes them. Error stops, leaving unknown objects.
void removeOwnedDir(const Ancestor& a,const std::string& n,const struct stat& expected){
    require(a.valid(),"cleanup parent not trusted");
    const auto actual=named(a.parent(),n.c_str());
    require(same(actual,expected)&&privateMode(actual,a.owner()),"cleanup root identity/mode mismatch");
    require(::unlinkat(a.parent(),n.c_str(),AT_REMOVEDIR)==0,"nonrecursive owned directory cleanup failed");
    require(absent(a.parent(),n.c_str()),"directory name not absent after cleanup");
}
void removeOwnedMarker(int fd,const struct stat& expected,bool link,uid_t uid){
    const auto actual=named(fd,leaf);
    require(same(actual,expected)&&actual.st_uid==uid&&(link?S_ISLNK(actual.st_mode):S_ISREG(actual.st_mode)),"cleanup marker identity mismatch");
    require(::unlinkat(fd,leaf,0)==0&&absent(fd,leaf),"known marker cleanup failed");
}
void renameOwned(int parent,const std::string& from,const std::string& to){
    require(::syscall(SYS_renameat2,parent,from.c_str(),parent,to.c_str(),RENAME_NOREPLACE)==0,"owned directory rename failed");
}
struct Fixture {
    Ancestor a;
    using F=Lease::Finding;
    unsigned accepted=0,loss=0,stillSealed=0,checks=0,roots=0;
    void check(Lease& l,const char* fixture,const char* cut,F want){
        const auto got=l.checkFresh();++checks;
        std::cout<<"CHECK "<<fixture<<' '<<cut<<" actual="<<label(got)<<" expected="<<label(want)<<std::endl;
        require(got==want,"frozen custody check differs");
        if(want==F::Accepted)++accepted;
        else if(want==F::Sealed)++stillSealed;
        else ++loss;
    }
    void initial(Lease& l,const char* fixture){++roots;check(l,fixture,"initial",F::Accepted);}
    void end(Lease& l){
        // Still the originally created directory, even after sealing. This
        // allows cleanup of a known artificial fixture, never reopening authority.
        require(same(info(l.held.get()),l.original),"held directory mismatch at cleanup");
        removeOwnedDir(a,l.name,l.original);l.held.finish();
    }
    void independent(){
        Lease x(a),y(a);initial(x,"A");initial(y,"B");
        const auto sx=info(x.held.get()),sy=info(y.held.get());
        const bool distinct=!same(sx,sy);
        require(distinct&&x.name!=y.name,"new directories not distinct");
        require(absent(x.held.get(),leaf)&&absent(y.held.get(),leaf),"initial marker not absent");
        std::cout<<"PAIRED distinct_live_directories="<<distinct<<" both_marker_absent=1"<<std::endl;
        end(y);end(x);
    }
    void mode(){
        Lease l(a);initial(l,"Mode");
        require(::fchmod(l.held.get(),0750)==0,"own fixture mode change failed");
        require((info(l.held.get()).st_mode&07777)==0750,"changed mode not observed");
        check(l,"Mode","changed",F::DirectoryLost);
        require(::fchmod(l.held.get(),0700)==0&&privateMode(info(l.held.get()),a.owner()),"own fixture mode restore failed");
        check(l,"Mode","restored",F::Sealed);end(l);
    }
    void replace(){
        Lease l(a);initial(l,"Replace");
        const auto displaced=randomName();
        require(a.valid()&&same(named(a.parent(),l.name.c_str()),l.original),"fixture path lost before move");
        renameOwned(a.parent(),l.name,displaced);
        require(same(named(a.parent(),displaced.c_str()),l.original)&&absent(a.parent(),l.name.c_str()),"own fixture relocation mismatch");
        require(::mkdirat(a.parent(),l.name.c_str(),0700)==0,"replacement fixture creation failed");
        Fd replacement(::openat(a.parent(),l.name.c_str(),dirFlags));const auto replacementID=info(replacement.get());
        const bool distinct=!same(replacementID,l.original)&&same(info(l.held.get()),l.original);
        require(distinct&&privateMode(replacementID,a.owner())&&same(named(a.parent(),l.name.c_str()),replacementID),"replacement not distinct same-mode directory");
        std::cout<<"REPLACE held_original_valid=1 same_name_distinct_inode="<<distinct<<" replacement_mode_owner_match=1"<<std::endl;
        check(l,"Replace","replaced",F::DirectoryLost);
        removeOwnedDir(a,l.name,replacementID);replacement.finish();
        require(same(named(a.parent(),displaced.c_str()),l.original),"fixture original lost before restore");
        renameOwned(a.parent(),displaced,l.name);
        require(same(named(a.parent(),l.name.c_str()),l.original)&&privateMode(info(l.held.get()),a.owner()),"restore identity mismatch");
        check(l,"Replace","restored",F::Sealed);end(l);
    }
    void regular(){
        Lease l(a);initial(l,"Regular");
        Fd marker(::openat(l.held.get(),leaf,O_CREAT|O_EXCL|O_NOFOLLOW|O_WRONLY|O_CLOEXEC,0600));
        const auto m=info(marker.get());
        require(S_ISREG(m.st_mode)&&m.st_uid==a.owner()&&m.st_size==0&&(m.st_mode&07777)==0600,"bad artificial marker");
        check(l,"Regular","marker_present",F::LeafPresent);
        removeOwnedMarker(l.held.get(),m,false,a.owner());marker.finish();
        check(l,"Regular","restored",F::Sealed);end(l);
    }
    void link(){
        Lease l(a);initial(l,"Link");
        require(absent(l.held.get(),missingTarget),"link target must be absent in fixture");
        require(::symlinkat(missingTarget,l.held.get(),leaf)==0,"own artificial symlink failed");
        auto m=named(l.held.get(),leaf);
        require(S_ISLNK(m.st_mode)&&m.st_uid==a.owner()&&absent(l.held.get(),missingTarget),"bad artificial link");
        check(l,"Link","dangling_marker",F::LeafPresent);
        removeOwnedMarker(l.held.get(),m,true,a.owner());
        check(l,"Link","restored",F::Sealed);end(l);
    }
    void run(){
        std::cout<<"PARENT root_owned_nonwritable=1 tmp_root_sticky1777=1 real_effective_uid_match_nonroot=1"<<std::endl;
        independent();mode();replace();regular();link();
        require(roots==6&&checks==14&&accepted==6&&loss==4&&stillSealed==4,"frozen check denominator differs");
        a.finish();
        std::cout<<"SUMMARY roots="<<roots<<" checks="<<checks<<" initial_accept="<<accepted<<" observed_loss="<<loss<<" restored_sealed="<<stillSealed<<" cleanup=checked_nonrecursive zero_byte_marker=1 dangling_link=1 database_opens=0"<<std::endl;
    }
};
}
int main(){try{dir01::Fixture fixture;fixture.run();return 0;}catch(const std::exception& e){std::cerr<<"STOP "<<e.what()<<"; no recursive cleanup or retry; possible scratch remains (count unverified)\n";return 2;}}
