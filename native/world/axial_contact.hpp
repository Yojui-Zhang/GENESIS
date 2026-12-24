#pragma once
// Opt-in E0/E1 two-body native authority. No Gravity60 format changes, no actor access to audit rows.
#include "history.hpp"
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QRegularExpression>
#include <fcntl.h>
#include <unistd.h>
#include <limits>
#include <cerrno>
#include <vector>
#include <algorithm>
#include <set>
#include <sys/random.h>

namespace axial_contact {
using sandbox::require;
using sandbox::Query;
using sandbox::hash;
constexpr double eps=1e-10;
inline constexpr int lastTick=120;
inline const QByteArray codec="genesis.axial-contact.si60.v1";
inline const QByteArray actor="private-A", admin="operator", sensor="A.rail-encoder.mm";
inline QByteArray blob(const std::initializer_list<QByteArray>& xs){
    QByteArray out;QDataStream s(&out,QIODevice::WriteOnly); for(const auto&x:xs)s<<x;return out;
}
inline QByteArray num(int n){return QByteArray::number(n);}
inline bool safe(const QByteArray&s){return QRegularExpression(QStringLiteral("^[A-Za-z0-9_.-]{1,64}$")).match(QString::fromLatin1(s)).hasMatch();}
struct Config {
    QByteArray world;
    int massB=1,e2=2,gapMm=105;
    double restitution()const{return e2*.5;}
    void check()const{require(safe(world)&&(massB==1||massB==3)&&(e2==1||e2==2)&&(gapMm==0||gapMm==100||gapMm==105),"unsupported registered sphere manifest");}
    QByteArray bytes()const{
        check();QByteArray b;QDataStream o(&b,QIODevice::WriteOnly);
        o<<codec<<world<<QByteArray("sphere:.5m;author-defined-mass;frictionless-axial;A=1kg")<<qint32(massB)<<qint32(e2)<<qint32(gapMm);return b;
    }
    static Config from(const QByteArray&b){
        QDataStream in(b);QByteArray c,w,material; qint32 m=0,e=0,g=0;in>>c>>w>>material>>m>>e>>g;
        Config v{w,m,e,g};require(in.status()==QDataStream::Ok&&c==codec&&v.bytes()==b,"bad world registration");return v;
    }
};
struct State {
    int tick=0,externalJ=0,contacts=0;
    bool grant=true;
    double a=0,b=1.105,va=0,vb=0,work=0,loss=0,contactTime=-1,contactJ=0;
    QByteArray bytes()const{QByteArray out;QDataStream s(&out,QIODevice::WriteOnly);s<<qint32(tick)<<qint32(externalJ)<<qint32(contacts)<<grant<<a<<b<<va<<vb<<work<<loss<<contactTime<<contactJ;return out;}
};
inline State initial(const Config&c){c.check();State s;s.b=1.+c.gapMm/1000.;return s;}
inline double energy(const State&s,const Config&c){return .5*(s.va*s.va+c.massB*s.vb*s.vb);}
inline double momentum(const State&s,const Config&c){return s.va+c.massB*s.vb;}
inline void check(const State&s,const Config&c){
    for(double x:{s.a,s.b,s.va,s.vb,s.work,s.loss,s.contactTime,s.contactJ})require(std::isfinite(x),"nonfinite physical state");
    require(s.tick>=0&&s.tick<=lastTick&&(s.externalJ==-1||s.externalJ==0||s.externalJ==1)&&s.contacts>=0&&s.contacts<=1,"state domain");
    require(s.b-s.a>=1.-eps&&s.loss>=-eps&&s.work>=-eps,"penetration or negative work/loss");
    require(std::abs(momentum(s,c)-s.externalJ)<=eps&&std::abs(energy(s,c)+s.loss-s.work)<=eps,"momentum/energy closure");
    require((s.contacts==0&&s.contactTime==-1&&s.contactJ==0&&s.loss==0)||(s.contacts==1&&s.contactTime>=0&&s.contactTime<=s.tick/60.+eps&&s.contactJ>0),"unbound contact event");
}
struct Request {
    QByteArray principal,key;char kind='C';int expect=0,value=0;
    QByteArray bytes()const{QByteArray out;QDataStream d(&out,QIODevice::WriteOnly);d<<principal<<key<<QByteArray(1,kind)<<qint32(expect)<<qint32(value);return out;}
    static Request from(const QByteArray&b){QDataStream in(b);Request r;QByteArray k;qint32 p=0,v=0;in>>r.principal>>r.key>>k>>p>>v;require(in.status()==QDataStream::Ok&&k.size()==1,"bad typed request");r.kind=k[0];r.expect=p;r.value=v;require(r.bytes()==b,"noncanonical request");return r;}
    void validate()const{require(safe(key)&&key!="root"&&expect>=1,"bad request id/parent");require(((kind=='J'&&principal==actor)||((kind=='C'||kind=='R')&&principal==admin)),"wrong authority scope");}
};
inline State transition(const Config&c,const State&old,const Request&r){
    check(old,c);r.validate();State s=old;
    if(r.kind=='J'){
        require(old.tick==0&&old.externalJ==0&&(r.value==-1||r.value==1),"unsupported impulse");
        s.externalJ=r.value;s.va+=r.value;s.work+=energy(s,c)-energy(old,c);
    }else if(r.kind=='R'){
        // Explicit trusted R/authorization event; a sensor read never changes this grant or W.
        require(old.grant&&r.value==0,"invalid grant revocation");s.grant=false;
    }else{
        require(r.kind=='C'&&r.value>old.tick&&r.value<=lastTick,"unsupported advance");
        double dt=(r.value-old.tick)/60.,closing=s.va-s.vb,gap=s.b-s.a-1.;
        if(closing>0&&gap<=closing*dt+eps){
            require(s.contacts==0&&gap>=-eps,"second/invalid impact");
            double t=gap/closing;require(t>=-eps&&t<=dt+eps,"impact time outside segment");
            t=std::max(0.,std::min(dt,t));s.a+=s.va*t;s.b+=s.vb*t;
            require(std::abs((s.b-s.a)-1.)<=eps,"unresolved contact gap");
            double before=energy(s,c),j=(1.+c.restitution())*closing/(1.+1./c.massB);
            s.va-=j;s.vb+=j/c.massB;s.contacts=1;s.contactTime=old.tick/60.+t;s.contactJ=j;
            double dissipated=before-energy(s,c);require(dissipated>=-eps,"collision creates energy");s.loss+=dissipated;
            require(std::abs((s.vb-s.va)-c.restitution()*closing)<=eps,"restitution mismatch");dt-=t;
        }
        s.a+=s.va*dt;s.b+=s.vb*dt;s.tick=r.value;
    }
    check(s,c);return s;
}
inline QJsonObject physical(const State&s,const Config&c){return {{"tick",s.tick},{"x_A_m",s.a},{"x_B_m",s.b},{"v_A_m_s",s.va},{"v_B_m_s",s.vb},{"external_J_N_s",s.externalJ},{"external_work_J",s.work},{"momentum_kg_m_s",momentum(s,c)},{"kinetic_J",energy(s,c)},{"loss_J",s.loss},{"contact_count",s.contacts},{"last_contact_s",s.contactTime},{"last_contact_J_B_N_s",s.contactJ},{"sensor_grant",s.grant}};}
inline QByteArray event(const State&p,const State&s,const Request&r){
    // Separate physical and administrative deltas; old J is not a new impact.
    QJsonObject j{{"kind",QString(QChar(r.kind))},{"tick_before",p.tick},{"tick_after",s.tick},
      {"external_J_A_N_s",r.kind=='J'?r.value:0},{"work_change_J",s.work-p.work},
      {"loss_change_J",s.loss-p.loss},{"sensor_revoked",p.grant&&!s.grant}};
    if(s.contacts>p.contacts){j["contact"]=QJsonObject{{"part_A","A/body"},{"part_B","B/body"},{"normal_A_to_B_x",1},{"time_s",s.contactTime},{"J_A_N_s",-s.contactJ},{"J_B_N_s",s.contactJ}};}
    else j["contact"]=QJsonValue::Null;
    return QJsonDocument(j).toJson(QJsonDocument::Compact);
}
struct Row {int id=0,parent=0;State state;QByteArray request,event,digest;};
// The only supported policy. Never infer a world version from request bytes.
class V1Rows {
    Config cfg;
    Row finish(Row row,const QByteArray& prev) const {
        row.digest=hash(blob({cfg.bytes(),num(row.id),num(row.parent),prev,
                              row.state.bytes(),row.request,row.event}));
        return row;
    }
public:
    explicit V1Rows(const Config& expected,const QByteArray& manifest)
        :cfg(Config::from(manifest)) {
        require(cfg.bytes()==expected.bytes(),"world registration changed");
    }
    Row root() const {
        Row row;
        row.id=1;
        row.state=initial(cfg);
        row.request="root";
        row.event="root";
        return finish(row,{});
    }
    Row next(const Row& parent,const Request& request) const {
        require(parent.id>=1 && parent.id<256 && request.expect==parent.id,"unbound request");
        Row row;
        row.id=parent.id+1;
        row.parent=parent.id;
        row.request=request.bytes();
        row.state=transition(cfg,parent.state,request);
        row.event=event(parent.state,row.state,request);
        return finish(row,parent.digest);
    }
    QByteArray keyOf(const Row& row) const { return Request::from(row.request).key; }
    Row replay(const Row* parent,const QByteArray& key,const Row& stored,
               const QByteArray& stateBytes) const {
        Row computed;
        if(parent){
            auto request=Request::from(stored.request);
            require(request.key==key,"unbound request");
            computed=next(*parent,request);
        }else{
            require(key=="root" && stored.request=="root","bad contact root");
            computed=root();
        }
        require(stored.id==computed.id && stored.parent==computed.parent,"broken contact parent");
        require(stored.event==computed.event,"contact receipt drift");
        require(stateBytes==computed.state.bytes() && stored.digest==computed.digest,
                "contact history drift");
        return computed;
    }
};

// SUP01 observation data only; no credential, SQL, key or pointer authority.
namespace admission_detail {
struct Creation {
    bool reserveCalled=false,reserved=false,reservationClosed=false;
    std::optional<int> reserveErr,openRc;
    unsigned opens=0;
    bool readwrite=false,deleteJournal=false,fullSync=false,rootOnly=false;
    bool handoffComplete=false,handoffFailed=false,handoffHadHandle=false,detachedWithoutCall=false;
    std::optional<int> handoffCloseRc;
};
struct Cleanup {
    std::optional<int> rollbackRc; // engaged only for an actual ROLLBACK call
    bool idle=false,noStatements=false,poisoned=false;
};
struct Attempt {
    std::optional<int> beginRc;
    bool entered=false,bound=false,newKey=false,existingKey=false,sameBytes=false;
    int head=0,expected=0;
    bool stale=false,appendReached=false;
    Cleanup cleanup;
};
struct Foreign {bool boundMismatch=false;Cleanup cleanup;};
}

class Db {
    friend class World;
    friend class Tx;
    std::unique_ptr<sqlite3,decltype(&sqlite3_close)> h{nullptr,sqlite3_close};
    mutable bool poisoned=false;
    bool finishConsumed=false;
    sqlite3* admissionOpened=nullptr; // private comparison only; never returned or dereferenced
    // Valid only while the fixed Session's Creation outlives construction and
    // transfer. Cleared by the successfully emplaced Fresh; never external.
    admission_detail::Creation* handoffTrace=nullptr;
    bool sameAdmissionHandle() const noexcept {return admissionOpened && admissionOpened==h.get();}
    bool completeAdmissionHandoff(admission_detail::Creation& trace) noexcept {
        if(handoffTrace!=&trace||!sameAdmissionHandle()||poisoned||finishConsumed)return false;
        handoffTrace=nullptr;trace.handoffComplete=true;return true;
    }
    // Terminal management decision only; never a transaction outcome. A
    // refusal seals without claiming a close; existing destructor cleanup on
    // a never-detached handle is best effort, never a receipt.
    std::optional<int> closeOriginalOnce(bool noManagedCallInFlight) noexcept {
        poison();
        if(finishConsumed)return std::nullopt;
        finishConsumed=true;
        if(!noManagedCallInFlight || !h)return std::nullopt;
        // Detach automatic deletion BEFORE the real call. BUSY leaves a live
        // connection, other errors may leave unknown resources: fail-stop,
        // never reinsert/use/close this pointer or infer directory release.
        admissionOpened=nullptr;
        sqlite3* p=h.release();
        return sqlite3_close(p); // not close_v2 (which can leave a zombie)
    }
    void failedHandoff() noexcept {
        auto* trace=handoffTrace;if(!trace)return;
        handoffTrace=nullptr;trace->handoffFailed=true;trace->handoffHadHandle=bool(h);
        if(!h)return;
        if(finishConsumed){ // unknown residual: no repeat or implicit deleter
            admissionOpened=nullptr;(void)h.release();trace->detachedWithoutCall=true;return;
        }
        trace->handoffCloseRc=closeOriginalOnce(true); // exact same original handle, detach before call
    }
    Db(const QString&path,bool readOnly,admission_detail::Creation* evidence):handoffTrace(evidence){
        sqlite3*p=nullptr;
        const auto encoded=path.toUtf8();
        if(evidence)++evidence->opens;
        const int r=sqlite3_open_v2(encoded.constData(),&p,readOnly?SQLITE_OPEN_READONLY:SQLITE_OPEN_READWRITE,nullptr);
        if(evidence)evidence->openRc=r;
        h.reset(p);
        // SQLite's open contract supplies a closeable non-null handle even on
        // open error; constructor failure will not call ~Db. Never close null.
        if(evidence&&(r!=SQLITE_OK||!p)){failedHandoff();require(false,"contact database open");}
        require(r==SQLITE_OK,"contact database open");
        if(evidence)admissionOpened=p;
        sqlite3_busy_timeout(p,1000);
    }
    // The original cleanup, preserving evaluation order. Record the actual
    // ROLLBACK only when invoked; never label the default OK no-op a rollback.
    int rollbackNoThrow(admission_detail::Cleanup* evidence) const noexcept {
        if(evidence)*evidence={};
        sqlite3* p=h.get();
        if(!p){poison();if(evidence)evidence->poisoned=true;return SQLITE_MISUSE;}
        int rc=SQLITE_OK;
        if(!sqlite3_get_autocommit(p)){
            rc=sqlite3_exec(p,"ROLLBACK",nullptr,nullptr,nullptr);
            if(evidence)evidence->rollbackRc=rc;
        }
        bool idle=false,noStatements=false;
        if(rc!=SQLITE_OK)poison();
        else if(!(idle=sqlite3_get_autocommit(p)!=0))poison();
        else if(!(noStatements=sqlite3_next_stmt(p,nullptr)==nullptr))poison();
        if(evidence){evidence->idle=idle;evidence->noStatements=noStatements;evidence->poisoned=poisoned;}
        return rc;
    }
public:
    explicit Db(const QString&path,bool readOnly):Db(path,readOnly,nullptr){}
    // Retain prior move availability for legacy (null trace); the admitted
    // manager never moves Db itself, only transfers unique World ownership.
    Db(Db&&)=default;Db& operator=(Db&&)=default;
    Db(const Db&)=delete;Db& operator=(const Db&)=delete;
    ~Db(){if(h && handoffTrace)failedHandoff();} // legacy/null trace uses original deleter
    sqlite3*get()const{require(!poisoned,"contact connection sealed");return h.get();}
    void sql(const char*s){require(sqlite3_exec(get(),s,nullptr,nullptr,nullptr)==SQLITE_OK,"contact transaction failed");}
    void poison() const noexcept {poisoned=true;}
    // Cleanup only, on the original connection; never an outcome/receipt.
    // A raw handle is needed here because transaction cleanup must still work
    // when the connection has already been poisoned. No throw in cleanup.
    int rollbackNoThrow() const noexcept {return rollbackNoThrow(nullptr);}
};
class Tx {
    friend class World;
    Db&d;bool committed=false;
    admission_detail::Attempt* evidence=nullptr;
    explicit Tx(Db&db,admission_detail::Attempt* trace):d(db),evidence(trace){
        sqlite3* p=d.get();
        if(!sqlite3_get_autocommit(p) || sqlite3_next_stmt(p,nullptr)){
            d.poison();require(false,"contact write entry not idle");
        }
        // Constructor failure will not invoke ~Tx; handle possible BEGIN
        // side effects explicitly. Never retry automatically.
        const int rc=sqlite3_exec(p,"BEGIN IMMEDIATE",nullptr,nullptr,nullptr);
        if(evidence)evidence->beginRc=rc;
        if(rc!=SQLITE_OK || sqlite3_get_autocommit(p)){
            d.poison();(void)d.rollbackNoThrow(evidence?&evidence->cleanup:nullptr);require(false,"contact write begin failed");
        }
        if(evidence)evidence->entered=true;
    }
public:
    Tx(const Tx&)=delete;
    Tx& operator=(const Tx&)=delete;
    Tx(Tx&&)=delete;
    Tx& operator=(Tx&&)=delete;
    explicit Tx(Db&db):Tx(db,nullptr){}
    void commit(){
        sqlite3* p=d.get();
        const int rc=sqlite3_exec(p,"COMMIT",nullptr,nullptr,nullptr);
        if(rc!=SQLITE_OK){d.poison();require(false,"contact write commit unconfirmed");}
        committed=true; // SQLITE_OK: never claim rollback after later errors.
        if(!sqlite3_get_autocommit(p)){d.poison();require(false,"contact write state unconfirmed");}
    }
    ~Tx(){if(!committed)(void)d.rollbackNoThrow(evidence?&evidence->cleanup:nullptr);}
};
// An isolated research TU defines the fixed supervisor. External approved
// launch is still required. Friendship is a trusted-code boundary, not ACL.
class V1ControlSupervisor;
class World {
    Db db;Config cfg;bool ro;
    void append(const Row&row,const QByteArray&key){Query q(db.get(),"INSERT INTO contact_events VALUES(?,?,?,?,?,?,?)");q.bind(1,row.id);q.bind(2,row.parent);q.bind(3,key);q.bind(4,row.request);q.bind(5,row.state.bytes());q.bind(6,row.event);q.bind(7,row.digest);q.row();}
    explicit World(const QString&path,bool readOnly,Config*newcfg,bool management=false,admission_detail::Creation* evidence=nullptr):db(path,readOnly,evidence),ro(readOnly){
        if(newcfg){require(!readOnly,"create readonly");cfg=*newcfg;cfg.check();
            if(management){require(sqlite3_db_readonly(db.get(),"main")==0,"management root not writable");if(evidence)evidence->readwrite=true;}
            db.sql("PRAGMA synchronous=FULL; PRAGMA journal_mode=DELETE");
            // The management profile verifies effective modes BEFORE writing
            // the root. These statements are scoped/finalized before BEGIN.
            if(management){
                {Query q(db.get(),"PRAGMA journal_mode");require(q.row()&&q.blob(0)=="delete","management journal mode");if(evidence)evidence->deleteJournal=true;}
                {Query q(db.get(),"PRAGMA synchronous");require(q.row()&&q.number(0)==2,"management sync mode");if(evidence)evidence->fullSync=true;}
            }
            Tx t(db);
            db.sql("CREATE TABLE contact_contract(id INTEGER PRIMARY KEY CHECK(id=1), manifest BLOB NOT NULL);"
             "CREATE TABLE contact_events(id INTEGER PRIMARY KEY,parent INTEGER NOT NULL,request_id BLOB UNIQUE NOT NULL,request BLOB NOT NULL,state BLOB NOT NULL,event BLOB NOT NULL,digest BLOB NOT NULL);"
             "CREATE TRIGGER contact_no_update BEFORE UPDATE ON contact_events BEGIN SELECT RAISE(ABORT,'immutable contact history'); END;"
             "CREATE TRIGGER contact_no_delete BEFORE DELETE ON contact_events BEGIN SELECT RAISE(ABORT,'immutable contact history'); END;"
             "CREATE TRIGGER contact_no_override BEFORE UPDATE ON contact_contract BEGIN SELECT RAISE(ABORT,'immutable registry'); END;"
             "CREATE TRIGGER contact_no_remove BEFORE DELETE ON contact_contract BEGIN SELECT RAISE(ABORT,'immutable registry'); END;"
             // Empty compatibility trap: Gravity60 must never become a parallel writer on this new W.
             "CREATE TABLE history(id INTEGER PRIMARY KEY,parent INTEGER,branch INTEGER,state BLOB,request BLOB UNIQUE,payload BLOB,digest BLOB);"
             "CREATE TRIGGER reject_legacy_writer BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'contact codec only'); END;");
            Query m(db.get(),"INSERT INTO contact_contract VALUES(1,?)");m.bind(1,cfg.bytes());m.row();auto root=V1Rows(cfg,cfg.bytes()).root();append(root,"root");t.commit();
        }else{{Query q(db.get(),"SELECT manifest FROM contact_contract WHERE id=1");require(q.row(),"not a contact authority");cfg=Config::from(q.blob(0));}verify();if(!ro)db.sql("PRAGMA synchronous=FULL");}
    }
    // The same creation path serves the legacy creator and the strictly new
    // management factory. Caller must own a fresh stable private directory for
    // the entire lifetime. O_EXCL does not bind SQLite to an inode.
    static std::unique_ptr<World> createOwned(const QString&path,Config cfg,QByteArray* root,admission_detail::Creation* evidence=nullptr){
        cfg.check();
        const auto encoded=path.toUtf8();
        if(evidence)evidence->reserveCalled=true;
        int fd=::open(encoded.constData(),O_CREAT|O_EXCL|O_RDWR|O_NOFOLLOW,0600);
        if(evidence){if(fd<0)evidence->reserveErr=errno;else evidence->reserved=true;}
        require(fd>=0,"new unique contact DB required");
        require(::close(fd)==0,"reservation close failed");
        if(evidence)evidence->reservationClosed=true;
        std::unique_ptr<World> w(new World(path,false,&cfg,root!=nullptr,evidence));
        const auto rows=w->verify();
        if(root){require(rows.size()==1,"management root must be newly created");if(evidence)evidence->rootOnly=true;*root=rows.front().digest;}
        return w;
    }
public:
    World(const QString&path,bool readOnly):World(path,readOnly,nullptr){}
    class ManagementPermit {
        friend class World;
        friend class V1ControlSupervisor;
        QString path;
        QByteArray manifest;
        bool query=false,live=true,admission=false;
        admission_detail::Creation* evidence=nullptr; // fixed research caller only
        // Only a separately authorized trusted launch may use this scope.
        ManagementPermit(QString p,const Config& cfg,bool read,bool census=false,admission_detail::Creation* trace=nullptr)
            :path(std::move(p)),manifest(cfg.bytes()),query(read),admission(census),evidence(trace){}
    public:
        ManagementPermit(ManagementPermit&& other) noexcept
            :path(std::move(other.path)),manifest(std::move(other.manifest)),query(other.query),live(other.live),admission(other.admission),evidence(other.evidence){other.live=false;}
        ManagementPermit(const ManagementPermit&)=delete;
        ManagementPermit& operator=(const ManagementPermit&)=delete;
        ManagementPermit& operator=(ManagementPermit&&)=delete;
    };
    class Fresh {
        friend class World;
        friend class V1ControlSupervisor; // fixed test TU; not a private-code security boundary
        std::unique_ptr<World> owned;
        QByteArray rootDigest,creation,pin,original;
        bool writeReady=true,queryAllowed=false,inFlight=false,censusAllowed=false;
        admission_detail::Attempt attempt;
        // Called only by fixed supervisor after actual emplace, not a new grant.
        bool completeAdmissionHandoff(admission_detail::Creation& trace) noexcept {
            return owned&&queryAllowed&&censusAllowed&&!pin.isEmpty()&&owned->db.completeAdmissionHandoff(trace);
        }
        static QByteArray binding(const World& w,const QByteArray& root,const QByteArray& nonce){
            return hash(blob({"genesis.i1.instance.v1",w.cfg.world,root,nonce}));
        }
        Fresh(std::unique_ptr<World> w,QByteArray root,bool read,bool census=false)
            :owned(std::move(w)),rootDigest(std::move(root)),creation(16,'\0'),queryAllowed(read),censusAllowed(census){
            require(::getrandom(creation.data(),16,GRND_NONBLOCK)==16,"creation entropy unavailable");
            pin=binding(*owned,rootDigest,creation);
        }
        void checkBound(const World& w,const std::vector<Row>& rows,admission_detail::Foreign* foreign=nullptr)const{
            const bool bound=owned.get()==&w && creation.size()==16 && !pin.isEmpty() &&
                    !rows.empty() && rows.front().digest==rootDigest && pin==binding(w,rows.front().digest,creation);
            if(foreign&&!bound)foreign->boundMismatch=true;
            require(bound,"management instance unavailable");
            // Fresh is only a C/R management profile, not a legacy J writer.
            for(const auto& row:rows)if(row.id>1){
                const auto r=Request::from(row.request);
                require(r.principal==admin && (r.kind=='C'||r.kind=='R'),"foreign management history");
            }
        }
        void checkWrite(const World& w,const std::vector<Row>& rows,const Request& r)const{
            checkBound(w,rows);
            if(censusAllowed)require(w.db.sameAdmissionHandle(),"admission original connection unavailable");
            require(inFlight && !writeReady && original==r.bytes() && r.principal==admin &&
                    (r.kind=='C'||(r.kind=='R'&&r.value==0)),"unbound management command");
        }
        void checkRead(const World& w,const std::vector<Row>& rows,bool admission=false,admission_detail::Foreign* foreign=nullptr)const{
            checkBound(w,rows,foreign);
            require(queryAllowed && !inFlight && (admission?censusAllowed:!original.isEmpty()),"management query unavailable");
            if(admission)require(w.db.sameAdmissionHandle(),"admission original connection unavailable");
            if(!original.isEmpty()){
                const auto r=Request::from(original);
                require(r.principal==admin && (r.kind=='C'||(r.kind=='R'&&r.value==0)),"foreign management query");
            }
        }
    public:
        enum class Finding {CommittedNewRow,ConfirmedOriginalRecord,Denied,Conflict,Unknown};
        struct Receipt {Finding finding;int id=0,parent=0;QByteArray digest{};};
        enum class CloseFinding {OriginalHandleClosed,OriginalHandleStillOpen,CloseUnknown,NotAttempted};
        struct CloseReceipt {CloseFinding finding;std::optional<int> sqliteCode;};
        Fresh(Fresh&&)=default;
        Fresh(const Fresh&)=delete;
        Fresh& operator=(Fresh&&)=delete;
        Fresh& operator=(const Fresh&)=delete;
        Receipt advance(const QByteArray& key,int expected,int tick){return command(key,'C',expected,tick);}
        Receipt revokeSensor(const QByteArray& key,int expected){return command(key,'R',expected,0);}
        void disableManagementRead() noexcept {queryAllowed=false;censusAllowed=false;}
        // Explicit loss of trusted continuity invalidates both permissions.
        // No reopen, unpoison, or recovery by reconstructing a pin.
        // Revocation is not operation exit; only command's actual exit clears inFlight.
        void seal(){writeReady=false;queryAllowed=false;censusAllowed=false;creation.clear();pin.clear();original.clear();}
        // A separately authorized single, serialized supervisor may terminate
        // the original handle. This neither authorizes nor accounts for C/R.
        // Preserve its own original operation evidence before this final close.
        CloseReceipt finishOriginal(){
            if(!owned)return {CloseFinding::NotAttempted,std::nullopt};
            const bool noManagedCallInFlight=!inFlight;
            seal();
            const auto rc=owned->db.closeOriginalOnce(noManagedCallInFlight);
            if(!rc)return {CloseFinding::NotAttempted,std::nullopt};
            if(*rc==SQLITE_BUSY)return {CloseFinding::OriginalHandleStillOpen,rc};
            if(*rc!=SQLITE_OK)return {CloseFinding::CloseUnknown,rc};
            owned.reset(); // original handle already destroyed; no second close
            return {CloseFinding::OriginalHandleClosed,rc};
        }
        // Trusted supervisor only. No caller-chosen key or bytes. An as-of
        // result of one fully verified read view, not a new action permission.
        Receipt inquireOriginal(){
            if(!owned || pin.isEmpty())return {Finding::Unknown};
            if(!queryAllowed)return {Finding::Denied};
            if(inFlight || original.isEmpty())return {Finding::Unknown};
            try {
                const auto rows=owned->verifyBound(this);
                return originalLookup(rows).first;
            } catch(...) {writeReady=false;disableManagementRead();return {Finding::Unknown};}
        }
    private:
        // Internal match on the exact sealed original; no supplied key.
        std::pair<Receipt,bool> originalLookup(const std::vector<Row>& rows)const{
            if(original.isEmpty())return {{Finding::Unknown},false};
            const auto wanted=Request::from(original);
            for(const auto& row:rows)if(row.id>1 && Request::from(row.request).key==wanted.key){
                if(row.request!=original)return {{Finding::Conflict},true};
                return {{Finding::ConfirmedOriginalRecord,row.id,row.parent,row.digest},true};
            }
            return {{Finding::Unknown},false}; // absence is not itself a transaction receipt
        }
        enum class AdmissionFinding {Verified,ForeignBindingRejected,Denied,Unknown};
        struct AdmissionWitness {
            AdmissionFinding finding=AdmissionFinding::Unknown;
            bool prefix=false,hadOriginal=false,originalKeyPresent=false,pinsDistinct=false;
            int rows=0,head=0,parent=0,tick=0;bool grant=false;
            QByteArray rootDigest,headDigest;
            Receipt originalRecord{Finding::Unknown};
            admission_detail::Attempt write;
        };
        // Fixed supervisor only: no public getter/key/pin. Supplied scope is
        // another actual Fresh, not a string or a credential. All evidence is
        // data from one checked view. Never publish rejected-view rows.
        AdmissionWitness admissionWitness(const Fresh& scope,std::initializer_list<const char*> prefix){
            if(!owned||pin.isEmpty()||!scope.owned||scope.pin.isEmpty())return {};
            if(!queryAllowed||!censusAllowed||inFlight||!scope.queryAllowed||!scope.censusAllowed||scope.inFlight){
                AdmissionWitness w;w.finding=AdmissionFinding::Denied;return w;
            }
            const bool foreign=&scope!=this;
            const bool pinsDistinct=foreign&&pin!=scope.pin;
            admission_detail::Foreign rejection;
            try {
                const auto rows=owned->verifyBound(&scope,true,foreign?&rejection:nullptr);
                if(foreign){seal();owned->db.poison();return {};}
                AdmissionWitness w;w.finding=AdmissionFinding::Verified;
                w.prefix=rows.size()==prefix.size();
                auto it=prefix.begin();for(const auto& row:rows){if(it==prefix.end()||row.digest!=*it){w.prefix=false;break;}++it;}
                w.rows=int(rows.size());w.head=rows.back().id;w.parent=rows.back().parent;
                w.tick=rows.back().state.tick;w.grant=rows.back().state.grant;
                w.rootDigest=rows.front().digest;w.headDigest=rows.back().digest;
                w.hadOriginal=!original.isEmpty();const auto [receipt,present]=originalLookup(rows);
                w.originalRecord=receipt;w.originalKeyPresent=present;w.write=attempt;
                return w;
            }catch(...){
                seal();
                const auto& c=rejection.cleanup;
                if(foreign&&pinsDistinct&&rejection.boundMismatch&&c.rollbackRc==SQLITE_OK&&c.idle&&c.noStatements&&c.poisoned){
                    AdmissionWitness w;w.finding=AdmissionFinding::ForeignBindingRejected;w.pinsDistinct=true;return w;
                }
                return {};
            }
        }
        Receipt command(const QByteArray& key,char kind,int expected,int value){
            if(!owned || pin.isEmpty())return {Finding::Unknown};
            if(!writeReady || inFlight)return {Finding::Denied};
            writeReady=false; // consume before any attempted operation
            inFlight=true;
            if(censusAllowed)attempt={};
            try {
                original.clear();
                const Request r{admin,key,kind,expected,value};
                if(!safe(key)||key=="root"||expected<1||expected>=256||
                   !((kind=='C'&&value>0&&value<=lastTick)||(kind=='R'&&value==0))){
                    inFlight=false;return {Finding::Denied};
                }
                r.validate();original=r.bytes();
                const auto row=owned->submitImpl(r,false,this);
                const Receipt receipt{Finding::CommittedNewRow,row.id,row.parent,row.digest};
                inFlight=false;writeReady=!pin.isEmpty(); // a seal must not restore write permission
                return receipt;
            } catch(...) {
                inFlight=false;writeReady=false;
                // No claim about commit/rollback from an exception. Only a
                // trusted original-key read, if still permitted and safe.
                return {Finding::Unknown};
            }
        }
    };
    static Fresh createFresh(const QString&path,Config cfg,std::optional<ManagementPermit> permit=std::nullopt){
        // Fixed test caller must have separately approved external launch.
        // This permit check does not authenticate same-process code.
        require(permit && permit->live,"trusted new-root management permit required");
        require(permit->path==path && permit->manifest==cfg.bytes() && QDir::isAbsolutePath(path) &&
                QDir::cleanPath(path)==path && !path.contains(QChar('\0')),"management creation scope mismatch");
        const bool read=permit->query,census=permit->admission;
        auto* evidence=permit->evidence;
        require(!census || (read && evidence),"admission census requires management read scope and trace");
        permit->live=false;
        QByteArray root;
        auto world=createOwned(path,cfg,&root,evidence);
        return Fresh(std::move(world),std::move(root),read,census);
    }
    // Legacy entry retained; never used by the new management profile.
    static void create(const QString&path,Config cfg){auto created=createOwned(path,cfg,nullptr);}
    const Config&config()const{return cfg;}
private:
    V1Rows policy()const{
        Query q(db.get(),"SELECT id,manifest,typeof(id),typeof(manifest) FROM contact_contract");
        require(q.row()&&q.blob(2)=="integer"&&q.blob(3)=="blob"&&q.number(0)==1,"not a contact authority");
        V1Rows version(cfg,q.blob(1));
        require(!q.row(),"multiple contact manifests");return version;
    }
    std::vector<Row> verifiedRows(const V1Rows& version)const{
        Query meta(db.get(),"SELECT count(*) FROM history");require(meta.row()&&meta.number(0)==0,"parallel legacy writer");
        Query fence(db.get(),"SELECT sql,typeof(sql) FROM sqlite_master WHERE name='reject_legacy_writer'");require(fence.row()&&fence.blob(1)=="text"&&fence.blob(0)=="CREATE TRIGGER reject_legacy_writer BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT,'contact codec only'); END","legacy fence missing");
        Query q(db.get(),"SELECT id,parent,request_id,request,state,event,digest,typeof(id),typeof(parent),typeof(request_id),typeof(request),typeof(state),typeof(event),typeof(digest) FROM contact_events ORDER BY id");
        std::vector<Row> rows;std::set<QByteArray> keys;
        while(q.row()){
            require(rows.size()<256,"contact event resource cap");
            require(q.blob(7)=="integer"&&q.blob(8)=="integer","noninteger contact revision");
            for(int i=9;i<=13;++i)require(q.blob(i)=="blob","nonblob contact column");
            const qint64 id=q.number(0),parent=q.number(1);
            require(id>=1&&id<=256&&parent>=0&&parent<id,"contact revision range");
            Row r;r.id=int(id);r.parent=int(parent);QByteArray key=q.blob(2);r.request=q.blob(3);r.event=q.blob(5);r.digest=q.blob(6);
            require(keys.insert(key).second,"duplicate canonical contact key");
            rows.push_back(version.replay(rows.empty()?nullptr:&rows.back(),key,r,q.blob(4)));
        }
        require(!rows.empty(),"missing contact root");return rows;
    }
    // One bounded read view on the original, idle, supervisor-owned connection.
    // No reentry, concurrent thread use, caller callback or IPC under this view.
    // The caller must establish read permission/instance binding separately;
    // this is a logical view, not an authority token or permission to disclose.
    std::vector<Row> verifyBound(const Fresh* owner,bool admission=false,admission_detail::Foreign* foreign=nullptr)const{
        sqlite3* p=db.get();
        if(!sqlite3_get_autocommit(p) || sqlite3_next_stmt(p,nullptr)){
            db.poison();require(false,"contact read entry not idle");
        }
        const int rc=sqlite3_exec(p,"BEGIN DEFERRED",nullptr,nullptr,nullptr);
        if(rc!=SQLITE_OK || sqlite3_get_autocommit(p)){
            db.poison();(void)db.rollbackNoThrow();require(false,"contact read begin failed");
        }
        try {
            auto rows=verifiedRows(policy()); // Original manifest and chain, same snapshot.
            if(owner)owner->checkRead(*this,rows,admission,foreign);
            require(!sqlite3_get_autocommit(p) && !sqlite3_next_stmt(p,nullptr),"contact read boundary lost");
            const int done=sqlite3_exec(p,"COMMIT",nullptr,nullptr,nullptr);
            require(done==SQLITE_OK && sqlite3_get_autocommit(p),"contact read finish failed");
            return rows; // No partial results on any failed boundary.
        } catch(...) {
            db.poison();(void)db.rollbackNoThrow(foreign?&foreign->cleanup:nullptr);throw;
        }
    }
    Row submitImpl(const Request&r,bool inject,Fresh* owner){require(!ro,"readonly contact authority");r.validate();
        auto* evidence=owner&&owner->censusAllowed?&owner->attempt:nullptr;
        Tx t(db,evidence);
        auto view=[&](){
            try {
                auto version=policy();auto rows=verifiedRows(version);
                if(owner)owner->checkWrite(*this,rows,r);
                if(evidence)evidence->bound=true;
                return std::make_pair(std::move(version),std::move(rows));
            } catch(...) {
                // Observed loss of integrity/owner continuity is permanent;
                // even a clean rollback cannot restore permission to query.
                // Stale or historical keys and append faults are below, distinct.
                if(owner)db.poison();
                throw;
            }
        }();
        auto& version=view.first;auto& rows=view.second;auto& head=rows.back();
        if(evidence){evidence->head=head.id;evidence->expected=r.expect;}
        for(const auto&row:rows)if(row.id>1&&version.keyOf(row)==r.key){
            if(evidence){evidence->sameBytes=row.request==r.bytes();evidence->existingKey=true;}
            require(!owner,"management key already recorded; read original only");require(row.request==r.bytes(),"duplicate conflict");t.commit();return row;
        }
        if(evidence){evidence->newKey=true;evidence->stale=r.expect!=head.id;}
        require(r.expect==head.id&&rows.size()<256,"stale contact head or event budget");auto next=version.next(head,r);
        if(evidence)evidence->appendReached=true;
        append(next,r.key);
        if(inject)throw std::runtime_error("injected before contact commit");
        t.commit();return next;
    }
public:
    std::vector<Row> verify()const{return verifyBound(nullptr);}
    Row submit(const Request&r,bool inject=false){return submitImpl(r,inject,nullptr);}
    QByteArray observe(const QByteArray&principal,int current,int source)const{
        // Pure read: return only scoped encoder sample packet. No contact receipt, true velocity, flags, world identifiers or learning.
        if(principal!=actor)return QByteArray(1,char(3));
        auto rows=verify();auto&head=rows.back();
        if(current!=head.id||source<1||source>current||!head.state.grant)return QByteArray(1,char(3));
        const auto&sample=rows.at(size_t(source-1)).state;
        if(!sample.grant||sample.tick+1>head.state.tick||std::abs(sample.a)>2.)return QByteArray(1,char(2));
        auto mm=std::lround(sample.a*1000.);require(mm>=-2000&&mm<=2000,"invalid encoder range");QByteArray out(1,char(1));QByteArray value;QDataStream s(&value,QIODevice::WriteOnly);s<<qint16(mm)<<quint16(sample.tick)<<quint16(sample.tick+1);return out+value;
    }
    QJsonObject audit()const{
        auto rows=verify();QJsonArray list;for(const auto&r:rows){QJsonObject j{{"revision",r.id},{"parent",r.parent},{"digest",QString::fromLatin1(r.digest)},{"state",physical(r.state,cfg)}};if(r.id>1){auto req=Request::from(r.request);j["request_id"]=QString::fromLatin1(req.key);j["event"]=QJsonDocument::fromJson(r.event).object();}else j["event"]="root";list.append(j);}
        return {{"codec",QString::fromLatin1(codec)},{"world",QString::fromLatin1(cfg.world)},{"mass_A_kg",1},{"mass_B_kg",cfg.massB},{"restitution",cfg.restitution()},{"radius_m",.5},{"rows",list}};
    }
};
} // namespace axial_contact
