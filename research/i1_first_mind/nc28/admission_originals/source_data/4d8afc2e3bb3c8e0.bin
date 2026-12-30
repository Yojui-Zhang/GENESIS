#pragma once
#include "../i1_standing_choice/standing.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>

namespace genesis_nc {

enum class ImpactStatus : std::uint8_t { stable,changed,unresolved,conflict,unavailable };

struct RevisionImpact {
    ImpactStatus status{ImpactStatus::unavailable};
    OwnerId owner{};
    Tick tick{};
    std::uint32_t mark_id{};
    Tick source_tick{};
    ConceptStatus old_status{ConceptStatus::unknown},new_status{ConceptStatus::unknown};
    FunctionalAction old_action{FunctionalAction::abstain},new_action{FunctionalAction::abstain};
    std::size_t old_candidates{},new_candidates{},effective_marks{},evaluations{};
    std::optional<bool> original_label{},current_label{};
};

namespace revision_detail {
static_assert(concept_detail::candidate_count==106,"NC12 pins exact NC07 unary hypotheses");
struct Branch {
    std::size_t count{};
    bool all_yes{true},all_no{true};
    void add(Truth t) noexcept {
        ++count;
        all_yes=all_yes && t==Truth::yes;
        all_no=all_no && t==Truth::no;
    }
    ConceptStatus status() const noexcept {
        if (!count) return ConceptStatus::contradiction;
        return all_yes?ConceptStatus::supported:all_no?ConceptStatus::denied:ConceptStatus::unknown;
    }
};
inline FunctionalAction action(ConceptStatus s) noexcept {
    return s==ConceptStatus::supported?FunctionalAction::notify:
           s==ConceptStatus::denied?FunctionalAction::silent:FunctionalAction::abstain;
}
} // namespace revision_detail

// One actual corrected local teaching source only. This stores a bounded
// handle and exact word token, never an old book, old observation, teacher
// truth, alternate world state or label cache. Human disposition is the
// wrapper's state; it does not rewrite the underlying correction evidence.
class RevisionTracker {
    const OwnerId owner_;
    std::uint32_t mark_id_{};
    Tick source_tick_{};
    std::array<char,word_limit> word_{};
    std::uint8_t word_size_{};

public:
    explicit RevisionTracker(OwnerId owner) noexcept : owner_(owner) {}
    OwnerId owner() const noexcept { return owner_; }
    bool active() const noexcept { return mark_id_!=0; }
    std::uint32_t mark_id() const noexcept { return mark_id_; }
    Tick source_tick() const noexcept { return source_tick_; }
    std::string_view token() const noexcept { return {word_.data(),word_size_}; }

    // Call after the existing ConceptBook has accepted an explicit correction.
    // Refusal is unchanged; one source only, no automatic second correction.
    template<class Book,class M>
    bool track(const Book& book,const M& memory,std::uint32_t id) noexcept {
        if (!owner_ || active() || !id || book.owner()!=owner_ ||
            memory.owner()!=owner_ || memory.closed()) return false;
        for (std::size_t i=0;i<book.size();++i) {
            const auto& entry=book.at(i);
            if (entry.mark_count>mark_limit) return false;
            for (std::size_t j=0;j<entry.mark_count;++j) {
                const auto& mark=entry.marks[j];
                if (mark.id!=id) continue;
                if (!mark.corrected || mark.original_label==mark.label ||
                    !concept_detail::retained(memory,mark.source_tick)) return false;
                const auto word=entry.token();
                if (!concept_detail::valid_token(word)) return false;
                mark_id_=id;
                source_tick_=mark.source_tick;
                word_size_=static_cast<std::uint8_t>(word.size());
                for (std::size_t k=0;k<word.size();++k) word_[k]=word[k];
                return true;
            }
        }
        return false;
    }

    // Same current retained Own facts and all other current effective
    // labels, substituting only this one actual old teaching label. Neither
    // alternative is asserted true by this comparison.
    template<class Book,class M>
    RevisionImpact inspect(const Book& book,const M& memory,Tick tick) const noexcept {
        RevisionImpact result{};
        result.tick=tick;
        if (!owner_ || book.owner()!=owner_ || memory.owner()!=owner_) return result;
        result.owner=owner_;
        result.mark_id=mark_id_;
        result.source_tick=source_tick_;
        if (!active()) return result;
        const auto* target=concept_detail::retained(memory,tick);
        const auto* entry=book.find(token());
        if (!target || !entry || entry->mark_count>mark_limit) return result;
        // Ephemeral pointers to at most 16 currently retained own events.
        // These never outlive this call and are never read through a raw
        // archive. Missing other marks are inactive exactly as in NC07.
        std::array<const OwnEvent*,mark_limit> current{};
        std::size_t tracked=mark_limit,effective=0;
        for (std::size_t i=0;i<entry->mark_count;++i) {
            const auto& mark=entry->marks[i];
            current[i]=concept_detail::retained(memory,mark.source_tick);
            if (current[i]) ++effective;
            if (mark.id!=mark_id_) continue;
            if (tracked!=mark_limit || mark.source_tick!=source_tick_ || !current[i] ||
                !mark.corrected || mark.original_label==mark.label)
                return result;
            tracked=i;
        }
        if (tracked==mark_limit) return result;
        result.effective_marks=effective;
        result.original_label=entry->marks[tracked].original_label;
        result.current_label=entry->marks[tracked].label;

        revision_detail::Branch before{},after{};
        // Enumerate exactly the frozen 106 predicates; one shared
        // evaluation per observed mark/predicate and one target evaluation
        // if either branch survives. At most 106*(16+1) calls, counted.
        for (std::size_t f=0;f<concept_detail::field_max.size();++f) {
            const auto feature=static_cast<Feature>(f);
            const unsigned first=feature==Feature::direction_known || feature==Feature::reason_known ? 1u:0u;
            for (unsigned v=first;v<=concept_detail::field_max[f];++v) {
                for (unsigned neg=0;neg<2;++neg) {
                    const Predicate p{feature,static_cast<std::uint8_t>(v),neg!=0};
                    bool old_match=true,new_match=true;
                    for (std::size_t i=0;i<entry->mark_count;++i) {
                        if (!current[i]) continue;
                        const auto t=evaluate(p,*current[i]);
                        ++result.evaluations;
                        if (t==Truth::unknown) continue; // compatible with either label
                        const bool truth=t==Truth::yes;
                        const auto& mark=entry->marks[i];
                        const bool old_label=i==tracked?mark.original_label:mark.label;
                        old_match=old_match && truth==old_label;
                        new_match=new_match && truth==mark.label;
                        if (!old_match && !new_match) break;
                    }
                    if (old_match || new_match) {
                        const auto t=evaluate(p,*target);
                        ++result.evaluations;
                        if (old_match) before.add(t);
                        if (new_match) after.add(t);
                    }
                }
            }
        }
        result.old_candidates=before.count;
        result.new_candidates=after.count;
        result.old_status=before.status();
        result.new_status=after.status();
        result.old_action=revision_detail::action(result.old_status);
        result.new_action=revision_detail::action(result.new_status);
        if (result.old_status==ConceptStatus::contradiction ||
            result.new_status==ConceptStatus::contradiction) result.status=ImpactStatus::conflict;
        else if (result.old_status==ConceptStatus::unknown ||
                 result.new_status==ConceptStatus::unknown) result.status=ImpactStatus::unresolved;
        else result.status=result.old_status==result.new_status?ImpactStatus::stable:ImpactStatus::changed;
        return result;
    }
};
static_assert(sizeof(RevisionTracker)<=256,"NC12 bounded single actual correction handle");

} // namespace genesis_nc
