#include "i2_a0_journal.hpp"
#ifdef GENESIS_RECALL_PROFILE
#include "recall_forecast.hpp"
namespace engine=recall;
#else
#include "online_forecast.hpp"
namespace engine=forecast;
#endif
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
namespace {
using namespace a0;
#ifdef GENESIS_RECALL_PROFILE
constexpr int max_kind=10,weight_bytes=64,flags_at=312,pred_at=272;
constexpr auto schema_scope="I1L02.private.v1.delay";constexpr auto schema_motor="I1L02.fixed.motor.v1";
#else
constexpr int max_kind=4,weight_bytes=32,flags_at=208,pred_at=192;
constexpr auto schema_scope="I1L01.private.v1.delay";constexpr auto schema_motor="I1L01.fixed.motor.v1";
#endif
struct Schedule{static bool sample(int t){return t>=0&&t<=30&&t%2==0;}
    static bool policy(int t){return t>=1&&t<=29&&t%2==1;}};
struct Profile{std::string name;int kind;bool learn;B origin;std::unique_ptr<QProcess>child;J trace{Json::arrayValue};int pid=0;};
struct Port{
    fs::path file;B runtime,parent;std::vector<Profile> arms;J pids{Json::arrayValue},raws{Json::arrayValue};
    int action=0,barriers=0;
    Port(const char* path,const J& specs):file(fs::canonical(path)),runtime(sandbox::hash(load(file,8U<<20))){
        require(specs.isArray()&&specs.size()>0&&specs.size()<=14,"predictor limit");std::set<std::string> seen;
        for(const J&s:specs){auto name=word(s,"name");int k=integer(s,"kind");require(idok(name)&&seen.insert(name).second&&k>=0&&k<=max_kind&&s["learn"].isBool(),"profile");
            const J&w=s["w"];require(w.isArray()&&w.size()==4,"weight dimension");std::array<double,4>a;
            for(int j=0;j<4;++j){require(w[j].isNumeric()&&std::isfinite(w[j].asDouble()),"finite transferred weight");a[j]=w[j].asDouble();}
            auto caps=engine::init(a,k);B initial(reinterpret_cast<const char*>(caps.data()),engine::W);
            Profile p{name,k,s["learn"].asBool(),initial,std::make_unique<QProcess>()};
            p.child->setProgram(QString::fromStdString(file.string()));p.child->setWorkingDirectory("/");
            QProcessEnvironment env;env.insert("LC_ALL","C");p.child->setProcessEnvironment(env);p.child->start();
            require(p.child->waitForStarted(3000),"start isolated predictor");p.pid=int(p.child->processId());
            require(p.pid>0&&p.pid!=getpid(),"isolated PID");pids.append(p.pid);arms.push_back(std::move(p));}
    }
    B scope(const Config&c,size_t a)const{return H({schema_scope,c.material,runtime,bytes(arms[a].name),u32(arms[a].kind),
            u32(arms[a].learn),arms[a].origin});}
    void write(sqlite3*d,const Config&c,const Event&e,size_t a,const B&prior,const B&cap,const B&raw,int u,const B&seal_input){
        B wtag=sandbox::hash(cap.left(weight_bytes));
        B tag=H({scope(c,a),e.chain,u32(e.rev),prior,raw,u32(uint32_t(u)),seal_input,cap,wtag});
        Query q(d,"INSERT INTO e04_seals VALUES(?,?,?,?,?,?,?,?,?,?,?)");q.bind(1,qint64(e.rev));q.bind(2,qint64(a));q.bind(3,scope(c,a));
        q.bind(4,e.chain);q.bind(5,prior);q.bind(6,raw);q.bind(7,qint64(u));q.bind(8,seal_input);
        q.bind(9,cap);q.bind(10,wtag);q.bind(11,tag);q.row();}
    std::pair<B,B> get(sqlite3*d,const Config&c,const Event&e,size_t a){
        Query q(d,"SELECT scope,physical,prior,raw,motor,input,cap,wtag,seal FROM e04_seals WHERE rev=? AND arm=?");
        q.bind(1,qint64(e.rev));q.bind(2,qint64(a));require(q.row(),"missing earlier predictor state");
        B cap=q.blob(6),tag=q.blob(8),sp=scope(c,a);require(cap.size()==engine::W&&q.blob(0)==sp&&q.blob(1)==e.chain&&
            sandbox::hash(cap.left(weight_bytes))==q.blob(7)&&tag==H({sp,e.chain,u32(e.rev),q.blob(2),q.blob(3),
                u32(uint32_t(q.number(4))),q.blob(5),cap,q.blob(7)}),"bound predictor checkpoint");return {cap,tag};}
    void start(sqlite3*d,const Config&c,const Event&e){
        sql(d,"CREATE TABLE e04_seals(rev INTEGER NOT NULL,arm INTEGER NOT NULL,scope BLOB NOT NULL,physical BLOB NOT NULL,prior BLOB NOT NULL,raw BLOB NOT NULL,motor INTEGER NOT NULL,input BLOB NOT NULL,cap BLOB NOT NULL,wtag BLOB NOT NULL,seal BLOB NOT NULL,PRIMARY KEY(rev,arm))");
        for(size_t i=0;i<arms.size();++i)write(d,c,e,i,"origin",arms[i].origin,B("",0),0,sandbox::hash(arms[i].origin));}
    void verify(sqlite3*d,const Config&c,const Event&e){if(e.tick==0)for(size_t i=0;i<arms.size();++i)get(d,c,e,i);}
    void forecast(sqlite3*d,const Config&c,const Event&e,const B&raw,int u){
        require(raw.size()==16&&i32(raw.constData())==e.tick-1,"legal source tick");
        Event last=byTick(d,e.tick==1?0:e.tick-2);raws.append(i32(raw.constData()+8));
        for(size_t i=0;i<arms.size();++i){auto&r=arms[i];auto [old,tag]=get(d,c,last,i);
            B pkt=B(1,char(r.kind))+B(1,char(r.learn))+B(1,char(unsigned(u)>>8))+B(1,char(u))+old+raw;
            require(r.child->write(pkt)==pkt.size()&&r.child->waitForBytesWritten(2500),"single current feature frame");
            B cap;while(cap.size()<engine::W){if(r.child->bytesAvailable()==0)require(r.child->waitForReadyRead(2500),"timed private prediction");
                cap+=r.child->readAllStandardOutput();}
            require(cap.size()==engine::W,"fixed learner state");write(d,c,e,i,tag,cap,raw,u,sandbox::hash(pkt));
            const auto*cc=reinterpret_cast<const engine::U*>(cap.constData());J rr(Json::arrayValue);rr.append((cc[flags_at]&1)?J(engine::real(cc+pred_at)):J());
#ifdef GENESIS_RECALL_PROFILE
            rr.append(int(cc[314])+int(cc[315]));rr.append(int(cc[316])+int(cc[317]));rr.append(int(cc[318]));
#else
            rr.append(int(cc[210]));rr.append(int(cc[211]));rr.append(int(cc[212]));
#endif
            rr.append(int(cc[flags_at]));r.trace.append(rr);}
    }
    J intent(const Config&c)const{J j;j["schema"]=schema_motor;j["owner"]=c.initial["actor_id"];j["parent"]=str(parent);j["motor_mN"]=action;return j;}
    B invoke(sqlite3*d,const Config&c,const Event&e,const B&raw,const J&o){
        fields(o,{"schema","owner","parent","motor_mN"});int u=integer(o,"motor_mN");
        gate(word(o,"schema")==schema_motor&&o["owner"]==c.initial["actor_id"]&&bytes(word(o,"parent"))==e.chain,"BAD_FORECAST_BINDING");
        // An independent readonly connection sees the forecast already committed, no target event at this point.
        sqlite3* db=nullptr;int ok=sqlite3_open_v2(sqlite3_db_filename(d,"main"),&db,SQLITE_OPEN_READONLY,nullptr);
        std::unique_ptr<sqlite3,decltype(&sqlite3_close)> ro(db,sqlite3_close);
        require(ok==SQLITE_OK&&sqlite3_db_readonly(db,"main")==1&&count(db)==e.rev&&head(db).chain==e.chain,"target must not yet exist");
        Query q(db,"SELECT arm,motor,physical,raw FROM e04_seals WHERE rev=? ORDER BY arm");q.bind(1,qint64(e.rev));size_t n=0;
        while(q.row()){require(q.number(0)==qint64(n++)&&q.number(1)==u&&q.blob(2)==e.chain&&
            (q.blob(3)==raw||(q.blob(3).left(8)==raw.left(8)&&i32(q.blob(3).constData()+8)==-1)),"unsealed motor or altered timing");}
        require(n==arms.size(),"uncommitted predictors");++barriers;return u32(uint32_t(u));}
    void append(sqlite3*,const Config&,const Event&,const Event&,bool){}
    J close(){
        J j;
        for(auto&r:arms){r.child->closeWriteChannel();require(r.child->waitForFinished(3000)&&r.child->exitCode()==0&&r.child->exitStatus()==QProcess::NormalExit,"learner shutdown");
            j[r.name]=r.trace;}
        return j;}
};
J bind(const Config&c){J o;for(const char*k:{"actor_id","asset_id","body_id","sensor_id"})o[k]=c.initial[k];return o;}
int run(int n,char**a){
    require(n==3,"usage: world NEW_DB PREDICTOR");std::string input((std::istreambuf_iterator<char>(std::cin)),{});require(input.size()<16384,"episode cap");
    J q=parse(bytes(input));fields(q,{"config","motor","contact","masked","arms"});Config c(q["config"]);Port p(a[2],q["arms"]);
    require(q["motor"].size()==15&&q["contact"].size()==16&&q["masked"].isArray(),"15 sample episode");std::set<int> masks;
    for(auto&m:q["masked"])masks.insert(m.asInt());
    I2Journal<Port,Schedule>j(c,a[1],p,false);J h=j.initialRow("L01")["after"];
    for(int k=0;k<16;++k){
        for(int half=0;half<2;++half){
            int t=2*k+half,u=k<15?q["motor"][k].asInt():0;
            if(half){j.sealForecast(t,u,!masks.count(k));if(k==15)break;}
            J o=bind(c);o["op"]="step";o["request_id"]=std::string("S")+std::to_string(t);o["parent"]=t+1;o["unit"]="mN";
            if(half){p.parent=bytes(word(h,"event_sha256"));p.action=u;o["mode"]="policy";o["principal"]="actor";o["i2_intent"]=p.intent(c);}
            else{o["mode"]="control";o["principal"]="test";o["force_mN"]=q["contact"][k];}
            auto z=j.execute("L01",t,o);require(z["status"]=="OK","physical field step");h=z["after"];
        }}
    J out;out["traces"]=p.close();out["writer"]=int(getpid());out["pids"]=p.pids;out["raw_mm"]=p.raws;out["barriers"]=p.barriers;
    std::cout<<str(compact(out))<<"\n";return 0;}
}
int main(int n,char**a){umask(0077);try{return run(n,a);}catch(const a0::Reject&e){std::cerr<<"REJECT "<<e.code<<"\n";return 2;}
catch(const std::exception&e){std::cerr<<"HOLD "<<e.what()<<"\n";return 3;}}
