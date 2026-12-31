#include "individual.hpp"
#include <stdexcept>
#include <string_view>
#include <utility>

namespace fm17 {
namespace detail {
void trim_autobiography(IndividualSession&,std::size_t);
// Strict scalar UTF-8. Newline/tab are allowed only in explicitly
// multiline receipt/provenance text, not in a learned phrase or token.
bool valid_text(std::string_view text,std::size_t limit,bool multiline,bool empty_ok) noexcept {
    if(text.size()>limit||(!empty_ok&&text.empty()))return false;
    for(std::size_t i=0;i<text.size();) {
        const auto first=static_cast<unsigned char>(text[i++]);
        unsigned cp=first,n=0,min=0;
        if(first<0x80){}
        else if(first>=0xc2&&first<=0xdf){cp=first&31;n=1;min=0x80;}
        else if(first>=0xe0&&first<=0xef){cp=first&15;n=2;min=0x800;}
        else if(first>=0xf0&&first<=0xf4){cp=first&7;n=3;min=0x10000;}
        else return false;
        if(n>text.size()-i)return false;
        for(unsigned j=0;j<n;++j) {
            const auto c=static_cast<unsigned char>(text[i++]);
            if((c&0xc0)!=0x80)return false;
            cp=(cp<<6)|(c&63);
        }
        if(cp<min||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff))return false;
        if((cp<32&&!(multiline&&(cp==9||cp==10)))||(cp>=127&&cp<=159))return false;
    }
    return true;
}
bool valid_memory_policy(MemoryPolicy policy) noexcept {
    return policy==MemoryPolicy::K0||policy==MemoryPolicy::K1||policy==MemoryPolicy::K2;
}
bool valid_memory(const IndividualSession& s) noexcept {
    // At most 12 current bindings. No persistent victim log or hidden cache.
    constexpr auto management=sizeof(MemoryPolicy)+sizeof(unsigned)+MAX_BINDINGS*(sizeof(bool)+sizeof(unsigned));
    static_assert(management<=1024,"bounded memory management exceeds 1 KiB");
    if(!valid_memory_policy(s.memory_policy)||s.bindings.size()>MAX_BINDINGS)return false;
    for(std::size_t i=0;i<s.bindings.size();++i) {
        const auto order=s.bindings[i].last_used;
        if(order>s.memory_clock)return false;
        if(order)for(std::size_t j=0;j<i;++j)if(s.bindings[j].last_used==order)return false;
    }
    return true;
}
bool valid_goal_token(std::string_view text) noexcept {
    if(text.empty()||text.size()>64)return false;
    for(char c:text)
        if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||
              c=='_'||c=='-'||c=='.'))return false;
    return true;
}
bool valid_binding_phrase(std::string_view phrase) noexcept {
    if(!valid_text(phrase,256,false,false))return false;
    for(char c:phrase)if(c!=' ')return true;
    return false;
}
}
bool valid_identity(const std::string& id) {
    return id=="A"||id=="B"||id=="test";
}
IndividualSession create_individual(const std::string& id,bool renewable) {
    if(!valid_identity(id))throw std::runtime_error("invalid individual identity");
    IndividualSession out{};out.identity=id;out.curiosity.renewable=renewable;return out;
}
std::size_t IndividualSession::logical_bytes() const {
    // Logical payload, not allocator capacity, RSS, or transient copies.
    // Embedded Actor/Curiosity/Autobiography headers and fixed ActivityState
    // are already included in sizeof(*this); activity has no dynamic payload.
    std::size_t bytes=sizeof(*this)+belief.logical_bytes()-sizeof(nc15::Actor)
                     +curiosity.logical_bytes()-sizeof(CuriosityState)
                     +autobiography.logical_bytes()-sizeof(Autobiography);
    for(const auto* text:{&identity,&goal.scope,&goal.key,&last_reason})bytes+=text->size()+1;
    for(const auto& b:bindings)bytes+=sizeof(Binding)+b.phrase.size()+1;
    for(const auto& e:experiences)
        bytes+=sizeof(Experience)+e.operation.size()+1+e.outcome.size()+1+e.detail.size()+1;
    return bytes;
}
void remember(IndividualSession& individual,const std::string& operation,
              const std::string& outcome,const std::string& detail_text) {
    if(individual.pending||individual.sequence!=individual.experiences.size()||
       individual.experiences.size()>=MAX_EXPERIENCES||
       !detail::valid_text(operation,64,false,false)||
       !detail::valid_text(outcome,64,false,false)||
       !detail::valid_text(detail_text,2048,true,true))
        throw std::runtime_error("confirmed experience invalid or capacity exhausted");
    const auto additional=sizeof(Experience)+operation.size()+1+outcome.size()+1+detail_text.size()+1;
    auto candidate=individual;
    detail::trim_autobiography(candidate,additional);
    const auto current=candidate.logical_bytes();
    if(current>PRIVATE_LIMIT||additional>PRIVATE_LIMIT-current)
        throw std::runtime_error("confirmed experience exceeds private bound");
    Experience record{candidate.sequence+1,operation,outcome,detail_text};
    candidate.experiences.push_back(std::move(record));
    ++candidate.sequence;
    individual=std::move(candidate);
}
}
