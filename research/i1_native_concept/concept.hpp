#pragma once
#include "concept_types.hpp"
#include <cassert>
#include <string_view>

namespace genesis_nc {

namespace concept_detail {

// The bounded enum domains of the *existing* event fields. No identity,
// age, ordering, teacher label or word content appears in this universe.
constexpr std::array<std::uint8_t,11> field_max{{6,4,3,6,3,2,6,4,8,1,1}};
constexpr std::size_t candidate_count = 106;
static_assert(candidate_count <= hypothesis_limit, "finite unary candidate bound");

inline bool token_scalar(std::uint32_t cp) noexcept {
    // Controls, Unicode whitespace and invisible formatting separators.
    if (cp <= 0x20 || (cp >= 0x7f && cp <= 0xa0) || cp == 0xad || cp == 0x1680 ||
        (cp >= 0x2000 && cp <= 0x200f) || (cp >= 0x2028 && cp <= 0x202f) ||
        cp == 0x205f || (cp >= 0x2060 && cp <= 0x206f) || cp == 0x3000 ||
        cp == 0xfeff) return false;
    // Strict Unicode scalar values and no designated noncharacters.
    return cp <= 0x10ffff && !(cp >= 0xd800 && cp <= 0xdfff) &&
           !(cp >= 0xfdd0 && cp <= 0xfdef) && (cp & 0xffffu) < 0xfffeu;
}

// Exact validated bytes, not a dictionary, NFC converter, or case fold.
inline bool valid_token(std::string_view s) noexcept {
    if (s.empty() || s.size() > word_limit) return false;
    for (std::size_t i=0;i<s.size();) {
        const auto first = static_cast<unsigned char>(s[i++]);
        std::uint32_t cp{}, minimum{};
        unsigned continuation{};
        if (first < 0x80) cp = first;
        else if (first >= 0xc2 && first <= 0xdf) {
            cp=first&0x1f; continuation=1; minimum=0x80;
        } else if (first >= 0xe0 && first <= 0xef) {
            cp=first&0x0f; continuation=2; minimum=0x800;
        } else if (first >= 0xf0 && first <= 0xf4) {
            cp=first&0x07; continuation=3; minimum=0x10000;
        } else return false;
        if (continuation > s.size()-i) return false;
        for (unsigned j=0;j<continuation;++j) {
            const auto byte=static_cast<unsigned char>(s[i++]);
            if ((byte&0xc0)!=0x80) return false;
            cp=(cp<<6)|(byte&0x3f);
        }
        if (cp<minimum || !token_scalar(cp)) return false;
    }
    return true;
}

// This pointer is a local view of the currently retained own event only.
// It is never kept by the concept book or read after the immediate call.
template<class M>
inline const OwnEvent* retained(const M& memory,Tick source_tick) noexcept {
    for (std::size_t i=0;i<memory.size();++i)
        if (memory.at(i).source_tick==source_tick) return &memory.at(i);
    return nullptr;
}
} // namespace concept_detail

inline Truth evaluate(Predicate p,const OwnEvent& e) noexcept {
    const auto field=static_cast<std::size_t>(p.feature);
    if (field>=concept_detail::field_max.size() || p.value>concept_detail::field_max[field])
        return Truth::unknown;
    std::uint8_t actual{};
    switch(p.feature) {
    case Feature::actual_action: actual=static_cast<std::uint8_t>(e.actual); break;
    case Feature::confirmed_direction:
        if (!e.confirmed_direction) return Truth::unknown;
        actual=static_cast<std::uint8_t>(*e.confirmed_direction); break;
    case Feature::outcome: actual=static_cast<std::uint8_t>(e.outcome); break;
    case Feature::grant: actual=static_cast<std::uint8_t>(e.grant); break;
    case Feature::maintenance: actual=static_cast<std::uint8_t>(e.maintenance); break;
    case Feature::continuation: actual=static_cast<std::uint8_t>(e.continuation); break;
    case Feature::intent_action: actual=static_cast<std::uint8_t>(e.intent.action); break;
    case Feature::intent_direction: actual=static_cast<std::uint8_t>(e.intent.direction); break;
    case Feature::intent_reason: actual=static_cast<std::uint8_t>(e.intent.reason); break;
    case Feature::direction_known: actual=static_cast<std::uint8_t>(e.confirmed_direction.has_value()); break;
    case Feature::reason_known: actual=static_cast<std::uint8_t>(e.confirmed_reason.has_value()); break;
    default: return Truth::unknown;
    }
    if (actual>concept_detail::field_max[field]) return Truth::unknown;
    const bool equal=actual==p.value;
    return equal!=p.negate ? Truth::yes : Truth::no;
}

struct ConceptEntry {
    std::array<char,word_limit> word{};
    std::size_t word_size{};
    std::array<Mark,mark_limit> marks{};
    std::size_t mark_count{};
    std::string_view token() const noexcept { return {word.data(),word_size}; }
};

class ConceptBook {
    const OwnerId owner_;
    std::array<ConceptEntry,concept_limit> entries_{};
    std::size_t entry_count_{};
    std::uint32_t next_id_{1};

public:
    explicit ConceptBook(OwnerId owner) noexcept : owner_(owner) {}
    OwnerId owner() const noexcept { return owner_; }
    std::size_t size() const noexcept { return entry_count_; }

