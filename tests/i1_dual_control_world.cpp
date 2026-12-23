#include "i2_a0_journal.hpp"
#include "dual_control.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
using namespace a0;
struct DualSchedule{
    static bool sample(int t){return t==0||t==2||t==4||t==6;}
    static bool policy(int t){return t==1||t==3||t==5;}
};
struct RO{
    std::unique_ptr<sqlite3,decltype(&sqlite3_close)> h{nullptr,sqlite3_close};
    explicit RO(const fs::path&p){sqlite3*d=nullptr;int v=sqlite3_open_v2(p.c_str(),&d,SQLITE_OPEN_READONLY,nullptr);h.reset(d);require(v==SQLITE_OK&&sqlite3_db_readonly(d,"main")==1,"actual read-only handle");sql(d,"PRAGMA query_only=ON");}
    sqlite3*db()const{return h.get();}
};
B hex(const J&x,const char*k){B v=bytes(word(x,k));B out=B::fromHex(v);require(out.toHex()==v,"invalid private bytes");return out;}
struct Inherited{B name,file,origin,cap;double m;int oldSide;};
Inherited qualified(const fs::path&folder,const fs::path&report,const J&q){
    B root=bytes(word(q,"source"));require(root=="root-01"||root=="root-03"||root=="root-05"||root=="root-07"||root=="root-09"||root=="root-11","unregistered L04 source");
    auto raw=load(report,1048576);require(sandbox::hash(raw)=="96df4a61bd75d94cbde3d6408c4fec8d809cda1a0690695c41a45822e4e581b5","foreign L04 formal report");
    auto r=parse(raw);J match;for(auto v:r["cases"])if(v["root"].asString()==str(root)){require(match.isNull(),"duplicate source root");match=v;}
    require(match.isObject(),"missing registered source");
    auto trueRow=match["trained"]["A"];B file=bytes(word(trueRow,"physical_hash"));B origin=bytes(word(trueRow,"origin"));B g=hex(trueRow,"final_gain");
    auto path=folder/(str(root)+"-A.sqlite");B original=load(path,262144);
    require(sandbox::hash(original)==file,"source DB does not match original formal SHA");
    require(bytes(word(q,"offered_sha"))==file,"untrusted offered source SHA"); // even a plausible shaped capsule is not authority
    RO rd(path);auto db=rd.db();Query meta(db,"SELECT v FROM meta WHERE k='initial'");require(meta.row(),"missing trained actor identity");Config old(parse(meta.blob(0)));
    require(old.initial["actor_id"]=="Learner"&&old.initial["asset_id"]=="A0"&&old.initial["body_id"]=="Slider"&&old.initial["sensor_id"]=="Ruler"&&old.x==0&&old.v==0&&
      old.m==match["true_mass_kg"].asDouble()&&((old.beacon>0?1:-1)==match["true_side"].asInt()),"wrong source physical identity");
    Query seal(db,"SELECT parent_chain,raw,command,snapshot,frozen,digest FROM l04_training WHERE tick=5");require(seal.row(),"no completed genuine t5 receipt");
    auto e=head(db);require(e.tick==5&&e.chain==seal.blob(0)&&seal.blob(1).size()==16&&seal.blob(2).isEmpty()&&seal.blob(3).size()==48&&seal.blob(4)==seal.blob(3).left(34)&&seal.blob(4)==g&&seal.blob(5)==origin&&
        H({"L04.train.1",u32(5),seal.blob(0),seal.blob(1),seal.blob(2),seal.blob(3),seal.blob(4)})==origin,"source private freeze not original bound receipt");
    active_gain::G c{};require(g.size()==34,"bad source gain size");std::memcpy(c.data(),g.constData(),34);require(active_gain::valid(c)&&c[32]==(old.beacon>0?2:1),"source signed gain not certified");
    // No mutation, no source policy process and no source historical tape reaches the new actor.
    require(load(path,262144)==original,"source changed during read-only validation");return {root,file,origin,g,old.m,old.beacon>0?1:-1};}
