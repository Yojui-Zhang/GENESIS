#pragma once
#include "types.hpp"
#include <limits>
#include <optional>

namespace genesis_nc {

// Confirmed means an observed receipt, with explicit positive outcome
// where the action actually has a grant/continuation result. It does
// not assert that a hold, query or cardinal movement achieved its goal.
enum class ExperienceStatus : std::uint8_t { unknown, pending, rejected, confirmed };

struct OwnReceipt {
    Tick tick{};
    Action previous{Action::init};
    Maintenance maintenance{Maintenance::none};
    Grant grant{Grant::none};
    Continuation continuation{Continuation::none};
    std::uint8_t due_in{}, reserve{};
    bool alive{};
};

struct ExperienceRecord {
    Tick source_tick{};
    Action action{Action::init};
    std::uint8_t source_due_in{}, source_reserve{};
    ExperienceStatus status{ExperienceStatus::unknown};
    std::optional<OwnReceipt> receipt{};
};

// Only the trusted caller can establish that inputs are actual own
// execution/receipt data. This slot neither executes nor authorizes
// an action, and it cannot attest to the input's provenance.
class Experience {
    const OwnerId owner_;
    bool closed_{};
    std::optional<ExperienceRecord> record_;

    static bool actual_action(Action action) noexcept {
        switch (action) {
        case Action::hold: case Action::north: case Action::east:
        case Action::south: case Action::west:
        case Action::collect_one: case Action::birth_consent:
            return true;
        default:
            return false;
        }
    }

    bool own_shape(const Observation& own) const noexcept {
        return owner_ != 0 && own.owner == owner_ && own.cap == capacity &&
               own.reserve <= own.cap && own.due_in >= 1 && own.due_in <= cadence;
    }

    // These checks compare local fields only. Do not simulate the ledger
    // or infer unobserved causes from a reserve delta.
    static bool due_matches(const ExperienceRecord& source,
                            const Observation& receipt) noexcept {
        if (source.source_due_in > 1)
            return receipt.due_in == source.source_due_in - 1 &&
                   receipt.maintenance == Maintenance::not_due && receipt.alive;
        if (receipt.due_in != cadence) return false;
        if (source.source_reserve > 0)
            return receipt.maintenance == Maintenance::paid && receipt.alive;
        return receipt.maintenance == Maintenance::missed_terminal &&
               !receipt.alive && receipt.reserve == 0;
    }

    static std::optional<ExperienceStatus> classify(Action action,
                                                     const Observation& receipt) noexcept {
        if (action == Action::collect_one) {
            if (receipt.continuation != Continuation::none) return std::nullopt;
            switch (receipt.grant) {
            case Grant::granted:
                if (receipt.alive) return ExperienceStatus::confirmed;
                break;
            case Grant::terminal_due_suppressed:
                if (!receipt.alive) return ExperienceStatus::rejected;
                break;
            case Grant::source_changed_during_native:
            case Grant::reserve_full:
            case Grant::contended:
                if (receipt.alive) return ExperienceStatus::rejected;
                break;
            default:
                break;
            }
            return std::nullopt;
        }
        if (receipt.grant != Grant::no_own_collect) return std::nullopt;
        if (action == Action::birth_consent) {
            if (receipt.continuation == Continuation::applied && receipt.alive)
                return ExperienceStatus::confirmed;
            if (receipt.continuation == Continuation::not_applied)
                return ExperienceStatus::rejected;
            return std::nullopt;
        }
        if (actual_action(action) && receipt.continuation == Continuation::none)
            return ExperienceStatus::confirmed; // receipt association only
        return std::nullopt;
    }

public:
    explicit Experience(OwnerId own) noexcept : owner_(own) {}
    Experience(const Experience&) = delete;
    Experience& operator=(const Experience&) = delete;

    OwnerId owner() const noexcept { return owner_; }
    bool closed() const noexcept { return closed_; }
    const std::optional<ExperienceRecord>& record() const noexcept { return record_; }

    // Start a new actual action. Never replace unresolved pending feedback.
    // A later own tick may begin after an explicit unknown, but it does
    // not retrospectively resolve or claim continuity across the gap.
    bool begin(const Observation& own, Action actual) noexcept {
        if (closed_ || !own_shape(own) || !own.alive || !actual_action(actual) ||
            own.tick == std::numeric_limits<Tick>::max())
            return false;
        if (record_ && (record_->status == ExperienceStatus::pending ||
                        own.tick <= record_->source_tick))
            return false;
        record_ = ExperienceRecord{own.tick, actual, own.due_in, own.reserve,
                                   ExperienceStatus::pending, std::nullopt};
        return true;
    }

    // Resolve only the adjacent actual receipt of the pending action.
    // False means that the input was inadmissible, not a negative outcome.
    bool receive(const Observation& own) noexcept {
        if (closed_ || !record_ || record_->status != ExperienceStatus::pending ||
            !own_shape(own) || own.tick != record_->source_tick + 1 ||
            own.previous != record_->action || !due_matches(*record_, own))
            return false;
        const auto result = classify(record_->action, own);
        if (!result) return false;
        record_->receipt = OwnReceipt{own.tick, own.previous, own.maintenance,
                                      own.grant, own.continuation, own.due_in,
                                      own.reserve, own.alive};
        record_->status = *result;
        closed_ = !own.alive;
        return true;
    }

    // Explicit censoring at the caller's receipt boundary. Unknown is
    // final for this slot: no retroactive association, negative reward,
    // or late receipt backfill. A subsequent action may replace the slot.
    bool mark_missing() noexcept {
        if (closed_ || !record_ || record_->status != ExperienceStatus::pending)
            return false;
        record_->status = ExperienceStatus::unknown;
        return true;
    }
};

} // namespace genesis_nc