    const ConceptEntry* find(std::string_view token) const noexcept {
        for (std::size_t i=0;i<entry_count_;++i)
            if (entries_[i].token()==token) return &entries_[i];
        return nullptr;
    }
    const ConceptEntry& at(std::size_t i) const noexcept {
        assert(i<entry_count_);
        return entries_[i];
    }

    // Stable local teaching ID; reject without mutation if no retained target.
    // Original and effective label are separated even before a correction.
    template<class M>
    std::optional<std::uint32_t> teach(const M& memory,std::string_view token,
                                       Tick source_tick,bool label) noexcept {
        if (!owner_ || owner_!=memory.owner() || memory.closed() ||
            !concept_detail::valid_token(token) || !concept_detail::retained(memory,source_tick))
            return std::nullopt;
        ConceptEntry* entry=nullptr;
        for (std::size_t i=0;i<entry_count_;++i)
            if (entries_[i].token()==token) { entry=&entries_[i]; break; }
        if (entry) {
            if (entry->mark_count==mark_limit) return std::nullopt;
            for (std::size_t i=0;i<entry->mark_count;++i)
                if (entry->marks[i].source_tick==source_tick) return std::nullopt;
        } else {
            if (entry_count_==concept_limit) return std::nullopt;
            entry=&entries_[entry_count_++];
            entry->word_size=token.size();
            for (std::size_t i=0;i<token.size();++i) entry->word[i]=token[i];
        }
        const auto id=next_id_++;
        entry->marks[entry->mark_count++]={id,source_tick,label,label,false};
        return id;
    }

    template<class M>
    ConceptView view(const M& memory,std::string_view token) const noexcept {
        ConceptView result{};
        if (!owner_ || owner_!=memory.owner()) return result;
        const auto* entry=find(token);
        if (!entry) return result; // undefined concept is UNKNOWN, not contradiction
        std::array<const OwnEvent*,mark_limit> current{};
        for (std::size_t i=0;i<entry->mark_count;++i) {
            current[i]=concept_detail::retained(memory,entry->marks[i].source_tick);
            if (current[i]) ++result.effective_marks;
        }

        // Enumerate each equality and its negation exactly once. For the
        // Boolean knownness features, false equality is already the negation
        // of true equality, so keep only the true atom and its negation.
        for (std::size_t f=0;f<concept_detail::field_max.size();++f) {
            const auto feature=static_cast<Feature>(f);
            const unsigned first=feature==Feature::direction_known || feature==Feature::reason_known ? 1u : 0u;
            for (unsigned v=first;v<=concept_detail::field_max[f];++v) {
                for (unsigned neg=0;neg<2;++neg) {
                    const Predicate p{feature,static_cast<std::uint8_t>(v),neg!=0};
                    bool compatible=true;
                    for (std::size_t i=0;i<entry->mark_count;++i) {
                        if (!current[i]) continue; // evicted teachers cannot be read from an archive
                        const auto truth=evaluate(p,*current[i]);
                        if (truth!=Truth::unknown && ((truth==Truth::yes)!=entry->marks[i].label)) {
                            compatible=false; break;
                        }
                    }
                    if (compatible) result.candidates[result.count++]=p;
                }
            }
        }
        if (result.effective_marks!=0 && result.count==0) result.status=ConceptStatus::contradiction;
        return result;
    }

    template<class M>
    ConceptStatus ask(const M& memory,std::string_view token,Tick source_tick) const noexcept {
        if (!owner_ || owner_!=memory.owner()) return ConceptStatus::unknown;
        const auto* event=concept_detail::retained(memory,source_tick);
        if (!event) return ConceptStatus::unknown;
        const auto candidates=view(memory,token);
        if (!candidates.effective_marks) return ConceptStatus::unknown;
        if (!candidates.count) return ConceptStatus::contradiction;
        bool yes=true,no=true;
        for (std::size_t i=0;i<candidates.count;++i) {
            const auto truth=evaluate(candidates.candidates[i],*event);
            yes=yes && truth==Truth::yes;
            no=no && truth==Truth::no;
        }
        return yes ? ConceptStatus::supported : no ? ConceptStatus::denied : ConceptStatus::unknown;
    }

    // Explicit correction lives in NC07-02. No other mutable entry exposure.
    template<class M>
    bool correct(const M&,std::uint32_t id,bool new_label) noexcept;
};

} // namespace genesis_nc
