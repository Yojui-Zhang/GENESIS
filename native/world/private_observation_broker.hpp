#pragma once
// Trusted child-R&D supervisor. Queue only current committed samples; never uses World::observe.
#include "axial_contact.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <QElapsedTimer>
#include <QSaveFile>
#include <set>
#include <optional>

namespace private_delivery {
using namespace axial_contact;
inline QString str(const QByteArray&b){return QString::fromLatin1(b);}
inline QByteArray fileSHA(const QString&path){QFile f(path);require(f.open(QIODevice::ReadOnly)&&f.size()<=1<<20,"world witness cap/read");return hash(f.readAll());}
class Recorder {
    QString path;QJsonArray records;QElapsedTimer clock;
public:
    explicit Recorder(QString p):path(std::move(p)){require(!QFileInfo::exists(path),"new audit log required");clock.start();}
    void add(QJsonObject rec){rec["seq"]=records.size()+1;rec["monotonic_ns"]=double(clock.nsecsElapsed());rec["supervisor_pid"]=int(getpid());records.append(rec);QSaveFile f(path);require(f.open(QIODevice::WriteOnly),"record open");auto bytes=QJsonDocument(records).toJson(QJsonDocument::Compact);require(bytes.size()<=1<<20&&f.write(bytes)==bytes.size()&&f.commit(),"record budget/commit");}
};
struct Ticket {
    QByteArray world,root,session,actorId,body,sourceDigest;int branch=1,grant=1,source=0;
    QJsonObject json()const{return {{"world",str(world)},{"root",str(root)},{"session",str(session)},{"actor",str(actorId)},{"body",str(body)},{"source_digest",str(sourceDigest)},{"branch",branch},{"grant",grant},{"source",source}};}
    static Ticket from(const QJsonObject&j){return {j["world"].toString().toLatin1(),j["root"].toString().toLatin1(),j["session"].toString().toLatin1(),j["actor"].toString().toLatin1(),j["body"].toString().toLatin1(),j["source_digest"].toString().toLatin1(),j["branch"].toInt(),j["grant"].toInt(),j["source"].toInt()};}
};
class Probe {
    QProcess p;Recorder&r;QString session;int pid_=0;QByteArray arriving,leaving;bool closed=false;
    void send(const QByteArray&raw){require(p.state()==QProcess::Running&&p.write(raw)==raw.size()&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"probe wire write");arriving+=raw;}
    QByteArray receive(int n){QByteArray out;while(out.size()<n){if(!p.bytesAvailable())require(p.waitForReadyRead(3000),"probe wire read");out+=p.read(n-out.size());}leaving+=out;return out;}
public:
    Probe(const QString&exe,Recorder&rec,const QByteArray&sid):r(rec),session(str(sid)){
        QProcessEnvironment env;env.insert("LC_ALL","C");p.setProcessEnvironment(env);p.setWorkingDirectory("/");require(!QFileInfo(exe).canonicalFilePath().isEmpty(),"probe executable");p.setProgram(QFileInfo(exe).canonicalFilePath());p.setArguments({});p.start();require(p.waitForStarted(3000),"probe startup");pid_=int(p.processId());require(pid_>0&&pid_!=getpid(),"real probe PID required");
        auto ready=receive(1);r.add({{"kind","probe_boot"},{"session",session},{"probe_pid",pid_},{"argv_extra",0},{"cwd","/"},{"input_hex",""},{"output_hex",str(ready.toHex())}});require(ready=="R","probe ready mismatch");
    }
    int pid()const{return pid_;}
    QByteArray intent(){send("I");auto out=receive(3);r.add({{"kind","probe_intent"},{"session",session},{"probe_pid",pid_},{"input_hex","49"},{"output_hex",str(out.toHex())}});require(out==QByteArray("J\0\1",3),"fixed probe intent mismatch");return out;}
    QByteArray deliver(const QByteArray&frame){send(frame);auto echo=receive(frame.size());r.add({{"kind","probe_delivery"},{"session",session},{"probe_pid",pid_},{"input_hex",str(frame.toHex())},{"output_hex",str(echo.toHex())}});require(echo==frame,"probe ACK mismatch");return echo;}
    void close(){require(!closed,"probe already closed");p.closeWriteChannel();require((p.state()==QProcess::NotRunning||p.waitForFinished(3000))&&p.exitStatus()==QProcess::NormalExit&&p.exitCode()==0&&p.readAllStandardOutput().isEmpty()&&p.readAllStandardError().isEmpty(),"probe close/extra wire");closed=true;r.add({{"kind","probe_close"},{"session",session},{"probe_pid",pid_},{"input_hex",str(arriving.toHex())},{"output_hex",str(leaving.toHex())},{"input_bytes",arriving.size()},{"output_bytes",leaving.size()},{"exit",0}});}
    ~Probe(){if(p.state()!=QProcess::NotRunning){p.kill();p.waitForFinished();}}
};
struct Sample {Ticket source;QByteArray packet;int acquired=0,ready=0;};
class Broker {
    QString path;World w;Recorder&r;QByteArray session,root,committedSHA;Row current;int grant=1;
    std::set<int> eligible;std::optional<Sample>pending,inFlight;Probe probe;bool closed=false;
    Ticket stable()const{return {w.config().world,root,session,actor,"A/body",{},1,grant,0};}
    bool scope(const Ticket&t)const{auto s=stable();return t.world==s.world&&t.root==s.root&&t.session==s.session&&t.actorId==s.actorId&&t.body==s.body&&t.branch==s.branch&&t.grant==s.grant;}
    QJsonObject context()const{return {{"world",str(w.config().world)},{"session",str(session)},{"head",current.id},{"tick",current.state.tick},{"world_sha",str(committedSHA)},{"probe_pid",probe.pid()}};}
    QByteArray witness()const{auto d=fileSHA(path);require(d==committedSHA,"external world mutation");return d;}
    void log(QJsonObject j,const char*kind,const char*status){auto c=context();for(auto it=j.begin();it!=j.end();++it)c[it.key()]=it.value();c["kind"]=kind;c["status"]=status;c["pending"]=bool(pending);c["inflight"]=bool(inFlight);r.add(c);}
    static QByteArray encoder(const Row&row){
        require(row.state.grant&&std::abs(row.state.a)<=2.,"unavailable own encoder");int t=row.state.tick;auto n=std::lround(row.state.a*1000.);require(n>=-2000&&n<=2000&&t<lastTick,"encoder range/ready");QByteArray body;QDataStream out(&body,QIODevice::WriteOnly);out<<qint16(n)<<quint16(t)<<quint16(t+1);return QByteArray(1,char(1))+body;
    }
public:
    Broker(QString db,QByteArray sid,std::set<int> ticks,const QString&exe,Recorder&record):path(std::move(db)),w(path,false),r(record),session(std::move(sid)),eligible(std::move(ticks)),probe(exe,r,session){
        require(safe(session)&&!eligible.empty()&&eligible.size()<=4,"unsupported session schedule");auto rows=w.verify();root=rows.front().digest;current=rows.back();grant=current.state.grant?1:2;committedSHA=fileSHA(path);log({{"scope",stable().json()}},"broker_boot","READY");
    }
    Ticket ticket()const{return pending?pending->source:stable();}
    int revision()const{return current.id;}
    int tick()const{return current.state.tick;}
    QByteArray requestIntent(){witness();auto x=probe.intent();witness();return x;}
    std::string apply(const Request&request,bool inject=false){
        require(!closed,"closed broker");auto before=witness();auto prior=current;Row row;
        try{row=w.submit(request,inject);}catch(const std::exception&e){
            log({{"request",str(request.key)},{"reason",e.what()},{"before_sha",str(before)},{"after_sha",str(fileSHA(path))}},"commit",inject?"ROLLBACK_NO_CAPTURE":"ERROR");
            require(inject&&std::string(e.what())=="injected before contact commit"&&witness()==before,"unexpected commit error");return "ROLLBACK_NO_CAPTURE";
        }
        if(row.id<=prior.id){require(witness()==before,"historical replay changed world");log({{"request",str(request.key)},{"returned_revision",row.id}},"commit","HISTORICAL");return "HISTORICAL";}
        auto post=w.verify().back();require(row.id==prior.id+1&&row.parent==prior.id&&post.id==row.id&&post.digest==row.digest,"not a newly committed head");
        current=row;committedSHA=fileSHA(path);log({{"request",str(request.key)},{"source_digest",str(row.digest)},{"event_kind",QString(QChar(request.kind))},{"before_sha",str(before)}},"commit","SUCCESS");
        if(prior.state.grant&&!row.state.grant){require(request.kind=='R'&&grant==1&&pending&&!inFlight,"revocation control invariant");grant=2;auto old=pending->source;pending.reset();log({{"source",old.json()}},"capture","REVOKE_LOST");witness();return "REVOKE_LOST";}
        int miss=0;for(int e:eligible)if(prior.state.tick<e&&e<row.state.tick)++miss;
        require(miss<=1,"unexpected skipped capture count");
        if(request.kind=='C'&&eligible.count(row.state.tick)&&row.state.grant){
            require(!miss&&!inFlight,"unexpected capture condition");auto t=stable();t.source=row.id;t.sourceDigest=row.digest;auto packet=encoder(row);int acquire=row.state.tick;
            if(pending){log({{"source",t.json()},{"acquired",acquire},{"ready",acquire+1},{"packet_sha",str(hash(packet))}},"capture","DROP_FULL");witness();return "DROP_FULL";}
            pending=Sample{t,packet,acquire,acquire+1};log({{"source",t.json()},{"acquired",acquire},{"ready",acquire+1},{"packet_hex",str(packet.toHex())}},"capture","CAPTURE");witness();return "CAPTURE";
        }
        if(miss){log({{"from",prior.state.tick},{"to",row.state.tick},{"missed_count",miss}},"capture","MISS_TICK");witness();return "MISS_TICK";}
        log({},"capture","NONE");witness();return "NONE";
    }
    std::string poll(const Ticket&t,bool wake=true){
        require(!closed&&!inFlight,"unavailable broker");auto before=witness();
        auto ret=[&](const char*status){require(witness()==before,"poll wrote world");log({{"presented",t.json()},{"wake",wake},{"input_bytes",0}},"poll",status);return std::string(status);};
        if(!scope(t))return ret("DENY_SCOPE");
        if(!current.state.grant)return ret("DENY_REVOKED");
        if(!pending)return ret("EMPTY");
        if(t.source!=pending->source.source||t.sourceDigest!=pending->source.sourceDigest)return ret("DENY_SOURCE");
        if(current.state.tick<pending->ready)return ret("EARLY");
        if(!wake)return ret("SKIP_NO_WAKE");
        inFlight=pending;pending.reset();auto sample=*inFlight;int actual=current.state.tick;QByteArray tail;QDataStream out(&tail,QIODevice::WriteOnly);out<<quint16(actual);
        QByteArray frame="D"+sample.packet+tail;require(frame.size()==10&&sample.ready<=actual,"invalid dispatch frame");
        log({{"source",sample.source.json()},{"acquired",sample.acquired},{"ready",sample.ready},{"dispatch",actual},{"frame_hex",str(frame.toHex())}},"dispatch","SENDING");
        try{probe.deliver(frame);}catch(const std::exception&e){log({{"source",sample.source.json()},{"reason",e.what()}},"dispatch","UNKNOWN");throw;}
        inFlight.reset();require(witness()==before,"dispatch wrote world");log({{"presented",t.json()},{"acquired",sample.acquired},{"ready",sample.ready},{"dispatch",actual},{"frame_hex",str(frame.toHex())},{"input_bytes",10}},"poll","DELIVER");return "DELIVER";
    }
    void close(bool restart=false){witness();require(!closed&&!inFlight,"unexpected broker lifecycle");if(pending){require(restart,"unexpected pending at close");auto old=pending->source;pending.reset();log({{"source",old.json()}},"capture","RESTART_LOST");}else require(!restart,"restart lost packet required");probe.close();closed=true;witness();log({},"broker_close","CLOSED");}
};
} // namespace private_delivery
