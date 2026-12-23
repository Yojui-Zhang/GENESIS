#include "branching_mount_world.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
#include <sys/stat.h>
#include <unistd.h>
using namespace fork_world;using J=QJsonObject;using A=QJsonArray;
QString st(const B&b){return QString::fromLatin1(b);}
B b(const J&q,const char*k){return q[k].toString().toLatin1();}
J info(const Ticket&t){return {{"world",st(t.worldId)},{"owner",st(t.actor)},{"body",st(t.bod)},{"session",st(t.sessionId)},{"root",st(t.root)},{"parent_digest",st(t.parentDigest)},{"tag",st(t.tag)},
    {"branch",t.branch},{"generation",t.generation},{"head",t.head},{"tick",t.tick}};}
Ticket parse(const J&q){return {b(q,"world"),b(q,"owner"),b(q,"body"),b(q,"session"),b(q,"root"),b(q,"parent_digest"),b(q,"tag"),q["branch"].toInt(),q["generation"].toInt(),q["head"].toInt(),q["tick"].toInt()};}
bool tracing=false;int inserts=0,fences=0;
int trace(unsigned k,void*,void*,void*x){if(tracing&&k==SQLITE_TRACE_STMT&&x){B s(static_cast<const char*>(x));if(s.startsWith("INSERT INTO history VALUES"))++inserts;if(s.startsWith("-- TRIGGER o9_fence"))++fences;}return 0;}
int regTrace(sqlite3*d,char**,const sqlite3_api_routines*){sqlite3_trace_v2(d,SQLITE_TRACE_STMT,trace,nullptr);return SQLITE_OK;}
struct Wire{int pid;B bytes;};
Wire child(const char*exe,const char*mode,const B&in){
    QProcess p;p.setProgram(QString::fromStdString(std::filesystem::canonical(exe).string()));p.setArguments({QString::fromLatin1(mode)});p.setWorkingDirectory("/");
    QProcessEnvironment e;e.insert("LC_ALL","C");p.setProcessEnvironment(e);p.start();require(p.waitForStarted(3000),"start private actor");int pid=int(p.processId());
    require(pid>0&&pid!=getpid()&&p.write(in)==in.size()&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"write actor wire");p.closeWriteChannel();
    require((p.state()==QProcess::NotRunning||p.waitForFinished(3000))&&p.exitStatus()==QProcess::NormalExit&&p.exitCode()==0,"actor endpoint failed");
    auto r=p.readAllStandardOutput();require(r==in,"private endpoint mismatch");return {pid,r};}
