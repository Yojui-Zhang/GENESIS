// L03: all private pre-action decisions are durably sealed before any terminal world exists.
#include "i2_a0_journal.hpp"
#include "online_forecast.hpp"
#include <QProcess>
#include <QProcessEnvironment>
#include <iostream>
namespace {
using namespace a0;
struct Schedule{static bool sample(int t){return t>=0&&t<=12&&t%2==0;}static bool policy(int t){return t>0&&t<=11&&t%2==1;}};
B h16(int n){return B(1,char(unsigned(n)>>8))+B(1,char(n));}
int s16(const char*p){return forecast::i16(reinterpret_cast<const unsigned char*>(p));}
struct Child{
    QProcess p;bool live=true;int pid;B runtime;
    explicit Child(const char*file){auto path=fs::canonical(file);runtime=sandbox::hash(load(path,8U<<20));
        p.setProgram(QString::fromStdString(path.string()));p.setWorkingDirectory("/");QProcessEnvironment env;env.insert("LC_ALL","C");
        p.setProcessEnvironment(env);p.start();require(p.waitForStarted(2000),"actor start");pid=int(p.processId());require(pid>0&&pid!=getpid(),"actor pid");}
    B reply(const B&pkt,int n){require(live&&p.write(pkt)==pkt.size()&&p.waitForBytesWritten(2000),"native send");B out;
        while(out.size()<n){if(p.bytesAvailable()==0)require(p.waitForReadyRead(2000),"native response");out+=p.readAllStandardOutput();}
        require(out.size()==n,"actor frame length");return out;}
    void close(){p.closeWriteChannel();require(p.waitForFinished(2000)&&p.exitCode()==0&&p.exitStatus()==QProcess::NormalExit,"actor exit");live=false;}
};
struct Port{
    Child&child;const J& goals;std::array<B,6> ws;int prefix_calls=0,choices=0,barriers=0;
    Port(Child&ch,const J&gs,const J&w):child(ch),goals(gs){
        require(w.isArray()&&w.size()==6&&goals.isArray()&&goals.size()>0&&goals.size()<=7,"method/goal limits");
        for(int i=0;i<6;++i){require(w[i].isArray()&&w[i].size()==4,"4 source weights");
            for(auto&v:w[i]){require(v.isNumeric()&&std::isfinite(v.asDouble()),"finite weights");ws[i]+=f64(v.asDouble());}}
        std::set<int> seen;for(const J&g:goals)require(g.isArray()&&g.size()==2&&g[0].asInt()>0&&g[0].asInt()<3000&&
            seen.insert(g[0].asInt()).second&&g[1].asInt()>0&&g[1].asInt()<=3,"goal and funded menus");}
    B scope(const Config&c)const{return H({"I1L03.action.v1",c.material,child.runtime});}
    void budget(sqlite3*d){Query q(d,"PRAGMA max_page_count=32");require(q.row()&&q.number(0)==32,"32 pages max");
        Query p(d,"PRAGMA page_size");require(p.row()&&p.number(0)==4096,"4KiB page");}
    void start(sqlite3*d,const Config&,const Event&){
        budget(d);sql(d,"CREATE TABLE l3_history(t INTEGER PRIMARY KEY,parent BLOB NOT NULL,cap BLOB NOT NULL,tag BLOB NOT NULL);"
            "CREATE TABLE l3_choice(method INTEGER NOT NULL,gid INTEGER NOT NULL,parent BLOB NOT NULL,frame BLOB NOT NULL,reply BLOB NOT NULL,tag BLOB NOT NULL, PRIMARY KEY(method,gid))");}
    void verify(sqlite3*d,const Config&,const Event&){budget(d);}
    B history(sqlite3*d,const Config&c,int t){if(t<0)return B(90,0);
        auto e=byTick(d,t);Query q(d,"SELECT parent,cap,tag FROM l3_history WHERE t=?");q.bind(1,qint64(t));
        require(q.row()&&q.blob(0)==e.chain&&q.blob(1).size()==90&&q.blob(2)==H({scope(c),e.chain,q.blob(1)}),"bound private history");return q.blob(1);}
    void forecast(sqlite3*d,const Config&c,const Event&e,const B&raw,int unused){
        gate(e.tick==11&&unused==0&&raw.size()==16&&i32(raw.constData())==10,"BAD_DECISION_PARENT");
        const auto own=history(d,c,9);
        for(int me=0;me<6;++me)for(unsigned gi=0;gi<goals.size();++gi){
            B packet="D"+B(1,char(me))+h16(goals[gi][0].asInt())+ws[me]+own+raw,answer=child.reply(packet,44);
            require(packet.size()==142,"decision channel width");
            B tag=H({scope(c),e.chain,u32(me),u32(gi),packet,answer});
            Query q(d,"INSERT INTO l3_choice VALUES(?,?,?,?,?,?)");q.bind(1,qint64(me));q.bind(2,qint64(gi));q.bind(3,e.chain);q.bind(4,packet);q.bind(5,answer);q.bind(6,tag);q.row();++choices;}}
    B invoke(sqlite3*d,const Config&c,const Event&e,const B&raw,const J&o){
        gate(bytes(word(o,"parent"))==e.chain&&o["owner"]==c.initial["actor_id"],"BAD_OWNER_OR_PARENT");
        if(e.tick<11){fields(o,{"phase","owner","parent","motor"});int f=integer(o,"motor");gate(word(o,"phase")=="prescribed"&&std::abs(f)<=320,"BAD_PRESCRIPTION");
            B in="P"+history(d,c,e.tick-2)+raw+h16(f),out=child.reply(in,92);int echoed=s16(out.constData()+90);
            require(echoed==f,"prefix action mismatch");B cap=out.left(90),tag=H({scope(c),e.chain,cap});
            Query q(d,"INSERT INTO l3_history VALUES(?,?,?,?)");q.bind(1,qint64(e.tick));q.bind(2,e.chain);q.bind(3,cap);q.bind(4,tag);q.row();++prefix_calls;return u32(uint32_t(echoed));}
        fields(o,{"phase","owner","parent","method","gid","menu"});int m=integer(o,"method"),gi=integer(o,"gid"),menu=integer(o,"menu");
        gate(e.tick==11&&word(o,"phase")=="use_sealed"&&m>=0&&m<6&&gi>=0&&gi<int(goals.size())&&menu>=0&&menu<=1&&
             (goals[gi][1].asInt()&(1<<menu)),"BAD_SEALED_SELECTOR");
        sqlite3*ro=nullptr;int rc=sqlite3_open_v2(sqlite3_db_filename(d,"main"),&ro,SQLITE_OPEN_READONLY,nullptr);
        std::unique_ptr<sqlite3,decltype(&sqlite3_close)>r(ro,sqlite3_close);
        require(rc==SQLITE_OK&&sqlite3_db_readonly(ro,"main")==1&&count(ro)==12&&head(ro).chain==e.chain,"future present/uncommitted decision");
        Query q(ro,"SELECT parent,frame,reply,tag FROM l3_choice WHERE method=? AND gid=?");q.bind(1,qint64(m));q.bind(2,qint64(gi));
        require(q.row()&&q.blob(0)==e.chain&&q.blob(1).size()==142&&q.blob(2).size()==44&&q.blob(1).right(16)==raw&&
            q.blob(3)==H({scope(c),e.chain,u32(m),u32(gi),q.blob(1),q.blob(2)}),"invalid committed selection");
        ++barriers;return u32(uint32_t(s16(q.blob(2).constData()+40+2*menu)));}
    void append(sqlite3*,const Config&,const Event&,const Event&,bool){}
};
using World=I2Journal<Port,Schedule>;
J step(const Config&c,World&j,int t,const J&h,int f,bool policy,const J&desc){
    J o;for(const char*k:{"actor_id","asset_id","body_id","sensor_id"})o[k]=c.initial[k];
    o["op"]="step";o["parent"]=t+1;o["request_id"]=std::string("T")+std::to_string(t);o["unit"]="mN";
    if(policy){o["mode"]="policy";o["principal"]="actor";J d=desc;d["parent"]=h["event_sha256"];d["owner"]=c.initial["actor_id"];o["i2_intent"]=d;}
    else{o["mode"]="control";o["principal"]="test";o["force_mN"]=f;}
    auto z=j.execute("L03",t,o);require(z["status"]=="OK","actual one-writer step");return z["after"];}
int run(int n,char**a){
    require(n==3,"usage DIR ACTOR");fs::path dir(a[1]);require(fs::is_directory(dir)&&fs::is_empty(dir),"empty controlled folder");
    std::string data((std::istreambuf_iterator<char>(std::cin)),{});require(data.size()<8192,"episode cap");J q=parse(bytes(data));
    fields(q,{"config","motor","goals","weights"});Config c(q["config"]);const J&m=q["motor"];
    require(m.isArray()&&m.size()==5,"prefix length");Child child(a[2]);Port p(child,q["goals"],q["weights"]);fs::path base=dir/"parent.sqlite";J h;
    {World j(c,base,p,false);h=j.initialRow("L03")["after"];
        for(int t=0;t<=10;++t){const int k=t/2;J d;if(t%2){d["phase"]="prescribed";d["motor"]=m[k];h=step(c,j,t,h,0,true,d);}
            else {int b=k?m[k-1].asInt()/2:0;h=step(c,j,t,h,b,false,d);}}
        j.sealForecast(11,0,true);}
    child.close(); // actor has terminated before even the first terminal physical branch exists.
    int actual=0,alt=0;const auto&goals=q["goals"];
    for(int me=0;me<6;++me)for(unsigned gi=0;gi<goals.size();++gi)for(int menu=0;menu<2;++menu){
        if(!(goals[gi][1].asInt()&(1<<menu)))continue;
        std::string name="s"+std::to_string(me)+"_"+std::to_string(gi)+"_"+std::to_string(menu)+".sqlite";
        auto dst=dir/name;require(fs::copy_file(base,dst),"distinct policy clone");World j(c,dst,p,true);J d;
        d["phase"]="use_sealed";d["method"]=me;d["gid"]=gi;d["menu"]=menu;step(c,j,11,h,0,true,d);++actual;}
    for(int f:{-80,-40,0,40,80}){auto dst=dir/("c"+std::to_string(f)+".sqlite");require(fs::copy_file(base,dst),"distinct counterfactual clone");
        World j(c,dst,p,true);step(c,j,11,h,f,false,J());++alt;}
    J out;out["writer_pid"]=int(getpid());out["actor_pid"]=child.pid;out["prefix"]=p.prefix_calls;out["choices"]=p.choices;
    out["barriers"]=p.barriers;out["actual"]=actual;out["offline"]=alt;std::cout<<str(compact(out))<<"\n";return 0;}
}
int main(int n,char**a){umask(0077);try{return run(n,a);}catch(const a0::Reject&e){std::cerr<<"REJECT "<<e.code<<"\n";return 2;}
catch(const std::exception&e){std::cerr<<"HOLD "<<e.what()<<"\n";return 3;}}
