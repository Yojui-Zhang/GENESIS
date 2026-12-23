#include "i2_a0_journal.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
namespace {
using namespace a0;
constexpr int width=14;
struct Entry{B cap,tag;};
struct Port{
    fs::path binary;B runtime,parent,staged,from,input;int price=0,mode=0,method=0;
    J calls{Json::arrayValue};
    explicit Port(const char* path):binary(fs::canonical(path)),runtime(sandbox::hash(load(binary,8U<<20))){}
    B scope(const Config&c)const{return H({"E02.A0.private.v1",c.material,bytes(word(c.initial,"actor_id")),runtime});}
    B tag(const Config&c,const Event&e,int stage,const B& upstream,const B& source,const B& cap)const{
        return H({"E02.checkpoint.v1",scope(c),e.chain,u32(e.rev),u32(e.parent),u32(e.tick),u32(stage),upstream,source,cap});}
    Entry get(sqlite3*d,const Config&c,const Event&e,int type)const{
        Query q(d,"SELECT owner,scope,event,upstream,source,capsule,tag FROM e02_private WHERE revision=? AND stage=?");
        q.bind(1,qint64(e.rev));q.bind(2,qint64(type));require(q.row(),"missing E02 exact private parent");
        B cap=q.blob(5),t=q.blob(6);require(q.blob(0)==bytes(word(c.initial,"actor_id"))&&q.blob(1)==scope(c)
            &&q.blob(2)==e.chain&&cap.size()==width&&q.blob(4).size()==64&&
            tag(c,e,type,q.blob(3),q.blob(4),cap)==t,"E02 checkpoint binding");
        if(type>0)require(q.blob(3)==get(d,c,e,type-1).tag,"E02 private source conflict");
        return {cap,t};}
    void put(sqlite3*d,const Config&c,const Event&e,int type,const B& up,const B& source,const B& cap)const{
        require(cap.size()==width&&source.size()==64,"checkpoint size");
        Query q(d,"INSERT INTO e02_private VALUES(?,?,?,?,?,?,?,?,?)");q.bind(1,qint64(e.rev));q.bind(2,qint64(type));
        q.bind(3,bytes(word(c.initial,"actor_id")));q.bind(4,scope(c));q.bind(5,e.chain);q.bind(6,up);
        q.bind(7,source);q.bind(8,cap);q.bind(9,tag(c,e,type,up,source,cap));q.row();}
    void start(sqlite3*d,const Config&c,const Event&e)const{
        sql(d,"CREATE TABLE e02_private(revision INTEGER NOT NULL,stage INTEGER NOT NULL,owner BLOB NOT NULL,scope BLOB NOT NULL,event BLOB NOT NULL,upstream BLOB NOT NULL,source BLOB NOT NULL,capsule BLOB NOT NULL,tag BLOB NOT NULL,PRIMARY KEY(revision,stage))");
        gate((price==10||price==110)&&mode>=0&&mode<=2,"BAD_PUBLIC_OFFER");
        B cap(width,'\0');cap[12]=char(price);cap[13]=char(mode);put(d,c,e,0,B("genesis"),H({"published.offer",cap.right(2)}),cap);}
    B verify(sqlite3*d,const Config&c,const Event&e)const{return get(d,c,e,0).cap;}
    B exchange(const B&p){
        QProcess child;child.setProgram(QString::fromStdString(binary.string()));child.setWorkingDirectory("/");
        QProcessEnvironment env;env.insert("LC_ALL","C");child.setProcessEnvironment(env);child.start();
        require(child.waitForStarted(3000),"actor start");int pid=int(child.processId());require(pid>0&&pid!=getpid(),"separate actor");
        require(child.write(p)==p.size(),"actor write");child.closeWriteChannel();
        require(child.waitForFinished(3000)&&child.exitStatus()==QProcess::NormalExit&&child.exitCode()==0,"typed actor failed");
        B a=child.readAllStandardOutput();require(a.size()==19,"typed reply");J j;j["pid"]=pid;j["wire"]=str(p.toHex());
        j["reply"]=str(a.toHex());calls.append(j);staged=a.mid(4,width);input=sandbox::hash(p);return a.left(4);}
    J intent(const Config&c,const std::string&owner,int tick)const{
        J o;o["schema"]="E02.physical.v1";o["owner"]=owner;o["actor_runtime"]=str(runtime);o["scope"]=str(scope(c));
        o["parent"]=str(parent);o["method"]=tick==5?method:0;return o;}
    B invoke(sqlite3*d,const Config&c,const Event&e,const B& local,const J&actual){
        fields(actual,{"schema","owner","actor_runtime","scope","parent","method"});
        gate(word(actual,"schema")=="E02.physical.v1"&&word(actual,"owner")==word(c.initial,"actor_id")
            &&bytes(word(actual,"parent"))==e.chain&&bytes(word(actual,"actor_runtime"))==runtime
            &&bytes(word(actual,"scope"))==scope(c),"BAD_E02_BOUND_INTENT");
        int arm=integer(actual,"method");gate(arm>=0&&arm<=3&&(e.tick==5||arm==0),"BAD_E02_METHOD");
        auto prior=get(d,c,e,e.tick==5?2:0);from=prior.tag;
        if(e.tick==5)return exchange(B("F",1)+prior.cap+B(1,char(arm)));  // NO A0 audit measurement here.
        require(local.size()==16&&(e.tick==1||e.tick==3),"scheduled private range");
        return exchange(B("A",1)+prior.cap+local);}
    void append(sqlite3*d,const Config&c,const Event&prev,const Event&e,bool policy){
        auto prior=get(d,c,prev,0);put(d,c,e,0,policy?from:prior.tag,
            policy?input:H({"coast",prior.tag}),policy?staged:prior.cap);}
    void privateAppend(sqlite3*d,const Config&c,const Event&e,const J&o,const B&raw){
        const bool teaching=word(o,"phase")=="teach";int kind=teaching?2:1;
        {Query q(d,"SELECT count(*) FROM e02_private WHERE revision=? AND stage=?");
         q.bind(1,qint64(e.rev));q.bind(2,qint64(kind));require(q.row(),"phase index");gate(q.number(0)==0,"DUPLICATE_PRIVATE_STAGE");}
        auto old=get(d,c,e,kind-1);B p;
        if(teaching){int g=integer(o,"goal_mm");gate(g>=0&&g<=3000&&raw.isEmpty(),"BAD_TEACHING");
            p=B("T",1)+old.cap+B(1,char(g>>8))+B(1,char(g));}
        else {gate(raw.size()==16,"MISSING_SCHEDULED_SAMPLE");p=B("S",1)+old.cap+raw;}
        auto inert=exchange(p);require(i32(inert.constData())==0,"private-only stage attempted force");
        put(d,c,e,kind,old.tag,input,staged);}
};
J bind(const Config&c){J o;for(const char*k:{"actor_id","asset_id","body_id","sensor_id"})o[k]=c.initial[k];return o;}
J step(const Config&c,const Port&p,int tick){
    J o=bind(c);bool act=tick%2==1;o["op"]="step";o["mode"]=act?"policy":"coast";o["principal"]=act?"actor":"clock";
    o["request_id"]=std::string("E02Step")+std::to_string(tick);o["parent"]=tick+1;o["unit"]="mN";
    if(act)o["i2_intent"]=p.intent(c,word(c.initial,"actor_id"),tick);
    return o;}
int run(int argc,char**argv){
    require(argc==3,"usage: gain-world DB ACTOR");std::string raw((std::istreambuf_iterator<char>(std::cin)),{});
    require(raw.size()<8192,"input limit");J q=parse(bytes(raw));Config c(q["config"]);Port p(argv[2]);std::string phase=word(q,"phase");
    bool fresh=phase=="acquire";require(fresh||phase=="teach"||phase=="finish","phase");
    if(fresh){fields(q,{"config","phase","price","buyer"});p.price=integer(q,"price");p.mode=integer(q,"buyer");}
    else if(phase=="teach")fields(q,{"config","phase","goal_mm","parent_chain","owner"});
    else {fields(q,{"config","phase","method","parent_chain"});p.method=integer(q,"method");}
    I2Journal<Port> journal(c,argv[1],p,!fresh);J h=journal.initialRow("E02")["after"],out;bool pending=false;
    auto transact=[&](int t){p.parent=bytes(word(h,"event_sha256"));auto row=journal.execute("E02",t,step(c,p,t));
        require(row["status"]=="OK","E02 step refused");h=row["after"];};
    if(fresh){for(int i=0;i<5;++i){transact(i);
        if(i==3){J sense=bind(c);sense["op"]="sense";sense["at"]=4;
            auto x=journal.execute("E02",4,sense);require(x["receipt"]["status"]=="PENDING","premature calibration");pending=true;}}
        J o=bind(c);o["phase"]="seal";o["parent"]=h["revision"];o["parent_chain"]=h["event_sha256"];journal.privateAppend(o);
    }else{gate(word(q,"parent_chain")==word(h,"event_sha256")&&h["tick"]==5,"BAD_PRIVATE_PARENT");
        if(phase=="teach"){J o=bind(c);o["phase"]="teach";o["actor_id"]=q["owner"];o["parent"]=h["revision"];
            o["parent_chain"]=q["parent_chain"];o["goal_mm"]=q["goal_mm"];journal.privateAppend(o);}
        else transact(5);}
    out["pid"]=int(getpid());out["actor_calls"]=p.calls;out["pending_at4"]=pending;out["head"]=h["event_sha256"];
    std::cout<<str(compact(out))<<"\n";return 0;}
}
int main(int n,char**a){umask(0077);try{return run(n,a);}catch(const a0::Reject&e){std::cerr<<"REJECT "<<e.code<<"\n";return 2;}
catch(const std::exception&e){std::cerr<<"HOLD "<<e.what()<<"\n";return 3;}}
