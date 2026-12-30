#pragma once
#include "types.hpp"
#include <cmath>
#include <limits>
#include <optional>

namespace genesis_nc {

enum class IndividualPhase : std::uint8_t { empty, active, terminal };
enum class StepStatus : std::uint8_t { rejected, selected, terminal };
struct StepResult {
    StepStatus status{StepStatus::rejected};
    std::optional<Choice> choice{};
};
struct IndividualState {
    IndividualPhase phase{IndividualPhase::empty};
    OwnerId owner{};
    Tick tick{};
    std::uint8_t previous_close{}; // close mask of latest accepted live Own
    std::uint8_t latch{};
    Action last_action{Action::init}; // receipt continuity, never a scoring feature
};

class Individual {
    IndividualState state_{};

    static bool close_center(const Channel& c) noexcept {
        return c.rays[1].hit && c.rays[1].distance > 8*q && c.rays[1].distance <= 12*q;
    }
    static bool wide(const Channel& c) noexcept {
        for (const auto& ray : c.rays)
            if (ray.hit && !(ray.distance > 12*q && ray.distance <= 64*q)) return false;
        return true;
    }
    static std::uint8_t bit(unsigned i) noexcept { return std::uint8_t(1u << i); }
    static bool valid_shape(const Observation& p) noexcept {
        if (p.owner == 0 || p.cap != capacity || p.reserve > p.cap ||
            p.due_in == 0 || p.due_in > cadence ||
            p.velocity > Direction::none || p.previous > Action::init ||
            p.maintenance > Maintenance::missed_terminal || p.grant > Grant::contended ||
            p.continuation > Continuation::not_applied) return false;
        for (const auto& c : p.channels) {
            for (const auto& ray : c.rays) {
                if (!ray.hit) {
                    if (ray.distance != 0.0) return false;
                } else if (!std::isfinite(ray.distance) ||
                           !(ray.distance > 1e-5 && ray.distance <= 64*q)) return false;
            }
            switch (c.status) {
            case ResourceStatus::unavailable: if (c.stock != -1) return false; break;
            case ResourceStatus::available: if (c.stock <= 0) return false; break;
            case ResourceStatus::empty: if (c.stock != 0) return false; break;
            default: return false;
            }
            // Only validate relationships of the supplied local fields, not their
            // hidden geometric/ledger provenance (which belongs to the world).
            const bool material = c.status != ResourceStatus::unavailable;
            if (material && c.peer) return false;
            if ((c.peer || material) && (p.velocity != Direction::none || !close_center(c))) return false;
            if (c.peer && !p.alive) return false;
        }
        return true;
    }
    bool valid_lifecycle(const Observation& p) const noexcept {
        if (state_.phase == IndividualPhase::terminal) return false;
        if (state_.phase == IndividualPhase::empty)
            return p.alive && p.previous == Action::init && p.maintenance == Maintenance::none &&
                   p.grant == Grant::none && p.continuation == Continuation::none &&
                   p.velocity == Direction::none && p.due_in == cadence;
        if (p.owner != state_.owner ||
            state_.tick == std::numeric_limits<Tick>::max() || p.tick != state_.tick + 1 ||
            p.previous != state_.last_action || p.previous == Action::init) return false;
        if (p.maintenance == Maintenance::none ||
            ((p.maintenance == Maintenance::missed_terminal) == p.alive)) return false;
        if ((p.maintenance == Maintenance::not_due) == (p.due_in == cadence)) return false;
        if (!p.alive && (p.reserve != 0 || p.velocity != Direction::none)) return false;
        if (p.previous == Action::collect_one) {
            if (p.grant == Grant::none || p.grant == Grant::no_own_collect) return false;
        } else if (p.grant != Grant::no_own_collect) return false;
        if ((p.previous == Action::birth_consent) == (p.continuation == Continuation::none)) return false;
        return true;
    }
    static Choice select(const Observation& p) noexcept {
        const auto rest = p.velocity == Direction::none;
        if (p.due_in == 1 && p.reserve == 0)
            return {Action::hold, Direction::none, Reason::zero_at_next_due};
        if (p.reserve == capacity) {
            if (p.due_in > 1 && rest)
                for (unsigned i = 0; i < 4; ++i)
                    if (p.channels[i].peer)
                        return {Action::birth_consent, directions[i], Reason::local_peer_continuation};
            return {Action::hold, Direction::none, Reason::full};
        }
        if (rest)
            for (unsigned i = 0; i < 4; ++i)
                if (p.channels[i].status == ResourceStatus::available)
                    return {Action::collect_one, directions[i], Reason::local_available};
        unsigned selected = 4;
        double distance = std::numeric_limits<double>::infinity();
        for (unsigned i = 0; i < 4; ++i) {
            if (!wide(p.channels[i])) continue;
            const auto& center = p.channels[i].rays[1];
            const double d = center.hit ? center.distance : std::numeric_limits<double>::infinity();
            if (selected == 4 || d < distance) { selected = i; distance = d; }
        }
        if (selected == 4) return {Action::hold, Direction::none, Reason::no_width_clear};
        if (!rest && p.velocity != directions[selected])
            return {Action::hold, Direction::none, Reason::brake_direction_change};
        return {static_cast<Action>(selected+1), directions[selected],
                p.channels[selected].rays[1].hit ? Reason::finite_clear_center : Reason::bounded_miss_clear};
    }

public:
    IndividualState state() const noexcept { return state_; }
    StepResult accept(const Observation& p) noexcept {
        if (!valid_shape(p) || !valid_lifecycle(p)) return {};
        if (!p.alive) {
            state_.phase = IndividualPhase::terminal;
            state_.tick = p.tick;
            state_.previous_close = state_.latch = 0;
            return {StepStatus::terminal, std::nullopt};
        }
        const bool previous = state_.phase == IndividualPhase::active;
        std::uint8_t near = 0;
        for (unsigned i = 0; i < 4; ++i)
            if (close_center(p.channels[i])) near |= bit(i);
        std::uint8_t next_latch = state_.latch & near;
        Choice c = select(p);
        if (previous && p.velocity != Direction::none && p.reserve < capacity &&
            !(p.due_in == 1 && p.reserve == 0)) {
            // N/S and E/W are orthogonal; preserve the canonical iteration order.
            const auto axis = static_cast<unsigned>(p.velocity) % 2u;
            for (unsigned i = 0; i < 4; ++i) {
                const auto m = bit(i);
                if (i % 2u != axis && (near & m) && !(state_.previous_close & m) && !(next_latch & m)) {
                    c = {Action::hold, directions[i], Reason::active_new_perpendicular_query};
                    next_latch |= m;
                    break;
                }
            }
        }
        state_ = {IndividualPhase::active, p.owner, p.tick, near, next_latch, c.action};
        return {StepStatus::selected, c};
    }

    // Apply only to a valid candidate copy. The caller independently binds
    // the actual confirmed action; this seam neither confirms nor executes it.
    bool narrow_unconfirmed_query(const Individual& prior, bool query_detail_confirmed) noexcept {
        if (state_.phase != IndividualPhase::active) return false;
        if (prior.state_.phase != IndividualPhase::empty &&
            (prior.state_.phase != IndividualPhase::active ||
             prior.state_.owner != state_.owner ||
             prior.state_.tick == std::numeric_limits<Tick>::max() ||
             state_.tick != prior.state_.tick + 1)) return false;
        // accept() already intersected the old latch with current close bits.
        // Remove only newly proposed query bits if the detail is unconfirmed.
        if (!query_detail_confirmed) state_.latch &= prior.state_.latch;
        return true;
    }
};
} // namespace genesis_nc
