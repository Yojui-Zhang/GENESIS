#pragma once
#include <algorithm>
#include <array>
#include <cerrno>
#include <csignal>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
namespace a1ipc {
namespace fs=std::filesystem;
inline void check(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
inline int readSome(int fd,void* p,std::size_t n){ssize_t r;do{r=::read(fd,p,n);}while(r<0&&errno==EINTR);check(r>=0,"pipe read error");return int(r);}
inline std::size_t readN(int fd,void* p,std::size_t n){auto q=static_cast<unsigned char*>(p);std::size_t off=0;while(off<n){int k=readSome(fd,q+off,n-off);if(!k)break;off+=std::size_t(k);}return off;}
inline ssize_t writeSome(int fd,const void* p,std::size_t n){ssize_t w;do{w=::write(fd,p,n);}while(w<0&&errno==EINTR);return w;}
inline void writeN(int fd,const void* p,std::size_t n){auto q=static_cast<const unsigned char*>(p);while(n){ssize_t w=writeSome(fd,q,n);check(w>0,"pipe write error");q+=w;n-=std::size_t(w);}}
inline void closefd(int& fd){if(fd>=0){int x=fd;fd=-1;::close(x);}}
inline void scrub(bool quiet){
    if(quiet){int z=::open("/dev/null",O_WRONLY);if(z<0||::dup2(z,2)<0)_exit(122);}
    if(::chdir("/")<0)_exit(122);
    DIR* ds=::opendir("/proc/self/fd");if(!ds)_exit(122);
    int keep=::dirfd(ds);while(auto* en=::readdir(ds)){char* e=nullptr;long f=std::strtol(en->d_name,&e,10);if(e!=en->d_name&&!*e&&f>2&&f!=keep)::close(int(f));}::closedir(ds);
}
struct Child {
    int send=-1,receive=-1;pid_t pid=-1;
    Child(const fs::path& binary,const char* title,const std::string& evidence=std::string()){
        check(fs::is_regular_file(binary)&&!fs::is_symlink(binary)&&binary.is_absolute(),"missing named sibling executable");
        int a[2]={-1,-1},b[2]={-1,-1};check(::pipe2(a,O_CLOEXEC)==0,"stdin pipe");
        if(::pipe2(b,O_CLOEXEC)<0){::close(a[0]);::close(a[1]);throw std::runtime_error("stdout pipe");}
        auto name=binary.string();pid=::fork();if(pid<0){for(int f:{a[0],a[1],b[0],b[1]})::close(f);throw std::runtime_error("fork");}
        if(pid==0){if(::dup2(a[0],0)<0||::dup2(b[1],1)<0)_exit(121);scrub(evidence.empty());char lc[]="LC_ALL=C";char* env[]={lc,nullptr};
            char* args[]={const_cast<char*>(title),nullptr,nullptr,nullptr};if(!evidence.empty()){args[1]=const_cast<char*>("--evidence");args[2]=const_cast<char*>(evidence.c_str());}
            ::execve(name.c_str(),args,env);_exit(125);}
        ::close(a[0]);::close(b[1]);send=a[1];receive=b[0];
    }
    Child(const Child&)=delete;Child& operator=(const Child&)=delete;
    int wait(){check(pid>0,"missing child");int st=0;pid_t r;do{r=::waitpid(pid,&st,0);}while(r<0&&errno==EINTR);check(r==pid,"waitpid");pid=-1;
        return WIFEXITED(st)?WEXITSTATUS(st):WIFSIGNALED(st)?128+WTERMSIG(st):126;}
    ~Child(){closefd(send);closefd(receive);if(pid>0){::kill(pid,SIGKILL);int st=0;while(::waitpid(pid,&st,0)<0&&errno==EINTR){}}}
};
}
