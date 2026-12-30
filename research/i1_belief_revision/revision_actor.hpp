#pragma once
#include "impact.hpp"
#include <exception>
#include <optional>
#include <string_view>

namespace genesis_nc {

// One actual explicit correction and its local downstream reliability
// guard. The wrapped actor's unguarded last choice is strictly internal;
// only this class's returned and stored guarded choices are outward.
class RevisionActor {
    StandingActor base_;
    RevisionTracker tracker_;
    bool resolved_current_{};
    std::optional<FunctionalChoice> last_{};
    std::optional<RevisionImpact> impact_{};

    // Pre-admission mirrors the existing ledger and track() source
    // contract, without copying a book or modifying evidence.
    bool can_track_correction(std::uint32_t id,bool label) const noexcept {
        if (tracker_.active() || !id || !memory().owner() || memory().closed() ||
            book().owner()!=memory().owner()) return false;
        for (std::size_t i=0;i<book().size();++i) {
            const auto& entry=book().at(i);
            if (entry.mark_count>mark_limit) return false;
            for (std::size_t j=0;j<entry.mark_count;++j) {
                const auto& mark=entry.marks[j];
                if (mark.id!=id) continue;
                return !mark.corrected && mark.original_label==mark.label &&
                       mark.label!=label && concept_detail::valid_token(entry.token()) &&
                       concept_detail::retained(memory(),mark.source_tick);
            }
        }
        return false;
    }

public:
    explicit RevisionActor(OwnerId owner) noexcept : base_(owner),tracker_(owner) {}

    const Memory<16>& memory() const noexcept { return base_.memory(); }
    const ConceptBook& book() const noexcept { return base_.book(); }
    bool active() const noexcept { return base_.active(); }
    std::string_view token() const noexcept { return base_.token(); }
    bool watch(std::string_view word) noexcept { return base_.watch(word); }
    bool cancel() noexcept { return base_.cancel(); }
    std::optional<std::uint32_t> teach(std::string_view word,Tick tick,bool label) noexcept {
        return base_.teach(word,tick,label);
    }

    bool tracked() const noexcept { return tracker_.active(); }
    bool pending() const noexcept { return tracked() && !resolved_current_; }
    bool resolved_current() const noexcept { return resolved_current_; }
    std::uint32_t tracked_id() const noexcept { return tracker_.mark_id(); }
    std::string_view tracked_token() const noexcept { return tracker_.token(); }
    const std::optional<FunctionalChoice>& last_choice() const noexcept { return last_; }
    const std::optional<RevisionImpact>& review() const noexcept { return impact_; }
    const std::optional<RevisionImpact>& last_impact() const noexcept { return impact_; }

    bool correct(std::uint32_t id,bool label) noexcept {
        // One tracked correction in this bounded protocol, including after
        // resolution. Invalid or additional corrections cannot change the
        // existing ledger. Both acceptance contracts are checked first.
        if (!can_track_correction(id,label) || !base_.correct(id,label)) return false;
        if (!tracker_.track(book(),memory(),id)) {
            // A programming invariant violation after a valid correction:
            // fail closed rather than expose a corrected untracked actor.
            // Given the pinned ledger/retained source this is unreachable.
            std::terminate();
        }
        return true; // never rewrite the previous committed choice
    }

    bool resolve_current() noexcept {
        if (!pending() || memory().closed()) return false;
        // Explicit user disposition only; not an independently confirmed
        // fact, second correction, reclassification or notification.
        resolved_current_=true;
        return true;
    }
    bool resolve_defer() noexcept {
        return pending() && !memory().closed(); // leaves pending unchanged
    }

    FunctionalChoice next(OwnerId owner,const OwnEvent& event) noexcept {
        auto choice=base_.next(owner,event);
        if (!choice.eligible) return choice; // no new output or history on refusal/inactive/terminal
        impact_.reset();
        if (tracked() && choice.token()==tracker_.token()) {
            impact_=tracker_.inspect(book(),memory(),choice.source_tick);
            if (pending() && (impact_->status==ImpactStatus::changed ||
                              impact_->status==ImpactStatus::unavailable)) {
                // Opposite definite choices are ambiguous about truth;
                // an unavailable tracked comparison also cannot certify
                // the revision. Preserve the actual current concept status
                // separately from the cautious functional choice.
                choice.action=FunctionalAction::abstain;
                choice.emitted=false;
            }
            // Otherwise follow the current classification. Its unknown
            // or contradictory states already abstain in StandingActor.
        }
        last_=choice;
        return choice;
    }
};

static_assert(sizeof(RevisionActor)>=sizeof(StandingActor) &&
              sizeof(RevisionActor)-sizeof(StandingActor)<=512,
              "NC12 bounded tracker, disposition, copied choice and impact");

} // namespace genesis_nc
