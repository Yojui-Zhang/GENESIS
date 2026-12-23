#pragma once
// Isolated I2-E01 adaptation of public A0 Journal blob 8b6f8d934f51d0ef75bc90fb5c007ebf37d9f1dc.
// New hooks bind an actor-owned capsule to the same transaction; physics, sensing, event replay unchanged.
#include "r15_a0_native_io.hpp"

namespace a0 {
struct EarlyA0Schedule {
    static bool sample(int t){return t==0||t==2||t==4;}
    static bool policy(int t){return t==1||t==3||t==5;}
};
template<class Endpoint,class Schedule=EarlyA0Schedule> class I2Journal {
    Config c;fs::path path;Endpoint& channel;std::unique_ptr<sqlite3,decltype(&sqlite3_close)> writer{nullptr,sqlite3_close},reader{nullptr,sqlite3_close};
    struct Sample{int rev,mm;};std::map<int,Sample> pending;
    void open(bool create){
        sqlite3* d=nullptr;const auto flags=SQLITE_OPEN_READWRITE|(create?SQLITE_OPEN_CREATE:0);
        int rc=sqlite3_open_v2(path.c_str(),&d,flags,nullptr);writer.reset(d);require(rc==SQLITE_OK,"open authority");sqlite3_busy_timeout(d,2000);
        {Query q(d,"PRAGMA journal_mode=DELETE");require(q.row()&&q.blob(0)=="delete","unexpected journal mode");}sql(d,"PRAGMA synchronous=FULL; PRAGMA temp_store=MEMORY");
        if(create){sql(d,"BEGIN IMMEDIATE");try{
            sql(d,"CREATE TABLE meta(k TEXT PRIMARY KEY,v BLOB NOT NULL);CREATE TABLE events(revision INTEGER PRIMARY KEY,parent_revision INTEGER NOT NULL,tick INTEGER UNIQUE NOT NULL,request_id BLOB UNIQUE NOT NULL,payload BLOB NOT NULL,state BLOB NOT NULL,force_mN INTEGER NOT NULL,effort2_mNs INTEGER NOT NULL,policy_in_hex BLOB NOT NULL,policy_out_hex BLOB NOT NULL,world_sha256 BLOB NOT NULL,event_sha256 BLOB NOT NULL,private_sha256 BLOB NOT NULL)");
            {Query q(d,"INSERT INTO meta VALUES('initial',?)");q.bind(1,c.material);q.row();}
            auto first=genesis(c);insert(d,first);channel.start(d,c,first);sql(d,"COMMIT");
        }catch(...){sql(d,"ROLLBACK");throw;}}
        {Query q(d,"SELECT v FROM meta WHERE k='initial'");require(q.row()&&q.blob(0)==c.material,"initial binding mismatch");}
        channel.verify(d,c,head(d));
        d=nullptr;rc=sqlite3_open_v2(path.c_str(),&d,SQLITE_OPEN_READONLY,nullptr);reader.reset(d);require(rc==SQLITE_OK&&sqlite3_db_readonly(d,"main")==1,"independent read-only handle");sql(d,"PRAGMA query_only=ON; PRAGMA temp_store=MEMORY");pending.clear();int last=head(d).tick;for(int t=0;t<=last;++t)if(Schedule::sample(t))capture(t);
    }
    void capture(int t){if(!Schedule::sample(t))return;
        auto e=byTick(reader.get(),t);double range=std::abs(c.beacon-e.x);
        int mm=(c.masked.count(t)||range>3.)?-1:int(std::floor(1000.*range+.5));
        require(pending.emplace(t,Sample{e.rev,mm}).second,"duplicate derived sample");
    }
    J sensor(int at,int now) const {gate(at>=0,"BAD_OP");gate(at<=now,"FUTURE_READ");gate(Schedule::sample(at),"UNSCHEDULED_SAMPLE");
        auto it=pending.find(at);require(it!=pending.end(),"missing derived sample");int mm=(now<at+1)?-2:it->second.mm;
        B wire=u32(at)+u32(at+1)+u32(uint32_t(mm))+u32(0);
        J j;j["source_revision"]=it->second.rev;j["acquired_tick"]=at;j["available_tick"]=at+1;
        j["status"]=mm==-2?"PENDING":mm==-1?"UNKNOWN":"OK";j["range_mm"]=mm<0?J():J(mm);j["wire_hex"]=str(wire.toHex());return j;
    }
    static J snapshot(sqlite3* d,const B& id){J j;j["head"]=head(d).view();j["rows"]=count(d);j["request_present"]=byRequest(d,id).rev!=0;return j;}
    static void setstepfields(const J& o,const std::string& mode){if(mode=="control")fields(o,{"op","mode","principal","request_id","parent","unit","actor_id","asset_id","body_id","sensor_id","force_mN"});
        else if(mode=="policy")fields(o,{"op","mode","principal","request_id","parent","unit","actor_id","asset_id","body_id","sensor_id","i2_intent"});else fields(o,{"op","mode","principal","request_id","parent","unit","actor_id","asset_id","body_id","sensor_id"});}
    void step(const J& op,J& out){
        c.binding(op);std::string mode=word(op,"mode"),who=word(op,"principal"),id=word(op,"request_id");
        gate(mode=="control"||mode=="coast"||mode=="policy","BAD_OP");setstepfields(op,mode);
        gate((mode=="control"&&who=="test")||(mode=="coast"&&who=="clock")||(mode=="policy"&&who=="actor"),"BAD_AUTHORITY");
        gate(word(op,"unit")=="mN","BAD_UNIT");gate(idok(id),"BAD_OP");int expected=integer(op,"parent");gate(expected>=0,"BAD_OP");int f=0;
        if(mode=="control"){gate((op["force_mN"].type()==Json::intValue||op["force_mN"].type()==Json::uintValue)&&op["force_mN"].isInt(),"BAD_FORCE");f=op["force_mN"].asInt();gate(f>=-2000&&f<=2000,"BAD_FORCE");}
        B payload=compact(op);sqlite3* w=writer.get();sql(w,"BEGIN IMMEDIATE");
        try {
            auto duplicate=byRequest(w,bytes(id));if(duplicate.rev){gate(duplicate.payload==payload,"DUPLICATE_CONFLICT");sql(w,"COMMIT");out["status"]="REPLAY";out["returned_revision"]=duplicate.rev;return;}
            auto prev=head(w);gate(expected==prev.rev,"STALE_PARENT");gate(prev.tick<32,"BUDGET_EXCEEDED");
            B input,output;
            if(mode=="policy"){
                gate(Schedule::policy(prev.tick),"BAD_POLICY_TICK");
                J acquired=sensor(prev.tick-1,prev.tick);input=B::fromHex(bytes(acquired["wire_hex"].asString()));
                output=channel.invoke(w,c,prev,input,op["i2_intent"]);f=i32(output.constData());require(f>=-2000&&f<=2000,"out-of-contract policy action");out["receipt"]=acquired;
                J policy;policy["input_hex"]=str(input.toHex());policy["output_hex"]=str(output.toHex());policy["exit_code"]=0;out["policy"]=policy;
            }
            gate(prev.spent+std::abs(f)<=16000,"BUDGET_EXCEEDED");
            auto e=advance(c,prev,id,payload,f,input.toHex(),output.toHex());insert(w,e);channel.append(w,c,prev,e,mode=="policy");
#ifdef R15_A0_FAULT_CONTROL
            if(fault_armed){fault_armed=false;fault_capture["tentative_writer"]=snapshot(w,bytes(id));fault_capture["concurrent_reader"]=snapshot(reader.get(),bytes(id));throw Reject{"TXN_FAULT_INJECTED"};}
#endif
            sql(w,"COMMIT");
            J effect;effect["request_id"]=id;effect["parent_revision"]=prev.rev;effect["event_id"]=str(e.chain);effect["mode"]=mode;effect["force_N"]=f/1000.;effect["dt_s"]=.5;effect["impulse_N_s"]=.5*f/1000.;effect["work_J"]=(f/1000.)*(e.x-prev.x);
            out["effect"]=effect;out["returned_revision"]=e.rev;capture(e.tick);
        }catch(...){if(!sqlite3_get_autocommit(w))sql(w,"ROLLBACK");throw;}
    }
    void replay() const{
        sqlite3* db=reader.get();Event prev=genesis(c);int n=count(db);require(n>0&&n==head(db).rev,"row count or head mismatch");
        for(int t=0;t<n;t++){
            auto actual=byTick(db,t);Event want=prev;
            if(t){J p=parse(actual.payload);require(p["op"].asString()=="step"&&p["parent"].asInt()==prev.rev&&bytes(p["request_id"].asString())==actual.request,"accepted operation mismatch");
                c.binding(p);auto mode=p["mode"].asString();
                int f=0;if(mode=="control"){require(actual.wi.isEmpty()&&actual.wo.isEmpty(),"control private wire");f=p["force_mN"].asInt();}
                else if(mode=="policy"){require(Schedule::policy(prev.tick)&&actual.wi==bytes(sensor(prev.tick-1,prev.tick)["wire_hex"].asString())&&actual.wo.size()==8,"recorded policy or measurement mismatch");
                    auto op=B::fromHex(actual.wo);require(op.size()==4,"recorded action length");f=i32(op.constData());}
                else require(mode=="coast"&&actual.wi.isEmpty()&&actual.wo.isEmpty(),"coast operation");
                require(f>=-2000&&f<=2000&&prev.spent+std::abs(f)<=16000,"replay force/budget");
                want=advance(c,prev,str(actual.request),actual.payload,f,actual.wi,actual.wo);
            }
            require(actual.rev==want.rev&&actual.parent==want.parent&&actual.tick==want.tick&&actual.request==want.request&&actual.payload==want.payload&&actual.state()==want.state()&&actual.force==want.force&&actual.spent==want.spent&&actual.wi==want.wi&&actual.wo==want.wo&&actual.world==want.world&&actual.chain==want.chain&&actual.priv==want.priv,"event replay mismatch");
            prev=want;
        }
    }
    static J base(const std::string& cid,int idx,const std::string& op){
        J j;j["schema"]="R15_A0_TRACE_V1";j["case_id"]=cid;j["step_index"]=idx;j["op"]=op;j["status"]="OK";
        for(const char* k:{"reason","before","after","effect","receipt","policy","read","presentation","returned_revision"}){j[k]=J();}
        return j;
    }
public:
    I2Journal(const Config& cfg,const fs::path& p,Endpoint& ch,bool resume):c(cfg),path(p),channel(ch){
        require(!fs::is_symlink(path) && (resume ? fs::is_regular_file(path) : !fs::exists(path)),"invalid DB mode");
        open(!resume);if(resume)replay();
    }
    // E04: commit private prequential forecasts at a closed physical parent BEFORE the
    // separate step that executes their committed motor command and could create the target.
    void sealForecast(int now,int motor,bool deliver) {
        sqlite3* d=writer.get();sql(d,"BEGIN IMMEDIATE");
        try {
            auto e=head(d);int count_before=count(d);
            gate(e.tick==now&&now>0&&now%2&&now<=31&&Schedule::sample(now-1),"BAD_FORECAST_PARENT");
            auto wire=B::fromHex(bytes(word(sensor(now-1,now),"wire_hex")));
            if(!deliver)wire.replace(8,4,u32(uint32_t(-1)));
            channel.forecast(d,c,e,wire,motor);
            require(head(d).chain==e.chain&&count(d)==count_before,"forecast moved physics");
            sql(d,"COMMIT");
        }catch(...){if(!sqlite3_get_autocommit(d))sql(d,"ROLLBACK");throw;}
    }
    // E02: immutable private-only append at the exact existing physical head. No new clock tick.
    // seal uses the same scheduled A0 sensor that ordinary read-only sense exposes to its owner.
    // No full-state object, arbitrary history or database is passed to the research actor.
    void privateAppend(const J& request) {
        sqlite3* d=writer.get();sql(d,"BEGIN IMMEDIATE");
        try {
            const Event before=head(d);const int n=count(d);
            c.binding(request);gate(before.tick==5&&integer(request,"parent")==before.rev&&
                bytes(word(request,"parent_chain"))==before.chain,"BAD_PRIVATE_PARENT");
            const auto phase=word(request,"phase");
            B raw;
            if(phase=="seal"){
                fields(request,{"phase","actor_id","asset_id","body_id","sensor_id","parent","parent_chain"});
                J rec=sensor(4,before.tick);gate(rec["available_tick"].asInt()==5,"PRIVATE_NOT_READY");
                raw=B::fromHex(bytes(word(rec,"wire_hex")));
            }else {
                gate(phase=="teach","BAD_PRIVATE_PHASE");
                fields(request,{"phase","actor_id","asset_id","body_id","sensor_id","parent","parent_chain","goal_mm"});
            }
            channel.privateAppend(d,c,before,request,raw);
            require(n==count(d)&&head(d).chain==before.chain,"private append changed physics");
            sql(d,"COMMIT");
        }catch(...){if(!sqlite3_get_autocommit(d))sql(d,"ROLLBACK");throw;}
    }
    J initialRow(const std::string& cid) const {J j=base(cid,-1,"init");j["after"]=head(reader.get()).view();j["returned_revision"]=1;return j;}
    J execute(const std::string& cid,int idx,const J& op){
        std::string type=op.isObject()&&op["op"].isString()?op["op"].asString():"INVALID";
        const J before=head(reader.get()).view();J j=base(cid,idx,type);j["before"]=before;
        try{
            if(type=="step")step(op,j);
            else if(type=="sense"){c.binding(op);fields(op,{"op","at","actor_id","asset_id","body_id","sensor_id"});int at=integer(op,"at");j["receipt"]=sensor(at,head(reader.get()).tick);}
            else if(type=="read"){fields(op,{"op","at","reader","view"});gate(word(op,"reader")=="audit","BAD_AUTHORITY");
                int at=integer(op,"at");gate(at>=0,"BAD_OP");gate(at<=head(reader.get()).tick,"FUTURE_READ");auto view=word(op,"view");gate(view=="front"||view=="rear","BAD_OP");
                auto e=byTick(reader.get(),at);j["read"]=e.view();J presentation;presentation["view"]=view;presentation["revision"]=e.rev;presentation["projected_x_m"]=(view=="front"?1.:-1.)*(e.x-c.beacon);j["presentation"]=presentation;
            }else if(type=="reopen"){fields(op,{"op"});reader.reset();writer.reset();open(false);replay();}
            else if(type=="replay"){fields(op,{"op"});replay();}
            else throw Reject{"BAD_OP"};
        }catch(const Reject& err){j=base(cid,idx,type);j["before"]=before;j["status"]="REJECT";j["reason"]=err.code;}
        j["after"]=head(reader.get()).view();if(j["status"]=="REJECT"||j["status"]=="REPLAY"||type!="step")require(j["after"]==before,"nonmutating operation changed authority");return j;
    }
#ifdef R15_A0_FAULT_CONTROL
    bool fault_armed=false;J fault_capture;
    J witness(const B& id) const{return snapshot(reader.get(),id);}
#endif
};
} // namespace a0
