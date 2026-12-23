#include "sleep_goal_world.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
#include <sys/stat.h>
#include <unistd.h>
using namespace sleep_world;using J=QJsonObject;using A=QJsonArray;
QString st(const B&b){return QString::fromLatin1(b);}
template<class F>bool rejected(F f){try{f();return false;}catch(const std::runtime_error&){return true;}}
bool tracing=false;int inserts=0,fences=0;
int trace(unsigned k,void*,void*,void*x){if(tracing&&k==SQLITE_TRACE_STMT&&x){B s(static_cast<const char*>(x));if(s.startsWith("INSERT INTO history VALUES"))++inserts;if(s.startsWith("-- TRIGGER o8_fence"))++fences;}return 0;}
int regTrace(sqlite3*d,char**,const sqlite3_api_routines*){sqlite3_trace_v2(d,SQLITE_TRACE_STMT,trace,nullptr);return SQLITE_OK;}
struct Child{
    QProcess p;int pid;
    Child(const char*exe,const char*mode){p.setProgram(QString::fromStdString(std::filesystem::canonical(exe).string()));p.setArguments({QString::fromLatin1(mode)});p.setWorkingDirectory("/");
        QProcessEnvironment e;e.insert("LC_ALL","C");p.setProcessEnvironment(e);p.start();require(p.waitForStarted(3000),"private subprocess startup");pid=int(p.processId());require(pid>0&&pid!=getpid(),"invalid subprocess PID");}
    B one(const B&in,int n){require(p.write(in)==in.size()&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"private IPC send");B r;while(r.size()<n){if(!p.bytesAvailable())require(p.waitForReadyRead(3000),"private IPC timeout");r+=p.read(n-r.size());}return r;}
    void done(){p.closeWriteChannel();require((p.state()==QProcess::NotRunning||p.waitForFinished(3000))&&p.exitStatus()==QProcess::NormalExit&&p.exitCode()==0&&p.readAllStandardOutput().isEmpty(),"child did not exit normally");}
};
int impulseByte(const B&b){require(b.size()==1,"wrong impulse proposal width");if(b[0]==0)return 0;if(b[0]==1)return -200;if(b[0]==2)return 200;throw std::runtime_error("invalid impulse proposal");}
A all(const World&w){A rows;for(int i=1;i<=w.head();++i){auto e=w.read(i);rows.append(A{i,e.r.state.tick,e.r.state.z,e.r.state.v,e.r.state.g,st(e.kind),st(e.author),e.j,st(e.r.digest)});}return rows;}
J execute(const QString&path,const QString&root,const QString&material,const QString&receipt,const char*exe,const J&req){
    B stage=req["stage"].toString().toLatin1(),instance=req["instance"].toString().toLatin1();
    bool existing=(stage=="resume"||stage=="reopen"||stage=="fault-reopen");
    require((existing&&QFileInfo(path).isFile())||(!existing&&!QFileInfo::exists(path)),"wrong file lifecycle");
    auto g=Geometry::load(root,material,receipt,mount_world::roleSHA,mount_world::matSHA);
    History prev(path,World::binding(),State{0,2.,0.,0.});World w(path,g,prev,instance);
    J out{{"writer_pid",int(getpid())},{"mass_kg",g.mass},{"root",st(prev.read(1).digest)},{"mount",g.mesh.points.at(96)[2]-g.center[2]},{"min_local_z",g.minLocal},{"sleeve_max_z",g.sleeveTop}};
    if(stage=="reopen"||stage=="fault-reopen"){
        auto cap=w.ownGoal();w.verifyAll();out["rows"]=all(w);out["cap"]=st(cap.toHex());
        if(stage=="fault-reopen"){require(w.head()==1&&cap==unknownGoal(),"memory recovered after rollback");out["policy_launched"]=false;}
        return out;}
    if(stage=="teach"||stage=="fault"){
        w.activate();require(w.head()==1&&w.ownGoal()==unknownGoal(),"goal in neutral pre-teach root");
        int goal=req["goal"].toInt();require(goal==755||goal==915,"unregistered teaching");
        Child educator(exe,"teach");B authored=educator.one(shortGoal(goal),2);
        Child resident(exe,"remember");B actual=resident.one(authored,2);require(actual==authored,"not actual recipient memory");
        out["teacher_pid"]=educator.pid;out["resident_pid"]=resident.pid;out["teacher_input"]=st(shortGoal(goal).toHex());out["teacher_output"]=st(authored.toHex());out["resident_input"]=st(authored.toHex());out["resident_output"]=st(actual.toHex());
        if(req["controls"].toBool()){
            tracing=true;bool blocked=rejected([&](){prev.submit("valid-v1-after-handoff",1,1,1);});tracing=false;
            require(blocked&&inserts==1&&fences==1,"official old write did not reach SQL guard");
            require(rejected([&](){w.teach(actual,"unregistered teacher",w.teacherGrant());}),"unregistered teacher accepted");out["legacy"]=1;out["wrong_teacher"]=true;}
        if(stage=="fault"){Fault f;bool failure=false;try{w.teach(actual,teacher,w.teacherGrant(),&f);}catch(const std::runtime_error&e){failure=B(e.what())=="injected teaching rollback";}
            require(failure&&w.head()==1&&w.ownGoal()==unknownGoal(),"failed lesson persisted");educator.done();resident.done();out["fault_witness"]=A{f.witness[0],f.witness[1],f.witness[2],f.witness[3]};out["rows"]=all(w);return out;}
        require(w.teach(actual,teacher,w.teacherGrant())==2,"private teaching commit failed"); // both teaching processes remain present through the transaction.
        if(req["controls"].toBool()){
            require(w.teach(actual,teacher,w.teacherGrant())==2&&rejected([&](){w.teach(shortGoal(goal==755?915:755),teacher,w.teacherGrant());}),"changed lesson replay");out["exact_teach_replay"]=true;}
        educator.done();resident.done();out["rows"]=all(w);return out;}
    require(stage=="resume"&&w.head()==2&&!req.contains("goal"),"resume must not re-teach");
    int d=req["disturbance"].toInt();require(d==200||d==-200,"unregistered external disturbance");B arm=req["arm"].toString().toLatin1();require(arm=="F"||arm=="B"||arm=="U","unregistered control");
    w.external(3,d);w.clock(4);w.external(5,-d);int reads=0;Grant empty;auto early=w.initial(empty,reads);require(early==world_observer::packet(world_observer::DENY)&&reads==0,"premature wake read");
    w.clock(6);auto ticket=w.grant();B cap=w.recall(owner,body,ticket.root,ticket.parent),newRange=w.initial(ticket,reads);require(cap!=unknownGoal()&&reads==1,"missing authentic goal or new observation");
    if(req["controls"].toBool()){int no=reads;Grant t=ticket;t.actor="other";require(w.initial(t,reads)==world_observer::packet(world_observer::DENY)&&reads==no,"foreign owner saw observation");
        for(auto x:{B("other-root"),B("other-parent")}){bool r=rejected([&](){w.recall(owner,body,x==B("other-root")?x:ticket.root,x==B("other-parent")?x:ticket.parent);});require(r,"wrong memory binding accepted");}
        require(rejected([&](){w.recall("other",body,ticket.root,ticket.parent);})&&rejected([&](){w.recall(owner,"foreign-body",ticket.root,ticket.parent);}),"wrong memory owner/body accepted");
        t=ticket;t.source="other-source";require(w.initial(t,reads)==world_observer::packet(world_observer::DENY)&&reads==no,"wrong source observed");out["bad_bindings"]=6;}
    if(arm=="B")cap=unknownGoal();
    if(arm=="U")newRange=world_observer::packet(world_observer::UNKNOWN);
    B five=cap+newRange;Child actor(exe,"wake");out["actor_pid"]=actor.pid;B pick=actor.one(five,1);int j=impulseByte(pick);out["private_first"]=st(five.toHex());out["private_pick"]=st(pick.toHex());
    require(w.choose(ticket,five,j)==7,"self choice failed");if(req["controls"].toBool()){auto changed=five;changed[0]=char(0x09);
        require(w.choose(ticket,five,j)==7&&rejected([&](){w.choose(ticket,five,j==0?200:-j);})&&rejected([&](){w.choose(ticket,changed,j);}),"ineligible or changed choice");out["valid_replay"]=true;}
    w.clock(8);B cue(1,char(0x52)),br=actor.one(cue,1);int second=impulseByte(br);require(second==-j,"inconsistent self brake");w.brake(second);
    int deliveries=0;require(w.result(9,10,deliveries)==world_observer::packet(world_observer::DENY)&&!deliveries,"premature postbrake read");
    w.clock(10);B seal1,seal2;B first=w.result(9,10,deliveries,&seal1),a=actor.one(first,2);w.clock(11);w.clock(12);B last=w.result(11,12,deliveries,&seal2),b=actor.one(last,2);actor.done();
    require(deliveries==2,"incorrect terminal count");w.verifyAll();out["post_brake_source"]=st(seal1);out["hold_end_source"]=st(seal2);out["private_brake_cue"]=st(cue.toHex());out["private_brake"]=st(br.toHex());out["private_result1"]=st(first.toHex());out["private_error1"]=st(a.toHex());out["private_result2"]=st(last.toHex());out["private_error2"]=st(b.toHex());out["rows"]=all(w);return out;
}
int main(int argc,char**argv){umask(0077);try{require(argc==6,"DB asset-root material receipt private-binary");require(sqlite3_auto_extension(reinterpret_cast<void(*)()>(regTrace))==SQLITE_OK,"trace setup");
    std::string str((std::istreambuf_iterator<char>(std::cin)),{});require(str.size()<=4096,"trusted stage");auto q=QJsonDocument::fromJson(B::fromStdString(str)).object();
    std::cout<<QJsonDocument(execute(argv[1],argv[2],argv[3],argv[4],argv[5],q)).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"O08: "<<e.what()<<"\n";return 2;}}