B transfer(const Inherited&src,bool retain){
    if(retain)return src.cap;
    active_gain::G c{};std::memcpy(c.data(),src.cap.constData(),34);double lo=c[32]==2?active_gain::real(c.data()+16):-active_gain::real(c.data()+8);
    double hi=c[32]==2?active_gain::real(c.data()+24):-active_gain::real(c.data());active_gain::put(c.data(),-hi);active_gain::put(c.data()+8,-lo);active_gain::put(c.data()+16,lo);active_gain::put(c.data()+24,hi);c[32]=3;
    require(active_gain::valid(c),"bad erased sign capsule");return B(reinterpret_cast<const char*>(c.data()),34);}
struct Proc{
    QProcess p;int pid;
    Proc(const fs::path&exe,const B&method){p.setProgram(QString::fromStdString(fs::canonical(exe).string()));p.setArguments({QString::fromLatin1(method)});p.setWorkingDirectory("/");
        QProcessEnvironment e;e.insert("LC_ALL","C");p.setProcessEnvironment(e);p.start();require(p.waitForStarted(3000),"private endpoint startup");pid=int(p.processId());require(pid>0&&pid!=getpid(),"no true policy process");}
    B one(const B&data,int n){require(p.write(data)==data.size()&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"private IPC send");B got;while(got.size()<n){if(!p.bytesAvailable())require(p.waitForReadyRead(3000),"private IPC response");got+=p.read(n-got.size());}return got;}
    void done(){p.closeWriteChannel();require((p.state()==QProcess::NotRunning||p.waitForFinished(3000))&&p.exitStatus()==QProcess::NormalExit&&p.exitCode()==0&&p.readAllStandardOutput().isEmpty(),"private process terminal");}
};
struct Prepared{
    int tick=0,force=0;B chain,raw,actual,cmd,cap,reply;
    J intent()const{J v;v["parent_chain"]=str(chain);v["wire"]=str(raw.toHex());v["command"]=str(cmd.toHex());v["snapshot_sha"]=str(sandbox::hash(cap));return v;}
    B receipt(const B&origin)const{return H({"L05.private.1",origin,u32(tick),chain,raw,actual,cmd,cap,reply});}
};
struct Ep{
    Inherited src;B transferred,kind;Prepared ready;
    Ep(const Inherited&source,const B&value,const B&mode):src(source),transferred(value),kind(mode){}
    B registration()const{return H({"L05.inherit.1",src.name,src.file,src.origin,src.cap,transferred,kind});}
    void start(sqlite3*d,const Config&,const Event&){Query q(d,"PRAGMA page_size");require(q.row()&&q.number(0)<=4096,"page bound");{Query p(d,"PRAGMA max_page_count=64");require(p.row()&&p.number(0)==64,"page limit");}
        sql(d,"CREATE TABLE l05_origin(id INTEGER PRIMARY KEY,source BLOB NOT NULL,file_sha BLOB NOT NULL,source_digest BLOB NOT NULL,old_cap BLOB NOT NULL,transferred BLOB NOT NULL,method BLOB NOT NULL,digest BLOB NOT NULL);"
              "CREATE TABLE l05_private(tick INTEGER PRIMARY KEY,parent BLOB NOT NULL,raw BLOB NOT NULL,actor_input BLOB NOT NULL,command BLOB NOT NULL,state BLOB NOT NULL,reply BLOB NOT NULL,receipt BLOB NOT NULL);");
        Query x(d,"INSERT INTO l05_origin VALUES(1,?,?,?,?,?,?,?)");x.bind(1,src.name);x.bind(2,src.file);x.bind(3,src.origin);x.bind(4,src.cap);x.bind(5,transferred);x.bind(6,kind);x.bind(7,registration());x.row();}
    void verify(sqlite3*d,const Config&,const Event&e){require(count(d)==1&&e.tick==0,"must be new authorized L05 root");}
    void forecast(sqlite3*d,const Config&,const Event&e,const B&wire,int motor){
        require(ready.tick==e.tick&&ready.chain==e.chain&&ready.raw==wire&&ready.force==motor&&ready.cap.size()==64&&ready.actual.size()==(e.tick==1?52:16),"unbound cached goal-policy proposal");
        Query q(d,"INSERT INTO l05_private VALUES(?,?,?,?,?,?,?,?)");q.bind(1,e.tick);q.bind(2,e.chain);q.bind(3,wire);q.bind(4,ready.actual);q.bind(5,ready.cmd);q.bind(6,ready.cap);
        q.bind(7,ready.reply);q.bind(8,ready.receipt(registration()));q.row();}
    B invoke(sqlite3*d,const Config&,const Event&e,const B&wire,const J&intent){
        require(e.tick==ready.tick&&e.chain==ready.chain&&wire==ready.raw&&intent==ready.intent()&&ready.force!=0,"not a legitimate sealed nonzero proposal");
        Query q(d,"SELECT receipt,command,state FROM l05_private WHERE tick=?");q.bind(1,e.tick);require(q.row()&&q.blob(0)==ready.receipt(registration())&&q.blob(1)==ready.cmd&&q.blob(2)==ready.cap,"proposal not sealed");return ready.cmd;}
    void append(sqlite3*d,const Config&,const Event&prev,const Event&next,bool policy){if(prev.tick==ready.tick&&ready.tick>0&&ready.tick<=5){
        require(prev.chain==ready.chain&&next.force==ready.force&&policy==(ready.force!=0),"no-action/actual policy did not match completed proposal");
        if(policy)require(next.wi==ready.raw.toHex()&&next.wo==ready.cmd.toHex(),"wrong physical policy wire");
        else require(next.wi.isEmpty()&&next.wo.isEmpty(),"zero force should be true clock coast");
        Query q(d,"SELECT receipt FROM l05_private WHERE tick=?");q.bind(1,ready.tick);require(q.row()&&q.blob(0)==ready.receipt(registration()),"missing zero/nonzero decision receipt");
    }else require(!policy,"unsealed actor advance");}
    void privateAppend(sqlite3*,const Config&,const Event&,const J&,const B&){throw std::runtime_error("other private append unavailable");}
};
using World=I2Journal<Ep,DualSchedule>;
J binding(const Config&c){J r;for(auto k:{"actor_id","asset_id","body_id","sensor_id"})r[k]=c.initial[k];return r;}
J step(World&j,const Config&c,int tick,int force,const J&intent=J()){
    J op=binding(c);op["op"]="step";op["mode"]=force==0?"coast":"policy";op["principal"]=force==0?"clock":"actor";
    op["request_id"]="step-"+std::to_string(tick);op["parent"]=tick+1;op["unit"]="mN";if(force){op["i2_intent"]=intent;}
    auto r=j.execute("L05",tick,op);require(r["status"]=="OK"&&r["after"]["tick"].asInt()==tick+1,"native step rejected");return r;
}
J read(World&j,const Config&c,int tick){J op=binding(c);op["op"]="sense";op["at"]=tick-1;auto r=j.execute("L05",tick,op);
    require(r["status"]=="OK"&&r["after"]["tick"].asInt()==tick&&r["receipt"]["available_tick"].asInt()==tick,"not a legal delayed observation");return r;}
