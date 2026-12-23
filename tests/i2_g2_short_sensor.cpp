#include "g2_short_sensor.hpp"
#include "bounded_world_observer.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <sys/stat.h>
#include <unistd.h>
#include <iostream>
#include <filesystem>
using namespace short_sensor;
using B=QByteArray;using J=QJsonObject;using A=QJsonArray;
const B report="8066c9f9701a813ab495b3782307763d126fcba727a6f0c41414640d7db3ae2c",meshHash="c77c9d5a2cfeed49c8e7ea48184ec14f2122f58da4fbbcf740d1e48830a1c15a",gaugeHash="343d51540eeb1f1d2866421b5c57c1bc44db98402c561cb698d6da09e20b3e44";
QString str(const B&b){return QString::fromLatin1(b);}
J result(const Measure&m){J j{{"status",int(m.status)},{"mm",mm(m)},{"distinct_ranges",m.unique_distances}};if(m.status==Status::hit)j["metres"]=m.metres;return j;}
void kernelcheck(){const Mesh square{{{.08,-.1,-.1},{.08,.1,-.1},{.08,.1,.1},{.08,-.1,.1}},{{0,1,2},{0,2,3}}};
    Mesh reverse=square;for(auto&f:reverse.faces)std::swap(f[1],f[2]);auto rev=first(reverse,{0,0,0});require(rev.status==Status::hit&&mm(rev)==80&&rev.unique_distances==1,"two-sided geometry depends on handedness");
    auto m=first(square,{0,0,0});require(m.status==Status::hit&&mm(m)==80&&m.unique_distances==1,"shared edge counted twice");
    require(first(square,{.09,0,0}).status==Status::no_hit&&first(square,{-.6,0,0}).status==Status::no_hit,"range cap or positive direction");
    require(first(square,{.08,0,0}).status==Status::unknown,"zero distance is not a safe positive return");
    const Mesh coplanar{{{.05,0,0},{.12,0,0},{.08,0,.05}},{{0,1,2}}};require(first(coplanar,{0,0,0}).status==Status::unknown,"near coplanar beam");
    require(first(coplanar,{0,.001,0}).status==Status::no_hit,"separated parallel plane");}
