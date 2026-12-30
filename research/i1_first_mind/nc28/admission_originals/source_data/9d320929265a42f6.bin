#pragma once
#include "types.hpp"
#include <iostream>
namespace nc04a {
struct Checks {
    unsigned total{}, failures{};
    void check(const char* name, bool ok) {
        ++total;
        if (!ok) ++failures;
        std::cout << name << ' ' << (ok ? "PASS" : "FAIL") << '\n';
    }
};
// Explicit synthetic engineering fixture only, not an E126/world observation.
inline genesis_nc::Observation initial(genesis_nc::OwnerId owner, genesis_nc::Tick tick=0) {
    genesis_nc::Observation o{};
    o.owner=owner; o.tick=tick; o.alive=true; o.reserve=2;
    o.cap=genesis_nc::capacity; o.due_in=genesis_nc::cadence;
    return o;
}
} // namespace nc04a
