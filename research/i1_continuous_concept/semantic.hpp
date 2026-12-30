#pragma once
#include "../i1_native_concept/inquiry.hpp"
#include <array>
#include <cstdint>
#include <string_view>

namespace genesis_nc {
namespace semantic_detail {

// Same NC07 finite unary universe, field domains, Boolean-knownness
// omission and order. Do not add features or inspect a teaching target.
template<class F>
inline void each_predicate(F f) noexcept {
    std::size_t index=0;
    for (std::size_t field=0;field<concept_detail::field_max.size();++field) {
        const auto feature=static_cast<Feature>(field);
        const unsigned first=feature==Feature::direction_known ||
                             feature==Feature::reason_known ? 1u : 0u;
        for (unsigned v=first;v<=concept_detail::field_max[field];++v)
            for (unsigned neg=0;neg<2;++neg)
                f(index++,Predicate{feature,static_cast<std::uint8_t>(v),neg!=0});
    }
}

static_assert(concept_detail::candidate_count==106,"NC08 pins NC07 unary universe");
static_assert(concept_detail::candidate_count<=128,"compatible mask capacity");

// Both teacher answers are represented. A predicate unknown on the
// original own event belongs to BOTH compatible sets. No raw event,
// observation, position or pointer is retained here.
struct Constraint {
    std::array<std::uint64_t,2> yes{},no{};

    void set(std::size_t i,Truth truth) noexcept {
        const auto b=std::uint64_t{1}<<(i%64);
        if (truth!=Truth::no) yes[i/64]|=b;
        if (truth!=Truth::yes) no[i/64]|=b;
    }
    bool compatible(std::size_t i,bool label) const noexcept {
        const auto& words=label?yes:no;
        return (words[i/64] & (std::uint64_t{1}<<(i%64)))!=0;
    }
};

inline Constraint remember(const OwnEvent& e) noexcept {
    Constraint c{};
    each_predicate([&](std::size_t i,Predicate p) noexcept { c.set(i,evaluate(p,e)); });
    return c;
}

} // namespace semantic_detail

// Experimental M1: an exact reversible finite-hypothesis summary, not a
// reconstruction of an evicted event or a new general abstraction model.
// Ledger admission/corrections and original/current marker provenance
// remain NC07 ConceptBook. Masks are fixed per mark, charged even unused.
class SemanticBook {
    ConceptBook ledger_;
    std::array<std::array<semantic_detail::Constraint,mark_limit>,concept_limit> constraints_{};

    std::size_t index(std::string_view word) const noexcept {
        for (std::size_t i=0;i<ledger_.size();++i)
            if (ledger_.at(i).token()==word) return i;
        return ledger_.size();
    }

public:
    explicit SemanticBook(OwnerId owner) noexcept : ledger_(owner) {}
    OwnerId owner() const noexcept { return ledger_.owner(); }
    std::size_t size() const noexcept { return ledger_.size(); }
    const ConceptEntry* find(std::string_view word) const noexcept { return ledger_.find(word); }
    const ConceptEntry& at(std::size_t i) const noexcept { return ledger_.at(i); }

    template<class M>
    std::optional<std::uint32_t> teach(const M& memory,std::string_view word,
                                       Tick tick,bool label) noexcept {
        if (!owner() || memory.owner()!=owner() || memory.closed()) return std::nullopt;
        const auto* event=concept_detail::retained(memory,tick);
        if (!event) return std::nullopt;
        const auto i=index(word);
        const auto j=i<size()?at(i).mark_count:0;
        if (i>=concept_limit || j>=mark_limit) return std::nullopt;
        const auto constraint=semantic_detail::remember(*event);
        const auto id=ledger_.teach(memory,word,tick,label);
        if (id) constraints_[i][j]=constraint; // only after exact base admission
        return id;
    }

    template<class M>
    ConceptView view(const M& memory,std::string_view word) const noexcept {
        ConceptView result{};
        if (!owner() || memory.owner()!=owner()) return result;
        const auto i=index(word);
        if (i==size()) return result;
        const auto& entry=at(i);
        // Effective summaries survive eviction; their evidence is only the
        // original per-predicate compatibility, not any underlying field.
        result.effective_marks=entry.mark_count;
        semantic_detail::each_predicate([&](std::size_t bit,Predicate p) noexcept {
            for (std::size_t j=0;j<entry.mark_count;++j)
                if (!constraints_[i][j].compatible(bit,entry.marks[j].label)) return;
            result.candidates[result.count++]=p;
        });
        if (result.effective_marks && !result.count) result.status=ConceptStatus::contradiction;
        return result;
    }

    template<class M>
    ConceptStatus ask(const M& memory,std::string_view word,Tick tick) const noexcept {
        if (!owner() || memory.owner()!=owner()) return ConceptStatus::unknown;
        // A summary cannot answer a feature-level question about an event
        // that is no longer present. Only an actual retained event can be
        // classified against the summarized constraints.
        const auto* event=concept_detail::retained(memory,tick);
        if (!event) return ConceptStatus::unknown;
        const auto candidates=view(memory,word);
        if (!candidates.effective_marks) return ConceptStatus::unknown;
        if (!candidates.count) return ConceptStatus::contradiction;
        bool yes=true,no=true;
        for (std::size_t i=0;i<candidates.count;++i) {
            const auto truth=evaluate(candidates.candidates[i],*event);
            yes=yes && truth==Truth::yes;
            no=no && truth==Truth::no;
        }
        return yes?ConceptStatus::supported:no?ConceptStatus::denied:ConceptStatus::unknown;
    }

    template<class M>
    bool correct(const M& memory,std::uint32_t id,bool new_label) noexcept {
        // The base accepts only a live same-owner, still-retained mark
        // with changed label and no previous correction. Never bypass it
        // to correct a forgotten event. Both old and alternative masks
        // remain immutable; changing the effective ledger label selects
        // the appropriate original compatibility set on the next view.
        return ledger_.correct(memory,id,new_label);
    }
};

} // namespace genesis_nc
