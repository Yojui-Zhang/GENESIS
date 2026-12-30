#include "workspace.hpp"
#include <openssl/sha.h>
#include <algorithm>
#include <array>
#include <fstream>
#include <limits>
#include <stdexcept>
#include <type_traits>

namespace nc28 {
namespace {
namespace fs=std::filesystem;
constexpr std::size_t source_limit=64u*1024u*1024u;
constexpr char hex[]="0123456789abcdef";
void require(bool ok,const char* reason){if(!ok)throw std::runtime_error(reason);}
bool is_hex(std::string_view s,std::size_t n) noexcept {
    return s.size()==n&&std::all_of(s.begin(),s.end(),[](char c){return (c>='0'&&c<='9')||(c>='a'&&c<='f');});
}
std::string hash(const std::vector<std::uint8_t>& data) {
    std::array<unsigned char,SHA256_DIGEST_LENGTH> out{};
    const unsigned char empty=0;
    require(SHA256(data.empty()?&empty:data.data(),data.size(),out.data())!=nullptr,"source digest failed");
    std::string s;s.reserve(64);
    for(const auto c:out){s+=hex[c>>4];s+=hex[c&15];}
    return s;
}
std::vector<std::string> columns(const std::string& line) {
    std::vector<std::string> r;
    std::size_t start=0;
    for(;;){
        auto p=line.find('\t',start);
        r.emplace_back(line.substr(start,p==line.npos?p:p-start));
        if(p==line.npos)break;
        start=p+1;
    }
    return r;
}
std::size_t size_field(std::string_view s) {
    require(!s.empty()&&(s.size()==1||s.front()!='0'),"noncanonical source size");
    std::size_t n=0;
    for(const auto c:s) {
        require(c>='0'&&c<='9'&&n<=(source_limit-static_cast<unsigned>(c-'0'))/10,"source size invalid or over archival cap");
        n=n*10+static_cast<unsigned>(c-'0');
    }
    return n;
}
}
std::string id_hex(Id id) {
    std::string out(16,'0');
    for(std::size_t i=16;i>0;--i){out[i-1]=hex[id&15u];id>>=4;}
    return out;
}
Id parse_id(std::string_view s) {
    if(!is_hex(s,16))throw std::invalid_argument("noncanonical opaque object ID");
    Id n=0;
    for(const auto c:s)n=(n<<4)|static_cast<unsigned>(c<='9'?c-'0':c-'a'+10);
    return n;
}
const char* choice_name(Choice c) noexcept {
    switch(c) {
    case Choice::HIT:return "HIT";case Choice::KEEP:return "KEEP";
    case Choice::REPLACE:return "REPLACE";case Choice::BYPASS:return "BYPASS";
    }
    return "INVALID";
}
SourceStore::SourceStore(const fs::path& objects_tsv,const fs::path& source_dir):source_dir_(source_dir) {
    require(fs::is_regular_file(fs::symlink_status(objects_tsv))&&fs::file_size(objects_tsv)<=source_limit,
            "invalid object manifest");
    require(fs::is_directory(fs::symlink_status(source_dir_)),"invalid source data directory");
    std::ifstream in(objects_tsv,std::ios::binary);
    std::string line;
    require(bool(std::getline(in,line))&&(line=="object_id\tpath\tsize\tsha\tblob"||line=="id\tpath\tsize\tsha\tblob"),
            "object manifest header mismatch");
    while(std::getline(in,line)){
        const auto c=columns(line);
        require(c.size()==5&&!c[1].empty()&&is_hex(c[3],64)&&(is_hex(c[4],40)||is_hex(c[4],64)),"invalid object row");
        const auto n=size_field(c[2]);
        require(index_.emplace(parse_id(c[0]),Metadata{n,c[3]}).second,"duplicate object ID");
    }
    require(in.eof()&&!in.bad()&&!index_.empty(),"object manifest read or empty failure");
}
bool SourceStore::contains(Id id) const noexcept {return index_.find(id)!=index_.end();}
std::size_t SourceStore::size(Id id) const {return index_.at(id).bytes;}
const std::string& SourceStore::digest(Id id) const {return index_.at(id).sha;}
std::vector<std::uint8_t> SourceStore::read(Id id) const {
    const auto& m=index_.at(id);
    const auto p=source_dir_/(id_hex(id)+".bin");
    require(fs::is_regular_file(fs::symlink_status(p))&&fs::file_size(p)==m.bytes,"source payload missing or length mismatch");
    std::ifstream in(p,std::ios::binary);
    require(bool(in),"source payload open failed");
    std::vector<std::uint8_t> data(m.bytes);
    if(!data.empty()){
        in.read(reinterpret_cast<char*>(data.data()),static_cast<std::streamsize>(data.size()));
        require(in.gcount()==static_cast<std::streamsize>(data.size())&&!in.bad(),"source payload short read");
    }
    require(in.peek()==std::char_traits<char>::eof()&&in.eof()&&!in.bad(),"source payload length changed");
    require(hash(data)==m.sha,"source payload SHA256 mismatch");
    return data;
}
Workspace::Workspace(const SourceStore& source):source_(&source){resident_.reserve(slot_cap);}
std::size_t Workspace::count() const noexcept{return resident_.size();}
std::size_t Workspace::bytes() const noexcept {
    std::size_t n=0;for(const auto& e:resident_)n+=e.data.size();return n;
}
ActorView Workspace::observe() const {
    ActorView r;r.reserve(resident_.size());
    for(const auto& e:resident_)r.push_back({e.id,e.data.size()});
    std::sort(r.begin(),r.end(),[](const Slot& a,const Slot& b){return a.id<b.id;});return r;
}
std::vector<Id> Workspace::lru_order() const {
    std::vector<Id> r;r.reserve(resident_.size());for(const auto& e:resident_)r.push_back(e.id);return r;
}
std::vector<std::pair<Id,std::string>> Workspace::digests() const {
    std::vector<std::pair<Id,std::string>> r;r.reserve(resident_.size());
    for(const auto& e:resident_)r.emplace_back(e.id,hash(e.data));
    std::sort(r.begin(),r.end(),[](const auto& a,const auto& b){return a.first<b.first;});return r;
}
bool Workspace::same_state(const Workspace& other) const noexcept {
    if(resident_.size()!=other.resident_.size())return false;
    for(std::size_t i=0;i<resident_.size();++i)
        if(resident_[i].id!=other.resident_[i].id||resident_[i].data!=other.resident_[i].data)return false;
    return true;
}
ReadReceipt Workspace::read(Id id) {
    if(pending_)return {id,0,0,false,false,{},"pending miss must resolve before read"};
    if(!source_->contains(id))return {id,0,0,false,false,{},"unknown object ID"};
    try {
        const auto it=std::find_if(resident_.begin(),resident_.end(),[&](const auto& e){return e.id==id;});
        if(it!=resident_.end()){
            // No source file read whatsoever on a hit. Certify actual resident bytes.
            const auto digest=hash(it->data);
            require(it->data.size()==source_->size(id)&&digest==source_->digest(id),"resident content mismatch");
            ReadReceipt result{id,it->data.size(),0,true,true,digest,"verified resident hit"};
            std::rotate(it,it+1,resident_.end());return result;
        }
        auto data=source_->read(id);
        const auto n=data.size();
        ReadReceipt result{id,n,n,true,false,source_->digest(id),"verified fresh source bytes"};
        pending_.emplace(Entry{id,std::move(data)});return result;
    }catch(const std::exception& e){
        return {id,0,0,false,false,{},e.what()};
    }
}
ApplyReceipt Workspace::apply(const Decision& d) {
    const auto reject=[&](const char* why){return ApplyReceipt{false,d.choice,{},0,why};};
    if(!pending_)return reject("no pending miss");
    if(d.choice==Choice::BYPASS){
        if(!d.victims.empty())return reject("bypass cannot evict");
        ApplyReceipt r{true,d.choice,{},0,"verified pending bytes discarded"};
        pending_.reset();return r;
    }
    if(d.choice!=Choice::KEEP&&d.choice!=Choice::REPLACE)return reject("invalid pending choice");
    if((d.choice==Choice::KEEP&&!d.victims.empty())||
       (d.choice==Choice::REPLACE&&(d.victims.empty()||d.victims.size()>resident_.size())))
        return reject("invalid replacement victim count");
    if(pending_->data.empty()||pending_->data.size()>byte_cap)return reject("incoming source is not storable");
    std::size_t remove_bytes=0;
    for(std::size_t i=0;i<d.victims.size();++i){
        const auto id=d.victims[i];
        if(std::find(d.victims.begin(),d.victims.begin()+static_cast<std::ptrdiff_t>(i),id)!=d.victims.begin()+static_cast<std::ptrdiff_t>(i))
            return reject("duplicate victim");
        const auto it=std::find_if(resident_.begin(),resident_.end(),[&](const auto& e){return e.id==id;});
        if(it==resident_.end())return reject("victim absent");
        remove_bytes+=it->data.size();
    }
    const auto n=pending_->data.size();
    if(resident_.size()-d.victims.size()+1>slot_cap||bytes()-remove_bytes+n>byte_cap)
        return reject("retention capacity exceeded");
    // Allocate all output and vector metadata before any mutation. Entry moves
    // are noexcept and transfer actual owned buffers rather than cloning them.
    static_assert(std::is_nothrow_move_constructible<Entry>::value,"atomic transfer requires noexcept entry");
    ApplyReceipt r{true,d.choice,d.victims,n,"verified pending bytes installed"};
    std::vector<Entry> next;next.reserve(slot_cap);
    for(auto& e:resident_)if(std::find(d.victims.begin(),d.victims.end(),e.id)==d.victims.end())next.push_back(std::move(e));
    next.push_back(std::move(*pending_));
    resident_.swap(next);pending_.reset();
    return r;
}
}
