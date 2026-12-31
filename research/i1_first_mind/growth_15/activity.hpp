#pragma once
#include "../growth_14/activity.hpp"
#include "../growth_14/memory.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace gnle13 {
using Carry = gnle11::Carry;
using Point = gnle11::Point;
using Hooks = gnle12::Hooks;

// Bind one independently drawn object and selector on OWN evidence at the shared cut.
// No path, outcome or post-Pick observation is part of the option.
struct Option {
    int id = 0;
    std::uint64_t selector = 0;
    std::size_t sites = 0;
    std::optional<Point> target;
    int cut_step = -1;
    std::optional<Point> source;
};
struct Suffix {
    const char* optional_status = "NOT_CHOSEN";
    bool optional_done = false;   // actual changed Drop, not a prospective possibility
    gnle12::Progress restore{};
    bool restored = false;        // both original IDs seen at their certified first origins
};

// The worker's Memory receives grant/before/paid through the same GNLE12 sink hooks.
// Only CHOICE_READY has two paid, changed moves, empty hand and at least one real slot left.
gnle12::Progress prefix(Carry&, int first_id, const std::array<std::uint64_t,2>& draws, const Hooks&);
// The optional recorder may receive the full cut pool; it cannot return input to the chooser.
Option freeze_optional(const Carry&, int optional_id, std::uint64_t selector, const Hooks* recorder=nullptr);
// Caller reopens one identical, settled prefix for each physical branch; never reissue the goal.
Suffix suffix(Carry&, gnle12::Memory&, const Option&, bool continue_work, const Hooks&);
} // namespace gnle13
