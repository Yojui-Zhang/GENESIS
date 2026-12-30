#pragma once
#include "types.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace fl02 {

// All 32 possible stable binary assignments of the five opaque token IDs.
// Bit h is a compatible assignment; each bit of h is one token's attribute.
struct Memory { std::uint32_t hypotheses{}; };
static_assert(sizeof(Memory)==4);

class Learner {
    Memory m_{};

    static constexpr std::uint32_t bit(unsigned h) noexcept {
        return std::uint32_t{1}<<h;
    }
    static bool possible(std::uint32_t states,unsigned h) noexcept {
        return (states&bit(h))!=0;
    }
    template<std::size_t N>
    static bool valid(const std::array<Token,N>& input) noexcept {
        unsigned seen=0;
        for(Token t:input){
            if(t>=5 || (seen&(1u<<t))) return false;
            seen|=1u<<t;
        }
        return true;
    }
    template<std::size_t N>
    static std::array<Token,N> split(unsigned h,
                                      const std::array<Token,N>& input) noexcept {
        // Virtual evaluation of the public stable binary ordering semantics;
        // it does not call the actual source or observe its partition boundary.
        std::array<Token,N> out{};
        unsigned j=0;
        for(Token t:input) if(h&(1u<<t)) out[j++]=t;
        for(Token t:input) if(!(h&(1u<<t))) out[j++]=t;
        return out;
    }
    using Counts=std::array<Byte,5>;
    static int best(const Counts& counts) noexcept {
        int n=0;
        for(Byte c:counts) if(c>n)n=c;
        return n;
    }
    struct Group { Triplet after{}; Counts counts{}; };

public:
    Memory snapshot() const noexcept {return m_;}

    // One actual bound teaching receipt. Infer the four visible attributes
    // by 16 subset matches; the omitted token retains both possibilities.
    // The trusted caller verifies source binding/order/receipt authenticity.
    bool observe(const TeachingReceipt& r) noexcept {
        if(m_.hypotheses || r.cost!=4 || r.serial!=1 ||
           !valid(r.before) || !valid(r.after)) return false;
        unsigned seen=0;
        for(Token t:r.before) seen|=1u<<t;
        const unsigned omitted=31u&~seen;
        std::uint32_t next=0;
        for(unsigned h=0;h<32;++h){
            if(h&~seen) continue;
            if(split(h,r.before)==r.after) next|=bit(h)|bit(h|omitted);
        }
        if(!next) return false;
        m_.hypotheses=next;
        return true;
    }

    // Utilities are exact integer numerators with denominator four times the
    // number of compatible assignments (equal finite prior). Only a strictly
    // better optional paid query displaces SKIP. On a tie between improving
    // query options, the first menu entry is deterministic.
    Choice choose(const Menu& menu,const Triplet& task) const noexcept {
        constexpr Byte skip=255;
        Choice choice{false,skip,{0,0,0}};
        if(!m_.hypotheses || !valid(task) || !valid(menu[0]) || !valid(menu[1]))
            return choice;
        std::array<Token,32> first{};
        Counts task_counts{};
        unsigned n=0;
        for(unsigned h=0;h<32;++h) if(possible(m_.hypotheses,h)){
            first[h]=split(h,task)[0];
            ++task_counts[first[h]];
            ++n;
        }
        choice.weighted_quarter_values[0]=4*best(task_counts);
        for(Byte q=0;q<2;++q){
            // At most one group per hypothesis; the scratch is bounded and
            // not retained as private experience or an unchosen actual return.
            std::array<Group,32> groups{};
            unsigned group_count=0;
            for(unsigned h=0;h<32;++h) if(possible(m_.hypotheses,h)){
                const Triplet after=split(h,menu[q]);
                unsigned g=0;
                while(g<group_count && groups[g].after!=after) ++g;
                if(g==group_count){groups[g].after=after;++group_count;}
                ++groups[g].counts[first[h]];
            }
            int sum=0;
            for(unsigned g=0;g<group_count;++g)sum+=best(groups[g].counts);
            choice.weighted_quarter_values[q+1]=4*sum-static_cast<int>(n);
        }
        int max_value=choice.weighted_quarter_values[0];
        for(Byte q=0;q<2;++q){
            if(choice.weighted_quarter_values[q+1]>max_value){
                max_value=choice.weighted_quarter_values[q+1];
                choice.action=q;
            }
        }
        choice.known=true;
        return choice;
    }

    // Only the caller's genuinely selected, paid, bound probe receipt is
    // provided. An aliased outcome retains all compatible assignments; any
    // impossible or malformed outcome rejects atomically, without reset.
    bool observe(const ProbeReceipt& r) noexcept {
        if(!m_.hypotheses || r.selected>=2 || r.cost!=1 || r.serial!=2 ||
           !valid(r.before) || !valid(r.after)) return false;
        std::uint32_t next=0;
        for(unsigned h=0;h<32;++h) if(possible(m_.hypotheses,h))
            if(split(h,r.before)==r.after) next|=bit(h);
        if(!next) return false;
        m_.hypotheses=next;
        return true;
    }

    // The exact commitment uses the unanimous first token of the literal
    // task over remaining hypotheses. No guessing where it is ambiguous.
    Prediction predict(const Triplet& task) const noexcept {
        constexpr Token unknown=255;
        Prediction out{false,unknown};
        if(!m_.hypotheses || !valid(task))return out;
        Token first=unknown;
        bool agree=true;
        for(unsigned h=0;h<32;++h) if(possible(m_.hypotheses,h)){
            const Token candidate=split(h,task)[0];
            if(first==unknown) first=candidate;
            else if(first!=candidate) agree=false;
        }
        if(agree && first!=unknown)out={true,first};
        return out;
    }
};
static_assert(sizeof(Learner)==4);

} // namespace fl02
