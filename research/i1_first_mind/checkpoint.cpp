#include "individual.hpp"
#include <openssl/sha.h>
#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fcntl.h>
#include <set>
#include <stdexcept>
#include <string_view>
#include <sys/stat.h>
#include <unistd.h>
#include <utility>

namespace fm17 {
namespace detail {
bool valid_text(std::string_view,std::size_t,bool,bool) noexcept;
bool valid_goal_token(std::string_view) noexcept;
bool valid_binding_phrase(std::string_view) noexcept;
bool valid_curiosity(const IndividualSession&);
bool valid_autobiography(const IndividualSession&);
bool valid_memory(const IndividualSession&) noexcept;
void expire_curiosity_pending(IndividualSession&);
}
namespace {
using Bytes=std::vector<unsigned char>;
constexpr std::array<unsigned char,8> old_magic{{'F','M','1','7','C','P','1','\n'}};
constexpr std::array<unsigned char,8> old_magic2{{'F','M','1','7','C','P','2','\n'}};
constexpr std::array<unsigned char,8> old_magic3{{'F','M','1','7','C','P','3','\n'}};
constexpr std::array<unsigned char,8> old_magic4{{'F','M','1','7','C','P','4','\n'}};
constexpr std::array<unsigned char,8> old_magic5{{'F','M','1','7','C','P','5','\n'}};
constexpr std::array<unsigned char,8> magic{{'F','M','1','7','C','P','6','\n'}};
constexpr std::uint32_t schema=6;
constexpr std::size_t header_size=magic.size()+4+4+SHA256_DIGEST_LENGTH;
void require(bool value,const char* message) {
    if(!value)throw std::runtime_error(message);
}
struct Writer {
    Bytes data;
    void u8(unsigned n){require(n<=255,"checkpoint byte overflow");data.push_back(static_cast<unsigned char>(n));}
    void u32(std::uint32_t n){for(unsigned i=0;i<4;++i)u8((n>>(8*i))&255);}
    void flag(bool b){u8(b?1u:0u);}
    void str(const std::string& s){
        require(s.size()<=CHECKPOINT_LIMIT,"checkpoint string oversized");
        u32(static_cast<std::uint32_t>(s.size()));
        data.insert(data.end(),s.begin(),s.end());
        require(data.size()<=CHECKPOINT_LIMIT,"checkpoint payload oversized");
    }
};
struct Reader {
    const Bytes& data;
    std::size_t at=0;
    unsigned u8(){require(at<data.size(),"truncated checkpoint byte");return data[at++];}
    std::uint32_t u32(){
        std::uint32_t n=0;
        for(unsigned i=0;i<4;++i)n|=static_cast<std::uint32_t>(u8())<<(8*i);
        return n;
    }
    bool flag(){const auto b=u8();require(b<=1,"noncanonical checkpoint flag");return b!=0;}
    std::string str(std::size_t limit){
        const std::size_t n=u32();
        require(n<=limit&&n<=data.size()-at,"checkpoint string invalid or truncated");
        std::string s(reinterpret_cast<const char*>(data.data()+at),n);at+=n;return s;
    }
};
std::array<unsigned char,SHA256_DIGEST_LENGTH> digest(const Bytes& data) {
    std::array<unsigned char,SHA256_DIGEST_LENGTH> result{};
    require(SHA256(data.data(),data.size(),result.data())!=nullptr,"checkpoint SHA256 failure");
    return result;
}
unsigned op_code(Op op) {
    switch(op){
    case Op::STATUS:return 0;
    case Op::RECALL:return 1;
    case Op::EXPLAIN:return 2;
    case Op::VERIFY:return 3;
    case Op::STOP:return 4;
    }
    throw std::runtime_error("invalid checkpoint operation");
}
Op decode_op(unsigned n) {
    switch(n){
    case 0:return Op::STATUS;
    case 1:return Op::RECALL;
    case 2:return Op::EXPLAIN;
    case 3:return Op::VERIFY;
    case 4:return Op::STOP;
    default:throw std::runtime_error("invalid checkpoint operation code");
    }
}
bool source_pin(const nc15::Evidence& e) {
    // Identity and digest pins only, identical to the existing verified
    // source catalogue. No hidden file read or claim-value lookup.
    struct Pin {const char* path;const char* rev;const char* sha;};
    constexpr std::array<Pin,5> pins{{
      {"docs/ARCHITECTURE_LOCK.md","85942a6b5da4277f279688750b3c57ec00accc86","8171f9d001eba376de9dd29fc6919411c5c82721b1f78019912607fec92928f6"},
      {"docs/ARCHITECTURE_LOCK.md","5e5b5ce5a9ae1b7d5716578bbb256d53c4206320","7ae151fa90f28b9b64c30a5b3e84d34132075f08335fbad8321bc6ad06b675c3"},
      {"docs/ARCHITECTURE_LOCK.md","a1583544cc963d719d1c5c9cf467efc3ef05c8b7","5eca76393d887cd99313cf0193c4f0d3be80c0155b1e2cac8350d96c3cc73b2f"},
      {"docs/ARCHITECTURE_LOCK.md","84bdae1c01d192e359b5934386b651e1001d9bbe","b71b2e4f6da7758fb931d7586154b64c57c6afa39dab4a0be3add00621c5259d"},
      {"PROJECT_PLAN.md","84bdae1c01d192e359b5934386b651e1001d9bbe","28331df7f7c6a3ab370068d51eb5a0afdf31f76077df4f99953ab2a6349c6ecb"}
    }};
    for(const auto& p:pins)if(e.source_reference==p.path&&e.source_revision==p.rev&&e.source_digest==p.sha)return true;
    return false;
}
void validate_evidence(const nc15::Evidence& e) {
    require(source_pin(e)&&e.eligible,"checkpoint evidence not from pinned source custody");
    require(detail::valid_goal_token(e.effective_scope)&&detail::valid_goal_token(e.claim_key)&&
            detail::valid_text(e.claim_value,256,false,false)&&
            detail::valid_text(e.evidence_location,128,false,false)&&
            detail::valid_text(e.authority_basis,4096,true,false)&&
            detail::valid_text(e.version,64,false,false)&&
            detail::valid_text(e.supersedes_version,64,false,true)&&
            detail::valid_text(e.original_line,4096,true,false),"checkpoint evidence field invalid");
    if(e.source_reference=="docs/ARCHITECTURE_LOCK.md")
        require(e.effective_scope=="architecture"&&e.claim_key=="mainline"&&!e.supersedes_version.empty(),
                "checkpoint architecture evidence scope invalid");
    else require(e.effective_scope=="research_plan"&&e.claim_key=="first_mind_sequence"&&e.supersedes_version.empty(),
                 "checkpoint plan evidence scope invalid");
}
std::vector<nc15::Evidence> validate_session(const IndividualSession& s) {
    require(valid_identity(s.identity)&&!s.pending,"checkpoint identity invalid or effect pending");
    require(s.bindings.size()<=MAX_BINDINGS&&s.experiences.size()<=MAX_EXPERIENCES&&
            s.sequence==s.experiences.size(),"checkpoint binding/experience bounds");
    std::set<std::string> phrases;
    for(const auto& b:s.bindings) {
        require(detail::valid_binding_phrase(b.phrase)&&phrases.insert(b.phrase).second,"checkpoint invalid or duplicate binding");
        (void)op_code(b.op);
    }
    unsigned order=0;
    for(const auto& e:s.experiences)
        require(e.sequence==++order&&detail::valid_text(e.operation,64,false,false)&&
                detail::valid_text(e.outcome,64,false,false)&&detail::valid_text(e.detail,2048,true,true),
                "checkpoint invalid confirmed experience chronology");
    const auto& goal=s.goal;
    require(goal.budget<=1,"checkpoint invalid goal budget");
    if(goal.scope.empty()||goal.key.empty())
        require(goal.scope.empty()&&goal.key.empty()&&!goal.active&&!goal.used&&goal.budget==0,"checkpoint partial empty goal");
    else require(detail::valid_goal_token(goal.scope)&&detail::valid_goal_token(goal.key),"checkpoint invalid goal token");
    require(detail::valid_text(s.last_reason,2048,true,true),"checkpoint invalid last reason");
    auto records=s.belief.inspected();
    require(records.size()<=32&&s.evidence_order==records.size(),"checkpoint evidence count/order invalid");
    std::set<std::pair<std::string,std::string>> sources;
    order=0;
    for(const auto& e:records) {
        validate_evidence(e);
        require(e.observed_order==++order&&sources.emplace(e.source_reference,e.source_revision).second,
                "checkpoint repeated or unordered source acquisition");
    }
    require(detail::valid_curiosity(s),"checkpoint curiosity state invalid");
    require(detail::valid_autobiography(s),"checkpoint autobiography state invalid");
    require(detail::valid_memory(s),"checkpoint native binding memory state invalid");
    require(s.activity.operations<=64&&sizeof(ActivityState)<=2*1024,"checkpoint activity state invalid");
    require(s.logical_bytes()<=PRIVATE_LIMIT,"checkpoint exceeds private bound");
    return records;
}
void encode_evidence(Writer& w,const nc15::Evidence& e) {
    w.str(e.source_reference);w.str(e.source_revision);w.str(e.source_digest);
    w.str(e.effective_scope);w.str(e.claim_key);w.str(e.claim_value);
    w.str(e.evidence_location);w.str(e.authority_basis);w.str(e.version);
    w.str(e.supersedes_version);w.str(e.original_line);w.u32(e.observed_order);w.flag(e.eligible);
}
nc15::Evidence decode_evidence(Reader& r) {
    nc15::Evidence e;
    e.source_reference=r.str(128);e.source_revision=r.str(40);e.source_digest=r.str(64);
    e.effective_scope=r.str(64);e.claim_key=r.str(64);e.claim_value=r.str(256);
    e.evidence_location=r.str(128);e.authority_basis=r.str(4096);e.version=r.str(64);
    e.supersedes_version=r.str(64);e.original_line=r.str(4096);e.observed_order=r.u32();e.eligible=r.flag();
    validate_evidence(e);return e;
}
Bytes encode(const IndividualSession& s) {
    const auto records=validate_session(s);
    Writer body;
    body.str(s.identity);body.u32(s.sequence);body.u32(s.evidence_order);body.flag(s.pending);
    body.u32(static_cast<std::uint32_t>(s.bindings.size()));
    for(const auto& b:s.bindings){body.str(b.phrase);body.u8(op_code(b.op));body.u32(b.uses);body.u32(b.successes);body.u32(b.unresolved);body.flag(b.protected_binding);body.u32(b.last_used);}
    body.u32(static_cast<std::uint32_t>(s.experiences.size()));
    for(const auto& e:s.experiences){body.u32(e.sequence);body.str(e.operation);body.str(e.outcome);body.str(e.detail);}
    body.u32(static_cast<std::uint32_t>(records.size()));
    for(const auto& e:records)encode_evidence(body,e);
    body.str(s.goal.scope);body.str(s.goal.key);body.u32(s.goal.budget);
    body.flag(s.goal.active);body.flag(s.goal.used);body.str(s.last_reason);
    const auto& c=s.curiosity;
    body.flag(c.enabled);body.u32(c.remaining);body.u32(c.spent);body.u32(c.observation);body.u32(c.serial);
    body.flag(c.renewable);body.u32(c.total_granted);
    body.str(c.epoch);body.str(c.pending_id);body.str(c.pending_phrase);
    body.u32(static_cast<std::uint32_t>(c.needs.size()));
    for(const auto& n:c.needs){body.str(n.phrase);body.str(n.state);body.u32(n.seen);body.u32(n.last_seen);body.u32(n.first_seen);}
    const auto& a=s.autobiography;
    body.u32(a.serial);body.u32(a.dropped);body.u32(static_cast<std::uint32_t>(a.summaries.size()));
    for(const auto& x:a.summaries) {
        body.u32(x.serial);body.u32(x.cost);body.str(x.phrase);body.str(x.question_id);
        body.str(x.action);body.str(x.response);body.str(x.old_op);body.str(x.new_op);body.str(x.reason);
    }
    for(const auto& f:a.functions) {
        body.u32(f.attempts);body.u32(f.successes);body.u32(f.unresolved);body.u32(f.rejected);body.str(f.last);
    }
    body.flag(s.activity.enabled);body.u32(s.activity.operations);
    body.u8(static_cast<unsigned>(s.memory_policy));body.u32(s.memory_clock);
    require(body.data.size()<=CHECKPOINT_LIMIT-header_size,"checkpoint file cap exceeded");
    Writer file;file.data.insert(file.data.end(),magic.begin(),magic.end());
    file.u32(schema);file.u32(static_cast<std::uint32_t>(body.data.size()));
    const auto hash=digest(body.data);file.data.insert(file.data.end(),hash.begin(),hash.end());
    file.data.insert(file.data.end(),body.data.begin(),body.data.end());
    return file.data;
}
IndividualSession decode(const Bytes& file,const std::string& expected) {
    require(file.size()>=header_size&&file.size()<=CHECKPOINT_LIMIT,"checkpoint header invalid or truncated");
    require(!std::equal(old_magic.begin(),old_magic.end(),file.begin()),"unsupported checkpoint schema 1; no implicit import");
    require(!std::equal(old_magic2.begin(),old_magic2.end(),file.begin()),"unsupported checkpoint schema 2; no implicit import");
    require(!std::equal(old_magic3.begin(),old_magic3.end(),file.begin()),"unsupported checkpoint schema 3; no implicit import");
    require(!std::equal(old_magic4.begin(),old_magic4.end(),file.begin()),"unsupported checkpoint schema 4; no implicit import");
    require(!std::equal(old_magic5.begin(),old_magic5.end(),file.begin()),"unsupported checkpoint schema 5; no implicit import");
    require(std::equal(magic.begin(),magic.end(),file.begin()),"checkpoint header invalid");
    Reader head{file,magic.size()};
    require(head.u32()==schema,"unsupported checkpoint schema");
    const auto n=head.u32();
    require(n==file.size()-header_size,"checkpoint payload length mismatch");
    Bytes payload(file.begin()+header_size,file.end());
    const auto hash=digest(payload);
    require(std::equal(hash.begin(),hash.end(),file.begin()+head.at),"checkpoint SHA256 mismatch");
    Reader r{payload};
    const auto id=r.str(4);
    require(id==expected&&valid_identity(id),"checkpoint identity mismatch");
    auto s=create_individual(id);
    s.sequence=r.u32();s.evidence_order=r.u32();
    require(!r.flag(),"checkpoint contains pending effect");
    const auto nb=r.u32();require(nb<=MAX_BINDINGS,"checkpoint binding count exceeded");
    for(unsigned i=0;i<nb;++i) {
        Binding b;b.phrase=r.str(256);b.op=decode_op(r.u8());
        b.uses=r.u32();b.successes=r.u32();b.unresolved=r.u32();b.protected_binding=r.flag();b.last_used=r.u32();s.bindings.push_back(std::move(b));
    }
    const auto ne=r.u32();require(ne<=MAX_EXPERIENCES,"checkpoint experience count exceeded");
    for(unsigned i=0;i<ne;++i) {
        Experience e;e.sequence=r.u32();e.operation=r.str(64);e.outcome=r.str(64);e.detail=r.str(2048);
        s.experiences.push_back(std::move(e));
    }
    const auto nr=r.u32();require(nr<=32&&nr==s.evidence_order,"checkpoint invalid evidence count");
    std::set<std::pair<std::string,std::string>> sources;
    for(unsigned i=0;i<nr;++i) {
        auto e=decode_evidence(r);
        require(e.observed_order==i+1&&sources.emplace(e.source_reference,e.source_revision).second,
                "checkpoint unordered or duplicated evidence");
        // Rehydrate only stored, already-observed records; not an
        // external acquisition, source file access, or pending effect.
        s.belief.learn(nc15::Bundle{"checkpoint",{std::move(e)}});
    }
    s.goal.scope=r.str(64);s.goal.key=r.str(64);s.goal.budget=r.u32();
    s.goal.active=r.flag();s.goal.used=r.flag();s.last_reason=r.str(2048);
    auto& c=s.curiosity;
    c.enabled=r.flag();c.remaining=r.u32();c.spent=r.u32();c.observation=r.u32();c.serial=r.u32();
    c.renewable=r.flag();c.total_granted=r.u32();
    c.epoch=r.str(64);c.pending_id=r.str(80);c.pending_phrase=r.str(256);
    const auto nn=r.u32();require(nn<=8,"checkpoint unknown-needs count exceeded");
    for(unsigned i=0;i<nn;++i) {
        UnknownNeed n;n.phrase=r.str(256);n.state=r.str(16);n.seen=r.u32();n.last_seen=r.u32();n.first_seen=r.u32();
        c.needs.push_back(std::move(n));
    }
    auto& a=s.autobiography;
    a.serial=r.u32();a.dropped=r.u32();
    const auto ns=r.u32();require(ns<=32,"checkpoint learning summary count exceeded");
    for(unsigned i=0;i<ns;++i) {
        LearningSummary x;x.serial=r.u32();x.cost=r.u32();x.phrase=r.str(256);x.question_id=r.str(80);
        x.action=r.str(32);x.response=r.str(16);x.old_op=r.str(16);x.new_op=r.str(16);x.reason=r.str(512);
        a.summaries.push_back(std::move(x));
    }
    for(auto& f:a.functions) {
        f.attempts=r.u32();f.successes=r.u32();f.unresolved=r.u32();f.rejected=r.u32();f.last=r.str(16);
    }
    s.activity.enabled=r.flag();s.activity.operations=r.u32();
    const auto policy=r.u8();require(policy<=2,"checkpoint invalid memory policy code");
    s.memory_policy=static_cast<MemoryPolicy>(policy);s.memory_clock=r.u32();
    require(r.at==payload.size(),"checkpoint has trailing payload data");
    (void)validate_session(s); // verify stored pending metadata before expiring it
    detail::expire_curiosity_pending(s);
    s.activity.enabled=false; // a true process reopen always requires explicit new enable
    (void)validate_session(s);
    return s; // old question expired and activity paused; no action, replay or cost
}
std::filesystem::path target_path(const std::string& directory,const std::string& id) {
    require(valid_identity(id),"invalid checkpoint filename identity");
    const std::filesystem::path dir(directory);
    require(!std::filesystem::is_symlink(dir)&&std::filesystem::is_directory(dir),"checkpoint directory not trusted regular directory");
    return dir/(id+".fm23");
}
void safe_target(const std::string& path) {
    struct stat st{};
    if(::lstat(path.c_str(),&st)==0)require(S_ISREG(st.st_mode),"checkpoint target not regular file");
    else require(errno==ENOENT,"checkpoint target inaccessible");
}
void write_all(int fd,const Bytes& data) {
    std::size_t at=0;
    while(at<data.size()) {
        const auto n=::write(fd,data.data()+at,data.size()-at);
        if(n<0&&errno==EINTR)continue;
        require(n>0,"checkpoint write failed");at+=static_cast<std::size_t>(n);
    }
}
Bytes read_file(const std::string& path) {
    int fd=::open(path.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    require(fd>=0,"checkpoint open failed");
    try {
        struct stat st{};
        require(::fstat(fd,&st)==0&&S_ISREG(st.st_mode)&&st.st_size>=0&&
                static_cast<std::uintmax_t>(st.st_size)<=CHECKPOINT_LIMIT,"checkpoint file type/size invalid");
        Bytes data(static_cast<std::size_t>(st.st_size));
        std::size_t at=0;
        while(at<data.size()) {
            const auto n=::read(fd,data.data()+at,data.size()-at);
            if(n<0&&errno==EINTR)continue;
            require(n>0,"checkpoint truncated during read");at+=static_cast<std::size_t>(n);
        }
        unsigned char extra=0;ssize_t n;
        do{n=::read(fd,&extra,1);}while(n<0&&errno==EINTR);
        require(n==0,"checkpoint grew or failed during read");
        const int result=::close(fd);fd=-1;require(result==0,"checkpoint close failed");
        return data;
    }catch(...){if(fd>=0)(void)::close(fd);throw;}
}
}
void save_checkpoint(const std::string& directory,const IndividualSession& s) {
    const auto data=encode(s); // Validate and build complete output before any file operation.
    const auto target=target_path(directory,s.identity).string();
    safe_target(target);
    const auto pattern=target+".tmp.XXXXXX";
    std::vector<char> temp(pattern.begin(),pattern.end());temp.push_back('\0');
    int fd=::mkstemp(temp.data());
    require(fd>=0,"checkpoint temporary file creation failed");
    try {
        write_all(fd,data);
        require(::fsync(fd)==0,"checkpoint temporary sync failed");
        const auto rc=::close(fd);fd=-1;require(rc==0,"checkpoint temporary close failed");
        // Same-directory atomic replacement only after validated complete
        // data was written. No claim of multiwriter CAS or power-loss durability.
        require(::rename(temp.data(),target.c_str())==0,"checkpoint atomic rename failed");
    }catch(...){if(fd>=0)(void)::close(fd);(void)::unlink(temp.data());throw;}
}
IndividualSession load_checkpoint(const std::string& directory,const std::string& id) {
    const auto path=target_path(directory,id);
    return decode(read_file(path.string()),id);
}
}
