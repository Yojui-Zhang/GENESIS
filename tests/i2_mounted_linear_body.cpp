#include "mounted_linear_body.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
#include <sys/stat.h>
#include <unistd.h>
using namespace mount_world;
using J=QJsonObject;using A=QJsonArray;
QString st(const B&v){return QString::fromLatin1(v);}
int attempts=0,fences=0;bool tracing=false;
int trace(unsigned k,void*,void*,void*x){if(!tracing||k!=SQLITE_TRACE_STMT||!x)return 0;B s(static_cast<const char*>(x));if(s.startsWith("INSERT INTO history VALUES"))++attempts;if(s.startsWith("-- TRIGGER o7_fence"))++fences;return 0;}
int register_trace(sqlite3*d,char**,const sqlite3_api_routines*){sqlite3_trace_v2(d,SQLITE_TRACE_STMT,trace,nullptr);return SQLITE_OK;}
template<class F>bool rejected(F f){try{f();return false;}catch(const std::runtime_error&){return true;}}
struct Actor{
    QProcess p;int pid;B in,reply,terminal,err;
    explicit Actor(const char*exe){p.setProgram(QString::fromStdString(std::filesystem::canonical(exe).string()));p.setWorkingDirectory("/");
        QProcessEnvironment e;e.insert("LC_ALL","C");p.setProcessEnvironment(e);p.start();require(p.waitForStarted(3000),"start clean private actor");pid=int(p.processId());require(pid>0&&pid!=getpid(),"PID separation");}
    void send(const B&x){require(p.write(x)==x.size()&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"private wire failed");}
    B take(int n){B r;while(r.size()<n){if(!p.bytesAvailable())require(p.waitForReadyRead(3000),"private reply timeout");r+=p.read(n-r.size());}return r;}
    int decide(int g,const B&raw){in=B(1,char(g>>8))+B(1,char(g))+raw;require(in.size()==5,"wrong private input length");send(in);reply=take(1);unsigned char c=reply[0];require(c<=2,"invalid choice");return c==0?0:c==1?-200:200;}
    void done(int code){p.closeWriteChannel();require((p.state()==QProcess::NotRunning||p.waitForFinished(3000))&&p.exitStatus()==QProcess::NormalExit&&p.exitCode()==code&&p.readAllStandardOutput().isEmpty(),"actor end mismatch");}
    int finish(const B&raw){require(raw.size()==3,"wrong private result");terminal=raw;send(raw);err=take(2);done(0);int n=256*static_cast<unsigned char>(err[0])+static_cast<unsigned char>(err[1]);return n>=32768?n-65536:n;}
};
A desc(const Revision&r){return {int(r.id),int(r.parent),int(r.branch),r.state.tick,r.state.z,r.state.v,r.state.g,st(r.digest)};}
J dispatch(const QString&db,const QString&root,const QString&mat,const QString&receipt,const char*exe,const J&q){
    auto mode=q["method"].toString().toLatin1();int m=q["mount"].toInt(),goal=q["goal"].toInt();B stage=q["stage"].toString().toLatin1(),instance=q["instance"].toString().toLatin1();
    require(mode.size()==1&&B("MSCU").contains(mode[0])&&(m==96||m==97)&&instance.size()>0&&instance.size()<100,"unknown endpoint");
    if(stage=="deny-original"||stage=="deny-foreign"){require(!QFileInfo::exists(db),"rejected setup must be fresh");bool r=rejected([&](){Geometry::load(root,mat,receipt,stage=="deny-original"?roleSHA:B("other-part"),stage=="deny-original"?B():matSHA);});
        require(r&&!QFileInfo::exists(db),"invalid source created a world");return {{"writer_pid",int(getpid())},{"denied_pre_root",true}};}
    bool reopen=stage=="reopen";require((reopen&&QFileInfo(db).isFile())||(!reopen&&!QFileInfo::exists(db)),"only fresh roots or existing forensic reopen");
    const auto g=Geometry::load(root,mat,receipt,roleSHA,matSHA);const auto init=State{0,2.,0.,0.};History h(db,World::binding(m,instance),init);
    auto rootTag=h.read(1).digest;World w(db,g,h,m,goal,mode[0],instance);
    J out{{"writer_pid",int(getpid())},{"mass_kg",g.mass},{"volume_m3",g.volume},{"mount",m},{"mount_local_z",g.mesh.points.at(size_t(m))[2]-g.center[2]},
        {"sleeve_max_z_m",g.sleeveTop},{"min_local_z_m",g.minLocal},{"root",st(rootTag)},{"body",st(bodyid)},{"material_sha",st(matSHA)}};
    if(reopen){int last=w.head();A rows;for(int id=1;id<=last;++id)rows.append(desc(w.read(id)));int count=0;out["rows"]=rows;out["decision"]=w.verifyDecision();
        B outer;out["result"]=st(w.result(count,&outer).toHex());out["terminal_source"]=st(outer);require(count==1&&h.head()==1&&h.read(1).digest==rootTag,"bad reopen");return out;}
    require(stage=="run"||stage=="fault","unknown invocation");w.activate();
    const bool primary=q["controls"].toBool();J controls;
    if(primary){tracing=true;bool r=rejected([&](){h.submit("valid-v1-new-advance",1,1,1);});tracing=false;
        require(r&&attempts==1&&fences==1&&h.head()==1&&w.head()==1,"ordinary v1 did not reach the retired SQL insert");controls["legacy_insert_attempts"]=attempts;controls["legacy_trigger_hits"]=fences;}
    int unavailable=0;require(w.result(unavailable)==world_observer::packet(world_observer::DENY)&&!unavailable,"early terminal before any action");
    int k=w.coast(1,1);require(k==2,"early clock");Actor a(exe);int chosen=a.decide(goal,w.incoming());out["actor_pid"]=a.pid;out["input"]=st(a.in.toHex());
    out["choice"]=chosen;out["choice_hex"]=st(a.reply.toHex());auto t=w.proposal(chosen);
    if(primary){auto f=t;f.actor="other";bool a1=rejected([&](){w.decide(f);});f=t;f.bod="housing";bool a2=rejected([&](){w.decide(f);});
        f=t;f.branch=2;bool a3=rejected([&](){w.decide(f);});f=t;f.parent=1;bool a4=rejected([&](){w.decide(f);});f=t;f.source="unobserved";bool a5=rejected([&](){w.decide(f);});
        require(a1&&a2&&a3&&a4&&a5&&w.head()==2,"authority accepted wrong intent");controls["ineligible_intents"]=5;}
    if(stage=="fault"){require(m==96&&goal==1000&&mode=="M"&&chosen==200,"wrong registered fault case");Fault f;bool diagnosed=false;
        try{w.decide(t,&f);}catch(const std::runtime_error&e){diagnosed=B(e.what())=="injected atomically uncommitted impulse";}
        require(diagnosed&&w.head()==2,"lost rollback");Connection exterior(db,true);require(scalar(exterior.db(),"SELECT count(*) FROM o7_decision")==0,"uncommitted receipt retained");
        a.done(72);out["fault"]=A{f.rows[0],f.rows[1],f.rows[2],f.rows[3]};out["head"]=w.head();return out;}
    k=w.decide(t);int resultRev=w.coast(k,76);int reads=0;auto early=w.result(reads);require(early==world_observer::packet(world_observer::DENY)&&reads==0,"r76 given at t76");
    int last=w.coast(resultRev,77);B outer;auto sensor=w.result(reads,&outer);out["terminal_source"]=st(outer);int e=a.finish(sensor);require(reads==1&&h.head()==1&&h.read(1).digest==rootTag,"duplicate/lost result or damaged v1 root");
    if(primary){require(w.decide(t)==k&&w.coast(k,76)==resultRev&&w.coast(resultRev,77)==last,"stale replay was not idempotent");auto bad=t;bad.j=-chosen;
        require(rejected([&](){w.decide(bad);})&&rejected([&](){w.coast(k-1,76);})&&w.head()==last,"changed replay accepted");controls["exact_replays"]=3;controls["conflicts"]=2;}
    A rows;double mingap=1e12;for(int id=1;id<=last;++id){auto r=w.read(id);rows.append(desc(r));mingap=std::min(mingap,g.gap(r.state));}
    require(w.verifyDecision()==chosen&&mingap>1.3,"bad accepted chain");out["rows"]=rows;out["early"]=st(early.toHex());out["result"]=st(a.terminal.toHex());out["reply"]=st(a.err.toHex());
    out["signed_instrument_error_mm"]=e;out["physical_range_m"]=g.distance(w.read(resultRev).state,m,'M');out["minimum_free_axial_gap_m"]=mingap;out["controls"]=controls;return out;
}
int main(int n,char**a){umask(0077);try{require(n==6,"DB registered-asset-root material-file geometry-receipt actor");require(sqlite3_auto_extension(reinterpret_cast<void(*)()>(register_trace))==SQLITE_OK,"trace setup");
    std::string input((std::istreambuf_iterator<char>(std::cin)),{});require(input.size()<4096,"invalid harness record");auto q=QJsonDocument::fromJson(B::fromStdString(input)).object();
    auto o=dispatch(a[1],a[2],a[3],a[4],a[5],q);std::cout<<QJsonDocument(o).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"O07: "<<e.what()<<"\n";return 2;}}
