#include "i2_a0_journal.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
namespace {
using namespace a0;
struct Schedule{
    static bool sample(int t){return t==0||t==2||(t>=12&&t<=22&&t%2==0);}
    static bool policy(int t){return t>0&&sample(t-1);}
};
struct Port{
    fs::path program;B version,parent,staged,source;int goal=-1,method=0;J calls{Json::arrayValue};
    explicit Port(const char* file):program(fs::canonical(file)),version(sandbox::hash(load(program,8U<<20))){}
    B owner(const Config&c)const{return bytes(word(c.initial,"actor_id"));}
    B scope(const Config&c)const{return H({"E03.v1.24x0.5s.8local",version,c.material,owner(c)});}
    B seal(const Config&c,const Event&e,const B&prev,const B& wire,const B& cap)const{
        return H({"E03.private",scope(c),e.chain,u32(e.rev),u32(e.tick),prev,wire,cap});}
    std::pair<B,B> read(sqlite3*d,const Config&c,const Event&e)const{
        Query q(d,"SELECT owner,scope,event,prev,source,cap,seal FROM e03_private WHERE rev=?");
        q.bind(1,qint64(e.rev));require(q.row(),"missing exact E03 capsule");B cap=q.blob(5);
        require(q.blob(0)==owner(c)&&q.blob(1)==scope(c)&&q.blob(2)==e.chain&&cap.size()==85&&
            q.blob(6)==seal(c,e,q.blob(3),q.blob(4),cap),"bad bound E03 private record");
        return {cap,q.blob(6)};}
    void put(sqlite3*d,const Config&c,const Event&e,const B& prev,const B& wire,const B& cap){
        require(cap.size()==85,"E03 width");Query q(d,"INSERT INTO e03_private VALUES(?,?,?,?,?,?,?,?)");
        q.bind(1,qint64(e.rev));q.bind(2,owner(c));q.bind(3,scope(c));q.bind(4,e.chain);q.bind(5,prev);
        q.bind(6,wire);q.bind(7,cap);q.bind(8,seal(c,e,prev,wire,cap));q.row();}
    B exchange(const B& p){
        QProcess ch;ch.setProgram(QString::fromStdString(program.string()));ch.setWorkingDirectory("/");
        QProcessEnvironment env;env.insert("LC_ALL","C");ch.setProcessEnvironment(env);ch.start();
        require(ch.waitForStarted(3000),"policy start");int id=int(ch.processId());require(id>0&&id!=getpid(),"policy separate");
        require(ch.write(p)==p.size(),"policy send");ch.closeWriteChannel();
        require(ch.waitForFinished(3000)&&ch.exitStatus()==QProcess::NormalExit&&ch.exitCode()==0,"policy reply");
        B out=ch.readAllStandardOutput();require(out.size()==90,"policy size");staged=out.mid(4,85);source=sandbox::hash(p);
        J a;a["pid"]=id;a["wire"]=str(p.toHex());a["reply"]=str(out.toHex());calls.append(a);return out.left(4);}
    B verify(sqlite3*d,const Config&c,const Event&e)const{return read(d,c,e).first;}
    void start(sqlite3*d,const Config&c,const Event&e){
        gate(goal>=0&&goal<=3000,"BAD_GOAL");sql(d,"CREATE TABLE e03_private(rev INTEGER PRIMARY KEY,owner BLOB NOT NULL,scope BLOB NOT NULL,event BLOB NOT NULL,prev BLOB NOT NULL,source BLOB NOT NULL,cap BLOB NOT NULL,seal BLOB NOT NULL)");
        auto f=exchange(B("T",1)+B(1,char(goal>>8))+B(1,char(goal)));
        require(i32(f.constData())==0,"teacher must not apply force");put(d,c,e,B("root"),source,staged);}
    J intent(const Config&c,int t)const{J j;j["schema"]="E03.private.action.v1";j["scope"]=str(scope(c));
        j["owner"]=str(owner(c));j["parent"]=str(parent);j["controller"]=t<12?0:method;return j;}
    B invoke(sqlite3*d,const Config&c,const Event&e,const B&raw,const J&o){
        fields(o,{"schema","scope","owner","parent","controller"});
        gate(word(o,"schema")=="E03.private.action.v1"&&bytes(word(o,"scope"))==scope(c)&&
            bytes(word(o,"owner"))==owner(c)&&bytes(word(o,"parent"))==e.chain,"BAD_E03_BINDING");
        int arm=integer(o,"controller");gate(arm>=0&&arm<=6&&(e.tick>=12||arm==0),"BAD_METHOD");
        B cap=verify(d,c,e);require(raw.size()==16&&i32(raw.constData())==e.tick-1,"bad scheduled A0 observation");
        if(arm==2)return exchange(B("O",1)+cap+B(1,char(e.tick-1)));  // free clock only: zero range bytes
        B legal=raw;if(arm==1||arm==4||arm==6)legal.replace(8,4,u32(uint32_t(-1)));
        return exchange(B("P",1)+cap+B(1,char(arm))+legal);}
    void append(sqlite3*d,const Config&c,const Event& prev,const Event&e,bool policy){
        auto rec=read(d,c,prev);
        put(d,c,e,rec.second,policy?source:H({"no-private-input",rec.second}),policy?staged:rec.first);}
};
J common(const Config&c){J j;for(const char*s:{"actor_id","asset_id","body_id","sensor_id"})j[s]=c.initial[s];return j;}
int run(int n,char**a){
    require(n==3,"usage: world DB ACTOR");std::string raw((std::istreambuf_iterator<char>(std::cin)),{});
    require(raw.size()<=8192,"request size");J q=parse(bytes(raw));auto ph=word(q,"phase");Config c(q["config"]);Port port(a[2]);
    bool fresh=ph=="teach";int begin=0,end=0,when=-1,pulse=0;
    if(fresh){fields(q,{"phase","config","goal_mm"});port.goal=integer(q,"goal_mm");}
    else if(ph=="prepare"){fields(q,{"phase","config","parent_chain"});begin=0;end=6;}
    else if(ph=="sleep"){fields(q,{"phase","config","parent_chain","when","pulse_mN"});begin=6;end=12;
        when=integer(q,"when");pulse=integer(q,"pulse_mN");gate(when>=7&&when<=10&&pulse>=-240&&pulse<=240,"BAD_ENVIRONMENT_ACTION");}
    else if(ph=="resume"){fields(q,{"phase","config","parent_chain","method"});begin=12;end=24;port.method=integer(q,"method");
        gate(port.method>=0&&port.method<=6,"BAD_METHOD");}else throw Reject{"BAD_PHASE"};
    I2Journal<Port,Schedule> j(c,a[1],port,!fresh);auto h=j.initialRow("E03")["after"];
    if(!fresh)gate(h["tick"]==begin&&word(h,"event_sha256")==word(q,"parent_chain"),"BAD_PHASE_PARENT");
    int advances=0;for(int t=begin;t<end;++t){
        bool policy=Schedule::policy(t),env=t>=7&&t<=10;
        J o=common(c);o["op"]="step";o["request_id"]=std::string("Tick")+std::to_string(t);o["unit"]="mN";o["parent"]=t+1;
        o["principal"]=policy?"actor":env?"test":"clock";o["mode"]=policy?"policy":env?"control":"coast";
        if(policy){port.parent=bytes(word(h,"event_sha256"));o["i2_intent"]=port.intent(c,t);}
        if(env)o["force_mN"]=t==when?pulse:0;
        auto res=j.execute("E03",t,o);require(res["status"]=="OK","E03 physical step rejected");
        h=res["after"];++advances;
        if(t==12){auto sense=common(c);sense["op"]="sense";sense["at"]=12;
            auto sr=j.execute("E03",t,sense);require(sr["receipt"]["status"]=="OK","at12 available from t13");}
    }
    if(ph=="sleep"){auto sense=common(c);sense["op"]="sense";sense["at"]=12;
        auto sr=j.execute("E03",12,sense);require(sr["receipt"]["status"]=="PENDING","fresh r12 not yet legal");}
    J out;out["pid"]=int(getpid());out["actor_calls"]=port.calls;out["commits"]=advances;out["head"]=h["event_sha256"];
    std::cout<<str(compact(out))<<"\n";return 0;}
}
int main(int n,char**a){umask(0077);try{return run(n,a);}catch(const a0::Reject&e){std::cerr<<"REJECT "<<e.code<<"\n";return 2;}
catch(const std::exception&e){std::cerr<<"HOLD "<<e.what()<<"\n";return 3;}}