struct Ticket{B owner,asset,part;int branch,head;double scale;};
struct Local{
    sandbox::History&h;const sandbox::Bore&b;double rawEnd;Ticket allowed;int actual=0;A audits;
    Measure query(Ticket t,int at,int op){
        if(t.owner!=allowed.owner||t.asset!=allowed.asset||t.part!=allowed.part||t.scale!=1||t.branch!=allowed.branch||t.head!=allowed.head||
            h.head()!=183||h.read(t.head).branch!=t.branch||world_observer::branchHead(h,t.branch)!=t.head||op==2)return {Status::deny};
        require(at==0||at==84||at==95||at==110,"unregistered view");
        if(op==1)return {Status::unknown};
        ++actual;auto lo=h.read(t.head),hi=lo;while(lo.state.tick>at){hi=lo;lo=h.read(lo.parent);}if(lo.state.tick==at)hi=lo;
        auto s=h.observe(t.head,at);Vec o=b.pin.points.at(0);o[2]+=s.z/b.scale;for(auto&x:o)x*=b.scale;
        auto m=first(b.body,o);auto center=o;center[2]=s.z;auto longend=o;longend[2]=rawEnd*b.scale+s.z;
        J rec{{"tick",at},{"source_lo",int(lo.id)},{"source_hi",int(hi.id)},{"source_lo_digest",str(lo.digest)},{"source_hi_digest",str(hi.digest)},
            {"z_v_g",A{s.z,s.v,s.g}},{"origin_m",A{o[0],o[1],o[2]}},{"short",result(m)},{"center_height",result(first(b.body,center))},
            {"long_same_xy",result(first(b.body,longend))},{"unrelated_center_to_origin_mm",int(std::floor(1000*std::abs(s.z)+.5))}};audits.append(rec);return m;}
};
struct Receiver{
    QProcess p;int pid;A sent;
    explicit Receiver(const char*exe){p.setProgram(QString::fromStdString(std::filesystem::canonical(exe).string()));p.setWorkingDirectory("/");
        QProcessEnvironment e;e.insert("LC_ALL","C");p.setProcessEnvironment(e);p.start();require(p.waitForStarted(3000),"recipient startup");pid=int(p.processId());require(pid>0&&pid!=getpid(),"process independence");}
    void one(const B&b){require(b.size()==3&&p.write(b)==3&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"wire");B back;
        while(back.size()<3){if(!p.bytesAvailable())require(p.waitForReadyRead(3000),"no recipient acknowledgement");back+=p.read(3-back.size());}
        require(back==b,"different observation received");sent.append(str(b.toHex()));}
    void close(){p.closeWriteChannel();require(p.waitForFinished(3000)&&p.exitCode()==0&&p.exitStatus()==QProcess::NormalExit&&p.readAllStandardOutput().isEmpty(),"recipient did not finish");}
};
J read(const QString&root,const QString&db,const char*exe,bool wrong){
    require(QFileInfo(db).isFile()&&!QFileInfo(db).isSymLink()&&QDir::setCurrent(root),"trusted physical copy or G2 asset root");
    auto items=sandbox::samples();J row;for(auto x:items)if(x.toObject()["id"]=="29-flat-0"){require(row.isEmpty(),"duplicate asset ID");row=x.toObject();}
    require(!row.isEmpty(),"missing registered asset");sandbox::Bore b(row,1,1000);
    require(b.receipt==report&&b.meshHash==meshHash&&b.gaugeHash==gaugeHash&&b.binding==report+"/1/1000"&&b.body.faces.size()==6488&&b.pin.points.size()==98,"frozen asset role or size mismatch");
    Vec v0=b.pin.points.at(0);for(auto&p:b.pin.points)require(p[0]<=v0[0]+1.e-12&&p[2]>=v0[2]-1.e-12,"unauthorized non-outward mount");
    auto original=sandbox::verified("workspace/ed/e4b/29-flat-0/support/candidate/gauge/mesh.obj",gaugeHash);
    std::istringstream io(original.toStdString());auto gauge=layer::parseMesh(io);double origEnd=gauge.points.at(0)[2];
    if(wrong){bool denied=false;try{sandbox::History foreign(db,b.binding,{0,1.15,0,-1});}catch(const std::runtime_error&e){denied=B(e.what())=="world binding mismatch";}
        require(denied,"incompatible source accepted");return {{"wrong_world_binding_rejected",true},{"writer_pid",int(getpid())},{"actor_calls",0}};}
    sandbox::History h(db,b.binding,{0,1.15,0,-1});require(h.head()==183&&h.read(1).digest=="acafcba2340307ecf5f0d2ab8e1c8d8bdc8d550ffeef17245303dffd20df6865","wrong Studio source instance");
    for(int i=1;i<=183;++i){h.read(i);}A cases;
    for(int br:{1,182}){int id=br==1?181:183;Ticket grant{br==1?"observing-A":"observing-B",b.binding,"short-pin.bottom.vertex0/+X",br,id,1};Local L{h,b,origEnd,grant,0,A()};Receiver r(exe);
        for(int at:{0,84,95,110}){r.one(encode(L.query(grant,at,0)));}r.one(encode(L.query(grant,84,1)));
        auto wrongBranch=grant;wrongBranch.branch=br==1?182:1;wrongBranch.head=br==1?183:181;r.one(encode(L.query(wrongBranch,84,0)));
        auto part=grant;part.part="long-clearance-gauge";r.one(encode(L.query(part,84,0)));auto scale=grant;scale.scale=.001;r.one(encode(L.query(scale,84,0)));
        auto source=grant;source.asset="unbound-source";r.one(encode(L.query(source,84,0)));r.one(encode(L.query(grant,84,2)));r.close();
        cases.append(J{{"branch",br},{"branch_head",id},{"branch_head_digest",str(h.read(id).digest)},{"local_projections",L.actual},{"wire",r.sent},{"science",L.audits},{"actor_pid",r.pid}});}
    return {{"writer_pid",int(getpid())},{"source_rows",183},{"global_generation",183},{"asset_binding",str(b.binding)},{"solver_root",str(h.read(1).digest)},{"vertex0_m",A{v0[0],v0[1],v0[2]}},
        {"raw_long_z_m",origEnd},{"sleeve_triangles",int(b.body.faces.size())},{"pin_vertices",int(b.pin.points.size())},{"scope","first positive surface distance, not material/contact/force"},{"branches",cases}};
}
int main(int n,char**a){umask(0077);try{if(n==2&&B(a[1])=="kernel-unit"){kernelcheck();std::cout<<"OK\n";return 0;}
    require(n==5,"mode asset-root work-copy actor");require(B(a[1])=="view"||B(a[1])=="wrong","mode");
    J j=read(QString::fromLocal8Bit(a[2]),QString::fromLocal8Bit(a[3]),a[4],B(a[1])=="wrong");
    std::cout<<QJsonDocument(j).toJson(QJsonDocument::Compact).constData()<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"O05: "<<e.what()<<"\n";return 2;}}
