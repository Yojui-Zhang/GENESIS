#include "joint.hpp"
#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <utility>
#include <fcntl.h>
#include <sys/stat.h>
#include <system_error>
#include <unistd.h>
namespace gnle7 {
namespace {
using World=gnle3::TerrainWorld;
const Bytes magic{'G','M','G','N','L','E','1','\n'};
void require(bool b,const char*m){if(!b)throw std::runtime_error(m);}
void err(const char*s){throw std::system_error(errno,std::generic_category(),s);}
}
void validate_pair(const World&w,const Individual&a){
    require(!a.pending(),"pending action is not a save boundary");
    const auto s=w.state();const auto rel=a.relative_pos();
    require(w.invariant()&&w.owner()==a.owner()&&a.owner()!=0&&w.world_id()!=0&&w.world_id()==a.world_id(),"pair world/owner");
    require(s.steps==a.step()&&w.total_cost()==a.world_cost()&&a.lifetime_steps()>=std::uint64_t(s.steps),"pair clock/cost");
    require(rel.x==s.pos.x-s.layout.start.x&&rel.y==s.pos.y-s.layout.start.y,"pair displacement");
    a.match_world(w.observe(),w.total_cost(),s.success,s.terminal);
}
Bytes pack_joint(const World&w,const Individual&a){
    validate_pair(w,a);require(a.step()>0&&!a.is_control(),"not a settled research persistence boundary");
    const auto x=w.export_state(w.world_id()),y=a.export_state();
    require(x.size()<=FileLimit&&y.size()<=FileLimit&&x.size()+y.size()<=FileLimit-JointHeader-8,"joint length");
    Writer o;o.blob(magic);o.u32(1);o.u64(w.owner());o.u64(w.world_id());
    o.u64(a.lifetime_steps());o.i32(a.step());o.u32(std::uint32_t(x.size()));o.u32(std::uint32_t(y.size()));
    require(o.bytes.size()==JointHeader,"joint header width");o.blob(x);o.blob(y);o.u64(checksum(o.bytes));return o.bytes;
}
Restored unpack_joint(const Bytes&data,std::uint64_t owner,std::uint64_t world){
    require(data.size()>=JointHeader+8&&data.size()<=FileLimit,"joint file length");
    Reader full(data);auto body=full.blob(data.size()-8);auto check=full.u64();full.end();
    require(checksum(body)==check,"joint corruption checksum");
    Reader r(body);require(r.blob(8)==magic&&r.u32()==1,"joint schema");
    auto o=r.u64(),w=r.u64(),gen=r.u64();auto step=r.i32();auto nx=r.u32(),ny=r.u32();
    require(o==owner&&w==world&&o&&w,"joint expectation binding");
    require(step>=1&&step<=128&&gen>=std::uint64_t(step)&&std::uint64_t(nx)+ny==body.size()-JointHeader,"joint lengths or clock");
    auto x=r.blob(nx),y=r.blob(ny);r.end();
    auto physical=World::restore_state(x,world,owner);
    auto actor=Individual::restore_state(y,owner,world);
    require(actor.step()==step&&actor.lifetime_steps()==gen,"joint generation");
    validate_pair(physical,actor);
    require(pack_joint(physical,actor)==data,"noncanonical joint state");
    return {std::move(physical),std::move(actor)};
}
Bytes read_joint_file(const std::string&p){
    int fd=::open(p.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if(fd==-1)err("open input");
    try {
        struct stat st{};if(::fstat(fd,&st)==-1)err("stat input");
        require(S_ISREG(st.st_mode)&&st.st_size>=0&&std::uint64_t(st.st_size)<=FileLimit,"input type/size");
        Bytes b(static_cast<std::size_t>(st.st_size));std::size_t off=0;
        while(off<b.size()){ssize_t n=::read(fd,b.data()+off,b.size()-off);if(n<0&&errno==EINTR)continue;if(n<0)err("read");require(n>0,"input shortened");off+=std::size_t(n);}
        std::uint8_t tail;ssize_t n;do{n=::read(fd,&tail,1);}while(n<0&&errno==EINTR);
        if(n<0){err("read eof");}
        require(n==0,"input grew");::close(fd);return b;
    }catch(...){::close(fd);throw;}
}
void atomic_bytes(const std::string&p,const Bytes&b){
    require(b.size()<=FileLimit,"atomic payload cap");auto tmp=p+".new";
    int fd=::open(tmp.c_str(),O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC|O_NOFOLLOW,0600);
    if(fd<0)err("exclusive staging open");
    try{
        for(std::size_t at=0;at<b.size();){ssize_t n=::write(fd,b.data()+at,b.size()-at);if(n<0&&errno==EINTR)continue;if(n<0)err("write staging");require(n>0,"short staging write");at+=std::size_t(n);}
        if(::fsync(fd)<0){err("fsync staging");}
        int original=fd;fd=-1;if(::close(original)<0)err("close staging");
        if(::rename(tmp.c_str(),p.c_str())<0)err("rename");
    }catch(...){if(fd>=0)::close(fd);::unlink(tmp.c_str());throw;}
}
void save_joint(const std::string&p,const World&w,const Individual&a){auto b=pack_joint(w,a);atomic_bytes(p,b);}
} // namespace gnle7
