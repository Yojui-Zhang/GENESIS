#pragma once
#include "../growth_20/body.hpp"
#include <optional>

namespace gnle19::contact {
// Trusted, typed, contact-only view. This is the existing body's LOCAL source
// quantity (already in its at-source observation binding), not a new resource
// sensor at a distance. The policy never receives an Audit, position from the
// authority, layout, tariff, future state, admission result, or recorder bytes.
inline std::optional<int> source_stock(const gnle18::Body& b) {
    if (!b.at_source()) return std::nullopt;       // check BEFORE touching the recorder
    return b.audit().s;                            // project exactly one allowed integer
}
} // namespace gnle19::contact
