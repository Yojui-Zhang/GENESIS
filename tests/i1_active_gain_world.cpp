#include "i2_a0_journal.hpp"
#include "active_gain.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
using namespace a0;
using active_gain::C;using active_gain::G;using active_gain::P;
struct Proc{
    QProcess p;int pid;
    Proc(const fs::path&exe,const B&mode){p.setProgram(QString::fromStdString(fs::canonical(exe).string()));p.setArguments({QString::fromLatin1(mode)});p.setWorkingDirectory("/");
        QProcessEnvironment e;e.insert("LC_ALL","C");p.setProcessEnvironment(e);p.start();require(p.waitForStarted(3000),"private process start");pid=int(p.processId());require(pid>0&&pid!=getpid(),"actor not separate PID");}
    B exchange(const B&input,int size){require(p.write(input)==input.size()&&(!p.bytesToWrite()||p.waitForBytesWritten(3000)),"actor send");B ret;while(ret.size()<size){if(!p.bytesAvailable())require(p.waitForReadyRead(3000),"actor response");ret+=p.read(size-ret.size());}return ret;}
    void finish(){p.closeWriteChannel();require((p.state()==QProcess::NotRunning||p.waitForFinished(3000))&&p.exitCode()==0&&p.exitStatus()==QProcess::NormalExit&&p.readAllStandardOutput().isEmpty(),"actor exit");}
};
B hex(const J&x,const char*k){auto v=bytes(word(x,k));auto a=B::fromHex(v);require(a.toHex()==v,"malformed private hex");return a;}
B fnum(int j){return u32(uint32_t(j));}
struct Prepared{
    int tick=0,force=0;B raw,chain,snapshot,command,frozen;
    J intent()const{J x;x["parent_chain"]=str(chain);x["source_wire"]=str(raw.toHex());x["proposal"]=str(command.toHex());x["snapshot_sha"]=str(sandbox::hash(snapshot));return x;}
    B digest()const{return H({"L04.train.1",fnum(tick),chain,raw,command,snapshot,frozen});}
};
struct Forecast{
    B method,cap,origin,pairRaw,pairSource,reply;
    B digest(const B&parent,int motor)const{return H({"L04.prediction.1",method,parent,fnum(motor),pairSource,origin,cap,pairRaw,reply});}
};
struct Endpoint{
    bool training=false;Prepared item;std::array<Forecast,3> preds{};B testParent,expectedRaw;int testMotor=0;
    explicit Endpoint(bool t):training(t){}
    void start(sqlite3*d,const Config&,const Event&){
        {Query q(d,"PRAGMA page_size");require(q.row()&&q.number(0)<=4096,"L04 page size cap");Query p(d,"PRAGMA max_page_count=64");require(p.row()&&p.number(0)==64,"L04 closed-file bound");}
        sql(d,"CREATE TABLE l04_training(tick INTEGER PRIMARY KEY,parent_chain BLOB NOT NULL,raw BLOB NOT NULL,command BLOB NOT NULL,snapshot BLOB NOT NULL,frozen BLOB NOT NULL,digest BLOB NOT NULL);"
              "CREATE TABLE l04_predictions(method BLOB PRIMARY KEY,parent_chain BLOB NOT NULL,motor INTEGER NOT NULL,pair_sources BLOB NOT NULL,pair_raw BLOB NOT NULL,origin BLOB NOT NULL,cap BLOB NOT NULL,prediction BLOB NOT NULL,digest BLOB NOT NULL);");}
    void verify(sqlite3*d,const Config&,const Event&e){require(e.tick==0&&count(d)==1,"fresh L04 physical world required");}
    void forecast(sqlite3*d,const Config&,const Event&e,const B&wire,int motor){
        if(training){
            require(item.tick==e.tick&&e.chain==item.chain&&wire==item.raw&&motor==item.force&&item.snapshot.size()==48&&
              (e.tick==5?item.command.isEmpty()&&item.frozen.size()==34:item.command.size()==4&&item.frozen.isEmpty()),"unbound cached training IPC");
            Query q(d,"INSERT INTO l04_training VALUES(?,?,?,?,?,?,?)");q.bind(1,e.tick);q.bind(2,e.chain);q.bind(3,wire);q.bind(4,item.command.isEmpty()?B("",0):item.command);q.bind(5,item.snapshot);
            q.bind(6,item.frozen.isEmpty()?B("",0):item.frozen);q.bind(7,item.digest());q.row();
        }else{require(e.tick==1&&e.chain==testParent&&wire==expectedRaw&&motor==testMotor,"test proposal not built for actual heldout head");
            for(auto&f:preds){require(f.method.size()==1&&f.cap.size()==34&&f.pairRaw.size()==32&&f.pairSource.size()==64&&f.origin.size()==64&&f.reply.size()==73,"bad cached paired prevision");
                Query q(d,"INSERT INTO l04_predictions VALUES(?,?,?,?,?,?,?,?,?)");q.bind(1,f.method);q.bind(2,e.chain);q.bind(3,motor);q.bind(4,f.pairSource);q.bind(5,f.pairRaw);q.bind(6,f.origin);q.bind(7,f.cap);q.bind(8,f.reply);q.bind(9,f.digest(e.chain,motor));q.row();}}
    }
    B invoke(sqlite3*d,const Config&,const Event&e,const B&wire,const J&intent){
        require(training&&e.tick<5&&e.tick==item.tick&&item.chain==e.chain&&item.raw==wire&&intent==item.intent(),"proposal must be sealed outside transaction");
        Query q(d,"SELECT parent_chain,raw,command,snapshot,digest FROM l04_training WHERE tick=?");q.bind(1,e.tick);
        require(q.row()&&q.blob(0)==e.chain&&q.blob(1)==wire&&q.blob(2)==item.command&&q.blob(3)==item.snapshot&&q.blob(4)==item.digest(),"no presealed matching proposal");return item.command;}
    void append(sqlite3*,const Config&,const Event&,const Event&e,bool pol){if(pol)require(training&&e.force==item.force&&e.wi==item.raw.toHex()&&e.wo==item.command.toHex(),"wrong committed self-action");}
    void privateAppend(sqlite3*,const Config&,const Event&,const J&,const B&){throw std::runtime_error("other private append unavailable");}
};
using Journal=I2Journal<Endpoint,EarlyA0Schedule>;
J bind(const Config&c){J j;for(auto k:{"actor_id","asset_id","body_id","sensor_id"})j[k]=c.initial[k];return j;}
struct RO{
    std::unique_ptr<sqlite3,decltype(&sqlite3_close)> h{nullptr,sqlite3_close};
    explicit RO(const fs::path&p){sqlite3*d=nullptr;int v=sqlite3_open_v2(p.c_str(),&d,SQLITE_OPEN_READONLY,nullptr);h.reset(d);require(v==SQLITE_OK&&sqlite3_db_readonly(d,"main")==1,"external read-only witness");sql(d,"PRAGMA query_only=ON");}
    sqlite3* db()const{return h.get();}
};
J step(Journal&j,const Config&c,int tick,const char*mode,int force,const J&intent=J()){
    J op=bind(c);op["op"]="step";op["mode"]=mode;op["principal"]=std::string(mode)=="policy"?"actor":std::string(mode)=="control"?"test":"clock";
    op["request_id"]="step-"+std::to_string(tick);op["parent"]=tick+1;op["unit"]="mN";
    if(std::string(mode)=="control"){op["force_mN"]=force;}
    if(std::string(mode)=="policy"){op["i2_intent"]=intent;}
    auto r=j.execute("trial",tick,op);require(r["status"]=="OK"&&r["after"]["tick"].asInt()==tick+1,"original step rejected");return r;}
