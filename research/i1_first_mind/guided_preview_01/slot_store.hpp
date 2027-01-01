#pragma once
#include "valid_label.hpp"
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstdlib>
#include <fcntl.h>
#include <stdexcept>
#include <string>
#include <sys/file.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>
#include <vector>
namespace gslot {
using U=std::uint64_t;
using Bytes=std::vector<std::uint8_t>;
inline void need(bool ok,const char* msg){if(!ok)throw std::invalid_argument(msg);}
struct FD {
    int v;
    explicit FD(int fd=-1):v(fd){} ~FD(){if(v!=-1)::close(v);}
    FD(const FD&)=delete;FD&operator=(const FD&)=delete;
    FD(FD&&o) noexcept:v(o.v){o.v=-1;}
    FD&operator=(FD&&o) noexcept{if(this!=&o){if(v!=-1)::close(v);v=o.v;o.v=-1;}return *this;}
};
inline void random_bytes(void* dest,std::size_t n){
    auto* p=static_cast<unsigned char*>(dest);
    while(n){auto k=::getrandom(p,n,0);if(k<0&&errno==EINTR)continue;
        need(k>0,"RANDOM_UNAVAILABLE");p+=k;n-=static_cast<std::size_t>(k);}
}
struct Identity{U owner,world;std::string name;};
inline Bytes identity_bytes(const Identity& a){
    need(a.owner&&a.world&&a.owner!=a.world&&guided01::label_ok(a.name),"BAD_IDENTITY");
    Bytes b{'G','M','G','I','D','1',1};
    for(U n:{a.owner,a.world})for(int i=0;i<8;++i)b.push_back(std::uint8_t(n>>(8*i)));
    b.push_back(std::uint8_t(a.name.size()));b.insert(b.end(),a.name.begin(),a.name.end());return b;
}
inline Identity identity(const Bytes& b){
    need(b.size()>=25&&b.size()<=72,"BAD_IDENTITY");
    auto num=[&](unsigned offset){U n=0;for(unsigned i=0;i<8;++i)n|=U(b[offset+i])<<(8*i);return n;};
    Identity a{num(7),num(15),std::string(b.begin()+24,b.end())};
    need(identity_bytes(a)==b,"BAD_IDENTITY");return a;
}
// Each owner-controlled directory has one current pair. Neither human name
// is ever passed to any filesystem API. No selectable earlier timeline.
class Store {
    FD dir_;
    static constexpr int D=O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC;
    static constexpr const char* state_="individual.gmg";
    static constexpr const char* anchor_="identity.gid";
    static constexpr const char* tmp_=".guided-write.tmp";
    bool exists(const char* path)const{
        struct stat st{};if(::fstatat(dir_.v,path,&st,AT_SYMLINK_NOFOLLOW)!=0){
            need(errno==ENOENT,"CHECK_SLOT_FAILED");return false;}
        need(S_ISREG(st.st_mode)&&st.st_uid==::geteuid()&&st.st_nlink==1&&!(st.st_mode&0077),"UNSAFE_SLOT_FILE");
        return true;
    }
    Bytes read(const char* f,std::size_t cap)const {
        FD h(::openat(dir_.v,f,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC));
        need(h.v>=0,"SLOT_NOT_READABLE");struct stat st{};
        need(::fstat(h.v,&st)==0&&S_ISREG(st.st_mode)&&st.st_uid==::geteuid()&&
             st.st_nlink==1&&!(st.st_mode&0077)&&st.st_size>0&&
             static_cast<std::uintmax_t>(st.st_size)<=cap,"UNSAFE_OR_CORRUPT_FILE");
        Bytes b(static_cast<std::size_t>(st.st_size));
        for(std::size_t i=0;i<b.size();){auto k=::read(h.v,b.data()+i,b.size()-i);
            if(k<0&&errno==EINTR)continue;need(k>0,"SHORT_SLOT_READ");i+=static_cast<std::size_t>(k);}
        std::uint8_t tail=0;ssize_t k;do{k=::read(h.v,&tail,1);}while(k<0&&errno==EINTR);
        need(k==0,"UNSTABLE_SLOT_READ");return b;
    }
    void publish(const char* f,const Bytes& b,bool replace)const {
        FD h(::openat(dir_.v,tmp_,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600));
        need(h.v>=0,"TEMP_BUSY_OR_NOT_WRITABLE");
        try {
            for(std::size_t i=0;i<b.size();){auto k=::write(h.v,b.data()+i,b.size()-i);
                if(k<0&&errno==EINTR)continue;need(k>0,"SLOT_WRITE_FAILED");i+=static_cast<std::size_t>(k);}
            need(::fsync(h.v)==0,"SLOT_SYNC_FAILED");
            // All writers use the exclusive workdir lock. First publication also
            // uses linkat's atomic no-clobber guarantee (same directory).
            if(replace){need(exists(f),"MISSING_CURRENT_SLOT");need(::renameat(dir_.v,tmp_,dir_.v,f)==0,"SLOT_PUBLISH_FAILED");}
            else{need(::linkat(dir_.v,tmp_,dir_.v,f,0)==0,"SLOT_EXISTS_OR_PUBLISH_FAILED");
                need(::unlinkat(dir_.v,tmp_,0)==0,"TEMP_UNLINK_FAILED");}
        }catch(...){::unlinkat(dir_.v,tmp_,0);throw;}
    }
public:
    explicit Store(std::string path,bool create_default) {
        need(!path.empty()&&path.size()<=4096,"BAD_WORKDIR");
        dir_=FD(::open(path.front()=='/'?"/":".",D));need(dir_.v>=0,"WORKDIR_ROOT");
        for(std::size_t i=0;i<path.size();){
            auto j=path.find('/',i);if(j==std::string::npos)j=path.size();auto p=path.substr(i,j-i);i=j+1;
            if(p.empty()||p==".")continue;need(p!="..","WORKDIR_PARENT_FORBIDDEN");
            if(create_default&&j==path.size()){
                need(p==".genesis-guided-preview-v0.1","BAD_DEFAULT_DIR");
                need(::mkdirat(dir_.v,p.c_str(),0700)==0||errno==EEXIST,"WORKDIR_CREATE_FAILED");
            }
            FD next(::openat(dir_.v,p.c_str(),D));need(next.v>=0,"WORKDIR_MISSING_OR_SYMLINK");dir_=std::move(next);
        }
        struct stat st{};need(::fstat(dir_.v,&st)==0&&S_ISDIR(st.st_mode)&&st.st_uid==::geteuid()&&
              !(st.st_mode&(S_IWGRP|S_IWOTH)),"USE_PRIVATE_OWNED_WORKDIR");
        need(::flock(dir_.v,LOCK_EX|LOCK_NB)==0,"WORKDIR_BUSY");
    }
    bool empty()const{bool a=exists(anchor_),b=exists(state_);need(a==b,"INCOMPLETE_SLOT_PAIR");return !a;}
    Identity binding()const{return identity(read(anchor_,72));}
    Bytes bytes()const{return read(state_,16384);}
    void save(const Bytes& b,const Identity& id,bool first)const{
        need(!b.empty()&&b.size()<=16384,"IMAGE_SIZE");
        const auto stamp=identity_bytes(id);
        if(first){
            need(empty(),"SLOT_ALREADY_CONTAINS_INDIVIDUAL");
            publish(anchor_,stamp,false);
            try{publish(state_,b,false);}catch(...){::unlinkat(dir_.v,anchor_,0);throw;}
        }else{
            need(!empty()&&read(anchor_,72)==stamp,"FOREIGN_IDENTITY");
            publish(state_,b,true);
        }
        need(::fsync(dir_.v)==0,"DIRECTORY_SYNC_UNCONFIRMED");
    }
};
}
