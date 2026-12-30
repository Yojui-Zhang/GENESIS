#include "evidence.hpp"
#include <openssl/sha.h>
#include <array>
#include <filesystem>
#include <fstream>
#include <utility>
#include <stdexcept>
#include <string_view>

namespace nc15 {
namespace {
struct Pin {
    const char* id;
    const char* path;
    const char* revision;
    const char* digest;
    std::size_t bytes;
};
// Identity and integrity metadata only. No expected claim values or
// revision sequence is supplied to the actor or selected by this table.
constexpr std::array<Pin,5> pins{{
    {"AL12","docs/ARCHITECTURE_LOCK.md","85942a6b5da4277f279688750b3c57ec00accc86","8171f9d001eba376de9dd29fc6919411c5c82721b1f78019912607fec92928f6",22949},
    {"AL13","docs/ARCHITECTURE_LOCK.md","5e5b5ce5a9ae1b7d5716578bbb256d53c4206320","7ae151fa90f28b9b64c30a5b3e84d34132075f08335fbad8321bc6ad06b675c3",29862},
    {"AL13C","docs/ARCHITECTURE_LOCK.md","a1583544cc963d719d1c5c9cf467efc3ef05c8b7","5eca76393d887cd99313cf0193c4f0d3be80c0155b1e2cac8350d96c3cc73b2f",38183},
    {"AL14","docs/ARCHITECTURE_LOCK.md","84bdae1c01d192e359b5934386b651e1001d9bbe","b71b2e4f6da7758fb931d7586154b64c57c6afa39dab4a0be3add00621c5259d",40129},
    {"PLAN14","PROJECT_PLAN.md","84bdae1c01d192e359b5934386b651e1001d9bbe","28331df7f7c6a3ab370068d51eb5a0afdf31f76077df4f99953ab2a6349c6ecb",8311}
}};
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
bool starts(std::string_view s,std::string_view prefix) {
    return s.size()>=prefix.size()&&s.substr(0,prefix.size())==prefix;
}
bool has(std::string_view s,std::string_view part) {
    return s.find(part)!=std::string_view::npos;
}
std::string hex_sha256(const std::string& bytes) {
    unsigned char digest[SHA256_DIGEST_LENGTH]{};
    require(SHA256(reinterpret_cast<const unsigned char*>(bytes.data()),bytes.size(),digest)!=nullptr,
            "source SHA256 failure");
    constexpr char hex[]="0123456789abcdef";
    std::string out;out.reserve(2*SHA256_DIGEST_LENGTH);
    for(unsigned char b:digest){out+=hex[b>>4];out+=hex[b&15];}
    return out;
}
std::vector<std::string> physical_lines(const std::string& raw) {
    std::vector<std::string> lines;
    for(std::size_t begin=0;begin<raw.size();) {
        const auto end=raw.find('\n',begin);
        lines.push_back(raw.substr(begin,end==std::string::npos?end:end-begin));
        if(end==std::string::npos)break;
        begin=end+1;
    }
    return lines;
}
bool decimal(char c){return c>='0'&&c<='9';}
std::string_view version_token(std::string_view s) {
    require(starts(s,"AL-"),"source version grammar");
    std::size_t i=3,begin=i;
    while(i<s.size()&&decimal(s[i]))++i;
    require(i>begin&&i<s.size()&&s[i]=='.',"source version grammar");
    begin=++i;
    while(i<s.size()&&decimal(s[i]))++i;
    require(i>begin,"source version grammar");
    return s.substr(0,i);
}
std::string mainline_value(std::string_view line) {
    constexpr std::string_view joint="**研發主線為";
    constexpr std::string_view option="**唯一主線為方案 ";
    if (starts(line,joint)) {
        const auto end=line.find("。**",joint.size());
        require(end!=std::string_view::npos,"joint mainline clause delimiter");
        const auto value=line.substr(joint.size(),end-joint.size());
        // Fixed source-specific normalization of the joint clause's
        // actual text, not a bundle/version-to-answer lookup.
        require(value=="世界核心與 G2 共同演進","unsupported joint mainline clause");
        return "WORLD_CORE_G2";
    }
    require(starts(line,option),"unsupported unique mainline clause");
    auto value=line.substr(option.size());
    require(value.size()>1&&value[0]>='A'&&value[0]<='Z'&&starts(value.substr(1),"，"),
            "option mainline token grammar");
    require(has(value,"。**"),"option mainline clause delimiter");
    return std::string(1,value[0]);
}
void architecture(Evidence& record,const std::vector<std::string>& lines) {
    require(lines.size()>=7&&lines[0]=="# GENESIS 統一世界模型架構鎖定規格","wrong architecture source");
    const std::string_view header=lines[2],authority=lines[4];
    const auto ver=version_token(header);
    require(starts(header.substr(ver.size())," ｜ "),"architecture version separator");
    require(has(header,"發起人條件核准")||has(header,"發起人核准"),"owner approval absent");
    require(starts(authority,"本文件是唯一現行架構、數學契約及研發路線。")&&
            has(authority,"改硬目標或本架構需發起人核准"),"architecture scope authority absent");
    constexpr std::string_view replacement="取代 ";
    const auto p=header.find(replacement);
    require(p!=std::string_view::npos&&header.find(replacement,p+replacement.size())==std::string_view::npos,
            "explicit replacement absent or ambiguous");
    const auto rest=header.substr(p+replacement.size());
    const auto prior=version_token(rest);
    require(rest.substr(prior.size()).empty()||starts(rest.substr(prior.size()),"，"),
            "unsupported predecessor delimiter");
    require(ver!=prior,"self supersession");
    record.effective_scope="architecture";
    record.claim_key="mainline";
    record.claim_value=mainline_value(lines[6]);
    record.version=std::string(ver);
    record.supersedes_version=std::string(prior);
    record.evidence_location="L7 (authority L3/L5)";
    record.authority_basis="L3: "+lines[2]+"\nL5: "+lines[4];
    record.original_line=lines[6];
}
void planning(Evidence& record,const std::vector<std::string>& lines) {
    require(lines.size()>=14&&lines[0]=="# GENESIS 研發計畫"&&lines[8]=="## 近期唯一排程",
            "wrong planning source");
    const std::string_view header=lines[2],authority=lines[4];
    require(header.size()>10&&header[4]=='-'&&header[7]=='-'&&starts(header.substr(10)," · "),
            "planning date grammar");
    for(std::size_t i=0;i<10;++i)
        if(i!=4&&i!=7)require(decimal(header[i]),"planning date grammar");
    require(has(authority,"定義契約及正式升級順序")&&has(authority,"[唯一架構 ")&&
            has(authority,"本頁依")&&has(authority,"管執行先後、收件和停損。"),
            "planning scope authority absent");
    constexpr std::string_view prefix="| I1 First Mind | ";
    const std::string_view row=lines[13];
    require(starts(row,prefix)&&row.back()=='|',"first mind plan row grammar");
    const auto sentence=row.find("。",prefix.size());
    require(sentence!=std::string_view::npos,"planning sequence sentence missing");
    const auto chain=row.substr(prefix.size(),sentence-prefix.size());
    constexpr std::string_view arrow=" → ";
    std::string sequence;
    std::size_t begin=0;
    for(unsigned i=0;i<3;++i) {
        const auto next=chain.find(arrow,begin);
        require((i<2&&next!=std::string_view::npos)||(i==2&&next==std::string_view::npos),
                "planning sequence not three segments");
        const auto term=chain.substr(begin,next==std::string_view::npos?next:next-begin);
        require(term.size()>2&&term[0]>='A'&&term[0]<='Z'&&term[1]==' ',"planning sequence token grammar");
        if(i)sequence+='>';
        sequence+=term[0];
        if(next!=std::string_view::npos)begin=next+arrow.size();
    }
    record.effective_scope="research_plan";
    record.claim_key="first_mind_sequence";
    record.claim_value=sequence;
    record.version=std::string(header.substr(0,10));
    record.evidence_location="L14 (scope L5/L9; date L3)";
    record.authority_basis="L5: "+lines[4];
    record.original_line=lines[13];
    // This planning clause does not declare architecture supersession.
}
}
Bundle acquire(const std::string& directory,const std::string& id,unsigned observed_order) {
    const Pin* pin=nullptr;
    for(const auto& p:pins)if(id==p.id){pin=&p;break;}
    require(pin&&observed_order>0,"unknown bundle or observation order");
    const auto root=std::filesystem::path(directory);
    const auto path=root/(id+".md");
    require(!std::filesystem::is_symlink(root)&&std::filesystem::is_directory(root)&&
            !std::filesystem::is_symlink(path)&&std::filesystem::is_regular_file(path),
            "bundle must be a regular local file in trusted directory");
    require(std::filesystem::file_size(path)==pin->bytes,"bundle byte length mismatch");
    std::ifstream in(path,std::ios::binary);
    require(static_cast<bool>(in),"bundle open failed");
    std::string bytes(pin->bytes,'\0');
    in.read(bytes.data(),static_cast<std::streamsize>(bytes.size()));
    require(static_cast<std::size_t>(in.gcount())==bytes.size()&&in.peek()==std::char_traits<char>::eof()&&!in.bad(),
            "bundle byte read mismatch");
    const auto digest=hex_sha256(bytes);
    require(digest==pin->digest,"bundle SHA256 mismatch");
    const auto lines=physical_lines(bytes);
    Evidence record{};
    record.source_reference=pin->path;
    record.source_revision=pin->revision;
    record.source_digest=digest;
    record.observed_order=observed_order;
    if(record.source_reference=="docs/ARCHITECTURE_LOCK.md")architecture(record,lines);
    else if(record.source_reference=="PROJECT_PLAN.md")planning(record,lines);
    else throw std::runtime_error("unsupported source scope");
    record.eligible=true;
    return Bundle{id,{std::move(record)}};
}
}
