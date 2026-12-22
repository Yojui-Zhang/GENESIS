#pragma once
#include "r15_a2_wire.hpp"
#include "r15_a1_native_ipc.hpp"
#include <QCryptographicHash>
#include <json/json.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <cmath>
#include <cctype>
#include <iterator>
#include <algorithm>
#include <fstream>
#include <filesystem>
#include <map>
#include <vector>
#include <memory>
#include <set>
#include <iostream>
#include <sstream>
#include <chrono>
namespace a2{
using namespace a2w; namespace fs=std::filesystem; using J=Json::Value;using T=std::pair<std::string,J>;
inline J obj(std::initializer_list<T> v){J a(Json::objectValue);for(auto& p:v)a[p.first]=p.second;return a;}
inline J arr(std::initializer_list<J> v){J a(Json::arrayValue);for(auto& x:v)a.append(x);return a;}
inline S js(const J& a){Json::StreamWriterBuilder w;w["indentation"]="";w["commentStyle"]="None";return Json::writeString(w,a);}
inline J parse(const S& s){Json::CharReaderBuilder b;b["collectComments"]=false;b["rejectDupKeys"]=true;b["failIfExtra"]=true;std::unique_ptr<Json::CharReader> r(b.newCharReader());J j;S e;ck(r->parse(s.data(),s.data()+s.size(),&j,&e),"invalid JSON");return j;}
inline S str(const J& j){ck(j.isString(),"expected string");return j.asString();}
inline int num(const J& j){ck(j.type()==Json::intValue||j.type()==Json::uintValue,"expected integer");return j.asInt();}
inline S safe(const J& x){auto s=str(x);ck(!s.empty()&&s.size()<64&&std::all_of(s.begin(),s.end(),[](unsigned char c){return isalnum(c)||c=='_'||c=='-';}),"invalid token");return s;}
inline S hex(const S& s){return QByteArray(s.data(),int(s.size())).toHex().toStdString();}
inline S unhex(const S& s){auto b=QByteArray::fromHex(QByteArray::fromStdString(s)).toStdString();ck(hex(b)==s,"bad hex");return b;}
inline S hash(const S& s){return QCryptographicHash::hash(QByteArray(s.data(),int(s.size())),QCryptographicHash::Sha256).toHex().toStdString();}
inline S parts(std::initializer_list<S> v){S b;for(auto& p:v)b+=i32(int(p.size()))+p;return hash(b);}
inline S opt(const J& x){return x.isNull()?S():str(x);}
inline S oi(const J& x){return x.isNull()?S():i32(num(x));}
inline S load(const fs::path& p){std::ifstream f(p,std::ios::binary);ck(bool(f),"file read");return S((std::istreambuf_iterator<char>(f)),{});}
inline void writefile(const fs::path& p,const S& s,bool append=false){int f=::open(p.c_str(),O_WRONLY|O_NOFOLLOW|O_CLOEXEC|O_CREAT|(append?O_APPEND:O_EXCL),0600);ck(f>=0,"file open");try{a1ipc::writeN(f,s.data(),s.size());ck(::fsync(f)==0,"file sync");}catch(...){::close(f);throw;}ck(::close(f)==0,"file close");}
inline void row(const fs::path& p,const J& j){writefile(p,js(j)+"\n",true);}
inline Json::Int64 now(){timespec x{};ck(clock_gettime(CLOCK_MONOTONIC,&x)==0,"clock");return Json::Int64(x.tv_sec)*1000000000LL+x.tv_nsec;}
inline fs::path siblings(){return fs::canonical("/proc/self/exe").parent_path();}
inline long long birth(pid_t p){auto s=load("/proc/"+std::to_string(p)+"/stat");auto at=s.rfind(')');ck(at!=S::npos,"proc stat");std::istringstream in(s.substr(at+2));S x;for(int i=0;i<=19;i++)ck(bool(in>>x),"process start missing");return std::stoll(x);}
inline J fdlist(pid_t p){J out(Json::objectValue);fs::path base=fs::path("/proc")/std::to_string(p)/"fd";for(auto& e:fs::directory_iterator(base)){auto n=e.path().filename().string();std::error_code ec;auto t=fs::read_symlink(e.path(),ec);if(!ec)out[n]=t.string();}return out;}
inline S mut(int q){return std::to_string(q);}
inline void keys(const J& j,std::initializer_list<const char*> v){ck(j.isObject()&&j.size()==v.size(),"object shape");for(auto k:v)ck(j.isMember(k),"missing key");}
inline void mark(const fs::path& p,const S& s){writefile(p,s);ck(::chmod(p.c_str(),0400)==0,"seal file");}
}
