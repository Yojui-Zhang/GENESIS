#pragma once
#include <array>
#include <cstdint>

namespace genesis_nc {
using OwnerId = std::uint32_t; // nonzero, opaque; continuity/routing only
using Tick = std::uint32_t;
constexpr double q = 1.0 / 64.0;
constexpr unsigned capacity = 4;
constexpr unsigned cadence = 4;
enum class Direction : std::uint8_t { north, east, south, west, none };
constexpr std::array<Direction,4> directions{Direction::north,Direction::east,Direction::south,Direction::west};
enum class Action : std::uint8_t { hold, north, east, south, west, collect_one, birth_consent, init };
enum class Reason : std::uint8_t {
    zero_at_next_due, local_peer_continuation, full, local_available,
    no_width_clear, brake_direction_change, finite_clear_center,
    bounded_miss_clear, active_new_perpendicular_query
};
enum class ResourceStatus : std::uint8_t { unavailable, available, empty };
enum class Maintenance : std::uint8_t { none, not_due, paid, missed_terminal };
enum class Grant : std::uint8_t {
    none, no_own_collect, granted, terminal_due_suppressed,
    source_changed_during_native, reserve_full, contended
};
enum class Continuation : std::uint8_t { none, applied, not_applied };
struct Ray {
    bool hit{}; // false = NO_RETURN within admitted range; distance must be zero
    double distance{}; // actual finite local range in world units, not a target ID
};
struct Channel {
    std::array<Ray,3> rays{}; // left, center, right offset
    ResourceStatus status{ResourceStatus::unavailable};
    std::int16_t stock{-1}; // -1 = not locally available; 0 = EMPTY
    bool peer{}; // qualified anonymous local peer
};
struct Observation {
    OwnerId owner{};
    Tick tick{};
    bool alive{};
    Direction velocity{Direction::none}; // none = rest, other = exact E126 cardinal speed
    std::uint8_t reserve{}, cap{}, due_in{};
    std::array<Channel,4> channels{}; // N,E,S,W
    Action previous{Action::init};
    Maintenance maintenance{Maintenance::none};
    Grant grant{Grant::none};
    Continuation continuation{Continuation::none};
};
struct Choice {
    Action action{Action::hold};
    Direction direction{Direction::none}; // query H has explicit side direction
    Reason reason{Reason::no_width_clear};
};
inline bool operator==(const Choice& a, const Choice& b) noexcept {
    return a.action==b.action && a.direction==b.direction && a.reason==b.reason;
}
struct ActionProposal {
    OwnerId owner{};
    Tick source_tick{};
    Choice choice{}; // proposal only, no world write authority or external source ID
};
} // namespace genesis_nc
