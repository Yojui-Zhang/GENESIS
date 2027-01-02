#pragma once
// Isolated single current slot. Safe file publication adapted from the
// existing Guided Preview Store contract, without changing that store.
#include "core.hpp"
#include <cerrno>
#include <cstdio>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>
namespace gmshared {
class Store {
    struct FD {
        int fd=-1;explicit FD(int x=-1):fd(x){}~FD(){if(fd>=0)::close(fd);}
        FD(const FD&)=delete;FD&operator=(const FD&)=delete;
        FD(FD&&x)noexcept:fd(x.fd){x.fd=-1;}
        FD&operator=(FD&&x)noexcept{if(this!=&x){if(fd>=0)::close(fd);fd=x.fd;x.fd=-1;}return *this;}
    } dir_;
    static constexpr int D=O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC;
    static bool safe_stat(const struct stat& st){return S_ISREG(st.st_mode)&&st.st_uid==::geteuid()&&st.st_nlink==1&&!(st.st_mode&0077);}
    bool exists(const char* path)const{
        struct stat st{};if(::fstatat(dir_.fd,path,&st,AT_SYMLINK_NOFOLLOW)!=0){need(errno==ENOENT,"SLOT_STAT_FAILED");return false;}
        need(safe_stat(st),"UNSAFE_SLOT_FILE");return true;
    }
    Bytes bytes_of(const char* f,std::size_t cap)const{
        FD h(::openat(dir_.fd,f,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC));need(h.fd>=0,"SLOT_READ_FAILED");struct stat st{};
        need(::fstat(h.fd,&st)==0&&safe_stat(st)&&st.st_size>0&&static_cast<std::uintmax_t>(st.st_size)<=cap,"UNSAFE_OR_CORRUPT_FILE");
        Bytes b(static_cast<std::size_t>(st.st_size));for(std::size_t k=0;k<b.size();){auto n=::read(h.fd,b.data()+k,b.size()-k);if(n<0&&errno==EINTR)continue;need(n>0,"SHORT_SLOT_READ");k+=static_cast<std::size_t>(n);}
        std::uint8_t tail;ssize_t n;do{n=::read(h.fd,&tail,1);}while(n<0&&errno==EINTR);need(n==0,"UNSTABLE_SLOT_READ");return b;
    }
    void publish(const char* f,const Bytes& b,bool replace)const{
        // Existing temp from a prior crash/control is not ours; never unlink
        // or overwrite it. No state/anchor is touched if create fails.
        FD h(::openat(dir_.fd,TempFile,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600));need(h.fd>=0,"TEMP_BUSY_OR_WRITE_FAILED");
        try{
            for(std::size_t k=0;k<b.size();){auto n=::write(h.fd,b.data()+k,b.size()-k);if(n<0&&errno==EINTR)continue;need(n>0,"SLOT_WRITE_FAILED");k+=static_cast<std::size_t>(n);}
            need(::fsync(h.fd)==0,"SLOT_SYNC_FAILED");
            if(replace){need(exists(f),"MISSING_CURRENT_SLOT");need(::renameat(dir_.fd,TempFile,dir_.fd,f)==0,"SLOT_RENAME_FAILED");}
            else{need(::linkat(dir_.fd,TempFile,dir_.fd,f,0)==0,"SLOT_EXISTS_OR_PUBLISH_FAILED");need(::unlinkat(dir_.fd,TempFile,0)==0,"TEMP_UNLINK_FAILED");}
        }catch(...){::unlinkat(dir_.fd,TempFile,0);throw;}
    }
public:
    static constexpr const char* StateFile="shared.gmshared";
    static constexpr const char* IdentityFile="identity.gsid";
    static constexpr const char* TempFile=".shared-write.tmp";
    explicit Store(const std::string& path){
        need(!path.empty()&&path.size()<=4096,"BAD_WORKDIR");dir_=FD(::open(path.front()=='/'?"/":".",D));need(dir_.fd>=0,"WORKDIR_ROOT");
        for(std::size_t k=0;k<path.size();){auto j=path.find('/',k);if(j==std::string::npos)j=path.size();auto p=path.substr(k,j-k);k=j+1;if(p.empty()||p==".")continue;need(p!="..","WORKDIR_PARENT_FORBIDDEN");FD next(::openat(dir_.fd,p.c_str(),D));need(next.fd>=0,"WORKDIR_MISSING_OR_SYMLINK");dir_=std::move(next);}
        struct stat st{};need(::fstat(dir_.fd,&st)==0&&S_ISDIR(st.st_mode)&&st.st_uid==::geteuid()&&!(st.st_mode&0077),"USE_PRIVATE_OWNED_WORKDIR");need(::flock(dir_.fd,LOCK_EX|LOCK_NB)==0,"WORKDIR_BUSY");
    }
    bool empty()const{bool a=exists(IdentityFile),b=exists(StateFile);need(a==b,"INCOMPLETE_SLOT_PAIR");return !a;}
    Identity binding()const{return identity_decode(bytes_of(IdentityFile,100));}
    Bytes bytes()const{return bytes_of(StateFile,SaveCap);}
    void save(const Bytes& image,const Identity& id,bool first)const{
        const auto stamp=identity_bytes(id);const auto o=outer_decode(image);need(o.id==id,"FOREIGN_IDENTITY");
        if(first){need(empty(),"SLOT_ALREADY_EXISTS");publish(IdentityFile,stamp,false);try{publish(StateFile,image,false);}catch(...){::unlinkat(dir_.fd,IdentityFile,0);throw;}}
        else{need(!empty()&&bytes_of(IdentityFile,100)==stamp,"FOREIGN_IDENTITY");publish(StateFile,image,true);}
        // A failure after atomic publish is not falsely reported as a
        // confirmed durable save. Caller must cold-open to verify; this is
        // not a global rollback, adversarial tamper, or power-loss guarantee.
        need(::fsync(dir_.fd)==0,"DIRECTORY_SYNC_UNCONFIRMED");
    }
};
} // namespace gmshared