J run(const fs::path&p,const fs::path&exe,const Inherited&src,const J&q){
    B kind=bytes(word(q,"method"));require(kind.size()==1&&dual_control::mode(kind[0]),"unknown trial arm");int side=integer(q,"side"),goal=integer(q,"goal");double d=q["distance_mm"].asDouble();
    bool retain=kind=="S";require((side==1||side==-1)&&(retain?src.oldSide==side:src.oldSide==1)&&d>0&&d<3000&&goal>=0&&goal<=3000&&!fs::exists(p),"unauthorized mass/side/source/new world");
    auto g=transfer(src,retain);J conf;conf["actor_id"]="Learner";conf["asset_id"]="A0";conf["body_id"]="Slider";conf["sensor_id"]="Ruler";conf["mass_kg"]=src.m;conf["x_m"]=0.;conf["v_m_s"]=0.;conf["beacon_x_m"]=side*d/1000.;conf["occluded_ticks"]=J(Json::arrayValue);
    if(kind=="M"){conf["occluded_ticks"].append(2);}Config c(conf);Ep ep(src,g,kind);World j(c,p,ep,false);Proc actor(exe,kind);
    J out;out["writer_pid"]=int(getpid());out["actor_pid"]=actor.pid;out["source"]=str(src.name);out["source_sha"]=str(src.file);out["source_receipt"]=str(src.origin);out["source_binding"]=str(ep.registration());out["transferred"]=str(g.toHex());out["method"]=str(kind);
    out["ops"]=J(Json::arrayValue);out["private"]=J(Json::arrayValue);out["source_mass_kg"]=src.m;out["config"]=c.initial;
    int effort=0;
    for(int tick:{1,3,5,7}){
        out["ops"].append(step(j,c,tick-1,0));auto s=read(j,c,tick);Prepared z;z.tick=tick;z.chain=bytes(word(s["after"],"event_sha256"));z.raw=hex(s["receipt"],"wire_hex");
        require(z.raw.size()==16&&i32(z.raw.constData())==tick-1&&i32(z.raw.constData()+4)==tick,"invalid local delivery");z.actual=tick==1?g+B(1,char(goal>>8))+B(1,char(goal))+z.raw:z.raw;
        z.reply=actor.one(z.actual,tick==7?66:68);z.cmd=z.reply.left(tick==7?2:4);z.cap=z.reply.mid(tick==7?2:4);z.force=tick==7?0:i32(z.cmd.constData());
        require(z.cap.size()==64&&uint8_t(z.cap[50])==tick/2+1&&std::abs(z.force)<=128,"actor state/force outside prereg");
        effort+=std::abs(z.force);require(effort<=250,"absolute impulse budget exceeded");ep.ready=z;j.sealForecast(tick,z.force,true);
        {RO w(p);auto t=head(w.db());require(t.tick==tick&&t.chain==z.chain&&count(w.db())==tick+1,"future physical effect before immutable proposal");
            Query v(w.db(),"SELECT parent,raw,actor_input,command,state,reply,receipt FROM l05_private WHERE tick=?");v.bind(1,tick);require(v.row()&&v.blob(0)==z.chain&&v.blob(1)==z.raw&&v.blob(2)==z.actual&&v.blob(3)==z.cmd&&v.blob(4)==z.cap&&v.blob(5)==z.reply&&v.blob(6)==z.receipt(ep.registration()),"independent pre-action receipt missing");}
        J e;e["tick"]=tick;e["raw"]=str(z.raw.toHex());e["actor_input"]=str(z.actual.toHex());e["actor_reply"]=str(z.reply.toHex());e["parent"]=str(z.chain);e["receipt"]=str(z.receipt(ep.registration()));e["read"]=s["receipt"];out["private"].append(e);
        if(tick<7)out["ops"].append(step(j,c,tick,z.force,z.intent()));
    }
    actor.done();J op;op["op"]="replay";require(j.execute("L05",100,op)["status"]=="OK","original replay failure");return out;
}
int main(int n,char**a){umask(0077);try{
    require(n==6,"mode freshDB actor registered-source-folder public-L04-receipt");std::string data((std::istreambuf_iterator<char>(std::cin)),{});require(data.size()<4096,"bounded trusted request");J q=parse(bytes(data));fs::path p=a[2];std::string mode(a[1]);J r;
#ifdef L05_DISJOINT_UNIT
    if(mode=="unit"){active_gain::G k{};active_gain::put(k.data()+16,.35);active_gain::put(k.data()+24,.38);k[32]=2;k[33]=1;
        Inherited source{"unit-only","unit-file","unit-receipt",B(reinterpret_cast<const char*>(k.data()),34),2.75,1};
        require(q["method"]=="A"&&q["side"].asInt()==1&&q["distance_mm"].asDouble()==1100.&&q["goal"].asInt()==1090,"disjoint unit only");r=run(p,a[3],source,q);}
    else
#endif
    if(mode=="reject"){require(!fs::exists(p),"rejection must precede new root");bool ok=false;try{qualified(a[4],a[5],q);}catch(const std::runtime_error&e){ok=B(e.what())=="untrusted offered source SHA";}
        require(ok&&!fs::exists(p),"expected source rejection not observed");r["writer_pid"]=int(getpid());r["rejected_before_root"]=true;}
    else {require(mode=="run","unregistered trial mode");auto source=qualified(a[4],a[5],q);r=run(p,a[3],source,q);}
    std::cout<<compact(r).constData()<<"\n";return 0;
}catch(const Reject&e){std::cerr<<"L05 gate "<<e.code<<"\n";return 2;}catch(const std::exception&e){std::cerr<<"L05 "<<e.what()<<"\n";return 2;}}
