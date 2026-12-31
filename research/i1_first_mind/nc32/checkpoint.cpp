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

namespace nc32 {
namespace {
namespace fs=std::filesystem;
using Bytes=std::vector<unsigned char>;
constexpr std::array<unsigned char,8> magic{{'G','M','C','A','N','D','1','\n'}};
constexpr std::array<unsigned char,8> lifetime_magic{{'G','M','L','N','A','T','1','\n'}};
constexpr std::uint32_t version=1;
constexpr std::size_t header=magic.size()+8+SHA256_DIGEST_LENGTH;
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
struct Writer{
    Bytes data;
    void u8(unsigned n){require(n<=255,"NC32 byte overflow");data.push_back(static_cast<unsigned char>(n));}
    void u32(std::uint32_t n){for(unsigned j=0;j<4;++j)u8((n>>(8*j))&255u);}
    void u64(std::uint64_t n){for(unsigned j=0;j<8;++j)u8(static_cast<unsigned>((n>>(8*j))&255u));}
    void flag(bool f){u8(f?1u:0u);}
    void str(std::string_view s){
        require(s.size()<=256,"NC32 string too long");
        u32(static_cast<std::uint32_t>(s.size()));data.insert(data.end(),s.begin(),s.end());
    }
    void blob(const Bytes& x){
        require(x.size()<=fm17::CHECKPOINT_LIMIT,"NC32 native payload too large");
        u32(static_cast<std::uint32_t>(x.size()));data.insert(data.end(),x.begin(),x.end());
    }
};
struct Reader{
    const Bytes& data;std::size_t at=0;
    unsigned u8(){require(at<data.size(),"NC32 truncated candidate byte");return data[at++];}
    std::uint32_t u32(){std::uint32_t n=0;for(unsigned j=0;j<4;++j)n|=static_cast<std::uint32_t>(u8())<<(8*j);return n;}
    std::uint64_t u64(){std::uint64_t n=0;for(unsigned j=0;j<8;++j)n|=static_cast<std::uint64_t>(u8())<<(8*j);return n;}
    bool flag(){const auto n=u8();require(n<=1,"NC32 invalid boolean");return n!=0;}
    std::string str(){
        const auto n=u32();require(n<=256&&n<=data.size()-at,"NC32 invalid/truncated string");
        std::string s(reinterpret_cast<const char*>(data.data()+at),n);at+=n;return s;
    }
    Bytes blob(){
        const auto n=u32();require(n<=fm17::CHECKPOINT_LIMIT&&n<=data.size()-at,"NC32 invalid/truncated native blob");
        Bytes v(data.begin()+static_cast<std::ptrdiff_t>(at),data.begin()+static_cast<std::ptrdiff_t>(at+n));at+=n;return v;
    }
};
std::array<unsigned char,SHA256_DIGEST_LENGTH> digest(const Bytes& v){
    std::array<unsigned char,SHA256_DIGEST_LENGTH> h{};const unsigned char empty=0;
    require(SHA256(v.empty()?&empty:v.data(),v.size(),h.data())!=nullptr,"NC32 SHA256 failed");return h;
}
unsigned op_code(fm17::Op op){
    switch(op){case fm17::Op::STATUS:return 0;case fm17::Op::RECALL:return 1;case fm17::Op::EXPLAIN:return 2;default:throw std::runtime_error("NC32 nonpassive queued operation");}
}
fm17::Op op_decode(unsigned n){
    switch(n){case 0:return fm17::Op::STATUS;case 1:return fm17::Op::RECALL;case 2:return fm17::Op::EXPLAIN;default:throw std::runtime_error("NC32 invalid queued operation");}
}
struct WireOwner {std::string id;Bytes native;OwnerSnapshot meta;};
struct WireCandidate {std::vector<WireOwner> owners;std::size_t selected=0;};
bool lifetime_profile(LifetimeProfile profile) noexcept{return profile==LifetimeProfile::A26||profile==LifetimeProfile::B24x2;}
void pack_owner(Writer& w,const WireOwner& a,LifetimeProfile profile){
    const auto& s=a.meta;w.str(a.id);w.str(s.display_name);w.blob(a.native);
    w.u32(s.slot);w.u32(s.arrivals);w.u64(s.known_mask);w.u64(s.attempted_mask);w.u64(s.valid_mask);w.u64(s.expired_mask);
    w.u32(static_cast<std::uint32_t>(s.queue.size()));
    for(const auto& j:s.queue){w.u32(j.id);w.u32(j.arrived);w.u32(j.due);w.str(j.phrase);w.u8(op_code(j.op));}
    w.u32(static_cast<std::uint32_t>(s.recent.size()));for(const auto& p:s.recent)w.str(p);
    if(lifetime_profile(profile)){
        const auto start=w.data.size();const auto& cut=s.retired;
        w.u32(static_cast<unsigned>(s.profile));w.flag(cut.switched);w.u32(cut.arrivals);w.u32(cut.spent);w.u32(cut.granted);w.u32(cut.observation);
        w.u64(cut.known_mask);w.u64(cut.attempted_mask);w.u64(cut.valid_mask);w.u64(cut.expired_mask);
        require(w.data.size()-start==LIFETIME_METADATA_WIRE_BYTES,"NC32 lifetime typed metadata wire size mismatch");
    }
}
WireOwner unpack_owner(Reader& r,LifetimeProfile profile){
    WireOwner a;a.id=r.str();require(fm17::valid_identity(a.id),"NC32 invalid native identity");
    auto& s=a.meta;s.display_name=r.str();require(s.display_name.size()<=128&&nc31::valid_input_phrase(s.display_name),"NC32 invalid display label");a.native=r.blob();
    s.slot=r.u32();s.arrivals=r.u32();s.known_mask=r.u64();s.attempted_mask=r.u64();s.valid_mask=r.u64();s.expired_mask=r.u64();
    const auto n=r.u32();require(n<=QUEUE_LIMIT,"NC32 queued work count exceeds cap");
    for(unsigned j=0;j<n;++j){Work x;x.id=r.u32();x.arrived=r.u32();x.due=r.u32();x.phrase=r.str();x.op=op_decode(r.u8());s.queue.push_back(std::move(x));}
    const auto recent=r.u32();require(recent<=RECENT_LIMIT,"NC32 recent input count exceeds cap");
    for(unsigned j=0;j<recent;++j)s.recent.push_back(r.str());
    if(lifetime_profile(profile)){
        const auto start=r.at;require(r.u32()==static_cast<unsigned>(profile),"NC32 lifetime expected profile mismatch");s.profile=profile;
        auto& c=s.retired;c.switched=r.flag();c.arrivals=r.u32();c.spent=r.u32();c.granted=r.u32();c.observation=r.u32();
        c.known_mask=r.u64();c.attempted_mask=r.u64();c.valid_mask=r.u64();c.expired_mask=r.u64();
        require(r.at-start==LIFETIME_METADATA_WIRE_BYTES,"NC32 lifetime typed metadata wire size mismatch");
    }
    return a;
}
Bytes pack(const WireCandidate& p,LifetimeProfile profile){
    Writer body;body.u8(static_cast<unsigned>(p.owners.size()));body.u8(static_cast<unsigned>(p.selected));
    for(const auto& o:p.owners)pack_owner(body,o,profile);
    require(body.data.size()<=CANDIDATE_CHECKPOINT_LIMIT-header,"NC32 candidate payload cap");
    const auto& expected=lifetime_profile(profile)?lifetime_magic:magic;
    Writer out;out.data.insert(out.data.end(),expected.begin(),expected.end());out.u32(version);out.u32(static_cast<std::uint32_t>(body.data.size()));
    const auto h=digest(body.data);out.data.insert(out.data.end(),h.begin(),h.end());out.data.insert(out.data.end(),body.data.begin(),body.data.end());return out.data;
}
WireCandidate unpack(const Bytes& file,LifetimeProfile profile){
    require(file.size()>=header&&file.size()<=CANDIDATE_CHECKPOINT_LIMIT,"NC32 candidate header/length invalid or truncated");
    const auto& expected=lifetime_profile(profile)?lifetime_magic:magic;
    require(std::equal(expected.begin(),expected.end(),file.begin()),"NC32 unsupported candidate/profile magic");Reader h{file,expected.size()};
    require(h.u32()==version,"NC32 unsupported candidate version");const auto n=h.u32();require(n==file.size()-header,"NC32 candidate length mismatch");
    Bytes payload(file.begin()+static_cast<std::ptrdiff_t>(header),file.end());const auto hash=digest(payload);
    require(std::equal(hash.begin(),hash.end(),file.begin()+static_cast<std::ptrdiff_t>(h.at)),"NC32 candidate SHA256 mismatch");
    Reader r{payload};WireCandidate p;const auto count=r.u8();p.selected=r.u8();
    require(count>=1&&count<=2&&p.selected<count&&(!lifetime_profile(profile)||(count==1&&p.selected==0)),"NC32 candidate owner count/selection invalid");
    for(unsigned i=0;i<count;++i){auto o=unpack_owner(r,profile);for(const auto& prior:p.owners)require(prior.id!=o.id,"NC32 duplicate owner");p.owners.push_back(std::move(o));}
    require(r.at==payload.size(),"NC32 trailing candidate payload");return p;
}
fs::path safe_parent(const fs::path& path){
    require(!path.empty()&&path.has_filename()&&path.filename()!="."&&path.filename()!="..","NC32 invalid checkpoint target path");
    const auto parent=path.has_parent_path()?path.parent_path():fs::path(".");
    require(fs::is_directory(fs::symlink_status(parent)),"NC32 checkpoint parent not regular directory");
    return parent;
}
void safe_target(const fs::path& p,bool exclusive){
    struct stat st{};
    if(::lstat(p.c_str(),&st)==0)require(!exclusive&&S_ISREG(st.st_mode),"NC32 checkpoint destination exists or is not regular");
    else require(errno==ENOENT,"NC32 checkpoint target inaccessible");
}
Bytes read_file(const fs::path& p,std::size_t limit){
    int fd=::open(p.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    require(fd>=0,"NC32 checkpoint read open failed");
    try{
        struct stat st{};
        require(::fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_size>=0&&static_cast<std::uintmax_t>(st.st_size)<=limit,"NC32 checkpoint type/size invalid");
        Bytes b(static_cast<std::size_t>(st.st_size));std::size_t at=0;
        while(at<b.size()){
            const auto n=::read(fd,b.data()+at,b.size()-at);if(n<0&&errno==EINTR)continue;
            require(n>0,"NC32 checkpoint truncated during read");at+=static_cast<std::size_t>(n);
        }
        unsigned char more=0;ssize_t n;do{n=::read(fd,&more,1);}while(n<0&&errno==EINTR);
        require(n==0,"NC32 checkpoint grew/read failure");const auto rc=::close(fd);fd=-1;require(rc==0,"NC32 checkpoint read close failed");
        return b;
    }catch(...){if(fd>=0)(void)::close(fd);throw;}
}
void write_all(int fd,const Bytes& data,std::size_t limit){
    std::size_t at=0;require(limit<=data.size(),"NC32 invalid write length");
    while(at<limit){
        const auto n=::write(fd,data.data()+at,limit-at);if(n<0&&errno==EINTR)continue;
        require(n>0,"NC32 checkpoint write failed");at+=static_cast<std::size_t>(n);
    }
}
void atomic_write(const fs::path& target,const Bytes& data,bool partial,bool exclusive){
    (void)safe_parent(target);safe_target(target,exclusive);
    const auto pattern=target.string()+".tmp.XXXXXX";std::vector<char> temp(pattern.begin(),pattern.end());temp.push_back('\0');
    int fd=::mkstemp(temp.data());require(fd>=0,"NC32 checkpoint temp creation failed");
    try{
        if(partial){
            write_all(fd,data,data.size()/2);
            throw std::runtime_error("NC32 injected partial save before atomic commit");
        }
        write_all(fd,data,data.size());require(::fsync(fd)==0,"NC32 checkpoint fsync failed");
        const auto rc=::close(fd);fd=-1;require(rc==0,"NC32 checkpoint close failed");
        if(exclusive){
            require(::link(temp.data(),target.c_str())==0,"NC32 exclusive negative copy commit failed");
            (void)::unlink(temp.data());
        }else require(::rename(temp.data(),target.c_str())==0,"NC32 candidate atomic rename failed");
    }catch(...){if(fd>=0)(void)::close(fd);(void)::unlink(temp.data());throw;}
}
class Stage {
    fs::path dir_;
public:
    explicit Stage(const fs::path& parent){
        const auto pattern=(parent/".nc32-native-XXXXXX").string();std::vector<char> tmp(pattern.begin(),pattern.end());tmp.push_back('\0');
        require(::mkdtemp(tmp.data())!=nullptr,"NC32 private native staging creation failed");dir_=tmp.data();
    }
    Stage(const Stage&)=delete;Stage& operator=(const Stage&)=delete;
    ~Stage(){for(const char* id:{"A.fm23","B.fm23","test.fm23"})(void)::unlink((dir_/id).c_str());(void)::rmdir(dir_.c_str());}
    const fs::path& dir()const noexcept{return dir_;}
};
void validate(const CandidateSnapshot& p,LifetimeProfile profile){
    require(p.owners.size()>=1&&p.owners.size()<=2&&p.selected<p.owners.size()&&(!lifetime_profile(profile)||(p.owners.size()==1&&p.selected==0)),"NC32 candidate owner count/selection invalid");
    unsigned total=0;
    for(std::size_t i=0;i<p.owners.size();++i){
        require(p.owners[i].profile==profile,"NC32 candidate profile not explicitly expected");
        const Owner actual(p.owners[i]);
        for(std::size_t j=0;j<i;++j)require(p.owners[j].native.identity!=actual.identity(),"NC32 duplicate owner");
        total+=actual.state().curiosity.total_granted;require(total<=(lifetime_profile(profile)?1u:GRANT_LIMIT),"NC32 global grant authorization exceeded");
    }
}
void save_profile(const fs::path& path,const CandidateSnapshot& p,LifetimeProfile profile,bool fail_after_partial){
    const auto parent=safe_parent(path);validate(p,profile);Stage stage(parent);WireCandidate w;w.selected=p.selected;
    for(const auto& s:p.owners){fm17::save_checkpoint(stage.dir().string(),s.native);WireOwner a;a.id=s.native.identity;a.native=read_file(stage.dir()/(a.id+".fm23"),fm17::CHECKPOINT_LIMIT);a.meta=s;w.owners.push_back(std::move(a));}
    const auto bytes=pack(w,profile);atomic_write(path,bytes,fail_after_partial,false);
}
CandidateSnapshot load_profile(const fs::path& path,LifetimeProfile profile){
    const auto parent=safe_parent(path);auto w=unpack(read_file(path,CANDIDATE_CHECKPOINT_LIMIT),profile);Stage stage(parent);CandidateSnapshot p;p.selected=w.selected;
    for(auto& a:w.owners){
        atomic_write(stage.dir()/(a.id+".fm23"),a.native,false,true);
        a.meta.native=fm17::load_checkpoint(stage.dir().string(),a.id);
        require(a.meta.native.identity==a.id&&!a.meta.native.activity.enabled,"NC32 native restore identity/pause mismatch");
        p.owners.push_back(std::move(a.meta));
    }
    validate(p,profile);return p;
}
}
void save_candidate(const fs::path& path,const CandidateSnapshot& p,bool fail_after_partial){save_profile(path,p,LifetimeProfile::Legacy24,fail_after_partial);}
CandidateSnapshot load_candidate(const fs::path& path){return load_profile(path,LifetimeProfile::Legacy24);}
void save_lifetime_candidate(const fs::path& path,const CandidateSnapshot& p,LifetimeProfile profile,bool partial){
    require(lifetime_profile(profile),"NC32 explicit lifetime profile required");save_profile(path,p,profile,partial);
}
CandidateSnapshot load_lifetime_candidate(const fs::path& path,LifetimeProfile expected){
    require(lifetime_profile(expected),"NC32 explicit lifetime profile required");return load_profile(path,expected);
}
void negative_lifetime_retired_copy(const fs::path& src,const fs::path& dst){
    // Actual isolated semantic control: validate genuine source, retain exact
    // native FM17CP6 bytes and all masks/current metadata; change only the
    // sealed paid cutoff statistic, recompute envelope SHA, never overwrite.
    const auto profile=LifetimeProfile::B24x2;(void)load_lifetime_candidate(src,profile);
    auto w=unpack(read_file(src,CANDIDATE_CHECKPOINT_LIMIT),profile);auto& c=w.owners[0].meta.retired;
    require(c.switched&&c.spent==1,"NC32 semantic negative requires real switched paid cut");c.spent=0;
    atomic_write(dst,pack(w,profile),false,true);
}
}
