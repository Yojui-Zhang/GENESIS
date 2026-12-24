// SUP01 isolated fixed study candidate. Current permission: -fsyntax-only.
// DO NOT LINK OR EXECUTE without a separate verified owner approval and root
// gate release for this exact frozen table. No internal flag authenticates that
// launch; same-UID malicious code and other writers are outside the domain.
#include "axial_contact.hpp"
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>
#include <sys/stat.h>

namespace axial_contact {
namespace admission_fs {
constexpr char leaf[]="world.sqlite";
constexpr const char* aux[]={"world.sqlite-journal","world.sqlite-wal","world.sqlite-shm"};
constexpr int dirFlags=O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC;
[[noreturn]] void stop(const char* reason){
    // This is a terminal study failure, not SQLite close or cleanup evidence.
    // No further outer unwind or operation; inner constructor/transaction
    // unwinding may already have done cleanup, never assume close success.
    std::cerr<<"STOP "<<reason<<"; preserve all study roots; no retry/delete/reopen\n"<<std::flush;
    std::cout<<std::flush;std::_Exit(2);
}
class Fd {
    int fd=-1;
public:
    explicit Fd(int p):fd(p){require(p>=0,"admission fd failed");}
    ~Fd(){if(fd>=0)(void)::close(fd);}
    Fd(const Fd&)=delete;Fd& operator=(const Fd&)=delete;
    int get()const noexcept{return fd;}
    void finish(){const int p=fd;fd=-1;require(p>=0&&::close(p)==0,"admission fd close unconfirmed");}
};
bool same(const struct stat&a,const struct stat&b){return a.st_dev==b.st_dev&&a.st_ino==b.st_ino;}
bool rootOk(const struct stat&s){return S_ISDIR(s.st_mode)&&s.st_uid==0&&(s.st_mode&0022)==0;}
bool tmpOk(const struct stat&s){return S_ISDIR(s.st_mode)&&s.st_uid==0&&(s.st_mode&07777)==01777;}
bool privateDir(const struct stat&s,uid_t uid){return S_ISDIR(s.st_mode)&&s.st_uid==uid&&(s.st_mode&07777)==0700;}
bool privateFile(const struct stat&s,uid_t uid){return S_ISREG(s.st_mode)&&s.st_uid==uid&&(s.st_mode&07777)==0600&&s.st_nlink==1;}
struct stat info(int fd){struct stat s{};require(::fstat(fd,&s)==0,"admission fstat unknown");return s;}
struct stat named(int fd,const char* name){struct stat s{};require(::fstatat(fd,name,&s,AT_SYMLINK_NOFOLLOW)==0,"admission pathname observation unknown");return s;}
bool absent(int fd,const char* name){struct stat s{};return ::fstatat(fd,name,&s,AT_SYMLINK_NOFOLLOW)<0&&errno==ENOENT;}
std::string freshName(){unsigned char bytes[16]{};require(::getrandom(bytes,sizeof(bytes),GRND_NONBLOCK)==ssize_t(sizeof(bytes)),"admission entropy unavailable");
    static const char hex[]="0123456789abcdef";std::string n="genesis-sup01-";for(unsigned char x:bytes){n+=hex[x>>4];n+=hex[x&15];}return n;}
class Parent {
    Fd root{::open("/",dirFlags)},tmp{::openat(root.get(),"tmp",dirFlags)};
    const struct stat root0=info(root.get()),tmp0=info(tmp.get());const uid_t uid=::geteuid();
public:
    Parent(){check();}
    void check()const{
        require(uid!=0&&::getuid()==uid&&::geteuid()==uid,"admission uid changed");
        auto r=info(root.get()),t=info(tmp.get()),rp=named(AT_FDCWD,"/"),ta=named(root.get(),"tmp"),tp=named(AT_FDCWD,"/tmp");
        require(rootOk(r)&&rootOk(rp)&&tmpOk(t)&&tmpOk(ta)&&tmpOk(tp)&&same(r,root0)&&same(r,rp)&&same(t,tmp0)&&same(t,ta)&&same(t,tp),"admission ancestor unavailable");
    }
    int fd()const noexcept{return tmp.get();}uid_t owner()const noexcept{return uid;}dev_t device()const noexcept{return tmp0.st_dev;}
    void finish(){tmp.finish();root.finish();}
};
class Lease {
    const Parent& parent;const std::string name;Fd dir;const struct stat original;
    std::optional<struct stat> file;
    static int create(const Parent&p,const std::string&n){p.check();require(::mkdirat(p.fd(),n.c_str(),0700)==0,"admission fresh dir reservation failed");return ::openat(p.fd(),n.c_str(),dirFlags);}
    void auxClean()const{
        for(auto name:aux){
            struct stat s{};const int rc=::fstatat(dir.get(),name,&s,AT_SYMLINK_NOFOLLOW);
            const int error=rc<0?errno:0;
            if(rc==0){std::cout<<"AUX "<<name<<" present; preserve\n";require(false,"sidecar present; preserve root");}
            if(error!=ENOENT){std::cout<<"AUX "<<name<<" unknown errno="<<error<<'\n';require(false,"sidecar unknown; preserve root");}
            std::cout<<"AUX "<<name<<" absent\n";
        }
        std::cout<<std::flush;require(std::cout.good(),"private auxiliary receipt failed");
    }
    void directory()const{
        parent.check();auto d=info(dir.get()),p=named(parent.fd(),name.c_str());
        require(same(d,original)&&same(d,p)&&d.st_dev==parent.device()&&privateDir(d,parent.owner())&&privateDir(p,parent.owner()),"admission directory custody lost");
    }
    struct stat regular()const{const auto s=named(dir.get(),leaf);require(privateFile(s,parent.owner())&&s.st_dev==original.st_dev,"admission leaf metadata unexpected");return s;}
public:
    explicit Lease(const Parent&p,const char* label):parent(p),name(freshName()),dir(create(p,name)),original(info(dir.get())){
        // This path/identity is a LOCAL PRIVATE receipt for the trusted outer
        // checker. It must be stripped from public summaries/external models.
        std::cout<<"LOCAL_ROOT "<<label<<" /tmp/"<<name<<" dir_dev="<<original.st_dev<<" dir_ino="<<original.st_ino<<std::endl;
        require(std::cout.good(),"private root receipt failed");fresh();
    }
    QString path()const{return QString::fromLatin1(("/tmp/"+name+"/"+leaf).c_str());}
    void fresh()const{directory();require(absent(dir.get(),leaf),"admission expected absent new leaf");auxClean();}
    void remember(){directory();file=regular();auxClean();std::cout<<"LOCAL_LEAF dev="<<file->st_dev<<" ino="<<file->st_ino<<" size="<<file->st_size<<std::endl;
        require(std::cout.good(),"private leaf receipt failed");}
    off_t liveCut()const{directory();const auto s=regular();require(file&&same(*file,s),"admission leaf identity changed");auxClean();require(s.st_size>=0&&s.st_size<=8388608,"admission leaf size beyond cap");
        std::cout<<"LOCAL_CUT same_leaf=1 dev="<<s.st_dev<<" ino="<<s.st_ino<<" size="<<s.st_size<<std::endl;
        require(std::cout.good(),"private file receipt failed");return s.st_size;}
    void placeholder(){fresh();Fd marker(::openat(dir.get(),leaf,O_CREAT|O_EXCL|O_NOFOLLOW|O_WRONLY|O_CLOEXEC,0600));
        const auto s=info(marker.get());require(privateFile(s,parent.owner())&&s.st_size==0&&same(s,regular()),"bad nonDB placeholder identity");
        marker.finish();remember();require(file&&same(s,*file),"marker identity lost after close");}
    off_t finish(){const off_t post=liveCut();dir.finish();return post;} // preserve whole root; no unlink/rename or raw DB reading
};
}

class V1ControlSupervisor final {
    using F=World::Fresh;
    using W=F::AdmissionWitness;
    using K=F::AdmissionFinding;
    using Result=F::Finding;
    using C=admission_detail::Creation;
    using H=admission_detail::Attempt;
    using Parent=admission_fs::Parent;
    // These archived constants are the original P0/row-path oracle, not values
    // generated by this program as its own expected outputs.
    inline static constexpr char pendingRoot[]="12e0e507ecd150d473ff4c9a4d74f511e9e7ee03f240be54255ab42dca7da004";
    inline static constexpr char pendingC[]="27b5f5833c947db3936370b36586617de5d3e36882d05c722d0d93ab4d034f9c";
    inline static constexpr char pendingR[]="0cd95f646675fe8af1a2038b7029ba31a16d1454a762fc7bfb22712cd128d11e";
    inline static constexpr char idleRoot[]="a47198e72d9c08e4fa5573cd5b16842d91c6973fbe5a3797e4547fd2fefb1a2c";
    inline static constexpr char idleR[]="7c7b6e775630c7c6bd9209deb7ff765189c025e720d3b82faa78d4ae39c6ba4d";
    struct Session {admission_fs::Lease lease;C creation;std::optional<F> fresh;
        Session(Parent&p,const char* label):lease(p,label){} };
    // This private mint consumes separately authorized execution context,
    // not an argv flag or self-issued authorization. It is only reached by
    // the fixed phases; there is no deployed/interactive API.
    static std::string code(const std::optional<int>& v){return v?std::to_string(*v):"none";}
    static void emitCreation(const C& c,const char* outcome){
        const char* closeDisposition=!c.handoffFailed?"none":!c.handoffHadHandle?"NoReturnedHandle":
            !c.handoffCloseRc?"NotAttemptedPotentialLive":*c.handoffCloseRc==SQLITE_OK?"OriginalHandleClosed":
            *c.handoffCloseRc==SQLITE_BUSY?"OriginalHandleStillOpen":"CloseUnknown";
        std::cout<<"CREATE "<<outcome<<" reserve="<<c.reserveCalled<<" reserved="<<c.reserved<<" reserveErr="<<code(c.reserveErr)
            <<" reserved_closed="<<c.reservationClosed<<" opens="<<c.opens<<" openRc="<<code(c.openRc)
            <<" rw="<<c.readwrite<<" delete="<<c.deleteJournal<<" full="<<c.fullSync<<" rootOnly="<<c.rootOnly
            <<" handoffComplete="<<c.handoffComplete<<" handoffFailed="<<c.handoffFailed<<" handoffHadHandle="<<c.handoffHadHandle
            <<" handoffCloseRc="<<code(c.handoffCloseRc)<<" handoffDisposition="<<closeDisposition
            <<" detachedWithoutCall="<<c.detachedWithoutCall<<std::endl;
    }
    static void open(Session&s,const Config& cfg){
        try{
            s.lease.fresh();const auto path=s.lease.path();
            s.fresh.emplace(World::createFresh(path,cfg,World::ManagementPermit(path,cfg,true,true,&s.creation)));
            require(s.fresh->completeAdmissionHandoff(s.creation),"original handoff not confirmed; preserve root");
            const auto& c=s.creation;
            require(c.reserveCalled&&c.reserved&&c.reservationClosed&&!c.reserveErr&&c.opens==1&&c.openRc==SQLITE_OK&&c.readwrite&&c.deleteJournal&&c.fullSync&&c.rootOnly&&c.handoffComplete&&!c.handoffFailed,"actual new root creation evidence incomplete");
            s.lease.remember();
        }catch(...){emitCreation(s.creation,"failed");throw;}
        emitCreation(s.creation,"returned");require(std::cout.good(),"private creation receipt failed");
    }
    static void checkCommitted(const F::Receipt&r,int id,const char* digest){
        require(r.finding==Result::CommittedNewRow&&r.id==id&&r.parent==id-1&&r.digest==digest,"normal C/R receipt mismatch");
    }
    static bool emptyReceipt(const F::Receipt&r){return r.id==0&&r.parent==0&&r.digest.isEmpty();}
    static void denied(const F::Receipt&r,Result wanted){require(r.finding==wanted&&emptyReceipt(r),"unexpected negative operation receipt");}
    static bool noPayload(const W&w){const auto& x=w.write;const auto& c=x.cleanup;
        return !w.prefix&&w.rows==0&&w.head==0&&w.parent==0&&w.tick==0&&!w.grant&&w.rootDigest.isEmpty()&&w.headDigest.isEmpty()&&
            !w.hadOriginal&&!w.originalKeyPresent&&w.originalRecord.finding==Result::Unknown&&emptyReceipt(w.originalRecord)&&
            !x.beginRc&&!x.entered&&!x.bound&&!x.newKey&&!x.existingKey&&!x.sameBytes&&x.head==0&&x.expected==0&&!x.stale&&!x.appendReached&&
            !c.rollbackRc&&!c.idle&&!c.noStatements&&!c.poisoned;}
    static void charge(off_t& total,off_t n){require(n>=0&&n<=8388608-total,"retained main file cap exceeded");total+=n;}
    // One original-view verifier: includes census and exact original-key
    // outcome from SAME snapshot, rather than two independent read queries.
    static W witness(Session&s,std::initializer_list<const char*> prefix,int tick,bool grant,
                     bool had=false,bool present=false,Result original=Result::Unknown){
        (void)s.lease.liveCut();
        auto w=s.fresh->admissionWitness(*s.fresh,prefix);
        std::cout<<"WITNESS verified="<<(w.finding==K::Verified)<<" rows="<<w.rows<<" prefix="<<w.prefix<<" head="<<w.head
                 <<" parent="<<w.parent<<" tick="<<w.tick<<" grant="<<w.grant<<" root="<<w.rootDigest.constData()<<" tail="<<w.headDigest.constData()
                 <<" original="<<w.hadOriginal<<" keyPresent="<<w.originalKeyPresent<<" originalResult="<<int(w.originalRecord.finding)<<std::endl;
        require(std::cout.good(),"private witness receipt failed");
        require(prefix.size()>0&&w.finding==K::Verified&&w.prefix&&w.rows==int(prefix.size())&&w.head==w.rows&&w.parent==w.head-1&&
            w.rootDigest==*prefix.begin()&&w.headDigest==*(prefix.end()-1)&&w.tick==tick&&w.grant==grant&&
            w.hadOriginal==had&&w.originalKeyPresent==present&&w.originalRecord.finding==original,"same-view admission witness mismatch");
        if(original==Result::ConfirmedOriginalRecord)require(w.originalRecord.id==w.head&&w.originalRecord.parent==w.parent&&w.originalRecord.digest==w.headDigest,"original record not expected terminal row");
        else require(emptyReceipt(w.originalRecord),"unknown/conflict disclosed row");
        (void)s.lease.liveCut();return w;
    }
    static bool stagePermitted(const Session&s){return s.fresh&&s.fresh->queryAllowed&&s.fresh->censusAllowed&&!s.fresh->pin.isEmpty()&&!s.fresh->inFlight;}
    static F::Receipt recordCommand(const Session&s,F::Receipt r){
        std::cout<<"COMMAND finding="<<int(r.finding)<<" unverified_post_read=1\n";
        if(stagePermitted(s)){
            const auto& h=s.fresh->attempt;const auto& c=h.cleanup;
            std::cout<<"ATTEMPT unverified_post_read=1 begin="<<code(h.beginRc)<<" entered="<<h.entered<<" bound="<<h.bound
                <<" newKey="<<h.newKey<<" existingKey="<<h.existingKey<<" sameBytes="<<(h.existingKey?std::to_string(h.sameBytes):"none")
                <<" head="<<(h.head>0?std::to_string(h.head):"none")<<" expect="<<(h.expected>0?std::to_string(h.expected):"none")
                <<" stale="<<h.stale<<" appendReached="<<h.appendReached<<" rollbackCalled="<<c.rollbackRc.has_value()<<" rollbackRc="<<code(c.rollbackRc)
                <<" postIdle="<<c.idle<<" noStatements="<<c.noStatements<<" poison="<<c.poisoned<<'\n';
        }else std::cout<<"ATTEMPT scope unavailable; no protected trace disclosed\n";
        std::cout<<std::flush;require(std::cout.good(),"private command evidence failed");return r;
    }
    static void rejected(const H& h,int head,int expected,bool existing,bool sameBytes){
        const auto& c=h.cleanup;
        require(h.beginRc==SQLITE_OK&&h.entered&&h.bound&&h.head==head&&h.expected==expected&&!h.appendReached&&h.existingKey==existing&&h.newKey!=existing&&
            h.stale==!existing&&h.sameBytes==sameBytes&&c.rollbackRc==SQLITE_OK&&c.idle&&c.noStatements&&!c.poisoned,"negative write phase/checked cleanup incomplete; no delta proof");
    }
    static void negativeBeforeRead(const Session&s,int head,int expected,bool existing,bool sameBytes){
        // Independent read is not a cleanup action: unexpected rejection must
        // stop before the additional DB read, even if a handle appears idle.
        require(stagePermitted(s),"negative private stage unavailable");
        rejected(s.fresh->attempt,head,expected,existing,sameBytes);
    }
    static off_t finish(Session&s){
        // Check identity before close; poison/foreign does not restore rights.
        (void)s.lease.liveCut();const auto r=s.fresh->finishOriginal();
        std::cout<<"FINISH result="<<int(r.finding)<<" sqliteCode="<<code(r.sqliteCode)<<std::endl;
        require(std::cout.good(),"private close receipt failed");
        require(r.finding==F::CloseFinding::OriginalHandleClosed&&r.sqliteCode==SQLITE_OK,"original checked close not confirmed");
        s.fresh.reset();return s.lease.finish(); // actual post-close size, preserve whole root
    }
    static void phaseA(Parent&p){
        Session a(p,"A1"),b(p,"A2"); // both leases exist before either DB
        try {
            open(a,{"pending",1,1,100});open(b,{"pending",1,1,100});
            witness(a,{pendingRoot},0,true);witness(b,{pendingRoot},0,true);
            (void)a.lease.liveCut();(void)b.lease.liveCut();
            const auto foreign=a.fresh->admissionWitness(*b.fresh,{pendingRoot});
            std::cout<<"FOREIGN actualGuardRejected="<<(foreign.finding==K::ForeignBindingRejected)<<" pinsDistinct="<<foreign.pinsDistinct<<" payloadEmpty="<<noPayload(foreign)<<'\n';
            require(foreign.finding==K::ForeignBindingRejected&&foreign.pinsDistinct&&noPayload(foreign),"foreign guard rejection not established");
            off_t total=0;charge(total,a.lease.liveCut());charge(total,b.lease.liveCut());
            total=0;charge(total,finish(a));charge(total,finish(b));
        }catch(const std::exception&e){admission_fs::stop(e.what());}catch(...){admission_fs::stop("A unknown failure");}
        Session neg(p,"A3-nonDB");
        try {
            neg.lease.placeholder();const auto path=neg.lease.path();Config cfg{"pending",1,1,100};bool refused=false;
            try {neg.fresh.emplace(World::createFresh(path,cfg,World::ManagementPermit(path,cfg,false,false,&neg.creation)));}
            catch(...){refused=true;}
            const auto& c=neg.creation;
            emitCreation(c,"A3-reservation");require(std::cout.good(),"A3 reserve receipt failed");
            require(refused&&!neg.fresh&&c.reserveCalled&&!c.reserved&&c.reserveErr==EEXIST&&!c.reservationClosed&&c.opens==0&&!c.openRc&&!c.handoffComplete&&!c.handoffCloseRc,"actual O_EXCL A3 EEXIST not established");
            require(neg.lease.liveCut()==0,"nonDB marker changed");neg.lease.finish();
        }catch(const std::exception&e){admission_fs::stop(e.what());}catch(...){admission_fs::stop("A3 unknown failure");}
    }
    static off_t normalB(Parent&p){
        Session s(p,"B-normal");
        try {
            open(s,{"pending",1,1,100});witness(s,{pendingRoot},0,true);
            (void)s.lease.liveCut();checkCommitted(recordCommand(s,s.fresh->advance("acquire",1,3)),2,pendingC);
            witness(s,{pendingRoot,pendingC},3,true,true,true,Result::ConfirmedOriginalRecord);
            (void)s.lease.liveCut();checkCommitted(recordCommand(s,s.fresh->revokeSensor("revoke",2)),3,pendingR);
            witness(s,{pendingRoot,pendingC,pendingR},3,false,true,true,Result::ConfirmedOriginalRecord);
            s.fresh->disableManagementRead();denied(s.fresh->inquireOriginal(),Result::Denied);
            const auto w=s.fresh->admissionWitness(*s.fresh,{pendingRoot,pendingC,pendingR});
            require(w.finding==K::Denied&&noPayload(w)&&!w.pinsDistinct,"withdrawn management census disclosed");return finish(s);
        }catch(const std::exception&e){admission_fs::stop(e.what());}catch(...){admission_fs::stop("B normal unknown failure");}
    }
    static off_t existingB(Parent&p,bool duplicate){
        // Only these two predetermined cases use this internal function.
        Session s(p,duplicate?"B-duplicate":"B-conflict");
        try {
            open(s,{"pending",1,1,100});witness(s,{pendingRoot},0,true);
            (void)s.lease.liveCut();checkCommitted(recordCommand(s,s.fresh->advance("acquire",1,3)),2,pendingC);
            witness(s,{pendingRoot,pendingC},3,true,true,true,Result::ConfirmedOriginalRecord);
            (void)s.lease.liveCut();denied(recordCommand(s,s.fresh->advance("acquire",1,duplicate?3:4)),Result::Unknown);
            negativeBeforeRead(s,2,1,true,duplicate);
            const auto w=witness(s,{pendingRoot,pendingC},3,true,true,true,duplicate?Result::ConfirmedOriginalRecord:Result::Conflict);
            rejected(w.write,2,1,true,duplicate);return finish(s);
        }catch(const std::exception&e){admission_fs::stop(e.what());}catch(...){admission_fs::stop("B existing unknown failure");}
    }
    static off_t missingB(Parent&p){
        Session s(p,"B-missing");
        try {
            open(s,{"pending",1,1,100});witness(s,{pendingRoot},0,true);
            (void)s.lease.liveCut();denied(recordCommand(s,s.fresh->advance("missing",2,3)),Result::Unknown);
            negativeBeforeRead(s,1,2,false,false);
            const auto w=witness(s,{pendingRoot},0,true,true,false,Result::Unknown);
            rejected(w.write,1,2,false,false);return finish(s);
        }catch(const std::exception&e){admission_fs::stop(e.what());}catch(...){admission_fs::stop("B missing unknown failure");}
    }
    static void phaseB(Parent&p){off_t total=0;charge(total,normalB(p));charge(total,existingB(p,true));charge(total,existingB(p,false));charge(total,missingB(p));}
    static off_t pendingStale(Parent&p){
        Session s(p,"C-pending");
        const QByteArray queued="queued-C";const int expected=1,tick=4;
        try {
            open(s,{"pending",1,1,100});witness(s,{pendingRoot},0,true);
            (void)s.lease.liveCut();checkCommitted(recordCommand(s,s.fresh->advance("acquire",1,3)),2,pendingC);
            witness(s,{pendingRoot,pendingC},3,true,true,true,Result::ConfirmedOriginalRecord);
            (void)s.lease.liveCut();denied(recordCommand(s,s.fresh->advance(queued,expected,tick)),Result::Unknown);
            negativeBeforeRead(s,2,1,false,false);
            const auto w=witness(s,{pendingRoot,pendingC},3,true,true,false,Result::Unknown);
            rejected(w.write,2,1,false,false);return finish(s);
        }catch(const std::exception&e){admission_fs::stop(e.what());}catch(...){admission_fs::stop("C pending unknown failure");}
    }
    static off_t idleStale(Parent&p){
        Session s(p,"C-idle");
        const QByteArray queued="queued-after-R";const int expected=1,tick=3;
        try {
            open(s,{"idle",1,1,100});witness(s,{idleRoot},0,true);
            (void)s.lease.liveCut();checkCommitted(recordCommand(s,s.fresh->revokeSensor("revoke",1)),2,idleR);
            witness(s,{idleRoot,idleR},0,false,true,true,Result::ConfirmedOriginalRecord);
            (void)s.lease.liveCut();denied(recordCommand(s,s.fresh->advance(queued,expected,tick)),Result::Unknown);
            negativeBeforeRead(s,2,1,false,false);
            const auto w=witness(s,{idleRoot,idleR},0,false,true,false,Result::Unknown);
            rejected(w.write,2,1,false,false);return finish(s);
        }catch(const std::exception&e){admission_fs::stop(e.what());}catch(...){admission_fs::stop("C idle unknown failure");}
    }
    static void phaseC(Parent&p){off_t total=0;charge(total,pendingStale(p));charge(total,idleStale(p));}
public:
    // Exactly fixed phase selection, and no user/actor inputs; selecting a
    // phase never authenticates its caller. Outer approved launch/gates only.
    static void fixedPhase(char phase){
        require(phase=='A'||phase=='B'||phase=='C',"unknown fixed phase");
        Parent parent;
        if(phase=='A')phaseA(parent);else if(phase=='B')phaseB(parent);else phaseC(parent);
        parent.finish();std::cout<<"PHASE "<<phase<<" completed fixed observations; retained roots, external review required"<<std::endl;
        require(std::cout.good(),"private phase receipt failed");
    }
};
} // namespace axial_contact
int main(int argc,char**argv){
    // Syntax-only candidate: actual launch requires external verified owner
    // permission and root review. There is deliberately no fake approve flag.
    if(argc!=2||std::strlen(argv[1])!=1||!(argv[1][0]=='A'||argv[1][0]=='B'||argv[1][0]=='C'))return 1;
    try{axial_contact::V1ControlSupervisor::fixedPhase(argv[1][0]);return 0;}
    catch(const std::exception&e){axial_contact::admission_fs::stop(e.what());}
    catch(...){axial_contact::admission_fs::stop("unexpected phase failure");}
}
