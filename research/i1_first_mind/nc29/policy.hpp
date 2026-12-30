#pragma once
#include "controller.hpp"
#include <cstddef>
#include <string>

namespace nc29 {
enum class Kind { B0,B1,B2,B3,B4 };
struct Decision {Action action=Action::WAIT;std::string reason;};

// Only one current controller View; no teacher schedule, truth, native
// session, future observations, environment or other policy is visible.
class Policy {
    Kind kind_;
    bool next_work_=true; // only B3, advanced on genuine both-legal choice
public:
    explicit Policy(Kind);
    Decision choose(const View&);
    std::size_t logical_bytes() const noexcept{return sizeof(*this);}
};
}
