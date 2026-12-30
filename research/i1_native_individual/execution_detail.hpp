#pragma once
#include "experience.hpp"
#include <limits>
#include <optional>

namespace genesis_nc {

// Caller-provided execution confirmation from an independently trusted
// boundary. This is a data record, not proof of authority or a world action.
struct ExecutionConfirmation {
    OwnerId owner{};
    Tick source_tick{};
    Action actual{Action::init};
    std::optional<Direction> confirmed_direction{};
    std::optional<Reason> confirmed_reason{};
};

// Exact source/action binding only: no fallback action. Optional details
// must agree with intent when explicitly supplied; absence remains unknown.
// This helper does not establish authenticity or repeat policy evaluation.
inline bool matches_confirmation(const Observation& own, const Choice& intent,
                                 const ExecutionConfirmation& confirmation) noexcept {
    return own.owner != 0 && own.alive && own.tick != std::numeric_limits<Tick>::max() &&
           confirmation.owner == own.owner && confirmation.source_tick == own.tick &&
           intent.action <= Action::birth_consent && confirmation.actual == intent.action &&
           intent.direction <= Direction::none &&
           intent.reason <= Reason::active_new_perpendicular_query &&
           (!confirmation.confirmed_direction || *confirmation.confirmed_direction == intent.direction) &&
           (!confirmation.confirmed_reason || *confirmation.confirmed_reason == intent.reason);
}

// Only explicit H plus both query detail fields can confirm the query
// detail. A hold by itself (even with a query in intent) says nothing
// about the actual reason or side direction. Call after source matching.
inline bool confirmed_query(const ExecutionConfirmation& confirmation) noexcept {
    return confirmation.actual == Action::hold &&
           confirmation.confirmed_direction &&
           *confirmation.confirmed_direction <= Direction::west &&
           confirmation.confirmed_reason &&
           *confirmation.confirmed_reason == Reason::active_new_perpendicular_query;
}

struct ExecutionDetail {
    Choice intent{}; // proposed choice only, not inferred realized behavior
    ExecutionConfirmation confirmation{}; // actual Action + only supplied details
};

class DetailedExperience {
    Experience experience_;
    std::optional<ExecutionDetail> detail_;

public:
    explicit DetailedExperience(OwnerId owner) noexcept : experience_(owner) {}

    bool begin(const Observation& own, const Choice& intent,
               const ExecutionConfirmation& confirmation) noexcept {
        if (!matches_confirmation(own, intent, confirmation) ||
            !experience_.begin(own, confirmation.actual)) return false;
        // Only an admitted confirmed action may replace the detail slot.
        detail_ = ExecutionDetail{intent, confirmation};
        return true;
    }

    bool receive(const Observation& own) noexcept { return experience_.receive(own); }
    bool mark_missing() noexcept { return experience_.mark_missing(); }
    const std::optional<ExperienceRecord>& record() const noexcept {
        return experience_.record();
    }
    const std::optional<ExecutionDetail>& detail() const noexcept { return detail_; }
    bool closed() const noexcept { return experience_.closed(); }
};

} // namespace genesis_nc
