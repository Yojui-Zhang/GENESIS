#pragma once
#include "types.hpp"
#include <cmath>
#include <cstddef>
#include <limits>
#include <optional>

namespace genesis_nc {

// No value of this enum grants an action or establishes a world fact.
enum class ProposalState : std::uint8_t {
    rejected_source,
    rejected_observation,
    rejected_choice,
    unknown_current,
    awaiting_world
};
struct ProposalResult {
    ProposalState state{ProposalState::unknown_current};
    std::optional<ActionProposal> proposal{};
};

namespace proposal_detail {
constexpr double ray_eps = 1e-5; // E126 L22-23, 467-470
constexpr double ray_range = 64*q;
inline bool cardinal(Direction d) noexcept {
    return d==Direction::north || d==Direction::east ||
           d==Direction::south || d==Direction::west;
}
inline std::size_t index(Direction d) noexcept {
    return static_cast<std::size_t>(d); // callers check cardinal first
}
inline bool source_shape(OwnerId owner, Tick tick) noexcept {
    return owner!=0 && tick!=std::numeric_limits<Tick>::max();
}
inline bool near(const Channel& c) noexcept {
    const auto& r=c.rays[1];
    return r.hit && r.distance>8*q && r.distance<=12*q;
}
inline bool wide(const Channel& c) noexcept {
    for (const auto& r:c.rays)
        if (r.hit && !(r.distance>12*q && r.distance<=ray_range)) return false;
    return true;
}
inline bool perpendicular(Direction a, Direction b) noexcept {
    if (!cardinal(a) || !cardinal(b)) return false;
    const bool a_ns=a==Direction::north || a==Direction::south;
    const bool b_ns=b==Direction::north || b==Direction::south;
    return a_ns!=b_ns;
}
inline Direction motion_direction(Action a) noexcept {
    switch (a) {
        case Action::north: return Direction::north;
        case Action::east: return Direction::east;
        case Action::south: return Direction::south;
        case Action::west: return Direction::west;
        default: return Direction::none;
    }
}
template<class E> inline bool valid_enum(E e, E last) noexcept {
    // Shared receipt enums are contiguous uint8_t ordinals starting at zero.
    return static_cast<std::uint8_t>(e)<=static_cast<std::uint8_t>(last);
}
inline bool observation_shape(const Observation& o) noexcept {
    if (!o.alive || o.cap!=capacity || o.reserve>o.cap ||
        o.due_in==0 || o.due_in>cadence ||
        (!cardinal(o.velocity) && o.velocity!=Direction::none) ||
        !valid_enum(o.previous,Action::init) ||
        !valid_enum(o.maintenance,Maintenance::missed_terminal) ||
        !valid_enum(o.grant,Grant::contended) ||
        !valid_enum(o.continuation,Continuation::not_applied)) return false;
    for (const auto& c:o.channels) {
        for (const auto& r:c.rays) {
            if (r.hit) {
                if (!std::isfinite(r.distance) ||
                    !(r.distance>ray_eps && r.distance<=ray_range)) return false;
            } else if (r.distance!=0.0) return false;
        }
        switch (c.status) {
            case ResourceStatus::unavailable:
                if (c.stock!=-1) return false;
                break;
            case ResourceStatus::available:
                if (c.stock<=0) return false;
                break;
            case ResourceStatus::empty:
                if (c.stock!=0) return false;
                break;
            default: return false;
        }
        // E126 reach & packet L476-505: anonymous material or peer qualification
        // is central/near, stationary and exclusive; identity remains world-only.
        if (c.peer && c.status!=ResourceStatus::unavailable) return false;
        if ((c.peer || c.status!=ResourceStatus::unavailable) &&
            (o.velocity!=Direction::none || !near(c))) return false;
    }
    return true;
}
inline bool choice_shape(const Choice& c) noexcept {
    if (c.action==Action::hold) {
        if (c.reason==Reason::active_new_perpendicular_query)
            return cardinal(c.direction);
        return c.direction==Direction::none &&
               (c.reason==Reason::zero_at_next_due || c.reason==Reason::full ||
                c.reason==Reason::no_width_clear || c.reason==Reason::brake_direction_change);
    }
    const auto movement=motion_direction(c.action);
    if (cardinal(movement))
        return c.direction==movement &&
               (c.reason==Reason::finite_clear_center || c.reason==Reason::bounded_miss_clear);
    if (c.action==Action::collect_one)
        return cardinal(c.direction) && c.reason==Reason::local_available;
    if (c.action==Action::birth_consent)
        return cardinal(c.direction) && c.reason==Reason::local_peer_continuation;
    return false; // INIT and invalid actions are not proposals
}
inline bool locally_eligible(const Observation& o, const Choice& c) noexcept {
    // Shape (including cardinal direction where necessary) already checked.
    const bool rest=o.velocity==Direction::none;
    const bool empty_due=o.due_in==1 && o.reserve==0;
    const bool full=o.reserve==o.cap;
    if (empty_due)
        return c.action==Action::hold && c.reason==Reason::zero_at_next_due;
    if (c.action==Action::hold) {
        switch (c.reason) {
            case Reason::zero_at_next_due: return false;
            case Reason::full: return full;
            case Reason::no_width_clear:
                if (full) return false;
                for (const auto& ch:o.channels) if (wide(ch)) return false;
                return true;
            case Reason::brake_direction_change:
                if (full || rest) return false;
                for (std::size_t j=0;j<directions.size();++j)
                    if (directions[j]!=o.velocity && wide(o.channels[j])) return true;
                return false;
            case Reason::active_new_perpendicular_query:
                // Current part only. Adjacent Own, previous-close and latch
                // proof still required via E126 probe_select (L538-557).
                return !full && perpendicular(o.velocity,c.direction) &&
                       near(o.channels[index(c.direction)]);
            default: return false;
        }
    }
    const auto& ch=o.channels[index(c.direction)];
    if (c.action==Action::collect_one)
        return rest && !full && ch.status==ResourceStatus::available;
    if (c.action==Action::birth_consent)
        return rest && full && o.due_in>1 && ch.peer;
    return !full && (rest || o.velocity==c.direction) && wide(ch) &&
           (ch.rays[1].hit==(c.reason==Reason::finite_clear_center));
}
inline ProposalState check_local(const Observation& o, const Choice& c) noexcept {
    if (!source_shape(o.owner,o.tick)) return ProposalState::rejected_source;
    if (!observation_shape(o)) return ProposalState::rejected_observation;
    if (!choice_shape(c) || !locally_eligible(o,c)) return ProposalState::rejected_choice;
    return ProposalState::awaiting_world;
}
} // namespace proposal_detail

// Actor-facing: carry only the source owner/tick and Choice, never a target,
// source hash, receipt, grant, or permission to modify the world.
inline ProposalResult make_action_proposal(const Observation& o, const Choice& c) noexcept {
    const auto state=proposal_detail::check_local(o,c);
    if (state!=ProposalState::awaiting_world) return {state,std::nullopt};
    return {state,ActionProposal{o.owner,o.tick,c}};
}

// Existing trusted world boundary supplies its independently projected actual
// Own, not a copy returned by the actor. Missing source is explicitly unknown.
// This checks local freshness only: a matching owner/tick is NOT a dispatch,
// branch, generation or replay credential. The actual authority must bind its
// full source context, qualify Claim/Consent, adjudicate and emit fresh Own
// through the existing single writer (E126 L559-584, 685-766, 797-993).
// Even AWAITING_WORLD cannot authorize a transaction or assert its outcome.
inline ProposalState check_current_proposal(const ActionProposal& p,
                                            const Observation* actual_current) noexcept {
    if (!proposal_detail::source_shape(p.owner,p.source_tick))
        return ProposalState::rejected_source;
    if (!proposal_detail::choice_shape(p.choice))
        return ProposalState::rejected_choice;
    if (actual_current==nullptr) return ProposalState::unknown_current;
    const auto& o=*actual_current;
    if (o.owner!=p.owner || o.tick!=p.source_tick)
        return ProposalState::rejected_source;
    return proposal_detail::check_local(o,p.choice);
}

} // namespace genesis_nc
