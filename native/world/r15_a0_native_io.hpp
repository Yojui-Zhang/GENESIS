#pragma once
#include "history.hpp"
#include <json/json.h>
#include <array>
#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <initializer_list>
#include <limits>
#include <cstdlib>
#include <iterator>
#include <map>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
#include <dirent.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

namespace a0 {
namespace fs=std::filesystem;
using J=Json::Value; using B=QByteArray; using sandbox::Query; using sandbox::require;
struct Reject {std::string code;};
inline void gate(bool ok,const char* code){if(!ok)throw Reject{code};}
inline B bytes(const std::string& s){return B(s.data(),int(s.size()));}
inline std::string str(const B& b){return std::string(b.constData(),size_t(b.size()));}
inline B compact(const J& j){Json::StreamWriterBuilder b;b["indentation"]="";b["commentStyle"]="None";b["precision"]=17;return bytes(Json::writeString(b,j));}
inline J parse(const B& s){Json::CharReaderBuilder b;b["allowComments"]=false;b["collectComments"]=false;b["allowTrailingCommas"]=false;b["rejectDupKeys"]=true;b["failIfExtra"]=true;b["strictRoot"]=true;b["allowSpecialFloats"]=false;b["stackLimit"]=32;std::unique_ptr<Json::CharReader> p(b.newCharReader());J v;std::string err;require(p->parse(s.constData(),s.constData()+s.size(),&v,&err),"invalid JSON");return v;}
inline B load(const fs::path& p,size_t limit){require(fs::is_regular_file(p)&&!fs::is_symlink(p)&&fs::file_size(p)<=limit,"invalid input file");std::ifstream f(p,std::ios::binary);require(bool(f),"open input");std::string s((std::istreambuf_iterator<char>(f)),{});return bytes(s);}
inline void save(const fs::path& p,const B& s){require(!fs::exists(p),"occupied path");std::ofstream f(p,std::ios::binary);f.write(s.constData(),s.size());f.close();require(bool(f),"write output");}
inline void sql(sqlite3* db,const char* stmt){require(sqlite3_exec(db,stmt,nullptr,nullptr,nullptr)==SQLITE_OK,"database statement failed");}
inline std::string word(const J& o,const char* key){gate(o.isObject()&&o.isMember(key)&&o[key].isString(),"BAD_OP");return o[key].asString();}
inline int integer(const J& o,const char* key){gate(o.isObject()&&o.isMember(key)&&(o[key].type()==Json::intValue||o[key].type()==Json::uintValue)&&o[key].isInt(),"BAD_OP");return o[key].asInt();}
inline bool idok(const std::string& s){auto alpha=[](char c){return (c>='A'&&c<='Z')||(c>='a'&&c<='z');};return !s.empty()&&s.size()<=40&&alpha(s[0])&&std::all_of(s.begin(),s.end(),[&](char c){return alpha(c)||(c>='0'&&c<='9')||c=='_'||c=='-';});}
inline void fields(const J& o,std::initializer_list<const char*> names){gate(o.isObject()&&o.size()==names.size(),"BAD_OP");for(auto k:names)gate(o.isMember(k),"BAD_OP");}
inline B u32(uint32_t n){B b(4,'\0');for(int i=0;i<4;++i)b[i]=char((n>>(8*(3-i)))&255);return b;}
inline int32_t i32(const char* p){uint32_t n=0;for(int k=0;k<4;k++)n=(n<<8)|uint8_t(p[k]);int32_t v;std::memcpy(&v,&n,4);return v;}
inline B f64(double x){static_assert(sizeof(double)==8&&std::numeric_limits<double>::is_iec559,"IEEE double");uint64_t n;std::memcpy(&n,&x,8);B b(8,'\0');for(int i=0;i<8;++i)b[i]=char((n>>(8*(7-i)))&255);return b;}
inline double unf64(const char* p){uint64_t n=0;for(int i=0;i<8;++i)n=(n<<8)|uint8_t(p[i]);double x;std::memcpy(&x,&n,8);return x;}
inline B H(std::initializer_list<B> parts){B b;for(const auto& p:parts){b+=u32(uint32_t(p.size()));b+=p;}return sandbox::hash(b);}
struct Config {
    J initial;B material;double x,v,m,beacon;std::set<int> masked;
    explicit Config(const J& a):initial(a),material(compact(a)){
        fields(a,{"actor_id","asset_id","body_id","sensor_id","x_m","v_m_s","mass_kg","beacon_x_m","occluded_ticks"});
        std::set<std::string> names;for(const char* k:{"actor_id","asset_id","body_id","sensor_id"}){auto s=word(a,k);gate(idok(s)&&names.insert(s).second,"BAD_OP");}
        auto n=[&](const char* k,double lo,double hi){gate(a[k].isNumeric()&&!a[k].isBool(),"BAD_OP");double y=a[k].asDouble();gate(std::isfinite(y)&&y>=lo&&y<=hi,"BAD_OP");return y;};
        x=n("x_m",-32,32);v=n("v_m_s",-4,4);m=n("mass_kg",.25,8);beacon=n("beacon_x_m",-32,32);
        gate(a["occluded_ticks"].isArray(),"BAD_OP");for(auto& z:a["occluded_ticks"]){gate((z.type()==Json::intValue||z.type()==Json::uintValue)&&z.isInt(),"BAD_OP");int k=z.asInt();gate((k==0||k==2||k==4)&&masked.insert(k).second,"BAD_OP");}
    }
    void binding(const J& o) const {for(const char* k:{"actor_id","asset_id","body_id","sensor_id"})gate(o.isMember(k)&&o[k].isString()&&o[k]==initial[k],"BAD_BINDING");}
};
struct Event {
    int rev=0,parent=0,tick=0,force=0,spent=0;double x=0,v=0,m=1;
    B request,payload,wi,wo,world,chain,priv;
    B state() const{return f64(x)+f64(v)+f64(m);}
    J view() const{J j;j["revision"]=rev;j["tick"]=tick;j["x_m"]=x;j["v_m_s"]=v;j["mass_kg"]=m;j["effort_N_s"]=spent/2000.;j["kinetic_J"]=.5*m*v*v;j["world_sha256"]=str(world);j["event_sha256"]=str(chain);j["private_sha256"]=str(priv);return j;}
};
inline void stamp(Event& e,const B& previous,const Config& c){e.world=H({"A0.world.1",c.material,u32(e.tick),e.state(),u32(e.spent),e.priv});e.chain=H({"A0.event.1",previous,u32(e.rev),u32(e.parent),e.request,e.payload,u32(uint32_t(e.force)),e.wi,e.wo,e.world});}
inline Event genesis(const Config& c){Event e;e.rev=1;e.x=c.x;e.v=c.v;e.m=c.m;e.request="_GenesisRoot";J j;j["op"]="init";j["initial"]=c.initial;e.payload=compact(j);e.priv=H({"A0.private.empty.1"});stamp(e,B(),c);return e;}
inline Event advance(const Config& c,const Event& p,const std::string& id,const B& payload,int f,const B& wi,const B& wo){Event e;e.rev=p.rev+1;e.parent=p.rev;e.tick=p.tick+1;e.x=p.x+.5*p.v+.125*(f/1000.)/p.m;e.v=p.v+.5*(f/1000.)/p.m;e.m=p.m;e.force=f;e.spent=p.spent+std::abs(f);e.request=bytes(id);e.payload=payload;e.wi=wi;e.wo=wo;e.priv=wi.isEmpty()?p.priv:H({"A0.private.1",p.priv,wi,wo});stamp(e,p.chain,c);return e;}
inline Event row(Query& q){Event e;e.rev=int(q.number(0));e.parent=int(q.number(1));e.tick=int(q.number(2));e.request=q.blob(3);e.payload=q.blob(4);B s=q.blob(5);require(s.size()==24,"state length");e.x=unf64(s.constData());e.v=unf64(s.constData()+8);e.m=unf64(s.constData()+16);e.force=int(q.number(6));e.spent=int(q.number(7));e.wi=q.blob(8);e.wo=q.blob(9);e.world=q.blob(10);e.chain=q.blob(11);e.priv=q.blob(12);return e;}
inline Event byTick(sqlite3* d,int t){Query q(d,"SELECT * FROM events WHERE tick=?");q.bind(1,qint64(t));require(q.row(),"uncommitted tick");return row(q);}
inline Event head(sqlite3* d){Query q(d,"SELECT * FROM events ORDER BY revision DESC LIMIT 1");require(q.row(),"missing head");return row(q);}
inline int count(sqlite3* d){Query q(d,"SELECT count(*) FROM events");require(q.row(),"count");return int(q.number(0));}
inline Event byRequest(sqlite3* d,const B& id){Query q(d,"SELECT * FROM events WHERE request_id=?");q.bind(1,id);return q.row()?row(q):Event{};}
inline void insert(sqlite3* d,const Event& e){Query q(d,"INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)");q.bind(1,qint64(e.rev));q.bind(2,qint64(e.parent));q.bind(3,qint64(e.tick));q.bind(4,e.request);q.bind(5,e.payload);q.bind(6,e.state());q.bind(7,qint64(e.force));q.bind(8,qint64(e.spent));q.bind(9,e.wi.isEmpty()?B("",0):e.wi);q.bind(10,e.wo.isEmpty()?B("",0):e.wo);q.bind(11,e.world);q.bind(12,e.chain);q.bind(13,e.priv);q.row();}
struct Channel {
    fs::path program;std::ofstream raw,log;int calls=0;
    Channel(fs::path bin,fs::path out):program(fs::canonical(bin)),raw(out/"policy-transport.bin",std::ios::binary),log(out/"policy-process.jsonl"){require(raw&&log&&fs::is_regular_file(program)&&!fs::is_symlink(bin),"policy transport open");}
    static void exactWrite(int fd,const char* p,size_t n){while(n){ssize_t r=::write(fd,p,n);if(r<0&&errno==EINTR)continue;require(r>0,"write policy");p+=r;n-=size_t(r);}}
    B invoke(const B& input){
        require(input.size()==16,"policy frame");int in[2],out[2];require(::pipe(in)==0&&::pipe(out)==0,"policy pipe");auto name=program.string();pid_t child=::fork();require(child>=0,"fork policy");
        if(child==0){if(dup2(in[0],0)<0||dup2(out[1],1)<0)_exit(122);int z=open("/dev/null",O_WRONLY);if(z<0||dup2(z,2)<0||chdir("/")<0)_exit(123);
            DIR* ds=opendir("/proc/self/fd");if(!ds)_exit(124);int keep=dirfd(ds);
            while(auto* en=readdir(ds)){char* last=nullptr;long fd=strtol(en->d_name,&last,10);if(last!=en->d_name&&!*last&&fd>2&&fd!=keep)close(int(fd));}closedir(ds);
            char title[]="r15-a0-policy";char* const av[]={title,nullptr};char env[]="LC_ALL=C";char* const ep[]={env,nullptr};execve(name.c_str(),av,ep);_exit(125);
        }
        ++calls;close(in[0]);close(out[1]);exactWrite(in[1],input.constData(),16);close(in[1]);
        B result;char t[16];for(;;){ssize_t got=::read(out[0],t,sizeof(t));if(got<0&&errno==EINTR)continue;require(got>=0&&result.size()+got<=4,"policy output length");if(!got)break;result.append(t,int(got));}close(out[0]);
        int status=0;pid_t w;do{w=waitpid(child,&status,0);}while(w<0&&errno==EINTR);require(w==child,"wait policy");int rc=WIFEXITED(status)?WEXITSTATUS(status):128+(WIFSIGNALED(status)?WTERMSIG(status):0);
        raw.write(input.constData(),input.size());raw.write(result.constData(),result.size());raw.flush();
        J entry;entry["ordinal"]=calls-1;entry["pid"]=int(child);entry["exit_code"]=rc;entry["input_bytes"]=input.size();entry["output_bytes"]=result.size();log<<str(compact(entry))<<"\n";log.flush();require(log&&raw&&rc==0&&result.size()==4,"policy child failure");return result;
    }
};
} // namespace a0
