#pragma once
#include "history.hpp" // existing repository SQL query/guard/hash; gravity evolution is never used.
#include "r15_a1_native_wire.hpp"
#include <json/json.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <memory>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
namespace a1 {
using J=Json::Value;using B=QByteArray;using sandbox::require;using sandbox::Query;namespace fs=std::filesystem;
constexpr auto fixtureHash="c51d9d63258c700791d66e08d676764f79e596714a8a0e2fdc39f8c2998aecb0";
inline B bstr(const std::string& s){return B(s.data(),int(s.size()));}
inline std::string text(const B& b){return std::string(b.constData(),std::size_t(b.size()));}
inline B sint(int n){auto bytes=a1wire::pack(std::array<a1wire::I,1>{{n}});return B(reinterpret_cast<const char*>(bytes.data()),4);}
inline B hashParts(std::initializer_list<B> parts){B total;for(const B& p:parts){total+=sint(p.size());total+=p;}return sandbox::hash(total);}
inline B compact(const J& j){Json::StreamWriterBuilder b;b["indentation"]="";b["commentStyle"]="None";b["precision"]=17;return bstr(Json::writeString(b,j));}
inline J parse(const B& s){Json::CharReaderBuilder b;b["allowComments"]=false;b["collectComments"]=false;b["allowTrailingCommas"]=false;b["rejectDupKeys"]=true;b["failIfExtra"]=true;b["strictRoot"]=true;b["allowSpecialFloats"]=false;b["stackLimit"]=32;
    std::unique_ptr<Json::CharReader> reader(b.newCharReader());J r;std::string why;require(reader->parse(s.constData(),s.constData()+s.size(),&r,&why),"invalid JSON");return r;}
inline B load(const fs::path& f,std::uintmax_t lim){require(fs::is_regular_file(f)&&!fs::is_symlink(f)&&fs::file_size(f)<=lim,"input file/size");std::ifstream s(f,std::ios::binary);require(bool(s),"file open");std::string v((std::istreambuf_iterator<char>(s)),{});require(!s.bad(),"file read");return bstr(v);}
inline void keys(const J& j,std::initializer_list<const char*> ks){require(j.isObject()&&j.size()==ks.size(),"object keys");for(auto k:ks)require(j.isMember(k),"missing key");}
inline int integer(const J& j,int lo,int hi){require((j.type()==Json::intValue||j.type()==Json::uintValue)&&j.isInt(),"integer type");int x=j.asInt();require(x>=lo&&x<=hi,"integer range");return x;}
inline bool boolean(const J& j){require(j.isBool(),"boolean type");return j.asBool();}
template<std::size_t N> inline std::array<int,N> ints(const J& v,int lo,int hi){require(v.isArray()&&v.size()==N,"vector shape");std::array<int,N>a{};for(std::size_t i=0;i<N;++i)a[i]=integer(v[Json::ArrayIndex(i)],lo,hi);return a;}
template<class T,std::size_t N> inline J arr(const std::array<T,N>& v){J r(Json::arrayValue);for(T x:v){require(std::isfinite(double(x)),"nonfinite vector");r.append(x);}return r;}
inline bool safeId(const std::string& s){return !s.empty()&&s.size()<=48&&std::all_of(s.begin(),s.end(),[](char c){return(c>='0'&&c<='9')||(c>='A'&&c<='Z')||(c>='a'&&c<='z')||c=='_'||c=='-';});}
inline int sign(int x){return(x>0)-(x<0);}
struct Config {
    J raw;std::string id;std::array<int,3> mass,origin,q0,v0,walk;std::array<int,5> gravity;int axis,act,peer,partner,primary,grid,mount,phase,mark,price,pref,goal,coupon,prior;bool ep,eg,er;std::optional<int> first,last;
    explicit Config(const J& j):raw(j){
        keys(j,{"id","plant","meters","schedule"});require(j["id"].isString(),"id type");id=j["id"].asString();require(safeId(id),"invalid file id");
        const auto& a=j["plant"];keys(a,{"mass_g","rail_origins_um","initial_offset_um","initial_velocity_um_s","axis_sign","source_walk","uniform_accel_um_s2","link_slots","actuator_slot","goal_peer_slot"});
        mass=ints<3>(a["mass_g"],1000,1000);origin=ints<3>(a["rail_origins_um"],-32000000,32000000);q0=ints<3>(a["initial_offset_um"],-4000000,4000000);v0=ints<3>(a["initial_velocity_um_s"],-2000000,2000000);
        walk=ints<3>(a["source_walk"],0,2);require(std::set<int>(walk.begin(),walk.end()).size()==3,"stable slot walk");gravity=ints<5>(a["uniform_accel_um_s2"],-500000,500000);require(gravity[4]==0,"terminal forcing");
        axis=integer(a["axis_sign"],-1,1);require(a1wire::sgn(axis),"axis orientation");act=integer(a["actuator_slot"],0,2);peer=integer(a["goal_peer_slot"],0,2);auto edge=ints<2>(a["link_slots"],0,2);
        require(act!=peer&&edge[0]!=edge[1]&&(edge[0]==act||edge[1]==act),"physical edge");partner=edge[0]==act?edge[1]:edge[0];require(v0[act]==v0[partner],"incompatible initial constrained velocity");
        const auto& m=j["meters"];keys(m,{"primary_slot","grid_slot","mount_follows_slot","grid_phase_um","ruler_mark_um","shutter_open","shutter_phase","primary_exposed","grid_exposed","ruler_exposed"});
        primary=integer(m["primary_slot"],0,2);grid=integer(m["grid_slot"],0,2);require(grid==peer,"anchored independent optical rail");mount=m["mount_follows_slot"].isNull()?-1:integer(m["mount_follows_slot"],0,2);require(mount==-1||mount==act,"mount binding");
        phase=integer(m["grid_phase_um"],0,3125);require(phase==0||phase==3125,"grid phase");mark=integer(m["ruler_mark_um"],-32000000,32000000);
        const J& aperture=m["shutter_open"];require(aperture.isArray()&&aperture.size()==2,"aperture");bool ap0=boolean(aperture[0]),ap1=boolean(aperture[1]);prior=500*(int(ap0)+int(ap1));bool open=integer(m["shutter_phase"],0,1)?ap1:ap0;
        bool p=boolean(m["primary_exposed"]),g=boolean(m["grid_exposed"]),r=boolean(m["ruler_exposed"]);ep=open&&p;eg=open&&g;er=open&&r;
        const auto& s=j["schedule"];keys(s,{"price_milli","preferred_probe_sign","target_sign","first_mN","last_mN","coupon_milli"});
        price=integer(s["price_milli"],0,1000);require(price==100||price==250||price==450,"public tariff");pref=integer(s["preferred_probe_sign"],-1,1);goal=integer(s["target_sign"],-1,1);require(a1wire::sgn(pref)&&a1wire::sgn(goal),"public sign");
        if(!s["first_mN"].isNull()){first=integer(s["first_mN"],-1000,1000);require(a1wire::first(*first),"first primitive");}
        if(!s["last_mN"].isNull()){last=integer(s["last_mN"],-2000,2000);require(a1wire::last(*last),"terminal load");}
        coupon=integer(s["coupon_milli"],0,100);require(coupon==0||(coupon==100&&first&&*first==0),"coupon applies to known passive instrument");
    }
    B binding()const{B b;for(int x:{act,peer,partner,axis,origin[0],origin[1],origin[2]})b+=sint(x);return b;}
};
struct Kinematics{std::array<double,3> q{},v{};double effort=0,impulse=0;int fee=0;};
inline Kinematics initial(const Config& c){Kinematics s;for(int i:c.walk){s.q[i]=c.q0[i]/1000000.;s.v[i]=c.v0[i]/1000000.;}return s;}
inline J encode(const Config& c,const Kinematics& k){J s;double ke=0;std::array<double,3> gx{},kg{};for(int i:c.walk){gx[i]=c.origin[i]/1000000.+c.axis*k.q[i];kg[i]=c.mass[i]/1000.;ke+=.5*kg[i]*k.v[i]*k.v[i];}
    s["q_m"]=arr(k.q);s["world_x_m"]=arr(gx);s["v_m_s"]=arr(k.v);s["mass_kg"]=arr(kg);s["kinetic_J"]=ke;s["effort_N_s"]=k.effort;s["net_actuator_impulse_N_s"]=k.impulse;s["fee_paid_milli"]=k.fee;return s;}
inline Kinematics decode(const J& s){Kinematics k;for(int i=0;i<3;++i){k.q[i]=s["q_m"][i].asDouble();k.v[i]=s["v_m_s"][i].asDouble();}k.effort=s["effort_N_s"].asDouble();k.impulse=s["net_actuator_impulse_N_s"].asDouble();k.fee=s["fee_paid_milli"].asInt();return k;}
inline J step(const Config& c,int tick,int applied,int debit,const std::string& source,Kinematics& s){
    require(tick>=0&&tick<5&&a1wire::last(applied)&&debit>=0,"physical authority bounds");constexpr double h=.5;const double force=applied/1000.,g=c.gravity[tick]/1000000.;
    std::array<double,3> C{},ext{},react{},mass{};C[c.act]=1;C[c.partner]=-1;double numerator=0,den=0;
    for(int i:c.walk){mass[i]=c.mass[i]/1000.;ext[i]=mass[i]*g+(i==c.act?force:0);numerator+=C[i]*ext[i]/mass[i];den+=C[i]*C[i]/mass[i];}
    require(den>0,"singular joint");const double lambda=numerator/den;double externalWork=0,bgWork=0,conWork=0,deltaK=0,deltaP=0;auto prior=s;
    for(int i:c.walk){react[i]=-C[i]*lambda;double accel=(ext[i]+react[i])/mass[i];s.q[i]=prior.q[i]+h*prior.v[i]+.5*h*h*accel;s.v[i]=prior.v[i]+h*accel;
        const double dq=s.q[i]-prior.q[i];if(i==c.act)externalWork=force*dq;bgWork+=mass[i]*g*dq;conWork+=react[i]*dq;deltaK+=.5*mass[i]*(s.v[i]*s.v[i]-prior.v[i]*prior.v[i]);deltaP+=mass[i]*(s.v[i]-prior.v[i]);}
    s.effort+=std::abs(force)*h;s.impulse+=force*h;s.fee+=debit;
    require(std::abs((s.q[c.act]-s.q[c.partner])-(c.q0[c.act]-c.q0[c.partner])/1000000.)<=1e-12&&std::abs(s.v[c.act]-s.v[c.partner])<=1e-12,"joint drift");
    require(std::abs(deltaP-h*((mass[0]+mass[1]+mass[2])*g+force))<=1e-12&&std::abs(deltaK-externalWork-bgWork)<=1e-12&&std::abs(conWork)<=1e-12,"physical ledger inconsistency");
    J e;e["source_tick"]=tick;e["dt_s"]=h;e["g_m_s2"]=g;e["actuator_slot"]=c.act;e["actuator_force_N"]=force;e["external_force_N"]=arr(ext);e["constraint_force_N"]=arr(react);e["lambda_N"]=lambda;
    e["actuator_work_J"]=externalWork;e["background_work_J"]=bgWork;e["constraint_work_J"]=conWork;e["delta_kinetic_J"]=deltaK;e["debit_milli"]=debit;e["force_source"]=source;return e;
}
}
