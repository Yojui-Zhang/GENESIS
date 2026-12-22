// Independent relay: no world/SQLite/fixture/JSON parser. Owns child pipes, capture, wait and per-frame receipt.
#include "r15_a1_native_ipc.hpp"
#include "r15_a1_native_wire.hpp"
#include <QCryptographicHash>
#include <QByteArray>
#include <cstdio>
#include <iostream>
namespace {
using namespace a1ipc;
struct Output {
    int fd;explicit Output(const fs::path& f):fd(::open(f.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600)){check(fd>=0,"fresh custody file");}
    ~Output(){closefd(fd);}void add(const void* b,std::size_t n){writeN(fd,b,n);}void finish(){check(::fsync(fd)==0,"custody fsync");closefd(fd);}
};
int run(int argc,char**argv){
    check(argc==3&&std::string(argv[1])=="--evidence","use named world relay");fs::path out(argv[2]);
    check(out.is_absolute()&&fs::is_directory(out)&&!fs::is_symlink(out),"evidence destination");
    const auto binary=fs::canonical("/proc/self/exe").parent_path()/"r15-a1-policy";
    Output raw(out/"policy-transport.bin"),proc(out/"policy-process.jsonl");std::array<unsigned char,64> frame{};int ordinal=0;
    for(;;){
        auto bytes=readN(0,frame.data(),frame.size());if(!bytes)break;check(bytes==64&&ordinal<504,"short or excess upstream frame");
        auto words=a1wire::unpack<16>(frame.data());int stage=ordinal%3+1;
        check(words[1]==stage&&words[2]==(stage==1?1:stage==2?3:4),"unexpected transport cadence");
        Child child(binary,"r15-a1-policy");const auto childpid=child.pid;std::size_t sent=0,got=0;std::array<unsigned char,16> answer{};
        QCryptographicHash hi(QCryptographicHash::Sha256),ho(QCryptographicHash::Sha256);
        while(sent<64){auto count=writeSome(child.send,frame.data()+sent,64-sent);if(count<=0)break;
            raw.add(frame.data()+sent,std::size_t(count));hi.addData(reinterpret_cast<const char*>(frame.data()+sent),int(count));sent+=std::size_t(count);}
        closefd(child.send);std::array<unsigned char,256> chunk{};
        for(;;){int n=readSome(child.receive,chunk.data(),chunk.size());if(!n)break;
            raw.add(chunk.data(),std::size_t(n));ho.addData(reinterpret_cast<const char*>(chunk.data()),n);
            if(got<16)std::copy_n(chunk.data(),std::min<std::size_t>(16-got,std::size_t(n)),answer.data()+got);
            got+=std::size_t(n);if(got>(1U<<16)){::kill(child.pid,SIGKILL);break;}}
        closefd(child.receive);int rc=child.wait();char row[512];
        int used=std::snprintf(row,sizeof(row),"{\"ordinal\":%d,\"case_ordinal\":%d,\"stage\":%d,\"tick\":%d,\"pid\":%ld,\"input_bytes\":%zu,\"output_bytes\":%zu,\"exit_code\":%d,\"input_sha256\":\"%s\",\"output_sha256\":\"%s\"}\n",
            ordinal,ordinal/3,stage,int(words[2]),long(childpid),sent,got,rc,hi.result().toHex().constData(),ho.result().toHex().constData());
        check(used>0&&std::size_t(used)<sizeof(row),"process evidence size");proc.add(row,std::size_t(used));
        check(sent==64&&got==16&&rc==0,"failed policy exchange");const auto code=a1wire::pack(std::array<a1wire::I,1>{{rc}});
        writeN(1,code.data(),code.size());writeN(1,answer.data(),answer.size());++ordinal;
    }
    check(ordinal==504,"truncated relay");raw.finish();proc.finish();return 0;
}
}
int main(int n,char**v){::signal(SIGPIPE,SIG_IGN);try{return run(n,v);}catch(const std::exception& x){std::cerr<<"TRANSPORT HOLD: "<<x.what()<<"\n";return 2;}}
