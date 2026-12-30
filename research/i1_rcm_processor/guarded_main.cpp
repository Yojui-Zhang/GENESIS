// Trusted boundary before the bounded fixture; no project work in pre-main code.
#include <cerrno>
#include <cstddef>
#include <cstdio>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sched.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <fcntl.h>
#define main a1_fixture_main
#include "verify.cpp"
#undef main
static bool limit(int resource, rlim_t n) {
    struct rlimit v{}; return getrlimit(resource,&v)==0 && v.rlim_cur==n && v.rlim_max==n;
}
int main() {
    cpu_set_t cp; CPU_ZERO(&cp);
    struct stat a{},b{},c{}; struct statvfs f{};
    if (getpid()!=1 || sched_getaffinity(0,sizeof cp,&cp)!=0 || CPU_COUNT(&cp)!=1 || !CPU_ISSET(0,&cp) ||
        !limit(RLIMIT_AS,96u*1024u*1024u) || !limit(RLIMIT_CORE,0) || !limit(RLIMIT_FSIZE,512u*1024u) ||
        !limit(RLIMIT_CPU,290) || !limit(RLIMIT_NOFILE,1024) || fstat(0,&a)!=0 || !S_ISCHR(a.st_mode) ||
        fstat(1,&b)!=0 || !S_ISREG(b.st_mode) || fstat(2,&c)!=0 || !S_ISREG(c.st_mode) ||
        statvfs("/candidate",&f)!=0 || !(f.f_flag&ST_RDONLY) || access("/workspace",F_OK)==0 ||
        prctl(PR_SET_DUMPABLE,0,0,0,0)!=0 || prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)!=0) return 125;
    for(int fd=3;fd<1024;++fd) { errno=0; if(fcntl(fd,F_GETFD)!=-1 || errno!=EBADF) return 125; }
    const sock_filter rules[] = {
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS, offsetof(seccomp_data,arch)),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,AUDIT_ARCH_X86_64,1,0),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS, offsetof(seccomp_data,nr)),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,SYS_execve,0,1),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ERRNO|EPERM),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ALLOW)
    };
    sock_fprog p{static_cast<unsigned short>(sizeof rules/sizeof rules[0]),const_cast<sock_filter*>(rules)};
    if(prctl(PR_SET_SECCOMP,SECCOMP_MODE_FILTER,&p)!=0) return 125;
    errno=0; int s=socket(AF_UNIX,SOCK_STREAM,0);
    if(s>=0) {close(s); return 125;} if(errno!=EPERM) return 125;
    std::fputs("BOUNDARY: PID1 CPU0 AS96MiB no inherited extra FD; source RO; socket/fork/exec denied before fixture\n",stderr);
    return a1_fixture_main();
}
