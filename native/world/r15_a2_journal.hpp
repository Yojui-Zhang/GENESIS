#pragma once
#include "r15_a2_io.hpp"
#include <sqlite3.h>
namespace a2 {
struct Db{sqlite3* h=nullptr;Db(const fs::path& p,int flags){int rc=sqlite3_open_v2(p.c_str(),&h,flags,nullptr);if(rc){if(h)sqlite3_close(h);throw std::runtime_error("SQLite open");}}~Db(){if(h)sqlite3_close(h);}Db(const Db&)=delete;};
struct St{sqlite3_stmt* s=nullptr;St(sqlite3* d,const S& q){ck(sqlite3_prepare_v2(d,q.c_str(),-1,&s,nullptr)==SQLITE_OK,"SQLite prepare");}~St(){sqlite3_finalize(s);}St(const St&)=delete;
 void bind(int c,const J& j){int rc;if(j.isNull())rc=sqlite3_bind_null(s,c);else if(j.isString()) {auto b=str(j);rc=sqlite3_bind_text(s,c,b.c_str(),int(b.size()),SQLITE_TRANSIENT);}else rc=sqlite3_bind_int64(s,c,j.asInt64());ck(rc==SQLITE_OK,"bind");}
 void blob(int c,const S& b){ck(sqlite3_bind_blob(s,c,b.data(),int(b.size()),SQLITE_TRANSIENT)==SQLITE_OK,"blob");}
 bool next(){int r=sqlite3_step(s);ck(r==SQLITE_DONE||r==SQLITE_ROW,"SQLite step");return r==SQLITE_ROW;}
 int no(int c){return sqlite3_column_int(s,c);} J id(int c){return sqlite3_column_type(s,c)==SQLITE_NULL?J():J(bytes(c));}
 S bytes(int c){const auto* p=(const char*)sqlite3_column_blob(s,c);return p?S(p,size_t(sqlite3_column_bytes(s,c))):S();}};
inline void sql(sqlite3* d,const char* s){char* err=nullptr;int rc=sqlite3_exec(d,s,nullptr,nullptr,&err);if(rc!=SQLITE_OK){S m=err?err:"SQL";sqlite3_free(err);throw std::runtime_error(m);}}
struct Tx{sqlite3* d;bool done=false;Tx(sqlite3* db):d(db){sql(d,"BEGIN IMMEDIATE");}void commit(){sql(d,"COMMIT");done=true;}~Tx(){if(!done)sqlite3_exec(d,"ROLLBACK",nullptr,nullptr,nullptr);}};
inline int count(sqlite3* d,const S& q){St x(d,q);ck(x.next(),"number query");return x.no(0);}
inline void meta(sqlite3* d,const S& k,const S& v){St s(d,"INSERT INTO meta VALUES(?,?)");s.bind(1,k);s.blob(2,v);s.next();}
inline int global_seq=0;inline int seq(){return ++global_seq;}
inline J kinetics(int q,const J& g,const J& c){ck(std::abs(q)<=num(c["max_abs_q_uL"]),"stroke overflow");int v=num(c["v0_uL"]),a=v+q,b=v-q;ck(a>0&&b>0,"dry");double za=1000.*(a-v)/num(g["main_area_mm2"][a>=v?1:0]),zb=1000.*(b-v)/num(g["counter_area_mm2"][b>=v?1:0]);ck(std::abs(za)<=num(c["calibrated_halfband_um"])&&std::abs(zb)<=num(c["calibrated_halfband_um"]),"band");double rg=c["rho_kg_m3"].asDouble()*c["g_m_s2"].asDouble();
 return obj({{"q_uL",q},{"main_volume_uL",a},{"counter_volume_uL",b},{"main_h_um",za},{"counter_h_um",zb},{"delta_p_Pa",rg*(za-zb)*1e-6},{"potential_J",.5*rg*1e-15*((a-v)*za+(b-v)*zb)}});}
struct World{
 fs::path out,path;J p,ap,g;S id,geom;Db db,ro;
 World(fs::path root,const J& parent,const J& app,bool init):out(root),path(root/"db"/(safe(parent["id"])+".sqlite")),p(parent),ap(app),g(p["geometry"]),id(safe(p["id"])),geom(js(g)),db(path,init?(SQLITE_OPEN_READWRITE|SQLITE_OPEN_CREATE):SQLITE_OPEN_READWRITE),ro(path,SQLITE_OPEN_READONLY){
    ck(sqlite3_db_readonly(ro.h,"main")==1,"reader writable");sql(ro.h,"PRAGMA query_only=ON");sql(db.h,"PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL");if(init){Tx x(db.h);sql(db.h,"CREATE TABLE meta(k TEXT PRIMARY KEY,v BLOB NOT NULL);CREATE TABLE steps(revision INTEGER PRIMARY KEY,parent_revision INTEGER NOT NULL,branch_id TEXT,tick INTEGER NOT NULL,request_id TEXT UNIQUE NOT NULL,state_json BLOB NOT NULL,effect_json BLOB,world_sha256 TEXT NOT NULL,event_sha256 TEXT NOT NULL);CREATE TABLE probes(request_id TEXT PRIMARY KEY,row_json BLOB NOT NULL);CREATE TABLE currents(owner INTEGER PRIMARY KEY,row_json BLOB NOT NULL);CREATE TABLE memories(memory_id TEXT PRIMARY KEY,row_json BLOB NOT NULL,before_payload BLOB NOT NULL,after_payload BLOB NOT NULL);CREATE TABLE intents(branch_id TEXT PRIMARY KEY,row_json BLOB NOT NULL);CREATE TABLE routes(branch_id TEXT PRIMARY KEY,row_json BLOB NOT NULL);CREATE TABLE intent_proposals(branch_id TEXT PRIMARY KEY,row_json BLOB NOT NULL);CREATE TABLE authorized_requests(request_id TEXT PRIMARY KEY,original_payload BLOB NOT NULL,revision INTEGER UNIQUE NOT NULL)");
        keys(p,{"id","geometry","actors","schedule","early_admin"});meta(db.h,"schema","R15_A2_DB_V1");meta(db.h,"geometry_json",geom);meta(db.h,"apparatus_json",js(ap));meta(db.h,"acquisition_parent_json",js(p));x.commit();advance(J(),0,0,0,0,0,"init","init");}
    else{{St a(ro.h,"SELECT v FROM meta WHERE k='geometry_json'");ck(a.next()&&a.bytes(0)==geom&&base()==9,"wrong root");}Tx x(db.h);meta(db.h,"parent_json",js(p));x.commit();}}
 int base(){return count(ro.h,"SELECT COALESCE(MAX(revision),0) FROM steps WHERE branch_id IS NULL");}
 J at(int rev){St s(ro.h,"SELECT parent_revision,branch_id,tick,request_id,state_json,effect_json,world_sha256,event_sha256 FROM steps WHERE revision=?");s.bind(1,rev);ck(s.next(),"missing authoritative revision");return obj({{"schema","R15_A2_PHYSICAL_V1"},{"parent_id",id},{"branch_id",s.id(1)},{"revision",rev},{"parent_revision",s.no(0)},{"tick",s.no(2)},{"request_id",s.bytes(3)},{"state",parse(s.bytes(4))},{"effect",s.bytes(5).empty()?J():parse(s.bytes(5))},{"world_sha256",s.bytes(6)},{"event_sha256",s.bytes(7)}});}
 J summaryHead(int rev){auto u=at(rev);return obj({{"revision",rev},{"world_sha256",u["world_sha256"]},{"event_sha256",u["event_sha256"]}});}
 J fetch(const S& table,const S& col,const J& key){St s(ro.h,"SELECT row_json FROM "+table+" WHERE "+col+"=?");s.bind(1,key);ck(s.next(),"record not found");return parse(s.bytes(0));}
 void add(const S& table,const J& key,const J& j){Tx t(db.h);St s(db.h,"INSERT INTO "+table+" VALUES(?,?)");s.bind(1,key);s.blob(2,js(j));s.next();t.commit();}
 J byowner_mem(int owner){St s(ro.h,"SELECT row_json FROM memories ORDER BY rowid DESC");while(s.next()){auto m=parse(s.bytes(0));if(num(m["owner"])==owner&&m["branch_id"].isNull())return m;}return J();}
 int bhead(const J& b){St s(ro.h,"SELECT COALESCE(MAX(revision),0) FROM steps WHERE branch_id IS ?");s.bind(1,b);ck(s.next(),"branch head");return s.no(0);}
 J witness(const J& b=J()){int h=base(),bh=b.isNull()?0:bhead(b);J a=byowner_mem(0),d=byowner_mem(1);
    if(!b.isNull()){St l(ro.h,"SELECT row_json FROM memories ORDER BY rowid DESC");while(l.next()){auto x=parse(l.bytes(0));if(x["branch_id"]==b){(num(x["owner"])?d:a)=x;break;}}}
    return obj({{"base_head",summaryHead(h)},{"active_branch_head",bh?summaryHead(bh):J()},{"accepted_request_count",count(ro.h,"SELECT count(*) FROM authorized_requests")},{"fees_milli",at(bh?bh:h)["state"]["fees_milli"]},{"owner_bank_sha256",arr({a["bank_sha256"],d["bank_sha256"]})}});}
 J accepted(const S& request){St x(ro.h,"SELECT original_payload,revision FROM authorized_requests WHERE request_id=?");x.bind(1,request);ck(x.next(),"unknown request");auto head=summaryHead(x.no(1));head["request_id"]=request;head["original_payload_hex"]=hex(x.bytes(0));return head;}
 S duplicate(const S& request,const S& payload){St sel(ro.h,"SELECT original_payload FROM authorized_requests WHERE request_id=?");sel.bind(1,request);if(!sel.next())return "NEW";return sel.bytes(0)==payload?"REPLAY":"DUPLICATE_CONFLICT";}
 int advance(const J& branch,int parent,int owner,int leg,int delta,int fee,const S& auth,const S& request){
    int orig=parent?num(at(parent)["tick"]): -1,tick=orig+1;auto old=parent?at(parent):J();J oldstate=old["state"];int prev=parent?num(oldstate["q_uL"]):0;
    ck(owner==0||owner==1,"wrong owner");int absq=std::abs(delta);
    ck(absq==0||absq==3072||absq==4096||absq==6144||absq==8192,"unsupported stroke");
    int prevhead=bhead(branch);ck(parent==(prevhead?prevhead:(branch.isNull()?0:9)),"stale authority");int rev=count(ro.h,"SELECT COALESCE(MAX(revision),0)+1 FROM steps");auto state=kinetics(prev+delta,g,ap);double work=parent?1e-9*delta*(oldstate["delta_p_Pa"].asDouble()+state["delta_p_Pa"].asDouble())*.5:0.;
    for(auto key:{"signed_work_J","positive_work_J","recovered_work_J"}){double add=S(key)=="signed_work_J"?work:S(key)=="positive_work_J"?std::max(0.,work):std::max(0.,-work);state[key]=(parent?oldstate[key].asDouble():0.)+add;}
    state["gross_volume_uL"]=(parent?num(oldstate["gross_volume_uL"]):0)+absq;J gross=parent?oldstate["actor_gross_uL"]:arr({0,0});J fees=parent?oldstate["fees_milli"]:arr({0,0});gross[owner]=num(gross[owner])+absq;fees[owner]=num(fees[owner])+fee;state["actor_gross_uL"]=gross;state["fees_milli"]=fees;
    J eff=parent?obj({{"owner",owner},{"phase",branch.isNull()?"ROOT":"TERMINAL"},{"leg",leg},{"delta_volume_uL",delta},{"work_J",work},{"debit_milli",fee},{"authority",auth},{"seq",seq()}}):J();
    S sr=js(state),ef=parent?js(eff):S(),w=parts({"R15.A2.world.1",geom,i32(tick),sr}),e=parts({"R15.A2.event.1",parent?str(old["event_sha256"]):S(),id,opt(branch),i32(rev),i32(parent),request,sr,ef,w});
    S payload=js(obj({{"parent_revision",parent},{"owner",owner},{"body",p["actors"][owner]["body"]},{"port",p["actors"][owner]["port"]},{"branch_id",branch},{"leg",leg},{"delta_volume_uL",delta},{"debit_milli",fee},{"authority",auth}}));
    ck(duplicate(request,payload)=="NEW","duplicate action");{Tx t(db.h);St ins(db.h,"INSERT INTO steps VALUES(?,?,?,?,?,?,?,?,?)");ins.bind(1,rev);ins.bind(2,parent);ins.bind(3,branch);ins.bind(4,tick);ins.bind(5,request);ins.blob(6,sr);if(parent)ins.blob(7,ef);else ins.bind(7,J());ins.bind(8,w);ins.bind(9,e);ins.next();St req(db.h,"INSERT INTO authorized_requests VALUES(?,?,?)");req.bind(1,request);req.blob(2,payload);req.bind(3,rev);req.next();t.commit();}
    row(out/"physical.jsonl",at(rev));return rev;}
 std::pair<J,J> observe(int rev,int owner,const J& body,const J& port){
    // Independent read-only local instrument. Projection is selected by the actual mount/owner,
    // never by tank class. Before the shutter test query only provenance/pose, NOT surface state.
    J mounted;{St m(ro.h,"SELECT v FROM meta WHERE k='acquisition_parent_json'");ck(m.next(),"no mounted instrument");mounted=parse(m.bytes(0));}
    ck(owner>=0&&owner<2&&body==mounted["actors"][owner]["body"]&&port==mounted["actors"][owner]["port"],"instrument mount mismatch");
    int tick;J applied;{St m(ro.h,"SELECT tick,effect_json FROM steps WHERE revision=? AND branch_id IS NULL");m.bind(1,rev);ck(m.next(),"missing optical source");tick=m.no(0);applied=parse(m.bytes(1));}
    bool open=false;if(tick==8){ck(rev==9,"not shared current");open=true;}else{ck((tick==1||tick==3||tick==5||tick==7)&&applied["phase"]=="ROOT"&&num(applied["owner"])==owner&&num(applied["leg"])==1,"not this actor's actual outgoing source");
      const J& registered=mounted["schedule"][(tick-1)/2];ck(num(registered["actor"])==owner&&num(registered["dose_uL"])==num(applied["delta_volume_uL"])&&registered["aperture_open"].isBool(),"unmatched mounted pose/action");open=registered["aperture_open"].asBool();}
    J hit(Json::arrayValue),sig(Json::arrayValue);constexpr int emitter=0,receiver=10000,blade_x=2000,wet_begin=4000,wet_end=8000;int half=num(ap["calibrated_halfband_um"]),blade_shift=open?2*half:0;
    for(auto z:ap["beam_heights_um"]){int ray=num(z);S obstacle="CLEAR";
      if(emitter<=blade_x&&blade_x<wet_begin&&blade_x<=receiver&&ray>=blade_shift-half&&ray<=blade_shift+half)obstacle="SHUTTER";
      else if(std::max(emitter,wet_begin)<std::min(receiver,wet_end)){St s(ro.h,"SELECT state_json FROM steps WHERE revision=?");s.bind(1,rev);ck(s.next(),"actual gauge sample absent");auto st=parse(s.bytes(0));ck(st["main_h_um"].isNumeric(),"no committed surface");if(ray<=st["main_h_um"].asDouble())obstacle="LIQUID";}
      hit.append(obstacle);sig.append(obstacle=="CLEAR"?1:0);}return {hit,sig};}
 J memory(int owner,const S& kind,const J& branch,const J& before,const S& after,const J& source,int gen,const J& req,const J& acq,const J& avail,const J& frame){
    ck(after.size()==2&&valid(tail(after)),"invalid checkpoint bytes");auto from=before.isNull()?S(2,0):unhex(str(before["after_hex"]));int serial=seq();S mid="m"+mut(serial);J oldId=before.isNull()?J():before["memory_id"];
    S b=parts({"R15.A2.bank.1",before.isNull()?S():str(before["bank_sha256"]),id,i32(owner),opt(branch),i32(gen),mid,kind,opt(req),oi(source),oi(acq),oi(avail),from,after});
    J m=obj({{"parent_id",id},{"owner",owner},{"body",p["actors"][owner]["body"]},{"port",p["actors"][owner]["port"]},{"branch_id",branch},{"memory_id",mid},{"previous_memory_id",oldId},{"generation",gen},{"kind",kind},{"source_request_id",req},{"source_revision",source},{"acquired_tick",acq},{"available_tick",avail},{"frame_ordinal",frame},{"before_hex",hex(from)},{"after_hex",hex(after)},{"seq",serial},{"bank_sha256",b}});
    {Tx t(db.h);St s(db.h,"INSERT INTO memories VALUES(?,?,?,?)");s.bind(1,mid);s.blob(2,js(m));s.blob(3,from);s.blob(4,after);s.next();t.commit();}row(out/"memory.jsonl",m);return m;}
};
}
