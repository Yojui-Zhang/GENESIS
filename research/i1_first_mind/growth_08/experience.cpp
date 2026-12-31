#include "experience.hpp"
#include <stdexcept>

namespace gnle6 {
namespace {
unsigned column(Outcome y){
    switch(y){
    case Outcome::Fast: return 0;
    case Outcome::Slow: return 1;
    case Outcome::Censored: return 2;
    }
    throw std::invalid_argument("unknown GNLE06 outcome");
}
}

unsigned Experience::bin(const Opportunity& o){
    if(o.reachable<0 || o.reachable>25 || (o.same_next&&!o.forward) ||
       (o.forward&&o.operation))
        throw std::invalid_argument("inconsistent GNLE06 opportunity");
    if(o.same_next) return 0;       // ordinary next step already offers evidence
    if(o.operation) return 1;       // ordinary Pick or Drop
    return o.reachable<=1 ? 2u : 3u; // at most one vs several matching visible sites
}

unsigned Experience::count(unsigned b,Outcome y) const{
    if(b>=Bins) throw std::out_of_range("unknown GNLE06 condition bin");
    return counts_[b][column(y)];
}

void Experience::observe(const Opportunity& o,Outcome y){
    const unsigned b=bin(o), k=column(y);
    unsigned n=0;
    for(const auto& row:counts_) for(auto v:row) n+=v;
    if(n>=MaxTrain) throw std::length_error("GNLE06 owner training ceiling");
    ++counts_[b][k];  // validated before mutation; every count at most twelve
}

double Experience::predict(const Opportunity& o) const{
    const auto& row=counts_[bin(o)];
    return (double(row[0])+1.0)/(double(row[0])+double(row[1])+2.0);
}

std::uint64_t Experience::fingerprint() const noexcept{
    // Unique encoding here, not a cryptographic integrity claim: at most
    // twelve appearances per owner, hence each count fits exactly one nibble.
    std::uint64_t bits=0;
    for(const auto& row:counts_) for(auto v:row) bits=(bits<<4)|v;
    return bits;
}
} // namespace gnle6
