#pragma once
#include "recall_types.hpp"
#include <array>
#include <cassert>
#include <cstddef>
#include <limits>

namespace genesis_nc {

// Bounded private storage of already attributed Own receipts. Neither an
// authority to execute nor an estimator of any forgotten/later event.
template<std::size_t N>
class Memory {
    static_assert(N == 1 || N == 4 || N == 16, "frozen NC06 memory capacities");
    const OwnerId owner_;
    std::array<OwnEvent,N> events_{};
    std::size_t head_{}, size_{};
    bool evicted_{}, closed_{};

    static bool cardinal(Direction d) noexcept { return d <= Direction::west; }
    static bool valid_intent(const Choice& c) noexcept {
        switch (c.action) {
        case Action::hold:
            if (c.reason == Reason::active_new_perpendicular_query) return cardinal(c.direction);
            return c.direction == Direction::none &&
                   (c.reason == Reason::zero_at_next_due || c.reason == Reason::full ||
                    c.reason == Reason::no_width_clear || c.reason == Reason::brake_direction_change);
        case Action::north: case Action::east: case Action::south: case Action::west:
            return c.direction == static_cast<Direction>(static_cast<unsigned>(c.action)-1) &&
                   (c.reason == Reason::finite_clear_center || c.reason == Reason::bounded_miss_clear);
        case Action::collect_one:
            return cardinal(c.direction) && c.reason == Reason::local_available;
        case Action::birth_consent:
            return cardinal(c.direction) && c.reason == Reason::local_peer_continuation;
        default: return false;
        }
    }

    static bool valid_event(const OwnEvent& e) noexcept {
        if (e.source_tick == std::numeric_limits<Tick>::max() ||
            e.receipt_tick != e.source_tick + 1 ||
            !valid_intent(e.intent) || e.actual != e.intent.action ||
            (e.confirmed_direction && *e.confirmed_direction != e.intent.direction) ||
            (e.confirmed_reason && *e.confirmed_reason != e.intent.reason))
            return false;
        if (e.alive) {
            if (e.maintenance != Maintenance::not_due && e.maintenance != Maintenance::paid)
                return false;
        } else if (e.maintenance != Maintenance::missed_terminal) return false;

        // NC04-B receipt association classification, with only resolved
        // actual receipts. Missing optional confirmation details remain absent.
        if (e.actual == Action::collect_one) {
            if (e.continuation != Continuation::none) return false;
            switch (e.grant) {
            case Grant::granted: return e.alive && e.outcome == RecallOutcome::confirmed;
            case Grant::terminal_due_suppressed: return !e.alive && e.outcome == RecallOutcome::rejected;
            case Grant::source_changed_during_native: case Grant::reserve_full: case Grant::contended:
                return e.alive && e.outcome == RecallOutcome::rejected;
            default: return false;
            }
        }
        if (e.grant != Grant::no_own_collect) return false;
        if (e.actual == Action::birth_consent) {
            if (e.continuation == Continuation::applied) return e.alive && e.outcome == RecallOutcome::confirmed;
            return e.continuation == Continuation::not_applied && e.outcome == RecallOutcome::rejected;
        }
        return e.continuation == Continuation::none && e.outcome == RecallOutcome::confirmed;
    }

public:
    explicit Memory(OwnerId own) noexcept : owner_(own) {}
    std::size_t size() const noexcept { return size_; }
    bool evicted() const noexcept { return evicted_; }
    bool closed() const noexcept { return closed_; }
    OwnerId owner() const noexcept { return owner_; }

    // Oldest-first view; callers must use a valid retained index.
    const OwnEvent& at(std::size_t i) const noexcept {
        assert(i < size_);
        return events_[(head_ + i) % N];
    }

    bool append(OwnerId owner, const OwnEvent& e) noexcept {
        if (owner_ == 0 || owner != owner_ || closed_ || !valid_event(e) ||
            (size_ != 0 && e.source_tick != at(size_-1).receipt_tick)) return false;
        if (size_ == N) {
            events_[head_] = e;
            head_ = (head_ + 1) % N;
            evicted_ = true;
        } else {
            events_[(head_ + size_) % N] = e;
            ++size_;
        }
        closed_ = !e.alive;
        return true;
    }
};
} // namespace genesis_nc
