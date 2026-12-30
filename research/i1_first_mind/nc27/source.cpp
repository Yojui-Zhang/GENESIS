#include "source.hpp"
#include <openssl/evp.h>
#include <openssl/sha.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <limits>
#include <memory>
#include <numeric>
#include <set>
#include <stdexcept>
#include <utility>

namespace nc27 {
namespace {
namespace fs=std::filesystem;
constexpr std::size_t image_count=30,cells=16;
constexpr std::uint64_t rgb_limit=256ull*1024*1024;
constexpr std::string_view prefix="../../../docs/studio/";
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
using Hash=std::array<unsigned char,SHA256_DIGEST_LENGTH>;
Hash hash_bytes(const unsigned char* bytes,std::size_t count) {
    Hash h{};require(SHA256(bytes,count,h.data())!=nullptr,"NC27 SHA256 failed");return h;
}
std::string hex(const Hash& h) {
    constexpr char digits[]="0123456789abcdef";std::string s;s.reserve(64);
    for(const auto b:h){s+=digits[b>>4];s+=digits[b&15];}return s;
}
bool hex64(std::string_view s) noexcept {
    if(s.size()!=64)return false;
    for(char c:s)if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;
    return true;
}
std::string source_id(std::size_t i){return std::string("I")+(i<10?"0":"")+std::to_string(i);}
std::uint64_t select(std::string_view seed,std::string_view id,std::string_view role) {
    std::string s(seed);s.push_back('\0');s+=id;s.push_back('\0');s+=role;
    const auto h=hash_bytes(reinterpret_cast<const unsigned char*>(s.data()),s.size());
    std::uint64_t n=0;for(unsigned i=0;i<8;++i)n=(n<<8)|h[i];return n;
}
std::string file_sha(const fs::path& path) {
    require(fs::is_regular_file(fs::symlink_status(path)),"NC27 original must be regular pinned PNG");
    std::ifstream in(path,std::ios::binary);require(bool(in),"NC27 original read failed");
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> md(EVP_MD_CTX_new(),EVP_MD_CTX_free);
    require(bool(md)&&EVP_DigestInit_ex(md.get(),EVP_sha256(),nullptr)==1,"NC27 source digest init failed");
    std::array<char,65536> chunk{};
    while(in){
        in.read(chunk.data(),static_cast<std::streamsize>(chunk.size()));const auto n=in.gcount();
        if(n>0)require(EVP_DigestUpdate(md.get(),chunk.data(),static_cast<std::size_t>(n))==1,"NC27 source digest update failed");
    }
    require(in.eof()&&!in.bad(),"NC27 source digest read failed");
    Hash h{};unsigned n=0;require(EVP_DigestFinal_ex(md.get(),h.data(),&n)==1&&n==h.size(),"NC27 source digest finalize failed");
    return hex(h);
}
std::vector<std::string> columns(std::string_view line) {
    std::vector<std::string> fields;
    for(;;){
        const auto p=line.find('\t');fields.emplace_back(line.substr(0,p));
        if(p==line.npos)break;
        line.remove_prefix(p+1);
    }
    return fields;
}
unsigned decimal(std::string_view s) {
    require(!s.empty()&&s.size()<=10&&(s.size()==1||s.front()!='0'),"NC27 noncanonical dimensions");
    std::uint64_t n=0;
    for(char c:s){require(c>='0'&&c<='9',"NC27 invalid dimension");n=n*10+static_cast<unsigned>(c-'0');}
    require(n>0&&n<=std::numeric_limits<unsigned>::max(),"NC27 source dimension overflow");
    return static_cast<unsigned>(n);
}
std::vector<Catalog> catalog_rows(const std::string& path) {
    const fs::path p(path);
    require(fs::is_regular_file(fs::symlink_status(p))&&fs::file_size(p)<=128*1024,"NC27 bounded fixed catalog required");
    std::ifstream in(p,std::ios::binary);std::string line;
    require(bool(std::getline(in,line))&&line=="id\tpath\tsha\twidth\theight\tfamily","NC27 catalog header mismatch");
    std::vector<Catalog> out;std::set<std::string> paths,families;std::uint64_t bytes=0;
    while(std::getline(in,line)){
        require(line.size()<=4096&&out.size()<image_count,"NC27 catalog row bound");
        const auto r=columns(line);
        require(r.size()==6&&r[0]==source_id(out.size()+1)&&hex64(r[2])&&!r[5].empty(),"NC27 catalog row invalid");
        const auto fixed=std::string_view(r[1]);
        require(fixed.size()>prefix.size()&&fixed.substr(0,prefix.size())==prefix&&
                fixed.substr(prefix.size()).find("..")==std::string_view::npos&&
                fs::path(r[1]).extension()==".png"&&paths.insert(r[1]).second,"NC27 catalog path outside fixed Studio PNG set");
        const unsigned w=decimal(r[3]),h=decimal(r[4]);
        const auto area=static_cast<std::uint64_t>(w)*h;
        require(area<=rgb_limit/3,"NC27 declared image exceeds evaluator reserve");
        bytes+=area*3;require(bytes<=rgb_limit,"NC27 decoded catalog exceeds evaluator reserve");
        out.push_back({r[0],r[1],r[2],r[5],w,h});families.insert(r[5]);
    }
    require(in.eof()&&!in.bad()&&out.size()==image_count&&families.size()==8,"NC27 exact 30-image/eight-family catalog required");
    return out;
}
unsigned raw_l1(const Patch& a,const Patch& b) noexcept {
    unsigned sum=0;
    for(std::size_t i=0;i<a.size();++i){const unsigned x=a[i],y=b[i];sum+=x>y?x-y:y-x;}
    return sum;
}
std::vector<std::size_t> family_indices(const std::vector<Source>& sources,std::string_view held_family,bool training){
    require(sources.size()==image_count&&!held_family.empty(),"NC27 invalid fold source/family");
    std::vector<std::size_t> out;std::size_t matches=0;
    for(std::size_t i=0;i<sources.size();++i){
        const bool in_family=std::string_view(sources[i].catalog.family)==held_family;
        if(in_family)++matches;
        if(training?!in_family:in_family)out.push_back(i);
    }
    require(matches>0&&matches<sources.size()&&!out.empty(),"NC27 unknown or empty leave-family-out fold");
    return out;
}
}
std::string patch_sha(const Patch& p){return hex(hash_bytes(p.data(),p.size()));}
std::string sha_text(std::string_view s){return hex(hash_bytes(reinterpret_cast<const unsigned char*>(s.data()),s.size()));}
std::vector<Source> read_sources(const std::string& path){
    // Exact unchanged NC26 source catalog belongs to the source freeze.
    // Verify compressed source bytes before exactly one native decode per image.
    const auto rows=catalog_rows(path);std::vector<Source> sources;sources.reserve(rows.size());
    for(const auto& c:rows){
        require(file_sha(c.path)==c.sha,"NC27 pinned source SHA mismatch");
        auto image=nc26::Image::load(c.path);
        require(image.width()==c.width&&image.height()==c.height,"NC27 actual source dimensions mismatch");
        Source s{c,std::move(image),{}};
        for(std::size_t i=0;i<cells;++i)s.samples[i]=s.image.patch(grid_pos(static_cast<int>(i)));
        sources.push_back(std::move(s));
    }
    return sources;
}
std::vector<Task> make_tasks(const std::vector<Source>& sources,const std::string& seed){
    require(sources.size()==image_count&&hex64(seed),"NC27 exact source set and independent 64-hex seed required");
    std::vector<Task> out;out.reserve(image_count*(cells+1));
    for(std::size_t i=0;i<sources.size();++i){
        const auto& s=sources[i];const auto& id=s.catalog.id;
        require(id==source_id(i+1),"NC27 unexpected source order");
        for(int j=0;j<=static_cast<int>(cells);++j){
            const bool cross=j==static_cast<int>(cells);
            Task t{};t.search=i;t.target_source=i;t.role=cross?"cross":"present";
            t.id=id+"-"+t.role;
            if(cross){
                auto selected=static_cast<std::size_t>(select(seed,id,"cross_source")%(image_count-1));
                if(selected>=i)++selected;
                t.target_source=selected;t.target_cell=static_cast<int>(select(seed,id,"cross_cell")%cells);
                t.start=grid_pos(static_cast<int>(select(seed,id,"start-cross")%cells));
            }else{
                const auto cell=std::to_string(j);
                t.id+="-"+cell;t.target_cell=j;
                t.start=grid_pos(static_cast<int>(select(seed,id,"start-present-"+cell)%cells));
            }
            const auto& target=sources[t.target_source].samples[static_cast<std::size_t>(t.target_cell)];
            for(std::size_t k=0;k<cells;++k){
                const auto& current=s.samples[k];t.l1[k]=raw_l1(current,target);
                const bool exact=current==target;
                require(exact==(t.l1[k]==0),"NC27 exact raw equality/distance mismatch");
                if(exact)++t.exact_count;
            }
            if(cross)t.presence=t.exact_count?"AMBIGUOUS":"ABSENT";
            else{require(t.exact_count>0,"NC27 present actual sample missing");t.presence="PRESENT";}
            out.push_back(std::move(t));
        }
    }
    require(out.size()==510,"NC27 fixed task denominator mismatch");return out;
}
std::vector<std::size_t> training_indices(const std::vector<Source>& sources,std::string_view held_family){return family_indices(sources,held_family,true);}
std::vector<std::size_t> testing_indices(const std::vector<Source>& sources,std::string_view held_family){return family_indices(sources,held_family,false);}
std::array<int,16> shuffled_positions(const std::string& seed,std::string_view id){
    require(hex64(seed)&&id.size()==3&&id[0]=='I'&&id[1]>='0'&&id[1]<='9'&&id[2]>='0'&&id[2]<='9',"NC27 invalid fixed shuffle seed/source");
    const unsigned n=static_cast<unsigned>(id[1]-'0')*10+static_cast<unsigned>(id[2]-'0');
    require(n>=1&&n<=image_count,"NC27 invalid fixed shuffle source ID");
    std::array<int,16> result{};std::iota(result.begin(),result.end(),0);
    for(int i=15;i>=1;--i){
        const auto j=static_cast<std::size_t>(select(seed,id,"shuffle-"+std::to_string(i))%static_cast<unsigned>(i+1));
        std::swap(result[static_cast<std::size_t>(i)],result[j]);
    }
    // Driver copies original feature[k] to shuffled feature[result[k]].
    // This explicit direction is the protocol; no inverse convention.
    return result;
}
} // namespace nc27
