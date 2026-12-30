#include "checkpoint.hpp"
#include <openssl/sha.h>
#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <filesystem>
#include <fcntl.h>
#include <stdexcept>
#include <string_view>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>
#include <vector>

namespace nc31 {
namespace {
namespace fs=std::filesystem;
using Bytes=std::vector<unsigned char>;
constexpr std::array<unsigned char,8> magic{{'G','M','P','A','I','R','1','\n'}};
constexpr std::uint32_t version=1;
constexpr std::size_t header=magic.size()+8+SHA256_DIGEST_LENGTH;
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
struct Writer{
    Bytes data;
    void u8(unsigned n){require(n<=255,"NC31 byte overflow");data.push_back(static_cast<unsigned char>(n));}
    void u32(std::uint32_t n){for(unsigned j=0;j<4;++j)u8((n>>(8*j))&255u);}
    void u64(std::uint64_t n){for(unsigned j=0;j<8;++j)u8(static_cast<unsigned>((n>>(8*j))&255u));}
    void flag(bool f){u8(f?1u:0u);}
    void str(std::string_view s){
        require(s.size()<=256,"NC31 string too long");
        u32(static_cast<std::uint32_t>(s.size()));data.insert(data.end(),s.begin(),s.end());
    }
    void blob(const Bytes& x){
        require(x.size()<=fm17::CHECKPOINT_LIMIT,"NC31 native payload too large");
        u32(static_cast<std::uint32_t>(x.size()));data.insert(data.end(),x.begin(),x.end());
    }
};
struct Reader{
    const Bytes& data;std::size_t at=0;
    unsigned u8(){require(at<data.size(),"NC31 truncated pair byte");return data[at++];}
    std::uint32_t u32(){std::uint32_t n=0;for(unsigned j=0;j<4;++j)n|=static_cast<std::uint32_t>(u8())<<(8*j);return n;}
    std::uint64_t u64(){std::uint64_t n=0;for(unsigned j=0;j<8;++j)n|=static_cast<std::uint64_t>(u8())<<(8*j);return n;}
    bool flag(){const auto n=u8();require(n<=1,"NC31 invalid boolean");return n!=0;}
    std::string str(){
        const auto n=u32();require(n<=256&&n<=data.size()-at,"NC31 invalid/truncated string");
        std::string s(reinterpret_cast<const char*>(data.data()+at),n);at+=n;return s;
    }
    Bytes blob(){
        const auto n=u32();require(n<=fm17::CHECKPOINT_LIMIT&&n<=data.size()-at,"NC31 invalid/truncated native blob");
        Bytes v(data.begin()+static_cast<std::ptrdiff_t>(at),data.begin()+static_cast<std::ptrdiff_t>(at+n));at+=n;return v;
    }
};
std::array<unsigned char,SHA256_DIGEST_LENGTH> digest(const Bytes& v){
    std::array<unsigned char,SHA256_DIGEST_LENGTH> h{};const unsigned char empty=0;
    require(SHA256(v.empty()?&empty:v.data(),v.size(),h.data())!=nullptr,"NC31 SHA256 failed");return h;
}
unsigned op_code(fm17::Op op){
    switch(op){case fm17::Op::STATUS:return 0;case fm17::Op::RECALL:return 1;case fm17::Op::EXPLAIN:return 2;default:throw std::runtime_error("NC31 nonpassive queued operation");}
}
fm17::Op op_decode(unsigned n){
    switch(n){case 0:return fm17::Op::STATUS;case 1:return fm17::Op::RECALL;case 2:return fm17::Op::EXPLAIN;default:throw std::runtime_error("NC31 invalid queued operation");}
}
struct WireActor{
    unsigned owner=0;
    Bytes native;
    ActorSnapshot meta;
    unsigned invalid_queue_count=0; // only explicit N06 negative-copy writer
};
struct WirePair{
    WireActor a,b;
    PoolState pool;
    bool reserved=false;
    int tie_priority=0;
};
void pack_pool(Writer& w,const PoolState& p){
    for(const auto n:{p.unreleased,p.pool,p.reserved_a,p.reserved_b,p.allocated_a,p.allocated_b,p.slot,p.last_transfer_slot})w.u32(n);
}
PoolState unpack_pool(Reader& r){return {r.u32(),r.u32(),r.u32(),r.u32(),r.u32(),r.u32(),r.u32(),r.u32()};}
void pack_actor(Writer& w,const WireActor& a){
    const auto& s=a.meta;w.u8(a.owner);w.blob(a.native);
    w.u32(s.slot);w.u32(s.arrivals);w.u32(s.in_slot);w.flag(s.open);w.flag(s.acted);
    w.u64(s.known_mask);w.u64(s.attempted_mask);w.u64(s.valid_mask);w.u64(s.expired_mask);
    w.u32(a.invalid_queue_count?a.invalid_queue_count:static_cast<std::uint32_t>(s.queue.size()));
    for(const auto& j:s.queue){w.u32(j.id);w.u32(j.arrived);w.u32(j.due);w.str(j.phrase);w.u8(op_code(j.op));}
    w.u32(static_cast<std::uint32_t>(s.recent.size()));for(const auto& p:s.recent)w.str(p);
}
WireActor unpack_actor(Reader& r){
    WireActor a;a.owner=r.u8();a.native=r.blob();auto& s=a.meta;
    s.slot=r.u32();s.arrivals=r.u32();s.in_slot=r.u32();s.open=r.flag();s.acted=r.flag();
    s.known_mask=r.u64();s.attempted_mask=r.u64();s.valid_mask=r.u64();s.expired_mask=r.u64();
    const auto n=r.u32();require(n<=6,"NC31 queued work count exceeds cap");
    for(unsigned j=0;j<n;++j){Work x;x.id=r.u32();x.arrived=r.u32();x.due=r.u32();x.phrase=r.str();x.op=op_decode(r.u8());s.queue.push_back(std::move(x));}
    const auto recent=r.u32();require(recent<=12,"NC31 recent input count exceeds cap");
    for(unsigned j=0;j<recent;++j)s.recent.push_back(r.str());
    return a;
}
Bytes pack(const WirePair& p){
    Writer body;body.flag(p.reserved);body.u8(static_cast<unsigned>(p.tie_priority));pack_pool(body,p.pool);
    pack_actor(body,p.a);pack_actor(body,p.b);
    require(body.data.size()<=PAIR_CHECKPOINT_LIMIT-header,"NC31 pair payload cap");
    Writer out;out.data.insert(out.data.end(),magic.begin(),magic.end());out.u32(version);out.u32(static_cast<std::uint32_t>(body.data.size()));
    const auto h=digest(body.data);out.data.insert(out.data.end(),h.begin(),h.end());out.data.insert(out.data.end(),body.data.begin(),body.data.end());
    return out.data;
}
WirePair unpack(const Bytes& file){
    require(file.size()>=header&&file.size()<=PAIR_CHECKPOINT_LIMIT,"NC31 pair header/length invalid or truncated");
    require(std::equal(magic.begin(),magic.end(),file.begin()),"NC31 unsupported pair magic");
    Reader h{file,magic.size()};
    require(h.u32()==version,"NC31 unsupported pair version");
    const auto n=h.u32();require(n==file.size()-header,"NC31 pair length mismatch");
    Bytes payload(file.begin()+static_cast<std::ptrdiff_t>(header),file.end());
    const auto hash=digest(payload);require(std::equal(hash.begin(),hash.end(),file.begin()+static_cast<std::ptrdiff_t>(h.at)),"NC31 pair SHA256 mismatch");
    Reader r{payload};WirePair p;p.reserved=r.flag();p.tie_priority=static_cast<int>(r.u8());require(p.tie_priority<=1,"NC31 invalid tie priority");
    p.pool=unpack_pool(r);p.a=unpack_actor(r);p.b=unpack_actor(r);
    require(r.at==payload.size(),"NC31 trailing pair payload");
    require(p.a.owner=='A'&&p.b.owner=='B',"NC31 duplicate or mismatched owner tag");
    return p;
}
fs::path safe_parent(const fs::path& path){
    require(!path.empty()&&path.has_filename()&&path.filename()!="."&&path.filename()!="..","NC31 invalid checkpoint target path");
    const auto parent=path.has_parent_path()?path.parent_path():fs::path(".");
    require(fs::is_directory(fs::symlink_status(parent)),"NC31 checkpoint parent not regular directory");
    return parent;
}
void safe_target(const fs::path& p,bool exclusive){
    struct stat st{};
    if(::lstat(p.c_str(),&st)==0)require(!exclusive&&S_ISREG(st.st_mode),"NC31 checkpoint destination exists or is not regular");
    else require(errno==ENOENT,"NC31 checkpoint target inaccessible");
}
Bytes read_file(const fs::path& p,std::size_t limit){
    int fd=::open(p.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    require(fd>=0,"NC31 checkpoint read open failed");
    try{
        struct stat st{};
        require(::fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_size>=0&&static_cast<std::uintmax_t>(st.st_size)<=limit,"NC31 checkpoint type/size invalid");
        Bytes b(static_cast<std::size_t>(st.st_size));std::size_t at=0;
        while(at<b.size()){
            const auto n=::read(fd,b.data()+at,b.size()-at);if(n<0&&errno==EINTR)continue;
            require(n>0,"NC31 checkpoint truncated during read");at+=static_cast<std::size_t>(n);
        }
        unsigned char more=0;ssize_t n;do{n=::read(fd,&more,1);}while(n<0&&errno==EINTR);
        require(n==0,"NC31 checkpoint grew/read failure");const auto rc=::close(fd);fd=-1;require(rc==0,"NC31 checkpoint read close failed");
        return b;
    }catch(...){if(fd>=0)(void)::close(fd);throw;}
}
void write_all(int fd,const Bytes& data,std::size_t limit){
    std::size_t at=0;require(limit<=data.size(),"NC31 invalid write length");
    while(at<limit){
        const auto n=::write(fd,data.data()+at,limit-at);if(n<0&&errno==EINTR)continue;
        require(n>0,"NC31 checkpoint write failed");at+=static_cast<std::size_t>(n);
    }
}
void atomic_write(const fs::path& target,const Bytes& data,bool partial,bool exclusive){
    (void)safe_parent(target);safe_target(target,exclusive);
    const auto pattern=target.string()+".tmp.XXXXXX";std::vector<char> temp(pattern.begin(),pattern.end());temp.push_back('\0');
    int fd=::mkstemp(temp.data());require(fd>=0,"NC31 checkpoint temp creation failed");
    try{
        if(partial){
            write_all(fd,data,data.size()/2);
            throw std::runtime_error("NC31 injected partial save before atomic commit");
        }
        write_all(fd,data,data.size());require(::fsync(fd)==0,"NC31 checkpoint fsync failed");
        const auto rc=::close(fd);fd=-1;require(rc==0,"NC31 checkpoint close failed");
        if(exclusive){
            require(::link(temp.data(),target.c_str())==0,"NC31 exclusive negative copy commit failed");
            (void)::unlink(temp.data());
        }else require(::rename(temp.data(),target.c_str())==0,"NC31 pair atomic rename failed");
    }catch(...){if(fd>=0)(void)::close(fd);(void)::unlink(temp.data());throw;}
}
class Stage {
    fs::path dir_;
public:
    explicit Stage(const fs::path& parent){
        const auto pattern=(parent/".nc31-native-XXXXXX").string();std::vector<char> tmp(pattern.begin(),pattern.end());tmp.push_back('\0');
        require(::mkdtemp(tmp.data())!=nullptr,"NC31 private native staging creation failed");dir_=tmp.data();
    }
    Stage(const Stage&)=delete;Stage& operator=(const Stage&)=delete;
    ~Stage(){
        (void)::unlink((dir_/"A.fm23").c_str());(void)::unlink((dir_/"B.fm23").c_str());
        (void)::rmdir(dir_.c_str());
    }
    const fs::path& dir()const noexcept{return dir_;}
};
void validate_pair(const PairSnapshot& p){
    require(p.tie_priority==0||p.tie_priority==1,"NC31 invalid tie priority");
    require(p.a.native.identity=="A"&&p.b.native.identity=="B","NC31 duplicate or mismatched native owner");
    require(p.a.native.activity.enabled==p.b.native.activity.enabled,"NC31 inconsistent pair pause state");
    const Controller a(p.a),b(p.b);const Pool pool(p.reserved,p.pool);const auto l=pool.ledger();
    require(a.current_slot()==b.current_slot()&&a.current_slot()==l.slot,"NC31 actor/pool closed boundary mismatch");
    require(a.state().curiosity.total_granted==l.allocated_a&&b.state().curiosity.total_granted==l.allocated_b,
            "NC31 shared allocation/native owner mismatch");
}
PairSnapshot decode_native(const WirePair& w,const fs::path& parent){
    // Decode only actual embedded bytes through the unchanged public native
    // authority. Its existing schema validates and expires pending then
    // pauses the session. Both are temporary until the complete pair passes.
    (void)Pool(w.reserved,w.pool);Stage stage(parent);
    atomic_write(stage.dir()/"A.fm23",w.a.native,false,true);
    atomic_write(stage.dir()/"B.fm23",w.b.native,false,true);
    auto a=w.a.meta,b=w.b.meta;
    a.native=fm17::load_checkpoint(stage.dir().string(),"A");
    b.native=fm17::load_checkpoint(stage.dir().string(),"B");
    require(!a.native.activity.enabled&&!b.native.activity.enabled,"NC31 native decoder did not pause");
    PairSnapshot p{std::move(a),std::move(b),w.pool,w.reserved,w.tie_priority};
    validate_pair(p);return p;
}
unsigned first_bit(std::uint64_t mask){
    for(unsigned i=1;i<=48;++i)if(mask&(std::uint64_t{1}<<(i-1)))return i;
    throw std::runtime_error("NC31 N07 no actual attempted work in source");
}
}
void save_pair(const fs::path& path,const PairSnapshot& p,bool fail_after_partial){
    const auto parent=safe_parent(path);validate_pair(p);
    Stage stage(parent);
    fm17::save_checkpoint(stage.dir().string(),p.a.native);
    fm17::save_checkpoint(stage.dir().string(),p.b.native);
    WirePair w;
    w.a.owner='A';w.a.native=read_file(stage.dir()/"A.fm23",fm17::CHECKPOINT_LIMIT);w.a.meta=p.a;
    w.b.owner='B';w.b.native=read_file(stage.dir()/"B.fm23",fm17::CHECKPOINT_LIMIT);w.b.meta=p.b;
    w.pool=p.pool;w.reserved=p.reserved;w.tie_priority=p.tie_priority;
    const auto bytes=pack(w);
    atomic_write(path,bytes,fail_after_partial,false);
}
PairSnapshot load_pair(const fs::path& path){
    const auto parent=safe_parent(path);const auto w=unpack(read_file(path,PAIR_CHECKPOINT_LIMIT));
    return decode_native(w,parent);
}
void negative_copy(const fs::path& source,const fs::path& destination,const std::string& case_id){
    const auto parent=safe_parent(source);(void)safe_parent(destination);safe_target(destination,true);
    auto bytes=read_file(source,PAIR_CHECKPOINT_LIMIT);auto w=unpack(bytes);
    // The source is a valid actual pair; never overwrite it or a prior
    // copy. Native authoritative decode remains read-only/local here.
    const auto original=decode_native(w,parent);
    if(case_id=="N01"){require(bytes.size()>header,"NC31 no payload to truncate");bytes.pop_back();}
    else if(case_id=="N02"){require(bytes.size()>header,"NC31 no payload to corrupt");bytes.back()^=1u;}
    else if(case_id=="N03"){bytes[magic.size()]=2;}
    else{
        if(case_id=="N04")w.b.owner='A';
        else if(case_id=="N05")++w.pool.pool;
        else if(case_id=="N06")w.a.invalid_queue_count=7;
        else if(case_id=="N07"){
            // Reinsert an actual historical attempted ID from the original
            // masks (never a newly invented ID). The deliberately invalid
            // job uses a real retained same-owner binding; it is not an
            // assertion of that completed job's historical phrase.
            auto& target=w.a.meta.attempted_mask?w.a:w.b;
            const auto& native=target.owner=='A'?original.a.native:original.b.native;
            const auto id=first_bit(target.meta.attempted_mask);
            require(!native.bindings.empty()&&target.meta.queue.size()<6,"NC31 N07 actual binding/queue precondition unavailable");
            const auto arrived=(id+1)/2;
            target.meta.queue.push_back({id,arrived,arrived+2,native.bindings.front().phrase,native.bindings.front().op});
        }else if(case_id=="N12"){
            require(!w.a.meta.queue.empty(),"NC31 N12 no actual A live queued work in source");
            const auto it=std::find_if(original.b.native.bindings.begin(),original.b.native.bindings.end(),[&](const auto& b){
                auto op=fm17::Op::STATUS;return !fm17::lookup(original.a.native,b.phrase,op);
            });
            require(it!=original.b.native.bindings.end(),"NC31 N12 no distinct actual B retained binding");
            // Preserve A's actual live ID and deadline, misbind only the
            // phrase/op to an actual B-only retained mapping. Native A
            // decoder must not satisfy this foreign work mapping.
            w.a.meta.queue.front().phrase=it->phrase;w.a.meta.queue.front().op=it->op;
        }else throw std::invalid_argument("NC31 unsupported negative-copy case");
        bytes=pack(w); // semantic-invalid cases have valid outer length/digest
    }
    atomic_write(destination,bytes,false,true);
}
}
