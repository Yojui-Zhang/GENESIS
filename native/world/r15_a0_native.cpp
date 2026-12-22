#include "r15_a0_native_journal.hpp"
#include <iostream>
namespace {
using namespace a0;
void noSides(const fs::path& p){for(const auto* suffix:{"-wal","-shm","-journal"})require(!fs::exists(p.string()+suffix),"uncheckpointed/occupied sidecar");}
void verifyDB(const fs::path& p){noSides(p);sqlite3* d=nullptr;auto rc=sqlite3_open_v2(p.c_str(),&d,SQLITE_OPEN_READONLY,nullptr);
    std::unique_ptr<sqlite3,decltype(&sqlite3_close)> ro(d,sqlite3_close);require(rc==SQLITE_OK&&sqlite3_db_readonly(d,"main")==1,"sealed sqlite");Query q(d,"PRAGMA quick_check");require(q.row()&&q.blob(0)=="ok","sqlite integrity_check");}
bool fresh(const fs::path& p){return !p.empty()&&!fs::exists(p)&&!fs::is_symlink(p)&&fs::is_directory(fs::absolute(p).parent_path())&&fs::create_directory(p);}
#ifndef R15_A0_FAULT_CONTROL
int run(int argc,char** argv){
    require(argc==5&&std::string(argv[1])=="--cases"&&std::string(argv[3])=="--out","usage: r15-a0-world --cases FILE --out NEW");
    fs::path input=argv[2],output=argv[4];B original=load(input,2*1024*1024);J data=parse(original);
    fields(data,{"schema","cases"});gate(word(data,"schema")=="R15_A0_CASES_V1"&&data["cases"].isArray()&&!data["cases"].empty()&&data["cases"].size()<=96,"BAD_OP");
    std::set<std::string> names;for(const auto& k:data["cases"]){fields(k,{"case_id","initial","ops"});auto id=word(k,"case_id");gate(idok(id)&&names.insert(id).second&&k["ops"].isArray()&&k["ops"].size()<=128,"BAD_OP");Config cfg(k["initial"]);(void)cfg;}
    require(fresh(output)&&fs::create_directory(output/"db"),"output must be fresh");auto bin=fs::canonical("/proc/self/exe").parent_path();
    J report;report["schema"]="R15_A0_RUN_V1";report["cases_sha256"]=str(sandbox::hash(original));report["world_binary_sha256"]=str(sandbox::hash(load(bin/"r15-a0-world",16U<<20)));report["policy_binary_sha256"]=str(sandbox::hash(load(bin/"r15-a0-policy",8U<<20)));report["db_sha256"]=J(Json::objectValue);
    int nops=0,reject=0,calls=0;
    {Channel channel(bin/"r15-a0-policy",output);std::ofstream trace(output/"trace.jsonl",std::ios::binary);require(bool(trace),"trace open");
        auto emitrow=[&](const J& j){trace<<str(compact(j))<<"\n";trace.flush();require(bool(trace),"trace output");};
        for(const auto& k:data["cases"]){Config cfg(k["initial"]);auto id=k["case_id"].asString();auto dbfile=output/"db"/(id+".sqlite");
            {Journal journal(cfg,dbfile,channel);emitrow(journal.initialRow(id));int ix=0;
                for(const auto& op:k["ops"]){auto row=journal.execute(id,ix++,op);++nops;if(row["status"]=="REJECT")++reject;emitrow(row);}
            }verifyDB(dbfile);report["db_sha256"][id]=str(sandbox::hash(load(dbfile,8U<<20)));
        }calls=channel.calls;
    }
    report["status"]="COMPLETE";report["n_cases"]=int(names.size());report["n_ops"]=nops;report["rejected_ops"]=reject;report["policy_calls"]=calls;
    report["trace_sha256"]=str(sandbox::hash(load(output/"trace.jsonl",16U<<20)));report["transport_sha256"]=str(sandbox::hash(load(output/"policy-transport.bin",2U<<20)));
    report["policy_process_sha256"]=str(sandbox::hash(load(output/"policy-process.jsonl",2U<<20)));save(output/"run.json",compact(report)+"\n");
    std::cout<<"COMPLETE cases="<<names.size()<<" operations="<<nops<<" policy_processes="<<calls<<"\n";return 0;
}
#else
J setstep(const J& config,const char* mode,const char* who,const char* req,int parent){
    J x;x["op"]="step";x["mode"]=mode;x["principal"]=who;x["request_id"]=req;x["parent"]=parent;x["unit"]="mN";
    for(const char* k:{"actor_id","asset_id","body_id","sensor_id"})x[k]=config[k];return x;
}
int run(int argc,char** argv){
    require(argc==3&&std::string(argv[1])=="--out","usage: r15-a0-txn-fault --out NEW");
    fs::path out=argv[2];require(fresh(out),"fault output must be fresh");fs::path db=out/"txn.sqlite";J c;
    c["actor_id"]="Actor";c["asset_id"]="Rail";c["body_id"]="Body";c["sensor_id"]="Eye";c["x_m"]=0;c["v_m_s"]=0;c["mass_kg"]=1;c["beacon_x_m"]=1.5;c["occluded_ticks"]=J(Json::arrayValue);
    J r;r["schema"]="R15_A0_TXN_FAULT_V1";r["case_id"]="A0-TXN-FAULT1";J act=setstep(c,"policy","actor","SameRequest",2);const B key("SameRequest");
    {Config cfg(c);Channel ch(fs::canonical("/proc/self/exe").parent_path()/"r15-a0-policy",out);Journal w(cfg,db,ch);
        auto coast=w.execute("Txn",0,setstep(c,"coast","clock","Coast",1));require(coast["status"]=="OK","prepare fault state");
        r["before"]=w.witness(key);w.fault_armed=true;r["injected"]=w.execute("Txn",1,act);r["tentative_writer"]=w.fault_capture["tentative_writer"];r["concurrent_reader"]=w.fault_capture["concurrent_reader"];r["after_rollback"]=w.witness(key);
        J reopen;reopen["op"]="reopen";require(w.execute("Txn",2,reopen)["status"]=="OK","reopen fault");r["after_reopen"]=w.witness(key);
        r["retry"]=w.execute("Txn",3,act);r["after_good"]=w.witness(key);r["repeat"]=w.execute("Txn",4,act);r["after_repeat"]=w.witness(key);r["policy_calls"]=ch.calls;
    }
    verifyDB(db);r["db_sha256"]=str(sandbox::hash(load(db,8U<<20)));const J& a=r["before"];const J& b=r["tentative_writer"];
    bool ok=a["rows"].asInt()==2&&!a["request_present"].asBool()&&b["rows"].asInt()==3&&b["request_present"].asBool()&&b["head"]["effort_N_s"].asDouble()>a["head"]["effort_N_s"].asDouble()&&b["head"]["private_sha256"]!=a["head"]["private_sha256"]&&r["injected"]["status"]=="REJECT"&&r["injected"]["reason"]=="TXN_FAULT_INJECTED"&&r["concurrent_reader"]==a&&r["after_rollback"]==a&&r["after_reopen"]==a&&r["retry"]["status"]=="OK"&&r["repeat"]["status"]=="REPLAY"&&r["after_good"]==b&&r["after_repeat"]==b&&r["policy_calls"].asInt()==2;
    r["status"]=ok?"PASS":"FAIL";save(out/"fault.json",compact(r)+"\n");std::cout<<"A0-TXN-FAULT1 "<<(ok?"PASS":"FAIL")<<"\n";return ok?0:2;
}
#endif
}
int main(int argc,char** argv){umask(0077);try{return run(argc,argv);}catch(const a0::Reject& e){std::cerr<<"REJECT_INPUT "<<e.code<<"\n";return 2;}catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<"\n";return 3;}}
