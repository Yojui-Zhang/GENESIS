#include "r15_a1_native_journal.hpp"
#include <iostream>
namespace {
using namespace a1;
void cleanDir(const fs::path& out){auto p=out.parent_path();require(fs::is_directory(p)&&fs::canonical(p)==p&&!fs::exists(out)&&!fs::is_symlink(out)&&fs::create_directory(out),"fresh real output directory required");}
void freshFile(const fs::path& p){int fd=::open(p.c_str(),O_CREAT|O_EXCL|O_NOFOLLOW|O_WRONLY|O_CLOEXEC,0600);require(fd>=0,"fresh input/output file required");require(::close(fd)==0,"file close");}
void completedDb(const fs::path& p){for(const char* s:{"-journal","-wal","-shm"})require(!fs::exists(p.string()+s),"database is not standalone");DB ro(p,SQLITE_OPEN_READONLY);
    require(sqlite3_db_readonly(ro.d,"main")==1,"final database is not read-only");Query q(ro.d,"PRAGMA quick_check");require(q.row()&&q.blob(0)=="ok","database quick_check");
    Query n(ro.d,"SELECT count(*),min(tick),max(tick) FROM events");require(n.row()&&n.number(0)==6&&n.number(1)==0&&n.number(2)==5,"database incomplete");}
void fixedHeader(const J& j){keys(j,{"schema","units","apparatus","cases"});require(j["schema"].isString()&&j["schema"].asString()=="R15_A1_CASES_V1","unexpected input protocol");
    const auto& u=j["units"];keys(u,{"acceleration","coordinates","diagnostic_price","force","geometry","mass","step_duration","velocity"});
    require(u["mass"].asString()=="g"&&u["geometry"].asString()=="um"&&u["velocity"].asString()=="um/s"&&u["acceleration"].asString()=="um/s^2"&&u["step_duration"].asString()=="us"&&u["force"].asString()=="mN","SI input convention");
    const auto& a=j["apparatus"];keys(a,{"endpoint_ticks","final_tick","fixed_input_bytes","fixed_output_bytes","grid_pitch_um","physical_slot_count","probe_multipliers","terminal_decision_tick","tick_us","wire_version","x_release_tick","y_release_tick"});
    require(ints<2>(a["endpoint_ticks"],0,5)==std::array<int,2>{{1,2}}&&ints<3>(a["probe_multipliers"],-2,1)==std::array<int,3>{{1,-2,1}},"public temporal apparatus");
    for(auto entry:std::initializer_list<std::pair<const char*,int>>{{"final_tick",5},{"fixed_input_bytes",64},{"fixed_output_bytes",16},{"grid_pitch_um",15625},{"physical_slot_count",3},{"terminal_decision_tick",4},{"tick_us",500000},{"wire_version",1},{"x_release_tick",3},{"y_release_tick",4}})integer(a[entry.first],entry.second,entry.second);
    require(j["cases"].isArray()&&j["cases"].size()==168,"wrong public full denominator");}
int world(int argc,char** v){
    require(argc==5&&std::string(v[1])=="--cases"&&std::string(v[3])=="--out","usage: r15-a1-world --cases CASES.json --out NEW_DIR");
    const fs::path fixture=v[2];B corpus=load(fixture,2U<<20);require(corpus.size()==107005&&sandbox::hash(corpus)==fixtureHash,"not the preregistered public input");
    J doc=parse(corpus);fixedHeader(doc);std::vector<Config> cases;std::set<std::string> ids;for(const auto& j:doc["cases"]){cases.emplace_back(j);require(ids.insert(cases.back().id).second,"duplicate administrative case ID");}
    const fs::path dst=fs::absolute(v[4]).lexically_normal();cleanDir(dst);require(fs::create_directory(dst/"db"),"fresh DB folder");
    auto bin=fs::canonical("/proc/self/exe").parent_path();a1ipc::Child relay(bin/"r15-a1-transport","r15-a1-transport",dst.string());
    std::ofstream trace(dst/"trace.jsonl",std::ios::binary);require(bool(trace),"open raw trace");int n=0,steps=0,interactions=0;
    for(const auto& c:cases){fs::path path=dst/"db"/(c.id+".sqlite");freshFile(path);
        {Journal j(c,path);for(int t=0;t<=5;++t){if(t){j.advance(t-1,relay);++steps;}Event e=j.saved(t);
            require(e.rev==t+1&&e.parent==t&&e.tick==t,"wrong event ancestry");if(!e.in.isEmpty())++interactions;
            B line=compact(e.trace(c.id));trace.write(line.constData(),line.size());trace.put('\n');trace.flush();require(bool(trace),"write raw trace");++n;}}
        completedDb(path);
    }
    a1ipc::closefd(relay.send);unsigned char extra=0;require(a1ipc::readSome(relay.receive,&extra,1)==0,"extra custody reply");a1ipc::closefd(relay.receive);require(relay.wait()==0,"relay incomplete");
    trace.close();require(bool(trace),"flush raw trace");require(n==1008&&steps==840&&interactions==504&&fs::file_size(dst/"policy-transport.bin")==40320,"full public execution/custody denominator");
    J r;r["schema"]="R15_A1_RUN_V1";r["status"]="COMPLETE";r["n_cases"]=int(cases.size());r["n_snapshots"]=n;r["n_transitions"]=steps;r["policy_calls"]=interactions;r["cases_sha256"]=text(sandbox::hash(corpus));r["trace_sha256"]=text(sandbox::hash(load(dst/"trace.jsonl",32U<<20)));
    B result=compact(r)+"\n";auto f=dst/"run.json";freshFile(f);std::ofstream os(f,std::ios::binary);os.write(result.constData(),result.size());os.close();require(bool(os),"flush run");
    std::cout<<"COMPLETE cases="<<cases.size()<<" transitions="<<steps<<" policy exchanges="<<interactions<<" (unscored)\n";return 0;
}
}
int main(int n,char**v){::umask(0077);::signal(SIGPIPE,SIG_IGN);try{return world(n,v);}catch(const std::exception& x){std::cerr<<"WORLD HOLD: "<<x.what()<<"\n";return 2;}}
