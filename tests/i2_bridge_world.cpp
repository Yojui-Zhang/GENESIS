#include "i2_a0_journal.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>

namespace {
using namespace a0;
struct Port {
    fs::path binary;
    B runtime,parent,notice{B(2,char(255))},staged,answer;
    J calls{Json::arrayValue},fault{Json::nullValue};
    bool inject=false;
    explicit Port(const fs::path& actor):binary(fs::canonical(actor)),runtime(sandbox::hash(load(binary,8U<<20))){}
    B actor(const Config& c)const{return bytes(word(c.initial,"actor_id"));}
    B scope(const Config& c)const{return H({"I2E01.asset-body-sensor-actor-world.v1",c.material});}
    B seal(const Config& c,const Event& e,const B& cap,const B& ns,const B& ss)const{
        return H({"I2E01.private.v1",runtime,scope(c),actor(c),u32(e.rev),u32(e.parent),
                  u32(e.tick),e.chain,e.priv,cap,ns,ss});
    }
    static int privateCount(sqlite3* d){
        Query s(d,"SELECT count(*) FROM i2_private");require(s.row(),"checkpoint count");return int(s.number(0));
    }
    B verify(sqlite3* d,const Config& c,const Event& e)const{
        Query q(d,"SELECT tick,owner,identity,parent,event_chain,runtime,capsule,notices,statuses,seal FROM i2_private WHERE revision=?");
        q.bind(1,qint64(e.rev));require(q.row(),"missing exact private checkpoint");
        B cap=q.blob(6),ns=q.blob(7),ss=q.blob(8);
        require(q.number(0)==e.tick&&q.blob(1)==actor(c)&&q.blob(2)==scope(c)&&q.number(3)==e.parent
            &&q.blob(4)==e.chain&&q.blob(5)==runtime&&cap.size()==2&&q.blob(9)==seal(c,e,cap,ns,ss),
            "invalid bound private checkpoint");
        return cap;
    }
    void put(sqlite3* d,const Config& c,const Event& e,const B& cap,const B& ns,const B& ss)const{
        Query q(d,"INSERT INTO i2_private VALUES(?,?,?,?,?,?,?,?,?,?,?)");
        q.bind(1,qint64(e.rev));q.bind(2,qint64(e.tick));q.bind(3,actor(c));q.bind(4,scope(c));
        q.bind(5,qint64(e.parent));q.bind(6,e.chain);q.bind(7,runtime);q.bind(8,cap);q.bind(9,ns);
        q.bind(10,ss);q.bind(11,seal(c,e,cap,ns,ss));q.row();
    }
    void start(sqlite3* d,const Config& c,const Event& e)const{
        sql(d,"CREATE TABLE i2_private(revision INTEGER PRIMARY KEY,tick INTEGER NOT NULL,owner BLOB NOT NULL,identity BLOB NOT NULL,parent INTEGER NOT NULL,event_chain BLOB NOT NULL,runtime BLOB NOT NULL,capsule BLOB NOT NULL,notices BLOB NOT NULL,statuses BLOB NOT NULL,seal BLOB NOT NULL)");
        put(d,c,e,B(2,'\0'),B("",0),B("",0));
    }
    J intent(const Config& c,const std::string& owner)const{
        J j;j["schema"]="I2E01.retract+step.v1";j["scope"]=str(scope(c));j["runtime"]=str(runtime);
        j["owner"]=owner;j["parent_chain"]=str(parent);j["first"]=int(uint8_t(notice[0]));
        j["second"]=int(uint8_t(notice[1]));return j;
    }
    B invoke(sqlite3* d,const Config& c,const Event& prev,const B& local,const J& actual){
        // Decode the identical object A0 uses for request payload/idempotency, never a side channel.
        fields(actual,{"schema","scope","runtime","owner","parent_chain","first","second"});
        gate(word(actual,"schema")=="I2E01.retract+step.v1"&&bytes(word(actual,"scope"))==scope(c)
             &&bytes(word(actual,"runtime"))==runtime&&bytes(word(actual,"owner"))==actor(c),"BAD_PRIVATE_BINDING");
        gate(bytes(word(actual,"parent_chain"))==prev.chain,"BAD_PARENT_CHAIN");
        int a=integer(actual,"first"),b=integer(actual,"second");
        gate(a>=0&&a<=255&&b>=0&&b<=255,"BAD_NOTICE");
        notice=B(1,char(a))+B(1,char(b));
        B cap=verify(d,c,prev);
        require(local.size()==16&&notice.size()==2,"private request sizes");
        B packet=local+cap+notice;
        QProcess p;p.setProgram(QString::fromStdString(binary.string()));p.setWorkingDirectory("/");
        QProcessEnvironment env;env.insert("LC_ALL","C");p.setProcessEnvironment(env);
        p.start();require(p.waitForStarted(3000),"policy start");
        int pid=int(p.processId());require(pid>0&&pid!=getpid(),"policy PID");
        std::cerr<<"I2-ACTOR-PID "<<pid<<"\n";
        require(p.write(packet)==packet.size(),"private write");p.closeWriteChannel();
        require(p.waitForFinished(3000)&&p.exitStatus()==QProcess::NormalExit&&p.exitCode()==0,"private policy failed");
        answer=p.readAllStandardOutput();require(answer.size()==8,"bad private reply");
        staged=answer.mid(4,2);
        J row;row["pid"]=pid;row["wire"]=str(packet.toHex());row["reply"]=str(answer.toHex());
        calls.append(row);return answer.left(4);
    }
    void append(sqlite3* d,const Config& c,const Event& prev,const Event& e,bool policy){
        B old=verify(d,c,prev);
        if(policy)require(answer.size()==8&&staged.size()==2,"no prepared reply");
        put(d,c,e,policy?staged:old,policy?notice:B("",0),policy?answer.right(2):B("",0));
        if(inject){
            inject=false;
            sqlite3* raw=nullptr;
            int rc=sqlite3_open_v2(sqlite3_db_filename(d,"main"),&raw,SQLITE_OPEN_READONLY,nullptr);
            std::unique_ptr<sqlite3,decltype(&sqlite3_close)> ro(raw,sqlite3_close);
            require(rc==SQLITE_OK&&sqlite3_db_readonly(raw,"main")==1,"fault witness readonly");
            fault["tentative_world"]=count(d);fault["tentative_private"]=privateCount(d);
            fault["committed_world"]=count(raw);fault["committed_private"]=privateCount(raw);
            throw Reject{"I2_FAULT_AFTER_BOTH_INSERTS"};
        }
    }
};
J step(const Config& c,Port& port,const char* mode,int parent,const std::string& key,const std::string& who){
    J s;s["op"]="step";s["mode"]=mode;s["principal"]=std::string(mode)=="policy"?"actor":"clock";
    s["request_id"]=key;s["parent"]=parent;s["unit"]="mN";
    for(const char*k:{"actor_id","asset_id","body_id","sensor_id"})s[k]=c.initial[k];
    s["actor_id"]=who;
    if(std::string(mode)=="policy")s["i2_intent"]=port.intent(c,who);
    return s;
}
int run(int argc,char**argv){
    require(argc==3,"usage: bridge-world DB ACTOR");
    std::string ss((std::istreambuf_iterator<char>(std::cin)),{});require(ss.size()<=8192,"input limit");
    J request=parse(bytes(ss));Config c(request["config"]);Port port(argv[2]);fs::path db=argv[1];
    auto phase=word(request,"phase"),owner=word(c.initial,"actor_id");bool fresh=phase=="acquire";
    require(fresh||phase=="continue"||phase=="audit","phase");
    I2Journal<Port> journal(c,db,port,!fresh);
    J rows(Json::arrayValue),head=journal.initialRow("E01")["after"];
    if(fresh){
        for(int i=0;i<5;++i){
            bool act=i==1||i==3;port.parent=bytes(word(head,"event_sha256"));port.notice=B(2,char(255));
            auto row=journal.execute("E01",i,step(c,port,act?"policy":"coast",i+1,"Prefix"+std::to_string(i),owner));
            require(row["status"]=="OK","prefix rejected");rows.append(row);head=row["after"];
        }
    }else if(phase=="continue"){
        int a=integer(request,"first"),b=integer(request,"second");
        require(a>=0&&a<=255&&b>=0&&b<=255,"notice range");
        port.parent=bytes(word(request,"parent_chain"));port.notice=B(1,char(a))+B(1,char(b));
        port.inject=request["fault"].asBool();
        auto row=journal.execute("E01",5,step(c,port,"policy",integer(request,"parent_revision"),
                                  word(request,"key"),word(request,"presented_owner")));
        rows.append(row);head=row["after"];
    }
    J out;out["pid"]=int(getpid());out["observed_head"]=head;out["rows"]=rows;out["actor_calls"]=port.calls;
    out["fault_witness"]=port.fault;std::cout<<str(compact(out))<<'\n';return 0;
}
} // namespace
int main(int n,char**a){umask(0077);try{return run(n,a);}catch(const a0::Reject& e){
    std::cerr<<"REJECT "<<e.code<<"\n";return 2;}catch(const std::exception&e){std::cerr<<"HOLD "<<e.what()<<"\n";return 3;}}
