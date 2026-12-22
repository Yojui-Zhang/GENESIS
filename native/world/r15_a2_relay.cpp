// A real pipe recorder; no hydraulic state, archive parser or beliefs.
#include "r15_a2_io.hpp"
using namespace a2;
struct Proc{std::unique_ptr<a1ipc::Child> p;int ordinal=0,first=0,last=0,n=0,role=0;Json::Int64 start=0,born=0;};
int main(int argc,char** argv){try{std::signal(SIGPIPE,SIG_IGN);ck(argc==3&&S(argv[1])=="--evidence","usage");fs::path out=argv[2];fs::path custody=out.parent_path()/"custody";auto stream=out/"relay-stream.bin",frames=out/"relay-frames.jsonl",procs=out/"relay-process.jsonl";auto binary=siblings()/"r15-a2-policy";
    char tag=0;ck(a1ipc::readN(0,&tag,1)==1&&(tag=='E'||tag=='L'),"relay phase");bool early=tag=='E';int o=early?0:240,pi=early?0:40;
    if(early){for(auto p:{stream,frames,procs})writefile(p,"");}else{ck(fs::file_size(stream)==21120&&fs::is_regular_file(out/"pregoal-index.json"),"unsealed transition");}
    // Parent verifies these are *actual* relay fd links while it is blocked awaiting a request.
    row(custody/"relay-lifetimes.jsonl",obj({{"phase",early?"early":"late"},{"event","start"},{"pid",int(getpid())},{"start_ticks",Json::Int64(birth(getpid()))},{"mono_ns",now()},{"fd",fdlist(getpid())}}));
    std::map<int,Proc> active;for(;;){S header(4,0);auto got=a1ipc::readN(0,&header[0],4);if(!got)break;ck(got==4,"partial routing index");int key=get(header,0);S in(66,0);ck(a1ipc::readN(0,&in[0],66)==66,"partial upstream");int op=get(in,4);auto it=active.find(key);
        if(it==active.end()){ck((early&&op==0)||(!early&&op==4),"unregistered lifetime");Proc q;q.ordinal=++pi;q.role=early?0:1;q.start=now();q.p=std::make_unique<a1ipc::Child>(binary,"r15-a2-policy");q.born=birth(q.p->pid);it=active.emplace(key,std::move(q)).first;}
        auto& q=it->second;int ord=++o;if(!q.n)q.first=ord;q.last=ord;++q.n;auto tin=now();a1ipc::writeN(q.p->send,in.data(),in.size());writefile(stream,in,true);
        S ans(22,0);size_t bytes=a1ipc::readN(q.p->receive,&ans[0],ans.size());ans.resize(bytes);writefile(stream,ans,true);auto tout=now();ck(bytes==22,"truncated actor response");
        row(frames,obj({{"ordinal",ord},{"process_ordinal",q.ordinal},{"pid",int(q.p->pid)},{"proc_start",q.born},{"local_frame",q.n},{"op",op},{"input_bytes",66},{"output_bytes",22},{"input_sha256",hash(in)},{"output_sha256",hash(ans)},{"input_monotonic_ns",tin},{"output_monotonic_ns",tout}}));
        if(q.n==1){auto actual=fdlist(q.p->pid);ck(actual.size()==3&&actual.isMember("0")&&actual.isMember("1")&&actual.isMember("2"),"unexpected real actor fd");row(custody/"actor-fds.jsonl",obj({{"pid",int(q.p->pid)},{"proc_start",q.born},{"process_ordinal",q.ordinal},{"exe",fs::read_symlink(fs::path("/proc")/std::to_string(q.p->pid)/"exe").string()},{"captured_ns",now()},{"fd",actual}}));}
        S ret=i32(ord)+ans;if(op==3){ // reply now; keep the online child blocked/alive until its bank + file are durable.
            a1ipc::writeN(1,ret.data(),ret.size());S ack(4,0);ck(a1ipc::readN(0,&ack[0],4)==4&&get(ack,0)==-key,"no durable seal acknowledgement");}
        if(op==3||op==4){ck(q.n==(early?6:1),"bad frame count");int pid=q.p->pid;a1ipc::closefd(q.p->send);char extra;ck(a1ipc::readN(q.p->receive,&extra,1)==0,"extra policy output");int rc=q.p->wait();auto tend=now();
            row(procs,obj({{"process_ordinal",q.ordinal},{"pid",pid},{"proc_start",q.born},{"role",early?"ONLINE":"DECISION"},{"first_ordinal",q.first},{"last_ordinal",q.last},{"frame_count",q.n},{"exit_code",rc},{"start_monotonic_ns",q.start},{"exit_monotonic_ns",tend}}));ck(rc==0,"actor exited nonzero");active.erase(it);}
        if(op==3)ret=i32(ord);a1ipc::writeN(1,ret.data(),ret.size());
    }
    ck(active.empty()&&o==(early?240:376)&&pi==(early?40:176),"incomplete original relay");row(custody/"relay-lifetimes.jsonl",obj({{"phase",early?"early":"late"},{"event","finished"},{"pid",int(getpid())},{"mono_ns",now()}}));return 0;
}catch(const std::exception& e){std::cerr<<"relay HOLD "<<e.what()<<"\n";return 2;}}