J sense(Journal&j,const Config&c,int at,int now){J op=bind(c);op["op"]="sense";op["at"]=at;auto r=j.execute("trial",now,op);
    require(r["status"]=="OK"&&r["after"]["tick"].asInt()==now&&r["receipt"]["available_tick"].asInt()==at+1,"illegal local sensor delivery");return r;}
struct Source{B chain,wire;J info;};Source get(Journal&j,const Config&c,int tick){auto r=sense(j,c,tick-1,tick);B raw=hex(r["receipt"],"wire_hex");require(raw.size()==16&&i32(raw.constData())==tick-1&&i32(raw.constData()+4)==tick,"wrong local sensor wire");return {bytes(word(r["after"],"event_sha256")),raw,r};}
void replay(Journal&j){J op;op["op"]="replay";require(j.execute("trial",100,op)["status"]=="OK","original replay failure");}
J training(const fs::path&path,const fs::path&exe,const J&q){
    Config c(q["config"]);B method=bytes(word(q,"method"));require(method.size()==1&&B("APN").contains(method),"unknown arm");
    Endpoint ep(true);Journal j(c,path,ep,false);Proc actor(exe,method);
    J out;out["writer_pid"]=int(getpid());out["actor_pid"]=actor.pid;out["method"]=str(method);out["ops"]=J(Json::arrayValue);out["proposals"]=J(Json::arrayValue);
    for(int tick:{1,3,5}){
        out["ops"].append(step(j,c,tick-1,"coast",0));
        auto src=get(j,c,tick);auto answer=actor.exchange(src.wire,tick==5?82:52);Prepared p;p.tick=tick;p.chain=src.chain;p.raw=src.wire;
        if(tick==5){p.force=0;p.frozen=answer.left(34);p.snapshot=answer.mid(34);require(p.frozen==p.snapshot.left(34),"frozen gain not actor state");}
        else{p.snapshot=answer.mid(4);p.command=answer.left(4);p.force=i32(p.command.constData());require(tick==1?p.force==8:(p.force==400||p.force==-400),"actor proposed illegal training force");}
        require(p.snapshot.size()==48&&uint8_t(p.snapshot[34])==tick/2+1,"private capsule count");ep.item=p;
        // Actor generation completed before this transaction. Only cached IPC records are committed.
        j.sealForecast(tick,p.force,true);
        {RO ro(path);auto d=ro.db();auto e=head(d);require(e.tick==tick&&e.chain==p.chain&&count(d)==tick+1,"future physical effect before cached training proposal");
            Query z(d,"SELECT raw,command,snapshot,frozen,digest FROM l04_training WHERE tick=?");z.bind(1,tick);
            require(z.row()&&z.blob(0)==p.raw&&z.blob(1)==p.command&&z.blob(2)==p.snapshot&&z.blob(3)==p.frozen&&z.blob(4)==p.digest(),"external pre-proposal receipt missing");}
        J r;r["tick"]=tick;r["force_mN"]=p.force;r["raw"]=str(p.raw.toHex());r["actor_wire_reply"]=str(answer.toHex());r["receipt"]=str(p.digest());r["parent"]=str(p.chain);r["sense"]=src.info;out["proposals"].append(r);
        if(tick<5)out["ops"].append(step(j,c,tick,"policy",p.force,p.intent()));
        else out["frozen"]=str(p.frozen.toHex());
    }
    actor.finish();replay(j);return out;
}
J testing(const fs::path&stem,const fs::path&exe,const J&q){
    auto p1=fs::path(stem.string()+"-plus.sqlite"),p2=fs::path(stem.string()+"-minus.sqlite");Config a(q["plus_config"]),b(q["minus_config"]);
    Endpoint ea(false),eb(false);Journal j1(a,p1,ea,false),j2(b,p2,eb,false);
    J out;out["writer_pid"]=int(getpid());out["plus_ops"]=J(Json::arrayValue);out["minus_ops"]=J(Json::arrayValue);out["actors"]=J(Json::arrayValue);
    out["plus_ops"].append(step(j1,a,0,"coast",0));out["minus_ops"].append(step(j2,b,0,"coast",0));auto x=get(j1,a,1),y=get(j2,b,1);
    require(x.wire.size()==16&&y.wire.size()==16&&i32(x.wire.constData()+8)==1600&&i32(y.wire.constData()+8)==1600,"invalid new heldout anchor");B frames=x.wire+y.wire;
    // Tie the two actual new physical parents and both legal anchors. Source digest stays on the trusted side.
    B source=H({"L04.test-pair.1",x.chain,y.chain,x.wire,y.wire});const auto& caps=q["caps"];require(caps.isArray()&&caps.size()==3,"three frozen methods required");
    for(int k=0;k<3;++k){B m(1,"APN"[k]);auto g=hex(caps[k],"gain");B origin=bytes(word(caps[k],"origin"));require(bytes(word(caps[k],"method"))==m&&g.size()==34&&origin.size()==64,"wrong authorized gain transfer");
        Proc predictor(exe,"predict");auto r=predictor.exchange(g+frames,73);predictor.finish();Forecast f{m,g,origin,frames,source,r};ea.preds[k]=eb.preds[k]=f;
        J d;d["method"]=str(m);d["pid"]=predictor.pid;d["origin"]=str(origin);d["input"]=str((g+frames).toHex());d["output"]=str(r.toHex());out["actors"].append(d);}
    ea.testParent=x.chain;eb.testParent=y.chain;ea.expectedRaw=x.wire;eb.expectedRaw=y.wire;ea.testMotor=1600;eb.testMotor=-1600;
    // Separate, actual private transactions for both branches. Proposals already generated outside the writer.
    j1.sealForecast(1,1600,true);j2.sealForecast(1,-1600,true);
    {RO plus(p1),minus(p2);auto see=[&](sqlite3*d,const std::array<Forecast,3>&preds,const B&parent,int motor){
        require(count(d)==2&&head(d).tick==1&&head(d).chain==parent,"test effect existed before all predictions");
        for(auto&f:preds){Query v(d,"SELECT parent_chain,motor,pair_sources,pair_raw,origin,cap,prediction,digest FROM l04_predictions WHERE method=?");v.bind(1,f.method);
            require(v.row()&&v.blob(0)==parent&&v.number(1)==motor&&v.blob(2)==source&&v.blob(3)==frames&&v.blob(4)==f.origin&&v.blob(5)==f.cap&&v.blob(6)==f.reply&&v.blob(7)==f.digest(parent,motor),"missing immutable test prediction");}
        return 3;};
        J witness(Json::arrayValue);witness.append(see(plus.db(),ea.preds,x.chain,1600));witness.append(see(minus.db(),eb.preds,y.chain,-1600));witness.append(count(plus.db()));witness.append(count(minus.db()));out["external_barrier"]=witness;}
    // The first force in either root occurs only after BOTH complete RO witnesses returned.
    out["plus_ops"].append(step(j1,a,1,"control",1600));out["minus_ops"].append(step(j2,b,1,"control",-1600));
    out["plus_ops"].append(step(j1,a,2,"coast",0));out["minus_ops"].append(step(j2,b,2,"coast",0));
    out["plus_result"]=get(j1,a,3).info;out["minus_result"]=get(j2,b,3).info;out["pair_source"]=str(source);replay(j1);replay(j2);return out;
}
int main(int n,char**a){umask(0077);try{require(n==4,"stage newDB-or-stem private-executable");std::string data((std::istreambuf_iterator<char>(std::cin)),{});require(data.size()<8192,"request bound");
    auto q=parse(bytes(data));auto out=std::string(a[1])=="train"?training(a[2],a[3],q):std::string(a[1])=="test"?testing(a[2],a[3],q):throw std::runtime_error("unknown stage");
    std::cout<<compact(out).constData()<<"\n";return 0;
}catch(const Reject&e){std::cerr<<"L04 gate "<<e.code<<"\n";return 2;}catch(const std::exception&e){std::cerr<<"L04 "<<e.what()<<"\n";return 2;}}
