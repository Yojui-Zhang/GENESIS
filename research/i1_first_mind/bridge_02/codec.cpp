#include "codec.hpp"
#include "../nc32/checkpoint.hpp"
#include <openssl/sha.h>
#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <filesystem>
#include <limits>
#include <fcntl.h>
#include <stdexcept>
#include <string_view>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>
#include <vector>
namespace bridge_02 {
namespace {
namespace fs=std::filesystem;
using Bytes=std::vector<unsigned char>;
constexpr std::array<unsigned char,10> magic{{'G','M','B','R','I','D','G','E','1','\n'}};
constexpr std::uint32_t version=1;
constexpr std::size_t header=magic.size()+8+SHA256_DIGEST_LENGTH;
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
struct Writer {
    Bytes data;
    void u8(unsigned n){require(n<=255,"BRIDGE-02 byte overflow");data.push_back(static_cast<unsigned char>(n));}
    void u16(unsigned n){require(n<=65535,"BRIDGE-02 u16 overflow");for(unsigned j=0;j<2;++j)u8((n>>(8*j))&255u);}
    void u32(std::uint32_t n){for(unsigned j=0;j<4;++j)u8((n>>(8*j))&255u);}
    void str(std::string_view s,std::size_t max){require(s.size()<=max,"BRIDGE-02 oversized text");u32(static_cast<std::uint32_t>(s.size()));data.insert(data.end(),s.begin(),s.end());}
    void blob(const Bytes& x){require(!x.empty()&&x.size()<=nc32::CANDIDATE_CHECKPOINT_LIMIT,"BRIDGE-02 nested native size invalid");u32(static_cast<std::uint32_t>(x.size()));data.insert(data.end(),x.begin(),x.end());}
};
struct Reader {
    const Bytes& data;std::size_t at=0;
    unsigned u8(){require(at<data.size(),"BRIDGE-02 truncated byte");return data[at++];}
    unsigned u16(){unsigned n=0;for(unsigned j=0;j<2;++j)n|=u8()<<(8*j);return n;}
    std::uint32_t u32(){std::uint32_t n=0;for(unsigned j=0;j<4;++j)n|=static_cast<std::uint32_t>(u8())<<(8*j);return n;}
    std::string str(std::size_t max){const auto n=u32();require(n<=max&&n<=data.size()-at,"BRIDGE-02 truncated/oversized text");std::string s(reinterpret_cast<const char*>(data.data()+at),n);at+=n;return s;}
    Bytes blob(){const auto n=u32();require(n>0&&n<=nc32::CANDIDATE_CHECKPOINT_LIMIT&&n<=data.size()-at,"BRIDGE-02 truncated/oversized nested checkpoint");Bytes x(data.begin()+static_cast<std::ptrdiff_t>(at),data.begin()+static_cast<std::ptrdiff_t>(at+n));at+=n;return x;}
};
std::array<unsigned char,SHA256_DIGEST_LENGTH> digest(const Bytes& x){
    std::array<unsigned char,SHA256_DIGEST_LENGTH> h{};const unsigned char empty=0;
    require(SHA256(x.empty()?&empty:x.data(),x.size(),h.data())!=nullptr,"BRIDGE-02 hash failed");return h;
}
struct Wire {
    std::string owner,epoch;
    std::array<std::string,3> tokens;
    unsigned generation=0,boundaries=0,epoch_generation=0;
    Bytes native;
    std::vector<Record> records;
};
fm17::Op read_op(Reader& r){const auto n=r.u8();require(n<=static_cast<unsigned>(fm17::Op::EXPLAIN),"BRIDGE-02 forbidden/unknown operation");return static_cast<fm17::Op>(n);}
void write_record(Writer& w,const Record& r){
    w.u8(static_cast<unsigned>(r.kind));w.u8(static_cast<unsigned>(r.transition));w.u8(r.id);w.str(r.origin_epoch(),64);
    w.u8(r.observed_slot);w.u8(r.observed_arrivals);w.u16(r.mask_before);w.u16(r.mask_after);w.u32(r.generation_before);w.u32(r.generation_after);
    if(r.kind==Kind::DEMO){w.u8(r.token1);w.u8(r.token2);for(const auto& a:r.actual){
        w.u8(a.work_id);w.u8(a.slot);w.u8(a.binding_index);w.u8(static_cast<unsigned>(a.op));w.u8(static_cast<unsigned>(a.outcome));
    }}else if(r.kind==Kind::CORRECTION){w.u8(r.correction_binding);w.u8(static_cast<unsigned>(r.old_op));w.u8(static_cast<unsigned>(r.new_op));w.u32(r.correction_summary_serial);}
    else throw std::runtime_error("BRIDGE-02 invalid write record kind");
}
Record read_record(Reader& r){
    Record x;const auto kind=r.u8(),transition=r.u8();
    require(kind<=static_cast<unsigned>(Kind::CORRECTION)&&transition<=static_cast<unsigned>(Transition::CORRECTION),"BRIDGE-02 invalid record tag");
    x.kind=static_cast<Kind>(kind);x.transition=static_cast<Transition>(transition);x.id=static_cast<std::uint8_t>(r.u8());
    const auto epoch=r.str(64);x.original_epoch_size=static_cast<std::uint8_t>(epoch.size());std::copy(epoch.begin(),epoch.end(),x.original_epoch.begin());
    x.observed_slot=static_cast<std::uint8_t>(r.u8());x.observed_arrivals=static_cast<std::uint8_t>(r.u8());
    x.mask_before=static_cast<std::uint16_t>(r.u16());x.mask_after=static_cast<std::uint16_t>(r.u16());x.generation_before=r.u32();x.generation_after=r.u32();
    if(x.kind==Kind::DEMO){x.token1=static_cast<std::uint8_t>(r.u8());x.token2=static_cast<std::uint8_t>(r.u8());for(auto& a:x.actual){
        a.work_id=static_cast<std::uint8_t>(r.u8());a.slot=static_cast<std::uint8_t>(r.u8());a.binding_index=static_cast<std::uint8_t>(r.u8());a.op=read_op(r);const auto f=r.u8();require(f<=static_cast<unsigned>(Functional::UNKNOWN),"BRIDGE-02 invalid primitive outcome");a.outcome=static_cast<Functional>(f);
    }}else{x.correction_binding=static_cast<std::uint8_t>(r.u8());x.old_op=read_op(r);x.new_op=read_op(r);x.correction_summary_serial=r.u32();}
    return x;
}
Bytes pack(const Wire& x){
    Writer body;body.str(x.owner,4);body.str(x.epoch,64);for(const auto& t:x.tokens)body.str(t,32);
    body.u32(x.generation);body.u32(x.boundaries);body.u32(x.epoch_generation);body.blob(x.native);
    require(x.records.size()<=Ledger::capacity,"BRIDGE-02 record cap");body.u8(static_cast<unsigned>(x.records.size()));for(const auto& r:x.records)write_record(body,r);
    require(body.data.size()<=CHECKPOINT_LIMIT-header,"BRIDGE-02 complete checkpoint exceeds 256 KiB");
    Writer out;out.data.insert(out.data.end(),magic.begin(),magic.end());out.u32(version);out.u32(static_cast<std::uint32_t>(body.data.size()));
    const auto h=digest(body.data);out.data.insert(out.data.end(),h.begin(),h.end());out.data.insert(out.data.end(),body.data.begin(),body.data.end());return out.data;
}
Wire unpack(const Bytes& file){
    require(file.size()>=header&&file.size()<=CHECKPOINT_LIMIT&&std::equal(magic.begin(),magic.end(),file.begin()),"BRIDGE-02 invalid header/magic/size");Reader h{file,magic.size()};
    require(h.u32()==version&&h.u32()==file.size()-header,"BRIDGE-02 version/length mismatch");
    const Bytes payload(file.begin()+static_cast<std::ptrdiff_t>(header),file.end());const auto hash=digest(payload);
    require(std::equal(hash.begin(),hash.end(),file.begin()+static_cast<std::ptrdiff_t>(h.at)),"BRIDGE-02 SHA256 mismatch");Reader r{payload};Wire x;
    x.owner=r.str(4);x.epoch=r.str(64);for(auto& t:x.tokens)t=r.str(32);x.generation=r.u32();x.boundaries=r.u32();x.epoch_generation=r.u32();x.native=r.blob();
    const auto n=r.u8();require(n<=Ledger::capacity,"BRIDGE-02 evidence count cap");for(unsigned i=0;i<n;++i)x.records.push_back(read_record(r));
    require(r.at==payload.size(),"BRIDGE-02 illegal trailing extension");return x;
}
fs::path safe_parent(const fs::path& p){
    require(!p.empty()&&p.has_filename()&&p.extension()==".bridge"&&p.filename()!=".bridge","BRIDGE-02 wrong research checkpoint extension");
    const auto parent=p.has_parent_path()?p.parent_path():fs::path(".");
    require(fs::is_directory(fs::symlink_status(parent)),"BRIDGE-02 checkpoint parent not regular directory");return parent;
}
bool target_exists(const fs::path& p){
    struct stat st{};if(::lstat(p.c_str(),&st)==0){require(S_ISREG(st.st_mode),"BRIDGE-02 nonregular destination refused");return true;}
    require(errno==ENOENT,"BRIDGE-02 destination inaccessible");return false;
}
Bytes read_file(const fs::path& p,std::size_t limit){
    int fd=::open(p.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);require(fd>=0,"BRIDGE-02 file open failed");
    try{struct stat st{};require(::fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_size>=0&&static_cast<std::uintmax_t>(st.st_size)<=limit,"BRIDGE-02 file type/size invalid");
        Bytes b(static_cast<std::size_t>(st.st_size));std::size_t at=0;while(at<b.size()){const auto n=::read(fd,b.data()+at,b.size()-at);if(n<0&&errno==EINTR)continue;require(n>0,"BRIDGE-02 truncated file");at+=static_cast<std::size_t>(n);}
        unsigned char tail=0;ssize_t n;do{n=::read(fd,&tail,1);}while(n<0&&errno==EINTR);require(n==0,"BRIDGE-02 file grew/read failed");
        const auto rc=::close(fd);fd=-1;require(rc==0,"BRIDGE-02 file close failed");return b;
    }catch(...){if(fd>=0)(void)::close(fd);throw;}
}
void write_all(int fd,const Bytes& b,std::size_t limit){
    require(limit<=b.size(),"BRIDGE-02 bad write length");std::size_t at=0;
    while(at<limit){const auto n=::write(fd,b.data()+at,limit-at);if(n<0&&errno==EINTR)continue;require(n>0,"BRIDGE-02 write failed");at+=static_cast<std::size_t>(n);}
}
void atomic_write(const fs::path& p,const Bytes& data,bool replace,bool partial){
    require(!target_exists(p)||replace,"BRIDGE-02 existing destination refused");
    const auto pattern=p.string()+".tmp.XXXXXX";std::vector<char> tmp(pattern.begin(),pattern.end());tmp.push_back('\0');
    int fd=::mkstemp(tmp.data());require(fd>=0,"BRIDGE-02 private temp creation failed");
    try{
        if(partial){write_all(fd,data,data.size()/2);throw std::runtime_error("BRIDGE-02 injected partial save before commit");}
        write_all(fd,data,data.size());require(::fsync(fd)==0,"BRIDGE-02 fsync failed");const auto rc=::close(fd);fd=-1;require(rc==0,"BRIDGE-02 close failed");
        if(replace){require(target_exists(p)&&::rename(tmp.data(),p.c_str())==0,"BRIDGE-02 atomic replacement failed");}
        else{require(::link(tmp.data(),p.c_str())==0,"BRIDGE-02 exclusive commit failed");(void)::unlink(tmp.data());}
    }catch(...){if(fd>=0)(void)::close(fd);(void)::unlink(tmp.data());throw;}
}
class Stage {
    fs::path dir_;
public:
    explicit Stage(const fs::path& parent){const auto pattern=(parent/".bridge-stage-XXXXXX").string();std::vector<char> tmp(pattern.begin(),pattern.end());tmp.push_back('\0');require(::mkdtemp(tmp.data())!=nullptr,"BRIDGE-02 private staging creation failed");dir_=tmp.data();}
    Stage(const Stage&)=delete;Stage& operator=(const Stage&)=delete;
    ~Stage(){(void)::unlink((dir_/"native.candidate").c_str());(void)::rmdir(dir_.c_str());}
    fs::path nested() const{return dir_/"native.candidate";}
};
Restored restore_wire(const Wire& x,const fs::path& parent,const std::string& expected_owner){
    require(fm17::valid_identity(expected_owner)&&x.owner==expected_owner,"BRIDGE-02 expected owner mismatch");
    Stage stage(parent);atomic_write(stage.nested(),x.native,false,false);const auto snapshot=nc32::load_candidate(stage.nested());
    require(snapshot.owners.size()==1&&snapshot.selected==0,"BRIDGE-02 exactly one native owner required");
    nc32::Owner owner(snapshot.owners[0]);require(owner.identity()==x.owner&&owner.context()==x.epoch&&!owner.active(),"BRIDGE-02 nested native owner/epoch/pause mismatch");
    const std::array<std::string_view,3> names{{x.tokens[0],x.tokens[1],x.tokens[2]}};compose_01::Learner learner(names);
    auto ledger=Ledger::restore(owner,learner,x.records,x.generation,x.boundaries,x.epoch_generation);
    return {std::move(owner),std::move(learner),std::move(ledger),x.generation};
}
}
void save(const fs::path& p,const nc32::Owner& owner,const compose_01::Learner& learner,const Ledger& ledger,unsigned generation,bool partial){
    const auto parent=safe_parent(p);ledger.validate(owner,learner,generation);const bool replace=target_exists(p);
    // A prior legitimate snapshot of the same owner is the only permitted
    // replacement. Other-owner, malformed, symlink, or arbitrary files stay untouched.
    if(replace)(void)restore_wire(unpack(read_file(p,CHECKPOINT_LIMIT)),parent,owner.identity());
    Stage stage(parent);nc32::CandidateSnapshot native;native.owners.push_back(owner.snapshot());nc32::save_candidate(stage.nested(),native);
    Wire w;w.owner=owner.identity();w.epoch=owner.context();w.generation=generation;w.boundaries=ledger.boundaries();w.epoch_generation=ledger.epoch_generation();
    for(std::uint8_t j=0;j<3;++j)w.tokens[j]=std::string(learner.token_name(j));
    for(std::size_t j=0;j<ledger.size();++j)w.records.push_back(ledger.at(j));
    w.native=read_file(stage.nested(),nc32::CANDIDATE_CHECKPOINT_LIMIT);
    atomic_write(p,pack(w),replace,partial);
}
Restored load(const fs::path& p,const std::string& expected_owner,const std::string& fresh_epoch){
    const auto parent=safe_parent(p);auto restored=restore_wire(unpack(read_file(p,CHECKPOINT_LIMIT)),parent,expected_owner);
    require(!fresh_epoch.empty()&&fresh_epoch!=restored.owner.context()&&restored.generation<std::numeric_limits<unsigned>::max(),
        "BRIDGE-02 fresh open epoch/generation required");
    // Owner.pause is existing native epoch/explicit disabled activity authority.
    // It may expire pending questions generally; saved bridge scope has none.
    restored.owner.pause(fresh_epoch);
    require(restored.ledger.rebind(restored.owner,restored.generation+1),"BRIDGE-02 fresh native epoch boundary mismatch");
    ++restored.generation;restored.ledger.validate(restored.owner,restored.learner,restored.generation);
    return restored;
}
void negative_copy(const fs::path& src,const fs::path& dst){
    const auto parent=safe_parent(src);(void)safe_parent(dst);
    require(!target_exists(dst),"BRIDGE-02 negative control destination exists");
    auto w=unpack(read_file(src,CHECKPOINT_LIMIT));
    const auto actual=restore_wire(w,parent,w.owner); // validates genuine source first
    auto record=std::find_if(w.records.begin(),w.records.end(),[](const Record& r){return r.kind==Kind::DEMO;});
    require(record!=w.records.end()&&record->actual[0].work_id>2&&actual.owner.seen_arrivals()>=2&&
        !(actual.owner.known_mask()&(std::uint64_t{1}<<1)),"BRIDGE-02 no demonstrated prior unknown arrival for semantic control");
    record->actual[0].work_id=2; // deliberately invalid actual evidence: native snapshot bytes untouched
    atomic_write(dst,pack(w),false,false);
}
void negative_resource_copy(const fs::path& src,const fs::path& dst){
    const auto parent=safe_parent(src);(void)safe_parent(dst);
    require(!target_exists(dst),"BRIDGE-02 resource-negative destination exists");
    auto w=unpack(read_file(src,CHECKPOINT_LIMIT));
    const auto actual=restore_wire(w,parent,w.owner); // full existing native and ledger validation first
    const auto& owner=actual.owner;const auto& s=owner.state();const auto& q=s.curiosity;
    require(w.records.empty()&&!owner.active()&&owner.current_slot()==0&&owner.seen_arrivals()==0&&s.bindings.size()==2&&
        q.enabled&&q.renewable&&q.total_granted==1&&!q.spent&&q.remaining==1&&!q.serial&&!q.observation&&q.pending_id.empty()&&q.pending_phrase.empty()&&
        !s.activity.operations&&!s.autobiography.serial&&q.needs.empty(),"BRIDGE-02 resource-negative copy requires genuine unused-grant S1 shape");
    // These are existing envelopes, not an alternative load or writable
    // owner representation. The validated S1 has no source/effect records.
    constexpr std::size_t nested_header=48;
    const auto envelope=[](const Bytes& bytes,std::string_view tag,unsigned schema){
        require(tag.size()==8&&bytes.size()>=nested_header&&std::equal(tag.begin(),tag.end(),bytes.begin()),"BRIDGE-02 resource-negative nested magic");
        Reader h{bytes,8};require(h.u32()==schema&&h.u32()==bytes.size()-nested_header,"BRIDGE-02 resource-negative nested schema/length");
        const Bytes body(bytes.begin()+nested_header,bytes.end());const auto hash=digest(body);
        require(std::equal(hash.begin(),hash.end(),bytes.begin()+16),"BRIDGE-02 resource-negative nested source hash");
    };
    const auto rehash=[](Bytes& bytes){const Bytes body(bytes.begin()+nested_header,bytes.end());const auto hash=digest(body);std::copy(hash.begin(),hash.end(),bytes.begin()+16);};
    envelope(w.native,"GMCAND1\n",1);
    Reader c{w.native,nested_header};require(c.u8()==1&&c.u8()==0&&c.str(4)==owner.identity()&&c.str(128)==owner.display_name(),"BRIDGE-02 resource-negative native owner prefix");
    auto native=c.blob();const auto native_offset=c.at-native.size();
    envelope(native,"FM17CP6\n",6);
    Reader n{native,nested_header};require(n.str(4)==owner.identity()&&!n.u32()&&!n.u32()&&!n.u8(),"BRIDGE-02 resource-negative effectless prefix");
    require(n.u32()==s.bindings.size(),"BRIDGE-02 resource-negative binding count");
    for(const auto& b:s.bindings){
        require(n.str(256)==b.phrase&&n.u8()==static_cast<unsigned>(b.op)&&n.u32()==b.uses&&n.u32()==b.successes&&n.u32()==b.unresolved&&
            n.u8()==static_cast<unsigned>(b.protected_binding)&&n.u32()==b.last_used,"BRIDGE-02 resource-negative verified binding prefix");
    }
    require(!n.u32()&&!n.u32()&&n.str(64).empty()&&n.str(64).empty()&&!n.u32()&&!n.u8()&&!n.u8()&&n.str(2048).empty(),"BRIDGE-02 resource-negative no source or goal prefix");
    require(n.u8()==1&&n.u32()==1&&!n.u32()&&!n.u32()&&!n.u32()&&n.u8()==1,"BRIDGE-02 resource-negative exact existing resource prefix");
    const auto grant_offset=n.at;require(n.u32()==1,"BRIDGE-02 resource-negative original grant not one");
    // The only semantic field changed: G=0, S=0, A=1 is inconsistent.
    // Preserve every other byte of the existing payload and rehash all layers.
    std::fill_n(native.begin()+static_cast<std::ptrdiff_t>(grant_offset),4,0);
    rehash(native);std::copy(native.begin(),native.end(),w.native.begin()+static_cast<std::ptrdiff_t>(native_offset));rehash(w.native);
    atomic_write(dst,pack(w),false,false);
}
}
