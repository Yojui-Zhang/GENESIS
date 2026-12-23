// Reuse the unchanged official legacy-v1 trace harness (instrumentation only, no second simulator).
#define main o02_embedded_test_entry
#include "i2_world_cutover.cpp"
#undef main
#include "world_impulse.hpp"
#include <QProcess>
#include <QProcessEnvironment>
namespace o03 {
using namespace impulse;
struct V2Trace{bool on=false;int add=0,fence=0;};V2Trace* nextTrace=nullptr;
int logv2(unsigned k,void*u,void*,void*x){if(k!=SQLITE_TRACE_STMT||!x)return 0;auto&t=*static_cast<V2Trace*>(u);if(!t.on)return 0;
    B text(static_cast<const char*>(x));if(text.startsWith("INSERT INTO o2_tail VALUES"))++t.add;if(text.startsWith("-- TRIGGER o3_v2_add"))++t.fence;return 0;}
int regv2(sqlite3*d,char**,const sqlite3_api_routines*){if(nextTrace)sqlite3_trace_v2(d,SQLITE_TRACE_STMT,logv2,nextTrace);return SQLITE_OK;}
Manifest legacy(const QString&path){
    Connection rd(path,true);Query q(rd.db(),"SELECT instance,file_sha,root,tip,prefix,asset,solver FROM o2_handoff WHERE version=2 AND epoch=2");
    require(q.row(),"missing real old handoff");return {q.blob(0),q.blob(1),q.blob(2),q.blob(3),q.blob(4),q.blob(5),q.blob(6)};}
struct Wire{int pid;B in,out;};Wire actor(const char*exe,int cue,const B&raw){
    require(raw.size()==3,"private observation");QProcess proc;proc.setProgram(QString::fromStdString(std::filesystem::canonical(exe).string()));
    proc.setWorkingDirectory("/");QProcessEnvironment env;env.insert("LC_ALL","C");proc.setProcessEnvironment(env);proc.start();require(proc.waitForStarted(2500),"true private actor startup");
    int pid=int(proc.processId());B in=B(1,char(cue))+raw;require(pid>0&&pid!=getpid()&&proc.write(in)==4&&proc.waitForBytesWritten(2500),"limited actor wire");proc.closeWriteChannel();
    require(proc.waitForFinished(2500)&&proc.exitCode()==0&&proc.exitStatus()==QProcess::NormalExit,"private actor endpoint exit");
    B out=proc.readAllStandardOutput();require(out.size()==3,"typed proposal length");return {pid,in,out};}
void bundle(J&out,const Wire&w){out["actor_pid"]=w.pid;out["actor_input_hex"]=st(w.in.toHex());out["actor_output_hex"]=st(w.out.toHex());}
J stage(const QString&path,const QString&registry,const char*exe,const J&q,std::string mode){
    require(QFileInfo(path).isFile()&&!QFileInfo(path).isSymLink()&&QFileInfo(path).size()>0,"requires existing work copy");
    B data=b(q,"source_file"),tip=b(q,"source_tip"),instance=b(q,"instance"),nm=b(q,"body");
    if(mode=="start"||mode=="fault"||mode=="invalid")require(fileHash(path)==data,"input not the registered closed O02 source");
    Body bd=body(registry,nm,q["mass_g"].toInt(-1));require(mode!="invalid","unexpectedly admitted disallowed body");
    auto m=legacy(path);State init{0,q["z"].toDouble(),q["v"].toDouble(),q["g"].toDouble()};
    Original v1(path,b(q,"binding"),init);V2Trace monitor;nextTrace=&monitor;
    auto prior=std::make_unique<Authority>(path,*v1.h,m);nextTrace=nullptr;auto&v2=*prior;
    require(v1.h->head()==6&&v2.head()==8&&v2.read(8).digest==tip,"wrong two legacy eras");
    const B session=QUuid::createUuid().toRfc4122().toHex();
    World v3(path,v2,m,bd,instance,data,tip,session);J out;out["private_session"]=st(session);
    if(mode=="start"||mode=="fault"){v3.activate();const B sealed=fileHash(path);out["old_v1"]=v1.forbid("would-extend-v1");
        monitor.on=true;reject([&]{v2.coast("would-extend-v2",8,78);},"database step failed");monitor.on=false;
        require(monitor.add==1&&monitor.fence==1&&v2.coast("v2-coast-72",7,72)==8&&v1.h->submit("right-clock",5,5,60)==6&&fileHash(path)==sealed,"retired writer escaped or changed archive");
        out["old_v2_insert"]=monitor.add;out["old_v2_fence"]=monitor.fence;out["old_duplicates"]=2;}
    int cue=q["intent"].toInt(-1);require(cue>=0&&cue<=2,"unknown public instruction");int intended=cue==1?200:cue==2?-200:0;
    if(mode=="start"||mode=="retry"||mode=="fault"){
        auto first=v3.initial();require(v3.head()==8&&first.revision==7&&first.tick==71,"pre-action source timing");
        auto wire=actor(exe,cue,first.packet);bundle(out,wire);out["private_initial_source"]=st(first.source);
        int j=(uint8_t(wire.out[1])<<8)|uint8_t(wire.out[2]);if(j>=32768)j-=65536;const bool skipped=wire.out[0]=='S';
        require(j==intended&&((skipped&&j==0)||(wire.out[0]=='J'&&j!=0)),"action not from typed proposal");
        auto r=v3.propose(j);if(q["controls"].toBool()){
            const B pre=fileHash(path);auto no=[&](const Request&bad,const char*why){reject([&]{v3.act(bad,false);},why);};
            Request rr=v3.propose(200);auto b0=rr;b0.owner="other";no(b0,"unbound peer/body/session");b0=rr;b0.body_name="another-body";no(b0,"unbound peer/body/session");
            b0=rr;b0.session="expired";no(b0,"unbound peer/body/session");
            b0=rr;b0.branch=3;no(b0,"wrong published source or cursor");b0=rr;b0.epoch=2;no(b0,"wrong published source or cursor");
            b0=rr;b0.parent=7;no(b0,"wrong published source or cursor");b0=rr;b0.parent_tag="bad";no(b0,"wrong published source or cursor");
            b0=rr;b0.source="wrong-local-source";no(b0,"wrong published source or cursor");b0=rr;b0.unit="mN";no(b0,"invalid request or unit");
            b0=rr;b0.j=201;no(b0,"unregistered or zero typed impulse");b0=rr;b0.j=0;no(b0,"unregistered or zero typed impulse");
            b0=rr;b0.key="right-clock";no(b0,"request already in retired writer");b0=rr;b0.key="v2-coast-72";no(b0,"request already in retired writer");
            require(fileHash(path)==pre,"invalid proposal changed bytes");out["pre_action_denials"]=13;}
        const B pre=fileHash(path);
        if(mode=="fault"){Fault f;reject([&]{v3.act(r,false,&f);},"injected post-receipt failure");
            require(v3.head()==8&&fileHash(path)==pre,"failed force altered persistent world");
            out["tentative_then_concurrent"]=QJsonArray{f.writer_events,f.writer_receipts,f.concurrent_events,f.concurrent_receipts};}
        else{qint64 id=v3.act(r,skipped);require(id==(skipped?8:9),"wrong commit/skip transition");
            if(skipped){require(fileHash(path)==pre,"skip must not create a numbered world event");out["skip_no_write"]=true;}
            else{auto after=fileHash(path);require(v3.act(r,false)==9,"duplicate impulse");auto conflict=r;conflict.j=-r.j;
                reject([&]{v3.act(conflict,false);},"duplicate content conflict");auto late=r;late.key="fresh-but-old-parent";
                reject([&]{v3.act(late,false);},"stale physical parent");require(fileHash(path)==after,"duplicate/conflict repeated the impulse");out["same_session_replay"]=9;}}
    }else if(mode=="resume"){
        bool skip=intended==0;require(v3.head()==(skip?8:9),"wrong durable recovery point");const B base=fileHash(path);
        if(!skip){if(q["controls"].toBool()){auto stale=v3.propose(intended);stale.session=b(q,"previous_session");
            require(stale.session.size()==32&&stale.session!=session,"missing retired session");reject([&]{v3.act(stale,false);},"unbound peer/body/session");out["old_session_refused"]=true;}
            require(v3.act(v3.propose(intended),false)==9&&fileHash(path)==base,"new session reapplied an old impulse");out["new_session_replay"]=9;}
        auto id=v3.coast(v3.head(),78,"clock-to-78");int reads=0;auto denied=v3.result(bd.owner,bd.name,reads);
        require(denied.packet==world_observer::packet(world_observer::DENY)&&reads==0&&denied.source.isEmpty(),"future/early sample disclosed");
        v3.coast(id,79,"clock-to-79");
        if(q["controls"].toBool()){const auto sealed=fileHash(path);
            require(v3.coast(id-1,78,"clock-to-78")==id&&v3.coast(id,79,"clock-to-79")==id+1,"clock duplicate did not recover original revision");
            reject([&]{v3.coast(id-1,79,"clock-to-78");},"duplicate clock content conflict");
            reject([&]{v3.coast(id-1,78,"authored-intent");},"duplicate clock content conflict");
            require(fileHash(path)==sealed,"clock replay changed active history");out["clock_receipts_replayed"]=2;out["clock_contents_refused"]=2;}
        auto good=v3.result(bd.owner,bd.name,reads);
        require(good.revision==id&&good.tick==78&&reads==1,"not the committed t78 sample");
        auto work=actor(exe,3,good.packet);bundle(out,work);require(work.out=="R"+good.packet.mid(1),"reopened actor did not receive its consequence");
        out["pending"]=st(denied.packet.toHex());out["local_source"]=st(good.source);out["source_id"]=int(id);out["source_digest"]=st(v3.read(id).digest);
        out["actual_delivery_tick"]=v3.read(v3.head()).state.tick;out["data_projections"]=reads;
    }else throw std::runtime_error("invalid mode");
    out["old_world_roots"]=QJsonArray{st(v1.h->read(1).digest),st(v2.read(7).digest),st(v2.read(8).digest)};
    out["v1_archive_head"]=int(v1.h->head());out["v2_archive_head"]=int(v2.head());out["current_head"]=int(v3.head());
    out["writer_pid"]=int(getpid());return out;
}
}
int main(int n,char**a){umask(0077);try{require(n==5,"stage DB registry actor");require(sqlite3_auto_extension(reinterpret_cast<void(*)()>(registerReadTrace))==SQLITE_OK&&
    sqlite3_auto_extension(reinterpret_cast<void(*)()>(o03::regv2))==SQLITE_OK,"passive trace init");
    std::string data((std::istreambuf_iterator<char>(std::cin)),{});require(data.size()<=8192,"trusted harness envelope limit");
    auto q=QJsonDocument::fromJson(B::fromStdString(data)).object();auto out=o03::stage(QString::fromLocal8Bit(a[2]),QString::fromLocal8Bit(a[3]),a[4],q,a[1]);
    std::cout<<QJsonDocument(out).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"O03: "<<e.what()<<"\n";return 2;}}
