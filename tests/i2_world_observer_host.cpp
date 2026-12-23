#include "bounded_world_observer.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <filesystem>
#include <iostream>
#include <sys/stat.h>
#include <unistd.h>
namespace {
using namespace world_observer;using sandbox::Query;using sandbox::State;using B=QByteArray;using J=QJsonObject;
namespace fs=std::filesystem;
QString s(const B&v){return QString::fromLatin1(v);}
B b(const J&v,const char*k){return v[k].toString().toLatin1();}
B fileMount(const fs::path&path){return sandbox::hash("I2O01.registered.instance/"+QByteArray::fromStdString(fs::canonical(path).string()));}
void preflight(const fs::path&path,const B&binding,const State&initial){
    require(!fs::is_symlink(path)&&fs::is_regular_file(path)&&fs::file_size(path)>0,"existing registered nonempty file only");
    sqlite3*d=nullptr;int rc=sqlite3_open_v2(path.c_str(),&d,SQLITE_OPEN_READONLY,nullptr);std::unique_ptr<sqlite3,decltype(&sqlite3_close)>h(d,sqlite3_close);
    require(rc==SQLITE_OK&&sqlite3_db_readonly(d,"main")==1,"read-only existing-file preflight");
    Query q(d,"SELECT parent,branch,request,payload FROM history WHERE id=1");require(q.row()&&q.number(0)==0&&q.number(1)==1&&q.blob(2)=="root"&&
        q.blob(3)==sandbox::hash(sandbox::Gravity60::prefix()+binding+initial.bytes()),"unregistered root/asset and initial state");
}
Peer mk(const B&mount,const B&epoch,int role){return {(role?"observer-B":"observer-A"),"gravity-body-1","unsigned-z-ruler-0",mount,epoch,role?5:3};}
J cursor(const Grant&g){return {{"world_root",s(g.root)},{"mount",s(g.peer.mount)},{"generation",int(g.generation)},{"branch",int(g.peer.branch)},
    {"physical_parent",int(g.parent)},{"parent_digest",s(g.stamp)},{"actor",s(g.peer.owner)},{"body",s(g.peer.body)},{"sensor",s(g.peer.sensor)}};}
Grant oldCursor(const J&j,const Peer&peer){Grant g{peer,b(j,"world_root"),b(j,"parent_digest"),j["generation"].toInt(),j["physical_parent"].toInt()};
    require(j["branch"].toInt()==peer.branch&&b(j,"mount")==peer.mount&&b(j,"actor")==peer.owner&&
        b(j,"body")==peer.body&&b(j,"sensor")==peer.sensor,"old trusted cursor changed");return g;}
J prepare(const fs::path&path,const B&binding,const State&i,double sign){
    require(!fs::exists(path)&&!fs::is_symlink(path),"create only distinct authorized world");History h(QString::fromStdString(path.string()),binding,i);
    require(h.submit("baseline",1,1,60)==2&&h.submit("administrator-left",2,2,30,.4*sign)==3&&h.submit("left-clock",3,3,60)==4&&
        h.submit("administrator-right",4,2,30,-1.2*sign)==5,"native administrative fork sequence");
    QJsonArray old;for(int role=0;role<2;++role){auto g=issue(h,mk(fileMount(path),"",role));old.append(cursor(g));}
    require(h.submit("right-clock",5,5,60)==6,"true generation advance");
    return {{"old",old},{"root",s(h.read(1).digest)},{"generation",int(h.head())},{"writer_pid",int(getpid())}};}
J attend(History&h,const Peer&p,const Grant&g,const Grant&other,const Grant&old,const B&retired,const char*exe){
    QProcess proc;proc.setProgram(QString::fromStdString(fs::canonical(exe).string()));proc.setWorkingDirectory("/");
    QProcessEnvironment env;env.insert("LC_ALL","C");proc.setProcessEnvironment(env);proc.start();
    require(proc.waitForStarted(2500),"private observer start");int pid=int(proc.processId());require(pid>0&&pid!=getpid(),"private process");
    Projection api{h,p};QJsonArray frames,reads,receipts;int atClock[17]={42,43,49,49,55,55,55,55,55,55,55,55,55,55,55,55,55};
    for(int j=0;j<17;++j){B req;while(req.size()<4){if(proc.bytesAvailable()==0)require(proc.waitForReadyRead(2000),"request at authorized turn");req+=proc.read(4-req.size());}
        int op=uint8_t(req[0]),selector=uint8_t(req[1]),at=(int(uint8_t(req[2]))<<8)|uint8_t(req[3]);Grant present=g;
        if(selector==1)present=other;
        else if(selector==2){present.peer.branch=other.peer.branch;present.parent=other.parent;present.stamp=other.stamp;}
        else if(selector==3)present.peer.mount=g.peer.mount+"/foreign-instance-with-same-root";
        else if(selector==4)present.stamp=B(64,'0');
        else if(selector==5)present=old;
        else if(selector==6)present.peer.session=retired;
        else if(selector==7)present.peer.sensor="unregistered-sensor";
        else require(selector==0,"unsupported test reference");
        auto n=api.projections;auto r=api.request(present,op,at,atClock[j]);require(r.size()==3&&proc.write(r)==3&&proc.waitForBytesWritten(2000),"single ranged response");
        frames.append(s((req+r).toHex()));reads.append(api.projections-n);
        J evidence=cursor(g);evidence.insert("acquired",at);evidence.insert("delivered_clock",atClock[j]);evidence.insert("status",int(uint8_t(r[0])));
        receipts.append(evidence);}
    proc.closeWriteChannel();require(proc.waitForFinished(2500)&&proc.exitCode()==0&&proc.exitStatus()==QProcess::NormalExit&&proc.readAllStandardOutput().isEmpty(),"observer termination");
    return {{"actor_pid",pid},{"private_7B_exchanges",frames},{"projected",reads},{"outer_authorized_cursor",cursor(g)},{"trusted_receipts",receipts}};}
int run(int n,char**argv){require(n==4,"stage DB actor");std::string p=argv[1];fs::path path(argv[2]);
    std::string input((std::istreambuf_iterator<char>(std::cin)),{});require(input.size()<8192,"request limit");
    J q=QJsonDocument::fromJson(QByteArray::fromStdString(input)).object();B binding=b(q,"binding");double sign=q["side"].toDouble();
    require((sign==1||sign==-1)&&q["z"].isDouble()&&q["v"].isDouble()&&q["g"].isDouble()&&!binding.isEmpty(),"trusted fixture");
    State i{0,q["z"].toDouble(),q["v"].toDouble(),q["g"].toDouble()};J out;
    if(p=="prepare")out=prepare(path,binding,i,sign);
    else{require(p=="view","unsupported stage");preflight(path,binding,i);B mount=fileMount(path);
        History h(QString::fromStdString(path.string()),binding,i);require(h.head()==6,"wrong session epoch");
        const B epoch=QUuid::createUuid().toRfc4122().toHex(),prev=b(q,"previous_epoch");require(epoch.size()==32&&epoch!=prev,"fresh session");
        QJsonArray actors;Peer pa=mk(mount,epoch,0),pb=mk(mount,epoch,1);auto ga=issue(h,pa),gb=issue(h,pb);
        auto old=q["old"].toArray();require(old.size()==2,"missing genuine generation five grants");
        for(int j=0;j<2;++j){const auto&p0=j?pb:pa;Grant gone=oldCursor(old[j].toObject(),p0);
            require(gone.generation==5&&gone.parent==(j?5:4)&&h.read(gone.parent).digest==gone.stamp,"retired cursor provenance");
            actors.append(attend(h,p0,j?gb:ga,j?ga:gb,gone,prev,argv[3]));}
        out=J{{"actors",actors},{"writer_pid",int(getpid())},{"session",s(epoch)},{"generation",int(h.head())}};
    }
    std::cout<<QJsonDocument(out).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;}
}
int main(int n,char**a){umask(0077);try{return run(n,a);}catch(const std::exception&e){std::cerr<<"O01: "<<e.what()<<"\n";return 2;}}
