#include "compose.hpp"
#include <stdexcept>

namespace compose_01 {
namespace {
using O=fm17::Op;
constexpr bool passive(O op) noexcept{return op==O::STATUS||op==O::RECALL||op==O::EXPLAIN;}
constexpr bool valid(Pair p) noexcept{return p.first<3&&p.second<3;}
constexpr std::size_t index(Pair p) noexcept{return static_cast<std::size_t>(p.first)*3+p.second;}
using Mapping=std::array<O,3>;
// All 3! bijections in native enum order; each has two sequence rules.
// Hypothesis ID 2*m is forward, 2*m+1 reverse. This is the fixed prior,
// not a selected mapping, selected direction or external label.
constexpr std::array<Mapping,6> maps{{
    {{O::STATUS,O::RECALL,O::EXPLAIN}},
    {{O::STATUS,O::EXPLAIN,O::RECALL}},
    {{O::RECALL,O::STATUS,O::EXPLAIN}},
    {{O::RECALL,O::EXPLAIN,O::STATUS}},
    {{O::EXPLAIN,O::STATUS,O::RECALL}},
    {{O::EXPLAIN,O::RECALL,O::STATUS}}
}};
constexpr OpSeq evaluate(unsigned h,Pair pair) noexcept{
    const auto& m=maps[h/2];
    return (h&1u)?OpSeq{{m[pair.second],m[pair.first]}}:OpSeq{{m[pair.first],m[pair.second]}};
}
constexpr std::uint16_t bit(unsigned h) noexcept{return static_cast<std::uint16_t>(1u<<h);}
bool legal_token(std::string_view name) noexcept{
    if(name.empty()||name.size()>Learner::token_limit)return false;
    for(unsigned char c:name)if(c<0x21||c>0x7e)return false;
    return true;
}
}
const char* status_name(Status s) noexcept{
    switch(s){case Status::KNOWN:return "KNOWN";case Status::UNKNOWN:return "UNKNOWN";case Status::CONTRADICTION:return "CONTRADICTION";case Status::REJECTED:return "REJECTED";}
    return "REJECTED";
}
Learner::Learner(const std::array<std::string_view,3>& names){
    for(std::size_t i=0;i<names.size();++i){
        if(!legal_token(names[i]))throw std::invalid_argument("COMPOSE-01 invalid bounded opaque token");
        for(std::size_t j=0;j<i;++j)if(names[i]==names[j])throw std::invalid_argument("COMPOSE-01 duplicate opaque token");
        names_[i].size=static_cast<std::uint8_t>(names[i].size());
        for(std::size_t j=0;j<names[i].size();++j)names_[i].bytes[j]=names[i][j];
    }
}
std::string_view Learner::token_name(std::uint8_t id) const noexcept{
    if(id>=names_.size())return {};
    return {names_[id].bytes.data(),names_[id].size};
}
std::optional<std::uint8_t> Learner::token_id(std::string_view name) const noexcept{
    if(!legal_token(name))return std::nullopt;
    for(std::uint8_t i=0;i<names_.size();++i)if(name==token_name(i))return i;
    return std::nullopt;
}
unsigned Learner::candidate_count() const noexcept{
    unsigned n=0;for(unsigned i=0;i<12;++i)if(mask_&bit(i))++n;return n;
}
bool Learner::add_demo(Pair pair,const OpSeq& actual,bool complete) noexcept{
    if(!complete||!valid(pair)||!passive(actual[0])||!passive(actual[1])||demos_>=demo_limit)return false;
    // A complete impossible observation constrains the family to zero;
    // it is evidence, not a rejected input or an arbitrary reset.
    std::uint16_t remaining=0;
    for(unsigned i=0;i<12;++i)if((mask_&bit(i))&&evaluate(i,pair)==actual)remaining|=bit(i);
    auto& entry=exact_[index(pair)];
    if(entry.status==Status::UNKNOWN){entry.status=Status::KNOWN;entry.sequence=actual;}
    else if(entry.status==Status::KNOWN&&entry.sequence!=actual){entry.status=Status::CONTRADICTION;entry.sequence={};}
    // B0 retains only the exact complete tuple, irreconcilable evidence
    // for that tuple stays contradictory; it never uses B3 candidates.
    mask_=remaining;++demos_;return true;
}
Prediction Learner::prediction(Pair pair) const noexcept{
    const auto count=candidate_count();
    if(!valid(pair))return {Status::REJECTED,std::nullopt,count};
    if(!count)return {Status::CONTRADICTION,std::nullopt,0};
    std::optional<OpSeq> common;
    for(unsigned i=0;i<12;++i)if(mask_&bit(i)){
        const auto seq=evaluate(i,pair);
        if(!common)common=seq;
        else if(*common!=seq)return {Status::UNKNOWN,std::nullopt,count};
    }
    // Ambiguous global hypothesis is not necessarily ambiguous for this
    // particular expression (e.g. reverse pair after one complete demo).
    // Never select a specific map or direction on an unresolved output.
    return {Status::KNOWN,common,count};
}
Prediction Learner::exact(Pair pair) const noexcept{
    if(!valid(pair))return {Status::REJECTED,std::nullopt,0};
    const auto& entry=exact_[index(pair)];
    return {entry.status,entry.status==Status::KNOWN?std::optional<OpSeq>{entry.sequence}:std::nullopt,0};
}
} // namespace compose_01
