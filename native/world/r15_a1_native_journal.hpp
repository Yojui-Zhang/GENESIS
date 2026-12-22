#pragma once
#include "r15_a1_native_model.hpp"
#include "r15_a1_native_ipc.hpp"
#include <cstring>
namespace a1 {
struct DB {
    sqlite3* d=nullptr;DB(const fs::path& p,int flags){int rc=sqlite3_open_v2(p.c_str(),&d,flags,nullptr);if(rc!=SQLITE_OK){if(d)sqlite3_close(d);d=nullptr;throw std::runtime_error("SQLite open");}}
    DB(const DB&)=delete;~DB(){if(d)sqlite3_close(d);}
};
inline void sql(sqlite3* d,const char* query){require(sqlite3_exec(d,query,nullptr,nullptr,nullptr)==SQLITE_OK,"SQL transaction/DDL");}
struct Put{
    sqlite3_stmt* s=nullptr;Put(sqlite3* db,const char* z){require(sqlite3_prepare_v2(db,z,-1,&s,nullptr)==SQLITE_OK,"SQL insert prepare");}~Put(){sqlite3_finalize(s);}
    void i(int n,int x){require(sqlite3_bind_int(s,n,x)==SQLITE_OK,"SQL integer");}
    void txt(int n,const B& b){require(sqlite3_bind_text(s,n,b.constData(),b.size(),SQLITE_TRANSIENT)==SQLITE_OK,"SQL text");}
    void blob(int n,const B& b){require(sqlite3_bind_blob(s,n,b.constData(),b.size(),SQLITE_TRANSIENT)==SQLITE_OK,"SQL blob");}
    void null(int n){require(sqlite3_bind_null(s,n)==SQLITE_OK,"SQL null");}
    void opt(int n,const B& b){if(b.isEmpty())null(n);else blob(n,b);}
    void done(){require(sqlite3_step(s)==SQLITE_DONE,"SQL insert");}
};
struct Event{
    int rev=0,parent=0,tick=0,exit=0;B req,state,effect,acq,in,out,auth,world,event,priv;
    J trace(const std::string& id)const{
        J t;t["schema"]="R15_A1_TRACE_V1";t["case_id"]=id;t["revision"]=rev;t["parent_revision"]=parent;t["tick"]=tick;t["request_id"]=text(req);
        t["state"]=parse(state);t["effect"]=effect.isEmpty()?J():parse(effect);t["acq_previous"]=acq.isEmpty()?J():parse(acq);
        J pol;if(!in.isEmpty()){auto w=a1wire::unpack<16>(reinterpret_cast<const unsigned char*>(in.constData()));
            pol["stage"]=w[1];pol["now_tick"]=w[2];pol["input_hex"]=text(in.toHex());pol["output_hex"]=text(out.toHex());pol["exit_code"]=exit;pol["authority"]=text(auth);}
        t["policy"]=pol;t["world_sha256"]=text(world);t["event_sha256"]=text(event);t["private_sha256"]=text(priv);return t;}
};
inline void stamp(Event& e,const Event* prev,const Config& c,const B& cj){
    const B prior=prev?prev->priv:hashParts({"R15.A1.private.empty.1"});
    e.priv=e.in.isEmpty()?prior:hashParts({"R15.A1.private.frame.1",prior,e.in,e.out});
    e.world=hashParts({"R15.A1.world.1",sint(e.tick),c.binding(),e.state});
    e.event=hashParts({"R15.A1.event.1",prev?prev->event:B(),sint(e.rev),sint(e.parent),e.req,prev?B():cj,e.state,e.effect,e.acq,e.in,e.out,e.auth,e.in.isEmpty()?B():sint(e.exit),e.world,e.priv});
}
inline void insert(sqlite3* d,const Event& e){Put p(d,"INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)");
    p.i(1,e.rev);p.i(2,e.parent);p.i(3,e.tick);p.txt(4,e.req);p.blob(5,e.state);p.opt(6,e.effect);p.opt(7,e.acq);p.opt(8,e.in);p.opt(9,e.out);
    if(e.in.isEmpty()){p.null(10);p.null(11);}else{p.i(10,e.exit);p.txt(11,e.auth);}p.txt(12,e.world);p.txt(13,e.event);p.txt(14,e.priv);
    p.done();}
inline Event fetch(sqlite3* d,int tick){Query q(d,"SELECT revision,parent_revision,tick,request_id,state_json,effect_json,acq_previous_json,policy_in,policy_out,policy_exit,policy_authority,world_sha256,event_sha256,private_sha256 FROM events WHERE tick=?");
    q.bind(1,qint64(tick));require(q.row(),"missing committed snapshot");Event e;e.rev=int(q.number(0));e.parent=int(q.number(1));e.tick=int(q.number(2));e.req=q.blob(3);e.state=q.blob(4);e.effect=q.blob(5);e.acq=q.blob(6);e.in=q.blob(7);e.out=q.blob(8);e.exit=int(q.number(9));e.auth=q.blob(10);e.world=q.blob(11);e.event=q.blob(12);e.priv=q.blob(13);return e;}
inline void setmeta(sqlite3* d,const char* key,const B& value){Put p(d,"INSERT INTO meta(k,v) VALUES(?,?)");p.txt(1,key);p.blob(2,value);p.done();}
class Journal {
    const Config& c;B cj;DB writeDB;std::unique_ptr<DB> reader;
    int head(sqlite3* d)const{Query q(d,"SELECT COALESCE(MAX(revision),0) FROM events");require(q.row(),"head");return int(q.number(0));}
    double coord(int tick,int slot)const{Query q(reader->d,"SELECT state_json FROM events WHERE tick=?");q.bind(1,qint64(tick));require(q.row(),"sensor source not committed");J a=parse(q.blob(0));return a["q_m"][slot].asDouble();}
    static int quant(double m){require(std::isfinite(m)&&std::abs(m)<128,"sensor bound");return int(std::llround(m*1000000.));}
    J acquire(int tick)const{
        require((tick==1||tick==2)&&head(reader->d)==tick+1,"acquire actual source head");
        double b=c.mount<0?0.:coord(tick,c.mount)-coord(0,c.mount);
        J a;a["source_revision"]=tick+1;a["tick"]=tick;a["mount_um"]=quant(b);a["x_um"]=quant(coord(tick,c.act));
        if(c.ep)a["primary_um"]=quant(coord(tick,c.primary)-b);else a["primary_um"]=J();
        if(c.eg){double raw=(coord(tick,c.grid)*1000000.-b*1000000.-double(c.phase))/15625.;a["grid_index"]=int(std::floor(raw));}else a["grid_index"]=J();
        if(c.er)a["ruler_um"]=quant(c.mark/1000000.-b);else a["ruler_um"]=J();
        return a;
    }
    J acquired(int sourceTick)const{Event stored=fetch(reader->d,sourceTick+1);require(!stored.acq.isEmpty(),"missing acquired endpoints");auto a=parse(stored.acq);
        require(a["source_revision"].asInt()==sourceTick+1&&a["tick"].asInt()==sourceTick,"wrong source binding");return a;}
    int firstAccepted()const{J f=parse(fetch(reader->d,2).effect); // exact {-1,0,+1} N
        require(f["source_tick"].asInt()==1&&f["actuator_slot"].asInt()==c.act,"primitive source");int v=int(std::llround(f["actuator_force_N"].asDouble()*1000));require(a1wire::first(v),"bad original primitive");return v;}
    a1wire::In input(int stage,int tick)const{constexpr auto p=a1wire::pending;
        a1wire::In w{{1,stage,tick,1,2,4,c.price,c.prior,c.pref,c.goal,stage==1?0:sign(firstAccepted()),p,p,p,p,0}};
        if(stage>=2){auto a=acquired(1),b=acquired(2);auto delta=[&](const char* k){
            require(a[k].isNull()==b[k].isNull(),"endpoint availability disagreement");return b[k].isNull()?a1wire::erased:b[k].asInt()-a[k].asInt();};
            w[11]=delta("x_um");require(w[11]>a1wire::erased,"X odometry unavailable");
            if(stage==3){w[12]=delta("primary_um");w[13]=delta("grid_index");w[14]=delta("ruler_um");}}
        return w;}
    std::pair<a1wire::Out,int> ask(a1ipc::Child& relay,const a1wire::In& w,Event& e)const{
        auto in=a1wire::pack(w);e.in=B(reinterpret_cast<const char*>(in.data()),int(in.size()));a1ipc::writeN(relay.send,in.data(),in.size());
        std::array<unsigned char,20> reply{};require(a1ipc::readN(relay.receive,reply.data(),reply.size())==reply.size(),"no complete relay reply");
        int rc=a1wire::get(reply.data());auto o=a1wire::unpack<4>(reply.data()+4);require(rc==0&&o[0]==w[1]&&o[3]==0&&o[2]>=0&&o[2]<=3,"invalid policy envelope");
        require((w[1]==1&&a1wire::first(o[1])&&o[2]==3)||(w[1]==2&&o[1]==0&&o[2]==3)||(w[1]==3&&a1wire::last(o[1])&&((o[2]!=0&&o[2]!=3)||o[1]==0)),"invalid policy command");
        e.out=B(reinterpret_cast<const char*>(reply.data()+4),16);e.exit=rc;return {o,rc};}
public:
    Journal(const Config& c_,const fs::path& path):c(c_),cj(compact(c_.raw)),writeDB(path,SQLITE_OPEN_READWRITE){
        auto d=writeDB.d;sql(d,"PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL; PRAGMA foreign_keys=ON; BEGIN IMMEDIATE");
        try{sql(d,"CREATE TABLE meta(k TEXT PRIMARY KEY,v BLOB NOT NULL);CREATE TABLE events(revision INTEGER PRIMARY KEY,parent_revision INTEGER NOT NULL,tick INTEGER UNIQUE NOT NULL,request_id TEXT UNIQUE NOT NULL,state_json BLOB NOT NULL,effect_json BLOB,acq_previous_json BLOB,policy_in BLOB,policy_out BLOB,policy_exit INTEGER,policy_authority TEXT,world_sha256 TEXT NOT NULL,event_sha256 TEXT NOT NULL,private_sha256 TEXT NOT NULL)");
            setmeta(d,"case_json",cj);setmeta(d,"schema","R15_A1_DB_V1");Event e;e.rev=1;e.parent=0;e.tick=0;e.req="r0";e.state=compact(encode(c,initial(c)));stamp(e,nullptr,c,cj);insert(d,e);sql(d,"COMMIT");
        }catch(...){sql(d,"ROLLBACK");throw;}
        reader=std::make_unique<DB>(path,SQLITE_OPEN_READONLY);require(sqlite3_db_readonly(reader->d,"main")==1,"reader not read-only");sql(reader->d,"PRAGMA query_only=ON");}
    Event saved(int t)const{return fetch(reader->d,t);}
    void advance(int t,a1ipc::Child& relay){
        require(t>=0&&t<5&&head(writeDB.d)==t+1,"expected unique parent");Event previous=saved(t),e;e.parent=previous.rev;e.rev=e.parent+1;e.tick=t+1;e.req=bstr("r"+std::to_string(e.tick));
        if(t==1||t==2)e.acq=compact(acquire(t)); // only read committed t, store in next immutable event.
        int force=0,debit=0;std::string how="clock";
        if(t==1){auto rx=ask(relay,input(1,t),e);force=c.first?*c.first:rx.first[1];how=c.first?"forced":"policy";e.auth=c.first?"shadow":"policy";debit=force?c.price:c.coupon;}
        else if(t==2){force=-2*firstAccepted();how="macro";}
        else if(t==3){ask(relay,input(2,t),e);e.auth="wait";force=firstAccepted();how="macro";}
        else if(t==4){auto rx=ask(relay,input(3,t),e);force=c.last?*c.last:rx.first[1];how=c.last?"forced":"policy";e.auth=c.last?"shadow":"policy";}
        Kinematics s=decode(parse(previous.state));e.effect=compact(step(c,t,force,debit,how,s));e.state=compact(encode(c,s));stamp(e,&previous,c,cj);
        auto d=writeDB.d;sql(d,"BEGIN IMMEDIATE");try{require(head(d)==previous.rev&&fetch(d,t).event==previous.event,"stale parent");insert(d,e);sql(d,"COMMIT");}catch(...){sql(d,"ROLLBACK");throw;}
    }
};
}
