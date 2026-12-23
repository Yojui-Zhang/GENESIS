#define main o02_observation_fixture
#include "i2_world_cutover.cpp"
#undef main
#include "world_experience.hpp"
#include <QProcess>
#include <QProcessEnvironment>
namespace o04 {
using namespace experience;
struct Trace3{bool enabled=false;int insert=0,fenced=0;};
Trace3*adding3=nullptr;
int trace3(unsigned k,void*ptr,void*,void*x){if(k==SQLITE_TRACE_STMT&&x){auto*t=static_cast<Trace3*>(ptr);if(t->enabled){
    B sql(static_cast<const char*>(x));if(sql.startsWith("INSERT INTO o3_tail VALUES"))++t->insert;if(sql.startsWith("-- TRIGGER o4_require_owned"))++t->fenced;}}return 0;}
int ext3(sqlite3*d,char**,const sqlite3_api_routines*){if(adding3)sqlite3_trace_v2(d,SQLITE_TRACE_STMT,trace3,adding3);return SQLITE_OK;}
Manifest legacy(const QString&p){Connection rd(p,true);Query q(rd.db(),"SELECT instance,file_sha,root,tip,prefix,asset,solver FROM o2_handoff WHERE version=2 AND epoch=2");
    require(q.row(),"missing O02 source");return {q.blob(0),q.blob(1),q.blob(2),q.blob(3),q.blob(4),q.blob(5),q.blob(6)};}
class Port {
    QProcess p;
public:
    int pid=0;B sent,got;
    explicit Port(const char*exe){p.setProgram(QString::fromStdString(std::filesystem::canonical(exe).string()));p.setWorkingDirectory("/");
        QProcessEnvironment e;e.insert("LC_ALL","C");p.setProcessEnvironment(e);p.start();require(p.waitForStarted(3000),"personal actor launch");pid=int(p.processId());require(pid>0&&pid!=getpid(),"wrong pid");}
    void send(const B&x){require(p.write(x)==x.size()&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"private write");sent+=x;}
    B take(int n){B o;while(o.size()<n){if(!p.bytesAvailable())require(p.waitForReadyRead(3000),"missing private response");o+=p.read(n-o.size());}
        got+=o;return o;}
    void end(){p.closeWriteChannel();require(p.waitForFinished(3000)&&p.exitStatus()==QProcess::NormalExit&&p.exitCode()==0&&p.readAllStandardOutput().isEmpty(),"private actor failed to finish");}
    void record(J&o)const{o["actor_pid"]=pid;o["actor_in"]=st(sent.toHex());o["actor_out"]=st(got.toHex());}
};
J stage(const QString&path,const QString&reg,const char*exe,const J&q,std::string phase){
    require(QFileInfo(path).isFile()&&!QFileInfo(path).isSymLink()&&QFileInfo(path).size()>0,"closed work copy required");
    B data=b(q,"source_file"),tip=b(q,"source_tip"),instance=b(q,"instance"),md=b(q,"mode");
    auto bd=body(reg,b(q,"body"),q["mass_g"].toInt(-1));auto m=legacy(path);
    State init{0,q["z"].toDouble(),q["v"].toDouble(),q["g"].toDouble()};Original orig(path,b(q,"binding"),init);Authority v2(path,*orig.h,m);
    require(orig.h->head()==6&&v2.head()==8&&v2.read(8).digest==tip,"wrong archived world");
    B sess=QUuid::createUuid().toRfc4122().toHex();Trace3 mon;adding3=&mon;World v3(path,v2,m,bd,instance,data,tip,sess);adding3=nullptr;
    J out;out["writer_pid"]=int(getpid());out["session"]=st(sess);
    if(phase=="start"||phase=="fault"){
        require(fileHash(path)==data,"new owned episode must start from untouched O02");v3.activate();auto r71=v3.initial();
        Port first(exe);first.send(B(1,md=="discard"?'N':'A')+r71.packet);
        auto motor=first.take(3);require(motor=="J"+B::fromHex("00c8"),"actor did not issue own registered action");
        int j=(uint8_t(motor[1])<<8)+uint8_t(motor[2]);
        require(v3.act(v3.propose(j),false)==9&&v3.coast(9,78,"clock-to-78")==10,"one real personal intervention before return");
        Joined joined(path,v3,bd,md);joined.activate();auto pre=fileHash(path);
        mon.enabled=true;reject([&]{v3.coast(10,79,"ordinary-old-clock");},"database step failed");mon.enabled=false;
        require(mon.insert==1&&mon.fenced==1&&fileHash(path)==pre,"original known-legal clock escaped escrow gate");
        out["legacy_v3_insert_and_fence"]=QJsonArray{mon.insert,mon.fenced};
        auto obs=joined.acquire();first.send(obs.wire);auto cap=first.take(2);require(capOK(cap),"invalid actor-returned state");
        auto req=joined.request(obs.source,cap);
        if(q["controls"].toBool()){auto bad=req;bad.owner="sibling";reject([&]{joined.commit(bad,obs.source);},"invalid private submission scope");
            bad=req;bad.parent="previous-full-head";reject([&]{joined.commit(bad,obs.source);},"invalid private submission scope");
            bad=req;bad.source="unowned-source";reject([&]{joined.commit(bad,obs.source);},"invalid private submission scope");
            require(fileHash(path)==pre,"invalid binding wrote a world");out["bad_seals"]=3;}
        out["delivered77"]=st(obs.wire.toHex());out["delivered77_source"]=st(obs.source);out["r71_source"]=st(r71.source);
        if(phase=="fault"){Three witness;reject([&]{joined.commit(req,obs.source,&witness);},"injected before joint COMMIT");
            require(v3.head()==10&&fileHash(path)==pre,"aborted combined state changed disk");
            out["inside"]=QJsonArray{witness.here[0],witness.here[1],witness.here[2]};
            out["outside"]=QJsonArray{witness.there[0],witness.there[1],witness.there[2]};}
        else{B full=joined.commit(req,obs.source);auto h=fileHash(path);require(joined.commit(req,obs.source)==full,"duplicate joint receipt");
            auto other=req;other.cap=cap==B::fromHex("ffff")?B::fromHex("0101"):B::fromHex("ffff");
            reject([&]{joined.commit(other,obs.source);},"private request changed");require(h==fileHash(path)&&v3.read(11).state.tick==79,"replay changed physics");
            out["joint_head"]=st(full);out["v3_projection"]=st(v3.read(11).digest);}
        first.end();first.record(out);
    }else{
        Joined joined(path,v3,bd,md);
        if(phase=="absent"){
            require(v3.head()==10,"wrong rollback anchor");
            reject([&]{joined.authorized(bd.owner,bd.name);},"no committed personal checkpoint");
            out["no_private_recovery"]=true;out["actor_pid"]=0;
        }else if(phase=="resume"||phase=="corrupt"){
            auto t=joined.authorized(bd.owner,bd.name);auto pre=fileHash(path);
            if(phase=="corrupt"){reject([&]{joined.load(t);},"personal checkpoint does not match composite world head");
                require(fileHash(path)==pre,"failed load wrote world");out["denied_corrupt"]=true;out["actor_pid"]=0;return out;}
            if(q["controls"].toBool()){
                auto u=t;u.owner="another-owner";reject([&]{joined.load(u);},"wrong private owner, body or branch");u=t;u.name="another-body";reject([&]{joined.load(u);},"wrong private owner, body or branch");
                u=t;u.branch=3;reject([&]{joined.load(u);},"wrong private owner, body or branch");u=t;u.tip=v3.read(10).digest;reject([&]{joined.load(u);},"wrong private source or full head");
                u=t;u.source="old-source";reject([&]{joined.load(u);},"wrong private source or full head");out["denied_wrong_tickets"]=5;}
            B cap=joined.load(t);Port cold(exe);cold.send("D"+cap+world_observer::packet(world_observer::UNKNOWN));auto choose=cold.take(1);int projections=0;
            require(choose=="R"||choose=="S"||choose=="U","unsupported personal choice");out["choice"]=st(choose);
            if(choose=="R"){auto local=v3.result(bd.owner,bd.name,projections);
                require(local.revision==10&&local.tick==78&&projections==1,"new private source did not match actual need");
                cold.send(local.packet);auto ans=cold.take(3);require(ans.size()==3&&ans.mid(1)==local.packet.mid(1),"did not receive real recheck");
                out["answer"]=st(ans.toHex());out["late_source"]=st(local.source);}
            cold.end();cold.record(out);out["projections"]=projections;out["joint_head"]=st(t.tip);require(fileHash(path)==pre,"query mutated memory or world");
        }else throw std::runtime_error("unknown phase");}
    out["physical_head"]=int(v3.head());return out;
}
}
int main(int argc,char**argv){umask(0077);try{require(argc==5,"stage database registry actor");
    require(sqlite3_auto_extension(reinterpret_cast<void(*)()>(o04::ext3))==SQLITE_OK,"trace setup");
    std::string in((std::istreambuf_iterator<char>(std::cin)),{});require(in.size()<=8192,"trusted input envelope");
    auto r=o04::stage(QString::fromLocal8Bit(argv[2]),QString::fromLocal8Bit(argv[3]),argv[4],QJsonDocument::fromJson(B::fromStdString(in)).object(),argv[1]);
    std::cout<<QJsonDocument(r).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"O04: "<<e.what()<<"\n";return 2;}}