J run(const QString&path,const QString&root,const QString&mat,const QString&geom,const char*exe,const J&q){
    B op=b(q,"command");bool create=op=="init";require((create&&!QFileInfo::exists(path))||(!create&&QFileInfo(path).isFile()&&!QFileInfo(path).isSymLink()),"wrong closed world path");
    if(!create){Connection ro(path,true);auto rd=ro.db();require(scalar(rd,"SELECT count(*) FROM sqlite_master WHERE type='table' AND name IN('history','o9_contract','o9_events')")==3,"foreign or empty research database");
        const auto init=State{0,2.,0.,0.}.bytes();B asset=sandbox::hash(sandbox::Gravity60::prefix()+World::binding()+init);
        Query a(rd,"SELECT parent,branch,state,request,payload,digest FROM history WHERE id=1");
        require(scalar(rd,"SELECT count(*) FROM history")==1&&a.row()&&a.number(0)==0&&a.number(1)==1&&a.blob(2)==init&&a.blob(3)=="root"&&a.blob(4)==asset&&
          a.blob(5)==sandbox::hash(asset+"1/0/1"+init+sandbox::hash("root")+sandbox::hash(asset))&&scalar(rd,"SELECT count(*) FROM o9_contract")==1,"unbound original root or research epoch");}
    const auto g=Geometry::load(root,mat,geom,mount_world::roleSHA,mount_world::matSHA);History h(path,World::binding(),State{0,2.,0.,0.});World w(path,g,h);
    if(create){w.activate();}
    J out{{"writer_pid",int(getpid())},{"mass_kg",g.mass},{"min_local_z",g.minLocal},{"sleeve_zmax",g.sleeveTop},{"root",st(h.read(1).digest)},{"success",true}};
    int port=q["branch"].toInt();B principal=b(q,"principal");
    Fault fault;auto cue=[&](int j){require(j==200||j==-200,"actor cannot receive zero intent");B a(1,char(j<0?1:2));auto r=child(exe,"cue",a);out["actor_pid"]=r.pid;out["private_in"]=st(a.toHex());out["private_out"]=st(r.bytes.toHex());return r.bytes[0]==char(1)?-200:200;};
    try{
        if(op=="init"||op=="inspect"){;}
        else if(op=="legacy"){tracing=true;try{h.submit("fresh-v1-append",1,1,1);}catch(const std::runtime_error&){tracing=false;require(inserts==1&&fences==1,"old writer not fenced by SQL");out["legacy_insert_attempts"]=inserts;out["legacy_trigger_hits"]=fences;throw std::runtime_error("retired v1 append denied");}tracing=false;throw std::runtime_error("OLD AUTHORITY BROKE FENCE");}
        else if(op=="ticket")out["ticket"]=info(w.ticket(port,principal));
        else if(op=="observe"){auto t=parse(q["ticket"].toObject());int count=0;B source;auto data=w.observe(port,principal,t,count,&source);auto r=child(exe,"observe",data);
            out["actor_pid"]=r.pid;out["packet"]=st(data.toHex());out["ack"]=st(r.bytes.toHex());out["actual_projections"]=count;out["source"]=st(source);out["success"]=count==1;}
        else{char kind=op=="act"||op=="fault-act"?'J':op=="fork"?'F':op=="coast"||op=="checkpoint"?'C':'?';require(kind!='?',"unknown command");
            auto t=parse(q["ticket"].toObject());int arg=q["value"].toInt();bool fail=op=="fault-act";
            require((op=="checkpoint"&&port==1&&arg==1)||(op=="coast"&&(port==3||port==4)&&(arg==76||arg==77))||(op=="fork"&&port==1&&arg==0)||(kind=='J'&&(port==3||port==4)),"wrong named operator command/branch/window");
            int i=w.submit(port,principal,t,kind,arg,b(q,"key"),cue,fail?&fault:nullptr);require(!fail,"injected write unexpectedly committed");out["revision"]=i;out["receipt"]=st(w.read(i).receipt);}
    }catch(const std::runtime_error&e){out["success"]=false;out["rejected"]=QString::fromLatin1(e.what());if(op=="fault-act"){A z;for(int x:fault.witness)z.append(x);out["atomic_visibility"]=z;}}
    int gen=w.generation();out["generation"]=gen;out["heads"]=A{w.head(1),w.head(3),w.head(4)};
    if(op=="inspect"){A rows;for(int i=1;i<=gen;++i){auto r=w.read(i);rows.append(A{i,int(r.r.parent),int(r.r.branch),r.r.state.tick,r.r.state.z,r.r.state.v,r.r.state.g,st(r.kind),r.impulse,st(r.r.digest),st(r.receipt)});}out["rows"]=rows;}
    return out;}
int main(int n,char**a){umask(0077);try{require(n==6,"DB asset-root material geometry-receipt actor");require(sqlite3_auto_extension(reinterpret_cast<void(*)()>(regTrace))==SQLITE_OK,"trace setup");
    std::string s((std::istreambuf_iterator<char>(std::cin)),{});require(s.size()<8192,"bounded trusted request");auto q=QJsonDocument::fromJson(B::fromStdString(s)).object();
    std::cout<<QJsonDocument(run(a[1],a[2],a[3],a[4],a[5],q)).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"O09: "<<e.what()<<"\n";return 2;}}
